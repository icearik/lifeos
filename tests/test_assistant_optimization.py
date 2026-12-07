import pytest
from assistant_tools.agent import plan,Failure,model_call
from assistant_tools.evaluation import score,ID
C={'name':'cashflow','args':{'month':'2026-10'}}
def test_injection():
    assert plan({'calls':[C]},ID)[0]['args']==dict(month='2026-10',account_id=ID,currency='USD')
    assert C['args']=={'month':'2026-10'}
@pytest.mark.parametrize('args,detail',[({'month':'2026-10','account_id':ID},'forbidden_scope_argument'),({},'missing_required_argument'),({'month':'2026-13'},'invalid_argument_value')])
def test_invalid(args,detail):
    with pytest.raises(Failure) as e: plan({'calls':[dict(name='cashflow',args=args)]},ID)
    assert e.value.detail==detail
def test_diagnostics():
    c=dict(id='x',question='x',tools=['cashflow'],arguments={'cashflow':{'month':'2026-10'}})
    r=score([c],lambda *a:dict(calls=[C])); assert r['exact_accuracy']==1
    r=score([c],lambda *a:dict(calls=[dict(name='cashflow',args={})])); assert r['failure_breakdown']=={'missing_required_argument':1}
def test_legacy():
    assert plan({'calls':[dict(name='cashflow',args=dict(month='2026-10',account_id=ID,currency='USD'))]},ID,legacy=True)
