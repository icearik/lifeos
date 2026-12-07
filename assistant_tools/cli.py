import argparse,json,os
from functools import lru_cache
from .tools import execute
from .agent import run

def main():
    import psycopg
    from rag.core import LocalEmbedder
    p=argparse.ArgumentParser(); p.add_argument('--account-id',required=True)
    sub=p.add_subparsers(dest='mode',required=True)
    sub.add_parser('ask').add_argument('question'); sub.add_parser('brief').add_argument('month')
    a=p.parse_args(); url=os.getenv('ASSISTANT_DATABASE_URL')
    if not url: p.error('ASSISTANT_DATABASE_URL is required; no privileged fallback')
    with psycopg.connect(url,connect_timeout=5) as conn:
        conn.execute('SET TRANSACTION READ ONLY'); conn.execute("SET LOCAL statement_timeout = '5s'")
        if conn.execute('SELECT current_user').fetchone()[0]!='lifeos_assistant': p.error('Expected lifeos_assistant role')
        factory=lru_cache(maxsize=1)(LocalEmbedder)
        dispatch=lambda n,v:execute(n,v,conn,factory)
        if a.mode=='ask': result=run(a.question,a.account_id,dispatch,actions=True)
        else:
            args=dict(month=a.month,account_id=a.account_id,currency='USD'); result={n:dispatch(n,args) for n in ('cashflow','spending')}
    print(json.dumps(result,indent=2)); return int(result.get('status')=='failed')
if __name__=='__main__': raise SystemExit(main())
