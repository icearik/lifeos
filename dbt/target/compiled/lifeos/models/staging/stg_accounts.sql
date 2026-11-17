select
    account_id,
    trim(account_name) as account_name,
    account_type,
    upper(trim(currency)) as currency,
    created_at
from "lifeos"."public"."accounts"