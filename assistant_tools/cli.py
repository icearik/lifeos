import argparse,json
from .tools import execute
from .agent import run

def main():
    from rag.core import connect, LocalEmbedder
    p=argparse.ArgumentParser(); p.add_argument('--account-id',required=True)
    sub=p.add_subparsers(dest='mode',required=True)
    ask=sub.add_parser('ask'); ask.add_argument('question')
    brief=sub.add_parser('brief'); brief.add_argument('month')
    a=p.parse_args()
    with connect() as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        conn.execute("SET LOCAL statement_timeout = '5s'")
        dispatch=lambda n,v:execute(n,v,conn,LocalEmbedder)
        if a.mode=='ask': result=run(a.question,a.account_id,dispatch)
        else:
            args=dict(month=a.month,account_id=a.account_id,currency='USD')
            result={'cashflow':dispatch('cashflow',args),'spending':dispatch('spending',args)}
    print(json.dumps(result,indent=2))
    if result.get('status')=='failed': raise SystemExit(1)
if __name__=='__main__': main()
