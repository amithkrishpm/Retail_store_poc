"""Second story: an associate calls out and their open pickups need new owners.

Uses the same free-staff allocator as the late truck (runtime/staffing.py); only the trigger and the wording differ.
"""

from __future__ import annotations

from typing import Any

from backend.app.runtime.engine import (
    Emit,
    add_event,
    employee,
    fmt_time,
    ms,
    notify,
    roster_of,
    solvability_checks,
    task_assignees,
)
from backend.app.runtime.state import RuntimeState
from backend.app.runtime import staffing

SITUATION_TYPE = "staff_callout"
ASSUMPTIONS = [
    "Each pickup takes as long as it was planned to take.",
    "People are free only outside their break and their other planned tasks.",
]


def is_callout_scenario(sc: dict[str, Any] | None) -> bool:
    return bool(sc and sc.get("kind") == SITUATION_TYPE)


def open_pickups(state: RuntimeState, sc: dict[str, Any]) -> list[dict[str, Any]]:
    return [t for t in state.tasks if t["bucket_id"] == sc["pickup_bucket"] and t["status"] != "completed"]


def affected_tasks(state: RuntimeState, sit: dict[str, Any]) -> list[dict[str, Any]]:
    ids = (sit.get("data") or {}).get("frozen_at_risk") or []
    return [t for t in state.tasks if t["task_id"] in ids]


def detect_callout(state: RuntimeState, sc: dict[str, Any], emit: Emit) -> None:
    if any((s.get("data") or {}).get("scenario_id") == sc["scenario_id"] for s in state.situations):
        return
    eid = sc["trigger"]["employee_id"]
    at = sc["event_at"]
    row = roster_of(state, eid)
    if row:
        row["status"] = "called_out"
        row["called_out_at"] = at
    mine = [t for t in open_pickups(state, sc) if eid in task_assignees(state, t)]
    if not mine:
        return
    name = (employee(state, eid) or {}).get("display_name", eid)
    sid = state.next_id("SIT")
    due = min(ms(t["due_at"]) for t in mine)
    state.situations.append(
        {
            "situation_id": sid,
            "type": SITUATION_TYPE,
            "severity": "critical" if len(mine) >= 4 else "high",
            "status": "proposed",
            "title": f"{name} called out: {len(mine)} pickups need a new owner",
            "summary": f"{name} called out at {fmt_time(at)}. {len(mine)} customer pickups assigned to them are due {fmt_time(mine[0]['due_at'])}.",
            "detected_at": at,
            "updated_at": at,
            "proposal_ids": [],
            "data": {
                "scenario_id": sc["scenario_id"],
                "employee_id": eid,
                "frozen_at_risk": [t["task_id"] for t in mine],
                "due_ms": due,
            },
        }
    )
    add_event(state, sid, "detected", "Situation detected", "Staff call-out", "Detector", at)
    from backend.app.runtime.engine import create_proposal

    pid = create_proposal(state, sid, [], None)
    add_event(state, sid, "proposed", "Proposal ready", "Recommended plan ready", "System", at)
    for u in state.snapshot["users"]:
        if u["app_role"] == "lead":
            notify(state, u["employee_id"], {"kind": "proposal_ready", "title": "A proposal is ready", "body": f"{name} called out.", "task_id": None, "situation_id": sid})
    state.flags["situation_detected"] = True
    state.flags["proposal_ready"] = True
    from backend.app.runtime import persist_situations

    store_id = state.snapshot["store"]["store_id"]
    sit_row = next(s for s in state.situations if s["situation_id"] == sid)
    prop_row = next(p for p in state.proposals if p["proposal_id"] == pid)
    persist_situations.upsert_situation(store_id, sit_row)
    persist_situations.upsert_proposal(store_id, prop_row, sit_row)
    emit("situation_updated", {"situation_id": sid})
    emit("proposal_ready", {"situation_id": sid, "proposal_id": pid})


def build_callout_alternatives(state: RuntimeState, sit: dict[str, Any], constraints: list[str]) -> tuple[list[dict], str, dict[str, Any]]:
    data = sit.get("data") or {}
    sc = next((x for x in state.scenarios["scenarios"] if x["scenario_id"] == data.get("scenario_id")), None) or {}
    tasks = [t for t in affected_tasks(state, sit) if t["status"] != "completed"]
    total = len(open_pickups(state, sc)) if sc else len(tasks)
    due_at = min((t["due_at"] for t in tasks), key=ms, default=sit["detected_at"])
    now = max(state.logical_ms(), ms(sit["detected_at"]))
    alts = staffing.generate_callout_alternatives(
        state, tasks, absent_eid=data.get("employee_id", ""), total=total, due_at=due_at, now=now, constraints=constraints
    )
    name = (employee(state, data.get("employee_id", "")) or {}).get("display_name", "The associate")
    alts.append(
        {
            "alternative_id": "ALT-BASELINE",
            "kind": "baseline",
            "name": "If we do nothing",
            "summary": f"{len(tasks)} pickups have no picker after {name} called out.",
            "impact_chips": [{"label": f"{total - len(tasks)} of {total} on time", "tone": "risk"}],
            "methods": ["rules"],
            "diffs": [],
            "impact": [],
            "reason_codes": [{"code": "CALL_OUT", "text": f"{name} called out and no one else has been given their {len(tasks)} pickups."}],
            "on_time": {"met": total - len(tasks), "total": total},
        }
    )
    rec = next((x["alternative_id"] for x in alts if x["kind"] == "recommended"), "ALT-BASELINE")
    for x in alts:
        x.pop("_rank", None)
    order = {"recommended": 0, "baseline": 1, "feasible": 2, "infeasible": 3}
    alts.sort(key=lambda x: order.get(x["kind"], 9))
    solv = solvability_checks(state, None)
    solv["checks"][0] = {**solv["checks"][0], "passed": True, "reason": "call-out loaded"}
    solv["passed"] = all(c["passed"] for c in solv["checks"])
    solv["checks_passed"] = sum(1 for c in solv["checks"] if c["passed"])
    frozen = {"alternatives": alts, "recommended": rec, "solvability": solv, "original_deadline_at": due_at, "assumptions": ASSUMPTIONS}
    return alts, rec, frozen


def validate_callout_mods(state: RuntimeState, alt: dict, mods: list[dict]) -> list[dict]:
    """A lead may swap who takes a pickup; the new person must still be on shift, qualified and free."""
    issues: list[dict] = []
    for m in mods:
        row = next((d for d in alt["diffs"] if d["task_id"] == m["task_id"]), None)
        if not row:
            continue
        eid, start, end = m["employee_id"], ms(row["start_after"]), ms(row["end_after"])
        why = staffing.why_not(state, eid, skill="PICKUP", now=start, protected={}, roles=None, exclude_roles=())
        name = staffing.name_of(state, eid)
        if why:
            rule = "RULE-005" if "qualified" in why else "ROSTER"
            issues.append({"severity": "hard", "rule_id": rule, "message": why[0].upper() + why[1:] + ".", "task_id": m["task_id"]})
            continue
        gaps = staffing.free_gaps(state, eid, start, end, {m["task_id"]})
        if staffing.first_slot(gaps, end - start, start, end) is None:
            issues.append({"severity": "soft", "rule_id": "ROSTER", "message": f"{name} already has something planned at that time.", "task_id": m["task_id"]})
    return issues
