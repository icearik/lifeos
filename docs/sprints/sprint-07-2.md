# Sprint 7.2 — Workspace ownership and tenant isolation

## Goal

Sprint 7.1 answered **who is signed in?** Sprint 7.2 answers **which rows
can that identity read?** The goal is to make database-enforced isolation
a prerequisite for the Sprint 7.3 assistant API, rather than relying on
a planner prompt or remembering to add a WHERE clause to every query.

This implementation is based on the repository's Sprint 7.1 main branch.
Use only synthetic data until the real restricted-login integration tests
and the later deployment/security gates pass.

## Architecture

```mermaid
flowchart TD
    Client -->|Bearer token plus workspace UUID| API[FastAPI workspace routes]
    API -->|Hash token| Context[Read-only transaction using lifeos_tenant]
    Context -->|Transaction-local digest and workspace| Auth[Identity session plus membership]
    Auth -->|Valid membership| RLS[PostgreSQL row-level security]
    RLS --> Accounts[Accounts and transactions]
    RLS --> Docs[Documents and chunks]
    RLS --> Marts[Monthly cashflow and spending marts]
    Admin[Trusted ingestion and dbt owner] --> Accounts
    Admin --> Docs
    Admin -->|dbt builds with transactional post-hooks| Marts
    Legacy[lifeos_assistant legacy read role] -->|Unassigned only| Docs
    Legacy -->|Unassigned only| Marts
```

### 1. Ownership model: migration 007

`accounts.workspace_id` and `rag_documents.workspace_id` reference
`identity.workspaces`. A transaction belongs to its account; a chunk belongs
to its document. We intentionally do not duplicate workspace_id in children,
which would require composite foreign keys or triggers to prevent disagreement.
The account and document workspace indexes support lookup by tenant.

The columns are nullable for compatibility with Sprints 1–6 and old synthetic
fixtures. NULL means unassigned; it never means visible to every workspace.
No automatic owner assignment is safe because the first registered user may
not own the old records. Workspace deletion is restricted while an account
or document references it.

Document identity becomes `(workspace_id, source_key)`. PostgreSQL 16
`UNIQUE NULLS NOT DISTINCT` makes even the NULL legacy namespace unique, so
the same source key can be reused in separate workspaces without an accidental
cross-workspace update. Existing documents maintain their UUIDs/chunks.

### 2. Roles, privileges and RLS

| Role | What it can do |
| --- | --- |
| Existing DB/dbt owner (lifeos) | Trusted admin ingestion, transforms and migrations; bypasses RLS |
| lifeos_identity | Manage users, sessions and workspaces as before; no new data access |
| lifeos_tenant | Read a valid session's selected workspace through RLS; no application-table writes |
| lifeos_assistant | Old synthetic CLI; read only unassigned documents/chunks and two marts |

The tenant role has SELECT on accounts, transactions, rag_documents, rag_chunks
and the two allowed marts. It has no SELECT on identity tables, raw_transactions,
ingestion_runs, dimensional/fact tables or reconciliation mart by default. It
cannot write account/document records. The raw payloads and error messages in
the ingestion audit can contain sensitive information, so these are not enabled
for tenants yet.

`identity.session_user_id()` rechecks the hashed session credential and expiry.
`identity.active_workspace()` verifies the authenticated user actually has
membership in the requested workspace. A forged workspace UUID or missing,
invalid or expired digest yields NULL. These functions are narrow, fixed
`SECURITY DEFINER` queries: they need access to the private tables yet the
caller must not get arbitrary SELECT privileges. They use a fixed schema
search path, qualify names and revoke default PUBLIC EXECUTE.

Policies on accounts and document metadata compare their workspace to the
authorized workspace. Transaction and mart policies check the parent account
through `identity.tenant_account_visible()`. Chunks require an RLS-visible
parent document. The old assistant role has its own unassigned-only policy.

Table owners and superusers bypass RLS by design here: ingestion and dbt must
operate across the database. Restricted runtime roles cannot bypass RLS.
This is an authorization boundary for those roles, not complete server/process
isolation. A compromised admin or identity service is still dangerous. The
application must never expose arbitrary SQL, session digests, or database
credentials to clients. No token or digest should be written into application
logs. Database logging/telemetry needs secret redaction before deployment.

### 3. Transaction-scoped request context: app/tenant.py

`workspace_connection()` opens a new connection only through
`TENANT_DATABASE_URL`. It refuses connections if either current_user or
session_user is not lifeos_tenant. It sets READ ONLY and a 5-second statement
timeout, then binds the digest and workspace UUID as transaction-local settings:

```python
conn.execute(
    "SELECT set_config('lifeos.workspace_id', %s, true)",
    (str(workspace_id),),
)
```

The last parameter `true` means the setting expires with the current
transaction; it cannot accidentally carry over into a subsequent request. The
session digest is bound similarly. PostgreSQL checks it against a valid
session and membership, not just the value of an arbitrary user-settable GUC.
Connection context manager commits normally or rolls back on failure, then
closes the connection. Each statement's policy rechecks authorization against
its snapshot under READ COMMITTED. Revoking membership or logging out prevents
subsequent statements from accessing rows, but cannot undo data already
returned or guarantee termination of a statement already executing.

