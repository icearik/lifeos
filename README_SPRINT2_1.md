# LifeOS Sprint 2.1 — ingestion hardening

This is a **patch on top of Sprint 1 + Sprint 2**, not a complete repository. It contains a replacement `core.py`, a new SQL migration, new tests, and a complete replacement GitHub Actions workflow. Keep your existing `cli.py`, `compose.yaml`, and other application files.

## Engineering changes

1. **Source-scoped transaction identity:** `transactions.source_name` is backfilled from `raw_transactions -> ingestion_runs`. The old `(account_id, source_transaction_id)` constraint is replaced with a unique index on `(account_id, source_name, source_transaction_id)`. Rows with no source lineage are tagged `legacy` for manual review.
2. **Adapter-aware file idempotency:** completed imports are keyed by account, source, adapter name, adapter version, and SHA-256 file hash. Adapter version is explicitly stored in the audit row. Increase an adapter's version when its parsing semantics change. An adapter change does not automatically overwrite previously loaded transactions; conflicting financial details still fail safely.
3. **Preflight audit coverage:** missing accounts, unreadable files, unsupported adapters, and validation failures create failed `ingestion_runs` entries when the database is reachable. `requested_account_id` stores the requested UUID when the account foreign key cannot be satisfied. Failures before a database connection (or blank source names) cannot be persisted by this implementation.
4. **Atomicity and concurrency:** existing per-account-and-source session advisory locks remain; raw and normalized inserts share a transaction, with audit failure updates outside that transaction. Compare merchant/category as well as core transaction fields when checking for source conflicts.
5. **CI:** fresh PostgreSQL service; run 001, 002, 003 in order; execute all unit and integration tests and sample-data generator.

## macOS installation

From your LifeOS repository root, with the patch ZIP in `~/Downloads`:

```bash
unzip -o ~/Downloads/lifeos_sprint2_1_patch.zip -d .
docker compose up -d --build
```

**Back up your existing database before migration:**

```bash
docker compose exec -T db pg_dump -U lifeos -d lifeos -Fc > lifeos-before-sprint2-1.dump
```

The dump may contain sensitive information. Store it securely, never commit it. The migration assumes Sprint 2's `002_ingestion.sql` has already been applied. Run:

```bash
docker compose exec -T db psql -v ON_ERROR_STOP=1 -1 -U lifeos -d lifeos < database/migrations/003_ingestion_hardening.sql
```

Inspect source mapping:

```bash
docker compose exec db psql -U lifeos -d lifeos -c "SELECT source_name, count(*) FROM transactions GROUP BY 1 ORDER BY 1;"
docker compose exec db psql -U lifeos -d lifeos -c "SELECT adapter_name, adapter_version, status, count(*) FROM ingestion_runs GROUP BY 1,2,3 ORDER BY 1,2,3;"
```

Review any `legacy` transactions and any older completed imports that actually used `simple_bank`; the migration labels historical runs as `lifeos` because the original schema didn't record adapter identity. Correct the historical audit metadata manually where you have reliable evidence, before replaying historical files. If your database already has a partial Sprint 2 migration, verify the schema first.

Run all tests:

```bash
docker compose exec -e RUN_DB_TESTS=1 api pytest tests/ -v
```

If tests are copied into the image instead of bind-mounted, rebuild `api` after adding tests (`docker compose up -d --build api`). Ensure `scripts` is available as `/code/scripts` in Docker and `PYTHONPATH=/code`; in CI the workflow sets `PYTHONPATH=.:apps/api`. Do not mount scripts only at `/scripts` if tests import `scripts.generate_sample_data`.

Commit and push:

```bash
git add apps/api/app/ingestion/core.py apps/api/tests/test_ingestion_hardening.py database/migrations/003_ingestion_hardening.sql .github/workflows/ci.yml README_SPRINT2_1.md
git commit -m "fix: harden ingestion identity audit and CI"
git push
```

## Important remaining limits

- Requires PostgreSQL to record failed attempts; DB outages cannot be audited in the DB.
- Source names are caller-supplied. A production deployment must use a controlled registry of sources and account mappings.
- The importer buffers up to 10 MiB in memory, supports USD and ISO dates, and requires stable IDs.
- Rows are not quarantined individually; a bad row rejects the whole file.
- Raw payloads are stored only for newly inserted transactions, not every repeated observation.
- Source corrections require an explicit versioning policy, not silent updates.
- This patch has been syntax-checked; the live PostgreSQL integration suite must be run in your environment.
