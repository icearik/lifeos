
  
    

  create  table "lifeos"."analytics"."dim_accounts__dbt_tmp"
  
  
    as
  
  (
    select account_id, account_name, account_type, currency, created_at
from "lifeos"."staging"."stg_accounts"
  );
  