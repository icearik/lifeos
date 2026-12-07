from assistant_tools.agent import run
from assistant_tools.tools import execute,validate
from decimal import Decimal
import pytest
ID='12345678-1234-1234-1234-123456789abc'
ARGS=dict(month='2026-10',account_id=ID,currency='USD')
class Conn:
    def execute(self,sql,params):
        assert '%s' in sql and ID not in sql
        return self
    def fetchone(self): return tuple(map(Decimal,['100','40','60','0']))
def test_cashflow():
    assert execute('cashflow',ARGS,Conn(),None)['rows'][0]['net_cashflow']=='60'
def test_bad_tool():
    with pytest.raises(ValueError): validate('sql',{})
def test_invalid_month():
    with pytest.raises(ValueError): validate('cashflow',dict(ARGS,month='2026-13'))
def test_agent():
    responses=iter([{'calls':[{'name':'cashflow','args':{'month':'2026-10'}}]},{'answer':'Net is 60','citations':[1]}])
    assert run('net?',ID,lambda n,a:execute(n,a,Conn(),None),lambda *a:next(responses))['status']=='evidence_rendered'
def test_invalid_citation():
    responses=iter([{'calls':[{'name':'cashflow','args':{'month':'2026-10'}}]},{'answer':'bad','citations':[2]}])
    assert run('net?',ID,lambda n,a:execute(n,a,Conn(),None),lambda *a:next(responses))['status']=='evidence_rendered'  # synthesis is no longer called
def test_no_dispatch_on_invalid_plan():
    def dispatch(*a): pytest.fail('must not execute')
    assert run('net?',ID,dispatch,lambda *a:{'calls':[{'name':'cashflow','args':{'month':'2026-10'}},{'name':'sql','args':{}}]})['status']=='failed'
def test_empty():
    assert run('net?',ID,lambda *a:None,lambda *a:{'calls':[]})['status']=='abstained'
