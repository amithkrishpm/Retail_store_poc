"""Reset the demo database to the deterministic 09:00 baseline (P1.W1.T12).

    python -m src.reset_demo --confirm-demo

Safe by construction: refuses any database that is not a demo/test database, applies pending
migrations, truncates every data table (never ``schema_migrations``), re-ingests the corrected
baseline through the ingest layer, seeds rules, heartbeats, the logical clock and demo users.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime

from src.db import PgConnection, assert_demo_database, get_admin_conn, get_db_config
from src.demo_users import seed_demo_users
from src.ingest import ingest_baseline
from src.migrate import apply_pending
from src.policies import FRESHNESS_KEY_TO_SOURCE_SYSTEM, load_policies, seed_task_rules
from src.seed_knowledge import seed_knowledge

STORE_ID = "Store-04"
BASELINE_RUN_ID = "RUN-BASELINE"
DEFAULT_BASELINE_CLOCK = "2026-11-27T09:00:00-05:00"


def baseline_clock() -> datetime:
    return datetime.fromisoformat(os.environ.get("SCENARIO_CLOCK", DEFAULT_BASELINE_CLOCK))


def _truncate_all(conn: PgConnection) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE' AND table_name <> 'schema_migrations' ORDER BY 1"
        )
        tables = [r[0] for r in cur.fetchall()]
        cur.execute("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE")
    return tables


def _save_sessions(conn: PgConnection) -> list[tuple]:
    """Live sessions are kept across a reset so the presenter and other signed-in users stay signed in."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT session_id, user_id, csrf_token, created_at, last_seen_at, expires_at FROM app_sessions "
            "WHERE revoked_at IS NULL AND expires_at > now()"
        )
        return list(cur.fetchall())


def _restore_sessions(conn: PgConnection, rows: list[tuple]) -> int:
    kept = 0
    with conn.cursor() as cur:
        cur.execute("SELECT user_id FROM app_users")
        known = {r[0] for r in cur.fetchall()}
        for row in rows:
            if row[1] not in known:
                continue
            cur.execute(
                "INSERT INTO app_sessions (session_id, user_id, csrf_token, created_at, last_seen_at, expires_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                row,
            )
            kept += 1
    return kept


def seed_clock_and_heartbeats(conn: PgConnection) -> None:
    clock = baseline_clock()
    policies = load_policies()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO demo_clock (store_id, logical_now, mode, snapshot_version, run_id, updated_at) "
            "VALUES (%s, %s, 'paused', 1, %s, %s)",
            (STORE_ID, clock, BASELINE_RUN_ID, clock),
        )
        for key, minutes in policies.freshness_thresholds_minutes.items():
            cur.execute(
                "INSERT INTO source_heartbeats (source_system, store_id, last_observed_at, freshness_threshold_minutes) "
                "VALUES (%s, %s, %s, %s)",
                (FRESHNESS_KEY_TO_SOURCE_SYSTEM[key], STORE_ID, clock, minutes),
            )


def reset_demo_database(conn: PgConnection, dbname: str) -> dict[str, int]:
    """Reset ``conn``'s database. ``dbname`` is checked against the demo/test guard first."""
    assert_demo_database(dbname)
    apply_pending(conn)
    sessions = _save_sessions(conn)
    _truncate_all(conn)
    counts = ingest_baseline(conn)
    counts["task_rules"] = seed_task_rules(conn, STORE_ID)
    seed_clock_and_heartbeats(conn)
    counts["app_users"] = seed_demo_users(conn)
    counts["sessions_kept"] = _restore_sessions(conn, sessions)
    knowledge = seed_knowledge(conn)
    counts.update(knowledge)
    conn.commit()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Reset the demo database to the deterministic baseline.")
    parser.add_argument("--confirm-demo", action="store_true", required=True,
                        help="required: acknowledges this deletes all runtime and baseline data")
    parser.parse_args()
    dbname = str(get_db_config()["dbname"])
    assert_demo_database(dbname)
    with get_admin_conn() as conn:
        counts = reset_demo_database(conn, dbname)
    print(f"Reset {dbname} to baseline:")
    for key, value in sorted(counts.items()):
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
