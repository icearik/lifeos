# LifeOS — Personal Intelligence Platform

**A personal data platform designed to turn fragmented everyday data into reliable analytics and, eventually, actionable AI-powered insights.**

LifeOS is a portfolio and engineering project combining **data engineering**, **backend development**, and **AI engineering**. The long-term goal is to ingest personal data from multiple sources, build trustworthy analytical datasets, and provide a conversational assistant that can answer questions using both structured metrics and retrieved documents.

> **Project status:** Sprint 2 — CSV ingestion implementation added to the Sprint 1 foundation. Database migration and end-to-end tests must be run in your environment before considering Sprint 2 verified. Roadmap items beyond Sprint 2 remain planned.

## Why LifeOS?

Personal information is scattered across bank exports, spreadsheets, calendars, notes, and other services. LifeOS aims to provide one extensible system for collecting, validating, analyzing, and querying that information, while maintaining traceability back to the original data.

The initial domain is **personal finance transactions**, using **synthetic data** for safe local development.

## Architecture

### Sprints 1–2 — foundation and ingestion implementation

```mermaid
flowchart LR
    Generator[Synthetic CSV Generator] --> CSV[Local CSV Files]
    CSV --> CLI[Ingestion CLI]
    CLI --> Parser[Source Adapters and Validation]
    Parser --> PG[(PostgreSQL 16)]
    PG --> Raw[Raw Transactions]
    PG --> Normalized[Normalized Transactions]
    PG --> Audit[Ingestion Runs]
    Client[API Client] --> API[FastAPI Health Endpoints]
    API --> PG
    Tests[pytest / GitHub Actions] --> API
    Tests --> PG
```

Sprint 2 introduces a command-line importer with two CSV adapters, transaction validation, SHA-256 file hashing, PostgreSQL advisory locks, atomic writes, source-ID deduplication, and ingestion audit records. It is **not** yet a public file-upload API or scheduled pipeline.

### Target architecture — planned

```mermaid
flowchart LR
    Sources[CSV / APIs / Documents] --> Ingest[Ingestion & Validation]
    Ingest --> Raw[(Raw Data Layer)]
    Raw --> Transform[Transformations & Quality Checks]
    Transform --> Analytics[(Analytics Models)]
    Documents[Personal Documents] --> Retrieval[Embedding & Retrieval Pipeline]
    Retrieval --> Vector[(Vector Index)]
    Analytics --> Assistant[AI Assistant]
    Vector --> Assistant
    Assistant --> UI[Personal Dashboard / Chat]
```

The planned AI layer will distinguish **structured analytical queries** (answered using validated data models) from **document-based questions** (answered using retrieval-augmented generation, or RAG).

## Tech Stack

| Area | Technology | Status |
| --- | --- | --- |
| Backend API | Python 3.12, FastAPI | Sprint 1 |
| Database | PostgreSQL 16 | Sprint 1 |
| Database access | psycopg | Sprint 1 |
| Local infrastructure | Docker, Docker Compose | Sprint 1 |
| Testing | pytest | Sprint 1 |
| Continuous integration | GitHub Actions | Sprint 1 |
| Data ingestion | Python CSV adapters, validation, idempotent CLI | Sprint 2 implementation |
| Data transformations | dbt | Planned |
| Orchestration | Dagster | Planned |
| Semantic retrieval | Embeddings, pgvector / vector search | Planned |
| AI capabilities | RAG, tool-assisted analytics, briefings | Planned |
| Web interface | Next.js / TypeScript | Planned |

## Repository Structure

```text
lifeos/
├── apps/
│   └── api/                  # FastAPI, ingestion CLI, and tests
├── database/
│   └── init/
│       └── 001_schema.sql   # Initial PostgreSQL schema
│   └── migrations/
│       └── 002_ingestion.sql # Sprint 2 schema additions
├── scripts/
│   └── generate_sample_data.py
├── compose.yaml             # Local API and database services
├── compose.sprint2.override.yaml # Additional development mounts
├── README_SPRINT2.md        # Sprint 2 patch instructions
├── .github/
│   └── workflows/           # CI configuration
└── README.md
```

The Sprint 2 implementation lives in `apps/api/app/ingestion/{core.py,cli.py}` with tests in `apps/api/tests/test_ingestion.py`. Additional configuration and test files live within these directories. The structure will evolve as ingestion, transformations, orchestration, and AI capabilities are introduced.

## Getting Started

### Prerequisites

- Docker Engine or Docker Desktop with Docker Compose
- Git
- Python 3.12 (optional, for running scripts and tests outside containers)

### 1. Clone the repository

```bash
git clone https://github.com/<YOUR_USERNAME>/<YOUR_REPOSITORY>.git
cd <YOUR_REPOSITORY>
```

