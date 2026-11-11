# LifeOS Sprint 2 — CSV ingestion

This patch builds on Sprint 1's `accounts`, `ingestion_runs`, `raw_transactions`, and `transactions` tables.

## Setup (macOS, from repo root)

1. Copy the supplied `apps/api/app/ingestion/`, `apps/api/tests/test_ingestion.py`, and `database/migrations/002_ingestion.sql` into your existing LifeOS repository. Keep the existing Sprint 1 files.
2. Copy `compose.sprint2.override.yaml` to `compose.override.yaml` (Docker Compose loads it automatically).
3. Start services: `docker compose up -d --build`.
4. Apply migration **once** to an existing database: `docker compose exec -T db psql -v ON_ERROR_STOP=1 -U lifeos -d lifeos < database/migrations/002_ingestion.sql`.
5. Generate sample data: `python3 scripts/generate_sample_data.py --count 1000`.
6. Create an account: `docker compose exec -T db psql -U lifeos -d lifeos -Atc "INSERT INTO accounts(account_name,account_type) VALUES ('Demo Checking','checking') RETURNING account_id;"` and copy the returned UUID.
7. Run importer (replace UUID): `docker compose exec api python -m app.ingestion.cli /data/synthetic/transactions.csv --account-id YOUR_UUID --source demo --adapter lifeos`.
8. Repeat the command: the second run should return `skipped`.
9. Run tests: `docker compose exec -e RUN_DB_TESTS=1 api pytest tests/test_ingestion.py -v`.
10. Inspect: `docker compose exec db psql -U lifeos -d lifeos -c "SELECT status,records_read,records_loaded,error_code FROM ingestion_runs ORDER BY started_at DESC LIMIT 10;"`.

## Semantics

- A file's financial records are committed atomically. Failed attempts leave a failed `ingestion_runs` audit row.
- Exact file repeats are skipped per account and source; overlapping files skip matching stable transaction IDs.
- Changed values for an existing source ID are rejected rather than silently overwritten.
- `simple_bank` accepts columns `Transaction ID,Date,Description,Amount`, ISO dates and signed USD amounts.
- The importer requires stable transaction IDs. It intentionally does not guess identity from amount/date/merchant.
- Current demo supports USD only, local files up to 10 MiB, and 100,000 rows; no public upload endpoint.
- The existing Sprint 1 schema and sample generator remain unchanged.

## Production follow-ups

Use Alembic migrations, streaming/batched ingestion for large files, source-specific account mappings, explicit transaction correction/versioning, rejected-record quarantine, secrets management, and private object storage for raw file replay. Audit errors may contain source IDs; do not expose logs publicly.
