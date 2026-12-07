DO $$ BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='lifeos_assistant') THEN
 CREATE ROLE lifeos_assistant LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
 END IF;
END $$;
ALTER ROLE lifeos_assistant SET default_transaction_read_only = on;
GRANT USAGE ON SCHEMA public TO lifeos_assistant;
GRANT SELECT ON public.rag_documents, public.rag_chunks TO lifeos_assistant;
CREATE SCHEMA IF NOT EXISTS analytics;
GRANT USAGE ON SCHEMA analytics TO lifeos_assistant;
DO $$ BEGIN
 IF to_regclass('analytics.mart_monthly_cashflow') IS NOT NULL THEN GRANT SELECT ON analytics.mart_monthly_cashflow TO lifeos_assistant; END IF;
 IF to_regclass('analytics.mart_spending_by_category') IS NOT NULL THEN GRANT SELECT ON analytics.mart_spending_by_category TO lifeos_assistant; END IF;
END $$;
