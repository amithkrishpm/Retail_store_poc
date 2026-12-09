"""View models (port of frontend/src/mocks/views.ts)."""

from __future__ import annotations

from typing import Any

from backend.app.runtime import engine
from backend.app.runtime.engine import (
    build_alternatives,
    citation,
    employee,
    evidence_refs,
    feed_label,
    is_open_status,
    iso,
    ms,
    on_shift_at,
    overlaps,
    person,
    roster_of,
    situation_analysis,
    solvability_checks,
    stale_feeds,
    task,
    task_assignees,
    tick_inbound,
)
from backend.app.runtime.format_util import duration_minutes, fmt_time
from backend.app.runtime.state import RuntimeState


def constraint_options_for(state: RuntimeState, situation_type: str | None) -> list[dict[str, str]]:
    by = state.scenarios.get("constraint_options_by_situation") or {}
    if situation_type and situation_type in by:
        return by[situation_type]
    return state.scenarios.get("constraint_options", [])

MIN = engine.MIN
ROLE_LABELS = {
    "store_manager": "Store Manager",
    "shift_lead": "Store Manager",
    "associate": "Associate",
    "specialist": "Specialist",
    "seasonal": "Seasonal Associate",
}


def role_label(role: str) -> str:
    return ROLE_LABELS.get(role, role)


def zone_label(state: RuntimeState, zid: str | None) -> str:
    if not zid:
        return "—"
    return next((z["zone_name"] for z in state.snapshot["zones"] if z["zone_id"] == zid), zid)


def session_view(state: RuntimeState, employee_id: str) -> dict[str, Any]:
    u = next(x for x in state.snapshot["users"] if x["employee_id"] == employee_id)
    e = employee(state, employee_id) or {}
    return {
        "user_id": u["user_id"],
        "employee_id": employee_id,
        "display_name": e.get("display_name", employee_id),
        "role": u["app_role"],
        "role_label": role_label(e.get("role", "")),
        "roster_role": e.get("role"),
        "store_id": state.snapshot["store"]["store_id"],
        "store_name": state.snapshot["store"]["store_name"],
        "is_demo_admin": u["is_demo_admin"],
        "can_approve_manager_only": e.get("role") == "store_manager",
    }


def freshness_view(state: RuntimeState) -> dict[str, Any]:
    from backend.app.runtime.heartbeats import touch_heartbeats

    touch_heartbeats(state)
    now = state.logical_ms()
    feeds = []
    for h in state.heartbeats:
        stale = now - ms(h["last_observed_at"]) > h["freshness_threshold_minutes"] * MIN
        if state.stale_feed == h["source_system"]:
            stale = True
        feeds.append(
            {
                "source_system": h["source_system"],
                "label": feed_label(state, h["source_system"]),
                "last_observed_at": h["last_observed_at"],
                "threshold_minutes": h["freshness_threshold_minutes"],
                "is_stale": stale,
            }
        )
    return {"all_fresh": all(not f["is_stale"] for f in feeds), "feeds": feeds}


def _task_tracking_tone(t: dict[str, Any]) -> str:
    if t.get("status") == "completed":
        return "ok"
    if t.get("status") == "blocked":
        return "risk"
    if t.get("status") == "in_progress":
        return "info"
    if t.get("status") in ("not_started", "deferred"):
        return "warn"
    return "neutral"


def _tracking_block(state: RuntimeState, sit: dict[str, Any], a: Any, published: bool) -> dict[str, Any] | None:
    if sit["status"] not in ("approved", "approved_modified", "executing", "monitoring", "resolved"):
        return None
    rows: list[dict[str, Any]] = []
    pickup_tasks: list[dict[str, Any]] = []
    if sit["type"] == "inbound_delay" and a:
        pickup_tasks = list(a.pickups)
    elif sit["type"] == "staff_callout":
        d = sit.get("data") or {}
        pickup_tasks = [task(state, tid) for tid in (d.get("frozen_at_risk") or []) if task(state, tid)]
    else:
        d = sit.get("data") or {}
        t0 = task(state, d.get("task_id", "")) if d.get("task_id") else None
        if t0:
            pickup_tasks = [t0]
    for pt in pickup_tasks:
        t = pt if isinstance(pt, dict) and pt.get("task_id") else task(state, pt["task_id"])
        if not t:
            continue
        owners = task_assignees(state, t)
        names = ", ".join((employee(state, eid) or {}).get("display_name", eid) for eid in owners) or "Unassigned"
        ack = any(
            n.get("read") and n.get("type") == "plan_change" and t["task_id"] in (n.get("payload") or {}).get("task_ids", [])
            for n in state.notifications
        )
        rows.append(
            {
                "task_id": t["task_id"],
                "title": t["title"],
                "assignee_name": names,
                "status": t["status"],
                "tone": _task_tracking_tone(t),
                "acknowledged": ack or t["status"] in ("in_progress", "completed"),
            }
        )
    if not rows:
        return None
    done = sum(1 for r in rows if r["status"] == "completed")
    return {
        "progress_done": done,
        "progress_total": len(rows),
        "tasks": rows,
        "resolved": sit["status"] == "resolved",
        "resolved_at": sit["updated_at"] if sit["status"] == "resolved" else None,
    }


