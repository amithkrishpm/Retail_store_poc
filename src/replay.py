"""
Deterministic Replay Runner for Store Operations POC (Phase 1).
Simulates the progression of logical shift events (e.g. 13:55 Late Truck Check-In).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from psycopg2.extensions import connection as PgConnection

from src.db import get_conn

REPO_ROOT = Path(__file__).resolve().parent.parent
SCENARIOS_DIR = REPO_ROOT / "scenarios"


def replay_until(conn: PgConnection, target_timestamp_iso: str) -> dict[str, Any]:
    """Replay events up to target_timestamp without leaking future events."""
    event_path = SCENARIOS_DIR / "late_truck_event.json"
    evt = json.loads(event_path.read_text(encoding="utf-8"))

    results = {"applied_events": [], "target_time": target_timestamp_iso}

    event_time = evt["event_time"]
    if event_time <= target_timestamp_iso:
        with conn.cursor() as cur:
            # 1. Record in source_event_log
            cur.execute(
                """
                INSERT INTO source_event_log (
                    contract_version, event_id, source_system, source_entity_type,
                    source_record_id, native_store_id, event_type, source_revision,
                    event_time, available_at, ingested_at, correlation_id, payload,
                    checksum, adapter_version, outcome
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s, %s, %s, '1.0', 'accepted')
                ON CONFLICT (source_system, event_id) DO UPDATE SET outcome = 'noop_duplicate';
                """,
                (
                    evt["contract_version"], evt["event_id"], evt["source_system"],
                    evt["source_entity_type"], evt["source_record_id"], evt["native_store_id"],
                    evt["event_type"], evt["source_revision"], evt["event_time"],
                    evt["available_at"], evt.get("correlation_id"), json.dumps(evt["payload"]),
                    "checksum-sample-sha256"
                )
            )

            # 2. Update canonical shipment status & arrival time
            p = evt["payload"]
            cur.execute(
                """
                UPDATE rcv_shipment_headers
                SET status = %s,
                    actual_arrival_date = %s,
                    dock_door = COALESCE(%s, dock_door),
                    processing_status = COALESCE(%s, processing_status),
                    source_revision = %s,
                    updated_at = NOW()
                WHERE shipment_nbr = %s
                  AND source_revision < %s;
                """,
                (
                    p["status"], p["actual_arrival_date"], p.get("dock_door"),
                    p.get("processing_status"), evt["source_revision"],
                    p["shipment_nbr"], evt["source_revision"],
                )
            )

            # 3. Update replay run metadata
            cur.execute(
                """
                INSERT INTO replay_runs (
                    run_id, scenario_id, generator_seed, scenario_clock,
                    fixture_hash, snapshot_version, event_cursor, run_status, started_at
                ) VALUES (%s, 'late_truck_scenario', 42, %s, 'fixture_hash_42', 2, %s, 'completed', NOW())
                ON CONFLICT (run_id) DO UPDATE SET scenario_clock = EXCLUDED.scenario_clock;
                """,
                (f"RUN-{evt['event_id']}", target_timestamp_iso, evt["event_id"])
            )

            conn.commit()
            results["applied_events"].append(evt["event_id"])

    return results


if __name__ == "__main__":
    with get_conn() as conn:
        res = replay_until(conn, "2026-11-27T13:55:00-05:00")
        print("Replay completed!")
        print(json.dumps(res, indent=2))
