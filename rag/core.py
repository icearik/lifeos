"""Local document indexing and citation-grounded retrieval.

No documents are sent to a third-party API by this module.
"""
from __future__ import annotations
import hashlib
import os
import re
from pathlib import Path
from dataclasses import dataclass
from uuid import UUID
import psycopg

MODEL = 'sentence-transformers/all-MiniLM-L6-v2'
MAX_BYTES = 1_000_000


def chunks(text: str, size: int = 170, overlap: int = 35) -> list[str]:
    if not 0 <= overlap < size:
        raise ValueError('overlap must be smaller than size')
    words = text.split()
    if not words:
        return []
    result = []
    step = size - overlap
    for start in range(0, len(words), step):
        result.append(' '.join(words[start:start + size]))
        if start + size >= len(words):
            break
    return result


class LocalEmbedder:
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(MODEL)
        self.name = MODEL

    def encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(texts, normalize_embeddings=True)
        return [list(map(float, vector)) for vector in vectors]


def _vector(values: list[float]) -> str:
    if len(values) != 384:
        raise ValueError('Expected 384-dimensional embedding')
    return '[' + ','.join(str(float(v)) for v in values) + ']'


def index_file(path: Path, *, source_key: str, conn, embedder, workspace_id: UUID | None = None) -> dict:
    if not source_key or len(source_key) > 500:
        raise ValueError('source_key required (max 500 chars)')
    if path.suffix.lower() not in ('.txt', '.md'):
        raise ValueError('Only .txt and .md supported in Sprint 5')
    data = path.read_bytes()
    if len(data) > MAX_BYTES:
        raise ValueError('File exceeds 1 MB')
    content = data.decode('utf-8-sig')
    pieces = chunks(content)
    if not pieces:
        raise ValueError('Document is empty')
    digest = hashlib.sha256(data).hexdigest()
    existing = conn.execute('''SELECT document_id,content_hash FROM rag_documents
        WHERE workspace_id IS NOT DISTINCT FROM %s::uuid AND source_key=%s
        FOR UPDATE''', (workspace_id, source_key)).fetchone()
    if existing and existing[1] == digest:
        return {'status': 'skipped', 'document_id': str(existing[0]), 'chunks': 0}
    vectors = embedder.encode(pieces)
    if len(vectors) != len(pieces):
        raise ValueError('Embedding count mismatch')
    # One transaction: no partial document versions or partially replaced chunks.
    with conn.transaction():
        row = conn.execute('''INSERT INTO rag_documents(workspace_id,source_key,content_hash,title)
            VALUES (%s,%s,%s,%s) ON CONFLICT(workspace_id,source_key) DO UPDATE SET
            content_hash=excluded.content_hash,title=excluded.title,updated_at=now()
            RETURNING document_id''', (workspace_id, source_key, digest, path.name)).fetchone()
        document_id = row[0]
        conn.execute('DELETE FROM rag_chunks WHERE document_id=%s', (document_id,))
        for i, (piece, vec) in enumerate(zip(pieces, vectors)):
            conn.execute('''INSERT INTO rag_chunks(document_id,ordinal,content,embedding,embedding_model)
                VALUES (%s,%s,%s,%s::vector,%s)''', (document_id, i, piece, _vector(vec), embedder.name))
    return {'status': 'indexed', 'document_id': str(document_id), 'chunks': len(pieces)}


@dataclass(frozen=True)
class PreparedQuery:
    vector: str
    model: str


def prepare_query(question: str, embedder) -> PreparedQuery:
    """Compute the embedding before entering a database transaction."""
    if not question.strip() or len(question) > 2000:
        raise ValueError('Question must contain 1-2000 characters')
    return PreparedQuery(_vector(embedder.encode([question])[0]), embedder.name)


def retrieve_prepared(prepared: PreparedQuery, *, conn, limit: int = 4,
                      min_similarity: float = 0.25, workspace_id: UUID | None = None) -> list[dict]:
    if not 1 <= limit <= 20:
        raise ValueError('limit must be 1-20')
    vec = prepared.vector
    rows = conn.execute('''SELECT d.source_key,d.title,c.ordinal,c.content,
                1 - (c.embedding <=> %s::vector) AS similarity
            FROM rag_chunks c JOIN rag_documents d ON d.document_id=c.document_id
            WHERE c.embedding_model=%s AND d.workspace_id IS NOT DISTINCT FROM %s::uuid
            ORDER BY c.embedding <=> %s::vector, d.source_key, c.ordinal
            LIMIT %s''', (vec, prepared.model, workspace_id, vec, limit)).fetchall()
    return [dict(source_key=r[0], title=r[1], chunk=r[2], text=r[3], similarity=float(r[4]))
            for r in rows if float(r[4]) >= min_similarity]


def retrieve(question: str, *, conn, embedder, limit: int = 4, min_similarity: float = 0.25, workspace_id: UUID | None = None) -> list[dict]:
    if not 1 <= limit <= 20:
        raise ValueError('limit must be 1-20')
    return retrieve_prepared(prepare_query(question, embedder), conn=conn,
                             limit=limit, min_similarity=min_similarity,
                             workspace_id=workspace_id)


def answer(question: str, evidence: list[dict]) -> dict:
    """Offline extractive answer: returns exact cited passages, never fabricates an answer."""
    if not evidence:
        return {'answer': 'I do not have enough evidence in the indexed documents to answer.', 'citations': []}
    citations = [dict(source_key=e['source_key'], chunk=e['chunk'], similarity=e['similarity']) for e in evidence]
    passages = [f"[{i}] {e['text']}" for i, e in enumerate(evidence, 1)]
    return {'answer': 'Relevant source passages:\n' + '\n\n'.join(passages), 'citations': citations}


def connect():
    return psycopg.connect(os.environ['DATABASE_URL'])
