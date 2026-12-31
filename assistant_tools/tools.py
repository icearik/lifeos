"""Fixed read-only analytics queries; no model-supplied SQL."""
import re
from datetime import date
from uuid import UUID
from decimal import Decimal

NAMES = ('cashflow', 'spending', 'compare', 'documents')

def month(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}', value):
        raise ValueError('Expected YYYY-MM')
    return date.fromisoformat(value+'-01')

def validate(name, args):
    if name not in NAMES or not isinstance(args, dict):
        raise ValueError('Unknown tool or invalid arguments')
    required = {'question'} if name == 'documents' else {'month', 'account_id', 'currency'}
    if name == 'compare': required |= {'previous_month'}
    if set(args) != required: raise ValueError('Unexpected or missing arguments')
    if name == 'documents':
        if not isinstance(args['question'], str) or not 1 <= len(args['question'].strip()) <= 500: raise ValueError('Invalid search question')
    else:
        month(args['month']); UUID(args['account_id'])
        if args['currency'] != 'USD': raise ValueError('Only USD supported')
        if name == 'compare': month(args['previous_month'])
    return args

def money(x): return str(x) if isinstance(x, Decimal) else x

def execute(name, args, conn, embedder_factory, *, workspace_id=None, prepared_query=None):
    validate(name,args)
    if name == 'documents':
        from rag.core import retrieve, retrieve_prepared
        if prepared_query is not None:
            rows = retrieve_prepared(prepared_query, conn=conn, limit=4, workspace_id=workspace_id)
        else:
            rows = retrieve(args['question'], conn=conn, embedder=embedder_factory(),
                            limit=4, workspace_id=workspace_id)
        return {'source':'rag_chunks','rows':rows}
    params=(UUID(args['account_id']),args['currency'],month(args['month']))
    if name == 'spending':
        rows=conn.execute('SELECT category, spending_total FROM analytics.mart_spending_by_category WHERE account_id=%s AND currency=%s AND transaction_month=%s ORDER BY spending_total DESC, category LIMIT 20',params).fetchall()
        return {'source':'analytics.mart_spending_by_category','scope':args,'rows':[{'category':r[0],'spending_total':money(r[1])} for r in rows], 'limit':20}
    def cash(m):
        r=conn.execute('SELECT income_total, expense_total, net_cashflow, transfer_net FROM analytics.mart_monthly_cashflow WHERE account_id=%s AND currency=%s AND transaction_month=%s',(params[0],params[1],month(m))).fetchone()
        return dict(zip(('income','expenses','net_cashflow','transfer_net'),map(money,r))) if r else None
    current=cash(args['month'])
    result={'source':'analytics.mart_monthly_cashflow','scope':args,'rows':[current] if current else []}
    if name=='compare':
        previous=cash(args['previous_month']); result['previous']=previous
        result['net_change']=str(Decimal(current['net_cashflow'])-Decimal(previous['net_cashflow'])) if current and previous else None
    return result
