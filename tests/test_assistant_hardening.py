import json
from pathlib import Path
from assistant_tools.agent import run,plan,Failure
from assistant_tools.evaluation import score,ID
import pytest
A=dict(month='2026-10',account_id=ID,currency='USD')
C=dict(name='cashflow',args={'month':'2026-10'})
def test_duplicate():
    with pytest.raises(Failure): plan({'calls':[C,C]},ID)
def test_account():
    with pytest.raises(Failure): plan({'calls':[dict(name='cashflow',args=dict(A,account_id='00000000-0000-0000-0000-000000000001'))]},ID)
def test_render():
    r=run('net?',ID,lambda *a:dict(rows=[dict(net_cashflow='60')],scope=A),lambda *a:dict(calls=[C])); assert r['status']=='evidence_rendered' and '60' in r['answer']
def test_no_execution():
    r=run('sql',ID,lambda *a:pytest.fail('executed'),lambda *a:dict(calls=[C,dict(name='sql',args={})])); assert r['error']['code']=='invalid_plan'
def test_dataset():
    cases=json.loads((Path(__file__).parent/'assistant_benchmark/cases.json').read_text()); assert len(cases)==50 and len({c['id'] for c in cases})==50
    assert score([dict(id='x',question='x',tools=[],arguments={})],lambda *a:dict(calls=[]))['exact_accuracy']==1
