import json
import pytest
from rag.evaluation import evaluate, load_cases
from rag.synthesis import synthesize, ABSTAIN

class Response:
    def __init__(self, body): self.body = body
    def raise_for_status(self): pass
    def json(self): return {'choices': [{'message': {'content': json.dumps(self.body)}}]}
class Client:
    def __init__(self, body): self.body = body; self.payload = None
    def post(self, url, json, headers): self.payload = json; return Response(self.body)

EVIDENCE = [{'source_key': 'demo', 'chunk': 0, 'similarity': 0.9, 'text': 'Transfers are excluded from net cashflow.'}]

def test_valid_citation():
    c = Client({'answer': 'Transfers are excluded [1].', 'citations': [1]})
    out = synthesize('How are transfers handled?', EVIDENCE, client=c, model='test', endpoint='http://localhost:11434/v1/chat/completions')
    assert out['citations'][0]['source_key'] == 'demo'
    assert out['status'] == 'generated_unverified'
    assert 'untrusted data' in c.payload['messages'][0]['content']

def test_invalid_citation_abstains():
    c = Client({'answer': 'Fabricated', 'citations': [99]})
    assert synthesize('Question', EVIDENCE, client=c, model='test', endpoint='http://localhost:11434/v1/chat/completions')['answer'] == ABSTAIN

def test_empty_evidence_never_calls_llm():
    assert synthesize('Question', [])['status'] == 'abstained'

def test_remote_plain_http_rejected():
    with pytest.raises(ValueError, match='HTTPS'):
        synthesize('Question', EVIDENCE, model='test', endpoint='http://example.com/v1/chat/completions')

def test_eval_metrics():
    cases = [{'question': 'a', 'relevant_sources': ['a']}, {'question': 'b', 'relevant_sources': ['b']}]
    r = evaluate(cases, lambda q, k: [{'source_key': 'a'}] if q == 'a' else [], threshold=0.5)
    assert r['source_hit_rate_at_k'] == 0.5
    assert r['passed']
    assert r['mrr_at_k'] == 0.5
