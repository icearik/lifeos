
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select spending_total
from "lifeos"."analytics"."mart_spending_by_category"
where spending_total is null



  
  
      
    ) dbt_internal_test