ALTER TABLE ingestion_runs ADD COLUMN IF NOT EXISTS account_id UUID REFERENCES accounts(account_id);
ALTER TABLE ingestion_runs ADD COLUMN IF NOT EXISTS records_rejected INTEGER NOT NULL DEFAULT 0;
ALTER TABLE ingestion_runs ADD COLUMN IF NOT EXISTS error_code TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS ux_completed_file ON ingestion_runs (account_id, source_name, file_hash) WHERE status = 'completed' AND file_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_ingestion_runs_started ON ingestion_runs(started_at DESC);
