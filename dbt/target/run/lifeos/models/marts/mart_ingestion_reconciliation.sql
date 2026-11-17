
  
    

  create  table "lifeos"."analytics"."mart_ingestion_reconciliation__dbt_tmp"
  
  
    as
  
  (
    with raw_counts as (
    select run_id, count(*) as raw_record_count
    from "lifeos"."public"."raw_transactions"
    group by run_id
), normalized_counts as (
    select r.run_id, count(t.transaction_id) as normalized_record_count
    from "lifeos"."public"."raw_transactions" r
    left join "lifeos"."public"."transactions" t on t.raw_id = r.raw_id
    group by r.run_id
)
select
    ir.run_id, ir.account_id, ir.source_name, ir.started_at,
    ir.records_read, ir.records_loaded,
    coalesce(rc.raw_record_count, 0) as raw_record_count,
    coalesce(nc.normalized_record_count, 0) as normalized_record_count,
    (ir.records_loaded = coalesce(rc.raw_record_count, 0)
       and ir.records_loaded = coalesce(nc.normalized_record_count, 0)) as is_reconciled
from "lifeos"."staging"."stg_ingestion_runs" ir
left join raw_counts rc on rc.run_id = ir.run_id
left join normalized_counts nc on nc.run_id = ir.run_id
where ir.status = 'completed'
  );
  