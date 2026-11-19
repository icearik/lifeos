import pytest
from pathlib import Path
from rag.core import chunks, _vector, answer, index_file

class FakeEmbedder:
    name = 'test-embedder'
    def encode(self, texts):
        return [[1.0] + [0.0] * 383 for _ in texts]


def test_chunks_overlap():
    assert chunks('a b c d e', size=3, overlap=1) == ['a b c', 'c d e']


def test_invalid_chunk_settings():
    with pytest.raises(ValueError):
        chunks('a b', size=2, overlap=2)


def test_vector_dimension():
    with pytest.raises(ValueError):
        _vector([1.0])


def test_no_evidence_abstains():
    assert answer('unknown', [])['citations'] == []


def test_citation_exact_passage():
    result = answer('What?', [{'source_key':'demo','chunk':0,'similarity':0.9,'text':'A known fact'}])
    assert 'A known fact' in result['answer']
    assert result['citations'][0]['source_key'] == 'demo'


def test_reject_bad_file(tmp_path):
    p = tmp_path / 'x.pdf'
    p.write_bytes(b'data')
    with pytest.raises(ValueError, match='Only'):
        index_file(p, source_key='test', conn=None, embedder=FakeEmbedder())
