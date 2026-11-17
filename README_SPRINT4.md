# LifeOS Sprint 4 — Dagster orchestration

This patch builds on Sprints 1–3, **including the Sprint 2.1 migration**. Apply it to the root of the existing repository. It adds Dagster and **replaces** `.github/workflows/ci.yml` and `README.md`. No new PostgreSQL migration is needed.

## Architecture

`lifeos_pipeline`: `ingest_transactions` → `transform_finances` → `validate_reconciliation`.

- Ingest: calls the real Sprint 2.1 Python `ingest()` function. Its source-scoped identity, SHA-256/adapter idempotency, audit, advisory locks and transactional behavior are preserved.
- Transform: executes `dbt build` as a subprocess, which builds staging, dimensions, facts and marts **and runs dbt tests**. One retry handles occasional transient failures; deterministic dbt model errors still fail.
- Validate: checks the current ingestion run's `is_reconciled` value in `analytics.mart_ingestion_reconciliation`. Missing or false values fail the job.
- Skipped exact-file imports still refresh dbt and check the original completed run.
- The Dagster UI exposes run status and step logs. A named Docker volume retains local Dagster state.

## macOS setup

1. From the LifeOS repo root, extract `lifeos_sprint4_patch.zip` using `unzip -o ~/Downloads/lifeos_sprint4_patch.zip -d .`.
2. Ensure PostgreSQL is running and migrations 001–003 have been applied. Ensure `data/synthetic/transactions.csv` exists, or generate it with `python3 scripts/generate_sample_data.py --count 1000`.
3. Create an account (or reuse an existing one):

   ```bash
   docker compose exec -T db psql -U lifeos -d lifeos -Atc \
     "INSERT INTO accounts(account_name,account_type) VALUES ('Dagster Demo','checking') RETURNING account_id;"
   ```

4. Start Dagster and PostgreSQL:

   ```bash
   docker compose -f compose.yaml -f compose.sprint4.yaml --profile orchestration up -d --build db dagster
   ```

5. Open **http://localhost:3000**. Select `lifeos_pipeline` and launch a run with this YAML (replace the account UUID):

   ```yaml
   ops:
     ingest_transactions:
       config:
         file_path: /data/synthetic/transactions.csv
         account_id: REPLACE_WITH_EXISTING_ACCOUNT_UUID
         source_name: demo
         adapter_name: lifeos
   ```

6. Confirm all three steps succeed. Re-run with the same configuration: ingestion should skip the exact file, while dbt and reconciliation still run. Check `analytics.mart_monthly_cashflow` and `analytics.mart_ingestion_reconciliation` in PostgreSQL.

7. Stop without removing volumes: `docker compose -f compose.yaml -f compose.sprint4.yaml --profile orchestration down`.

## Optional daily schedule

The `daily_finance_import` schedule runs at `0 2 * * *` (02:00 in the container's timezone, UTC by default) and is **stopped by default**. To use it, set these variables in your `.env` before starting Dagster:

```dotenv
LIFEOS_SCHEDULE_FILE=/data/synthetic/transactions.csv
LIFEOS_SCHEDULE_ACCOUNT_ID=<existing-account-uuid>
LIFEOS_SCHEDULE_SOURCE=demo
LIFEOS_SCHEDULE_ADAPTER=lifeos
```

Then enable the schedule in Dagster UI. This schedules **one fixed file path**; it does not watch a directory, detect new files, or automatically backfill missed days. Repeated unchanged files are idempotently skipped. To change variables, recreate the container. Do not enable the schedule until you've confirmed a manual run works.

## Testing and GitHub Actions

The included `.github/workflows/ci.yml` replaces Sprint 3 CI. It starts PostgreSQL 16, applies schema/migrations 001–003, runs the original Python tests and new Dagster unit tests, then runs the actual Dagster job twice against 100 deterministic synthetic transactions. It asserts 100 normalized and analytical rows, successful reconciliation, and no duplication on repeat.

To run only orchestration unit tests in a local Python environment:

```bash
python -m pip install -r apps/api/requirements.txt -r orchestration/requirements.txt
PYTHONPATH=.:apps/api:orchestration python -m pytest orchestration/tests -v
```

## Design choices and limitations

- Dagster coordinates existing services; it does not replace the ingestion pipeline or dbt.
- We intentionally avoid automatic retries on CSV validation/conflict errors. Only the dbt step retries once.
- dbt is invoked as a CLI subprocess instead of `dagster-dbt` assets to keep this first orchestration sprint straightforward. Model-level lineage and materialization events can be added later.
- This is a local single-developer deployment; Dagster UI has no authentication. **Do not publish port 3000 publicly.**
- No automated directory scanning, dynamic partitions, historical backfills, external alerts, production secrets manager, or multi-tenant isolation yet.
- A successful local build and passing GitHub Actions run are required before considering the sprint verified. The patch was syntax-checked but not executed against your Docker/PostgreSQL environment here.

## Acceptance criteria

- [ ] Dagster UI opens on localhost:3000.
- [ ] Job ingests 100 synthetic rows, runs dbt build/tests, and verifies reconciliation.
- [ ] A repeat run creates no duplicate transactions.
- [ ] Invalid CSV prevents dbt from running.
- [ ] A dbt failure stops reconciliation.
- [ ] Daily schedule is stopped by default and can be configured deliberately.
- [ ] Python and Dagster tests pass.
- [ ] GitHub Actions passes with the end-to-end orchestration job.
- [ ] Main README reflects Sprint 4.
