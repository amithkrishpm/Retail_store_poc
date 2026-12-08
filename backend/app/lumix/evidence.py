"""LumiX evidence: eligible SOP rows and operational context via PostgreSQL."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from psycopg import OperationalError

from backend.app.database import get_conn, get_lumix_conn


def _app_role_to_db_role(app_role: str, employee_role: str | None = None) -> str:
    if app_role == "lead":
        return "store_manager" if employee_role == "store_manager" else "shift_lead"
    if app_role in ("associate", "store_manager", "shift_lead"):
        return app_role if app_role != "lead" else "shift_lead"
    return "associate"


def eligible_sop_sections(store_id: str, app_role: str, as_of: str) -> list[dict[str, Any]]:
    db_role = _app_role_to_db_role(app_role)
    as_of_dt = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if as_of_dt.tzinfo is None:
        as_of_dt = as_of_dt.replace(tzinfo=timezone.utc)
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            with get_lumix_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT section_id, sop_id, version_id, doc_title, process_area,
                               section_title, body_text, section_anchor
                        FROM evidence.eligible_sop_sections(%s, %s, %s)
                        ORDER BY order_index
                        """,
                        (store_id, db_role, as_of_dt),
                    )
                    cols = [d.name for d in cur.description]
                    return [{c: row[c] for c in cols} for row in cur.fetchall()]
        except OperationalError as exc:
            last_exc = exc
            time.sleep(0.5 * (attempt + 1))
    raise last_exc or RuntimeError("lumix evidence query failed")


def planner_task_context(store_id: str, task_id: str) -> dict[str, Any] | None:
    """Read task + assignment facts from evidence views (lumix_reader)."""
    with get_lumix_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT task_id, title, status, priority, bucket_id, zone_id,
                       sop_id, sop_version_id, estimated_duration_minutes, assigned_to
                FROM evidence.v_task_workload
                WHERE task_id = %s AND store_id = %s
                LIMIT 1
                """,
                (task_id, store_id),
            )
            row = cur.fetchone()
            if not row:
                return None
            return dict(row)


def store_shift_summary(store_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT logical_now, mode, snapshot_version FROM demo_clock WHERE store_id = %s",
                (store_id,),
            )
            clk = cur.fetchone()
            cur.execute(
                "SELECT count(*) AS open_tasks FROM task_board_tasks WHERE store_id = %s AND status NOT IN ('completed', 'cancelled')",
                (store_id,),
            )
            tasks = cur.fetchone()
    return {
        "clock": dict(clk) if clk else {},
        "open_tasks": int(tasks["open_tasks"]) if tasks else 0,
    }