"""The late-truck options are computed from the roster and task board, not scripted.

Every test changes the data and checks that the answer changes with it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from backend.app.runtime.state import fresh_state, load_scenarios
from backend.app.runtime.engine import analyse, anchor_dock_to_late_arrival, build_alternatives, scenario_by_id, task


SNAPSHOT = Path(__file__).resolve().parent.parent / "frontend/src/mocks/data/snapshot.json"


@pytest.fixture()
def s():
    # Static calm-moment snapshot: deterministic, and never touches the shared demo database.
    st = fresh_state(json.loads(SNAPSHOT.read_text(encoding="utf-8")), load_scenarios())
    sc = scenario_by_id(st, st.scenarios["scenarios"][0]["scenario_id"])
    st.clock.set_anchor(sc["event_at"], "paused")
    anchor_dock_to_late_arrival(st, task(st, sc["trigger"]["task_id"]), sc["event_at"])
    yield st


def _sc(st):
    return scenario_by_id(st, st.scenarios["scenarios"][0]["scenario_id"])


def _opts(st, constraints=None):
    a = analyse(st, _sc(st))
    alts, rec = build_alternatives(st, a, constraints or [])
    return a, {x["alternative_id"]: x for x in alts}, rec


def _covering(alt):
    return {d["person_after"]["employee_id"] for d in alt["diffs"] if d["change"] == "reassigned"}


def _roster(st, eid):
    return next(r for r in st.snapshot["roster"] if r["employee_id"] == eid)


def test_chosen_helper_is_a_free_qualified_associate_off_the_crew(s):
    a, alts, rec = _opts(s)
    assert rec == "ALT-REASSIGN"
    (who,) = _covering(alts["ALT-REASSIGN"])
    assert who not in a.crew
    assert any(k["employee_id"] == who and k["skill_code"] == "PICKUP" and k["proficiency"] >= 3 for k in s.snapshot["skills"])
    assert alts["ALT-REASSIGN"]["on_time"] == {"met": len(a.pickups), "total": len(a.pickups)}
    assert alts["ALT-BASELINE"]["on_time"]["met"] == len(a.pickups) - len(a.at_risk)


def test_called_out_helper_is_replaced_by_the_next_best_person(s):
    _, alts, _ = _opts(s)
    (first,) = _covering(alts["ALT-REASSIGN"])
    _roster(s, first)["status"] = "called_out"
    a, alts2, rec = _opts(s)
    assert first not in {w for o in alts2.values() for w in _covering(o)}
    assert rec in alts2


def test_helper_who_lost_the_skill_is_not_chosen(s):
    _, alts, _ = _opts(s)
    (first,) = _covering(alts["ALT-REASSIGN"])
    s.snapshot["skills"][:] = [k for k in s.snapshot["skills"] if not (k["employee_id"] == first and k["skill_code"] == "PICKUP")]
    _, alts2, _ = _opts(s)
    assert first not in {w for o in alts2.values() for w in _covering(o)}


def test_helper_who_is_busy_in_the_window_is_not_chosen(s):
    a, alts, _ = _opts(s)
    (first,) = _covering(alts["ALT-REASSIGN"])
    busy = copy.deepcopy(task(s, a.dock["task_id"]))
    busy.update({"task_id": "TSK-TEST-BUSY", "title": "Inventory count", "assigned_to": first, "is_deferrable": False, "status": "scheduled"})
    busy["planned_start_at"], busy["planned_end_at"] = a.dock["planned_start_at"], a.dock["planned_end_at"]
    busy["bucket_id"] = "BKT-OTHER"
    s.tasks.append(busy)
    s.snapshot["task_assignments"][:] = [x for x in s.snapshot["task_assignments"] if x["task_id"] != "TSK-TEST-BUSY"]
    _, alts2, _ = _opts(s)
    assert first not in {w for o in alts2.values() for w in _covering(o)}


def test_helper_on_break_is_not_chosen(s):
    a, alts, _ = _opts(s)
    (first,) = _covering(alts["ALT-REASSIGN"])
    r = _roster(s, first)
    r["break_start"], r["break_end"] = a.scenario["event_at"], a.dock["planned_end_at"]
    _, alts2, _ = _opts(s)
    if "ALT-REASSIGN" in alts2:
        assert first not in _covering(alts2["ALT-REASSIGN"])


def test_nobody_free_falls_back_to_manager_then_to_doing_nothing(s):
    _, alts, _ = _opts(s)
    for eid in list(_covering(alts["ALT-REASSIGN"])):
        _roster(s, eid)["status"] = "called_out"
    a, alts2, rec = _opts(s)
    if "ALT-REASSIGN" in alts2:  # another associate was free; take them out too
        for eid in _covering(alts2["ALT-REASSIGN"]):
            _roster(s, eid)["status"] = "called_out"
        a, alts2, rec = _opts(s)
    assert "ALT-REASSIGN" not in alts2
    assert rec == "ALT-MANAGER"
    for eid in _covering(alts2["ALT-MANAGER"]):
        _roster(s, eid)["status"] = "called_out"
    _, alts3, rec3 = _opts(s)
    assert rec3 == "ALT-BASELINE"
    assert alts3["ALT-BASELINE"]["on_time"]["met"] < len(a.pickups)


def test_keep_manager_off_floor_removes_the_manager_option(s):
    _, alts, _ = _opts(s, ["manager_off_floor"])
    assert "ALT-MANAGER" not in alts


def test_deferring_a_deferrable_task_is_found_when_the_picker_is_not_on_the_crew(s):
    a, _, _ = _opts(s)
    david = next(e["employee_id"] for e in s.snapshot["employees"] if e["display_name"] == "David Kim")
    ids = {p["task_id"] for p in a.at_risk}
    for p in s.tasks:
        if p["task_id"] in ids:
            p["assigned_to"] = david
    s.snapshot["task_assignments"][:] = [x for x in s.snapshot["task_assignments"] if x["task_id"] not in ids]
    restock = copy.deepcopy(task(s, a.dock["task_id"]))
    restock.update({"task_id": "TSK-TEST-RESTOCK", "title": "Restock accessories", "assigned_to": david, "is_deferrable": True, "status": "scheduled", "bucket_id": "BKT-FLOOR"})
    restock["planned_start_at"], restock["planned_end_at"] = a.dock["planned_start_at"], a.dock["planned_end_at"]
    restock["due_at"] = restock["original_due_at"] = "2026-11-27T22:00:00Z"
    s.tasks.append(restock)
    a2, alts, rec = _opts(s)
    assert "ALT-DEFER" in alts
    assert alts["ALT-DEFER"]["on_time"]["met"] == len(a2.pickups)
    assert rec == "ALT-DEFER"  # one person disturbed beats two
    deferred = [d for d in alts["ALT-DEFER"]["diffs"] if d["change"] == "deferred"]
    assert [d["task_id"] for d in deferred] == ["TSK-TEST-RESTOCK"]
    # The lead asks not to defer floor tasks -> the option is marked infeasible and another one is recommended.
    _, alts_c, rec_c = _opts(s, ["no_defer_floor"])
    assert alts_c["ALT-DEFER"]["kind"] == "infeasible"
    assert rec_c != "ALT-DEFER"
    # Not deferrable -> the option disappears.
    restock["is_deferrable"] = False
    _, alts2, _ = _opts(s)
    assert "ALT-DEFER" not in alts2
