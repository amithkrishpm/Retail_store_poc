"""Modifying a plan: the router must reach the engine validator (it used to shadow it and 500)."""

from __future__ import annotations

import pytest

from backend.app.api.v1 import router
from backend.app.runtime import engine, store
from backend.app.runtime.engine import detect
from backend.app.runtime.views import proposal_view


@pytest.fixture()
def state():
    s = store.reset_state()
    sc = s.scenarios["scenarios"][0]
    s.clock.set_anchor(sc["event_at"], "running")
    detect(s, sc, lambda *_a, **_k: None)
    yield s
    store.reset_state()


def _emp(s, name: str) -> str:
    return next(e["employee_id"] for e in s.snapshot["employees"] if e["display_name"] == name)


def _recommended(s):
    pid = next(p["proposal_id"] for p in s.proposals if p["status"] == "proposed")
    pv = proposal_view(s, pid)
    alt = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
    return pv, alt


def test_router_uses_the_engine_validator_not_its_own_endpoint():
    assert router.engine_validate_proposal is engine.validate_proposal
    assert router.validate_proposal is not engine.validate_proposal


def test_protected_crew_member_cannot_take_a_pickup(state):
    pv, alt = _recommended(state)
    task_id = next(d["task_id"] for d in alt["diffs"] if d["change"] == "reassigned")
    issues = router.engine_validate_proposal(state, pv["situation_id"], alt, [{"task_id": task_id, "employee_id": _emp(state, "Marcus Johnson")}])
    assert any(i["severity"] == "hard" for i in issues)


def test_a_free_teammate_can_take_a_pickup(state):
    pv, alt = _recommended(state)
    task_id = next(d["task_id"] for d in alt["diffs"] if d["change"] == "reassigned")
    issues = router.engine_validate_proposal(state, pv["situation_id"], alt, [{"task_id": task_id, "employee_id": _emp(state, "David Kim")}])
    assert not [i for i in issues if i["severity"] == "hard"]


def test_approving_a_reassignment_replaces_the_owner_instead_of_adding_one(state, monkeypatch):
    """Regression: #10047 ended up assigned to both the new and the previous picker."""
    from backend.app.runtime import persist
    from backend.app.runtime.engine import apply_approval, task, task_assignees

    queued: list[dict] = []
    monkeypatch.setattr(persist, "queue_assignment", queued.append)
    monkeypatch.setattr(persist, "flush", lambda _s: None)
    pv, alt = _recommended(state)
    task_id = next(d["task_id"] for d in alt["diffs"] if d["change"] == "reassigned")
    david, emily = _emp(state, "David Kim"), _emp(state, "Emily Chen")
    tyler = _emp(state, "Tyler Brooks")
    assert tyler in task_assignees(state, task(state, task_id))
    james = _emp(state, "Sarah Mitchell")
    apply_approval(state, pv["proposal_id"], alt, [{"task_id": task_id, "employee_id": emily}], james, "req-1", lambda *_a, **_k: None)
    assert david not in task_assignees(state, task(state, task_id))
    assert task_assignees(state, task(state, task_id)) == [emily]
    assert {"task_id": task_id, "cancel": tyler} in queued
    # The published plan keeps the manual change, so the review page and LumiX describe what actually went out.
    done = proposal_view(state, pv["proposal_id"])
    published = next(a for a in done["alternatives"] if a["alternative_id"] == done["approved_alternative_id"])
    assert next(d for d in published["diffs"] if d["task_id"] == task_id)["person_after"]["employee_id"] == emily
