"""Isolated semantic benchmark using the real indexer and retriever."""
import argparse
import json
from pathlib import Path
from statistics import mean
from time import perf_counter


def score(cases, search, k=4):
    results = []
    for case in cases:
        start = perf_counter()
        returned = [h['source_key'] for h in search(case['question'], k)][:k]
        expected = set(case['relevant_sources'])
        found = expected.intersection(returned)
        results.append(dict(id=case['id'], category=case['category'], returned=returned,
            expected=sorted(expected), passed=expected.issubset(returned) if expected else not returned,
            recall=len(found)/len(expected) if expected else None,
            rr=next((1/(i+1) for i,s in enumerate(returned) if s in expected),0) if expected else None,
            latency_ms=(perf_counter()-start)*1000))
    positive = [r for r in results if r['recall'] is not None]
    negative = [r for r in results if r['recall'] is None]
    return dict(recall_at_k=mean(r['recall'] for r in positive),
        mrr_at_k=mean(r['rr'] for r in positive),
        all_sources_rate=mean(r['passed'] for r in positive),
        empty_retrieval_rate=mean(r['passed'] for r in negative),
        mean_latency_ms=mean(r['latency_ms'] for r in results), results=results)


def main():
    from rag.core import LocalEmbedder, connect, index_file, retrieve
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path)
    p.add_argument('--k',type=int,default=4,choices=range(1,21))
    p.add_argument('--similarity',type=float,default=.25)
    args=p.parse_args()
    if not -1 <= args.similarity <= 1: p.error('similarity must be between -1 and 1')
    cases=json.loads((args.directory/'cases.json').read_text())
    embedder=LocalEmbedder()
    # Temporary tables shadow the real tables on this connection only.
    with connect() as conn:
        conn.execute('CREATE TEMP TABLE rag_documents (LIKE public.rag_documents INCLUDING ALL) ON COMMIT DROP')
        conn.execute('CREATE TEMP TABLE rag_chunks (LIKE public.rag_chunks INCLUDING ALL) ON COMMIT DROP')
        for path in sorted((args.directory/'documents').glob('*.md')):
            index_file(path,source_key='benchmark/'+path.stem,conn=conn,embedder=embedder)
        report=score(cases,lambda q,k:retrieve(q,conn=conn,embedder=embedder,limit=k,min_similarity=args.similarity),args.k)
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
