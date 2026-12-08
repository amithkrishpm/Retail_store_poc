"""PostgreSQL connection pool (store_app) and LumiX read-only helper."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.app.config import get_settings

_pool: ConnectionPool | None = None


def init_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = ConnectionPool(
            conninfo=settings.store_app_dsn(),
            min_size=1,
            max_size=6,
            timeout=15.0,
            max_idle=120.0,
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row, "autocommit": False},
        )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def reset_pool() -> None:
    """Close and recreate the pool (recover from stale connections)."""
    close_pool()
    init_pool()


@contextmanager
def get_conn() -> Iterator[Connection]:
    pool = init_pool()
    with pool.connection() as conn:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise


@contextmanager
def get_lumix_conn() -> Iterator[Connection]:
    """Separate connection as lumix_reader (evidence views only)."""
    settings = get_settings()
    conn = Connection.connect(
        settings.lumix_ro_dsn(),
        row_factory=dict_row,
        autocommit=True,
    )
    try:
        yield conn
    finally:
        conn.close()