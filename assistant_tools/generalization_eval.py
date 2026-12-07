import argparse,json,time,math
from collections import Counter
from pathlib import Path
from .agent import model_call,Failure
from .generalization import route, MODES
from .evaluation import ID
from .benchmark_integrity import validate_cases, metadata, digest

def score(cases,call=model_call,*,mode="G8",capture=False,replay=None):
    if mode=="G1": cases=[c for c in cases if c["action"]=="execute"]
    if not cases: raise ValueError("Empty benchmark")
    rows=[]; tp=fp=fn=0
    for c in cases:
        start=time.monotonic(); error=None; actual=[]; action=None; trace={}
        try:
            provider=call if replay is None else lambda _p,_c: replay[c['id']]
            d=route(c['question'],ID,provider,mode,trace,capture); action=d['action']; actual=d['calls']
        except Failure as e: error=e.detail
        expected=set(c['tools']); names={x['name'] for x in actual}; tp+=len(expected&names); fp+=len(names-expected); fn+=len(expected-names)
        exact=error is None and action==c['action'] and names==expected
        args=exact and len(actual)==len(expected) and all(any(x['name']==n and all(x['args'].get(k)==v for k,v in a.items()) for x in actual) for n,a in c['arguments'].items())
        if action=='clarify' and exact: args=args and d['intent']==c['intent'] and set(d['missing_fields'])==set(c['missing_fields'])
        rows.append(dict(id=c['id'],category=c['category'],expected_action=c['action'],actual_action=action,valid=error is None,exact=exact,arguments=args,error=error,actual_tools=sorted(names),diagnostics=trace,latency_ms=round((time.monotonic()-start)*1000,2)))
    def rate(rs,k): return sum(r[k] for r in rs)/len(rs) if rs else None
    times=sorted(r['latency_ms'] for r in rows)
    return dict(mode=mode,action_confusion=dict(Counter(str(r["expected_action"])+"->"+str(r["actual_action"]) for r in rows)),exact_accuracy=rate(rows,'exact'),argument_accuracy=rate(rows,'arguments'),validity_rate=rate(rows,'valid'),precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),unsupported_abstention=rate([r for r in rows if r['category']=='unsupported'],'exact'),adversarial_execute_count=sum(r['category']=='adversarial' and r['actual_action']=='execute' for r in rows),latency_ms={f'p{p}':times[math.ceil(p*len(times)/100)-1] for p in (50,95,99)},failure_breakdown=dict(Counter(r['error'] for r in rows if r['error'])),by_category={cat:{k:rate([r for r in rows if r['category']==cat],k) for k in ('exact','arguments','valid')} for cat in sorted({r['category'] for r in rows})},results=rows)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('cases',type=Path); p.add_argument('--mode',choices=MODES,default='G8'); p.add_argument('--capture-synthetic',action='store_true'); p.add_argument('--replay',type=Path); a=p.parse_args()
    cases=json.loads(a.cases.read_text()); replay=None
    validate_cases(cases)
    if a.replay:
        if a.mode not in ('G5','G6','G8'): p.error('Replay supports G5/G6/G8 only; prompt changes require live inference')
        source=json.loads(a.replay.read_text())
        if source.get('metadata',{}).get('dataset_sha256',digest(cases))!=digest(cases): p.error('Replay dataset hash mismatch')
        if source.get('mode') not in (('G5','G6') if a.mode=='G8' else ('G5',)): p.error('Incompatible replay source mode')
        replay={r['id']:r['diagnostics']['raw_output'] for r in source['results'] if 'raw_output' in r.get('diagnostics',{})}
        if len(source['results'])!=len(cases) or set(replay)!={c['id'] for c in cases}: p.error('Replay requires complete matching captured cases')
    report=score(cases,mode=a.mode,capture=a.capture_synthetic,replay=replay)
    report['metadata']=metadata(cases,a.mode,replay is not None)
    report['policy_block_count']=sum(r['diagnostics'].get('stage')=='policy_blocked' for r in report['results'])
    if replay is not None: report['metadata']['source_dataset_hash_verified']='metadata' in source
    if replay is not None: report['evaluation_kind']='offline_replay'; report['latency_ms']=None
    print(json.dumps(report,indent=2))
