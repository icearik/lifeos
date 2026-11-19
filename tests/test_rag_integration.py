import os
from pathlib import Path
import pytest
import psycopg
from rag.core import index_file, retrieve
from test_rag import FakeEmbedder

@pytest.mark.skipif(os.getenv('RUN_RAG_DB_TESTS') != '1', reason='Requires migrated PostgreSQL')
def test_index_idempotent_update_and_retrieve(tmp_path):
    path = tmp_path / 'example.md'
    path.write_text('Alpha synthetic policy is used for tests.')
    embedder = FakeEmbedder()
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        try:
            first = index_file(path, source_key='ci/synthetic-policy', conn=conn, embedder=embedder)
            second = index_file(path, source_key='ci/synthetic-policy', conn=conn, embedder=embedder)
            assert first['status'] == 'indexed'
            assert second['status'] == 'skipped'
            assert any(x['source_key'] == 'ci/synthetic-policy' for x in retrieve('alpha', conn=conn, embedder=embedder))
            path.write_text('Beta revised synthetic policy.')
            third = index_file(path, source_key='ci/synthetic-policy', conn=conn, embedder=embedder)
            assert third['status'] == 'indexed'
            row = conn.execute('SELECT count(*) FROM rag_chunks WHERE document_id=%s', (third['document_id'],)).fetchone()
            assert row[0] == 1
        finally:
            conn.execute("DELETE FROM rag_documents WHERE source_key='ci/synthetic-policy'")
