
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select source_name
from "lifeos"."public"."transactions"
where source_name is null



  
  
      
    ) dbt_internal_test