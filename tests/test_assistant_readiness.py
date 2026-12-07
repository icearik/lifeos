import json
from pathlib import Path
import pytest
from assistant_tools.decision import decide
from assistant_tools.evaluation import ID
from assistant_tools.agent import Failure,model_call
from assistant_tools.readiness import score
import httpx

def test_grounding():
    d=decide({'action':'execute','calls':[{'name':'compare','args':{'month':'2025-01','previous_month':'2024-12'}}]},ID,'Compare my months')
    assert d['action']=='clarify' and not d['calls']
def test_scope():
    with pytest.raises(Failure): decide({'action':'execute','calls':[{'name':'cashflow','args':{'month':'2025-01','account_id':ID}}]},ID,'2025-01')
def test_dataset():
    cases=json.loads((Path(__file__).parent/'assistant_benchmark/heldout.json').read_text()); assert len(cases)==len({c['question'] for c in cases})==100
    r=score(cases,lambda p,d:{'action':'abstain','reason':'unsupported_operation','calls':[]}); assert r['validity_rate']==1 and r['recall']==0 and r['unsupported_abstention']==1
@pytest.mark.parametrize('codes,expected', [([503,200],2),([401],1),([503,503,503],3)])
def test_retry(monkeypatch,codes,expected):
    monkeypatch.setenv('LIFEOS_LLM_ENDPOINT','http://localhost:11434/v1/chat/completions'); monkeypatch.setenv('LIFEOS_LLM_MODEL','test'); monkeypatch.setattr('assistant_tools.agent.time.sleep',lambda _:None)
    count=[]
    def handler(req):
        count.append(1); return httpx.Response(codes[len(count)-1],json={'choices':[{'message':{'content':'{"calls":[]}'}}]})
    original=httpx.Client
    monkeypatch.setattr('assistant_tools.agent.httpx.Client',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    if codes[-1]==200: assert model_call('test',{})=={'calls':[]}
    else:
        with pytest.raises(Failure): model_call('test',{})
    assert len(count)==expected
