CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS rag_documents (
 document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 source_key TEXT NOT NULL UNIQUE,
 content_hash TEXT NOT NULL,
 title TEXT NOT NULL,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS rag_chunks (
 chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 document_id UUID NOT NULL REFERENCES rag_documents(document_id) ON DELETE CASCADE,
 ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
 content TEXT NOT NULL,
 embedding vector(384) NOT NULL,
 embedding_model TEXT NOT NULL,
 UNIQUE(document_id, ordinal)
);
CREATE INDEX IF NOT EXISTS ix_rag_chunks_document ON rag_chunks(document_id);
-- Exact vector search is used at this scale. Add HNSW after benchmarking.