Invalid credentials return 401. A valid session with no corresponding
membership returns 404, including a non-existent workspace. Database failures
return a generic 503. The role's default read-only transaction mode is
defense-in-depth; its actual SELECT-only grants are what block writes even if
the default is changed. Do not use a privileged fallback connection.

### 4. Workspace routes: app/workspaces.py

- GET /v1/workspaces/{workspace_id}/accounts
- GET /v1/workspaces/{workspace_id}/documents

Both require the Sprint 7.1 HTTP bearer credential. Both support bounded
`limit` (1–100) and `offset` (0–100000), use stable UUID ordering and set
Cache-Control to no-store. No transactions or document chunks are exposed by
these routes. Notice the SQL deliberately has no workspace WHERE clause:
the DB enforces it, including on direct SELECT attempts with other account or
document IDs. This is an intentionally small vertical slice; accounting
analytics and assistant endpoints belong in 7.3.

### 5. Protect rebuilt analytics tables

dbt materializes marts as tables and can replace them on subsequent builds.
Policies on an old table do not automatically protect the new table. Both
`mart_monthly_cashflow.sql` and `mart_spending_by_category.sql` now specify:

```jinja
{{ config(grants={'select': ['lifeos_assistant', 'lifeos_tenant']},
          post_hook="CALL identity.secure_finance_mart('{{ this }}'::regclass)") }}
```

The owner-only, SECURITY INVOKER procedure permits only the two named
relations, enables RLS and installs policies and grants on the target. The
migration also protects existing instances immediately. The post-hook runs
inside the PostgreSQL build transaction, so a hook failure fails the build
instead of committing a newly granted but unprotected mart.

Policies consult current account ownership rather than snapshotting ownership
into the marts. Assigning a legacy account changes its visibility immediately;
the financial aggregates still need the usual dbt freshness process.
The mart grain and original calculations do not change. Do not run older
versions of dbt models with globally granted legacy marts after this migration.

### 6. Scoped document indexer

`rag.core.index_file` accepts an optional workspace UUID. Lookups, upserts
and conflict identity use both workspace and source key. Row-locking the
existing document and replacing its chunks in the same database transaction
protect the existing idempotency behavior. A trusted operator can index
with `--workspace-id`; the default remains the legacy namespace.

`retrieve` now explicitly matches the requested workspace (NULL by default)
as additional query-level isolation for legacy CLI and benchmark calls.
When the new assistant is connected in Sprint 7.3, it must pass its verified
workspace UUID and use the restricted role. The explicit filter is not a
substitute for RLS and passing a forged UUID must not grant access.

### 7. Tests and release gates

The CI workflow still runs the earlier tests and Dagster pipeline, applies
007 after 006, creates a disposable password for lifeos_tenant, and then
runs the workspace integration suite with actual login credentials. It uses
two users, two owned accounts/documents and one unassigned namespace. Tests
cover direct unfiltered reads, exact foreign ID queries, missing/invalid
credentials, forged workspace, transaction-local reset, membership revocation,
logout, expiry, protected identity/raw/audit tables, denied writes,
legacy isolation, same-key document indexing and two complete dbt rebuilds.

Unit suite: 29 passed, 18 DB-dependent skips in the implementation
environment (API plus selected RAG/benchmark tests). Migration statements
were executed with PostgreSQL 16.2's standalone backend and pgvector, using
built-in gen_random_uuid in place of the unavailable pgcrypto extension in
that temporary harness. Catalog policies and authorization helper results
were checked. dbt parse confirmed both post-hooks have transaction=true.
A standalone PostgreSQL backend does not reproduce a normal restricted login
and bypasses the RLS checks; the execution environment blocks server sockets.
Actual authenticated end-to-end RLS and dbt build tests are therefore
**unverified until you run them in Docker/CI**. Do not treat this as a
production-ready security review.

## macOS installation

1. Apply the code patch at repository root with git apply --check, then
   git apply. Inspect git diff before committing.
2. Stop API, RAG jobs and Dagster writing/loading tasks. Start only the DB.
3. Back up the current DB: `docker compose exec -T db pg_dump -U lifeos -d lifeos -Fc > lifeos-before-s72.dump`.
   Use your configured user/database if different. Do not commit the dump.
4. Verify migration 006 is already applied. For a fresh volume, apply
   002–006 before 007. Apply 007 exactly once:

```bash
docker compose exec -T db psql -v ON_ERROR_STOP=1 -1 -U lifeos -d lifeos \
  < database/migrations/007_workspace_isolation.sql
```

Migration requires the same trusted owner used by dbt. PostgreSQL roles
are cluster-wide: if a lifeos_tenant role already exists, stop and inspect
it rather than blindly rerunning or dropping roles. Do not use older code
to rebuild marts after applying 007. Keep clients offline during upgrade.

