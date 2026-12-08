"""Persist runtime mutations to PostgreSQL (store_app role)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from backend.app.database import get_conn

log = logging.getLogger(__name__)

_TASK_STATUSES = {"not_started", "in_progress", "blocked", "completed", "cancelled"}

if TYPE_CHECKING:
    from backend.app.runtime.state import RuntimeState

_pending_audits: list[dict[str, Any]] = []
_pending_notifications: list[dict[str, Any]] = []
_dirty_tasks: set[str] = set()
_pending_assignments: list[dict[str, Any]] = []


def mark_task_dirty(task_id: str) -> None:
    _dirty_tasks.add(task_id)


def queue_assignment(entry: dict[str, Any]) -> None:
    """entry: {task_id, cancel: employee_id} or {task_id, upsert: assignment row}."""
    _pending_assignments.append(entry)


def _write_assignment(cur: Any, e: dict[str, Any], store_id: str) -> None:
    if e.get("cancel"):
        cur.execute(
            "UPDATE task_assignments SET assignment_state = 'cancelled' WHERE task_id = %s AND employee_id = %s AND store_id = %s",
            (e["task_id"], e["cancel"], store_id),
        )
        return
    a = e["upsert"]
    cur.execute(
        """
        INSERT INTO task_assignments (task_assignment_id, task_id, store_id, employee_id, assignment_role,
                                      planned_start_at, planned_end_at, assignment_state, plan_revision)
        VALUES (%(id)s, %(task_id)s, %(store_id)s, %(employee_id)s, %(role)s,
                %(start)s::timestamptz, %(end)s::timestamptz, 'planned', %(rev)s)
        ON CONFLICT (task_assignment_id) DO UPDATE
        SET planned_start_at = EXCLUDED.planned_start_at, planned_end_at = EXCLUDED.planned_end_at,
            assignment_state = 'planned', plan_revision = EXCLUDED.plan_revision
        """,
        {
            "id": a["task_assignment_id"],
            "task_id": a["task_id"],
            "store_id": store_id,
            "employee_id": a["employee_id"],
            "role": a.get("assignment_role") or "primary",
            "start": a["planned_start_at"],
            "end": a["planned_end_at"],
            "rev": a.get("plan_revision") or 1,
        },
    )


def queue_audit(entry: dict[str, Any]) -> None:
    _pending_audits.append(entry)


def queue_notification(entry: dict[str, Any]) -> None:
    _pending_notifications.append(entry)


def persist_clock(state: "RuntimeState") -> None:
    store_id = state.snapshot["store"]["store_id"]
    mode = "running" if state.clock.mode == "running" else "paused"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE demo_clock
                SET logical_now = %s, mode = %s, snapshot_version = %s, updated_at = %s
                WHERE store_id = %s
                """,
                (
                    state.clock.logical_now(),
                    mode,
                    state.clock.snapshot_version,
                    datetime.now(timezone.utc),
                    store_id,
                ),
            )


