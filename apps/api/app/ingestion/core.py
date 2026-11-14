"""Atomic, source-scoped financial CSV ingestion with durable audit attempts."""
import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from app.config import settings

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 100_000


class IngestionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Adapter:
    columns: dict[str, str]
    version: int = 1


ADAPTERS = {
    'lifeos': Adapter({
        'id': 'source_transaction_id', 'date': 'transaction_date',
        'description': 'description', 'amount': 'amount',
        'currency': 'currency', 'type': 'transaction_type',
        'merchant': 'merchant', 'category': 'category',
    }),
    'simple_bank': Adapter({
        'id': 'Transaction ID', 'date': 'Date',
        'description': 'Description', 'amount': 'Amount',
    }),
}


def parse_file(data: bytes, adapter_name: str):
    if len(data) > MAX_FILE_BYTES:
        raise IngestionError('FILE_TOO_LARGE', 'CSV exceeds 10 MiB')
    if adapter_name not in ADAPTERS:
        raise IngestionError('UNKNOWN_ADAPTER', f'Unknown adapter: {adapter_name}')
    adapter = ADAPTERS[adapter_name]
    try:
        reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
        required = [adapter.columns[k] for k in ('id', 'date', 'description', 'amount')]
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise IngestionError('BAD_HEADER', 'Missing or repeated CSV headers')
        if not set(required).issubset(reader.fieldnames):
            raise IngestionError('BAD_HEADER', f'Missing required headers: {set(required)-set(reader.fieldnames)}')
        records = []
        seen = set()
        for number, raw in enumerate(reader, start=2):
            if number - 1 > MAX_ROWS:
                raise IngestionError('TOO_MANY_ROWS', 'Maximum 100000 records per file')
            if None in raw or any(value is None for value in raw.values()):
                raise IngestionError('BAD_ROW', f'Row {number}: wrong column count')

            def get(key, default=''):
                col = adapter.columns.get(key)
                return (raw.get(col, default) if col else default).strip()

            tx_id = get('id')
            if not tx_id:
                raise IngestionError('MISSING_ID', f'Row {number}: source ID required')
            if tx_id in seen:
                raise IngestionError('DUPLICATE_ID', f'Row {number}: repeated source ID')
            seen.add(tx_id)
            try:
                dt = date.fromisoformat(get('date'))
                amount = Decimal(get('amount'))
            except (ValueError, InvalidOperation):
                raise IngestionError('BAD_VALUE', f'Row {number}: invalid date or amount') from None
            if not amount.is_finite() or amount == 0 or amount.as_tuple().exponent < -2:
                raise IngestionError('BAD_AMOUNT', f'Row {number}: amount must be nonzero with at most 2 decimals')
            if abs(amount) >= Decimal('10000000000000000'):
                raise IngestionError('BAD_AMOUNT', f'Row {number}: amount out of range')
            currency = get('currency', 'USD').upper() or 'USD'
            if currency != 'USD':
                raise IngestionError('CURRENCY', f'Row {number}: MVP supports USD only')
            tx_type = get('type') or ('income' if amount > 0 else 'expense')
            if tx_type not in ('income', 'expense', 'transfer'):
                raise IngestionError('BAD_TYPE', f'Row {number}: invalid transaction type')
            if (tx_type == 'income' and amount < 0) or (tx_type == 'expense' and amount > 0):
                raise IngestionError('SIGN_MISMATCH', f'Row {number}: amount/type mismatch')
            description = get('description')
            if not description:
                raise IngestionError('MISSING_DESCRIPTION', f'Row {number}: empty description')
            records.append((tx_id, raw, dt, description, get('merchant') or None,
                            amount, currency, get('category') or None, tx_type))
        if not records:
            raise IngestionError('EMPTY_FILE', 'CSV contains no transactions')
        return records
    except (UnicodeDecodeError, csv.Error) as exc:
        raise IngestionError('INVALID_CSV', f'Invalid CSV: {exc}') from exc


