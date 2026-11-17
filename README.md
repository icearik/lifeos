# LifeOS — Personal Intelligence Platform

**A personal data platform that transforms fragmented personal information into reliable analytics and, eventually, AI-powered insights.**

LifeOS is an incremental engineering project spanning **data engineering, backend development, and AI engineering**. Its first vertical slice is personal-finance CSV ingestion and analytics, developed with **synthetic data**. The longer-term vision includes document retrieval, grounded AI assistance, and a personal dashboard.

> **Project status (Sprint 3):** Sprints 1, 2, and 2.1 have implementation patches; Sprint 3 adds dbt analytics models and CI integration. Features below describe code delivered in these sprints, **not a claim that your local deployment or GitHub Actions have passed verification**. Sprints 4–7 remain planned.

## Architecture

```mermaid
flowchart LR
    CSV[Financial CSV files] --> Adapter[Python adapters & validation]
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

The pipeline separates **ingestion** (validated and auditable source loading) from **transformation** (tested, reusable analytical models). Sprint 3 transformations are batch-based; rerun `dbt build` after new imports.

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
| Orchestration | Dagster | Planned Sprint 4 |
| Retrieval and AI | Embeddings, RAG, LLM tools | Planned Sprints 5–6 |
| Web experience | Dashboard and conversational UI | Planned Sprint 7 |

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
├── infra/dbt/Dockerfile
├── scripts/generate_sample_data.py
├── compose.yaml
├── compose.sprint3.yaml
├── .github/workflows/ci.yml
└── README.md
```

The Sprint 2 patch also supplies `compose.sprint2.override.yaml` for local bind mounts. If using it, copy or merge it into `compose.override.yaml` without dropping any existing overrides.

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

Copy the UUID printed above, then run (assuming the Sprint 2 bind mount exposes `data/synthetic` as `/data/synthetic` in the API container):

```bash
docker compose exec api python -m app.ingestion.cli \
  /data/synthetic/transactions.csv \
  --account-id YOUR_UUID --source demo --adapter lifeos
```

Repeat the import to confirm it is **skipped** rather than duplicated. The `lifeos` adapter expects the generated CSV layout; `simple_bank` accepts `Transaction ID,Date,Description,Amount` with ISO dates and signed USD amounts.

### 4. Build analytics with dbt

```bash
docker compose -f compose.yaml -f compose.sprint3.yaml up -d db

docker compose -f compose.yaml -f compose.sprint3.yaml \
  --profile analytics build dbt

docker compose -f compose.yaml -f compose.sprint3.yaml \
  run --rm dbt debug

docker compose -f compose.yaml -f compose.sprint3.yaml \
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

## Testing and continuous integration

### Local Python tests

```bash
docker compose exec -e RUN_DB_TESTS=1 api pytest tests/ -v
```

If tests or scripts aren't mounted into the container, rebuild the API image and verify `scripts` is importable. For local non-container tests, configure `DATABASE_URL`, `RUN_DB_TESTS=1`, and `PYTHONPATH` appropriately.

### GitHub Actions

**The workflow is updated in every sprint that changes the build or test requirements.** The Sprint 3 `.github/workflows/ci.yml` is the current replacement workflow; do not stack older workflow versions on top of it.

The Sprint 3 CI pipeline:

1. Starts PostgreSQL 16.
2. Applies initial schema `001_schema.sql`, then migrations `002_ingestion.sql` and `003_ingestion_hardening.sql`.
3. Runs Python unit and database integration tests.
4. Generates synthetic transactions and loads a fixture through the production ingestion code path.
5. Runs `dbt build`, which builds analytics models and executes dbt tests.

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
| 4 | Dagster orchestration, retries, scheduling, backfills, observability | Planned |
| 5 | Document ingestion, embeddings, retrieval, evaluated RAG | Planned |
| 6 | Guarded AI analytical tools, grounded Q&A, personal briefings | Planned |
| 7 | Authentication, user workspaces, dashboard, conversational UI | Planned |

## Known limitations and future hardening

- Ingestion assumes caller-supplied, trustworthy source names; production requires a controlled source registry.
- CSV ingestion buffers files in memory; large files will need streaming or batching.
- Database outages cannot be audited to the same unavailable database; use external monitoring for operational coverage.
- Invalid rows reject the file as a whole; there is no row-level quarantine.
- Original files are not stored in immutable object storage; not every repeated observation has its own raw record.
- Source corrections require an explicit versioning/reversal policy.
- dbt models are batch-rebuilt and do not refresh automatically after ingestion.
- The database does not yet implement tenant-scoped authorization; do not expose financial data through a public API.

## Security

LifeOS is a **local-development project**, not a production-ready financial application. Do not expose the API, PostgreSQL, or analytics schemas to the public internet without authentication, authorization, secrets management, transport security, and operational safeguards. Do not commit real bank exports, `.env` files, or database backups.

---

**Current focus:** Validate Sprint 3 end-to-end (ingestion → dbt → analytics tests → GitHub Actions) before implementing Dagster orchestration in Sprint 4.
