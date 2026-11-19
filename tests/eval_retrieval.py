"""CI evaluation: source recall@k on a controlled synthetic corpus."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import psycopg
from rag.core import index_file, retrieve
from test_rag import FakeEmbedder

# Deterministic fake vectors validate retrieval plumbing, not semantic quality.
# Real semantic recall evaluation requires a model-specific labeled dataset.
def main():
    with TemporaryDirectory() as directory, psycopg.connect(os.environ['DATABASE_URL']) as conn:
        p = Path(directory) / 'fixture.md'
        p.write_text('A synthetic example about LifeOS financial data.')
        try:
            index_file(p, source_key='ci/evaluation', conn=conn, embedder=FakeEmbedder())
            hits = retrieve('synthetic', conn=conn, embedder=FakeEmbedder(), limit=10)
            assert any(h['source_key'] == 'ci/evaluation' for h in hits), 'Recall@10 below 1.0'
            print('Synthetic fixture source recall@10 = 1.0 (plumbing test only)')
        finally:
            conn.execute("DELETE FROM rag_documents WHERE source_key='ci/evaluation'")

if __name__ == '__main__':
    main()
