"""PostgreSQL connection, migration, and safe demo-reset utilities."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg2
from psycopg2.extensions import connection as PgConnection


REPO_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = REPO_ROOT / "migrations"


def get_db_config() -> dict[str, str | int]:
    return {
        "host": os.environ.get("PGHOST", "127.0.0.1"),
        "port": int(os.environ.get("PGPORT", "55432")),
        "dbname": os.environ.get("PGDATABASE", "store_ops_poc_demo"),
        "user": os.environ.get("PGUSER", "postgres"),
        "password": os.environ.get("PGPASSWORD", "demo_local_only"),
    }


def assert_demo_database(dbname: str) -> None:
    """Refuse to reset/truncate unknown or production-looking databases."""
    allowed_prefix = os.environ.get("DEMO_CONFIRM_DB_PREFIX", "store_ops_poc_demo")
    lower = dbname.lower()
    if any(tok in lower for tok in ("prod", "production", "staging", "live")):
        raise RuntimeError(f"Refusing destructive operation on non-demo database: {dbname}")
    if not lower.startswith(allowed_prefix.lower()) and not lower.startswith("test_"):
        raise RuntimeError(
            f"Refusing destructive operation on database '{dbname}': "
            f"must start with '{allowed_prefix}' or 'test_'."
        )


@contextmanager
def get_conn(autocommit: bool = False) -> Iterator[PgConnection]:
    cfg = get_db_config()
    conn = psycopg2.connect(**cfg)
    conn.autocommit = autocommit
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


def apply_migrations(conn: PgConnection) -> list[str]:
    """Apply ordered SQL migrations idempotently."""
    applied: list[str] = []
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                migration_name TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        )
        conn.commit()

        for path in files:
            cur.execute("SELECT 1 FROM schema_migrations WHERE migration_name = %s", (path.name,))
            if cur.fetchone():
                continue
            sql = path.read_text(encoding="utf-8")
            cur.execute(sql)
            cur.execute("INSERT INTO schema_migrations (migration_name) VALUES (%s)", (path.name,))
            conn.commit()
            applied.append(path.name)
    return applied
