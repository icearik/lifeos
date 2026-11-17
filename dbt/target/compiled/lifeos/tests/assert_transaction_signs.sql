select transaction_id
from "lifeos"."analytics"."fct_transactions"
where (transaction_type = 'income' and amount <= 0)
   or (transaction_type = 'expense' and amount >= 0)
   or amount = 0