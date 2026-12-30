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


@pytest.mark.skipif(os.getenv('RUN_RAG_DB_TESTS') != '1', reason='Requires migrated PostgreSQL')
def test_workspace_source_key_scoped(tmp_path):
    from uuid import uuid4
    key = f'ci/{uuid4()}'
    path = tmp_path / 'same.md'
    embedder = FakeEmbedder()
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        # Everything lives in a transaction that rolls back even on failure.
        with conn.transaction(force_rollback=True):
            a, b = [conn.execute("INSERT INTO identity.workspaces(name) VALUES ('Synthetic') RETURNING workspace_id").fetchone()[0]
                    for _ in range(2)]
            results = []
            for ws, contents in ((a, 'workspace one secret'), (b, 'workspace two secret'), (None, 'legacy synthetic')):
                path.write_text(contents)
                first = index_file(path, source_key=key, conn=conn, embedder=embedder, workspace_id=ws)
                assert first['status'] == 'indexed'
                assert index_file(path, source_key=key, conn=conn, embedder=embedder, workspace_id=ws)['status'] == 'skipped'
                results.append(first['document_id'])
                # Explicit scope also limits trusted-admin retrieval; RLS is tested separately.
                retrieved = retrieve('synthetic', conn=conn, embedder=embedder, limit=20, workspace_id=ws)
                assert [r['text'] for r in retrieved if r['source_key'] == key] == [contents]
            assert len(set(results)) == 3
            path.write_text('updated one')
            index_file(path, source_key=key, conn=conn, embedder=embedder, workspace_id=a)
            assert conn.execute("SELECT content FROM rag_chunks WHERE document_id=%s", (results[1],)).fetchone()[0] == 'workspace two secret'