def _write_task(cur: Any, t: dict[str, Any]) -> None:
    status = t.get("status")
    if status not in _TASK_STATUSES:
        status = None
    start, end = t.get("planned_start_at"), t.get("planned_end_at")
    if start and end and str(start) >= str(end):
        start = end = None
    # Columns the runtime snapshot does not load (progress, completion stamps) are derived here
    # from the existing row so a write can never null them or break the completed-row CHECK.
    cur.execute(
        """
        UPDATE task_board_tasks
        SET assigned_to = %(assigned_to)s,
            planned_start_at = COALESCE(%(start)s::timestamptz, planned_start_at),
            planned_end_at = COALESCE(%(end)s::timestamptz, planned_end_at),
            plan_revision = COALESCE(%(plan_revision)s, plan_revision),
            status = COALESCE(%(status)s, status),
            due_at = COALESCE(%(due_at)s::timestamptz, due_at),
            remaining_duration_minutes = CASE WHEN COALESCE(%(status)s, status) = 'completed'
                THEN 0 ELSE remaining_duration_minutes END,
            percent_complete = CASE WHEN COALESCE(%(status)s, status) = 'completed'
                THEN 100 ELSE percent_complete END,
            actual_completed_at = CASE WHEN COALESCE(%(status)s, status) = 'completed'
                THEN COALESCE(actual_completed_at, %(completed_at)s::timestamptz) ELSE actual_completed_at END,
            completed_by = CASE WHEN COALESCE(%(status)s, status) = 'completed'
                THEN COALESCE(completed_by, %(completed_by)s) ELSE completed_by END
        WHERE task_id = %(task_id)s
        """,
        {
            "assigned_to": t.get("assigned_to"),
            "start": start,
            "end": end,
            "plan_revision": t.get("plan_revision"),
            "status": status,
            "due_at": t.get("due_at"),
            "completed_at": t.get("actual_completed_at"),
            "completed_by": t.get("completed_by"),
            "task_id": t["task_id"],
        },
    )


def _guarded(conn: Any, what: str, fn: Any) -> None:
    """One savepoint per row: a bad row is logged and skipped instead of failing the request."""
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                fn(cur)
    except Exception:
        log.exception("persist: skipped %s", what)


def flush(state: "RuntimeState") -> None:
    global _pending_audits, _pending_notifications, _dirty_tasks, _pending_assignments
    if not (_dirty_tasks or _pending_audits or _pending_notifications or _pending_assignments):
        return
    # Take ownership of the queues first so a failed write can never be retried on every request.
    dirty, audits, notes, assigns = _dirty_tasks, _pending_audits, _pending_notifications, _pending_assignments
    _dirty_tasks, _pending_audits, _pending_notifications, _pending_assignments = set(), [], [], []
    store_id = state.snapshot["store"]["store_id"]
    logical = state.logical_now()
    try:
        with get_conn() as conn:
            for tid in dirty:
                t = next((x for x in state.tasks if x["task_id"] == tid), None)
                if t:
                    _guarded(conn, f"task {tid}", lambda cur, t=t: _write_task(cur, t))
            for e in assigns:
                _guarded(conn, f"assignment {e.get('task_id')}", lambda cur, e=e: _write_assignment(cur, e, store_id))
            for a in audits:
                _guarded(conn, f"audit {a.get('action')}", lambda cur, a=a: _write_audit(cur, a, logical))
            for n in notes:
                _guarded(conn, f"notification {n.get('kind')}", lambda cur, n=n: _write_notification(cur, n, store_id, logical))
    except Exception:
        log.exception("persist: flush failed; runtime state kept in memory")


def _write_audit(cur: Any, a: dict[str, Any], logical: str) -> None:
    cur.execute(
        """
        INSERT INTO audit_log (
            actor_type, actor_id, action, entity_type, entity_id,
            request_id, payload, logical_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
        """,
        (
            "user",
            a.get("actor"),
            a.get("action"),
            a.get("entity", "task"),
            a.get("entity_id", ""),
            a.get("request_id"),
            json.dumps({"before": a.get("before"), "after": a.get("after")}, default=str),
            a.get("at") or logical,
        ),
    )


def _write_notification(cur: Any, n: dict[str, Any], store_id: str, logical: str) -> None:
    cur.execute(
        """
        INSERT INTO notifications (
            store_id, recipient_user, kind, title, body, entity_type, entity_id,
            payload, logical_at
        )
        SELECT %s, u.user_id, %s, %s, %s, %s, %s, %s::jsonb, %s
        FROM app_users u WHERE u.employee_id = %s
        """,
        (
            store_id,
            n.get("kind"),
            n.get("title"),
            n.get("body", ""),
            n.get("entity_type"),
            n.get("entity_id"),
            json.dumps(n.get("payload") or {}, default=str),
            n.get("created_at") or logical,
            n["recipient"],
        ),
    )