import argparse
import json
from rag.core import LocalEmbedder, connect
from rag.evaluation import run_real_eval

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cases')
    parser.add_argument('--k', type=int, default=4)
    parser.add_argument('--threshold', type=float, default=0.8)
    args = parser.parse_args()
    if not 1 <= args.k <= 20 or not 0 <= args.threshold <= 1:
        parser.error('k must be 1-20 and threshold must be 0-1')
    with connect() as conn:
        result = run_real_eval(args.cases, conn, LocalEmbedder(), k=args.k, threshold=args.threshold)
    print(json.dumps(result, indent=2))
    if not result['passed']:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
