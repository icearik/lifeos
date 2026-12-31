{{ config(grants={'select': ['lifeos_assistant', 'lifeos_tenant']},
          post_hook="CALL identity.secure_finance_mart('{{ this }}'::regclass)") }}
select
    account_id, currency, transaction_month,
    count(*) as transaction_count,
    sum(income_amount)::numeric(18,2) as income_total,
    sum(expense_amount)::numeric(18,2) as expense_total,
    sum(transfer_amount)::numeric(18,2) as transfer_net,
    sum(net_cashflow_amount)::numeric(18,2) as net_cashflow
from {{ ref('fct_transactions') }}
group by account_id, currency, transaction_month
