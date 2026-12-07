import pytest
from assistant_tools.generalization import route,prompt
from assistant_tools.agent import Failure
ID='12345678-1234-1234-1234-123456789abc'
def abstain(**kw):
    return dict(dict(action='abstain',calls=[],intent=None,missing_fields=['month'],reason='unsupported_operation'),**kw)
def test_metadata():
    trace={}; d=route('forecast',ID,lambda p,c:abstain(),mode='G6',diagnostics=trace)
    assert d['action']=='abstain' and trace['discarded_abstention_metadata']
@pytest.mark.parametrize('kw',[{'calls':[{'name':'documents','args':{'question':'x'}}]},{'reason':'bad'}])
def test_reject(kw):
    with pytest.raises(Failure): route('forecast',ID,lambda p,c:abstain(**kw),mode='G6')
def test_compare():
    raw=dict(action='execute',calls=[dict(name='compare',args=dict(month='2025-03',previous_month='2025-03'))],intent=None,missing_fields=[],reason=None)
    assert route('Compare 2025-03 with another month',ID,lambda p,c:raw,mode='G6')['missing_fields']==['previous_month']
def test_baseline():
    assert prompt('G5')==prompt('G6')
    with pytest.raises(Failure): route('forecast',ID,lambda p,c:abstain(),mode='G5')
