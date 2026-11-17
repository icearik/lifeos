
  
    

  create  table "lifeos"."analytics"."fct_transactions__dbt_tmp"
  
  
    as
  
  (
    select
    t.transaction_id, t.account_id, t.source_name, t.source_transaction_id,
    t.raw_id, t.transaction_date, date_trunc('month', t.transaction_date)::date as transaction_month,
    t.description, t.merchant, t.category, t.transaction_type, t.currency,
    t.amount,
    case when t.transaction_type = 'income' then t.amount else 0::numeric end as income_amount,
    case when t.transaction_type = 'expense' then -t.amount else 0::numeric end as expense_amount,
    case when t.transaction_type = 'transfer' then t.amount else 0::numeric end as transfer_amount,
    case when t.transaction_type in ('income', 'expense') then t.amount else 0::numeric end as net_cashflow_amount,
    t.created_at
from "lifeos"."staging"."stg_transactions" t
  );
  