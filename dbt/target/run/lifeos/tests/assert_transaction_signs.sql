
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  select transaction_id
from "lifeos"."analytics"."fct_transactions"
where (transaction_type = 'income' and amount <= 0)
   or (transaction_type = 'expense' and amount >= 0)
   or amount = 0
  
  
      
    ) dbt_internal_test