"""P1.W1.T05 / P1.W2.T01 - database helpers and checksummed migration runner (uses disposable test_* DBs)."""

from __future__ import annotations

import pytest

from src import db
from src.migrate import MigrationChecksumError, apply_pending, file_checksum, list_migrations, stamp


def test_assert_demo_database_rejects_production_like_names():
    for bad in ("prod_store_ops", "store_ops_production", "staging_x", "live_db", "random_db"):
        with pytest.raises(RuntimeError):
            db.assert_demo_database(bad)


def test_assert_demo_database_accepts_demo_and_test_names():
    db.assert_demo_database("store_ops_poc_demo")
    db.assert_demo_database("test_abc123")


def test_checksum_ignores_line_ending_differences(tmp_path):
    a = tmp_path / "a.sql"
    b = tmp_path / "b.sql"
    a.write_bytes(b"SELECT 1;\nSELECT 2;\n")
    b.write_bytes(b"SELECT 1;\r\nSELECT 2;\r\n")
    assert file_checksum(a) == file_checksum(b)


def test_fresh_database_gets_40_tables_and_7_evidence_views(empty_test_db):
    conn = empty_test_db
    applied = apply_pending(conn)
    assert applied[:2] == ["001_initial_schema.sql", "002_views_and_roles.sql"]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema='public' AND table_type='BASE TABLE' AND table_name <> 'schema_migrations'"
        )
        base_tables = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM information_schema.views WHERE table_schema='evidence'")
        views = cur.fetchone()[0]
    assert base_tables >= 40
    assert views >= 7


def test_second_run_is_a_noop(empty_test_db):
    conn = empty_test_db
    first = apply_pending(conn)
    second = apply_pending(conn)
    assert first
    assert second == []


def test_modified_applied_migration_is_detected(empty_test_db, tmp_path):
    conn = empty_test_db
    apply_pending(conn)
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE schema_migrations SET checksum_sha256 = 'deadbeef' WHERE migration_name = '001_initial_schema.sql'"
        )
    conn.commit()
    with pytest.raises(MigrationChecksumError):
        apply_pending(conn)


def test_stamp_records_existing_baseline_without_executing_it(empty_test_db, tmp_path):
    import shutil

    from src.db import MIGRATIONS_DIR

    conn = empty_test_db
    baseline = ["001_initial_schema.sql", "002_views_and_roles.sql"]
    only_baseline = tmp_path / "migrations"
    only_baseline.mkdir()
    for name in baseline:
        shutil.copy(MIGRATIONS_DIR / name, only_baseline / name)

    # A database built before the runner existed: objects exist, ledger is empty.
    apply_pending(conn, only_baseline)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM schema_migrations")
    conn.commit()

    assert stamp(conn, baseline, only_baseline) == baseline
    # Re-running executes nothing (executing 001 again would fail: tables already exist).
    assert apply_pending(conn, only_baseline) == []
    with conn.cursor() as cur:
        cur.execute("SELECT migration_name, applied_by FROM schema_migrations ORDER BY 1")
        rows = cur.fetchall()
    assert [r[0] for r in rows] == baseline
    assert all(r[1].startswith("stamp:") for r in rows)


def test_list_migrations_is_sorted_and_numbered():
    names = [p.name for p in list_migrations()]
    assert names == sorted(names)
    assert names[0].startswith("001_")
