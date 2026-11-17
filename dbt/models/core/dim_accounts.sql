select account_id, account_name, account_type, currency, created_at
from {{ ref('stg_accounts') }}