Replace the placeholders with your actual GitHub username and repository name.

### 2. Start the services

```bash
docker compose up --build -d
```

Docker Compose starts PostgreSQL and the FastAPI service. The API waits for the database health check to pass. The database uses a persistent Docker volume, and the initial SQL schema is mounted for first-time initialization.

### 3. Check service health

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/db
```

- `GET /health` checks the API service.
- `GET /health/db` checks database connectivity.

API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) while the service is running.

### 4. Inspect the database

```bash
docker compose ps
docker compose logs -f api
```

To inspect tables, open `psql` using the PostgreSQL service's configured database user and database name:

```bash
docker compose exec db psql -U <DB_USER> -d <DB_NAME> -c '\dt'
```

> **Note:** PostgreSQL initialization scripts run when the database volume is first created. Changing `001_schema.sql` does not automatically migrate an existing database. Do not delete a volume containing data you need to keep.

### 5. Configure Sprint 2 ingestion (macOS / zsh)

The Sprint 2 patch adds `apps/api/app/ingestion/`, `apps/api/tests/test_ingestion.py`, `database/migrations/002_ingestion.sql`, and `compose.sprint2.override.yaml`. Apply the patch to your existing Sprint 1 repository first. If an override file already exists, merge the new mounts rather than replacing it.

```bash
cp compose.sprint2.override.yaml compose.override.yaml
docker compose up -d --build
```

**Apply the migration to an existing database** (this is separate from first-time schema initialization):

```bash
docker compose exec -T db \
  psql -v ON_ERROR_STOP=1 -U lifeos -d lifeos \
  < database/migrations/002_ingestion.sql
```

The migration adds `account_id`, `records_rejected`, and `error_code` to `ingestion_runs`, a uniqueness index for completed imports by account/source/file hash, and an index on run start time. It is designed to be rerunnable. Adjust the `psql` user and database if your local `.env` differs.

### 6. Import synthetic transactions

Generate data using the Sprint 1 script:

```bash
python3 scripts/generate_sample_data.py --count 1000
```

Create a demo account and copy the returned UUID:

```bash
docker compose exec -T db psql -U lifeos -d lifeos -Atc \
  "INSERT INTO accounts(account_name, account_type) VALUES ('Demo Checking','checking') RETURNING account_id;"
```

Import the CSV, replacing `YOUR_UUID` with that account ID:

```bash
docker compose exec api python -m app.ingestion.cli \
  /data/synthetic/transactions.csv \
  --account-id YOUR_UUID --source demo --adapter lifeos
```

The first successful import returns `status: completed` and counts for records read and loaded. Repeat the same command to verify `status: skipped` and `records_loaded: 0` for the same account, source, and file bytes.

For a different source layout, the `simple_bank` adapter accepts the columns `Transaction ID,Date,Description,Amount`, ISO-formatted dates, and signed USD amounts.

### 7. Inspect ingestion runs and execute tests

```bash
docker compose exec db psql -U lifeos -d lifeos -c \
  "SELECT status, records_read, records_loaded, error_code FROM ingestion_runs ORDER BY started_at DESC LIMIT 10;"

docker compose exec -e RUN_DB_TESTS=1 api \
  pytest tests/test_ingestion.py -v
