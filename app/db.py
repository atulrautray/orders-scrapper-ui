import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras


def init_db() -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS meity_subscriptions (
                    id         SERIAL PRIMARY KEY,
                    email      TEXT NOT NULL UNIQUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );

                CREATE TABLE IF NOT EXISTS cci_subscriptions (
                    id          SERIAL PRIMARY KEY,
                    email       TEXT NOT NULL,
                    case_number TEXT NOT NULL,
                    case_year   TEXT NOT NULL,
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
                    UNIQUE (email, case_number, case_year)
                );

                CREATE TABLE IF NOT EXISTS scraper_state (
                    key        TEXT PRIMARY KEY,
                    value      TEXT NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
            """)


@contextmanager
def _conn():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_conn():
    """FastAPI dependency that yields a connection per request."""
    with _conn() as conn:
        yield conn