def _diagnosis_block(state: RuntimeState, sit: dict[str, Any], a: Any, presentation: dict[str, Any], published: bool) -> dict[str, Any]:
    prompts = ["What is the issue?", "Who else is free?", "What happens if we wait?"]
    if sit["type"] == "inbound_delay" and a:
        shipment = next((s for s in state.shipments if s["shipment_nbr"] == a.scenario["trigger"]["shipment_id"]), None)
        late = 0
        if shipment and shipment.get("expected_receipt_date") and shipment.get("actual_arrival_date"):
            late = round((ms(shipment["actual_arrival_date"]) - ms(shipment["expected_receipt_date"])) / MIN)
        at_risk_now = 0 if published else len(a.at_risk)
        who_conflict = (employee(state, a.conflict_person or "") or {}).get("display_name") if a.conflict_person else None
        sections: list[dict[str, Any]] = [
            {
                "id": "truck",
                "title": "Which shipment",
                "facts": [
                    {"label": "Late shipment", "value": f"{shipment['shipment_nbr'] if shipment else '—'} · {duration_minutes(late)} late", "tone": "risk"},
                    {"label": "Expected", "value": fmt_time((shipment or {}).get("expected_receipt_date")), "tone": "neutral"},
                    {"label": "Checked in", "value": fmt_time((shipment or {}).get("actual_arrival_date")), "tone": "risk"},
                    {"label": "Dock · volume", "value": f"{(shipment or {}).get('dock_nbr') or '—'} · {(shipment or {}).get('units') or '—'} units", "tone": "neutral"},
                ],
                "entities": [{"kind": "shipment", "id": a.scenario["trigger"]["shipment_id"], "label": a.scenario["trigger"]["shipment_id"]}],
            },
        ]
        other_ships = [s for s in state.shipments if shipment and s["shipment_nbr"] != shipment["shipment_nbr"]]
        if other_ships:
            sections[0]["facts"].append(
                {
                    "label": "Other trucks today",
                    "value": "; ".join(f"{s['shipment_nbr']} on time" for s in other_ships[:3]),
                    "tone": "ok",
                }
            )
        pickup_entities = []
        pickup_facts = []
        for p in a.pickups:
            ord_row = next(
                (o for o in state.snapshot.get("pickups", []) if str(o.get("fulfillment_order_id")) == p.get("source_reference_id")),
                None,
            )
            label = (ord_row or {}).get("customer_name") or p.get("title") or p["task_id"]
            at_risk = p["task_id"] in {x["task_id"] for x in a.at_risk} and not published
            pickup_facts.append(
                {
                    "label": label,
                    "value": f"Due {fmt_time(p.get('due_at') or t.get('original_due_at') if (t := task(state, p['task_id'])) else None)}{' · at risk' if at_risk else ' · on track'}",
                    "tone": "risk" if at_risk else "ok",
                }
            )
            pickup_entities.append({"kind": "order", "id": p.get("order_nbr") or p["task_id"], "label": label})
        sections.append(
            {
                "id": "affected",
                "title": "What is affected",
                "facts": [
                    {"label": "Customer pickups", "value": f"{len(a.pickups) - at_risk_now} of {len(a.pickups)} covered", "tone": "risk" if at_risk_now else "ok"},
                    *pickup_facts[:8],
                ],
                "entities": pickup_entities,
            }
        )
        conflict_txt = (
            f"{who_conflict} is on the protected unloading crew through {fmt_time(a.dock['planned_end_at'])} while pickups are due at {fmt_time(a.due_at)}."
            if who_conflict
            else f"The unloading crew is protected through {fmt_time(a.dock['planned_end_at'])} while pickups are due at {fmt_time(a.due_at)}."
        )
        sections.append({"id": "conflict", "title": "Why it conflicts", "narrative": conflict_txt, "entities": [{"kind": "task", "id": a.dock["task_id"], "label": a.dock["title"]}]})
        sections.append(
            {
                "id": "urgency",
                "title": "Why it needs you now",
                "facts": [{"label": "Next pickup deadline", "value": fmt_time(a.due_at), "tone": "risk"}],
            }
        )
        prompts = ["Which shipment is late?", "Who is on the unloading crew?", "Who else is free for pickups?"]
        return {"headline": sit.get("summary") or presentation["headline"], "card_type": "inbound_delay", "sections": sections, "lumix_prompts": prompts}
    if sit["type"] == "staff_callout":
        return {
            "headline": sit.get("summary") or presentation["headline"],
            "card_type": "staff_callout",
            "sections": [{"id": "facts", "title": "What happened", "facts": presentation["facts"]}],
            "lumix_prompts": ["Who can cover these pickups?", "What is the impact on customers?"],
        }
    return {
        "headline": sit.get("summary") or presentation["headline"],
        "card_type": presentation.get("card_type", sit["type"]),
        "sections": [{"id": "facts", "title": "What we know", "facts": presentation["facts"], "entities": presentation.get("entities") or []}],
        "lumix_prompts": prompts,
    }


