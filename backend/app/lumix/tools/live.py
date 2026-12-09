"""LumiX tools that read the LIVE app state (the same data the UI shows).

Situations, proposals, deferred tasks, truck check-in and the task board only exist in the running app
(they are written through to PostgreSQL, but the in-memory state is the authority between writes), so
these tools read RuntimeState. All times are rendered in store-local time.

Every tool returns (data, facts): `data` is structured, `facts` are plain-English lines that are safe to
show verbatim if no language model is available.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from backend.app.lumix.tools.fmt import clock_label, minutes_between, money, t12, window
from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState
from backend.app.runtime.views import blocker_view, freshness_view, proposal_view, situation_view, staff_view

Result = tuple[Any, list[str]]
Ctx = dict[str, Any]

STATUS_TEXT = {
    "proposed": "a recommended plan is waiting for a lead to approve it (nothing has changed yet)",
    "monitoring": "the plan was approved and published, and is being monitored",
    "resolved": "resolved",
    "needs_info": "waiting for more information",
    "executed": "approved and published",
    "superseded": "replaced by a newer proposal",
    "rejected": "rejected",
}


def _name(state: RuntimeState, eid: str | None) -> str:
    if not eid:
        return "unassigned"
    return (engine.employee(state, eid) or {}).get("display_name", eid)


def _names(state: RuntimeState, ids: list[str]) -> str:
    return ", ".join(_name(state, i) for i in ids) or "nobody"


def _order_of(task: dict[str, Any]) -> str:
    m = re.search(r"#\d+", task.get("title", ""))
    return m.group(0) if m else task["task_id"]


def _rule(state: RuntimeState, rule_id: str) -> dict[str, Any]:
    return next((r for r in state.snapshot["rules"] if r["rule_id"] == rule_id), {})


def _is_published(state: RuntimeState, sit: dict[str, Any]) -> bool:
    pids = {p["proposal_id"] for p in state.proposals if p["situation_id"] == sit["situation_id"]}
    return any(pub["proposal_id"] in pids for pub in state.publications)


def _task_line(state: RuntimeState, t: dict[str, Any]) -> str:
    who = _names(state, engine.task_assignees(state, t))
    moved = ""
    if t.get("original_due_at") and t.get("due_at") and t["original_due_at"] != t["due_at"]:
        moved = f", due moved from {t12(t['original_due_at'])}"
    flags = ", deferrable" if t.get("is_deferrable") else ""
    return (
        f"{t['task_id']} '{t['title']}' - {who} - {window(t.get('planned_start_at'), t.get('planned_end_at'))}, "
        f"due {t12(t.get('due_at'))}{moved}, status {t['status']}{flags}"
    )


# ---------------------------------------------------------------------------------------------
def get_live_status(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    now = state.logical_now()
    feeds = freshness_view(state)["feeds"]
    stale = [f for f in feeds if f["is_stale"]]
    open_sits = [s for s in state.situations if engine.is_open_status(s["status"])]
    pending = [p for p in state.proposals if p["status"] == "proposed"]
    open_tasks = [t for t in state.tasks if t["status"] not in ("completed", "cancelled")]
    open_blockers = [b for b in state.blockers if b["status"] in ("open", "acknowledged")]
    data = {
        "store_time": clock_label(now),
        "clock_mode": "running" if state.clock.mode == "running" else "paused",
        "open_situations": [
            {"id": s["situation_id"], "title": s["title"], "severity": s["severity"], "status": s["status"], "type": s.get("type")}
            for s in open_sits
        ],
        "proposals_awaiting_decision": [p["proposal_id"] for p in pending],
        "open_tasks": len(open_tasks),
        "open_blockers": len(open_blockers),
        "feeds": [{"feed": f["label"], "last_observed": t12(f["last_observed_at"]), "limit_minutes": f["threshold_minutes"], "stale": f["is_stale"]} for f in feeds],
    }
    facts = [f"Store time is {clock_label(now)} (store-local time); the demo clock is {data['clock_mode']}."]
    if open_sits:
        for s in open_sits:
            facts.append(f"Open situation {s['situation_id']} ({s['severity']}): {s['title']} - {STATUS_TEXT.get(s['status'], s['status'])}.")
    else:
        facts.append("There are no open situations right now.")
    facts.append(f"{len(pending)} proposal(s) awaiting a lead decision; {len(open_tasks)} open tasks on the task board; {len(open_blockers)} open blockers.")
    if stale:
        facts.append(
            f"Data freshness: {len(stale)} of {len(feeds)} source feeds are older than their freshness limit "
            f"({', '.join(f['label'] for f in stale)}). This is a data-age warning on the evidence, not the cause of any operational situation."
        )
    else:
        facts.append("All source data feeds are fresh.")
    return data, facts


# ---------------------------------------------------------------------------------------------
def _situation_detail(state: RuntimeState, sit: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    now = state.logical_now()
    published = _is_published(state, sit)
    view = situation_view(state, sit)
    cur_pid = view.get("current_proposal_id")
    facts = [
        f"Situation {sit['situation_id']} ({sit['severity']}): {sit['title']}. Status: {STATUS_TEXT.get(sit['status'], sit['status'])}. "
        f"Detected at {t12(sit['detected_at'])}."
    ]
    d: dict[str, Any] = {
        "situation_id": sit["situation_id"],
        "type": view["type_label"],
        "severity": sit["severity"],
        "status": sit["status"],
        "status_meaning": STATUS_TEXT.get(sit["status"], sit["status"]),
        "title": sit["title"],
        "detected_at": t12(sit["detected_at"]),
        "current_proposal_id": cur_pid,
    }
    a = engine.situation_analysis(state, sit["situation_id"]) if sit["type"] == "inbound_delay" else None
    if not a:
        dd = sit.get("data") or {}
        t = engine.task(state, dd.get("task_id", "")) if dd.get("task_id") else None
        if t:
            facts.append(f"Affected task: {_task_line(state, t)}.")
        facts.append(sit.get("summary", ""))
        return d, facts

    trig = a.scenario["trigger"]
    ship = next((s for s in state.shipments if s["shipment_nbr"] == trig["shipment_id"]), {})
    exp, arr = ship.get("expected_receipt_date"), ship.get("actual_arrival_date")
    late = minutes_between(exp, arr or now) if exp else 0
    crew = _names(state, a.crew)
    due = t12(a.due_at)
    total = len(a.pickups)
    risk_orders = [_order_of(p) for p in a.at_risk]

    truck_line = (
        f"Truck: {ship.get('vendor_name')} shipment {trig['shipment_id']} was expected at {t12(exp)} and "
        + (f"checked in at {t12(arr)} at {ship.get('dock_door')}, {late} minutes late." if arr else f"has not arrived yet ({max(late, 0)} minutes past its expected time).")
    )
    unload_line = (
        f"Unloading: '{a.dock['title']}' ({a.dock['task_id']}) is assigned to {crew} for "
        f"{window(a.dock.get('planned_start_at'), a.dock.get('planned_end_at'))} (task status {a.dock['status']}). "
        "The staffing optimizer keeps that crew on the dock until unloading finishes, so they are not treated as "
        "available for pickups during that window."
    )
    facts += [truck_line, unload_line]
    pick_line = f"Pickups: {total} customer pickup orders are due at {due}."
    d.update(
        {
            "truck": {"shipment": trig["shipment_id"], "vendor": ship.get("vendor_name"), "expected": t12(exp), "checked_in": t12(arr) if arr else None, "dock": ship.get("dock_door"), "minutes_late": late},
            "unloading_task": {"task_id": a.dock["task_id"], "title": a.dock["title"], "crew": crew, "window": window(a.dock.get("planned_start_at"), a.dock.get("planned_end_at")), "status": a.dock["status"]},
            "unload_crew_locked": True,
            "pickups_total": total,
            "pickup_deadline": due,
            "pickups_at_risk": risk_orders,
            "exposure_usd": a.exposure,
        }
    )
    if a.at_risk and a.conflict_task:
        who = _name(state, a.conflict_person)
        c = a.conflict_task
        why = (
            f"Why it is a problem: {who} is assigned pickups {', '.join(risk_orders)} but is also booked on '{c['title']}' "
            f"({c['task_id']}, {window(c.get('planned_start_at'), c.get('planned_end_at'))}) at the same time, and the unloading crew ({crew}) "
            f"must stay on the dock, so {len(a.at_risk)} of {total} pickups have no free picker before the {due} deadline"
            + (f" (about {money(a.exposure)} of orders)." if a.exposure else ".")
        )
        pick_line += f" {len(a.at_risk)} {'were' if published else 'are'} at risk: {', '.join(risk_orders)}."
        d["problem"] = {
            "double_booked_person": who,
            "conflicting_task": {"task_id": c["task_id"], "title": c["title"], "window": window(c.get("planned_start_at"), c.get("planned_end_at")), "deferrable": bool(c.get("is_deferrable"))},
            "explanation": why,
        }
        facts += [pick_line, why]
    else:
        facts.append(pick_line + " None are currently at risk.")
    if cur_pid:
        pr = next((p for p in state.proposals if p["proposal_id"] == cur_pid), {})
        facts.append(f"Current proposal: {cur_pid} - {STATUS_TEXT.get(pr.get('status'), pr.get('status'))}.")
    if published:
        facts.append("The plan has been approved and published, so the at-risk pickups are now covered.")
    return d, facts


def get_situations(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    open_s = [s for s in state.situations if engine.is_open_status(s["status"])]
    closed = [s for s in state.situations if not engine.is_open_status(s["status"])]
    out: list[dict[str, Any]] = []
    facts: list[str] = []
    for s in open_s + closed[-2:]:
        d, f = _situation_detail(state, s)
        out.append(d)
        facts += f
    if not out:
        facts = [
            "No situation has been detected yet. Situations (like a late inbound truck threatening customer pickups) appear "
            "once the system detects them; right now the store is running to plan."
        ]
    return {"situations": out}, facts


# ---------------------------------------------------------------------------------------------
def _alt_text(state: RuntimeState, alt: dict[str, Any]) -> dict[str, Any]:
    changes = []
    for df in alt.get("diffs", []):
        before = (df.get("person_before") or {}).get("display_name")
        after = (df.get("person_after") or {}).get("display_name")
        kind = df["change"]
        if kind == "deferred":
            txt = (
                f"DEFER '{df['task_title']}' ({df['task_id']}, assigned {after or before}) from {window(df['start_before'], df['end_before'])} "
                f"to {window(df['start_after'], df['end_after'])}; it is still due by {t12(df['original_due_at'])}. Reason: {df['reason']}"
            )
        elif kind == "moved_up":
            txt = f"MOVE UP '{df['task_title']}' ({df['task_id']}) - {after or before} picks it first. Reason: {df['reason']}"
        else:
            txt = (
                f"REASSIGN '{df['task_title']}' ({df['task_id']}) from {before or 'unassigned'} to {after} "
                f"({window(df['start_after'], df['end_after'])}). Reason: {df['reason']}"
            )
        changes.append(txt)
    ot = alt.get("on_time") or {}
    return {
        "option_id": alt["alternative_id"],
        "kind": alt["kind"],
        "name": alt["name"],
        "summary": alt["summary"],
        "pickups_on_time": f"{ot.get('met')} of {ot.get('total')}",
        "why": [r["text"] for r in alt.get("reason_codes", [])],
        "changes": changes,
    }


def get_proposal(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    pid = args.get("proposal_id") or ctx.get("anchor_proposal")
    if not pid or not any(p["proposal_id"] == pid for p in state.proposals):
        pending = [p for p in state.proposals if p["status"] == "proposed"]
        live = pending or [p for p in state.proposals if p["status"] != "superseded"]
        if re.search(r"\b(truck|shipment|inbound|unload\w*|late delivery|restock)\b", str(ctx.get("question") or ""), re.I):
            # a question about the truck means the truck problem's plan, not a newer blocker plan
            inbound = [p for p in live if next((s for s in state.situations if s["situation_id"] == p["situation_id"]), {}).get("type") == "inbound_delay"]
            live = inbound or live
        pid = live[-1]["proposal_id"] if live else None
    if not pid:
        return {"proposal": None}, ["No plan has been proposed yet. A proposal is generated when the system detects a situation."]
    pv = proposal_view(state, pid)
    if not pv:
        return {"proposal": None}, [f"Proposal {pid} could not be read."]
    alts = [_alt_text(state, a) for a in pv["alternatives"]]
    rec = next((a for a in alts if a["option_id"] == pv["recommended_alternative_id"]), alts[0] if alts else None)
    sol = pv.get("solvability") or {}
    failing = [c for c in sol.get("checks", []) if not c["passed"]]
    status = STATUS_TEXT.get(pv["status"], pv["status"])
    decided = f" Decided by {pv['decided_by']} at {t12(pv['decided_at'])}." if pv.get("decided_by") else ""
    facts = [f"Proposal {pid} (revision {pv['proposal_revision']}) for situation '{pv['situation_title']}': {status}.{decided}"]
    if len(alts) > 1:
        lines = []
        for i, a in enumerate(alts, 1):
            if rec and a["option_id"] == rec["option_id"]:
                tag = "RECOMMENDED"
            elif a["kind"] == "baseline":
                tag = "BASELINE - this is what happens if we do nothing"
            elif a["kind"] == "infeasible":
                tag = "NOT FEASIBLE"
            else:
                tag = "ALTERNATIVE"
            lines.append(f"({i}) {tag}: {a['name']} - {a['pickups_on_time']} pickups on time")
        facts.append(f"The system compared {len(alts)} options: " + "; ".join(lines) + ".")
    if rec:
        facts.append(f"Recommended plan: {rec['name']}. {rec['summary']} Result: {rec['pickups_on_time']} pickups on time.")
        if rec["why"]:
            facts.append("Why this plan: " + " ".join(rec["why"]))
        facts += [f"Change: {c}" for c in rec["changes"]]
    for a in alts:
        if rec and a["option_id"] == rec["option_id"]:
            continue
        label = {"baseline": "If we do nothing", "infeasible": "Not feasible", "feasible": "Other feasible option"}.get(a["kind"], "Option")
        facts.append(f"{label}: {a['name']} - {a['summary']} ({a['pickups_on_time']} pickups on time). " + " ".join(a["why"]))
        facts += [f"Change if chosen: {c}" for c in a["changes"][:3]]
    if pv.get("assumptions"):
        facts.append("Assumptions and gaps in this plan: " + " ".join(str(a) for a in pv["assumptions"]))
    if pv.get("situation_type") == "task_blocker" and not any(a["option_id"] == "ALT-SUBSTITUTE" for a in alts):
        facts.append(
            "No substitute option is part of this plan: the system found no same-model variant (same brand, category and price) "
            "with stock to offer in place of this item, or the customer cannot be reached."
        )
    if failing:
        facts.append(
            "Solvability checks: "
            + "; ".join(f"{c['label']} failed ({c['reason']})" for c in failing)
            + ". The app marks stale sources and pauses actions that need fresh evidence."
        )
    data = {
        "proposal_id": pid,
        "status": pv["status"],
        "status_meaning": status,
        "recommended_option": rec,
        "all_options": alts,
        "constraints": (next((p for p in state.proposals if p["proposal_id"] == pid), {}) or {}).get("constraints", []),
        "decided_by": pv.get("decided_by"),
        "solvability_failed": [{"check": c["label"], "reason": c["reason"]} for c in failing],
    }
    return data, facts


# ---------------------------------------------------------------------------------------------
def get_plan_changes(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    pending: list[str] = []
    pending_rows: list[dict[str, Any]] = []
    prop = next((p for p in reversed(state.proposals) if p["status"] == "proposed"), None)
    if prop:
        pv = proposal_view(state, prop["proposal_id"])
        rec = next((a for a in (pv or {}).get("alternatives", []) if a["alternative_id"] == pv["recommended_alternative_id"]), None)
        for df in (rec or {}).get("diffs", []):
            if df["change"] == "deferred":
                pending.append(
                    f"DEFERRED (proposed, not yet approved): '{df['task_title']}' ({df['task_id']}) moves from {window(df['start_before'], df['end_before'])} "
                    f"to {window(df['start_after'], df['end_after'])} - still before its {t12(df['original_due_at'])} due time. Reason: {df['reason']}"
                )
            elif df["change"] == "reassigned":
                pending.append(
                    f"REASSIGNED (proposed): '{df['task_title']}' ({df['task_id']}) from {(df.get('person_before') or {}).get('display_name')} to "
                    f"{(df.get('person_after') or {}).get('display_name')}, {window(df['start_after'], df['end_after'])}."
                )
            else:
                pending.append(f"MOVED UP (proposed): '{df['task_title']}' ({df['task_id']}) is picked first by {(df.get('person_after') or {}).get('display_name')}.")
            pending_rows.append({"task_id": df["task_id"], "change": df["change"], "reason": df["reason"]})
    applied: list[str] = []
    for pub in state.publications:
        for ch in pub["changes"]:
            t = engine.task(state, ch["task_id"]) or {}
            applied.append(
                f"PUBLISHED in plan revision {pub['revision']} at {t12(pub['published_at'])}: '{t.get('title', ch['task_id'])}' ({ch['task_id']}) - {ch['why']}. "
                f"Now {_names(state, engine.task_assignees(state, t))}, {window(t.get('planned_start_at'), t.get('planned_end_at'))}."
            )
    deferrable = [t for t in state.tasks if t.get("is_deferrable") and t["status"] != "completed"]
    facts = pending + applied
    if deferrable:
        facts.append("Deferrable tasks (can be pushed back without breaking a deadline): " + "; ".join(_task_line(state, t) for t in deferrable))
    if not (pending or applied):
        facts.insert(0, "No plan changes are pending or published right now.")
    return {"pending_in_proposal": pending_rows, "published": applied, "deferrable_tasks": [t["task_id"] for t in deferrable]}, facts


# ---------------------------------------------------------------------------------------------
def _recv_task_for(state: RuntimeState, nbr: str) -> dict[str, Any] | None:
    trig = state.scenarios["scenarios"][0]["trigger"]
    if nbr == trig["shipment_id"]:
        return engine.task(state, trig["task_id"])
    return next(
        (t for t in state.tasks if t["bucket_id"] == "BKT-RECV" and nbr in str(t.get("source_reference_id") or "") + t["title"]),
        None,
    )


def get_live_inbound(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    now = state.logical_now()
    rows, facts = [], []
    for s in sorted(state.shipments, key=lambda x: x["expected_receipt_date"]):
        exp, arr = s["expected_receipt_date"], s.get("actual_arrival_date")
        if arr:
            late = minutes_between(exp, arr)
            when = f"checked in at {t12(arr)} ({'on time' if late <= 5 else f'{late} minutes late'})"
        elif minutes_between(exp, now) > 0:
            when = f"has NOT arrived and is {minutes_between(exp, now)} minutes past its expected {t12(exp)}"
        else:
            when = f"not due until {t12(exp)} (in {-minutes_between(exp, now)} minutes)"
        task = _recv_task_for(state, s["shipment_nbr"])
        unload = ""
        if task:
            unload = (
                f" Unloading task '{task['title']}' ({task['task_id']}): {_names(state, engine.task_assignees(state, task))}, "
                f"{window(task.get('planned_start_at'), task.get('planned_end_at'))}, status {task['status']}."
            )
        facts.append(
            f"{s['shipment_nbr']} from {s['vendor_name']}: {s['status']}, {when}; dock {s.get('dock_door') or 'not assigned'}; "
            f"{s.get('total_units')} units.{unload}"
        )
        minutes_late = minutes_between(exp, arr) if arr else max(0, minutes_between(exp, now))
        rows.append(
            {
                "shipment": s["shipment_nbr"],
                "vendor": s["vendor_name"],
                "status": s["status"],
                "expected": t12(exp),
                "arrived": t12(arr) if arr else None,
                "dock": s.get("dock_door"),
                "units": s.get("total_units"),
                "late_minutes": minutes_late,
                "unloading_task": task and task["task_id"],
            }
        )
    return {"shipments": rows}, facts


# ---------------------------------------------------------------------------------------------
def get_pickups_live(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    sc = state.scenarios["scenarios"][0]
    qraw = str(args.get("q") or "")
    orders = set(re.findall(r"\b(\d{4,8})\b", qraw))
    people = _match_people(state, qraw) if qraw else set()
    tasks = [t for t in state.tasks if t["bucket_id"] == sc["pickup_bucket"]]
    at_risk_ids: set[str] = set()
    for sit in state.situations:
        if sit["type"] == "inbound_delay":
            a = engine.situation_analysis(state, sit["situation_id"])
            if a and not _is_published(state, sit):
                at_risk_ids |= {p["task_id"] for p in a.at_risk}
        elif sit["type"] == "staff_callout" and not _is_published(state, sit) and sit["status"] not in ("resolved", "dismissed", "rejected"):
            at_risk_ids |= set((sit.get("data") or {}).get("frozen_at_risk") or [])
    totals = {str(p["fulfillment_order_id"]): p["order_total"] for p in state.snapshot["pickups"]}
    rows, lines = [], []
    for t in tasks:
        if orders and _order_of(t).lstrip("#") not in orders:
            continue
        if people and not orders and not (set(engine.task_assignees(state, t)) & people):
            continue
        risk = t["task_id"] in at_risk_ids
        total = totals.get(str(t.get("source_reference_id")))
        rows.append({"order": _order_of(t), "task_id": t["task_id"], "picker": _name(state, t.get("assigned_to")), "due": t12(t["due_at"]), "status": t["status"], "at_risk": risk})
        lines.append(
            f"{_order_of(t)} ({t['task_id']}): picker {_name(state, t.get('assigned_to'))}, pick window {window(t.get('planned_start_at'), t.get('planned_end_at'))}, "
            f"due {t12(t['due_at'])}, status {t['status']}" + (f", order total {money(total)}" if total else "") + (", AT RISK" if risk else "")
        )
    done = len([t for t in tasks if t["status"] == "completed"])
    if orders or people:
        if not rows:
            return {"pickups": [], "at_risk": sorted(at_risk_ids)}, ["No tracked pickup task matches that order or person."]
        return {"pickups": rows, "at_risk": sorted(at_risk_ids)}, lines
    head = f"Tracked customer pickups: {len(tasks)} orders ({done} completed, {len(tasks) - done} open)"
    dues = sorted({t12(t["due_at"]) for t in tasks})
    head += f", due at {', '.join(dues)}" if dues else ""
    head += f"; {len(at_risk_ids)} at risk." if at_risk_ids else "; none at risk."
    by_picker: dict[str, list[str]] = {}
    for t in tasks:
        by_picker.setdefault(_names(state, engine.task_assignees(state, t)), []).append(_order_of(t))
    summary = []
    if by_picker:
        summary.append(
            "Who is assigned to pick which orders (current plan): "
            + "; ".join(f"{who} has {len(os)} order{'s' if len(os) != 1 else ''} ({', '.join(os)})" for who, os in by_picker.items())
            + "."
        )
    return {"pickups": rows, "at_risk": sorted(at_risk_ids), "by_picker": by_picker}, [head] + summary + lines


# ---------------------------------------------------------------------------------------------
def _match_people(state: RuntimeState, q: str) -> set[str]:
    ql = q.lower()
    out = set()
    for e in state.snapshot["employees"]:
        parts = [p for p in re.split(r"\s+", e["display_name"].lower()) if len(p) > 2]
        if e["display_name"].lower() in ql or any(re.search(rf"\b{re.escape(p)}\b", ql) for p in parts):
            out.add(e["employee_id"])
    return out


def _double_bookings(state: RuntimeState, emp_id: str) -> list[str]:
    """Open tasks of one person whose planned windows overlap (a person cannot do two at once)."""
    mine = [
        t for t in state.tasks
        if emp_id in engine.task_assignees(state, t) and t["status"] not in ("completed", "cancelled") and t.get("planned_start_at") and t.get("planned_end_at")
    ]
    out = []
    for i, a in enumerate(mine):
        for b in mine[i + 1:]:
            if engine.ms(a["planned_start_at"]) < engine.ms(b["planned_end_at"]) and engine.ms(b["planned_start_at"]) < engine.ms(a["planned_end_at"]):
                out.append(
                    f"{_name(state, emp_id)} is DOUBLE-BOOKED: {a['task_id']} '{a['title']}' ({window(a['planned_start_at'], a['planned_end_at'])}) "
                    f"overlaps {b['task_id']} '{b['title']}' ({window(b['planned_start_at'], b['planned_end_at'])})."
                )
    return out


def get_task_board(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    q = str(args.get("q") or "").lower().strip()
    people = _match_people(state, q) if q else set()
    bucket_names = {b["bucket_id"]: b["bucket_name"] for b in state.snapshot["buckets"]}
    words = [w for w in re.findall(r"[a-z0-9#-]{3,}", q) if w not in {"task", "tasks", "the", "what", "who", "doing", "does", "are", "for", "all", "any"}]
    rows, lines = [], []
    for t in state.tasks:
        who = engine.task_assignees(state, t)
        hay = f"{t['title']} {t['task_id']} {bucket_names.get(t['bucket_id'], '')} {t['status']} {t.get('description') or ''}".lower()
        if people and not (set(who) & people):
            continue
        if words and not people and not any(w in hay for w in words):
            continue
        blocked = any(b["task_id"] == t["task_id"] and b["status"] != "resolved" for b in state.blockers)
        rows.append({"task_id": t["task_id"], "title": t["title"], "bucket": bucket_names.get(t["bucket_id"]), "status": "blocked" if blocked else t["status"], "assignees": _names(state, who), "window": window(t.get("planned_start_at"), t.get("planned_end_at")), "due": t12(t.get("due_at")), "deferrable": bool(t.get("is_deferrable"))})
        lines.append(_task_line(state, t) + (" [BLOCKED]" if blocked else "") + f" [{bucket_names.get(t['bucket_id'])}]")
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    head = f"Task board ({len(rows)} matching tasks): " + ", ".join(f"{n} {s}" for s, n in sorted(by_status.items())) if rows else "No tasks match."
    extra = [d for p in sorted(people) for d in _double_bookings(state, p)]
    return {"tasks": rows[:60]}, [head] + lines[:40] + extra


def get_staff_live(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    q = str(args.get("q") or "")
    people = _match_people(state, q) if q else set()
    rows, lines = [], []
    now = state.logical_ms()
    buckets: dict[str, list[str]] = {"working": [], "later": [], "out": [], "done": []}
    for s in staff_view(state):
        co = any(r["employee_id"] == s["employee_id"] and r.get("status") == "called_out" for r in state.snapshot["roster"])
        if co:
            buckets["out"].append(s["display_name"])
        elif s["on_shift_now"]:
            buckets["working"].append(s["display_name"])
        elif engine.ms(s["shift_start"]) > now:
            buckets["later"].append(s["display_name"])
        else:
            buckets["done"].append(s["display_name"])
    if not people:
        head = f"Right now {len(buckets['working'])} staff are working: {', '.join(buckets['working']) or 'nobody'}."
        if buckets["later"]:
            head += f" {len(buckets['later'])} more start later today: {', '.join(buckets['later'])}."
        if buckets["out"]:
            head += f" {len(buckets['out'])} called out: {', '.join(buckets['out'])}."
        if buckets["done"]:
            head += f" {len(buckets['done'])} already finished their shift: {', '.join(buckets['done'])}."
        lines.append(head)
    for s in staff_view(state):
        if people and s["employee_id"] not in people:
            continue
        skills = ", ".join(f"{k['name']} (L{k['proficiency']})" for k in s["skills"]) or "no skills recorded"
        called_out = any(r["employee_id"] == s["employee_id"] and r.get("status") == "called_out" for r in state.snapshot["roster"])
        presence = "CALLED OUT today (not working)" if called_out else ("ON shift now" if s["on_shift_now"] else "not on shift now")
        lines.append(
            f"{s['display_name']} ({s['role_label']}, {s['zone_label']}): shift {window(s['shift_start'], s['shift_end'])}, "
            f"{presence}, task in progress/next: {s['current_task'] or 'none'}, "
            f"{s['booked_minutes']} minutes of tasks scheduled today (out of {s['available_minutes']} minutes on shift); skills: {skills}"
        )
        if people:
            lines.extend(_double_bookings(state, s["employee_id"]))
        rows.append({"name": s["display_name"], "role": s["role_label"], "zone": s["zone_label"], "on_shift_now": s["on_shift_now"] and not called_out, "called_out": called_out, "current_task": s["current_task"], "booked_minutes": s["booked_minutes"], "available_minutes": s["available_minutes"], "skills": [k["name"] for k in s["skills"]]})
    return {"staff": rows}, lines or ["No matching staff on today's roster."]


BLOCKER_STATUS_TEXT = {
    "open": "waiting for the lead to look at it",
    "acknowledged": "seen by the lead, new plan being prepared",
    "in_progress": "new plan published, the associate is carrying it out",
    "resolved": "resolved",
}


def get_blockers_live(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    rows, lines = [], []
    for b in state.blockers:
        v = blocker_view(state, b)
        who = (v.get("reported_by") or {}).get("display_name")
        lines.append(f"Blocker {v['blocker_id']} on '{v['task_title']}' ({v['task_id']}): {v['reason_label']} - reported by {who} at {t12(v['reported_at'])}, status: {BLOCKER_STATUS_TEXT.get(v['status'], v['status'])}. {v.get('note') or ''}".strip())
        rows.append({"blocker_id": v["blocker_id"], "task": v["task_title"], "reason": v["reason_label"], "status": v["status"]})
    return {"blockers": rows}, lines or ["There are no blockers reported on any task."]


def get_my_work(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    """Everything about the person asking: their own open tasks, what changed for them, their break and who can help."""
    me = ctx.get("employee_id")
    emp = engine.employee(state, me or "")
    if not emp:
        return {"error": "unknown_viewer"}, ["I can't tell who is asking, so I can't look up personal tasks."]
    now_ms = state.logical_ms()
    lines: list[str] = []
    change_lines: list[str] = []
    row = next((r for r in state.snapshot["roster"] if r["employee_id"] == me), None)

    mine = [t for t in state.tasks if me in engine.task_assignees(state, t) and t["status"] not in ("completed", "cancelled")]
    mine.sort(key=lambda t: engine.ms(t.get("planned_start_at") or t.get("due_at")))
    open_blk = {b["task_id"]: b for b in state.blockers if b["status"] in ("open", "acknowledged")}

    rows: list[dict[str, Any]] = []
    if not mine:
        lines.append(f"{emp['display_name']} has no open tasks assigned right now.")
    else:
        lines.append(f"{emp['display_name']} has {len(mine)} open task(s) assigned:")
    for i, t in enumerate(mine, 1):
        blk = open_blk.get(t["task_id"])
        status = {"not_started": "not started yet", "in_progress": "in progress", "blocked": "blocked", "deferred": "deferred"}.get(t["status"], t["status"])
        extra = ""
        if blk:
            v = blocker_view(state, blk)
            extra = f" BLOCKED: {v['reason_label']} (reported at {t12(v['reported_at'])}; the Store Manager has been alerted and is working on a new plan)."
        note = t.get("change_note")
        if note:
            extra += f" Changed in the latest plan: {note['what']}"
        lines.append(f"Task {i}: '{t['title']}' - planned {window(t.get('planned_start_at'), t.get('planned_end_at'))}, due by {t12(t.get('original_due_at') or t.get('due_at'))}, {status}.{extra}")
        rows.append({"task_id": t["task_id"], "title": t["title"], "status": t["status"], "blocked": bool(blk)})
    workable = [t for t in mine if t["task_id"] not in open_blk]
    if workable:
        nxt = workable[0]
        lines.append(f"Next up for you: '{nxt['title']}' at {t12(nxt.get('planned_start_at'))}.")
    if mine:
        urgent = min(mine, key=lambda t: engine.ms(t.get("original_due_at") or t.get("due_at")))
        lines.append(f"Earliest deadline: '{urgent['title']}', due {t12(urgent.get('original_due_at') or urgent.get('due_at'))}.")
    if any(t["task_id"] in open_blk for t in mine):
        lines.append("A blocked task stays on your list until your lead publishes the new plan and you finish it.")

    # plan changes that concern this person, newest first
    for pub in reversed(state.publications):
        mine_changes = [c for c in pub["changes"] if engine.change_involves(c, me)]
        if mine_changes:
            prop = next((p for p in state.proposals if p["proposal_id"] == pub["proposal_id"]), None)
            sit = next((x for x in state.situations if prop and x["situation_id"] == prop["situation_id"]), None)
            if sit:
                change_lines.append(f"Why your lead changed the plan: {sit['title']}.")
            change_lines.append(f"Plan revision {pub['revision']} was published at {t12(pub['published_at'])}. What changed for you:")
            for c in mine_changes:
                change_lines.append(f"- {engine.describe_change(state, c, me)} Why: {c.get('why', 'to keep customer pickups on time')}")
            break
    else:
        change_lines.append("No plan changes have been published for you.")

    if row:
        b0, b1 = row.get("break_start"), row.get("break_end")
        if b0 and b1:
            when = "already over" if engine.ms(b1) <= now_ms else ("happening now" if engine.ms(b0) <= now_ms else "still ahead")
            clash = [t for t in mine if t.get("planned_start_at") and engine.ms(t["planned_start_at"]) < engine.ms(b1) and engine.ms(t["planned_end_at"]) > engine.ms(b0)]
            lines.append(
                f"Your shift is {window(row['planned_start'], row['planned_end'])}. Your break is {window(b0, b1)} ({when})."
                + (" None of your planned tasks overlap your break." if not clash else f" It overlaps with: {', '.join(t['title'] for t in clash)}.")
            )

    # who can help: leads on shift + people sharing a task + teammates in the same zone
    helpers: list[str] = []
    for r in state.snapshot["roster"]:
        e = engine.employee(state, r["employee_id"]) or {}
        if r["employee_id"] == me or r.get("status") == "called_out":
            continue
        on = engine.ms(r["planned_start"]) <= now_ms < engine.ms(r["planned_end"])
        if on and e.get("role") in ("store_manager", "shift_lead"):
            helpers.append(f"{e['display_name']} ({'Store Manager' if e['role'] == 'store_manager' else 'Shift Lead'}, on shift now)")
    for t in mine:
        for o in engine.task_assignees(state, t):
            if o != me:
                helpers.append(f"{_name(state, o)} (also on '{t['title']}')")
    taken: set[str] = set()
    for pub in reversed(state.publications):
        for c in pub["changes"]:
            if c.get("from") == me and c.get("to") and c["to"] != me and c.get("task_id") not in taken:
                taken.add(c.get("task_id"))
                cur = next((t for t in state.tasks if t["task_id"] == c.get("task_id")), None)
                if cur is None or me in engine.task_assignees(state, cur):
                    continue
                helpers.append(f"{_name(state, c['to'])} (took over '{c['title']}' from you)")
    mates = [
        _name(state, r["employee_id"]) for r in state.snapshot["roster"]
        if r["employee_id"] != me and row and r.get("zone_id") == row.get("zone_id") and engine.ms(r["planned_start"]) <= now_ms < engine.ms(r["planned_end"]) and r.get("status") != "called_out"
    ]
    if mates:
        helpers.append(f"{', '.join(mates)} (same zone, on shift now)")
    lines.append("People who can help you: " + ("; ".join(helpers) if helpers else "your lead on duty") + ".")
    if re.search(r"chang|why did|different|moved|what happened|handed|swap", str(ctx.get("question") or ""), re.I):
        lines = change_lines + lines
    else:
        lines = lines + change_lines
    return {"employee": emp["display_name"], "tasks": rows}, lines


def get_activity(state: RuntimeState, args: dict, ctx: Ctx) -> Result:
    evs = sorted(state.events, key=lambda e: engine.ms(e["at"]))[-20:]
    lines = [f"{t12(e['at'])} - {e['label']}: {e['detail']} (by {_name(state, e['actor'])}{', ' + e['situation_id'] if e.get('situation_id') else ''})" for e in evs]
    for pub in state.publications:
        lines.append(
            f"Plan revision {pub['revision']} published at {t12(pub['published_at'])} for proposal {pub['proposal_id']}: "
            f"{len(pub['changes'])} task change(s), {pub['associates_notified']} associate(s) notified ({_names(state, pub['recipients'])})."
        )
    for p in state.proposals:
        if p.get("decided_by"):
            lines.append(f"Proposal {p['proposal_id']} {p['status']} - decided by {_name(state, p['decided_by'])} at {t12(p['decided_at'])}.")
    return {"events": len(evs), "publications": len(state.publications)}, lines or ["No events have been recorded yet this shift."]


IMPL: dict[str, Callable[[RuntimeState, dict, Ctx], Result]] = {
    "get_live_status": get_live_status,
    "get_situations": get_situations,
    "get_proposal": get_proposal,
    "get_plan_changes": get_plan_changes,
    "get_live_inbound": get_live_inbound,
    "get_pickups_live": get_pickups_live,
    "get_task_board": get_task_board,
    "get_staff_live": get_staff_live,
    "get_blockers_live": get_blockers_live,
    "get_activity": get_activity,
    "get_my_work": get_my_work,
}
