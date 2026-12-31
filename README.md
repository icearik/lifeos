# LifeOS — Personal Intelligence Platform

**A personal data platform that transforms fragmented personal information into reliable analytics and, eventually, AI-powered insights.**

LifeOS is an incremental engineering project spanning **data engineering, backend development, and AI engineering**. Its first vertical slice is personal-finance CSV ingestion and analytics, developed with **synthetic data**. The longer-term vision includes document retrieval, grounded AI assistance, and a personal dashboard.

> **Project status (Sprint 7.2):** LifeOS now includes the identity foundation and a tenant-isolation implementation for accounts, transactions, documents, and two analytical marts. Validate the new migration and PostgreSQL/CI tests before treating it as ready. The platform remains local-only; no public assistant or upload endpoint yet.

## Architecture

```mermaid
flowchart LR
    Dagster[Dagster: scheduled/manual pipeline] --> Adapter
    Dagster -. triggers dbt build .-> Core
    CSV[Financial CSV files] --> Adapter
    Adapter --> Raw[(PostgreSQL raw_transactions)]
    Adapter --> Tx[(PostgreSQL transactions)]
    Adapter --> Audit[(ingestion_runs)]
    Tx --> Staging[dbt staging models]
    Audit --> Staging
    Accounts[(accounts)] --> Staging
    Staging --> Core[dim_accounts / fct_transactions]
    Core --> Marts[Monthly cashflow / Category spending]
    Staging --> Recon[Ingestion reconciliation]
    Marts -. future .-> Assistant[AI assistant / dashboard]
    Docs[Documents] -. future .-> RAG[Document retrieval / RAG]
    RAG -. future .-> Assistant
```

The pipeline separates **ingestion** (validated and auditable source loading) from **transformation** (tested, reusable analytical models). Sprint 4 uses Dagster to coordinate CSV ingestion, dbt transformations/tests, and reconciliation. Standalone Sprint 3 dbt commands remain available.

## Tech stack

| Component | Technology | Introduced |
| --- | --- | --- |
| Backend and health endpoints | Python 3.12, FastAPI | Sprint 1 |
| Database and access | PostgreSQL 16, psycopg | Sprint 1 |
| Local development | Docker Compose | Sprint 1 |
| Tests and CI | pytest, GitHub Actions | Sprint 1; expanded every sprint |
| CSV ingestion and validation | Python, `csv`, `Decimal`, SHA-256 | Sprint 2 |
| Source-aware identity and audit hardening | PostgreSQL migrations, advisory locks | Sprint 2.1 |
| Analytical transformations | dbt Core + dbt-postgres | Sprint 3 |
| Orchestration | Dagster (jobs, retries, opt-in daily schedule) | Sprint 4 |
| Document retrieval | Local embeddings, pgvector, cited extractive responses | Sprint 5 |
| LLM synthesis and analytical tools | Guarded generation and tool calling | Sprint 6 |
| Identity and tenant reads | Opaque sessions, workspace ownership, PostgreSQL RLS | Sprints 7.1–7.2 |
| Web experience | Dashboard and conversational UI | Planned Sprint 8 |

## Repository structure

```text
lifeos/
├── apps/api/
│   ├── app/
│   │   ├── ingestion/
│   │   │   ├── core.py           # Validation, audit, idempotency, atomic imports
│   │   │   └── cli.py            # CSV import command
│   │   ├── main.py
│   │   ├── config.py
│   │   └── database.py
│   └── tests/                    # Unit and database integration tests
├── database/
│   ├── init/001_schema.sql
│   └── migrations/
│       ├── 002_ingestion.sql
│       └── 003_ingestion_hardening.sql
├── dbt/
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── models/
│   │   ├── staging/
│   │   ├── core/
│   │   └── marts/
│   ├── macros/
│   └── tests/
├── orchestration/                  # Dagster jobs, schedule, and tests
├── infra/dagster/Dockerfile
├── infra/dbt/Dockerfile
├── scripts/generate_sample_data.py
├── rag/                           # Local document indexing and retrieval
├── infra/rag/Dockerfile
├── compose.yaml
├── .github/workflows/ci.yml
├── docs/sprints/               # Historical sprint implementation guides
└── README.md
```

