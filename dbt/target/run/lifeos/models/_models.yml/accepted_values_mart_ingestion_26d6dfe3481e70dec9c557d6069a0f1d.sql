
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    

with all_values as (

    select
        is_reconciled as value_field,
        count(*) as n_records

    from "lifeos"."analytics"."mart_ingestion_reconciliation"
    group by is_reconciled

)

select *
from all_values
where value_field not in (
    True
)



  
  
      
    ) dbt_internal_test