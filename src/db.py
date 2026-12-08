"""PostgreSQL connection helpers and safe demo-database guards (psycopg 3).

Migrations live in :mod:`src.migrate`. ``apply_migrations`` is kept here as a thin
backwards-compatible wrapper so older call sites keep working.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg import Connection as PgConnection

REPO_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = REPO_ROOT / "migrations"

__all__ = [
    "PgConnection",
    "REPO_ROOT",
    "MIGRATIONS_DIR",
    "get_db_config",
    "assert_demo_database",
    "get_conn",
    "apply_migrations",
]


def _load_dotenv() -> None:
    """Load KEY=VALUE pairs from ``.env`` (if present) without overriding real environment variables."""
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _password_for_user(user: str) -> str:
    """Role-specific passwords (never use postgres ``PGPASSWORD`` for ``store_app``)."""
    if user == "store_app":
        return os.environ.get("STORE_APP_PASSWORD", os.environ.get("PGPASSWORD", "store_app_demo_only"))
    if user == "store_ingest":
        return os.environ.get("STORE_INGEST_PASSWORD", "store_ingest_demo_only")
    if user == os.environ.get("LUMIX_RO_USER", "lumix_reader"):
        return os.environ.get("LUMIX_RO_PASSWORD", "lumix_ro_demo_only")
    return os.environ.get("PGPASSWORD", "demo_local_only")


def get_db_config(dbname: str | None = None, *, user: str | None = None) -> dict[str, str | int]:
    """Connection parameters from the environment (defaults match ``.env.example``)."""
    u = user or os.environ.get("PGUSER", "postgres")
    return {
        "host": os.environ.get("PGHOST", "127.0.0.1"),
        "port": int(os.environ.get("PGPORT", "5432")),
        "dbname": dbname or os.environ.get("PGDATABASE", "store_ops_poc_demo"),
        "user": u,
        "password": _password_for_user(u),
        # D-10: timestamps are stored/returned in UTC; display conversion happens at the edge.
        "options": "-c timezone=UTC",
    }


def get_admin_db_config(dbname: str | None = None) -> dict[str, str | int]:
    """Postgres superuser for migrations, TRUNCATE reset, and ``bootstrap_roles``."""
    admin = os.environ.get("PGADMIN_USER", "postgres")
    return {
        **get_db_config(dbname, user=admin),
        "user": admin,
        "password": os.environ.get(
            "PGADMIN_PASSWORD",
            os.environ.get("PGPASSWORD", "demo_local_only"),
        ),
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
def get_admin_conn(autocommit: bool = False, dbname: str | None = None) -> Iterator[PgConnection]:
    """Connection as postgres (or ``PGADMIN_USER``) — required for full reset TRUNCATE."""
    conn = psycopg.connect(**get_admin_db_config(dbname), autocommit=autocommit)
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


@contextmanager
def get_conn(autocommit: bool = False, dbname: str | None = None) -> Iterator[PgConnection]:
    """Yield a connection; commit on success, roll back on error, always close."""
    conn = psycopg.connect(**get_db_config(dbname), autocommit=autocommit)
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
    """Apply ordered SQL migrations (checksum-verified). See :mod:`src.migrate`."""
    from src.migrate import apply_pending

    return apply_pending(conn)
