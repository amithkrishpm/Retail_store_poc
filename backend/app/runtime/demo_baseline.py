"""Restore the late-truck golden task board after a plan publish (demo hygiene)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import TYPE_CHECKING

from backend.app.runtime import persist

if TYPE_CHECKING:
    from backend.app.runtime.state import RuntimeState

_BASELINE = Path(__file__).resolve().parent.parent.parent.parent / "frontend" / "src" / "mocks" / "data" / "snapshot.json"

_TASK_KEYS = (
    "assigned_to",
    "planned_start_at",
    "planned_end_at",
    "status",
    "due_at",
    "original_due_at",
    "plan_revision",
    "estimated_duration_minutes",
)


def _load_baseline() -> dict:
    return json.loads(_BASELINE.read_text(encoding="utf-8"))


def clear_scenario_runtime(state: RuntimeState, scenario_id: str) -> None:
    """Drop situations/proposals/events tied to one scripted scenario so detect can run again."""
    sit_ids = {s["situation_id"] for s in state.situations if (s.get("data") or {}).get("scenario_id") == scenario_id}
    if not sit_ids:
        return
    prop_ids = {p["proposal_id"] for p in state.proposals if p["situation_id"] in sit_ids}
    state.situations[:] = [s for s in state.situations if s["situation_id"] not in sit_ids]
    state.proposals[:] = [p for p in state.proposals if p["situation_id"] not in sit_ids]
    state.events[:] = [e for e in state.events if e.get("situation_id") not in sit_ids]
    state.publications[:] = [p for p in state.publications if p.get("proposal_id") not in prop_ids]
    for k in ("truck_checked_in", "situation_detected", "proposal_ready"):
        state.flags.pop(k, None)


def restore_calm_baseline(state: RuntimeState) -> None:
    """Reset tasks, assignments, and inbound shipments to the bundled calm-moment snapshot; persist to DB."""
    baseline = _load_baseline()
    by_task = {t["task_id"]: t for t in baseline["tasks"]}
    for t in state.tasks:
        bt = by_task.get(t["task_id"])
        if not bt:
            continue
        for k in _TASK_KEYS:
            if k in bt:
                t[k] = copy.deepcopy(bt[k])
        t.pop("change_note", None)
        persist.mark_task_dirty(t["task_id"])
    state.snapshot["task_assignments"] = copy.deepcopy(baseline["task_assignments"])
    for a in state.snapshot["task_assignments"]:
        persist.queue_assignment({"upsert": a})
    by_ship = {s["shipment_nbr"]: s for s in baseline["shipments"]}
    for s in state.shipments:
        bs = by_ship.get(s["shipment_nbr"])
        if not bs:
            continue
        for k in ("status", "expected_receipt_date", "actual_arrival_date", "processing_status", "dock_door"):
            if k in bs:
                s[k] = copy.deepcopy(bs[k])
    for sc in state.scenarios.get("scenarios", []):
        if not sc.get("kind"):
            clear_scenario_runtime(state, sc["scenario_id"])
    state.plan_revision = 1
    state.plan_acks.clear()