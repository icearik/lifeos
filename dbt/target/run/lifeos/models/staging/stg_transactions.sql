
  create view "lifeos"."staging"."stg_transactions__dbt_tmp"
    
    
  as (
    select
    transaction_id,
    account_id,
    source_name,
    source_transaction_id,
    raw_id,
    transaction_date,
    trim(description) as description,
    nullif(trim(merchant), '') as merchant,
    amount::numeric(18,2) as amount,
    upper(trim(currency)) as currency,
    coalesce(nullif(trim(category), ''), 'Uncategorized') as category,
    transaction_type,
    created_at
from "lifeos"."public"."transactions"
  );