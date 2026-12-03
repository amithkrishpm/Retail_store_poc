"""Deterministic content hash of the business data (ignores clocks, sessions and password salts)."""

from __future__ import annotations

import hashlib

from src.db import PgConnection

VOLATILE_COLUMNS = {
    "created_at", "updated_at", "ingested_at", "started_at", "completed_at", "approved_at",
    "effective_from", "wall_at", "last_login_at", "password_hash",
}
SKIP_TABLES = {"schema_migrations", "app_sessions"}


def _tables(conn: PgConnection) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1"
        )
        return [r[0] for r in cur.fetchall() if r[0] not in SKIP_TABLES]


def table_hashes(conn: PgConnection) -> dict[str, str]:
    result: dict[str, str] = {}
    for table in _tables(conn):
        with conn.cursor() as cur:
            cur.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='public' "
                "AND table_name = %s ORDER BY ordinal_position",
                (table,),
            )
            cols = [c for (c,) in cur.fetchall() if c not in VOLATILE_COLUMNS]
            col_sql = ", ".join(f'"{c}"' for c in cols)
            cur.execute(f'SELECT t::text FROM (SELECT {col_sql} FROM "{table}") t')
            rows = sorted(r[0] for r in cur.fetchall())
        result[table] = hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()
    return result


def semantic_hash(conn: PgConnection) -> str:
    parts = [f"{t}:{h}" for t, h in sorted(table_hashes(conn).items())]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
