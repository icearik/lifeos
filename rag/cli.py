import argparse
import json
from pathlib import Path
from uuid import UUID
from rag.core import LocalEmbedder, answer, connect, index_file, retrieve
from rag.synthesis import synthesize

def main():
    p = argparse.ArgumentParser(description='LifeOS local document RAG')
    sub = p.add_subparsers(dest='action', required=True)
    add = sub.add_parser('index')
    add.add_argument('path', type=Path)
    add.add_argument('--source-key', required=True)
    add.add_argument('--workspace-id', type=UUID, help='Trusted operator: index into this workspace; default is legacy')
    ask = sub.add_parser('ask')
    ask.add_argument('question')
    ask.add_argument('--limit', type=int, default=4)
    ask.add_argument('--generate', action='store_true', help='Opt-in LLM synthesis from retrieved evidence')
    args = p.parse_args()
    embedder = LocalEmbedder()
    with connect() as conn:
        if args.action == 'index':
            output = index_file(args.path, source_key=args.source_key, conn=conn, embedder=embedder, workspace_id=args.workspace_id)
        else:
            evidence = retrieve(args.question, conn=conn, embedder=embedder, limit=args.limit)
            output = synthesize(args.question, evidence) if args.generate else answer(args.question, evidence)
    print(json.dumps(output, indent=2))

if __name__ == '__main__':
    main()
