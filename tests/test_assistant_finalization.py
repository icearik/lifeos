import json
from pathlib import Path
import pytest
from assistant_tools.generalization import route,prompt
from assistant_tools.benchmark_integrity import validate_cases,digest,metadata
ROOT=Path(__file__).parent/'assistant_benchmark'
def test_final_dataset():
    cases=json.loads((ROOT/'final.json').read_text()); old=json.loads((ROOT/'heldout.json').read_text())
    assert len(cases)==100 and validate_cases(cases)
    assert not {c['question'].casefold() for c in cases}&{c['question'].casefold() for c in old}
    assert sum(c['action']=='execute' for c in cases)==55
    assert sum(len(c['tools']) for c in cases)==70
    assert len(digest(cases))==64
    assert metadata(cases,'G6',False)['case_count']==100
    with pytest.raises(ValueError): validate_cases(cases+[cases[0]])
def test_default_frozen():
    raw=dict(action='abstain',calls=[],intent=None,missing_fields=['month'],reason='unsupported_operation')
    def call(p,c):
        assert p==prompt('G6')==prompt('G5')
        return raw
    assert route('Forecast income','12345678-1234-1234-1234-123456789abc',call)['action']=='abstain'
