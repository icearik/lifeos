-- Run AFTER 001_schema.sql and 002_ingestion.sql. Execute in one transaction.
ALTER TABLE ingestion_runs ADD COLUMN IF NOT EXISTS adapter_name TEXT;
ALTER TABLE ingestion_runs ADD COLUMN IF NOT EXISTS adapter_version INTEGER;
ALTER TABLE ingestion_runs ADD COLUMN IF NOT EXISTS requested_account_id TEXT;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS source_name TEXT;

-- Existing Sprint 2 transactions inherit their source from their original ingestion run.
UPDATE transactions AS t
SET source_name = r.source_name
FROM raw_transactions AS raw
JOIN ingestion_runs AS r ON r.run_id = raw.run_id
WHERE t.raw_id = raw.raw_id AND t.source_name IS NULL;
-- Legacy transactions not linked to a raw row are explicitly labeled, not guessed.
UPDATE transactions SET source_name = 'legacy' WHERE source_name IS NULL;
ALTER TABLE transactions ALTER COLUMN source_name SET NOT NULL;

-- Old completed imports are tagged with their historical adapter assumption.
-- Change these values manually if earlier files were imported with a different adapter.
UPDATE ingestion_runs SET adapter_name = 'lifeos' WHERE adapter_name IS NULL;
UPDATE ingestion_runs SET adapter_version = 1 WHERE adapter_version IS NULL;

DROP INDEX IF EXISTS ux_completed_file;
CREATE UNIQUE INDEX IF NOT EXISTS ux_completed_file_adapter
ON ingestion_runs(account_id, source_name, adapter_name, adapter_version, file_hash)
WHERE status = 'completed' AND file_hash IS NOT NULL AND account_id IS NOT NULL;

-- The Sprint 1 constraint was scoped only to account, not source.
ALTER TABLE transactions DROP CONSTRAINT IF EXISTS transactions_account_id_source_transaction_id_key;
CREATE UNIQUE INDEX IF NOT EXISTS ux_transactions_account_source_id
ON transactions(account_id, source_name, source_transaction_id)
WHERE source_transaction_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_transactions_source_name ON transactions(account_id, source_name);
