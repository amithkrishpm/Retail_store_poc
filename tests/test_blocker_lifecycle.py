"""A blocker stops a task only until the new plan is published; finishing the task finishes the problem."""

from __future__ import annotations

import pytest

from backend.app.runtime import engine, store
from backend.app.runtime.views import dashboard_summary, task_view


@pytest.fixture()
def state():
    s = store.reset_state()
    yield s
    store.reset_state()


def _situation(s, kind: str, status: str, **data):
    sid = s.next_id("SIT")
    s.situations.append(
        {"situation_id": sid, "type": kind, "severity": "high", "status": status, "title": "x", "summary": "x", "detected_at": s.logical_now(), "updated_at": s.logical_now(), "proposal_ids": [], "data": data}
    )
    return sid


def _blocker(s, task_id: str, status: str, sid: str):
    b = {"blocker_id": s.next_id("BLK"), "task_id": task_id, "reported_by": "EMP-04-006", "reason_code": "item_not_found", "note": "", "reported_at": s.logical_now(), "status": status, "situation_id": sid}
    s.blockers.append(b)
    return b


def test_blocker_blocks_only_until_the_new_plan_is_published(state):
    t = state.tasks[0]
    sid = _situation(state, "task_blocker", "analysing")
    b = _blocker(state, t["task_id"], "open", sid)
    assert task_view(state, t)["has_blocker"] is True
    assert dashboard_summary(state)["open_blockers"] == 1
    b["status"] = "acknowledged"
    assert dashboard_summary(state)["open_blockers"] == 1
    b["status"] = "in_progress"  # replacement plan published: the task goes ahead, nothing is left for the lead to do
    assert task_view(state, t)["has_blocker"] is False
    assert task_view(state, t)["status"] != "blocked"
    assert dashboard_summary(state)["open_blockers"] == 0


def test_completing_the_task_resolves_the_blocker_and_its_situation(state):
    t = state.tasks[0]
    sid = _situation(state, "task_blocker", "monitoring")
    b = _blocker(state, t["task_id"], "in_progress", sid)
    t["status"] = "completed"
    engine.on_task_completed(state, t, "EMP-04-006")
    assert b["status"] == "resolved"
    assert next(x for x in state.situations if x["situation_id"] == sid)["status"] == "resolved"
    assert any(e["situation_id"] == sid and e["kind"] == "resolved" for e in state.events)


def test_late_truck_problem_resolves_when_every_protected_pickup_is_done(state):
    a, c = state.tasks[0], state.tasks[1]
    sid = _situation(state, "inbound_delay", "monitoring", frozen_at_risk=[a["task_id"], c["task_id"]])
    a["status"] = "completed"
    engine.on_task_completed(state, a, "EMP-04-006")
    assert next(x for x in state.situations if x["situation_id"] == sid)["status"] == "monitoring"
    c["status"] = "completed"
    engine.on_task_completed(state, c, "EMP-04-005")
    assert next(x for x in state.situations if x["situation_id"] == sid)["status"] == "resolved"


def test_unrelated_task_completion_changes_nothing(state):
    t, other = state.tasks[0], state.tasks[1]
    sid = _situation(state, "task_blocker", "monitoring")
    b = _blocker(state, t["task_id"], "in_progress", sid)
    other["status"] = "completed"
    engine.on_task_completed(state, other, "EMP-04-006")
    assert b["status"] == "in_progress"
