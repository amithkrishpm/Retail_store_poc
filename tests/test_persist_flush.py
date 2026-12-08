"""Runtime flush never violates task_board_tasks constraints and never poisons later requests."""

from __future__ import annotations

import pytest

from backend.app.runtime import persist
from backend.app.runtime.state import fresh_state, load_scenarios

COLS = (
    "status, percent_complete, remaining_duration_minutes, planned_start_at, planned_end_at, "
    "actual_completed_at, completed_by"
)


@pytest.fixture()
def db_state():
    try:
        from backend.app.database import get_conn
        from backend.app.runtime.snapshot import load_snapshot_from_db

        snap = load_snapshot_from_db()
    except Exception as exc:  # pragma: no cover - needs local Postgres
        pytest.skip(f"database not available: {exc}")
    s = fresh_state(snap, load_scenarios())
    ids = [t["task_id"] for t in s.tasks if t["status"] in ("in_progress", "not_started")][:2]
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT task_id, {COLS} FROM task_board_tasks WHERE task_id = ANY(%s)", (ids,))
        before = {r["task_id"]: r for r in cur.fetchall()}
    yield s, ids, get_conn
    with get_conn() as conn, conn.cursor() as cur:
        for tid, r in before.items():
            cur.execute(
                "UPDATE task_board_tasks SET status=%s, percent_complete=%s, remaining_duration_minutes=%s, "
                "planned_start_at=%s, planned_end_at=%s, actual_completed_at=%s, completed_by=%s WHERE task_id=%s",
                (r["status"], r["percent_complete"], r["remaining_duration_minutes"], r["planned_start_at"],
                 r["planned_end_at"], r["actual_completed_at"], r["completed_by"], tid),
            )


def _row(get_conn, tid):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {COLS} FROM task_board_tasks WHERE task_id=%s", (tid,))
        return cur.fetchone()


def test_flush_with_unloaded_progress_fields_keeps_row_valid(db_state):
    s, ids, get_conn = db_state
    open_id, done_id = ids
    tasks = {t["task_id"]: t for t in s.tasks}
    before_open = _row(get_conn, open_id)

    for key in ("percent_complete", "remaining_duration_minutes"):
        tasks[open_id].pop(key, None)
        tasks[done_id][key] = None
    tasks[done_id]["status"] = "completed"
    persist.mark_task_dirty(open_id)
    persist.mark_task_dirty(done_id)
    persist.flush(s)

    open_row = _row(get_conn, open_id)
    assert open_row["percent_complete"] == before_open["percent_complete"]
    assert open_row["remaining_duration_minutes"] == before_open["remaining_duration_minutes"]
    done_row = _row(get_conn, done_id)
    assert done_row["status"] == "completed"
    assert done_row["percent_complete"] == 100
    assert done_row["remaining_duration_minutes"] == 0


def test_bad_row_is_skipped_and_queue_is_cleared(db_state):
    s, ids, get_conn = db_state
    bad_id, good_id = ids
    tasks = {t["task_id"]: t for t in s.tasks}
    tasks[bad_id]["assigned_to"] = "EMP-DOES-NOT-EXIST"
    tasks[good_id]["status"] = "completed"
    persist.mark_task_dirty(bad_id)
    persist.mark_task_dirty(good_id)

    persist.flush(s)

    assert not persist._dirty_tasks
    assert _row(get_conn, good_id)["status"] == "completed"
