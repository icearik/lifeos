
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  with categories as (
    select account_id, currency, transaction_month,
           sum(spending_total)::numeric(18,2) as category_spend
    from "lifeos"."analytics"."mart_spending_by_category"
    group by 1,2,3
)
select c.account_id, c.transaction_month
from categories c
join "lifeos"."analytics"."mart_monthly_cashflow" m
  on c.account_id = m.account_id and c.currency = m.currency
 and c.transaction_month = m.transaction_month
where c.category_spend is distinct from m.expense_total
  
  
      
    ) dbt_internal_test