import csv
import io
import os
from pathlib import Path
from uuid import uuid4

import pytest
import psycopg

from app.ingestion.core import IngestionError, parse_file, ingest
from app.config import settings


def csv_bytes(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=['source_transaction_id','transaction_date','description','amount','currency','transaction_type'])
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def rows():
    return [{'source_transaction_id':'t1','transaction_date':'2026-01-01','description':'Coffee','amount':'-4.50','currency':'USD','transaction_type':'expense'},
            {'source_transaction_id':'t2','transaction_date':'2026-01-02','description':'Payroll','amount':'100.00','currency':'USD','transaction_type':'income'}]


def test_parse_valid():
    assert len(parse_file(csv_bytes(rows()), 'lifeos')) == 2


def test_duplicate_source_id_rejected():
    with pytest.raises(IngestionError, match='repeated source ID'):
        parse_file(csv_bytes([rows()[0], rows()[0]]), 'lifeos')


def test_bad_sign_rejected():
    record = dict(rows()[0], amount='4.50')
    with pytest.raises(IngestionError, match='mismatch'):
        parse_file(csv_bytes([record]), 'lifeos')


def test_bad_date_rejected():
    record = dict(rows()[0], transaction_date='not-a-date')
    with pytest.raises(IngestionError, match='invalid date'):
        parse_file(csv_bytes([record]), 'lifeos')


def test_bad_currency_rejected():
    record = dict(rows()[0], currency='EUR')
    with pytest.raises(IngestionError, match='USD only'):
        parse_file(csv_bytes([record]), 'lifeos')


@pytest.mark.skipif(os.getenv('RUN_DB_TESTS') != '1', reason='Requires PostgreSQL')
def test_atomic_import_and_idempotency(tmp_path):
    account_name = f'Integration Test {uuid4()}'
    with psycopg.connect(settings.database_url) as conn:
        account_id = conn.execute('''INSERT INTO accounts(account_name,account_type) VALUES (%s,'checking') RETURNING account_id''', (account_name,)).fetchone()[0]
    file = tmp_path / 'sample.csv'
    file.write_bytes(csv_bytes(rows()))
    first = ingest(file, account_id, 'test')
    assert first['records_loaded'] == 2
    second = ingest(file, account_id, 'test')
    assert second['status'] == 'skipped'
    file.write_bytes(csv_bytes([rows()[0], rows()[1], {'source_transaction_id':'t3','transaction_date':'2026-01-03','description':'Food','amount':'-10.00','currency':'USD','transaction_type':'expense'}]))
    third = ingest(file, account_id, 'test')
    assert third['records_loaded'] == 1
    with psycopg.connect(settings.database_url) as conn:
        count = conn.execute('SELECT count(*) FROM transactions WHERE account_id=%s', (account_id,)).fetchone()[0]
    assert count == 3
    # Conflicting existing source ID must roll back entire attempted import.
    bad = dict(rows()[0], amount='-5.00')
    file.write_bytes(csv_bytes([bad, {'source_transaction_id':'t4','transaction_date':'2026-01-04','description':'Food','amount':'-8.00','currency':'USD','transaction_type':'expense'}]))
    with pytest.raises(IngestionError, match='changed'):
        ingest(file, account_id, 'test')
    with psycopg.connect(settings.database_url) as conn:
        count = conn.execute('SELECT count(*) FROM transactions WHERE account_id=%s', (account_id,)).fetchone()[0]
        failed = conn.execute("SELECT count(*) FROM ingestion_runs WHERE account_id=%s AND status='failed'", (account_id,)).fetchone()[0]
    assert count == 3 and failed == 1
