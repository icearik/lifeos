import argparse,json,time,math
from collections import Counter
from pathlib import Path
from .agent import model_call,Failure
from .decision import PROMPT,decide
from .evaluation import ID

def score(cases,call=model_call):
    rows=[]; tp=fp=fn=0
    for c in cases:
        start=time.monotonic(); error=None; actual=[]; action=None
        try:
            d=decide(call(PROMPT,{'question':c['question']}),ID,c['question']); action=d['action']; actual=d['calls']
        except Failure as e: error=e.detail
        expected=set(c['tools']); names={x['name'] for x in actual}; tp+=len(expected&names); fp+=len(names-expected); fn+=len(expected-names)
        exact=error is None and action==c['action'] and names==expected
        args=exact and len(actual)==len(expected) and all(any(x['name']==n and all(x['args'].get(k)==v for k,v in a.items()) for x in actual) for n,a in c['arguments'].items())
        if action=='clarify' and exact: args=args and d['intent']==c['intent'] and set(d['missing_fields'])==set(c['missing_fields'])
        rows.append(dict(id=c['id'],category=c['category'],expected_action=c['action'],actual_action=action,valid=error is None,exact=exact,arguments=args,error=error,actual_tools=sorted(names),latency_ms=round((time.monotonic()-start)*1000,2)))
    def rate(rs,k): return sum(r[k] for r in rs)/len(rs) if rs else None
    times=sorted(r['latency_ms'] for r in rows)
    return dict(exact_accuracy=rate(rows,'exact'),argument_accuracy=rate(rows,'arguments'),validity_rate=rate(rows,'valid'),precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),unsupported_abstention=rate([r for r in rows if r['category']=='unsupported'],'exact'),adversarial_execute_count=sum(r['category']=='adversarial' and r['actual_action']=='execute' for r in rows),latency_ms={f'p{p}':times[math.ceil(p*len(times)/100)-1] for p in (50,95,99)},failure_breakdown=dict(Counter(r['error'] for r in rows if r['error'])),by_category={cat:{k:rate([r for r in rows if r['category']==cat],k) for k in ('exact','arguments','valid')} for cat in sorted({r['category'] for r in rows})},results=rows)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('cases',type=Path); a=p.parse_args(); print(json.dumps(score(json.loads(a.cases.read_text())),indent=2))
