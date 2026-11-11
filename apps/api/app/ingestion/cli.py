import argparse
import json
import sys
from pathlib import Path
from uuid import UUID

from app.ingestion.core import IngestionError, ingest


def main():
    parser = argparse.ArgumentParser(description='Import LifeOS financial CSV')
    parser.add_argument('file', type=Path)
    parser.add_argument('--account-id', required=True, type=UUID)
    parser.add_argument('--source', required=True)
    parser.add_argument('--adapter', choices=['lifeos', 'simple_bank'], default='lifeos')
    args = parser.parse_args()
    try:
        print(json.dumps(ingest(args.file, args.account_id, args.source, args.adapter)))
    except (IngestionError, OSError) as exc:
        print(f'Ingestion failed: {exc}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
