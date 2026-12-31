# Sprint 7.3 — Authenticated assistant and analytics service

## Goal and prerequisites

Sprint 7.1 established identity. Sprint 7.2 authorized database reads by
workspace. This sprint turns the G8 planner from a legacy CLI into an
authenticated query API that returns deterministic financial and document
evidence for the selected workspace. The starting point is
`icearik/lifeos` branch `sprint-7-2` at
`9efa2ac2651663c2dce5dd255457fd41417bc343` (two successful CI runs observed).

Migration 007 must already be applied and the owned accounts/documents
must be assigned deliberately. **No migration 008 is needed.** Legacy
unassigned data remains invisible to the tenant service; no automatic
backfill or ownership transfer occurs.

## Architecture and trust boundaries

```mermaid
flowchart TD
  Client -->|Register/login, metadata| Identity[Identity API :8000]
  Identity -->|Expiring bearer token| Client
  Client -->|Token, workspace, question, optional account| Query[Query API :8001]
  Query -->|Validate session and membership| Scope[Restricted tenant DB connection]
  Query -->|Question + explicit months only| G8[G8 planner]
  G8 -->|Validated tool plan| Dispatch[Server-side scope binding]
  Dispatch -->|Local query embedding| Embedding[Local sentence transformer]
  Dispatch -->|Fixed SQL, read-only transaction| Scope
  Scope --> RLS[PostgreSQL RLS]
  RLS --> Marts[dbt financial marts]
  RLS --> Docs[pgvector documents/chunks]
  Query -->|Reauthorize; deterministic evidence| Client
  Admin[Trusted ingestion/dbt owner] --> Marts
  Admin --> Docs
```

Identity/admin remain on :8000. A second, opt-in query container listens
only on localhost :8001. It gets TENANT_DATABASE_URL and only the model
configuration fields it needs. No env_file, admin URL, identity URL,
raw document mount, or admin ingestion API routes are passed to it.
The service is non-root, drops capabilities and uses a separate model-cache
volume. An allowlisted Dockerfile-specific build context excludes data,
.env, Git history and database backups. A new service is a deliberate
process boundary, not merely a new router in the privileged container.

The original local API still has privileged credentials needed by older
local ingestion commands. This is not fully isolated production infrastructure.
Do not expose either API or PostgreSQL publicly.

## 1. Shared bearer dependency: app/auth.py

Extracts the existing HTTPBearer dependency from identity.py. It accepts a
bounded token, hashes it, and passes a digest only to the database helper.
It does not import app.config, app.database, or identity. Both API processes
use the same token format. The query process never needs password or
identity-table privileges. Migration 007 checks session expiry/membership.

## 2. HTTP schemas and routes: app/query_routes.py, app/query_main.py

POST /v1/workspaces/{workspace_id}/assistant/ask

```json
{
  "question": "Show my cashflow in 2026-01 and find the transfer policy",
  "account_id": "REPLACE_WITH_OWNED_ACCOUNT_UUID"
}
```

account_id is optional for document-only use. It is never inferred by the
model. All financial calls require a previously selected, accessible USD
account. Extra body keys are forbidden; question is a trimmed strict string
of 1–2000 characters. UUIDs and explicit YYYY-MM parameters are validated.
Every query response uses Cache-Control: no-store for handled responses.
Liveness is GET /health and is not a DB/model readiness probe.

Direct analytics routes (relative to the workspace prefix):

| Path | Parameters | Result |
| --- | --- | --- |
| /analytics/cashflow | account_id, month | income, expenses, net_cashflow, transfer_net |
| /analytics/spending | account_id, month | up to 20 expense categories |
| /analytics/compare | account_id, month, previous_month | two cashflows and net_change |

These GET routes reuse the fixed SQL tools and never call the LLM or embedding
model. Money values remain decimal strings, not floating-point approximations.
An empty mart returns no rows; dbt freshness still matters. Two equal months
are rejected for comparison. The assistant returns status evidence_rendered,
clarification_required, or abstained, with request_id, answer, citations,
evidence, and optional validated clarification/abstention decision.
Citations are request-local evidence IDs, not persistent conversation IDs.

## 3. Request orchestration: app/query_service.py

