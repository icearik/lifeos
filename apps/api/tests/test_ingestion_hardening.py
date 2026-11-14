import csv
import io
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

from app.config import settings
from app.ingestion.core import IngestionError, ingest

pytestmark = pytest.mark.skipif(os.getenv('RUN_DB_TESTS') != '1', reason='Requires PostgreSQL')


def csv_data(rows, bank=False):
    out = io.StringIO()
    fields = (['Transaction ID', 'Date', 'Description', 'Amount'] if bank else
              ['source_transaction_id', 'transaction_date', 'description', 'amount',
               'currency', 'transaction_type', 'merchant', 'category'])
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def row(tx_id='shared', amount='-5.00', merchant='Cafe'):
    return dict(source_transaction_id=tx_id, transaction_date='2026-11-01',
                description='Coffee', amount=amount, currency='USD',
                transaction_type='expense', merchant=merchant, category='Dining')


@pytest.fixture
def account():
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute('''INSERT INTO accounts(account_name, account_type)
            VALUES (%s, 'checking') RETURNING account_id''', (f'Test {uuid4()}',)).fetchone()[0]


def write(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def count(account_id):
    with psycopg.connect(settings.database_url) as conn:
        return conn.execute('SELECT count(*) FROM transactions WHERE account_id=%s',
                            (account_id,)).fetchone()[0]


def test_source_scoped_ids(account, tmp_path):
    file = write(tmp_path, 'a.csv', csv_data([row()]))
    assert ingest(file, account, 'bank-a')['records_loaded'] == 1
    assert ingest(file, account, 'bank-b')['records_loaded'] == 1
    assert count(account) == 2
    with psycopg.connect(settings.database_url) as conn:
        sources = conn.execute('SELECT source_name FROM transactions WHERE account_id=%s',
                               (account,)).fetchall()
    assert {s[0] for s in sources} == {'bank-a', 'bank-b'}


def test_adapter_aware_file_idempotency(account, tmp_path):
    # Same bytes and same source, but different adapter: not an exact-file skip.
    file = write(tmp_path, 'a.csv', csv_data([row()]))
    first = ingest(file, account, 'bank-a', 'lifeos')
    assert first['status'] == 'completed'
    with pytest.raises(IngestionError) as err:
        ingest(file, account, 'bank-a', 'simple_bank')
    assert err.value.code == 'BAD_HEADER'
    with psycopg.connect(settings.database_url) as conn:
        audits = conn.execute('''SELECT adapter_name,status FROM ingestion_runs
            WHERE account_id=%s ORDER BY started_at''', (account,)).fetchall()
    assert ('lifeos', 'completed') in audits
    assert ('simple_bank', 'failed') in audits
    assert ingest(file, account, 'bank-a', 'lifeos')['status'] == 'skipped'


def test_missing_account_audited(tmp_path):
    unknown = uuid4()
    file = write(tmp_path, 'a.csv', csv_data([row()]))
    with pytest.raises(IngestionError) as err:
        ingest(file, unknown, 'bank-a')
    assert err.value.code == 'ACCOUNT_NOT_FOUND'
    with psycopg.connect(settings.database_url) as conn:
        audit = conn.execute('''SELECT status,error_code,account_id FROM ingestion_runs
            WHERE requested_account_id=%s ORDER BY started_at DESC LIMIT 1''',
            (str(unknown),)).fetchone()
    assert audit == ('failed', 'ACCOUNT_NOT_FOUND', None)


def test_missing_file_audited(account, tmp_path):
    with pytest.raises(IngestionError) as err:
        ingest(tmp_path / 'absent.csv', account, 'bank-a')
    assert err.value.code == 'FILE_READ_ERROR'
    with psycopg.connect(settings.database_url) as conn:
        code = conn.execute('''SELECT error_code FROM ingestion_runs WHERE account_id=%s
            ORDER BY started_at DESC LIMIT 1''', (account,)).fetchone()[0]
    assert code == 'FILE_READ_ERROR'


def test_invalid_adapter_audited(account, tmp_path):
    file = write(tmp_path, 'a.csv', csv_data([row()]))
    with pytest.raises(IngestionError) as err:
        ingest(file, account, 'bank-a', 'unsupported')
    assert err.value.code == 'UNKNOWN_ADAPTER'
    with psycopg.connect(settings.database_url) as conn:
        code = conn.execute('''SELECT error_code FROM ingestion_runs WHERE account_id=%s
            ORDER BY started_at DESC LIMIT 1''', (account,)).fetchone()[0]
    assert code == 'UNKNOWN_ADAPTER'


def test_rollback_and_field_conflict(account, tmp_path):
    initial = write(tmp_path, 'a.csv', csv_data([row()]))
    ingest(initial, account, 'bank-a')
    changed = write(tmp_path, 'b.csv', csv_data([row('new'), row(merchant='Other Cafe')]))
    with pytest.raises(IngestionError) as err:
        ingest(changed, account, 'bank-a')
    assert err.value.code == 'SOURCE_CONFLICT'
    assert count(account) == 1
    with psycopg.connect(settings.database_url) as conn:
        failed = conn.execute('''SELECT status,error_code FROM ingestion_runs
            WHERE account_id=%s AND status='failed' ''', (account,)).fetchone()
    assert failed == ('failed', 'SOURCE_CONFLICT')


def test_concurrent_identical_import(account, tmp_path):
    file = write(tmp_path, 'a.csv', csv_data([row()]))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ingest(file, account, 'bank-a'), range(2)))
    assert sorted(r['status'] for r in results) == ['completed', 'skipped']
    assert count(account) == 1
