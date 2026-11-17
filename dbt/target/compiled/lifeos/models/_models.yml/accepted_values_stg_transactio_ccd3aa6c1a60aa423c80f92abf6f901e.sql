
    
    

with all_values as (

    select
        transaction_type as value_field,
        count(*) as n_records

    from "lifeos"."staging"."stg_transactions"
    group by transaction_type

)

select *
from all_values
where value_field not in (
    'income','expense','transfer'
)


