
    
    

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


