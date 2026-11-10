# LifeOS — Personal Intelligence Platform

**A personal data platform designed to turn fragmented everyday data into reliable analytics and, eventually, actionable AI-powered insights.**

LifeOS is a portfolio and engineering project combining **data engineering**, **backend development**, and **AI engineering**. The long-term goal is to ingest personal data from multiple sources, build trustworthy analytical datasets, and provide a conversational assistant that can answer questions using both structured metrics and retrieved documents.

> **Project status:** Sprint 1 — infrastructure and data-model foundation. Features described under *Roadmap* are planned, not yet implemented.

## Why LifeOS?

Personal information is scattered across bank exports, spreadsheets, calendars, notes, and other services. LifeOS aims to provide one extensible system for collecting, validating, analyzing, and querying that information, while maintaining traceability back to the original data.

The initial domain is **personal finance transactions**, using **synthetic data** for safe local development.

## Architecture

### Sprint 1 — implemented foundation

```mermaid
flowchart LR
    Client[API Client] --> API[FastAPI Service]
    API --> DB[(PostgreSQL 16)]
    Generator[Synthetic CSV Generator] --> CSV[Local Sample CSV Files]
    Schema[SQL Schema Initialization] --> DB
    Tests[pytest / GitHub Actions] --> API
    Tests --> DB
```

The generator currently produces sample CSV files; loading those files into the database is a later ingestion milestone.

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
| Data ingestion | Python CSV ingestion with idempotency | Planned |
| Data transformations | dbt | Planned |
| Orchestration | Dagster | Planned |
| Semantic retrieval | Embeddings, pgvector / vector search | Planned |
| AI capabilities | RAG, tool-assisted analytics, briefings | Planned |
| Web interface | Next.js / TypeScript | Planned |

## Repository Structure

```text
lifeos/
├── apps/
│   └── api/                  # FastAPI application and API tests
├── database/
│   └── init/
│       └── 001_schema.sql   # Initial PostgreSQL schema
├── scripts/
│   └── generate_sample_data.py
├── compose.yaml             # Local API and database services
├── .github/
│   └── workflows/           # CI configuration
└── README.md
```

Additional configuration and test files live within these directories. The structure will evolve as ingestion, transformations, orchestration, and AI capabilities are introduced.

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

### 5. Stop the services

```bash
docker compose down
```

This preserves the named database volume.

## Database Design

Sprint 1 introduces four core tables:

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

The presence of these schema elements does **not** imply that a complete ingestion pipeline is already operational.

## Synthetic Data

The repository includes `scripts/generate_sample_data.py` for generating reproducible synthetic transaction CSVs. The generator is intended for development and tests without exposing real financial information.

From the repository root, inspect the generator's supported arguments before running it:

```bash
python scripts/generate_sample_data.py --help
```

If the script does not implement `--help`, run it using the invocation specified in its source. Sample-data generation and database ingestion are separate concerns in Sprint 1.

## Testing and CI

Tests cover the initial foundation, including:

- API health endpoints
- Database schema expectations
- Deterministic sample-data generation
- Transaction amount/sign conventions
- Uniqueness of generated identifiers

Run the Python tests from the API directory (with the dependencies and database test environment configured):

```bash
cd apps/api
python -m pytest tests/ -v
```

Database integration tests require a reachable PostgreSQL instance, the initialized schema, and appropriate environment variables such as `DATABASE_URL` and `RUN_DB_TESTS=1`.

The GitHub Actions workflow runs automated tests with a PostgreSQL 16 service. CI helps catch regressions as the system evolves.

## Engineering Principles

1. **Correctness before intelligence.** Reliable AI insights depend on validated underlying data.
2. **Raw data preservation.** Keep source payloads for replay, auditing, and debugging.
3. **Idempotent processing.** Design future ingestion so reruns do not create duplicate records.
4. **Testable boundaries.** Keep API, storage, ingestion, analytics, and AI components independently testable.
5. **Incremental delivery.** Build working vertical slices rather than adding complexity before it is needed.
6. **Privacy by design.** Develop with synthetic records and keep secrets and personal exports out of Git.

## Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| Sprint 1 | Repository foundation, Docker Compose, FastAPI, PostgreSQL schema, synthetic generator, tests, CI | Foundation implemented |
| Sprint 2 | CSV ingestion, validation, raw-to-normalized mapping, idempotency, ingestion run tracking | Planned |
| Sprint 3 | dbt models, data quality checks, finance analytics and reusable metrics | Planned |
| Sprint 4 | Dagster orchestration, retries, scheduling, backfills and observability | Planned |
| Sprint 5 | Document ingestion, embeddings, retrieval and evaluated RAG | Planned |
| Sprint 6 | AI-assisted analytical questions, guarded query tools and personal briefings | Planned |
| Sprint 7 | Authentication, user workspaces, dashboard and conversational UI | Planned |

### Near-term acceptance goals

- Load a CSV more than once without duplicating normalized transactions.
- Retain raw input and link it to ingestion runs.
- Reject or quarantine invalid records with useful error information.
- Produce reproducible, tested analytical metrics.
- Demonstrate traceable answers from both structured data and retrieved documents.

## Security and Data Privacy

LifeOS is currently a **local development project**, not a publicly hardened financial application. Do not expose its database or API to the public internet without adding appropriate authentication, authorization, secret management, transport security, and operational safeguards. Never commit `.env` files, credentials, or real personal financial exports.

## Project Motivation

LifeOS is designed as a practical demonstration of end-to-end engineering: modeling raw and curated data, building reliable pipelines, designing observable services, and grounding AI outputs in trustworthy information. Beyond portfolio value, the goal is to develop a tool that can eventually make personal planning and decision-making more useful.

---

**Current focus:** Complete the ingestion layer before adding orchestration, analytics, and AI features.
