# Sprint 5.1 — Expanded benchmark

Run from the repository root after applying migration 004 and the patch:

```bash
docker compose --profile rag build rag
docker compose run --rm --entrypoint python rag -m rag.benchmark /workspace/tests/benchmark --k 4 --similarity 0.25
```

The runner indexes eight fictional documents into connection-local temporary tables, leaving existing documents untouched. It uses the real embedding model and pgvector. No LLM is called. The 50 labels include 20 direct, 12 paraphrase, 8 multi-source and 10 unanswerable questions. Expected answers are for future human or claim-level evaluation, not automatically graded here. Empty retrieval on unanswerable questions is a conservative proxy, not proof of answer abstention. Recall and MRR exclude unanswerable cases. Multi-source success requires all labeled sources. Latency includes query embedding and retrieval, not model startup or indexing. Compare thresholds on this development set, then use a separate held-out set for final measurement. CI validates labels and scoring without model downloads. No semantic performance claim until the real run completes.
