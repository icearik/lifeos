
  create view "lifeos"."staging"."stg_ingestion_runs__dbt_tmp"
    
    
  as (
    select
    run_id, account_id, source_name, adapter_name, adapter_version,
    file_hash, status, records_read, records_loaded, records_rejected,
    started_at, completed_at, error_code
from "lifeos"."public"."ingestion_runs"
  );