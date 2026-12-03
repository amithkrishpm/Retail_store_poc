"""P1.W1.T07 - workforce/task fixtures the engine needs: crew on shift through the windows,
explicit multi-worker assignments, skill requirements."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from src.reset_demo import reset_demo_database

FIXTURES = Path(__file__).resolve().parent.parent / "source_fixtures"


def _load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _t(s):
    return datetime.fromisoformat(s)


def test_golden_crew_is_on_shift_through_the_dock_and_pickup_windows():
    window_end = _t("2026-11-27T14:25:00-05:00")
    by_emp = {a["emp_id"]: a for a in _load("roster_assignments.json")}
    for emp in ("EMP-04-002", "EMP-04-004", "EMP-04-005", "EMP-04-008"):
        a = by_emp[emp]
        assert _t(a["start"]) <= _t("2026-11-27T13:55:00-05:00")
        assert _t(a["end"]) >= window_end, f"{emp} leaves before the window ends"
    opening = next(s for s in _load("roster_shifts.json") if s["shift_id"] == "SHIFT-OPEN")
    assert _t(opening["end"]) >= window_end


def test_dock_task_has_two_explicit_unloaders():
    rows = [r for r in _load("task_assignments.json") if r["task_id"] == "TSK-RCV-003"]
    assert sorted(r["employee_id"] for r in rows) == ["EMP-04-004", "EMP-04-008"]
    assert {r["plan_revision"] for r in rows} == {1}


def test_every_open_task_has_an_assignment_and_completed_ones_do_not():
    tasks = {t["task_id"]: t for t in _load("task_board_tasks.json")}
    assigned = {r["task_id"] for r in _load("task_assignments.json")}
    for tid, t in tasks.items():
        if t["status"] == "completed":
            assert tid not in assigned
        else:
            assert tid in assigned


def test_skill_requirements_cover_pickups_and_dock():
    reqs = _load("task_skill_requirements.json")
    by_task = {r["task_id"]: r for r in reqs}
    assert by_task["TSK-RCV-003"]["skill_code"] == "RECEIVING" and by_task["TSK-RCV-003"]["required_count"] == 2
    for i in range(1, 9):
        assert by_task[f"TSK-PU-{i:03d}"]["skill_code"] == "PICKUP"


def test_reset_loads_assignments_requirements_and_derived_available_minutes(empty_test_db):
    conn = empty_test_db
    reset_demo_database(conn, "test_workforce_probe")
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM task_assignments")
        assert cur.fetchone()[0] == 11
        cur.execute("SELECT count(*) FROM task_skill_requirements")
        assert cur.fetchone()[0] == 10
        # 06:00-15:00 with a 30 minute break => 510 available minutes; 10:00-18:00 => 450
        cur.execute("SELECT assignment_id, available_minutes FROM roster_shift_assignments "
                    "WHERE assignment_id IN ('SA-003', 'SA-007') ORDER BY 1")
        assert cur.fetchall() == [("SA-003", 510), ("SA-007", 450)]
