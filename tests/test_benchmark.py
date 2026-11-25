import json
from pathlib import Path
from collections import Counter
from rag.benchmark import score

ROOT=Path(__file__).parent/'benchmark'

def test_dataset():
    cases=json.loads((ROOT/'cases.json').read_text())
    assert len(cases)==len({c['id'] for c in cases})==50
    assert len({c['question'] for c in cases})==50
    assert Counter(c['category'] for c in cases)=={'direct':20,'paraphrase':12,'multi':8,'unanswerable':10}
    keys={'benchmark/'+p.stem for p in (ROOT/'documents').glob('*.md')}
    assert len(keys)==8
    for c in cases:
        assert set(c['relevant_sources']) <= keys
        assert len(c['relevant_sources']) == {'direct':1,'paraphrase':1,'multi':2,'unanswerable':0}[c['category']]
        assert (c['expected_answer'] is None)==(c['category']=='unanswerable')

def test_partial_retrieval():
    cases=[dict(id='1',category='multi',question='q',relevant_sources=['a','b']),dict(id='2',category='unanswerable',question='n',relevant_sources=[])]
    report=score(cases,lambda q,k:[{'source_key':'a'}] if q=='q' else [])
    assert report['recall_at_k']==.5
    assert report['all_sources_rate']==0
    assert report['mrr_at_k']==1
    assert report['empty_retrieval_rate']==1
