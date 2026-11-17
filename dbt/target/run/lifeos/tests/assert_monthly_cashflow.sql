
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  with expected as (
    select account_id, currency, transaction_month,
           sum(net_cashflow_amount)::numeric(18,2) as expected_net,
           sum(expense_amount)::numeric(18,2) as expected_expense,
           count(*) as expected_count
    from "lifeos"."analytics"."fct_transactions"
    group by 1,2,3
)
select m.account_id, m.transaction_month
from "lifeos"."analytics"."mart_monthly_cashflow" m
full outer join expected e
  on m.account_id = e.account_id and m.currency = e.currency
 and m.transaction_month = e.transaction_month
where m.account_id is null or e.account_id is null
   or m.net_cashflow is distinct from e.expected_net
   or m.expense_total is distinct from e.expected_expense
   or m.transaction_count is distinct from e.expected_count
  
  
      
    ) dbt_internal_test