"""Story 2: an associate calls out; the same free-staff allocator finds new owners for their pickups."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.runtime import persist, persist_situations
from backend.app.runtime.state import fresh_state, load_scenarios
from backend.app.runtime.engine import apply_approval, scenario_by_id, task_assignees
from backend.app.runtime.views import proposal_view, situation_view


def _emit(*_a, **_k):
    return None


SNAPSHOT = Path(__file__).resolve().parent.parent / "frontend/src/mocks/data/snapshot.json"


def _fresh():
    return fresh_state(json.loads(SNAPSHOT.read_text(encoding="utf-8")), load_scenarios())


@pytest.fixture()
def s(monkeypatch):
    # Static snapshot and no database writes: the shared demo database stays untouched.
    monkeypatch.setattr(persist_situations, "upsert_situation", lambda *_a, **_k: None)
    monkeypatch.setattr(persist_situations, "upsert_proposal", lambda *_a, **_k: None)
    monkeypatch.setattr(persist, "flush", lambda *_a, **_k: None)
    return _fresh()


def _inject(st):
    sc = scenario_by_id(st, "staff_callout")
    st.clock.set_anchor(sc["event_at"], "paused")
    from backend.app.runtime.engine import detect

    detect(st, sc, _emit)
    sit = next(x for x in st.situations if x["type"] == "staff_callout")
    pv = proposal_view(st, sit["current_proposal_id"] if "current_proposal_id" in sit else sit["proposal_ids"][-1])
    return sc, sit, pv


def _name(st, eid):
    return next(e["display_name"] for e in st.snapshot["employees"] if e["employee_id"] == eid)


def test_callout_marks_person_out_and_proposes_new_owners_for_every_open_pickup(s):
    sc, sit, pv = _inject(s)
    emily = sc["trigger"]["employee_id"]
    assert next(r for r in s.snapshot["roster"] if r["employee_id"] == emily)["status"] == "called_out"
    rec = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
    assert rec["kind"] == "recommended" and rec["on_time"]["met"] == rec["on_time"]["total"]
    moved = {d["task_id"]: d["person_after"]["employee_id"] for d in rec["diffs"] if d["change"] == "reassigned"}
    assert set(moved) == set(sit["data"]["frozen_at_risk"]) and len(moved) == 6
    assert emily not in moved.values()
    base = next(a for a in pv["alternatives"] if a["kind"] == "baseline")
    assert base["on_time"]["met"] == rec["on_time"]["total"] - 6
    assert situation_view(s, sit)["type_label"] == "Staff call-out"


def test_new_owners_depend_on_who_is_free(s):
    sc, _, pv = _inject(s)
    rec = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
    first = {d["person_after"]["employee_id"] for d in rec["diffs"] if d["change"] == "reassigned"}
    st = _fresh()
    for eid in first:
        next(r for r in st.snapshot["roster"] if r["employee_id"] == eid)["status"] = "called_out"
    _, _, pv2 = _inject(st)
    rec2 = next(a for a in pv2["alternatives"] if a["alternative_id"] == pv2["recommended_alternative_id"])
    second = {d["person_after"]["employee_id"] for d in rec2["diffs"] if d["change"] == "reassigned"}
    assert second and not (second & first)


def test_approving_hands_the_pickups_over(s):
    sc, sit, pv = _inject(s)
    pid = pv["proposal_id"]
    alt = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
    lead = next(u["employee_id"] for u in s.snapshot["users"] if u["app_role"] == "lead")
    apply_approval(s, pid, alt, [], lead, "req-1", _emit)
    emily = sc["trigger"]["employee_id"]
    for tid in sit["data"]["frozen_at_risk"]:
        t = next(x for x in s.tasks if x["task_id"] == tid)
        assert emily not in task_assignees(s, t)
    assert next(x for x in s.situations if x["situation_id"] == sit["situation_id"])["status"] == "monitoring"
