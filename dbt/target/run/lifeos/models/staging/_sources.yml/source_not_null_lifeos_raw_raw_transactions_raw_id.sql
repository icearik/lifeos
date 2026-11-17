
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select raw_id
from "lifeos"."public"."raw_transactions"
where raw_id is null



  
  
      
    ) dbt_internal_test