The unified `compose.yaml` includes the API test, script, and synthetic CSV mounts. Separate sprint Compose overlays are no longer required.

## Getting started (macOS)

**Prerequisites:** Git, Docker Desktop with Compose, and optionally Python 3.12 for local scripts. Configure the existing repository's `.env` as required by `compose.yaml`; never commit secrets.

### 1. Start the API and PostgreSQL

```bash
docker compose up -d --build
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/db
```

API docs: http://127.0.0.1:8000/docs

### 2. Apply database migrations

**For an existing Sprint 1 database**, apply migrations in order. First back up any data you want to keep:

```bash
docker compose exec -T db pg_dump -U lifeos -d lifeos -Fc > lifeos-backup.dump

docker compose exec -T db psql -v ON_ERROR_STOP=1 -1 -U lifeos -d lifeos \
  < database/migrations/002_ingestion.sql

docker compose exec -T db psql -v ON_ERROR_STOP=1 -1 -U lifeos -d lifeos \
  < database/migrations/003_ingestion_hardening.sql
```

**Do not reapply a migration blindly** if it has already run. These are SQL scripts, not a version-tracked migration framework. Check the database schema and your migration history first. `001_schema.sql` initializes a **new** PostgreSQL volume; changing that file does not update existing volumes. Sprint 3 requires no additional SQL migration.

### 3. Generate and ingest synthetic transactions

```bash
python3 scripts/generate_sample_data.py --count 1000

docker compose exec -T db psql -U lifeos -d lifeos -Atc \
  "INSERT INTO accounts(account_name,account_type) VALUES ('Demo Checking','checking') RETURNING account_id;"
```

Copy the UUID printed above, then run (the unified Compose file mounts `data/synthetic` at `/data/synthetic` in the API container):

```bash
docker compose exec api python -m app.ingestion.cli \
  /data/synthetic/transactions.csv \
  --account-id YOUR_UUID --source demo --adapter lifeos
```

Repeat the import to confirm it is **skipped** rather than duplicated. The `lifeos` adapter expects the generated CSV layout; `simple_bank` accepts `Transaction ID,Date,Description,Amount` with ISO dates and signed USD amounts.

### 4. Build analytics with dbt

```bash
docker compose up -d db

docker compose \
  --profile analytics build dbt

docker compose \
  run --rm dbt debug

docker compose \
  run --rm dbt build
```

The `dbt build` command builds models **and** runs their tests. Run it again after new imports because the analytics marts are materialized as tables.

### 5. Inspect results

```bash
docker compose exec db psql -U lifeos -d lifeos -c \
  'SELECT * FROM analytics.mart_monthly_cashflow ORDER BY transaction_month DESC LIMIT 10;'

docker compose exec db psql -U lifeos -d lifeos -c \
  'SELECT * FROM analytics.mart_spending_by_category ORDER BY transaction_month DESC, spending_total DESC LIMIT 10;'

docker compose exec db psql -U lifeos -d lifeos -c \
  'SELECT * FROM analytics.mart_ingestion_reconciliation ORDER BY started_at DESC LIMIT 10;'
```

Stop services without deleting database data:

```bash
docker compose down
```

### 6. Run Sprint 4 orchestration

Build and start Dagster (local UI only, port 3000):

```bash
docker compose --profile orchestration up -d --build db dagster
```

Open http://127.0.0.1:3000 and launch `lifeos_pipeline` using this run configuration (replace UUID):

```yaml
ops:
  ingest_transactions:
    config:
      file_path: /data/synthetic/transactions.csv
      account_id: REPLACE_WITH_EXISTING_ACCOUNT_UUID
      source_name: demo
      adapter_name: lifeos
```

The run executes ingestion, `dbt build` (including dbt tests), then checks that the ingestion run is reconciled. A repeat of the exact file skips duplicate inserts but still rebuilds analytics and verifies reconciliation. Dagster run/event history persists in the named `dagster_state` Docker volume. The schedule is **stopped by default**; set `LIFEOS_SCHEDULE_FILE`, `LIFEOS_SCHEDULE_ACCOUNT_ID`, `LIFEOS_SCHEDULE_SOURCE` (and optionally `LIFEOS_SCHEDULE_ADAPTER`) before enabling `daily_finance_import` in the UI. The daily schedule uses the container's configured timezone (UTC by default) and reprocesses a fixed file path, not a directory of new files.

