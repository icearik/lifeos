
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE accounts (
    account_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_name TEXT NOT NULL,
    account_type TEXT NOT NULL CHECK (
        account_type IN ('checking', 'savings', 'credit', 'cash')
    ),
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ingestion_runs (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_name TEXT NOT NULL,
    file_hash TEXT,
    status TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'completed', 'failed')),
    records_read INTEGER NOT NULL DEFAULT 0
        CHECK (records_read >= 0),
    records_loaded INTEGER NOT NULL DEFAULT 0
        CHECK (records_loaded >= 0),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    error_message TEXT
);

CREATE TABLE raw_transactions (
    raw_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES ingestion_runs(run_id),
    source_record_id TEXT NOT NULL,
    raw_payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (run_id, source_record_id)
);

CREATE TABLE transactions (
    transaction_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES accounts(account_id),
    raw_id UUID UNIQUE REFERENCES raw_transactions(raw_id),
    source_transaction_id TEXT,
    transaction_date DATE NOT NULL,
    description TEXT NOT NULL,
    merchant TEXT,
    amount NUMERIC(18, 2) NOT NULL,
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    category TEXT,
    transaction_type TEXT NOT NULL CHECK (
        transaction_type IN ('expense', 'income', 'transfer')
    ),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (account_id, source_transaction_id)
);

CREATE INDEX idx_transactions_date
    ON transactions(transaction_date);

CREATE INDEX idx_transactions_account_date
    ON transactions(account_id, transaction_date);

CREATE INDEX idx_raw_transactions_payload
    ON raw_transactions USING GIN(raw_payload);