The pipeline is authorize -> plan -> validate -> execute -> reauthorize.
The helper opens new short-lived restricted connections:
- Preflight calls workspace_connection and require_account (if selected).
- The LLM runs outside a DB transaction.
- Every dispatch revalidates tool arguments; finance scope must match the
  selected account UUID, then the account is checked again using RLS and
  a parameterized workspace/account predicate.
- Document queries use the server's workspace UUID, not the planner's.
- A final authorization check precedes returning any result, including
  abstention/clarification. Revoked sessions/memberships or an account
  no longer owned must not receive previous tool evidence.
- Failed plans/tools never return partial evidence. Error details are
  sanitized; no model output, SQL errors or credentials are exposed.

Database snapshots are per statement (READ COMMITTED); multiple tools may
observe different committed versions or dbt refreshes. No long transaction
holds a PostgreSQL connection open across LLM inference. Revocation cannot
undo data already delivered, and a race after the final authorization check
still exists. For high-assurance atomic multi-tool snapshots consider a
short read transaction AFTER planning, with explicit reauthorization and
versioning in a subsequent sprint.

## 4. G8 compatibility and optional account: assistant_tools/agent.py

The frozen G8 prompt, action normalization, temporal grounding and policy
screen are unchanged. Legacy CLI still requires account_id. The new API
allows None explicitly via allow_missing_account=True. Document-only plans
work without an account; a financial/hybrid plan lacking an account raises
account_required before any tool dispatch. No dummy UUID or inferred account.
Existing planner benchmark behavior for supplied accounts is preserved.

G8 identifies execute, clarify or abstain. It is not an authorization boundary.
Authorization is separately enforced by fixed SQL, scope checks and RLS.
Planner receives only the user question and explicit month context, never
application-injected workspace/account IDs, bearer tokens, retrieved evidence
or account totals. The user can still type sensitive details into the question.
Remote HTTPS planner use requires LIFEOS_ALLOW_REMOTE_PLANNER=true.
The default local planner has a per-attempt timeout (1–30 seconds) and
inherits bounded retry behavior from Sprint 6. There is not yet an end-to-end
request deadline, streaming cancellation or concurrency/rate limiting.

## 5. RAG and deterministic SQL: rag/core.py, assistant_tools/tools.py

prepare_query computes a PreparedQuery (vector string + embedding model name)
outside the SQL transaction. retrieve_prepared performs the tenant-filtered
pgvector retrieval once inside the verified read-only connection; both
workspace and vector are bound parameters. retrieve remains a wrapper for
legacy callers. The service lazily initializes one local embedding model per
worker and serializes encoding with a lock. Cold model download/initialization
can be slow; the model cache volume persists between restarts.

execute now accepts trusted workspace_id and prepared_query keyword arguments.
The prior legacy calls default to the NULL namespace. The real retrieval still
uses top-4 cosine matches and the existing similarity threshold. The vector
model must match the model used to index the documents.

Financial tools continue to query the same two dbt marts; no LLM-generated SQL
or new grants. The renderer returns evidence directly, including unverified
document excerpts. Treat excerpts as untrusted text in any downstream UI.

## 6. CI and tests

The workflow validates the assistant Compose profile and the exact rendered
query environment keys, keeps the identity/tenant/ingestion/dbt/Dagster/RAG
checks, and adds:
- tests/test_query_api.py exercises actual HTTP schemas, G8 validation,
  tool SQL construction, fake planner/DB/embedding, hybrid/doc-only,
  no-account rejection, injected scope, no dispatch, auth failures,
  revocation, partial evidence suppression, deterministic analytics,
  remote opt-in and import without privileged config.
- tests/test_query_api_db.py runs actual Sprint 7.1 login, tenant connections
  and RLS, on two owned workspaces and a legacy namespace. It builds dbt,
  seeds distinct financial amounts and pgvector contents, verifies finance,
  docs and hybrid responses, wrong workspace/account/legacy rejection,
  revoked token during inference, privileged URL rejection.

Local implementation verification: 93 selected non-DB tests passed,
16 DB-dependent tests skipped in that run; then 10 live DB tests passed
against PostgreSQL 16.2 and pgvector 0.6.2 with actual SCRAM login and dbt
rebuilds. The local temporary packaged server lacked pgcrypto; the harness
omitted only the extension declaration, using PostgreSQL 16's built-in
gen_random_uuid. Repository migrations were not changed. CI still uses the
full pgvector Docker image and unchanged migrations. Actual model inference,
Docker image build/running the service and the updated GitHub Actions
workflow are not verified here. The new tests inject deterministic model
and embedding responses; they measure isolation, not LLM quality.

