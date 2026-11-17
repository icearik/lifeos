# LifeOS Sprint 3 — dbt analytics engineering

This patch is applied **on top of Sprints 1, 2 and 2.1**. It does not replace the ingestion implementation. It adds a dbt project, Docker Compose dbt runner and a replacement GitHub Actions workflow.

## Design and grain

- `stg_accounts`: one row/account; `stg_transactions`: one row/normalized transaction; `stg_ingestion_runs`: one row/attempt.
- `dim_accounts`: one row/account.
- `fct_transactions`: one row/transaction, identified by `transaction_id`. Transfers are not counted as income or expense; `net_cashflow_amount` excludes transfers.
- `mart_monthly_cashflow`: one row/account/currency/month. Expenses are positive magnitudes, net cash flow is signed.
- `mart_spending_by_category`: one row/account/currency/month/category for expenses only.
- `mart_ingestion_reconciliation`: one row/completed ingestion run. Reconciles `records_loaded` against raw rows and normalized rows linked through `raw_id`. A run containing only previously-seen records legitimately has zero loaded records.

The `generate_schema_name` macro places staging in PostgreSQL schema `staging` and dimensions/marts in `analytics`. The dbt profile's default schema is `dbt` and is not used for the models that explicitly specify a schema. The macro intentionally overrides dbt's default schema-prefix behavior, appropriate for this single-developer environment; revisit for multi-developer production deployment.

## macOS commands

From the LifeOS repository root:

```bash
unzip -o ~/Downloads/lifeos_sprint3_patch.zip -d .
docker compose -f compose.yaml -f compose.sprint3.yaml up -d db
docker compose -f compose.yaml -f compose.sprint3.yaml --profile analytics build dbt
docker compose -f compose.yaml -f compose.sprint3.yaml run --rm dbt debug
docker compose -f compose.yaml -f compose.sprint3.yaml run --rm dbt build
```

**No database migration is required** for Sprint 3; dbt creates new schemas/views/tables. Confirm migration `003_ingestion_hardening.sql` was already applied before running dbt. The dbt container uses the existing `db` service network and credentials from `.env`. If you already have an `api` service running, you can leave it running.

Generate a synthetic dataset and ingest it first if your DB is empty (replace the UUID):

```bash
python3 scripts/generate_sample_data.py --count 1000
# If your compose.override.yaml mounts data/synthetic at /data/synthetic:
docker compose exec db psql -U lifeos -d lifeos -Atc "INSERT INTO accounts(account_name,account_type) VALUES ('Demo Checking','checking') RETURNING account_id;"
docker compose exec api python -m app.ingestion.cli /data/synthetic/transactions.csv --account-id YOUR_UUID --source demo --adapter lifeos
```

Inspect analytics (after `dbt build`):

```bash
docker compose exec db psql -U lifeos -d lifeos -c 'SELECT * FROM analytics.mart_monthly_cashflow ORDER BY transaction_month DESC LIMIT 10;'
docker compose exec db psql -U lifeos -d lifeos -c 'SELECT * FROM analytics.mart_spending_by_category ORDER BY transaction_month DESC, spending_total DESC LIMIT 10;'
docker compose exec db psql -U lifeos -d lifeos -c 'SELECT * FROM analytics.mart_ingestion_reconciliation ORDER BY started_at DESC LIMIT 10;'
```

Re-run `dbt build` after ingestion: the marts are materialized as tables, so they do not automatically refresh when source records change. For docs:

```bash
docker compose -f compose.yaml -f compose.sprint3.yaml run --rm --entrypoint sh dbt -c 'dbt docs generate --project-dir /workspace --profiles-dir /workspace'
```

## GitHub Actions

`.github/workflows/ci.yml` replaces the Sprint 2.1 workflow. It installs `dbt-postgres`, applies SQL 001–003, runs Python tests, loads 100 deterministic transactions via the **real importer**, and runs `dbt build`. dbt `build` runs models and tests, failing CI on quality regressions.

## Engineering trade-offs

1. This is batch analytics, not streaming: after imports, run `dbt build` again.
2. Currency is included in mart grain to prevent adding unlike currencies, although the current importer supports only USD.
3. `fct_transactions` is a table, so it is stable for queries but needs rebuilding after imports. Incremental materialization can come later.
4. Monthly cashflow is not account balance or savings rate. Transfers are excluded from net cash flow; this is an intentional MVP definition.
5. Reconciliation verifies counts for *newly inserted* raw/normalized records, not the original file byte count or historical reprocessing completeness.
6. The existing account table has no user/tenant ID; do not expose these marts through a public API without authorization and tenant scoping.
7. Synthetic data is used in CI. Do not commit real financial exports, .env, or dbt compiled artifacts.

## Acceptance criteria

- `dbt debug` connects to PostgreSQL.
- `dbt build` succeeds, including source, schema and custom SQL tests.
- The monthly mart agrees with transaction-level totals.
- The category mart sums to expense totals.
- All completed ingestion runs have `is_reconciled = true`.
- CI passes Python tests, synthetic fixture ingestion, and dbt build.
