import os

import pytest
import psycopg

from app.config import settings


@pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="Database integration tests not enabled",
)
def test_database_schema():
    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
            """)

            tables = {
                row[0] for row in cursor.fetchall()
            }

    expected = {
        "accounts",
        "ingestion_runs",
        "raw_transactions",
        "transactions",
    }

    assert expected.issubset(tables)
