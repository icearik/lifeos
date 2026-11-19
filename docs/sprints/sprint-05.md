# Sprint 5 — Local document retrieval and grounded answers

## Scope

Adds text/Markdown ingestion, SHA-256 idempotency, deterministic overlapping word chunks, local 384-dimensional sentence-transformer embeddings, PostgreSQL pgvector cosine search, cited extractive responses, and tests. No real documents, credentials, or remote LLM calls are required.

## Migration strategy

Back up the database first. Sprint 5 changes the database image to `pgvector/pgvector:pg16` to provide the `vector` extension; existing PostgreSQL 16 data volumes should remain intact, but validate your backup and compatibility before restarting. Apply `database/migrations/004_documents.sql` **once** after the image change. Do not run `docker compose down -v`.

```bash
docker compose exec -T db pg_dump -U lifeos -d lifeos -Fc > lifeos-before-sprint5.dump
docker compose up -d db
docker compose exec -T db psql -v ON_ERROR_STOP=1 -1 -U lifeos -d lifeos < database/migrations/004_documents.sql
```

## Run

```bash
docker compose --profile rag build rag
docker compose run --rm rag index /documents/sample.md --source-key synthetic/sample
docker compose run --rm rag ask 'How are transfers counted in cash flow?'
```

The first `rag` invocation downloads the local sentence-transformer model if it isn't cached. A named Docker volume caches it. It requires network access once and CPU/memory resources. The model stays local for inference. The offline answer returns source passages and citation metadata, **not a generated narrative**. Adding a guarded LLM synthesis adapter is a subsequent task.

## Design

- `rag_documents`: one current version per `source_key`, SHA-256 file hash and metadata.
- `rag_chunks`: ordered text chunks, 384-dimensional embedding, model name; cascading delete.
- Changed files replace all chunks in one transaction. Identical files skip; unchanged files are not re-embedded.
- Retrieval compares normalized vectors with cosine distance. Only embeddings from the same model are compared.
- An empty retrieval result abstains. Cited passages are not proof of factual correctness; consumers must verify the evidence.
- This is **single-user local development**, with no authentication or tenant scoping. Do not ingest private data yet.

## Tests and CI

```bash
python -m pytest tests/test_rag.py -v
# Requires PostgreSQL with migration 004:
RUN_RAG_DB_TESTS=1 python -m pytest tests/test_rag_integration.py -v
python tests/eval_retrieval.py
```

CI uses deterministic fake embeddings to validate data flow without downloading a large model. The fixture retrieval test is *not* evidence of semantic retrieval accuracy. A future labeled evaluation set should measure recall@k, citation support, abstention accuracy, latency, and model-version regressions using the real embedder.

## Limitations

- `.txt` and `.md` only; no PDF/OCR yet.
- Maximum 1 MB per file; no batch folder watcher or asynchronous job.
- Exact vector scan; no HNSW index at small scale.
- No tenant isolation, document access control, deletion audit, or historical versions.
- Chunking uses whitespace word windows, not semantic boundaries or token budgets.
- No LLM-generated answers; extractive evidence mode deliberately avoids hallucinated synthesis.
- External model download is needed for first local embedding initialization.
