import argparse,json,time
from collections import Counter
from pathlib import Path
from .agent import model_call,plan,PLAN,LEGACY_PLAN,SIMPLE_PLAN,Failure
ID='12345678-1234-1234-1234-123456789abc'
MODES={'E0':(LEGACY_PLAN,True,False,15),'E1':(LEGACY_PLAN,True,False,None),'E2':(LEGACY_PLAN,True,True,None),'E3':(SIMPLE_PLAN,False,True,None),'E4':(PLAN,False,True,None)}
def score(cases,call=None,mode='E4'):
    prompt,legacy,json_mode,timeout=MODES[mode]
    results=[]; tp=fp=fn=0
    if not cases: raise ValueError('Empty benchmark')
    for c in cases:
        expected=set(c['tools']); actual=set(); valid=True; args_ok=False; error=None; start=time.monotonic(); raw=None
        try:
            data=dict(question=c['question'])
            if legacy: data['account_id']=ID
            raw=call(prompt,data) if call else model_call(prompt,data,json_mode=json_mode,timeout=timeout)
            calls=plan(raw,ID,legacy=legacy)
            actual={x['name'] for x in calls}
            args_ok=all(any(x['name']==n and all(x['args'].get(k)==v for k,v in a.items()) for x in calls) for n,a in c['arguments'].items())
        except Failure as e: valid=False; error=dict(code=e.code,detail=e.detail)
        tp+=len(expected&actual); fp+=len(actual-expected); fn+=len(expected-actual)
        results.append(dict(id=c['id'],category=c.get('category','unknown'),valid=valid,exact=valid and expected==actual,arguments=valid and expected==actual and args_ok,expected_tools=sorted(expected),actual_tools=sorted(actual),error=error,latency_ms=round((time.monotonic()-start)*1000,2)))
    def metrics(rows): return {k+'_accuracy':sum(r[k] for r in rows)/len(rows) for k in ('exact','arguments','valid')}
    m=metrics(results)
    return dict(mode=mode,exact_accuracy=m['exact_accuracy'],argument_accuracy=m['arguments_accuracy'],validity_rate=m['valid_accuracy'],precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),failure_breakdown=dict(Counter(r['error']['detail'] for r in results if r['error'])),by_category={cat:metrics([r for r in results if r['category']==cat]) for cat in sorted({r['category'] for r in results})},results=results)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('cases',type=Path); p.add_argument('--mode',choices=MODES,default='E4'); a=p.parse_args(); print(json.dumps(score(json.loads(a.cases.read_text()),mode=a.mode),indent=2))
