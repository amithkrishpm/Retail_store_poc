"""Python port of frontend/src/mocks/engine.ts (golden-case engine)."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from backend.app.runtime import persist
from backend.app.runtime.format_util import fmt_money, fmt_time
from backend.app.runtime.state import RuntimeState

MIN = 60_000

Emit = Callable[[str, dict[str, Any] | None], None]


def ms(iso: str | None) -> int:
    if not iso:
        return 0
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def iso(t: int) -> str:
    return datetime.fromtimestamp(t / 1000, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def scenario_by_id(state: RuntimeState, sid: str) -> dict[str, Any] | None:
    return next((x for x in state.scenarios["scenarios"] if x["scenario_id"] == sid), None)


def employee(state: RuntimeState, eid: str) -> dict[str, Any] | None:
    return next((e for e in state.snapshot["employees"] if e["employee_id"] == eid), None)


def person(state: RuntimeState, eid: str | None) -> dict[str, Any] | None:
    if not eid:
        return None
    e = employee(state, eid)
    return {"employee_id": eid, "display_name": (e or {}).get("display_name", eid)}


def task(state: RuntimeState, tid: str) -> dict[str, Any] | None:
    return next((t for t in state.tasks if t["task_id"] == tid), None)


def task_assignees(state: RuntimeState, t: dict[str, Any]) -> list[str]:
    extra = [a["employee_id"] for a in state.snapshot["task_assignments"] if a["task_id"] == t["task_id"]]
    base = [t["assigned_to"]] if t.get("assigned_to") else []
    return list(dict.fromkeys([x for x in base + extra if x]))


def assignee_window(state: RuntimeState, t: dict[str, Any], eid: str) -> tuple[int, int]:
    """Planned window for one person on a task (assignment row wins over task header)."""
    row = next(
        (a for a in state.snapshot["task_assignments"] if a["task_id"] == t["task_id"] and a["employee_id"] == eid),
        None,
    )
    if row and row.get("planned_start_at") and row.get("planned_end_at"):
        return ms(row["planned_start_at"]), ms(row["planned_end_at"])
    return ms(t.get("planned_start_at")), ms(t.get("planned_end_at"))


def sync_assignment_window(state: RuntimeState, task_id: str, employee_id: str | None, start: str | None, end: str | None) -> None:
    if not employee_id or not start or not end:
        return
    for a in state.snapshot["task_assignments"]:
        if a["task_id"] == task_id and a["employee_id"] == employee_id:
            a["planned_start_at"] = start
            a["planned_end_at"] = end


def resolve_blocker(state: RuntimeState, b: dict[str, Any], actor: str, why: str) -> None:
    """Close a blocker and the situation it opened (and any proposal still waiting on it)."""
    b["status"] = "resolved"
    sit = next((x for x in state.situations if x["situation_id"] == b.get("situation_id")), None)
    if not sit:
        return
    if sit["status"] not in ("resolved", "dismissed"):
        sit["status"] = "resolved"
        sit["updated_at"] = state.logical_now()
        add_event(state, sit["situation_id"], "resolved", "Resolved", why, actor)
    for p in state.proposals:
        if p["situation_id"] == sit["situation_id"] and p["status"] == "proposed":
            p["status"] = "superseded"
            p["decision_reason"] = why


def on_task_completed(state: RuntimeState, t: dict[str, Any], actor: str) -> None:
    """Finishing a task finishes the problem it belonged to: its blockers close, and a monitored plan closes once every
    task it protected is done."""
    leads = [u["employee_id"] for u in state.snapshot["users"] if u["app_role"] == "lead"]
    for b in state.blockers:
        if b["task_id"] == t["task_id"] and b["status"] != "resolved":
            resolve_blocker(state, b, actor, "Task completed")
            for lead in leads:
                notify(state, lead, {"kind": "general", "title": "Blocker cleared", "body": f"{t['title']} was completed.", "task_id": t["task_id"], "situation_id": b.get("situation_id")})
    for sit in state.situations:
        if sit["status"] != "monitoring" or sit.get("type") not in ("inbound_delay", "staff_callout"):
            continue
        protected = (sit.get("data") or {}).get("frozen_at_risk") or []
        if protected and all((task(state, i) or {}).get("status") == "completed" for i in protected):
            sit["status"] = "resolved"
            sit["updated_at"] = state.logical_now()
            add_event(state, sit["situation_id"], "resolved", "Resolved", "Every at-risk pickup was picked on time", actor)
            for lead in leads:
                notify(state, lead, {"kind": "general", "title": "Late-truck problem solved", "body": "All at-risk pickups are done.", "task_id": None, "situation_id": sit["situation_id"]})


def describe_change(state: RuntimeState, c: dict[str, Any], viewer: str | None) -> str:
    """One plain sentence about a published change, written for `viewer` (who may be the old or the new owner)."""
    title = c.get("title") or c.get("task_id", "Task")
    window = f"{fmt_time(c.get('start'))}-{fmt_time(c.get('end'))}"
    old, new = c.get("from"), c.get("to")

    def nm(eid: str | None) -> str:
        return (employee(state, eid or "") or {}).get("display_name", eid or "someone")

    if old and new and old != new:
        if viewer == new:
            return f"{title} is now yours ({window}); it was {nm(old)}'s."
        if viewer == old:
            return f"{title} was handed to {nm(new)} ({window}). You no longer need to do it."
        return f"{title} moves from {nm(old)} to {nm(new)} ({window})."
    kind = c.get("kind")
    if kind == "moved_up":
        if c.get("start_before") and ms(c["start"]) > ms(c["start_before"]):
            return f"{title} now runs {window}."
        return f"{title}: do this one first ({window})."
    if kind == "deferred":
        return f"{title} moves to {window}."
    return f"{title} updated ({window})."


def change_involves(c: dict[str, Any], viewer: str) -> bool:
    return viewer in (c.get("from"), c.get("to"))


def move_assignment(
    state: RuntimeState, task_id: str, old: str | None, new: str | None, start: str | None, end: str | None, revision: int
) -> None:
    """Hand a task from `old` to `new` (or just retime it) so the assignment rows match the task header.

    Without this the previous owner stays listed as an assignee next to the new one. The database role cannot
    delete rows, so the old row is cancelled there and dropped from the in-memory snapshot.
    """
    rows = state.snapshot["task_assignments"]
    if old and new and old != new:
        for a in [a for a in rows if a["task_id"] == task_id and a["employee_id"] == old]:
            rows.remove(a)
        persist.queue_assignment({"task_id": task_id, "cancel": old})
    if not (new and start and end):
        return
    row = next((a for a in rows if a["task_id"] == task_id and a["employee_id"] == new), None)
    if row is None:
        row = {
            "task_assignment_id": f"TA-{task_id}-{new}"[:40],
            "task_id": task_id,
            "employee_id": new,
            "assignment_role": "primary",
            "planned_start_at": start,
            "planned_end_at": end,
            "assignment_state": "planned",
            "plan_revision": revision,
        }
        rows.append(row)
    else:
        row["planned_start_at"], row["planned_end_at"], row["plan_revision"] = start, end, revision
    persist.queue_assignment({"task_id": task_id, "upsert": dict(row)})


def roster_of(state: RuntimeState, eid: str) -> dict[str, Any] | None:
    return next((r for r in state.snapshot["roster"] if r["employee_id"] == eid), None)


def has_skill(state: RuntimeState, eid: str, code: str, minimum: int = 3, *, at_ms: int | None = None) -> bool:
    at_ms = at_ms if at_ms is not None else state.logical_ms()
    for k in state.snapshot["skills"]:
        if k["employee_id"] != eid or k["skill_code"] != code or k["proficiency"] < minimum:
            continue
        exp = k.get("cert_expires")
        if exp and ms(exp) < at_ms:
            return False
        return True
    return False


def on_shift_at(state: RuntimeState, eid: str, at: int) -> bool:
    r = roster_of(state, eid)
    if not r or r.get("status") == "called_out":
        return False
    return ms(r["planned_start"]) <= at < ms(r["planned_end"])


def overlaps(a0: int, a1: int, b0: int, b1: int) -> bool:
    return a0 < b1 and b0 < a1


def anchor_dock_to_late_arrival(state: RuntimeState, dock: dict[str, Any], arrived_at: str) -> None:
    """When the truck checks in late, the unload window moves to now — overlaps appear for crew on pickups."""
    duration = ms(dock["planned_end_at"]) - ms(dock["planned_start_at"])
    if duration <= 0:
        duration = 30 * MIN
    start = ms(arrived_at)
    end = start + duration
    dock["planned_start_at"] = iso(start)
    dock["planned_end_at"] = iso(end)
    dock["status"] = "in_progress"
    for eid in task_assignees(state, dock):
        sync_assignment_window(state, dock["task_id"], eid, dock["planned_start_at"], dock["planned_end_at"])
    persist.mark_task_dirty(dock["task_id"])


def is_dock_task(state: RuntimeState, sc: dict[str, Any], t: dict[str, Any] | None) -> bool:
    return bool(t and t["task_id"] == sc["trigger"]["task_id"])


def pickup_window_for_person(state: RuntimeState, pickup: dict[str, Any], eid: str) -> tuple[int, int]:
    return assignee_window(state, pickup, eid)


def employee_busy_during(state: RuntimeState, eid: str, window_start: int, window_end: int, *, ignore_task_id: str | None = None) -> bool:
    for t in state.tasks:
        if t["status"] == "completed" or t["task_id"] == ignore_task_id:
            continue
        if eid not in task_assignees(state, t):
            continue
        a0, a1 = assignee_window(state, t, eid)
        if a1 > a0 and overlaps(window_start, window_end, a0, a1):
            return True
    return False


def rule_name(state: RuntimeState, rid: str) -> str:
    return next((r["rule_name"] for r in state.snapshot["rules"] if r["rule_id"] == rid), rid)


def citation(state: RuntimeState, section_id: str, excerpt_chars: int = 160) -> dict[str, Any] | None:
    sec = next((x for x in state.snapshot["sop_sections"] if x["section_id"] == section_id), None)
    if not sec:
        return None
    doc = next((d for d in state.snapshot["sop_documents"] if d["version_id"] == sec["version_id"]), None)
    body = sec["body_text"]
    excerpt = body[:excerpt_chars].strip() + "…" if len(body) > excerpt_chars else body
    return {
        "section_id": sec["section_id"],
        "version_id": sec["version_id"],
        "sop_title": (doc or {}).get("title", sec["sop_id"]),
        "version_label": sec["version_id"].split("@", 1)[-1] if "@" in sec["version_id"] else "",
        "section_anchor": sec["section_anchor"],
        "section_title": sec["section_title"],
        "excerpt": excerpt,
    }


def feed_label(state: RuntimeState, source: str) -> str:
    return state.scenarios.get("feed_labels", {}).get(source, source)


def evidence_refs(state: RuntimeState) -> list[dict[str, Any]]:
    return [
        {
            "ref_id": f"EV-{h['source_system']}",
            "label": f"{feed_label(state, h['source_system'])} snapshot",
            "source_system": h["source_system"],
            "source_label": feed_label(state, h["source_system"]),
            "observed_at": h["last_observed_at"],
        }
        for h in state.heartbeats
    ]


def stale_feeds(state: RuntimeState) -> list[str]:
    now = state.logical_ms()
    if state.stale_feed:
        return [feed_label(state, state.stale_feed)]
    return [
        feed_label(state, h["source_system"])
        for h in state.heartbeats
        if now - ms(h["last_observed_at"]) > h["freshness_threshold_minutes"] * MIN
    ]


@dataclass
class Analysis:
    scenario: dict[str, Any]
    dock: dict[str, Any]
    crew: list[str]
    pickups: list[dict[str, Any]]
    at_risk: list[dict[str, Any]]
    conflict_task: dict[str, Any] | None
    conflict_person: str | None
    manager: str | None
    protected_helper: str | None
    exposure: float
    due_at: str
    late_minutes: int


def analyse(state: RuntimeState, sc: dict[str, Any]) -> Analysis | None:
    dock = task(state, sc["trigger"]["task_id"])
    if not dock:
        return None
    crew = task_assignees(state, dock)
    pickups = [t for t in state.tasks if t["bucket_id"] == sc["pickup_bucket"] and t["status"] != "completed"]
    at_risk: list[dict[str, Any]] = []
    seen_risk: set[str] = set()
    conflict_task = None
    dock_id = sc["trigger"]["task_id"]
    for p in pickups:
        for who in task_assignees(state, p):
            p0, p1 = assignee_window(state, p, who)
            if p1 <= p0:
                continue
            clashes = [
                o
                for o in state.tasks
                if o["task_id"] != p["task_id"]
                and o["bucket_id"] != sc["pickup_bucket"]
                and o["status"] != "completed"
                and who in task_assignees(state, o)
                and overlaps(p0, p1, *assignee_window(state, o, who))
            ]
            clash = next((o for o in clashes if o["task_id"] == dock_id), None) or (clashes[0] if clashes else None)
            if clash and p["task_id"] not in seen_risk:
                at_risk.append(p)
                seen_risk.add(p["task_id"])
                conflict_task = clash
    at = ms(sc["event_at"])
    manager = next(
        (
            e["employee_id"]
            for e in state.snapshot["employees"]
            if e["role"] == "store_manager"
            and on_shift_at(state, e["employee_id"], at)
            and has_skill(state, e["employee_id"], "PICKUP")
        ),
        None,
    )
    protected = next((c for c in crew if has_skill(state, c, "PICKUP")), None)
    exposure = sum(
        next((float(o["order_total"]) for o in state.snapshot["pickups"] if str(o["fulfillment_order_id"]) == p.get("source_reference_id")), 0)
        for p in at_risk
    )
    shipment = next((s for s in state.shipments if s["shipment_nbr"] == sc["trigger"]["shipment_id"]), None)
    late = round((at - ms(shipment["expected_receipt_date"])) / MIN) if shipment else 0
    return Analysis(
        scenario=sc,
        dock=dock,
        crew=crew,
        pickups=pickups,
        at_risk=at_risk,
        conflict_task=conflict_task,
        conflict_person=at_risk[0]["assigned_to"] if at_risk else None,
        manager=manager,
        protected_helper=protected,
        exposure=exposure,
        due_at=pickups[0]["due_at"] if pickups else sc["event_at"],
        late_minutes=late,
    )


def _diff(state: RuntimeState, t: dict, change: str, after: dict, reason: str, editable: bool = False) -> dict:
    return {
        "task_id": t["task_id"],
        "task_title": t["title"],
        "change": change,
        "person_before": person(state, t.get("assigned_to")),
        "person_after": person(state, after.get("who", t.get("assigned_to"))),
        "start_before": t["planned_start_at"],
        "start_after": after.get("start") and iso(after["start"]) or t["planned_start_at"],
        "end_before": t["planned_end_at"],
        "end_after": after.get("end") and iso(after["end"]) or t["planned_end_at"],
        "original_due_at": t["original_due_at"],
        "reason": reason,
        "editable": editable,
    }


def build_alternatives(state: RuntimeState, a: Analysis, constraints: list[str] | None = None) -> tuple[list[dict], str]:
    """Options come from the free-staff allocator (runtime/staffing.py): every person on the roster is checked against
    shift, break, qualification, the protected unloading crew and their existing tasks, and each option's on-time
    count is simulated rather than assumed."""
    from backend.app.runtime.staffing import generate_alternatives

    constraints = constraints or []
    total = len(a.pickups)
    due = fmt_time(a.due_at)
    alts: list[dict] = generate_alternatives(state, a, constraints)
    alts.append(
        {
            "alternative_id": "ALT-BASELINE",
            "kind": "baseline",
            "name": "If we do nothing",
            "summary": f"{len(a.at_risk)} pickups have no free picker before {due}.",
            "impact_chips": [{"label": f"{total - len(a.at_risk)} of {total} on time", "tone": "risk"}],
            "methods": ["rules"],
            "diffs": [],
            "impact": [],
            "reason_codes": [
                {
                    "code": "LATE_TRUCK_DOCK",
                    "text": (
                        f"{employee(state, a.conflict_person or '')['display_name'] if a.conflict_person else 'An associate'} "
                        f"is on the unloading crew through {fmt_time(a.dock['planned_end_at'])} while pickups are due."
                    ),
                }
            ],
            "on_time": {"met": total - len(a.at_risk), "total": total},
        }
    )
    recommended = next((x["alternative_id"] for x in alts if x["kind"] == "recommended"), "ALT-BASELINE")
    for x in alts:
        x.pop("_rank", None)
    order = {"recommended": 0, "baseline": 1, "feasible": 2, "infeasible": 3}
    alts.sort(key=lambda x: order.get(x["kind"], 9))
    return alts, recommended


def solvability_checks(state: RuntimeState, a: Analysis | None) -> dict:
    stale = stale_feeds(state)
    checks = [
        {"code": "facts", "label": "Required facts present", "passed": bool(a), "reason": "ok" if a else "missing"},
        {"code": "fresh", "label": "Sources fresh", "passed": not stale, "reason": "ok" if not stale else ", ".join(stale)},
        {"code": "policies", "label": "Policies loaded", "passed": bool(state.snapshot["rules"]), "reason": "ok"},
    ]
    passed = sum(1 for c in checks if c["passed"])
    return {
        "passed": passed == len(checks),
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": checks,
    }


def validate_proposal(state: RuntimeState, situation_id: str, alt: dict, mods: list[dict]) -> list[dict]:
    sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
    if sit and sit.get("type") == "task_blocker":
        from backend.app.runtime.replan import load_blocker_analysis, validate_blocker_mods

        ba = load_blocker_analysis(state, situation_id)
        if ba:
            return validate_blocker_mods(state, ba, alt, mods)
        return []
    if sit and sit.get("type") == "staff_callout":
        from backend.app.runtime.callout import validate_callout_mods

        return validate_callout_mods(state, alt, mods)
    a = situation_analysis(state, situation_id)
    if not a:
        return []
    return validate(state, a, alt, mods)


def validate(state: RuntimeState, a: Analysis, alt: dict, mods: list[dict]) -> list[dict]:
    issues: list[dict] = []
    for m in mods:
        row = next((d for d in alt["diffs"] if d["task_id"] == m["task_id"]), None)
        if not row:
            continue
        name = (employee(state, m["employee_id"]) or {}).get("display_name", m["employee_id"])
        start = ms(row["start_after"])
        if m["employee_id"] in a.crew:
            issues.append(
                {
                    "severity": "hard",
                    "rule_id": "RULE-001",
                    "message": f"Minimum unloading crew not met: {name} must stay at the dock.",
                    "task_id": m["task_id"],
                }
            )
        elif not has_skill(state, m["employee_id"], "PICKUP", at_ms=start):
            issues.append(
                {"severity": "hard", "rule_id": "RULE-005", "message": f"{name} is not qualified for pickups.", "task_id": m["task_id"]}
            )
        elif not on_shift_at(state, m["employee_id"], start):
            issues.append(
                {"severity": "hard", "rule_id": "ROSTER", "message": f"{name} is not on shift.", "task_id": m["task_id"]}
            )
    return issues


def add_event(state: RuntimeState, situation_id: str | None, kind: str, label: str, detail: str, actor: str = "System", at: str | None = None) -> None:
    state.events.append(
        {
            "event_id": state.next_id("EVT"),
            "situation_id": situation_id,
            "at": at or state.logical_now(),
            "kind": kind,
            "label": label,
            "detail": detail,
            "actor": actor,
        }
    )


def notify(state: RuntimeState, recipient: str, n: dict[str, Any]) -> None:
    state.notifications.append(
        {
            **n,
            "notification_id": state.next_id("NTF"),
            "recipient": recipient,
            "created_at": state.logical_now(),
            "read": False,
        }
    )
    persist.queue_notification({**n, "recipient": recipient, "created_at": state.logical_now()})


def situation_analysis(state: RuntimeState, situation_id: str) -> Analysis | None:
    sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
    if not sit:
        return None
    sc_id = (sit.get("data") or {}).get("scenario_id")
    sc = scenario_by_id(state, sc_id) if sc_id else None
    if not sc or sc.get("kind") == "staff_callout":
        return None
    a = analyse(state, sc)
    frozen = (sit.get("data") or {}).get("frozen_at_risk")
    if a and frozen is not None:
        a.at_risk = [p for p in a.pickups if p["task_id"] in frozen]
    return a


def create_proposal(state: RuntimeState, situation_id: str, constraints: list[str], supersedes: str | None) -> str:
    pid = state.next_id("PRP")
    prev = len([p for p in state.proposals if p["situation_id"] == situation_id])
    prop = {
        "proposal_id": pid,
        "situation_id": situation_id,
        "status": "proposed",
        "proposal_revision": prev + 1,
        "plan_revision": state.plan_revision,
        "snapshot_version": state.clock.snapshot_version,
        "created_at": state.logical_now(),
        "constraints": constraints,
        "supersedes_id": supersedes,
        "superseded_by_id": None,
        "decided_by": None,
        "decided_at": None,
        "decision_reason": None,
        "viewed": False,
        "explained": False,
    }
    state.proposals.append(prop)
    if supersedes:
        old = next((p for p in state.proposals if p["proposal_id"] == supersedes), None)
        if old:
            old["status"] = "superseded"
            old["superseded_by_id"] = pid
    sit = next(s for s in state.situations if s["situation_id"] == situation_id)
    sit.setdefault("proposal_ids", []).append(pid)
    if sit.get("type") == "task_blocker":
        from backend.app.runtime.replan import build_blocker_alternatives

        note = (sit.get("data") or {}).get("replan_note")
        alts, rec, assumptions, ba = build_blocker_alternatives(state, situation_id, constraints, note)
        od = ba.blocked["original_due_at"] if ba else sit.get("detected_at")
        solv = solvability_checks(state, None)
        if ba:
            solv["checks"][0] = {**solv["checks"][0], "passed": True, "reason": "blocker task loaded"}
            solv["passed"] = all(c["passed"] for c in solv["checks"])
            solv["checks_passed"] = sum(1 for c in solv["checks"] if c["passed"])
        prop["frozen"] = {
            "alternatives": alts,
            "recommended": rec,
            "solvability": solv,
            "original_deadline_at": od,
            "assumptions": assumptions,
        }
    elif sit.get("type") == "staff_callout":
        from backend.app.runtime.callout import build_callout_alternatives

        _alts, _rec, prop["frozen"] = build_callout_alternatives(state, sit, constraints)
    else:
        analysis = situation_analysis(state, situation_id)
        if analysis:
            alts, rec = build_alternatives(state, analysis, constraints)
            prop["frozen"] = {
                "alternatives": alts,
                "recommended": rec,
                "solvability": solvability_checks(state, analysis),
                "original_deadline_at": analysis.due_at,
            }
            if sit.get("type") == "inbound_delay":
                sit["title"] = f"Late truck puts {len(analysis.at_risk)} of {len(analysis.pickups)} pickups at risk"
    return pid


def detect(state: RuntimeState, sc: dict[str, Any], emit: Emit) -> None:
    if sc.get("kind") == "staff_callout":
        from backend.app.runtime.callout import detect_callout

        detect_callout(state, sc, emit)
        return
    if any((s.get("data") or {}).get("scenario_id") == sc["scenario_id"] for s in state.situations):
        return
    at = sc["event_at"]
    shipment = next((s for s in state.shipments if s["shipment_nbr"] == sc["trigger"]["shipment_id"]), None)
    if shipment:
        shipment.update(
            {"status": "arrived", "actual_arrival_date": at, "dock_door": sc["trigger"]["dock"], "processing_status": "running"}
        )
    dock = task(state, sc["trigger"]["task_id"])
    if dock:
        anchor_dock_to_late_arrival(state, dock, at)
    a = analyse(state, sc)
    if not a:
        return
    sid = state.next_id("SIT")
    state.situations.append(
        {
            "situation_id": sid,
            "type": "inbound_delay",
            "severity": "critical" if len(a.at_risk) >= 2 else "high",
            "status": "proposed",
            "title": f"Late truck puts {len(a.at_risk)} of {len(a.pickups)} pickups at risk",
            "summary": (
                f"Truck arrived {a.late_minutes} min late. Unloading runs until {fmt_time(a.dock['planned_end_at'])}; "
                f"{len(a.at_risk)} pickups due {fmt_time(a.due_at)} conflict with the protected dock crew."
            ),
            "detected_at": at,
            "updated_at": at,
            "proposal_ids": [],
            "data": {
                "scenario_id": sc["scenario_id"],
                "frozen_at_risk": [t["task_id"] for t in a.at_risk],
            },
        }
    )
    add_event(state, sid, "detected", "Situation detected", "Inbound delay", "Detector", at)
    pid = create_proposal(state, sid, [], None)
    add_event(state, sid, "proposed", "Proposal ready", "Recommended plan ready", "System", at)
    for u in state.snapshot["users"]:
        if u["app_role"] == "lead":
            notify(state, u["employee_id"], {"kind": "proposal_ready", "title": "A proposal is ready", "body": "Late truck.", "task_id": None, "situation_id": sid})
    state.flags["truck_checked_in"] = True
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


def apply_approval(
    state: RuntimeState,
    proposal_id: str,
    alt: dict,
    mods: list[dict],
    actor: str,
    request_id: str,
    emit: Emit,
) -> dict:
    prop = next(p for p in state.proposals if p["proposal_id"] == proposal_id)
    sit = next(s for s in state.situations if s["situation_id"] == prop["situation_id"])
    if sit.get("type") == "task_blocker":
        from backend.app.runtime.replan import apply_blocker_approval

        return apply_blocker_approval(state, proposal_id, alt, mods, actor, request_id, emit)
    return _execute_plan_approval(state, proposal_id, alt, mods, actor, request_id, emit)


def _execute_plan_approval(
    state: RuntimeState,
    proposal_id: str,
    alt: dict,
    mods: list[dict],
    actor: str,
    request_id: str,
    emit: Emit,
) -> dict:
    prop = next(p for p in state.proposals if p["proposal_id"] == proposal_id)
    sit = next(s for s in state.situations if s["situation_id"] == prop["situation_id"])
    analysis = situation_analysis(state, sit["situation_id"])
    if analysis:
        sit["data"] = {**sit.get("data", {}), "frozen_at_risk": [t["task_id"] for t in analysis.at_risk]}
    now = state.logical_now()
    revision = state.plan_revision + 1
    recipients: set[str] = set()
    changes: list[dict] = []
    modified = bool(mods)
    for d in alt["diffs"]:
        t = task(state, d["task_id"])
        if not t:
            continue
        mod = next((m for m in mods if m["task_id"] == d["task_id"]), None)
        before = {"assigned_to": t.get("assigned_to"), "planned_start_at": t["planned_start_at"], "planned_end_at": t["planned_end_at"]}
        new_who = (mod or {}).get("employee_id") or (d.get("person_after") or {}).get("employee_id") or t.get("assigned_to")
        if t.get("assigned_to"):
            recipients.add(t["assigned_to"])
        if new_who:
            recipients.add(new_who)
        t["assigned_to"] = new_who
        t["planned_start_at"] = d.get("start_after") or t["planned_start_at"]
        t["planned_end_at"] = d.get("end_after") or t["planned_end_at"]
        move_assignment(state, t["task_id"], before["assigned_to"], new_who, t["planned_start_at"], t["planned_end_at"], revision)
        t["plan_revision"] = revision
        change = {
            "task_id": t["task_id"],
            "title": t["title"],
            "kind": d["change"],
            "from": before["assigned_to"],
            "to": new_who,
            "start": t["planned_start_at"],
            "end": t["planned_end_at"],
            "start_before": before["planned_start_at"],
            "why": "It can wait and will still be done before its deadline." if d["change"] == "deferred" else d["reason"],
        }
        what = describe_change(state, change, new_who)
        change["what"] = what
        t["change_note"] = {"revision": revision, "what": what, "why": change["why"]}
        changes.append(change)
        persist.mark_task_dirty(t["task_id"])
        persist.queue_audit(
            {
                "actor": actor,
                "action": "reprioritize_task",
                "entity": "task",
                "entity_id": t["task_id"],
                "request_id": request_id,
                "before": before,
                "after": copy.deepcopy({**before, **t}),
                "at": now,
            }
        )
    for r in recipients:
        mine = [c for c in changes if change_involves(c, r) or r in task_assignees(state, task(state, c["task_id"]) or {})]
        notify(
            state,
            r,
            {
                "kind": "plan_change",
                "title": "Your plan changed",
                "body": " ".join(describe_change(state, c, r) for c in mine) or "Plan changed",
                "task_id": mine[0]["task_id"] if mine else None,
                "situation_id": sit["situation_id"],
            },
        )
    state.plan_revision = revision
    state.publications.append(
        {
            "revision": revision,
            "published_at": now,
            "proposal_id": proposal_id,
            "associates_notified": len(recipients),
            "changes": changes,
            "recipients": list(recipients),
        }
    )
    prop.update({"status": "executed", "decided_by": actor, "decided_at": now})
    # Record what was really published (the chosen option, with any manual changes) inside the frozen proposal,
    # so the review page and LumiX describe the plan that went out, not the one that was first suggested.
    for fa in (prop.get("frozen") or {}).get("alternatives", []):
        if fa["alternative_id"] == alt["alternative_id"]:
            fa["approved"] = True
            for d in fa["diffs"]:
                m = next((x for x in mods if x["task_id"] == d["task_id"]), None)
                if m:
                    d["person_after"] = person(state, m["employee_id"])
    add_event(state, sit["situation_id"], "approved" if not modified else "approved_modified", "Approved", f"By {(employee(state, actor) or {}).get('display_name', actor)}", actor)
    sit["status"] = "monitoring"
    sit["updated_at"] = now
    state.flags["approved"] = True
    state.flags["published"] = True
    from backend.app.runtime import persist_situations

    persist_situations.upsert_situation(state.snapshot["store"]["store_id"], sit)
    persist_situations.upsert_proposal(state.snapshot["store"]["store_id"], prop, sit)
    persist.flush(state)
    emit("plan_published", {"revision": revision, "proposal_id": proposal_id, "situation_id": sit["situation_id"]})
    emit("situation_updated", {"situation_id": sit["situation_id"]})
    return {
        "publication_id": f"PUB-{revision}",
        "revision": revision,
        "associates_notified": len(recipients),
        "tasks_moved": len(changes),
        "tasks_deferred": len([d for d in alt["diffs"] if d["change"] == "deferred"]),
    }


def is_open_status(status: str) -> bool:
    return status not in ("resolved", "rejected", "dismissed")


def tick_inbound(state: RuntimeState) -> None:
    now = state.logical_ms()
    for sit in state.situations:
        if sit["type"] != "inbound_delay" or sit["status"] != "monitoring":
            continue
        a = situation_analysis(state, sit["situation_id"])
        if a and now >= ms(a.due_at):
            sit["status"] = "resolved"
            sit["updated_at"] = a.due_at
            add_event(state, sit["situation_id"], "resolved", "Resolved", "Pickups completed", "Monitor", a.due_at)