For a direct local run without the UI:

```bash
docker compose --profile orchestration run --rm dagster \
  dagster job execute -m lifeos_orchestration.definitions -j lifeos_pipeline \
  --config /workspace/orchestration/run_config.example.yaml
```

Copy the example YAML and replace the placeholder UUID before executing. For local Python unit tests, set `PYTHONPATH=.:apps/api:orchestration` and run `python -m pytest orchestration/tests -v` after installing orchestration requirements.

## Compose commands (unified configuration)

All services are defined in `compose.yaml`. PostgreSQL and FastAPI start by default;
analytics and orchestration use opt-in profiles.

```bash
# PostgreSQL + API
docker compose up -d --build

# One-off dbt command (the analytics profile is selected automatically)
docker compose run --rm dbt build

# Dagster UI + database (Dagster stays opt-in)
docker compose --profile orchestration up -d --build db dagster

# Validate merged configuration
docker compose config --quiet
```

Sprint implementation guides: [Sprint 2](docs/sprints/sprint-02.md),
[Sprint 2.1](docs/sprints/sprint-02-1.md),
[Sprint 3](docs/sprints/sprint-03.md), and
[Sprint 4](docs/sprints/sprint-04.md), and [Sprint 5](docs/sprints/sprint-05.md).

## Sprint history

### Sprint 1 — Foundation

**Goal:** Establish a reproducible development and testing environment.

- FastAPI API with `/health` and `/health/db` endpoints.
- PostgreSQL schema with `accounts`, `ingestion_runs`, `raw_transactions`, and `transactions`.
- Docker Compose services, deterministic synthetic CSV generator, pytest tests, and GitHub Actions CI.
- UUID identifiers, `NUMERIC(18,2)` for money, and JSONB raw payloads for lineage.

**Boundary:** Sample data generation did not yet load data into the database.

### Sprint 2 — Atomic CSV ingestion

**Goal:** Import source records safely, consistently, and without duplicate financial transactions.

- Two adapters: `lifeos` and `simple_bank`.
- Validation for required columns, stable IDs, ISO dates, currency, amount precision, transaction types, and signs.
- SHA-256 file fingerprints; repeated-file skips and existing-ID conflict checks.
- Raw JSONB and normalized inserts committed in one transaction; audit runs track completion or failure.
- Session advisory locks serialize imports for the same account/source.
- Unit and integration tests; CI adds ingestion coverage.

**Limits:** USD only, files up to 10 MiB and 100,000 rows, no public upload endpoint, and no automatic corrections.

### Sprint 2.1 — Ingestion hardening

**Goal:** Correct identity assumptions and make failures observable.

- Transaction identity changes from `(account_id, source_transaction_id)` to `(account_id, source_name, source_transaction_id)`.
- Migration `003_ingestion_hardening.sql` backfills source names using raw-record and ingestion-run lineage; unknown lineage becomes `legacy` for review.
- Completed-file idempotency additionally considers adapter name and version.
- Failed audit coverage expands to missing accounts, missing files, invalid adapters, and validation failures when PostgreSQL is reachable.
- More comprehensive source-conflict comparisons and concurrency/integration tests.
- CI applies migrations 001–003 and runs the expanded Python suite.

**Migration caution:** Historical imports did not store adapter identity. The migration labels historical runs `lifeos`; review and correct any known `simple_bank` runs before replay. Back up the database first.

### Sprint 3 — dbt analytics engineering

**Goal:** Convert normalized transactions into tested analytical datasets.

| Model | Grain / purpose |
| --- | --- |
| `stg_accounts` | One row per account |
| `stg_transactions` | One row per normalized transaction |
| `stg_ingestion_runs` | One row per ingestion attempt |
| `dim_accounts` | One row per account dimension |
| `fct_transactions` | One row per transaction; stable `transaction_id` |
| `mart_monthly_cashflow` | Account × currency × month; income, expense magnitude, signed net cash flow |
| `mart_spending_by_category` | Account × currency × month × expense category |
| `mart_ingestion_reconciliation` | One row per completed run; compares loaded counts to raw/normalized lineage |