```

These tests must pass in your environment before marking the Sprint 2 implementation as verified. The existing Sprint 1 CI configuration may need to be extended to apply `002_ingestion.sql` and execute the ingestion tests; do not assume the new tests run automatically in GitHub Actions.

### 5. Stop the services

```bash
docker compose down
```

This preserves the named database volume.

## Database Design

Sprint 1 introduces four core tables, extended by the Sprint 2 migration:

| Table | Purpose |
| --- | --- |
| `accounts` | Represents financial accounts associated with transactions |
| `ingestion_runs` | Tracks data loading activity and supports ingestion observability |
| `raw_transactions` | Preserves source records and original JSONB payloads |
| `transactions` | Stores normalized, queryable transaction records |

Key design decisions:

- **UUID primary keys** support stable record identification.
- **`NUMERIC(18,2)` monetary values** avoid floating-point rounding issues.
- **JSONB raw payloads** preserve source-specific fields for auditing and reprocessing.
- **Ingestion lineage** helps trace normalized records back to their source data.
- **Uniqueness constraints and indexes** establish the foundation for duplicate prevention and efficient queries.

Sprint 2 adds account-scoped file identity and structured error codes to `ingestion_runs`. The importer writes raw and normalized records within a database transaction; a failure rolls back the financial records and retains a failed ingestion-run audit entry.

The importer checks for matching stable source transaction IDs within an account. If an existing ID has changed core financial values, it rejects the import rather than silently modifying historical data. Full correction/versioning support is planned.

## Synthetic Data

The repository includes `scripts/generate_sample_data.py` for generating reproducible synthetic transaction CSVs. The generator is intended for development and tests without exposing real financial information.

From the repository root, inspect the generator's supported arguments before running it:

```bash
python scripts/generate_sample_data.py --help
```

Synthetic generation and database ingestion are separate concerns: Sprint 2 adds a CLI importer for the generated CSV. Keep real financial exports outside the repository.

## Testing and CI

Tests cover the initial foundation, including:

- API health endpoints
- Database schema expectations
- Deterministic sample-data generation
- Transaction amount/sign conventions
- Uniqueness of generated identifiers
- Sprint 2 CSV validation, duplicate handling, idempotency, rollback, and PostgreSQL ingestion behavior (run `test_ingestion.py` after applying the migration)

Run the Python tests from the API directory (with the dependencies and database test environment configured):

```bash
cd apps/api
python -m pytest tests/ -v
```

Database integration tests require a reachable PostgreSQL instance, the initialized schema, and appropriate environment variables such as `DATABASE_URL` and `RUN_DB_TESTS=1`.

The Sprint 1 GitHub Actions workflow uses a PostgreSQL 16 service. **Sprint 2 CI coverage is not confirmed** until the workflow also applies the migration and runs the new integration tests.

## Engineering Principles

1. **Correctness before intelligence.** Reliable AI insights depend on validated underlying data.
2. **Raw data preservation.** Keep source payloads for replay, auditing, and debugging.
3. **Idempotent processing.** Exact-file reruns are skipped; overlapping files reuse stable source IDs without duplicating transactions.
4. **Testable boundaries.** Keep API, storage, ingestion, analytics, and AI components independently testable.
5. **Incremental delivery.** Build working vertical slices rather than adding complexity before it is needed.
6. **Privacy by design.** Develop with synthetic records and keep secrets and personal exports out of Git.

## Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| Sprint 1 | Repository foundation, Docker Compose, FastAPI, PostgreSQL schema, synthetic generator, tests, CI | Foundation implemented |
| Sprint 2 | CSV ingestion, validation, raw-to-normalized mapping, idempotency, ingestion run tracking | Implemented in patch; local verification pending |
| Sprint 3 | dbt models, data quality checks, finance analytics and reusable metrics | Planned |
| Sprint 4 | Dagster orchestration, retries, scheduling, backfills and observability | Planned |
| Sprint 5 | Document ingestion, embeddings, retrieval and evaluated RAG | Planned |
| Sprint 6 | AI-assisted analytical questions, guarded query tools and personal briefings | Planned |
| Sprint 7 | Authentication, user workspaces, dashboard and conversational UI | Planned |

### Sprint 2 ingestion guarantees and limitations

- **Atomic per-file loading:** Financial writes commit together; failures roll back financial records while retaining a failed run record.
- **Exact-file idempotency:** SHA-256 identifies identical file bytes within the same account and source; completed imports are skipped.
- **Overlapping imports:** Existing stable source transaction IDs are not inserted again if their core fields match.
- **Validation:** Required headers, source IDs, ISO dates, nonzero decimal amounts, signs, transaction types, and USD currency are checked.
- **Concurrency:** PostgreSQL advisory locks serialize imports for a given account and source.
- **Current limits:** USD only; stable source IDs required; 10 MiB and 100,000 rows per file; local CLI only.
- **Not yet supported:** Automatic correction/versioning, quarantine of individual invalid rows, large-file streaming, scheduling, and a public upload endpoint. Failed files are rejected as a whole.

### Near-term acceptance goals

- Verify the same CSV can be loaded more than once without duplicating normalized transactions.
- Retain raw input and link it to ingestion runs.
- Reject invalid files with useful error information and preserve a failed-run audit record.
- Produce reproducible, tested analytical metrics.
- Demonstrate traceable answers from both structured data and retrieved documents.

## Security and Data Privacy

LifeOS is currently a **local development project**, not a publicly hardened financial application. Do not expose its database or API to the public internet without adding appropriate authentication, authorization, secret management, transport security, and operational safeguards. Never commit `.env` files, credentials, or real personal financial exports.

## Project Motivation

LifeOS is designed as a practical demonstration of end-to-end engineering: modeling raw and curated data, building reliable pipelines, designing observable services, and grounding AI outputs in trustworthy information. Beyond portfolio value, the goal is to develop a tool that can eventually make personal planning and decision-making more useful.

---

**Current focus:** Verify Sprint 2 ingestion and tests on macOS, extend CI to cover the migration, then build dbt analytics models in Sprint 3.
