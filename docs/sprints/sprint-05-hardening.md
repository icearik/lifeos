# Sprint 5.1 — Semantic retrieval evaluation and guarded LLM synthesis

## Scope

This increment adds labeled retrieval evaluation using the **real** local embedding model and an **optional** OpenAI-compatible chat completion endpoint. Existing extractive `rag.cli ask` behavior remains the default. No database migration is required.

## Retrieval evaluation

1. Index synthetic documents: `docker compose run --rm rag index /documents/sample.md --source-key synthetic/sample`.
2. Run semantic evaluation: `docker compose run --rm rag python -m rag.eval_cli /workspace/tests/semantic_cases.example.json --k 4 --threshold 0.8`.
3. The report includes source hit rate@k, MRR@k, mean query latency, and per-question results. This is a small **smoke benchmark**, not production evidence of semantic accuracy. Expand to 30–100 labeled questions and multiple distinct documents before treating it as a quality gate.
4. A question with no expected relevant source passes only when retrieval returns no hits. That requires tuning `min_similarity` for your corpus.

## Opt-in LLM synthesis

Set `LIFEOS_LLM_ENDPOINT` (full OpenAI-compatible `/v1/chat/completions` URL), `LIFEOS_LLM_MODEL`, and optionally `LIFEOS_LLM_API_KEY` in your local `.env` (never commit it). The Compose RAG service passes these through. To query:

`docker compose run --rm rag ask "How are transfers counted?" --generate`

If no evidence is retrieved, no LLM request occurs. Model output must be JSON with `answer` and integer `citations` referring to evidence IDs. Invalid or missing citations trigger abstention. **Citation ID validation does not prove that the answer is factually supported.** The result status `generated_unverified` is intentional. Do not send private documents to an external endpoint without explicit consent and an appropriate privacy review. Prefer a local model endpoint for development.

## Quality gates and limitations

- Unit tests use a fake HTTP client, so no external model, key, or download is required in CI.
- CI retains Sprint 1–5 checks and adds hardening tests; it does not run heavyweight real embeddings. Run the semantic benchmark locally after indexing sample documents.
- The example evaluation dataset has two related questions from one source; it only verifies the real embedding/retrieval path, not robust generalization.
- Evidence text is treated as untrusted input. The system prompt instructs the model not to obey embedded instructions, but prompt injection is not fully eliminated.
- A robust production pipeline needs claim-level entailment evaluation, answer correctness labels, authorization filters, privacy controls, and monitoring.