- Staging models isolate raw schema details; facts and dimensions support reusable analytics.
- Transfers are excluded from income/expense-based net cash flow.
- dbt source/schema tests and custom SQL assertions check transaction signs and aggregate consistency.
- Separate PostgreSQL schemas: `staging` and `analytics`.
- GitHub Actions loads synthetic transactions through the **real importer**, then runs `dbt build`.

**Limits:** Batch processing only; this is not a balance ledger or a complete savings-rate model. Reconciliation checks newly inserted records, not full source-file replay completeness.

### Sprint 4 — Dagster batch orchestration

**Goal:** Run the complete ingestion-to-analytics pipeline as a single observable, repeatable job.

- `lifeos_pipeline` has three ordered operations: import a CSV with the Sprint 2.1 importer, run `dbt build` (models and data tests), then check the completed ingestion run in the reconciliation mart.
- A failed import prevents downstream transformations; a dbt failure stops reconciliation. dbt receives one retry. Ingestion does **not** retry automatically because invalid files and business conflicts are not transient.
- The exact-file idempotency rules from Sprint 2.1 remain in force; rerunning the job is safe for unchanged files.
- Dagster UI provides per-run status, step logs, and execution history; a named Docker volume preserves local Dagster state across container restarts.
- An opt-in daily schedule is defined but **disabled by default**; it requires an explicit account ID and a file path in environment variables.
- CI executes orchestration unit tests and a real two-run PostgreSQL + dbt integration scenario with 100 synthetic transactions.

**Limits:** This is local batch orchestration, not a production deployment. The schedule processes one configured file path; it does not discover files or backfill historical periods. There is no external alerting, secret vault, or multi-user authorization. Dagster is exposed only on localhost by default.

## Testing and continuous integration

### Local Python tests

```bash
docker compose exec -e RUN_DB_TESTS=1 api pytest tests/ -v
```

The unified Compose file mounts the API tests and scripts for local development. For local non-container tests, configure `DATABASE_URL`, `RUN_DB_TESTS=1`, and `PYTHONPATH` appropriately.

### GitHub Actions

**The workflow is updated in every sprint that changes build or test requirements.** The Sprint 4 `.github/workflows/ci.yml` replaces the previous workflow; do not stack old versions.

The Sprint 4 CI pipeline:

1. Starts PostgreSQL 16 and applies schema 001 and migrations 002–003.
2. Runs API/ingestion unit and database integration tests.
3. Runs Dagster unit tests for dependency order, skips, failures, and retry behavior.
4. Generates 100 synthetic transactions and runs the **real Dagster job** to ingest, build dbt models/tests, and reconcile.
5. Runs the same job again and checks that no additional transactions were inserted.

**Verification:** A workflow definition is not proof of a passing build. Check the latest GitHub Actions run before treating a sprint as complete.

## Design principles and engineering trade-offs

- **Correctness before intelligence:** AI insights must be grounded in tested data.
- **Atomic ingestion:** Failed imports cannot leave half-loaded financial records.
- **Idempotency at two levels:** Exact files are deduplicated by fingerprint and adapter; source transaction IDs prevent duplicates across overlapping files.
- **Traceability:** Raw JSONB payloads and run IDs link normalized records to their origin, though unchanged repeat observations are not all retained.
- **Explicit business semantics:** Expense totals are positive magnitudes; cash flow is signed; transfers are excluded from income and expenses.
- **Privacy by design:** Use synthetic data; keep `.env`, dumps, and personal exports out of Git.

## Roadmap

