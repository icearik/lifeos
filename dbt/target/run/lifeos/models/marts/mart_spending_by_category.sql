
  
    

  create  table "lifeos"."analytics"."mart_spending_by_category__dbt_tmp"
  
  
    as
  
  (
    select
    account_id, currency, transaction_month, category,
    count(*) as expense_transaction_count,
    sum(expense_amount)::numeric(18,2) as spending_total
from "lifeos"."analytics"."fct_transactions"
where transaction_type = 'expense'
group by account_id, currency, transaction_month, category
  );
  