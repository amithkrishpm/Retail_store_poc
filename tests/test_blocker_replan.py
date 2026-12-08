"""Blocker replanning engine and proposal integration tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.runtime.engine import create_proposal, has_skill
from backend.app.runtime.replan import build_blocker_alternatives, load_blocker_analysis
from backend.app.runtime.snapshot import load_snapshot_from_db
from backend.app.runtime.state import fresh_state, load_scenarios
from backend.app.runtime.views import proposal_view

REPO = Path(__file__).resolve().parent.parent


def _mock_snapshot() -> dict:
    snap = json.loads((REPO / "frontend/src/mocks/data/snapshot.json").read_text(encoding="utf-8"))
    for row in snap["inventory"]:
        if row["sku"] == "APL-AIRPOD-PRO2":
            row.update(
                {
                    "floor_sellable": 2,
                    "backroom_sellable": 1,
                    "staged_sellable": 0,
                    "brand_name": "Apple",
                    "retail_price": 249.99,
                }
            )
        else:
            row.setdefault("floor_sellable", row.get("sellable_on_hand", 0))
            row.setdefault("backroom_sellable", 0)
            row.setdefault("brand_name", "Generic")
            row.setdefault("retail_price", 1.0)
    snap["shipment_lines"] = [
        {
            "shipment_nbr": "ASN-2026-11-27-003",
            "header_status": "in_transit",
            "sku": "APL-AIRPOD-PRO2",
            "base_units_expected": 24,
            "line_status": "expected",
            "putaway_zone": "Z-STOCK-1",
        }
    ]
    return snap


def _state_from_db_or_mock():
    try:
        snap = load_snapshot_from_db()
        return fresh_state(snap, load_scenarios()), "db"
    except Exception:
        return fresh_state(_mock_snapshot(), load_scenarios()), "mock"


@pytest.fixture()
def state_bundle():
    return _state_from_db_or_mock()


def _seed_blocker(s, task_id: str, reason: str, reporter: str, note: str = "") -> tuple[str, str]:
    t = next(x for x in s.tasks if x["task_id"] == task_id)
    sid = s.next_id("SIT")
    bid = s.next_id("BLK")
    s.situations.append(
        {
            "situation_id": sid,
            "type": "task_blocker",
            "severity": "high",
            "status": "analysing",
            "title": f"Blocker: {t['title']}",
            "summary": "test",
            "detected_at": s.logical_now(),
            "updated_at": s.logical_now(),
            "proposal_ids": [],
            "data": {"task_id": task_id},
        }
    )
    s.blockers.append(
        {
            "blocker_id": bid,
            "task_id": task_id,
            "reported_by": reporter,
            "reason_code": reason,
            "note": note,
            "reported_at": s.logical_now(),
            "status": "open",
            "situation_id": sid,
        }
    )
    t["status"] = "blocked"
    return sid, bid


def test_item_not_found_builds_backroom_option_for_airpods(state_bundle):
    s, _src = state_bundle
    sid, _ = _seed_blocker(s, "TSK-PU-007", "item_not_found", "EMP-04-006", "Not on shelf B4")
    alts, rec, _, ba = build_blocker_alternatives(s, sid, [], None)
    assert ba and ba.sku == "APL-AIRPOD-PRO2"
    back = next((a for a in alts if a["alternative_id"] == "ALT-BACKROOM"), None)
    assert back is not None
    assert back["kind"] in ("recommended", "feasible", "infeasible")
    assert any(a["alternative_id"] == "ALT-BASELINE" for a in alts)
    assert any(a["alternative_id"] == "ALT-TRUCK" for a in alts)


def test_backroom_checked_marks_backroom_infeasible(state_bundle):
    s, _ = state_bundle
    sid, _ = _seed_blocker(s, "TSK-PU-007", "item_not_found", "EMP-04-006")
    alts, rec, _, _ = build_blocker_alternatives(s, sid, ["backroom_checked"], None)
    back = next(a for a in alts if a["alternative_id"] == "ALT-BACKROOM")
    assert back["kind"] == "infeasible"
    assert rec != "ALT-BACKROOM"


def test_create_proposal_freezes_blocker_alternatives(state_bundle):
    s, _ = state_bundle
    sid, _ = _seed_blocker(s, "TSK-PU-007", "item_not_found", "EMP-04-006")
    pid = create_proposal(s, sid, [], None)
    pv = proposal_view(s, pid)
    assert pv is not None
    assert len(pv["alternatives"]) >= 3
    assert pv["recommended_alternative_id"] in {a["alternative_id"] for a in pv["alternatives"]}


def test_safety_immediate_proposal(state_bundle):
    s, _ = state_bundle
    sid, _ = _seed_blocker(s, "TSK-RCV-003", "safety", "EMP-04-004", "Spill near dock")
    alts, rec, _, _ = build_blocker_alternatives(s, sid, [], None)
    assert rec == "ALT-SAFETY"
    safety = next(a for a in alts if a["alternative_id"] == "ALT-SAFETY")
    assert safety["kind"] == "recommended"


def test_has_skill_rejects_expired_electronics_cert(state_bundle):
    s, _ = state_bundle
    assert not has_skill(s, "EMP-04-012", "ELECTRONICS", 3)


def test_load_blocker_analysis_links_task(state_bundle):
    s, _ = state_bundle
    sid, _ = _seed_blocker(s, "TSK-PU-007", "item_not_found", "EMP-04-006")
    ba = load_blocker_analysis(s, sid)
    assert ba and ba.blocked["task_id"] == "TSK-PU-007"


def test_inbound_engine_still_builds_alternatives(state_bundle):
    """Regression: golden inbound path unchanged."""
    from backend.app.runtime.engine import analyse, build_alternatives, scenario_by_id

    s, _ = state_bundle
    sc = scenario_by_id(s, s.scenarios["scenarios"][0]["scenario_id"])
    a = analyse(s, sc)
    assert a is not None
    alts, rec = build_alternatives(s, a, [])
    assert rec in {x["alternative_id"] for x in alts}
    assert any(x["alternative_id"] == "ALT-BASELINE" for x in alts)


def test_inbound_at_risk_follows_late_truck_dock_window(state_bundle):
    """Late arrival shifts the unload window; dock crew overlap on pickups creates risk."""
    from backend.app.runtime.engine import analyse, anchor_dock_to_late_arrival, build_alternatives, detect, scenario_by_id, task

    s, _ = state_bundle
    sc = scenario_by_id(s, s.scenarios["scenarios"][0]["scenario_id"])
    dock = task(s, sc["trigger"]["task_id"])
    s.clock.set_anchor(sc["event_at"], "paused")  # the plan is made at the moment the truck checks in
    anchor_dock_to_late_arrival(s, dock, sc["event_at"])
    a = analyse(s, sc)
    assert len(a.at_risk) == 2
    assert a.conflict_task["task_id"] == sc["trigger"]["task_id"]
    alts, rec = build_alternatives(s, a, [])
    assert rec == "ALT-REASSIGN"
    assert any(x["alternative_id"] == "ALT-REASSIGN" and x["kind"] == "recommended" for x in alts)