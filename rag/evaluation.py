"""Labeled retrieval evaluation against the real embedding model and PostgreSQL."""
import json
import time
from pathlib import Path
from statistics import mean


def evaluate(cases, search, *, k=4, threshold=0.8):
    if not cases:
        raise ValueError('Evaluation dataset must not be empty')
    results = []
    for case in cases:
        start = time.perf_counter()
        hits = search(case['question'], k)
        elapsed_ms = (time.perf_counter() - start) * 1000
        expected = set(case.get('relevant_sources', []))
        returned = [hit['source_key'] for hit in hits]
        found = bool(expected.intersection(returned)) if expected else not hits
        reciprocal_rank = next((1 / (i + 1) for i, key in enumerate(returned) if key in expected), 0.0) if expected else 0.0
        results.append({'question': case['question'], 'passed': found, 'reciprocal_rank': reciprocal_rank, 'latency_ms': round(elapsed_ms, 2), 'returned_sources': returned})
    recall = mean(r['passed'] for r in results)
    report = {'cases': len(results), 'source_hit_rate_at_k': recall, 'mrr_at_k': mean(r['reciprocal_rank'] for r in results), 'mean_latency_ms': mean(r['latency_ms'] for r in results), 'results': results, 'passed': recall >= threshold}
    return report


def load_cases(path):
    cases = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(cases, list) or not cases:
        raise ValueError('Expected a nonempty JSON list')
    for case in cases:
        if not isinstance(case.get('question'), str) or not isinstance(case.get('relevant_sources'), list):
            raise ValueError('Each case requires question and relevant_sources')
    return cases


def run_real_eval(path, conn, embedder, *, k=4, threshold=0.8):
    from rag.core import retrieve
    cases = load_cases(path)
    return evaluate(cases, lambda question, limit: retrieve(question, conn=conn, embedder=embedder, limit=limit), k=k, threshold=threshold)