def _order_label(order: dict[str, Any] | None, task_row: dict[str, Any]) -> str:
    name = str((order or {}).get("order_name") or "").strip()
    if name:
        return f"Order {name}" if name.startswith("#") else f"Order #{name}"
    title = str(task_row.get("title") or "")
    marker = "#"
    if marker in title:
        return "Order " + marker + title.split(marker, 1)[1].split()[0]
    return title or task_row.get("task_id", "Pickup")


def _plan_step(current: dict[str, Any] | None) -> dict[str, Any] | None:
    frozen = (current or {}).get("frozen") or {}
    alts = frozen.get("alternatives") or []
    rec = next((x for x in alts if x.get("alternative_id") == frozen.get("recommended")), None)
    if not rec:
        return None
    base = next((x for x in alts if x.get("kind") == "baseline"), None)
    people: dict[str, str] = {}
    for d in rec.get("diffs") or []:
        after = d.get("person_after") or {}
        before = d.get("person_before") or {}
        if after.get("employee_id") and after.get("employee_id") != before.get("employee_id"):
            people[after["employee_id"]] = after.get("display_name") or after["employee_id"]
    diffs = rec.get("diffs") or []
    return {
        "alternative_id": rec["alternative_id"],
        "name": rec.get("name"),
        "summary": rec.get("summary"),
        "before": (base or {}).get("on_time"),
        "after": rec.get("on_time"),
        "people": [{"employee_id": k, "name": v} for k, v in people.items()],
        "tasks_changed": len([d for d in diffs if d.get("change") != "deferred"]),
        "tasks_deferred": len([d for d in diffs if d.get("change") == "deferred"]),
        "proposal_id": (current or {}).get("proposal_id"),
    }


def _impact_rows(state: RuntimeState, rows: list[dict[str, Any]], at_risk_ids: set[str]) -> list[dict[str, Any]]:
    from backend.app.runtime.pickups import pickup_line, product_title_from_task

    out: list[dict[str, Any]] = []
    for p in rows:
        fid = p.get("source_reference_id")
        order = next((o for o in state.snapshot.get("pickups", []) if str(o.get("fulfillment_order_id")) == str(fid)), None)
        line = pickup_line(state, fid) if fid else None
        out.append(
            {
                "task_id": p["task_id"],
                "order_id": str(fid) if fid else p["task_id"],
                "label": _order_label(order, p),
                "product_line": (line or {}).get("product_title") or product_title_from_task(p),
                "due_at": p.get("original_due_at") or p.get("due_at"),
                "value": float((order or {}).get("order_total") or 0),
                "at_risk": p["task_id"] in at_risk_ids,
                "assignee": (employee(state, p.get("assigned_to") or "") or {}).get("display_name"),
            }
        )
    out.sort(key=lambda r: (not r["at_risk"], str(r["due_at"] or ""), r["label"]))
    return out


