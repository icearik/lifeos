"""Dataset integrity and reproducibility metadata; no private inputs."""
import hashlib,json,os
from collections import Counter
from .decision import explicit_months
from .generalization import prompt
from .policy import RULES

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def validate_cases(cases):
    if not isinstance(cases,list) or not cases: raise ValueError('Empty or invalid benchmark')
    ids=set(); questions=set()
    for c in cases:
        q=c['question']; key=' '.join(q.casefold().split())
        if not key or c['id'] in ids or key in questions: raise ValueError('Duplicate ID/question or empty question')
        ids.add(c['id']); questions.add(key)
        tools=c['tools']; args=c['arguments']; action=c['action']
        if action not in ('execute','clarify','abstain') or len(tools)!=len(set(tools)) or set(tools)!=set(args) or bool(tools)!=(action=='execute'): raise ValueError('Invalid action/tools')
        for n,a in args.items():
            expected={'cashflow':{'month'},'spending':{'month'},'compare':{'month','previous_month'},'documents':set()}
            if n not in expected or set(a)!=expected[n] or any(v not in explicit_months(q) for v in a.values()): raise ValueError('Invalid expected arguments')
            if n=='compare' and a['month']==a['previous_month']: raise ValueError('Identical comparison months')
        if action=='clarify':
            i=c['intent']; f=c['missing_fields']
            if i not in ('cashflow','spending','compare') or not f or len(f)!=len(set(f)) or not set(f)<=({'month','previous_month'} if i=='compare' else {'month'}): raise ValueError('Invalid clarification')
    return True

def metadata(cases,mode,replay):
    return dict(dataset_sha256=digest(cases),case_count=len(cases),category_counts=dict(Counter(c['category'] for c in cases)),prompt_sha256=digest(prompt(mode)),model=None if replay else os.getenv('LIFEOS_LLM_MODEL'),evaluation_kind='offline_replay' if replay else 'live_inference',temperature=0,json_mode=True,policy_rules_sha256=digest(RULES) if mode=='G8' else None)
