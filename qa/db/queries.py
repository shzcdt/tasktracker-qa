"""DB helpers: prepare test data and validate test results through SQL.

Used both by pytest fixtures/tests (when PostgreSQL is reachable) and as a
documentation of the "SQL for test data & validation" practice.
"""
from __future__ import annotations

import os

import psycopg2
import pytest


class Db:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self._conn = None

    @property
    def conn(self):
        if self._conn is None:
            self._conn = psycopg2.connect(self.dsn)
        return self._conn

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [c.name for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def fetch_one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
        self.conn.commit()

    def count(self, table: str, where: str = "TRUE", params: tuple = ()) -> int:
        row = self.fetch_one(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}", params)
        return int(row["n"])

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


def pg_dsn() -> str:
    return os.getenv("QA_PG_DSN", "host=localhost port=5432 dbname=tasktracker user=qa password=qa")


def pg_available() -> bool:
    try:
        conn = psycopg2.connect(pg_dsn(), connect_timeout=2)
        conn.close()
        return True
    except psycopg2.OperationalError:
        return False


requires_pg = pytest.mark.skipif(not pg_available(), reason="PostgreSQL is not reachable (run docker compose up -d)")


def seed_tasks_bulk(dsn_user_email: str, n: int) -> None:
    """Prepare bulk test data with generate_series (PostgreSQL-only)."""
    db = Db(pg_dsn())
    db.execute(
        """
        INSERT INTO tasks (title, description, status, priority, owner_id)
        SELECT
            'bulk task #' || g,
            'generated for pagination/load testing',
            'NEW',
            'LOW',
            u.id
        FROM users u
        CROSS JOIN generate_series(1, %s) AS g
        WHERE u.email = %s
        """,
        (n, dsn_user_email),
    )
    db.close()