def _walkthrough_steps(state: RuntimeState, sit: dict[str, Any], a: Any, presentation: dict[str, Any], published: bool, current: dict[str, Any] | None) -> dict[str, Any]:
    """Four-step guided brief (what / why / impact / plan). Everything is read from data already computed."""
    plan = _plan_step(current)
    if sit["type"] == "inbound_delay" and a:
        shipment = next((s for s in state.shipments if s["shipment_nbr"] == a.scenario["trigger"]["shipment_id"]), None) or {}
        expected, arrived = shipment.get("expected_receipt_date"), shipment.get("actual_arrival_date")
        late = round((ms(arrived) - ms(expected)) / MIN) if expected and arrived else a.late_minutes
        risk_ids = set() if published else {x["task_id"] for x in a.at_risk}
        rows = _impact_rows(state, a.pickups, risk_ids)
        exposure = sum(r["value"] for r in rows if r["at_risk"])
        base_on_time = (plan or {}).get("before") or {"met": len(a.pickups) - len(risk_ids), "total": len(a.pickups)}
        crew = [
            {"employee_id": e, "name": (employee(state, e) or {}).get("display_name", e), "locked_until": a.dock.get("planned_end_at")}
            for e in a.crew
        ]
        who = (employee(state, a.conflict_person or "") or {}).get("display_name") if a.conflict_person else None
        others = []
        for s in state.shipments:
            if s["shipment_nbr"] == shipment.get("shipment_nbr"):
                continue
            ex, ar = s.get("expected_receipt_date"), s.get("actual_arrival_date")
            others.append({"id": s["shipment_nbr"], "status": "late" if ex and ar and ms(ar) - ms(ex) > 5 * MIN else "on_time"})
        rule = next((r for r in state.snapshot["rules"] if r["rule_id"] == "RULE-001"), None)
        rules = []
        if rule:
            rules.append({"title": rule["rule_name"], "summary": (rule.get("rule_description") or rule["rule_name"])[:200]})
        rules.append({"title": "Original deadlines never move", "summary": "Customers were promised a pickup time; the plan works around it."})
        kpis = [{"label": "Late", "value": duration_minutes(late), "tone": "risk"}, {"label": "Pickups at risk", "value": f"{len(risk_ids)} of {len(a.pickups)}", "tone": "risk" if risk_ids else "ok"}]
        if exposure:
            kpis.append({"label": "Orders exposed", "value": f"${exposure:,.0f}", "tone": "risk"})
        return {
            "what": {
                "headline": f"Truck is {duration_minutes(late)} late",
                "sentence": f"It checked in at {fmt_time(arrived)}. Unloading now runs until {fmt_time(a.dock.get('planned_end_at'))}.",
                "late_minutes": late,
                "kpis": kpis,
                "timeline": [
                    {"kind": "expected", "label": "Expected", "at": expected},
                    {"kind": "arrived", "label": "Arrived", "at": arrived},
                    {"kind": "unload_end", "label": "Unloading ends", "at": a.dock.get("planned_end_at")},
                    {"kind": "deadline", "label": "Pickups due", "at": a.due_at},
                ],
                "shipment": {"id": shipment.get("shipment_nbr"), "vendor": shipment.get("vendor_name"), "dock": shipment.get("dock_door"), "units": shipment.get("total_units")},
                "other_shipments": others,
            },
            "why": {
                "narrative": (
                    f"{who} is on the protected unloading crew until {fmt_time(a.dock.get('planned_end_at'))}, but also holds pickups due at {fmt_time(a.due_at)}."
                    if who
                    else f"The unloading crew is protected until {fmt_time(a.dock.get('planned_end_at'))}, while pickups are due at {fmt_time(a.due_at)}."
                ),
                "crew": crew,
                "conflict_employee_id": a.conflict_person,
                "rules": rules,
                "if_nothing": base_on_time,
            },
            "impact": {"at_risk": len(risk_ids), "total": len(a.pickups), "exposure": exposure, "pickups": rows},
            "plan": plan,
        }
    d = sit.get("data") or {}
    if sit["type"] == "staff_callout":
        ids = set(d.get("frozen_at_risk") or [])
        tasks_ = [t for t in state.tasks if t["task_id"] in ids]
    else:
        t0 = task(state, d.get("task_id", "")) if d.get("task_id") else None
        tasks_ = [t0] if t0 else []
    risk_ids = {t["task_id"] for t in tasks_ if t["status"] != "completed"} if not published else set()
    rows = _impact_rows(state, tasks_, risk_ids)
    facts = presentation.get("facts") or []
    return {
        "what": {
            "headline": presentation.get("headline") or sit["title"],
            "sentence": sit.get("summary") or "",
            "late_minutes": None,
            "kpis": [{"label": f["label"], "value": f["value"], "tone": f.get("tone") or "neutral"} for f in facts[:3]],
            "timeline": [],
            "shipment": None,
            "other_shipments": [],
        },
        "why": {"narrative": sit.get("summary") or "", "crew": [], "conflict_employee_id": None, "rules": [], "if_nothing": (plan or {}).get("before")},
        "impact": {"at_risk": len(risk_ids), "total": len(tasks_), "exposure": sum(r["value"] for r in rows if r["at_risk"]), "pickups": rows},
        "plan": plan,
    }


