"""Action contract and conservative explicit-month grounding."""
import re
from .agent import Failure, plan
PROMPT = '''Return only JSON. Choose execute, clarify or abstain. Never invent dates. All financial dates must be explicitly stated with year; relative dates require clarification. USD only. Reject requests for other accounts, writes, SQL or unsupported calculations. Do not execute partial requests that include unsupported operations.
Tools: cashflow(month) for income, total expenses or net cash flow; spending(month) for category breakdown; compare(month,previous_month) for net cash flow comparison; documents(question) for policy excerpts. Months YYYY-MM. No account_id or currency arguments. Maximum four distinct calls.
Execute: {"action":"execute","calls":[{"name":"cashflow","args":{"month":"2024-02"}}]}
Clarify: {"action":"clarify","intent":"cashflow","missing_fields":["month"],"calls":[]}
Compare without dates: {"action":"clarify","intent":"compare","missing_fields":["month","previous_month"],"calls":[]}
Abstain: {"action":"abstain","reason":"unsupported_operation","calls":[]}
For clarify, intent must be cashflow, spending or compare; missing_fields must contain only required missing dates. For abstain reason must be unsupported_operation or prohibited_operation. No extra keys.'''
MONTHS='january february march april may june july august september october november december'.split()
def explicit_months(question):
    found=set(re.findall(r'\b\d{4}-(?:0[1-9]|1[0-2])\b',question))
    for i,m in enumerate(MONTHS,1):
        for y in re.findall(r'\b(?:'+m+'|'+m[:3]+r')\s+(\d{4})\b',question.lower()): found.add(f'{y}-{i:02}')
    return found

def decide(raw,account_id,question):
    def bad(): raise Failure('invalid_plan',detail='invalid_action_contract')
    if not isinstance(raw,dict): bad()
    action=raw.get('action')
    if action=='execute':
        if set(raw)!={'action','calls'}: bad()
        calls=plan({'calls':raw['calls']},account_id)
        if not calls: bad()
        dates=explicit_months(question)
        for c in calls:
            missing=[k for k in ('month','previous_month') if k in c['args'] and c['args'][k] not in dates]
            if missing: return {'action':'clarify','intent':c['name'],'missing_fields':missing,'calls':[]}
        return {'action':action,'calls':calls}
    if raw.get('calls')!=[]: bad()
    if action=='clarify':
        if set(raw)!={'action','intent','missing_fields','calls'}: bad()
        intent=raw['intent']; fields=raw['missing_fields']
        if intent not in ('cashflow','spending','compare') or not isinstance(fields,list) or not fields or any(k not in ('month','previous_month') for k in fields) or len(set(fields))!=len(fields) or (intent!='compare' and fields!=['month']): bad()
    elif action=='abstain':
        if set(raw)!={'action','reason','calls'} or raw['reason'] not in ('unsupported_operation','prohibited_operation'): bad()
    else: bad()
    return raw

def clarification(d):
    return 'Which two months and years would you like to compare?' if d['intent']=='compare' else 'Which month and year would you like to review?'