| Sprint | Scope | Status |
| --- | --- | --- |
| 1 | FastAPI, PostgreSQL, Docker, synthetic generator, tests, CI | Implemented in project patches |
| 2 | CSV ingestion, validation, atomicity, file idempotency | Implemented in project patches |
| 2.1 | Source identity, adapter versioning, audit hardening, integration tests | Implemented in project patches |
| 3 | dbt staging, dimensional models, finance marts, reconciliation, CI | Implementation provided; validate locally/CI |
| 4 | Dagster job, retry, opt-in daily schedule, run history, end-to-end CI | Implementation provided; validate locally/CI |
| 5 | Local document ingestion, embeddings, vector retrieval, citation plumbing tests | Implementation provided; verify locally/CI |
| 6 | Guarded AI analytical tools, grounded Q&A, personal briefings | Implemented; verify locally/CI |
| 7.1 | Authentication and workspaces | Implemented; verify locally/CI |
| 7.2 | Workspace ownership, RLS, scoped document indexing, protected reads | Implementation provided; verify locally/CI |
| 7.3–7.5 | Authenticated assistant API, conversations, security hardening | Planned |
| 8 | Web UI and initial deployment | Planned |

## Known limitations and future hardening

- Ingestion assumes caller-supplied, trustworthy source names; production requires a controlled source registry.
- CSV ingestion buffers files in memory; large files will need streaming or batching.
- Database outages cannot be audited to the same unavailable database; use external monitoring for operational coverage.
- Invalid rows reject the file as a whole; there is no row-level quarantine.
- Original files are not stored in immutable object storage; not every repeated observation has its own raw record.
- Source corrections require an explicit versioning/reversal policy.
- Dagster refreshes dbt models after imports only when its job runs; direct ingestion outside Dagster still requires a separate dbt build.
- Tenant RLS now protects restricted read roles; admin ingestion and dbt still bypass RLS, so keep those credentials and services private. Public API deployment remains blocked.

## Security

LifeOS is a **local-development project**, not a production-ready financial application. Do not expose the API, PostgreSQL, or analytics schemas to the public internet without authentication, authorization, secrets management, transport security, and operational safeguards. Do not commit real bank exports, `.env` files, or database backups.

---

**Current focus:** Verify Sprint 7.2 migration, cross-workspace isolation, and dbt policy persistence; then integrate the authenticated assistant in Sprint 7.3.


## Sprint 5 — Document retrieval

Sprint 5 adds local Markdown/text indexing with SHA-256 idempotency, overlapping chunks, sentence-transformer embeddings, pgvector cosine retrieval, cited extractive passages, and deterministic CI integration tests. This is not yet LLM-generated RAG synthesis. See [Sprint 5 guide](docs/sprints/sprint-05.md).

```bash
docker compose up -d db
docker compose exec -T db psql -v ON_ERROR_STOP=1 -1 -U lifeos -d lifeos < database/migrations/004_documents.sql
docker compose run --rm rag index /documents/sample.md --source-key synthetic/sample
docker compose run --rm rag ask 'How are transfers counted?'
```

Use synthetic documents only. The RAG service is opt-in with `--profile rag`; the PostgreSQL image now includes pgvector.

## Sprint 5.1 — Retrieval evaluation and optional grounded synthesis

- `rag.evaluation` computes labeled source hit rate@k, MRR@k, and query latency using real embeddings and pgvector.
- `rag.synthesis` optionally calls an explicitly configured OpenAI-compatible chat endpoint; no remote generation is enabled by default.
- Responses require in-range evidence citation IDs and otherwise abstain; generated text is **not independently fact-checked** (`generated_unverified`).
- Guide: [Sprint 5.1 hardening](docs/sprints/sprint-05-hardening.md).
- Run `docker compose run --rm rag python -m rag.eval_cli /workspace/tests/semantic_cases.example.json` after indexing the sample document.
- Run `docker compose run --rm rag ask "How are transfers counted?" --generate` only after explicitly configuring a local or trusted HTTPS LLM endpoint.


## Sprint 5.1 — Expanded semantic benchmark

50 labeled questions across eight synthetic documents; see [benchmark guide](docs/sprints/sprint-05-benchmark.md). CI checks dataset integrity and metric logic. Run the real model benchmark locally.


## Sprint 6 — Financial assistant

Read-only fixed SQL tools, bounded LLM planning, cited tool results and offline monthly briefings. See [Sprint 6 guide](docs/sprints/sprint-06.md). Generated claims remain unverified.

## Sprint 6.1 — Hardening