def situation_view(state: RuntimeState, sit: dict[str, Any]) -> dict[str, Any]:
    a = situation_analysis(state, sit["situation_id"]) if sit["type"] == "inbound_delay" else None
    current = next(
        (p for p in reversed(state.proposals) if p["situation_id"] == sit["situation_id"] and p["status"] != "superseded"),
        None,
    )
    published = any(
        state.publications
        and state.proposals
        and any(p["proposal_id"] == pub["proposal_id"] and p["situation_id"] == sit["situation_id"] for p in state.proposals)
        for pub in state.publications
    )
    if a:
        shipment = next((s for s in state.shipments if s["shipment_nbr"] == a.scenario["trigger"]["shipment_id"]), None)
        at_risk_now = 0 if published else len(a.at_risk)
        headline = sit["title"]
        if sit["status"] == "proposed" and at_risk_now and f"{at_risk_now} of" not in headline:
            headline = f"Late truck puts {at_risk_now} of {len(a.pickups)} pickups at risk"
        presentation = {
            "card_type": "capacity_at_risk",
            "headline": headline,
            "facts": [
                {"label": "Truck expected", "value": fmt_time(shipment.get("expected_receipt_date") if shipment else None), "tone": "neutral"},
                {"label": "Checked in", "value": fmt_time(shipment.get("actual_arrival_date") if shipment else None), "tone": "risk"},
                {"label": "Pickups due", "value": f"{len(a.pickups) - at_risk_now} of {len(a.pickups)} covered", "tone": "risk" if at_risk_now else "ok"},
            ],
            "deadlines": [{"label": "Customer pickups", "original_at": a.due_at, "revised_at": None, "at_risk": at_risk_now > 0}],
            "entities": [],
            "actions_hint": ["review_proposal"],
        }
        deadline = a.due_at
        affected = len(a.pickups)
    elif sit["type"] == "staff_callout":
        d = sit.get("data") or {}
        mine = [t for t in state.tasks if t["task_id"] in (d.get("frozen_at_risk") or [])]
        who = (employee(state, d.get("employee_id", "")) or {}).get("display_name", "An associate")
        deadline = min((t["due_at"] for t in mine), key=lambda x: x, default=None)
        waiting = 0 if published else len([t for t in mine if t["status"] != "completed"])
        presentation = {
            "card_type": "staff_callout",
            "headline": sit["title"],
            "facts": [
                {"label": "Called out", "value": who, "tone": "risk"},
                {"label": "Pickups to reassign", "value": f"{waiting} of {len(mine)}", "tone": "risk" if waiting else "ok"},
                {"label": "Pickups due", "value": fmt_time(deadline), "tone": "neutral"},
            ],
            "deadlines": [{"label": "Customer pickups", "original_at": deadline, "revised_at": None, "at_risk": waiting > 0}],
            "entities": [],
            "actions_hint": ["review_proposal"],
        }
        affected = len(mine)
    else:
        d = sit.get("data") or {}
        t = task(state, d.get("task_id", "")) if d.get("task_id") else None
        deadline = (t or {}).get("original_due_at")
        affected = 1
        blk = next((b for b in state.blockers if b.get("situation_id") == sit["situation_id"]), None)
        reason = (blk or {}).get("reason_code") or "blocker"
        reason_lbl = next(
            (r["label"] for r in state.scenarios.get("blocker_reasons", []) if r["code"] == reason),
            "Task blocker",
        )
        action = "review_proposal" if sit["status"] in ("proposed", "monitoring") else "acknowledge_blocker"
        presentation = {
            "card_type": sit["type"],
            "headline": sit["title"],
            "facts": [
                {"label": "Task", "value": (t or {}).get("title", "—")},
                {"label": "Reason", "value": reason_lbl},
            ],
            "deadlines": [{"label": "Customer promise", "original_at": deadline, "revised_at": None, "at_risk": sit["status"] != "monitoring"}],
            "entities": [],
            "actions_hint": [action],
        }
    cites = [c for c in [citation(state, x) for x in ("SOP-RCV-001@v2.0#S03", "SOP-PU-001@v1.2#S01")] if c]
    sev_rank = {"critical": 300, "high": 200, "medium": 100, "low": 0}.get(sit["severity"], 0)
    at_risk_rank = len(a.at_risk) * 10 if a and not published else 0
    blk_row = next((b for b in state.blockers if b.get("situation_id") == sit["situation_id"]), None)
    if sit["type"] == "inbound_delay":
        type_label = "Inbound delay"
    elif sit["type"] == "task_blocker":
        rc = (blk_row or {}).get("reason_code")
        type_label = next(
            (r["label"] for r in state.scenarios.get("blocker_reasons", []) if r["code"] == rc),
            "Task blocker",
        )
    elif sit["type"] == "staff_callout":
        type_label = "Staff call-out"
    else:
        type_label = sit["type"]
    status = sit["status"]
    if status == "proposed" or (sit["type"] == "inbound_delay" and status not in ("monitoring", "resolved", "dismissed", "rejected", "needs_info")):
        next_step = {
            "label": "See recommended plan",
            "description": "A plan is ready. Nothing changes until you approve it.",
            "action": "review_proposal",
            "target_id": (current or {}).get("proposal_id"),
        }
    elif status == "monitoring":
        next_step = {
            "label": "View on timeline",
            "description": "The plan is published. LumiX is watching the deadlines.",
            "action": "view_monitoring",
            "target_id": None,
        }
    elif status == "needs_info":
        next_step = {"label": "Answer request", "description": "More information is needed before a plan can be made.", "action": "answer_info", "target_id": None}
    elif status in ("resolved", "dismissed", "rejected") or sit["type"] != "task_blocker":
        next_step = {"label": "Nothing needed", "description": "No action is needed from you right now.", "action": "none", "target_id": None}
    else:
        next_step = {
            "label": "Acknowledge blocker",
            "description": "An associate is blocked.",
            "action": "acknowledge_blocker",
            "target_id": sit["situation_id"],
        }
    trk = _tracking_block(state, sit, a, published)
    diag = None
    if not (trk and sit["status"] in ("approved", "approved_modified", "executing", "monitoring", "resolved")):
        diag = _diagnosis_block(state, sit, a, presentation, published)
        diag["steps"] = _walkthrough_steps(state, sit, a, presentation, published, current)
    return {
        "situation_id": sit["situation_id"],
        "type": sit["type"],
        "type_label": type_label,
        "severity": sit["severity"],
        "status": sit["status"],
        "title": sit["title"],
        "summary": sit["summary"],
        "detected_at": sit["detected_at"],
        "updated_at": sit["updated_at"],
        "impact_rank": sev_rank + at_risk_rank + (50 if sit["status"] == "proposed" else 0) if is_open_status(sit["status"]) else -1,
        "affected_count": affected,
        "original_deadline_at": deadline,
        "presentation": presentation,
        "solvability": solvability_checks(state, a),
        "current_proposal_id": (current or {}).get("proposal_id"),
        "proposal_ids": sit.get("proposal_ids", []),
        "lifecycle_step": "approve" if sit["status"] == "proposed" else "monitor" if sit["status"] == "monitoring" else "identify",
        "lifecycle_failed_reason": None,
        "next_step": next_step,
        "evidence_refs": evidence_refs(state),
        "sop_citations": cites,
        "escalation": None,
        "tracking": trk,
        "diagnosis": diag,
    }


