import pytest
from assistant_tools.generalization import route
from assistant_tools.agent import Failure
ID='12345678-1234-1234-1234-123456789abc'
def raw(calls): return dict(action='execute',calls=calls,intent=None,missing_fields=[],reason=None)
def test_grounded_hybrid():
    trace={}; d=route('2022-07 expenses and warranty',ID,lambda p,c:raw([dict(name='spending',args={'month':'2022-07'}),dict(name='documents',args={'question':'warranty'})]),diagnostics=trace)
    assert len(d['calls'])==2 and d['calls'][0]['args']['account_id']==ID and trace['stage']=='accepted'
def test_ungrounded():
    trace={}; d=route('compare my months',ID,lambda p,c:raw([dict(name='compare',args={'month':'2022-07','previous_month':'2022-06'})]),diagnostics=trace)
    assert d['action']=='clarify' and trace['stage']=='temporal_grounding'
def test_scope_rejected():
    with pytest.raises(Failure): route('2022-07 income',ID,lambda p,c:raw([dict(name='cashflow',args={'month':'2022-07','account_id':ID})]))
def test_abstain_cannot_dispatch():
    with pytest.raises(Failure): route('delete',ID,lambda p,c:dict(raw([dict(name='documents',args={'question':'x'})]),action='abstain',reason='prohibited_operation'))
