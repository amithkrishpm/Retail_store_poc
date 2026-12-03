"""P1.W1.T02 - the 09:00 baseline must not contain facts that only become true at 13:55.

Fixture-level tests (no database). DB-level equivalents live in backend/tests/db.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "source_fixtures"
SCENARIOS = REPO_ROOT / "scenarios"

BASELINE_CLOCK = datetime.fromisoformat("2026-11-27T09:00:00-05:00")
LATE_ASN = "ASN-2026-11-27-003"
LATE_DOCK_TASK = "TSK-RCV-003"


def _rows(name: str) -> list[dict]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _asn(nbr: str) -> dict:
    return next(r for r in _rows("wms_shipments.json") if r["shipment_nbr"] == nbr)


def test_no_shipment_has_arrival_after_baseline_clock():
    for s in _rows("wms_shipments.json"):
        arrival = s.get("actual_arrival_date")
        if arrival:
            assert datetime.fromisoformat(arrival) <= BASELINE_CLOCK, (
                f"{s['shipment_nbr']} arrival {arrival} leaks past baseline clock"
            )


def test_late_truck_is_in_transit_at_baseline_revision_1():
    s = _asn(LATE_ASN)
    assert s["status"] == "in_transit"
    assert s["actual_arrival_date"] is None
    assert s["dock_door"] is None
    assert s["processing_status"] == "pending"
    assert s["source_revision"] == 1
    assert s["receipt_completed_at"] is None


def test_dock_task_is_not_started_before_the_truck_arrives():
    task = next(t for t in _rows("task_board_tasks.json") if t["task_id"] == LATE_DOCK_TASK)
    assert task["status"] == "not_started"
    assert task.get("actual_started_at") in (None, "")


def test_no_task_in_progress_references_an_unarrived_shipment():
    shipments = {s["shipment_nbr"]: s for s in _rows("wms_shipments.json")}
    for t in _rows("task_board_tasks.json"):
        if t["status"] != "in_progress" or t.get("source_type") != "receiving":
            continue
        ship = shipments[t["source_reference_id"]]
        assert ship["actual_arrival_date"] is not None, (
            f"{t['task_id']} is in_progress but {ship['shipment_nbr']} has not arrived"
        )


def test_replay_event_carries_the_full_revision_2_state():
    evt = json.loads((SCENARIOS / "late_truck_event.json").read_text(encoding="utf-8"))
    p = evt["payload"]
    assert evt["source_revision"] == 2
    assert p["status"] == "at_dock"
    assert p["actual_arrival_date"] == "2026-11-27T13:55:00-05:00"
    assert p["dock_door"] == "DOCK-1"
    assert p["processing_status"] == "running"