def proposal_view(state: RuntimeState, proposal_id: str) -> dict[str, Any] | None:
    p = next((x for x in state.proposals if x["proposal_id"] == proposal_id), None)
    if not p:
        return None
    sit = next(s for s in state.situations if s["situation_id"] == p["situation_id"])
    frozen = p.get("frozen")
    if not frozen:
        if sit.get("type") == "task_blocker":
            return None
        a = situation_analysis(state, sit["situation_id"])
        if not a:
            return None
        alts, rec = build_alternatives(state, a, p.get("constraints") or [])
        frozen = {
            "alternatives": alts,
            "recommended": rec,
            "solvability": solvability_checks(state, a),
            "original_deadline_at": a.due_at,
        }
    rec = frozen["recommended"]
    alts = frozen["alternatives"]
    plan_rule_ids = {"RULE-001", "RULE-002", "RULE-003", "RULE-004", "RULE-005"}
    rules_checked = [
        {
            "rule_id": r["rule_id"],
            "rule_name": r["rule_name"],
            "passed": True,
            "hard": bool(r.get("is_hard_constraint")),
            "summary": (r.get("rule_description") or r["rule_name"])[:200],
        }
        for r in state.snapshot["rules"]
        if r["rule_id"] in plan_rule_ids
    ]
    hints = state.scenarios.get("alternative_note_hints") or {}
    return {
        "proposal_id": p["proposal_id"],
        "situation_id": p["situation_id"],
        "situation_title": sit["title"],
        "situation_type": sit.get("type"),
        "alternative_note_hint": hints.get(sit.get("type") or ""),
        "severity": sit["severity"],
        "status": p["status"],
        "proposal_revision": p["proposal_revision"],
        "plan_revision": p["plan_revision"],
        "snapshot_version": p["snapshot_version"],
        "created_at": p["created_at"],
        "title": next((x["name"] for x in alts if x["alternative_id"] == rec), "Proposal"),
        "recommended_alternative_id": rec,
        "approved_alternative_id": next((x["alternative_id"] for x in alts if x.get("approved")), None),
        "alternatives": alts,
        "trace": {
            "methods_run": [
                {"method": "rules", "status": "ran", "detail": f"{len(state.snapshot['rules'])} rules"},
                {"method": "optimisation", "status": "ran", "detail": "CP-SAT"},
                {"method": "sop", "status": "ran", "detail": "SOP checks"},
            ],
            "rules": [],
            "solver": {"status": "OPTIMAL", "objective": "Maximise on-time pickups", "solve_ms": 184},
            "sop_citations": [
                c
                for c in [citation(state, x) for x in (("SOP-PU-002@v2.1#S02", "SOP-PU-002@v2.1#S03") if sit.get("type") in ("task_blocker", "staff_callout") else ("SOP-RCV-001@v2.0#S03",))]
                if c
            ],
        },
        "assumptions": frozen.get("assumptions") or ["Each pickup takes 4 minutes."],
        "gaps": [],
        "evidence_refs": evidence_refs(state),
        "solvability": frozen["solvability"],
        "rules_checked": rules_checked,
        "original_deadline_at": frozen["original_deadline_at"],
        "requires_store_manager": any(
            (a.get("requires_role") == "store_manager" and a["alternative_id"] == rec) for a in alts
        ),
        "stale_feeds": stale_feeds(state),
        "constraint_options": constraint_options_for(state, sit.get("type")),
        "reject_reasons": state.scenarios.get("reject_reasons", []),
        "supersedes_id": p.get("supersedes_id"),
        "superseded_by_id": p.get("superseded_by_id"),
        "decided_by": (employee(state, p["decided_by"]) or {}).get("display_name") if p.get("decided_by") else None,
        "decided_at": p.get("decided_at"),
    }


def is_blocking(b: dict[str, Any]) -> bool:
    """A blocker stops the task (and needs the lead) until a replacement plan is published; after that the task goes ahead."""
    return b["status"] in ("open", "acknowledged")


def task_view(state: RuntimeState, t: dict[str, Any], viewer: str | None = None) -> dict[str, Any]:
    blocked = any(b["task_id"] == t["task_id"] and is_blocking(b) for b in state.blockers)
    assignees = task_assignees(state, t)
    return {
        "task_id": t["task_id"],
        "title": t["title"],
        "description": t.get("description") or "",
        "status": "blocked" if blocked else t["status"],
        "priority": t["priority"],
        "zone_id": t.get("zone_id"),
        "zone_label": zone_label(state, t.get("zone_id")),
        "bucket_label": next((b["bucket_name"] for b in state.snapshot["buckets"] if b["bucket_id"] == t["bucket_id"]), t["bucket_id"]),
        "assignees": [{"employee_id": a, "display_name": (employee(state, a) or {}).get("display_name", a), "assignment_role": "primary" if i == 0 else "secondary"} for i, a in enumerate(assignees)],
        "original_due_at": t["original_due_at"],
        "due_at": t["due_at"],
        "planned_start_at": t["planned_start_at"],
        "planned_end_at": t["planned_end_at"],
        "plan_revision": t.get("plan_revision"),
        "has_blocker": blocked,
        "blocker_reason": next((b["reason_code"] for b in state.blockers if b["task_id"] == t["task_id"] and is_blocking(b)), None),
        "sop_version_id": t.get("sop_version_id"),
        "steps": [],
        "acknowledged": viewer in (t.get("acknowledged_by") or []) if viewer else False,
        "change_note": t.get("change_note"),
    }