5. Set the tenant role password interactively (not in shell history):

```bash
docker compose exec db psql -U lifeos -d lifeos
```

```text
\password lifeos_tenant
\q
```

Add a URL with the URL-encoded password to your existing .env (keep your
identity URL too):

```dotenv
TENANT_DATABASE_URL=postgresql://lifeos_tenant:URL_ENCODED_PASSWORD@db:5432/lifeos
```

6. Rebuild and verify:

```bash
docker compose up -d --build api
docker compose --profile rag build rag
docker compose run --rm dbt build
docker compose config --quiet
```

7. Open http://localhost:8000/docs. Register/login (or use the existing
   Sprint 7.1 account), authorize with its bearer token, then use GET
   /v1/workspaces to find your workspace ID. Lists are initially empty.

### Add an owned synthetic account

In psql as the trusted admin:

```sql
\set ws 'PASTE_YOUR_WORKSPACE_UUID'
INSERT INTO public.accounts(account_name,account_type,workspace_id)
VALUES ('Synthetic Checking','checking', :'ws'::uuid)
RETURNING account_id;
```

Use that returned account UUID for the existing CSV importer:

```bash
python3 scripts/generate_sample_data.py --count 100
docker compose exec api python -m app.ingestion.cli /data/synthetic/transactions.csv \
  --account-id ACCOUNT_UUID --source demo --adapter lifeos
docker compose run --rm dbt build
```

For a synthetic document, replace WORKSPACE_UUID:

```bash
docker compose run --rm rag index /documents/sample.md \
  --source-key synthetic/sample --workspace-id WORKSPACE_UUID
```

The account and document metadata now appear in your selected workspace's
endpoints. Log in with a second synthetic user and verify the first workspace
returns 404. A foreign user should never see the account or document.

### Existing data: deliberate ownership assignment

Review legacy accounts/documents using admin psql; only assign a row whose
ownership you have independently confirmed. Never assign all rows to the
first registered user.

```sql
SELECT account_id, account_name FROM public.accounts WHERE workspace_id IS NULL;
SELECT document_id, source_key FROM public.rag_documents WHERE workspace_id IS NULL;
\set ws 'CONFIRMED_WORKSPACE_UUID'
\set aid 'CONFIRMED_ACCOUNT_UUID'
UPDATE public.accounts SET workspace_id=:'ws'::uuid
WHERE account_id=:'aid'::uuid AND workspace_id IS NULL
RETURNING account_id,workspace_id;
\set did 'CONFIRMED_DOCUMENT_UUID'
UPDATE public.rag_documents SET workspace_id=:'ws'::uuid
WHERE document_id=:'did'::uuid AND workspace_id IS NULL
RETURNING document_id,workspace_id;
```

Transactions and chunks inherit their parent's ownership without an update.
Owned rows disappear from the old legacy assistant. A document assignment
can fail on a duplicate workspace/source key; review the collision instead
of overwriting one document with another.

### Tests (disposable DB only)

```bash
docker compose exec -e RUN_TENANT_DB_TESTS=1 api \
  python -m pytest tests/test_workspace_unit.py tests/test_workspace_db.py -v
```

The dbt-specific test is skipped in the API container because it lacks the
dbt CLI and repository-wide project. GitHub Actions executes it with
RUN_TENANT_DBT_TESTS=1, plus the RAG namespace integration test. Set both
identity and tenant login URLs before running the local integration suite.
Run `docker compose exec -e RUN_DB_TESTS=1 api python -m pytest tests -v`
for the earlier test suite too. Inspect the GitHub Actions run before claiming
the sprint is complete. Never run integration tests against personal data.

Rollback: the migration changes schema and cluster roles, and ownership may
already be assigned. Treat rollback as an offline recovery from a verified
pre-migration backup (and review role state), not a blind DROP COLUMN.
Do not restore older application code on a migrated database and rebuild
unprotected marts.

## What remains

- Sprint 7.3: wire authenticated workspace context into G8 finance/doc tools,
  validate account selection, and expose assistant/analytics endpoints.
- Sprint 7.4: conversation state scoped to user and workspace.
- Sprint 7.5: security and operational hardening, including session cleanup,
  rate limiting, secret rotation, admin/runtime process separation, audit
  access, least-privilege ingestion workers, TLS and deployment gates.
- Sprint 8: frontend and initial private deployment. No public exposure now.

## Interview prompts

1. Why is authentication not authorization?
2. Why enforce policies in PostgreSQL rather than trust the LLM planner?
3. How do parent-scoped transactions/chunks prevent duplicated tenant identity?
4. Why is a source key unique by workspace, rather than globally?
5. Why can dbt table replacement remove policies, and why use a transactional
   post-hook?
6. Why does a workspace UUID alone not establish authorization?
7. What does the test suite prove, and what remains unverified until CI?

References: [PostgreSQL 16 row security](https://www.postgresql.org/docs/16/ddl-rowsecurity.html),
[PostgreSQL privileges](https://www.postgresql.org/docs/16/ddl-priv.html).
