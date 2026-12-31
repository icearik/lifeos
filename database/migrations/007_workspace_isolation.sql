-- Apply after 006, as the schema/dbt owner, in a single transaction.
-- NULL denotes legacy/unassigned. Never infer an owner from registration order.
ALTER TABLE public.accounts
    ADD COLUMN workspace_id uuid REFERENCES identity.workspaces(workspace_id) ON DELETE RESTRICT;
ALTER TABLE public.rag_documents
    ADD COLUMN workspace_id uuid REFERENCES identity.workspaces(workspace_id) ON DELETE RESTRICT;
CREATE INDEX ix_accounts_workspace ON public.accounts(workspace_id);
CREATE INDEX ix_documents_workspace ON public.rag_documents(workspace_id);
-- PostgreSQL 16: the NULL legacy namespace also has unique source keys.
ALTER TABLE public.rag_documents DROP CONSTRAINT rag_documents_source_key_key;
ALTER TABLE public.rag_documents
    ADD CONSTRAINT rag_documents_workspace_source_key UNIQUE NULLS NOT DISTINCT (workspace_id, source_key);

CREATE ROLE lifeos_tenant LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS;
ALTER ROLE lifeos_tenant SET default_transaction_read_only = on;

-- Session context is transaction-local, and a naked workspace UUID is not authorization.
-- The tenant role cannot read the session table. Definer functions expose only narrow
-- answers, never arbitrary SQL, session hashes or passwords. They use fixed search paths
-- and fully qualified object names. Migration/DBT owner remains a trusted administrator.
CREATE FUNCTION identity.session_user_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT s.user_id
    FROM identity.sessions s
    WHERE s.token_hash = NULLIF(current_setting('lifeos.session_digest', true), '')
      AND s.expires_at > statement_timestamp()
$$;

CREATE FUNCTION identity.active_workspace() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT m.workspace_id
    FROM identity.memberships m
    WHERE m.user_id = identity.session_user_id()
      AND m.workspace_id::text = NULLIF(current_setting('lifeos.workspace_id', true), '')
$$;

CREATE FUNCTION identity.tenant_account_visible(candidate uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.accounts a
        WHERE a.account_id = candidate
          AND a.workspace_id = identity.active_workspace()
    )
$$;

CREATE FUNCTION identity.legacy_account_visible(candidate uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.accounts a
        WHERE a.account_id = candidate AND a.workspace_id IS NULL
    )
$$;

REVOKE ALL ON FUNCTION identity.session_user_id(), identity.active_workspace(),
    identity.tenant_account_visible(uuid), identity.legacy_account_visible(uuid) FROM PUBLIC;
GRANT USAGE ON SCHEMA identity, public, analytics TO lifeos_tenant;
GRANT USAGE ON SCHEMA identity TO lifeos_assistant;
GRANT EXECUTE ON FUNCTION identity.session_user_id(), identity.active_workspace(),
    identity.tenant_account_visible(uuid) TO lifeos_tenant;
GRANT EXECUTE ON FUNCTION identity.legacy_account_visible(uuid) TO lifeos_assistant;

REVOKE ALL ON public.accounts, public.transactions, public.rag_documents,
    public.rag_chunks, public.ingestion_runs, public.raw_transactions FROM PUBLIC;
GRANT SELECT ON public.accounts, public.transactions,
    public.rag_documents, public.rag_chunks TO lifeos_tenant;
-- Raw payloads and ingestion audit/error messages remain admin-only.
REVOKE ALL ON public.ingestion_runs, public.raw_transactions FROM lifeos_tenant, lifeos_assistant;

ALTER TABLE public.accounts ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_accounts ON public.accounts FOR SELECT TO lifeos_tenant
    USING (workspace_id = (SELECT identity.active_workspace()));

ALTER TABLE public.transactions ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_transactions ON public.transactions FOR SELECT TO lifeos_tenant
    USING (identity.tenant_account_visible(account_id));

ALTER TABLE public.rag_documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_documents ON public.rag_documents FOR SELECT TO lifeos_tenant
    USING (workspace_id = (SELECT identity.active_workspace()));
-- Retain old synthetic CLI/benchmark access only to unassigned documents.
CREATE POLICY legacy_documents ON public.rag_documents FOR SELECT TO lifeos_assistant
    USING (workspace_id IS NULL);

ALTER TABLE public.rag_chunks ENABLE ROW LEVEL SECURITY;
CREATE POLICY visible_document_chunks ON public.rag_chunks FOR SELECT TO lifeos_tenant, lifeos_assistant
    USING (EXISTS (SELECT 1 FROM public.rag_documents d
                   WHERE d.document_id = rag_chunks.document_id));

-- dbt recreates tables, so policies must be reinstalled inside each build transaction.
-- This procedure is SECURITY INVOKER (owner privileges required); only the migration
-- owner can invoke it. It is not exposed to either restricted role.
CREATE PROCEDURE identity.secure_finance_mart(target regclass)
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF target IS NULL OR target NOT IN (
        COALESCE(to_regclass('analytics.mart_monthly_cashflow'), 0::oid::regclass),
        COALESCE(to_regclass('analytics.mart_spending_by_category'), 0::oid::regclass)
    ) THEN
        RAISE EXCEPTION 'Unexpected finance mart: %', target;
    END IF;
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', target);
    EXECUTE format('DROP POLICY IF EXISTS tenant_mart ON %s', target);
    EXECUTE format('DROP POLICY IF EXISTS legacy_mart ON %s', target);
    EXECUTE format('CREATE POLICY tenant_mart ON %s FOR SELECT TO lifeos_tenant USING (identity.tenant_account_visible(account_id))', target);
    EXECUTE format('CREATE POLICY legacy_mart ON %s FOR SELECT TO lifeos_assistant USING (identity.legacy_account_visible(account_id))', target);
    EXECUTE format('REVOKE ALL ON %s FROM PUBLIC', target);
    EXECUTE format('GRANT SELECT ON %s TO lifeos_tenant, lifeos_assistant', target);
END
$$;
REVOKE ALL ON PROCEDURE identity.secure_finance_mart(regclass) FROM PUBLIC;

-- Protect existing marts immediately, not only on the next dbt build.
DO $$
BEGIN
    IF to_regclass('analytics.mart_monthly_cashflow') IS NOT NULL THEN
        CALL identity.secure_finance_mart('analytics.mart_monthly_cashflow'::regclass);
    END IF;
    IF to_regclass('analytics.mart_spending_by_category') IS NOT NULL THEN
        CALL identity.secure_finance_mart('analytics.mart_spending_by_category'::regclass);
    END IF;
END
$$;