def dashboard_summary(state: RuntimeState) -> dict[str, Any]:
    tick_inbound(state)
    open_sits = [s for s in state.situations if is_open_status(s["status"])]
    by = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for x in open_sits:
        by[x["severity"]] = by.get(x["severity"], 0) + 1
    sc = state.scenarios["scenarios"][0]
    pickups = [t for t in state.tasks if t["bucket_id"] == sc["pickup_bucket"] and t["status"] != "completed"]
    inbound = next((s for s in state.situations if s["type"] == "inbound_delay"), None)
    published = bool(state.publications)
    at_risk = 0
    if inbound and not published:
        a = situation_analysis(state, inbound["situation_id"])
        at_risk = len(a.at_risk) if a else 0
    return {
        "open_by_severity": by,
        "commitments": {"at_risk": at_risk, "total": len(pickups)},
        "coverage": {"now": len(state.snapshot["roster"]), "required": len(state.snapshot["roster"])},
        "open_blockers": len([b for b in state.blockers if is_blocking(b)]),
        "pending_decisions": len([p for p in state.proposals if p["status"] == "proposed"]),
        "needs_info": len([s for s in state.situations if s["status"] == "needs_info"]),
        "latest_publication": state.publications[-1] if state.publications else None,
    }


def feed_view(state: RuntimeState) -> list[dict]:
    return [
        {"event_id": e["event_id"], "at": e["at"], "kind": e["kind"], "text": f"{e['label']}: {e['detail']}", "situation_id": e["situation_id"]}
        for e in sorted(state.events, key=lambda x: (-ms(x["at"]), x["event_id"]))[:30]
    ]


def blocker_view(state: RuntimeState, b: dict) -> dict:
    t = task(state, b["task_id"])
    sid = b.get("situation_id")
    proposal_id = None
    if sid:
        prop = next(
            (
                p
                for p in reversed(state.proposals)
                if p["situation_id"] == sid and p["status"] in ("proposed", "executed")
            ),
            None,
        )
        proposal_id = (prop or {}).get("proposal_id")
    return {
        "blocker_id": b["blocker_id"],
        "task_id": b["task_id"],
        "task_title": (t or {}).get("title", b["task_id"]),
        "reported_by": person(state, b["reported_by"]),
        "reason_code": b["reason_code"],
        "reason_label": next((r["label"] for r in state.scenarios.get("blocker_reasons", []) if r["code"] == b["reason_code"]), b["reason_code"]),
        "note": b.get("note", ""),
        "reported_at": b["reported_at"],
        "original_due_at": (t or {}).get("original_due_at", b["reported_at"]),
        "status": b["status"],
        "situation_id": sid,
        "proposal_id": proposal_id,
    }


def plan_banner(state: RuntimeState, viewer: str) -> dict | None:
    pub = next((p for p in reversed(state.publications) if viewer in p.get("recipients", [])), None)
    if not pub or (state.plan_acks.get(viewer, 0) >= pub["revision"]):
        return None
    from backend.app.runtime.engine import change_involves, describe_change

    mine = [c for c in pub["changes"] if change_involves(c, viewer)]
    # Only what concerns this person, in words written for them.
    shown = [{**c, "what": describe_change(state, c, viewer)} for c in (mine or pub["changes"])]
    return {"revision": pub["revision"], "published_at": pub["published_at"], "changes": shown}


def _staff_primary_task(mine: list[dict], now: int) -> tuple[dict | None, str | None]:
    """Task to show on the roster: in progress, in-window, or next upcoming."""
    if not mine:
        return None, None
    in_prog = next((t for t in mine if t.get("status") == "in_progress"), None)
    if in_prog:
        return in_prog, "current"
    current = next((t for t in mine if ms(t["planned_start_at"]) <= now < ms(t["planned_end_at"])), None)
    if current:
        return current, "current"
    upcoming = sorted([t for t in mine if ms(t["planned_start_at"]) > now], key=lambda t: ms(t["planned_start_at"]))
    if upcoming:
        return upcoming[0], "next"
    return None, None


