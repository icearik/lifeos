import os
import pytest
pytestmark=pytest.mark.skipif(os.getenv('RUN_DB_TESTS')!='1',reason='requires migrated database')
def test_restricted_role():
    import psycopg
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        conn.execute('SET ROLE lifeos_assistant')
        for table in ('analytics.mart_monthly_cashflow','analytics.mart_spending_by_category','public.rag_documents','public.rag_chunks'):
            conn.execute(f'SELECT * FROM {table} LIMIT 1')
            assert not conn.execute('SELECT has_table_privilege(current_user,%s,%s)',(table,'INSERT,UPDATE,DELETE,TRUNCATE')).fetchone()[0]
        assert not conn.execute("SELECT has_table_privilege(current_user,'public.transactions','SELECT')").fetchone()[0]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction(): conn.execute('SELECT * FROM public.transactions LIMIT 1')
