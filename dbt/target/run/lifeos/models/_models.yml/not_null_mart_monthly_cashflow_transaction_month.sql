
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select transaction_month
from "lifeos"."analytics"."mart_monthly_cashflow"
where transaction_month is null



  
  
      
    ) dbt_internal_test