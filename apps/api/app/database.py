import psycopg

from app.config import settings


def check_database() -> bool:
    try:
        with psycopg.connect(
            settings.database_url,
            connect_timeout=3,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone()[0] == 1
    except psycopg.Error:
        return False