def ingest(path: Path, account_id: UUID, source_name: str, adapter_name: str = 'lifeos') -> dict:
    """Import one file atomically; persist failed preflight attempts where DB is reachable.

    File hash is over bytes, while import identity includes adapter name/version.
    A changed adapter version intentionally permits reprocessing, but existing
    transaction identities still enforce the conflict policy.
    """
    if not source_name.strip():
        raise IngestionError('BAD_SOURCE', 'Source name must not be blank')
    source_name = source_name.strip()
    adapter = ADAPTERS.get(adapter_name)
    # Attempt audit even if adapter is unknown or file is unreadable.
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        # Session-scoped lock: serializes cooperating imports for account + source.
        lock_key = f'{account_id}:{source_name}'
        conn.execute('SELECT pg_advisory_lock(hashtextextended(%s, 0))', (lock_key,))
        # An absent account cannot satisfy the foreign key; store its requested ID.
        account = conn.execute('SELECT currency FROM accounts WHERE account_id=%s', (account_id,)).fetchone()
        valid_account_id = account_id if account else None
        digest = None
        data = None
        read_error = None
        try:
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
        except OSError as exc:
            read_error = exc

        # Dedup only successful imports with the same adapter interpretation.
        if valid_account_id and adapter and digest is not None:
            prior = conn.execute('''SELECT run_id FROM ingestion_runs
                WHERE account_id=%s AND source_name=%s AND adapter_name=%s
                  AND adapter_version=%s AND file_hash=%s AND status='completed' ''',
                (account_id, source_name, adapter_name, adapter.version, digest)).fetchone()
            if prior:
                return {'status': 'skipped', 'run_id': str(prior[0]), 'records_loaded': 0}

        run_id = conn.execute('''INSERT INTO ingestion_runs(
            account_id,requested_account_id,source_name,file_hash,adapter_name,adapter_version)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING run_id''',
            (valid_account_id, str(account_id), source_name, digest,
             adapter_name, adapter.version if adapter else None)).fetchone()[0]
        try:
            if read_error is not None:
                raise IngestionError('FILE_READ_ERROR', f'Cannot read input file: {path}') from read_error
            if not account:
                raise IngestionError('ACCOUNT_NOT_FOUND', 'Create account before import')
            if account[0].strip() != 'USD':
                raise IngestionError('CURRENCY', 'MVP supports USD accounts only')
            records = parse_file(data, adapter_name)
            with conn.transaction():
                loaded = 0
                for tx_id, raw, dt, description, merchant, amount, currency, category, tx_type in records:
                    existing = conn.execute('''SELECT transaction_date,description,merchant,amount,
                        currency,category,transaction_type FROM transactions
                        WHERE account_id=%s AND source_name=%s AND source_transaction_id=%s''',
                        (account_id, source_name, tx_id)).fetchone()
                    if existing:
                        if existing != (dt, description, merchant, amount, currency, category, tx_type):
                            raise IngestionError('SOURCE_CONFLICT',
                                f'Source ID {tx_id} changed; correction policy required')
                        continue
                    raw_id = conn.execute('''INSERT INTO raw_transactions(run_id,source_record_id,raw_payload)
                        VALUES (%s,%s,%s) RETURNING raw_id''',
                        (run_id, tx_id, Jsonb(raw))).fetchone()[0]
                    conn.execute('''INSERT INTO transactions(account_id,source_name,raw_id,source_transaction_id,
                        transaction_date,description,merchant,amount,currency,category,transaction_type)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                        (account_id, source_name, raw_id, tx_id, dt, description, merchant,
                         amount, currency, category, tx_type))
                    loaded += 1
                conn.execute('''UPDATE ingestion_runs SET status='completed',records_read=%s,
                    records_loaded=%s,completed_at=now() WHERE run_id=%s''',
                    (len(records), loaded, run_id))
            return {'status': 'completed', 'run_id': str(run_id),
                    'records_read': len(records), 'records_loaded': loaded}
        except Exception as exc:
            code = exc.code if isinstance(exc, IngestionError) else 'DATABASE_ERROR'
            # The financial transaction was rolled back before this audit update.
            conn.execute('''UPDATE ingestion_runs SET status='failed',error_code=%s,
                error_message=%s,completed_at=now() WHERE run_id=%s''',
                (code, str(exc)[:1000], run_id))
            raise
