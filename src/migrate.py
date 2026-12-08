"""Checksummed SQL migration runner.

* Migrations are plain ``migrations/NNN_name.sql`` files applied in filename order.
* Every applied migration is recorded in ``schema_migrations`` with a SHA-256 checksum of the
  newline-normalised file content, so an already-applied file that is edited later is detected.
* ``stamp`` records migrations as applied *without executing them*; it is used once for a
  database whose objects were created before this runner existed (001/002).

CLI::

    python -m src.migrate                 # apply pending migrations to PGDATABASE
    python -m src.migrate --stamp-baseline  # record 001/002 as applied (live DB built before the runner)
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
from pathlib import Path

from psycopg import Connection

from src.db import MIGRATIONS_DIR, get_conn

BASELINE_MIGRATIONS = ["001_initial_schema.sql", "002_views_and_roles.sql"]


class MigrationChecksumError(RuntimeError):
    """An already-applied migration file no longer matches its recorded checksum."""


def list_migrations(directory: Path | None = None) -> list[Path]:
    return sorted((directory or MIGRATIONS_DIR).glob("[0-9][0-9][0-9]*.sql"))


def file_checksum(path: Path) -> str:
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _ledger_table_exists(conn: Connection) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = 'schema_migrations' LIMIT 1"
        )
        return cur.fetchone() is not None


def _ensure_ledger(conn: Connection) -> None:
    """Create or upgrade the migration ledger. Requires DDL on ``public`` (postgres / owner)."""
    with conn.cursor() as cur:
        if _ledger_table_exists(conn):
            cur.execute("ALTER TABLE schema_migrations ADD COLUMN IF NOT EXISTS checksum_sha256 TEXT")
            cur.execute("ALTER TABLE schema_migrations ADD COLUMN IF NOT EXISTS applied_by TEXT")
        else:
            cur.execute(
                """
                CREATE TABLE schema_migrations (
                    migration_name  TEXT PRIMARY KEY,
                    applied_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute("ALTER TABLE schema_migrations ADD COLUMN IF NOT EXISTS checksum_sha256 TEXT")
            cur.execute("ALTER TABLE schema_migrations ADD COLUMN IF NOT EXISTS applied_by TEXT")
    conn.commit()


def _recorded(conn: Connection) -> dict[str, str | None]:
    with conn.cursor() as cur:
        cur.execute("SELECT migration_name, checksum_sha256 FROM schema_migrations")
        return {name: checksum for name, checksum in cur.fetchall()}


def apply_pending(conn: Connection, directory: Path | None = None) -> list[str]:
    """Apply every migration not yet recorded; verify checksums of those that are. Returns applied names."""
    _ensure_ledger(conn)
    recorded = _recorded(conn)
    applied: list[str] = []
    who = getpass.getuser()
    for path in list_migrations(directory):
        checksum = file_checksum(path)
        if path.name in recorded:
            previous = recorded[path.name]
            if previous is None:  # recorded before checksums existed: adopt the current one
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE schema_migrations SET checksum_sha256 = %s WHERE migration_name = %s",
                        (checksum, path.name),
                    )
                conn.commit()
            elif previous != checksum:
                raise MigrationChecksumError(
                    f"{path.name} was modified after being applied "
                    f"(recorded {previous[:12]}..., on disk {checksum[:12]}...). "
                    "Never edit an applied migration; add a new one."
                )
            continue
        try:
            with conn.cursor() as cur:
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute(
                    "INSERT INTO schema_migrations (migration_name, checksum_sha256, applied_by) VALUES (%s, %s, %s)",
                    (path.name, checksum, who),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        applied.append(path.name)
    return applied


def stamp(conn: Connection, names: list[str], directory: Path | None = None) -> list[str]:
    """Record the given migrations as applied without running them (idempotent)."""
    _ensure_ledger(conn)
    available = {p.name: p for p in list_migrations(directory)}
    who = getpass.getuser()
    stamped: list[str] = []
    for name in names:
        if name not in available:
            raise FileNotFoundError(f"No such migration file: {name}")
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO schema_migrations (migration_name, checksum_sha256, applied_by)
                VALUES (%s, %s, %s)
                ON CONFLICT (migration_name) DO UPDATE SET checksum_sha256 = EXCLUDED.checksum_sha256
                """,
                (name, file_checksum(available[name]), f"stamp:{who}"),
            )
        stamped.append(name)
    conn.commit()
    return stamped


def baseline_objects_exist(conn: Connection) -> tuple[int, int]:
    """Return (public base tables, evidence views) so ``--stamp-baseline`` can refuse an empty database."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' "
            "AND table_type='BASE TABLE' AND table_name <> 'schema_migrations'"
        )
        tables = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM information_schema.views WHERE table_schema='evidence'")
        views = cur.fetchone()[0]
    return tables, views


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply or stamp SQL migrations.")
    parser.add_argument("--stamp-baseline", action="store_true", help="record 001/002 as applied without running them")
    args = parser.parse_args()
    with get_conn() as conn:
        if args.stamp_baseline:
            tables, views = baseline_objects_exist(conn)
            if tables < 40 or views < 7:
                raise SystemExit(
                    f"Refusing to stamp: expected >=40 tables and >=7 evidence views, found {tables}/{views}."
                )
            print("stamped:", stamp(conn, BASELINE_MIGRATIONS))
        else:
            print("applied:", apply_pending(conn) or "nothing pending")


if __name__ == "__main__":
    main()
