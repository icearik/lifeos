{{ config(grants={'select': ['lifeos_assistant', 'lifeos_tenant']},
          post_hook="CALL identity.secure_finance_mart('{{ this }}'::regclass)") }}
select
    account_id, currency, transaction_month, category,
    count(*) as expense_transaction_count,
    sum(expense_amount)::numeric(18,2) as spending_total
from {{ ref('fct_transactions') }}
where transaction_type = 'expense'
group by account_id, currency, transaction_month, category