## macOS setup

From a clean checkout of sprint-7-2 (or a branch containing the same code),
apply the Sprint 7.3 Git patch with git apply --check, then git apply.
Do not force if prerequisites are missing.

Ensure your existing .env contains IDENTITY_DATABASE_URL and
TENANT_DATABASE_URL with their restricted role credentials. Keep the
previous DATABASE_URL for legacy local ingestion. Add or retain your
existing local OpenAI-compatible planner settings:

```dotenv
LIFEOS_LLM_ENDPOINT=http://host.docker.internal:11434/v1/chat/completions
LIFEOS_LLM_MODEL=qwen2.5:7b
LIFEOS_QUERY_LLM_TIMEOUT=20
LIFEOS_ALLOW_REMOTE_PLANNER=false
```

Example model is the Qwen version used in Sprint 6. Use the exact model name
available on your Ollama host. Start your existing local Ollama server and
verify it is reachable from Docker Desktop; no need to expose Ollama publicly.
If necessary run ollama pull qwen2.5:7b. For a slower CPU or model you can
increase timeout to 30; if still timing out use a faster local model or
debug the endpoint. Do not silently use remote inference.

```bash
docker compose up -d --build db api
docker compose run --rm dbt build
docker compose --profile assistant up -d --build query-api
curl -fsS http://localhost:8001/health
```

Open http://localhost:8000/docs and log in using a synthetic account.
Execute GET /v1/workspaces and
GET /v1/workspaces/{workspace_id}/accounts to obtain workspace/account IDs.
If there are no owned accounts/documents, follow Sprint 7.2's explicit
ownership setup and index a synthetic file using the workspace-aware CLI.
The sample generator produces data starting January 2026; rebuild dbt after
ingesting.

Open http://localhost:8001/docs, click Authorize, enter the same bearer token
(without the Bearer prefix in Swagger), and try:
1. POST assistant/ask: "Show my 2026-01 cashflow", selected account_id.
2. POST assistant/ask: "Find the transfer policy", omit account_id.
3. GET analytics/cashflow, account_id and month=2026-01.
4. GET analytics/compare, month=2026-02, previous_month=2026-01.
5. Register/login as a second synthetic user, then try the first workspace or
   account UUID; expect 404. Logout and retry; expect 401.

Failures: 401 invalid/missing/expired/revoked session; 404 unknown or
inaccessible workspace/account; 422 request error or select a financial
account; 502 invalid planner plan/output; 503 DB/model unavailable or tool
failure. An authorized unsupported question is a 200 abstained response.

Inspect logs if needed (no access-log questions or tokens in query container):

```bash
docker compose logs --tail=100 query-api
docker compose --profile assistant config --quiet
```

Run the deterministic test suite locally from a root Python 3.12 virtualenv
with requirements installed; non-DB tests do not require a model server.
From a disposable migrated DB, enable the real query integration test with
the same DBT settings as CI. Never run fixture insertion/cleanup against
personal data.

```bash
PYTHONPATH=.:apps/api DATABASE_URL=postgresql://unused \
  python3 -m pytest tests/test_query_api.py -v
```

On CI the integration test uses real restricted database logins, the existing
migration/identity/tenant/dbt setup and deterministic planner and embeddings.

## Limitations and next steps

Sprint 7.4 introduces conversation persistence and explicit clarification
continuations scoped to user and workspace. This sprint is intentionally
stateless, so follow-up context is not remembered. Sprint 7.5 will address
stronger process/secret separation for identity/admin, rate limits, request
deadlines, safe logs/telemetry, dependency pinning, credential rotation,
TLS, deployment, and other release gates. No public uploads or production
financial data yet.

Interview talking points:
- Control plane vs. data plane: the LLM proposes a bounded action but never
  determines authorization or writes SQL.
- Why authenticate before inference and reauthorize before release?
- Why embed before opening a read-only DB transaction?
- Why separate query API credentials from privileged ingestion?
- Why test two actual tenants, identical source keys and different values?
- Why report live DB isolation separately from model accuracy?