def staff_view(state: RuntimeState) -> list[dict]:
    now = state.logical_ms()
    out = []
    for r in state.snapshot["roster"]:
        e = employee(state, r["employee_id"]) or {}
        mine = [t for t in state.tasks if r["employee_id"] in task_assignees(state, t) and t["status"] != "completed"]
        primary, timing = _staff_primary_task(mine, now)
        task_title = None
        if primary:
            task_title = primary["title"]
            if timing == "next":
                task_title = f"Next: {task_title}"
        out.append(
            {
                "employee_id": r["employee_id"],
                "display_name": e.get("display_name"),
                "role_label": role_label(e.get("role", "")),
                "zone_label": zone_label(state, r.get("zone_id")),
                "shift_start": r["planned_start"],
                "shift_end": r["planned_end"],
                "break_start": r.get("break_start"),
                "break_end": r.get("break_end"),
                "available_minutes": r.get("available_minutes"),
                "booked_minutes": sum(t.get("estimated_duration_minutes") or 0 for t in mine),
                "skills": [
                    {"code": k["skill_code"], "name": k["skill_name"], "proficiency": k["proficiency"], "cert_expires": k.get("cert_expires")}
                    for k in state.snapshot["skills"]
                    if k["employee_id"] == r["employee_id"]
                ],
                "current_task": task_title,
                "on_shift_now": on_shift_at(state, r["employee_id"], now),
                "called_out": r.get("status") == "called_out",
            }
        )
    return out


def timeline_view(state: RuntimeState, proposal_id: str | None, view: str) -> dict:
    sc = state.scenarios["scenarios"][0]
    window_start = ms(sc["event_at"]) - 90 * MIN
    window_end = ms(sc["event_at"]) + 150 * MIN
    inbound = next((s for s in state.situations if s["type"] == "inbound_delay"), None)
    a = situation_analysis(state, inbound["situation_id"]) if inbound else None
    published = bool(state.publications)
    at_risk: set[str] = {t["task_id"] for t in a.at_risk} if a and not published else set()
    open_blockers = {b["task_id"] for b in state.blockers if is_blocking(b)}

    # "After" view: where each task lands if the recommended option of the given proposal is applied.
    projected: dict[str, dict[str, Any]] | None = None
    if proposal_id and view == "after":
        pv = proposal_view(state, proposal_id)
        alt = next((x for x in (pv or {}).get("alternatives", []) if x["alternative_id"] == (pv or {}).get("recommended_alternative_id")), None)
        projected = {
            d["task_id"]: {
                "who": (d.get("person_after") or {}).get("employee_id"),
                "start": d.get("start_after"),
                "end": d.get("end_after"),
            }
            for d in (alt or {}).get("diffs", [])
        }
        if projected:
            at_risk.clear()
        else:
            projected = None

    def tone(t: dict[str, Any]) -> str:
        if t["task_id"] in open_blockers or t["task_id"] in at_risk:
            return "risk"
        if t["status"] == "completed":
            return "ok"
        if t["status"] == "in_progress":
            return "info"
        if t.get("change_note"):
            return "warn"
        return "neutral"

    lanes: list[dict[str, Any]] = []
    for r in state.snapshot["roster"]:
        if not (ms(r["planned_start"]) < window_end and ms(r["planned_end"]) > window_start):
            continue
        eid = r["employee_id"]
        e = employee(state, eid) or {}
        bars: list[dict[str, Any]] = []
        for t in state.tasks:
            if not t.get("planned_start_at") or not t.get("planned_end_at"):
                continue
            owners = task_assignees(state, t)
            proj = projected.get(t["task_id"]) if projected else None
            if proj:
                mine = proj["who"] == eid or (eid in owners and a is not None and t["task_id"] == a.dock["task_id"])
                if eid in owners and (proj["who"] != eid or proj["start"] != t["planned_start_at"]):
                    bars.append(
                        {"task_id": t["task_id"], "label": t["title"], "start": t["planned_start_at"], "end": t["planned_end_at"], "tone": "neutral", "ghost": True, "changed": False}
                    )
            else:
                mine = eid in owners
            if not mine:
                continue
            start = (proj or {}).get("start") or t["planned_start_at"]
            end = (proj or {}).get("end") or t["planned_end_at"]
            if ms(end) < window_start or ms(start) > window_end:
                continue
            changed = bool(proj) or bool(t.get("change_note"))
            bars.append({"task_id": t["task_id"], "label": t["title"], "start": start, "end": end, "tone": "warn" if (proj or t.get("change_note")) else tone(t), "ghost": False, "changed": changed})
        protected = (
            [{"start": a.dock["planned_start_at"], "end": a.dock["planned_end_at"], "label": "Protected unloading crew"}]
            if a and eid in a.crew and a.dock.get("planned_start_at") and a.dock.get("planned_end_at")
            else []
        )
        lanes.append(
            {
                "lane_id": eid,
                "label": e.get("display_name", eid),
                "sublabel": f"{role_label(e.get('role', ''))} · {zone_label(state, r.get('zone_id'))}",
                "bars": bars,
                "protected": protected,
                "breaks": [{"start": r["break_start"], "end": r["break_end"]}] if r.get("break_start") and r.get("break_end") else [],
            }
        )
    lanes.sort(key=lambda x: (-len(x["bars"]), x["label"]))
    pickup_due = next((t["original_due_at"] for t in state.tasks if t["bucket_id"] == sc["pickup_bucket"]), None)
    return {
        "window_start": iso(window_start),
        "window_end": iso(window_end),
        "lanes": lanes,
        "deadlines": [{"at": pickup_due, "label": "Pickups due"}] if pickup_due else [],
    }