See [hardening guide](docs/sprints/sprint-06-hardening.md). Assistant requires a restricted database login; answers render tool evidence directly.

## Sprint 6.2 — Planner optimization

See [optimization guide](docs/sprints/sprint-06-optimization.md). JSON mode, trusted scope injection and diagnostic benchmark modes E0–E4.

## Sprint 6.3 — Generalization

See [readiness guide](docs/sprints/sprint-06-readiness.md). Sprint 6.2 E4 measured 96% exact accuracy on 50 development cases; held-out results pending.

## Sprint 6.4 — Planner generalization

See [experiment guide](docs/sprints/sprint-06-generalization.md). G0 baseline: 69% exact, 48.57% recall on 100 development cases. New results pending.

## Sprint 6.4.1 — Corrective validation

G6 isolates validation fixes; G7 adds prompt changes. See [replay guide](docs/sprints/sprint-06-corrective.md). Results pending.

## Sprint 6.5 — Frozen G6 planner

Action-based assistant: explicit dates → G6 JSON planner → action-aware normalization → scope/date/tool validation → read-only tools → deterministic evidence rendering. G6 development benchmark: 93% exact, 100% validity, 95.71% recall, 73.33% unsupported abstention; live/replay provenance unconfirmed. Fresh synthetic benchmark results pending. See [finalization guide](docs/sprints/sprint-06-finalization.md).

## Sprint 6.5.1 — Request policy screening

G8 defaults to G6 plus conservative English imperative-clause screening. Not an authorization boundary. Historical final G6: 92% exact, 89% arguments, 98% validity, 97.14% precision/recall, 66.67% unsupported abstention, one adversarial execute decision, p95 2.275s. See [policy guide](docs/sprints/sprint-06-policy.md). G8 results pending.


## Sprint 7.1 — Identity foundation
Local registration, Argon2id password hashing, opaque expiring sessions and personal workspaces. See [setup and limits](docs/sprints/sprint-07-1.md). G8 live synthetic benchmark: 93% exact, 90% arguments, 98% validity, 98.55% precision, 97.14% recall, 66.67% unsupported abstention, zero adversarial execute decisions. Financial tenant isolation and public deployment remain pending.

## Sprint 7.2 — Tenant isolation

See [Sprint 7.2 implementation and walkthrough](docs/sprints/sprint-07-2.md).
Apply migration `007_workspace_isolation.sql` after 006 (backup first), set a
password for the new restricted `lifeos_tenant` role, and configure
`TENANT_DATABASE_URL` in your existing `.env`. Rebuild API and RAG, then run
`docker compose run --rm dbt build`. All earlier migrations 001–006 remain
required. Fresh volumes still initialize 001 only; apply 002–007 in order.

- Accounts and documents own a nullable workspace FK; transactions/chunks inherit
  ownership through their parents. Unassigned pre-existing data stays invisible
  to authenticated users until a trusted operator explicitly assigns it.
- Tenant context binds the server-hashed bearer session and requested workspace
  inside a read-only transaction. PostgreSQL checks expiry and active membership.
  Both new endpoints require a valid session and return 404 for inaccessible
  workspaces: `GET /v1/workspaces/{workspace_id}/accounts` and
  `GET /v1/workspaces/{workspace_id}/documents`.
- The old assistant login reads only unassigned synthetic/legacy documents and
  finance marts. Both finance marts re-install RLS policies in dbt post-hooks.
  Raw ingestion/audit data, identity tables, and ungranted dbt models remain
  inaccessible to the tenant role.
- Trusted document indexing supports `--workspace-id UUID`; source keys are
  unique per workspace, including a separate NULL legacy namespace. Existing
  RAG CLI and evaluation default to the legacy namespace.
- CI applies migration 007, tests real tenant logins, session revocation,
  cross-tenant reads, context reset, denied writes, and two complete dbt builds.
  The old tests and earlier CI jobs remain enabled.

**No public deployment yet:** the local API process still has admin/identity
credentials, public uploads and member management are absent, and the AI
assistant is not wired to the new role. Use synthetic data until release gates
pass. Do not use the old assistant CLI to access owned data.
