import os
import pytest
from assistant_tools.tools import execute

@pytest.mark.skipif(os.getenv('RUN_DB_TESTS')!='1',reason='requires built dbt marts')
def test_real_marts():
    import psycopg
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        row=conn.execute('SELECT account_id,currency,transaction_month,income_total,expense_total,net_cashflow FROM analytics.mart_monthly_cashflow ORDER BY account_id,transaction_month LIMIT 1').fetchone()
        assert row is not None
        args=dict(account_id=str(row[0]),currency=row[1],month=row[2].strftime('%Y-%m'))
        result=execute('cashflow',args,conn,None)['rows'][0]
        assert result['net_cashflow']==str(row[5])
        execute('spending',args,conn,None)
        execute('compare',dict(args,previous_month=args['month']),conn,None)
