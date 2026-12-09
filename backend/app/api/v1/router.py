"""Mount /api/v1 routes matching frontend/src/mocks/handlers.ts."""

from __future__ import annotations

import json
import logging
import re
import secrets
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from backend.app.runtime.format_util import fmt_time
from backend.app.auth.session import lookup_session, require_csrf, require_user
from backend.app.clock import ClockState
from backend.app.config import get_settings
from backend.app.database import get_conn
from backend.app.errors import AppError
from backend.app.lumix.chat import compose as lumix_compose
from backend.app.lumix.chat import gather as lumix_gather
from backend.app.lumix.chat import plan_briefing, plan_chat
from backend.app.lumix.log import log_interaction
from backend.app.lumix.service import lumix_service
from backend.app.runtime import engine, pickups as pickup_view, store
from backend.app.runtime import persist
from backend.app.runtime.state import REPO_ROOT
from backend.app.runtime.engine import (
    add_event,
    apply_approval,
    create_proposal,
    detect,
    notify,
    scenario_by_id,
    situation_analysis,
    stale_feeds,
    task,
    task_assignees,
    tick_inbound,
    validate,
    validate_proposal as engine_validate_proposal,
)
from backend.app.runtime.views import (
    blocker_view,
    dashboard_summary,
    feed_view,
    freshness_view,
    plan_banner,
    proposal_view,
    situation_view,
    staff_view,
    task_view,
    timeline_view,
)

router = APIRouter(prefix="/api/v1")
_log = logging.getLogger(__name__)


def _rid(request: Request) -> str:
    return getattr(request.state, "request_id", secrets.token_hex(4))


def _ok(body: Any, request: Request, status: int = 200) -> JSONResponse:
    headers: dict[str, str] = {"X-Request-ID": _rid(request)}
    if isinstance(body, dict):
        meta = body.get("meta")
        if isinstance(meta, dict) and meta.get("composer"):
            composer = str(meta["composer"])
            headers["X-LumiX-Composer"] = composer
            headers["X-LumiX-Answer"] = "model" if composer == "llm" else "fallback"
            planner = meta.get("planner")
            if isinstance(planner, dict) and planner.get("source"):
                headers["X-LumiX-Planner"] = str(planner["source"])
    return JSONResponse(body, status_code=status, headers=headers)


def _employee_id(request: Request) -> str | None:
    row = lookup_session(request)
    return row["employee_id"] if row else None


def _role_of(state, emp: str) -> str:
    u = next((x for x in state.snapshot["users"] if x["employee_id"] == emp), None)
    return (u or {}).get("app_role", "associate")


def _require_lead(request: Request, state) -> str:
    emp = _employee_id(request)
    if not emp or _role_of(state, emp) != "lead":
        raise AppError(403, "FORBIDDEN_ROLE", "Only the store manager can do this.")
    return emp


def _idem(state, request: Request, maker):
    key = request.headers.get("Idempotency-Key")
    if key and key in state.idempotency:
        return json.loads(state.idempotency[key])
    out = maker()
    if key:
        state.idempotency[key] = json.dumps(out) if out is not None else "null"
    return out


@router.get("/clock")
def get_clock(request: Request):
    settings = get_settings()

    def fn(s, _e):
        from backend.app.runtime.heartbeats import touch_heartbeats

        touch_heartbeats(s)
        persist.persist_clock(s)
        return s.clock.to_api(timezone_label=s.snapshot["store"]["timezone"], demo_mode=settings.demo_mode)

    return _ok(store.transact(fn), request)


@router.get("/freshness")
def get_freshness(request: Request):
    def fn(s, _e):
        return freshness_view(s)

    return _ok(store.transact(fn), request)


@router.get("/dashboard/summary")
def dashboard(request: Request):
    def fn(s, _e):
        return dashboard_summary(s)

    return _ok(store.transact(fn), request)


@router.get("/events/feed")
def feed(request: Request):
    return _ok(feed_view(store.load()), request)


@router.get("/timeline")
def timeline(request: Request, proposal_id: str | None = None, view: str = "current"):
    return _ok(timeline_view(store.load(), proposal_id, view), request)


# situations
@router.get("/situations")
def list_situations(request: Request):
    emp = _employee_id(request)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")

    def fn(s, _e):
        tick_inbound(s)
        items = sorted(
            [situation_view(s, x) for x in s.situations],
            key=lambda a: (-a["impact_rank"], -engine.ms(a["updated_at"])),
        )
        return items

    return _ok(store.transact(fn), request)


@router.get("/situations/{situation_id}")
def get_situation(situation_id: str, request: Request):
    s = store.load()
    sit = next((x for x in s.situations if x["situation_id"] == situation_id), None)
    if not sit:
        raise AppError(404, "NOT_FOUND", "Situation not found.")
    return _ok(situation_view(s, sit), request)


@router.get("/situations/{situation_id}/events")
def situation_events(situation_id: str, request: Request):
    s = store.load()
    ev = sorted([e for e in s.events if e["situation_id"] == situation_id], key=lambda e: engine.ms(e["at"]))
    return _ok(ev, request)


@router.post("/situations/{situation_id}/{action}")
def situation_action(situation_id: str, action: str, request: Request, body: dict | None = None):
    require_csrf(request)
    body = body or {}
    if action == "explain":
        def fn(s, _e):
            emp = _employee_id(request) or "EMP-04-001"
            out = lumix_service.explain_situation(s, situation_id, app_role=_role_of(s, emp))
            log_interaction(
                store_id=s.snapshot["store"]["store_id"],
                asked_by=emp,
                role=_role_of(s, emp),
                intent="explain_situation",
                question=f"Explain situation {situation_id}",
                context_task_id=None,
                situation_id=situation_id,
                proposal_id=None,
                response=out,
            )
            return out

        return _ok(store.transact(fn), request)

    def fn(s, emit):
        emp = _require_lead(request, s)
        sit = next((x for x in s.situations if x["situation_id"] == situation_id), None)
        if not sit:
            raise AppError(404, "NOT_FOUND", "Situation not found.")
        if action == "dismiss":
            if not body.get("reason"):
                raise AppError(422, "VALIDATION_FAILED", "A reason is required.")
            sit["status"] = "dismissed"
            sit["dismiss_reason"] = body["reason"]
            add_event(s, sit["situation_id"], "dismissed", "Dismissed", body["reason"], emp)
        elif action == "reopen":
            sit["status"] = "analysing"
            add_event(s, sit["situation_id"], "reopened", "Reopened", "Reopened by the lead", emp)
        sit["updated_at"] = s.logical_now()
        emit("situation_updated", {"situation_id": sit["situation_id"]})
        return situation_view(s, sit)

    return _ok(store.transact(fn), request)


# proposals
@router.get("/proposals")
def list_proposals(request: Request):
    s = store.load()
    out = [proposal_view(s, p["proposal_id"]) for p in s.proposals if p["status"] == "proposed"]
    return _ok([x for x in out if x], request)


@router.get("/proposals/{proposal_id}")
def get_proposal(proposal_id: str, request: Request):
    def fn(s, _e):
        _require_lead(request, s)
        p = next((x for x in s.proposals if x["proposal_id"] == proposal_id), None)
        if not p:
            raise AppError(404, "NOT_FOUND", "Proposal not found.")
        p["viewed"] = True
        s.flags["proposal_viewed"] = True
        pv = proposal_view(s, proposal_id)
        if not pv:
            raise AppError(404, "NOT_FOUND", "Proposal not found.")
        return pv

    return _ok(store.transact(fn), request)


@router.post("/proposals/{proposal_id}/validate")
def validate_proposal(proposal_id: str, request: Request, body: dict):
    s = store.load()
    pv = proposal_view(s, proposal_id)
    if not pv:
        raise AppError(404, "NOT_FOUND", "Proposal not found.")
    alt = next((x for x in pv["alternatives"] if x["alternative_id"] == body.get("alternative_id")), None)
    if not alt:
        raise AppError(404, "NOT_FOUND", "Proposal not found.")
    issues = engine_validate_proposal(s, pv["situation_id"], alt, body.get("modifications") or [])
    return _ok({"feasible": not any(i["severity"] == "hard" for i in issues), "issues": issues}, request)


@router.post("/proposals/{proposal_id}/approve")
def approve_proposal(proposal_id: str, request: Request, body: dict):
    require_csrf(request)

    def fn(s, emit):
        emp = _require_lead(request, s)
        key = request.headers.get("Idempotency-Key")
        if key and key in s.idempotency:
            return json.loads(s.idempotency[key])
        p = next((x for x in s.proposals if x["proposal_id"] == proposal_id), None)
        if not p:
            raise AppError(404, "NOT_FOUND", "Proposal not found.")
        if p["status"] != "proposed":
            raise AppError(409, "PROPOSAL_NOT_ACTIVE", "This proposal has already been decided.")
        if body.get("expected_revision") != s.plan_revision or body.get("expected_snapshot_version") != s.clock.snapshot_version:
            p["status"] = "stale"
            new_id = create_proposal(s, p["situation_id"], p.get("constraints") or [], p["proposal_id"])
            p["status"] = "superseded"
            emit("proposal_ready", {"proposal_id": new_id})
            raise AppError(
                409,
                "STALE_PROPOSAL",
                "This plan changed while you were reviewing.",
                extra={"refreshed_proposal_id": new_id, "changes": ["Plan revision moved on."]},
            )
        stale = stale_feeds(s)
        if stale:
            raise AppError(422, "EVIDENCE_INCOMPLETE", f"{', '.join(stale)} data is stale.", extra={"stale_feeds": stale})
        pv = proposal_view(s, proposal_id)
        alt = next((x for x in pv["alternatives"] if x["alternative_id"] == body.get("alternative_id")), None)
        if not alt or alt["kind"] in ("infeasible", "baseline"):
            raise AppError(422, "VALIDATION_FAILED", "Choose a feasible plan.")
        role_need = alt.get("requires_role")
        if role_need == "store_manager":
            roster_role = next((e.get("role") for e in s.snapshot["employees"] if e["employee_id"] == emp), "")
            if roster_role != "store_manager":
                raise AppError(403, "ROLE_REQUIRED", "This option needs store manager approval.")
        mods = body.get("modifications") or []
        if mods:
            issues = engine_validate_proposal(s, p["situation_id"], alt, mods)
            if any(i["severity"] == "hard" for i in issues) or (issues and not body.get("accept_at_risk")) or (issues and not body.get("reason")):
                raise AppError(422, "MODIFIED_PROPOSAL_INFEASIBLE", "Your changes break a rule.", extra={"issues": issues})
        res = apply_approval(s, proposal_id, alt, mods, emp, _rid(request), emit)
        if key:
            s.idempotency[key] = json.dumps(res)
        return res

    return _ok(store.transact(fn), request)


@router.post("/proposals/{proposal_id}/reject", status_code=204)
def reject_proposal(proposal_id: str, request: Request, body: dict):
    require_csrf(request)

    def fn(s, emit):
        emp = _require_lead(request, s)
        if not body.get("reason"):
            raise AppError(422, "VALIDATION_FAILED", "A reason is required.")

        def maker():
            p = next((x for x in s.proposals if x["proposal_id"] == proposal_id), None)
            if not p:
                raise AppError(404, "NOT_FOUND", "Proposal not found.")
            if p["status"] != "proposed":
                raise AppError(409, "PROPOSAL_NOT_ACTIVE", "This proposal has already been decided.")
            p["status"] = "rejected"
            p["decided_by"] = emp
            p["decided_at"] = s.logical_now()
            p["decision_reason"] = body["reason"]
            sit = next(x for x in s.situations if x["situation_id"] == p["situation_id"])
            sit["status"] = "rejected"
            sit["updated_at"] = s.logical_now()
            add_event(s, sit["situation_id"], "rejected", "Proposal rejected", body["reason"], emp)
            emit("situation_updated", {"situation_id": sit["situation_id"]})
            return None

        return _idem(s, request, maker)

    store.transact(fn)
    return Response(status_code=204)


@router.post("/proposals/{proposal_id}/request-alternative")
def request_alt(proposal_id: str, request: Request, body: dict):
    require_csrf(request)

    def fn(s, emit):
        emp = _require_lead(request, s)
        p = next((x for x in s.proposals if x["proposal_id"] == proposal_id), None)
        if not p:
            raise AppError(404, "NOT_FOUND", "Proposal not found.")
        if p["status"] != "proposed":
            raise AppError(409, "PROPOSAL_NOT_ACTIVE", "This proposal has already been decided.")
        sit = next(x for x in s.situations if x["situation_id"] == p["situation_id"])
        new_id = create_proposal(s, sit["situation_id"], body.get("constraints") or [], p["proposal_id"])
        sit["status"] = "proposed"
        sit["updated_at"] = s.logical_now()
        emit("proposal_ready", {"proposal_id": new_id, "situation_id": sit["situation_id"]})
        return {"proposal_id": new_id}

    return _ok(store.transact(fn), request)


@router.post("/proposals/{proposal_id}/explain")
def explain_proposal(proposal_id: str, request: Request):
    def fn(s, _e):
        emp = _employee_id(request) or "EMP-04-001"
        p = next((x for x in s.proposals if x["proposal_id"] == proposal_id), None)
        if p:
            p["explained"] = True
        s.flags["explained"] = True
        out = lumix_service.explain_proposal(s, proposal_id, app_role=_role_of(s, emp))
        log_interaction(
            store_id=s.snapshot["store"]["store_id"],
            asked_by=emp,
            role=_role_of(s, emp),
            intent="explain_proposal",
            question=f"Explain proposal {proposal_id}",
            context_task_id=None,
            situation_id=p["situation_id"] if p else None,
            proposal_id=proposal_id,
            response=out,
        )
        return out

    return _ok(store.transact(fn), request)


# tasks
@router.get("/tasks/plan-change")
def plan_change(request: Request):
    def fn(s, _e):
        emp = _employee_id(request)
        if not emp:
            raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
        b = plan_banner(s, emp)
        if b and _role_of(s, emp) == "associate":
            s.flags["associate_saw_banner"] = True
        return b

    return _ok(store.transact(fn), request)


@router.post("/tasks/plan-change/ack", status_code=204)
def ack_plan(request: Request, body: dict):
    require_csrf(request)

    def fn(s, _e):
        emp = _employee_id(request)
        if not emp:
            raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
        s.plan_acks[emp] = body.get("revision")
        s.flags["associate_ack"] = True
        for t in s.tasks:
            if emp in task_assignees(s, t):
                t.setdefault("acknowledged_by", [])
                if emp not in t["acknowledged_by"]:
                    t["acknowledged_by"].append(emp)
        add_event(s, None, "ack", "Plan change acknowledged", f"Revision {body.get('revision')}", emp)

    store.transact(fn)
    return Response(status_code=204)


@router.get("/tasks")
def list_tasks(request: Request):
    s = store.load()
    emp = _employee_id(request)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    lead = _role_of(s, emp) == "lead"
    items = [
        task_view(s, t, emp)
        for t in sorted(
            [t for t in s.tasks if (lead or (emp in task_assignees(s, t) and t["status"] != "completed"))],
            key=lambda t: (engine.ms(t["planned_start_at"]), t["priority"]),
        )
    ]
    return _ok(items, request)


@router.get("/tasks/{task_id}")
def get_task(task_id: str, request: Request):
    s = store.load()
    emp = _employee_id(request)
    t = task(s, task_id)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    if not t:
        raise AppError(404, "NOT_FOUND", "Task not found.")
    if _role_of(s, emp) != "lead" and emp not in task_assignees(s, t):
        raise AppError(403, "FORBIDDEN_TASK", "This task is not assigned to you.")
    return _ok(task_view(s, t, emp), request)


_LIVE_HELP = re.compile(
    r"\b(chang\w*|why did|what('s| is) next|next task|helping|due|deadline|when (is|are|will|do)|break|plan|late|truck|moved|handed|priority|urgent|status|swap\w*|my tasks?)\b",
    re.I,
)
_HELP_REFUSE = re.compile(r"\b(approve|publish|cancel (the )?order|refund|write ?off|change the plan|override)\b", re.I)


@router.post("/tasks/{task_id}/help")
def task_help(task_id: str, request: Request, body: dict):
    emp = _employee_id(request)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    question = body.get("question") or ""
    preview = store.load()
    role = _role_of(preview, emp)
    if role == "associate" and _LIVE_HELP.search(question) and not _HELP_REFUSE.search(question):
        # "Why did this change / what is next / when is it due": answered from the live plan, not the SOP library.
        out = _run_lumix(
            plan=lambda: plan_chat(question, anchor={"kind": "task", "id": task_id}, app_role=role, employee_id=emp),
            emp=emp,
            intent="task_help",
            question=question,
            anchor=None,
        )
        store.transact(lambda s, _e: s.flags.__setitem__("associate_help", True))
        return _ok(out, request)
    out = lumix_service.task_help(preview, task_id, question, app_role=role)

    def fn(s, _e):
        if _role_of(s, emp) == "associate":
            s.flags["associate_help"] = True
        log_interaction(
            store_id=s.snapshot["store"]["store_id"],
            asked_by=emp,
            role=_role_of(s, emp),
            intent="task_help",
            question=question or f"Help for task {task_id}",
            context_task_id=task_id,
            situation_id=None,
            proposal_id=None,
            response=out,
        )
        return out

    return _ok(store.transact(fn), request)


@router.post("/tasks/{task_id}/blockers")
def report_blocker(task_id: str, request: Request, body: dict):
    require_csrf(request)

    def fn(s, emit):
        emp = _employee_id(request)
        t = task(s, task_id)
        if not emp:
            raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
        if not t:
            raise AppError(404, "NOT_FOUND", "Task not found.")
        if emp not in task_assignees(s, t):
            raise AppError(403, "FORBIDDEN_TASK", "This task is not assigned to you.")
        if not body.get("reason_code"):
            raise AppError(422, "VALIDATION_FAILED", "Choose what is blocking you.")
        if any(b["task_id"] == task_id and b["status"] != "resolved" for b in s.blockers):
            raise AppError(409, "BLOCKER_ALREADY_OPEN", "A blocker is already open on this task. Your lead is working on it.")

        def maker():
            reason = next((r for r in s.scenarios.get("blocker_reasons", []) if r["code"] == body["reason_code"]), None)
            name = (engine.employee(s, emp) or {}).get("display_name", emp)
            sid = s.next_id("SIT")
            bid = s.next_id("BLK")
            s.situations.append(
                {
                    "situation_id": sid,
                    "type": "task_blocker",
                    "severity": "high",
                    "status": "analysing",
                    "title": f"{(reason or {}).get('label', 'Blocker')}: {t['title']}",
                    "summary": f"{name} reported a blocker on {t['title']}.",
                    "detected_at": s.logical_now(),
                    "updated_at": s.logical_now(),
                    "proposal_ids": [],
                    "data": {"task_id": task_id, "reason_label": (reason or {}).get("label"), "reporter": name},
                }
            )
            t["status"] = "blocked"
            persist.mark_task_dirty(task_id)
            s.blockers.append(
                {
                    "blocker_id": bid,
                    "task_id": task_id,
                    "reported_by": emp,
                    "reason_code": body["reason_code"],
                    "note": body.get("note") or "",
                    "reported_at": s.logical_now(),
                    "status": "open",
                    "situation_id": sid,
                }
            )
            add_event(s, sid, "detected", "Blocker reported", name, name)
            if body["reason_code"] == "safety":
                sit_row = s.situations[-1]
                sit_row["severity"] = "critical"
                sit_row["status"] = "proposed"
                pid = create_proposal(s, sid, [], None)
                add_event(s, sid, "proposed", "Safety plan ready", "Immediate safety steps proposed", "System")
                emit("proposal_ready", {"situation_id": sid, "proposal_id": pid})
            for u in s.snapshot["users"]:
                if u["app_role"] == "lead":
                    notify(s, u["employee_id"], {"kind": "blocker", "title": "Blocker reported", "body": name, "task_id": task_id, "situation_id": sid})
            s.flags["blocker_reported"] = True
            emit("blocker_raised", {"blocker_id": bid, "situation_id": sid})
            return blocker_view(s, s.blockers[-1])

        return _idem(s, request, maker)

    return _ok(store.transact(fn), request)


@router.post("/tasks/{task_id}/{action}")
def task_action(task_id: str, action: str, request: Request):
    require_csrf(request)

    def fn(s, emit):
        emp = _employee_id(request)
        t = task(s, task_id)
        if not emp or not t:
            raise AppError(404, "NOT_FOUND", "Task not found.")
        if _role_of(s, emp) != "lead" and emp not in task_assignees(s, t):
            raise AppError(403, "FORBIDDEN_TASK", "This task is not assigned to you.")
        if action == "complete":
            t["status"] = "completed"
            t["remaining_duration_minutes"] = 0
            t["percent_complete"] = 100
            t["actual_completed_at"] = s.logical_now()
            t["completed_by"] = emp
            persist.mark_task_dirty(task_id)
            add_event(s, None, "task", "Task completed", t["title"], emp)
            engine.on_task_completed(s, t, emp)
        elif action == "ack":
            t.setdefault("acknowledged_by", [])
            if emp not in t["acknowledged_by"]:
                t["acknowledged_by"].append(emp)
        emit("situation_updated", {})
        return task_view(s, t, emp)

    return _ok(store.transact(fn), request)


# blockers
@router.get("/blockers/reasons")
def blocker_reasons(request: Request):
    return _ok(store.load().scenarios.get("blocker_reasons", []), request)


@router.get("/blockers")
def list_blockers(request: Request):
    s = store.load()
    return _ok([blocker_view(s, b) for b in reversed(s.blockers)], request)


@router.post("/blockers/{blocker_id}/{action}")
def blocker_action(blocker_id: str, action: str, request: Request, body: dict | None = None):
    require_csrf(request)
    body = body or {}

    def fn(s, emit):
        emp = _require_lead(request, s)
        b = next((x for x in s.blockers if x["blocker_id"] == blocker_id), None)
        if not b:
            raise AppError(404, "NOT_FOUND", "Blocker not found.")
        sit = next((x for x in s.situations if x["situation_id"] == b.get("situation_id")), None)
        if action == "ack":
            b["status"] = "acknowledged"
            s.flags["blocker_seen"] = True
        elif action == "replan" and sit:
            note = (body or {}).get("note") or ""
            raw_constraints = (body or {}).get("constraints") or []
            known = {c["code"] for c in s.scenarios.get("constraint_options", [])}
            constraints = [c for c in raw_constraints if c in known]
            if "backroom_checked" in raw_constraints:
                constraints.append("backroom_checked")
            if "customer_unreachable" in raw_constraints:
                constraints.append("customer_unreachable")
            sit.setdefault("data", {})["replan_note"] = note
            b["status"] = "acknowledged"
            pid = create_proposal(s, sit["situation_id"], constraints, None)
            prev = next((p for p in s.proposals if p["proposal_id"] == pid), None)
            sit["status"] = "proposed"
            add_event(s, sit["situation_id"], "proposed", "Replan requested", note or "Plan options built", emp)
            s.flags["proposal_ready"] = True
            for u in s.snapshot["users"]:
                if u["app_role"] == "lead":
                    notify(
                        s,
                        u["employee_id"],
                        {"kind": "proposal_ready", "title": "Blocker plan ready", "body": b.get("task_id"), "task_id": b["task_id"], "situation_id": sit["situation_id"]},
                    )
            emit("proposal_ready", {"blocker_id": blocker_id, "situation_id": sit["situation_id"], "proposal_id": pid})
            out = blocker_view(s, b)
            out["proposal_id"] = pid
            return out
        elif action == "resolve":
            engine.resolve_blocker(s, b, emp, "Resolved by the lead")
            t = task(s, b["task_id"])
            if t and t.get("status") == "blocked":
                t["status"] = "not_started"
                persist.mark_task_dirty(b["task_id"])
        if sit:
            sit["updated_at"] = s.logical_now()
        emit("blocker_raised", {"blocker_id": blocker_id})
        return blocker_view(s, b)

    return _ok(store.transact(fn), request)


# notifications
@router.get("/notifications")
def notifications(request: Request):
    emp = _employee_id(request)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    s = store.load()
    return _ok(list(reversed([n for n in s.notifications if n["recipient"] == emp])), request)


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_notification(notification_id: str, request: Request):
    require_csrf(request)

    def fn(s, _e):
        n = next((x for x in s.notifications if x["notification_id"] == notification_id), None)
        if n:
            n["read"] = True

    store.transact(fn)
    return Response(status_code=204)


# reference views
@router.get("/staff")
def staff(request: Request):
    return _ok(staff_view(store.load()), request)


@router.get("/shipments")
def shipments(request: Request):
    s = store.load()
    return _ok(
        [
            {
                "shipment_id": x["shipment_nbr"],
                "vendor": x["vendor_name"],
                "carrier": x["carrier_code"],
                "status": x["status"],
                "expected_at": x["expected_receipt_date"],
                "arrived_at": x["actual_arrival_date"],
                "dock": x["dock_door"],
                "processing_status": x["processing_status"],
                "cases": x["total_cases"],
                "units": x["total_units"],
            }
            for x in s.shipments
        ],
        request,
    )


@router.get("/pickups")
def pickups(request: Request):
    s = store.load()
    inbound = next((x for x in s.situations if x["type"] == "inbound_delay"), None)
    analysis = None
    risk: set[str] = set()
    if inbound and not s.publications:
        analysis = situation_analysis(s, inbound["situation_id"])
        if analysis:
            risk = {t["source_reference_id"] for t in analysis.at_risk if t.get("source_reference_id")}
    conflict_name = None
    dock_end = None
    if analysis and analysis.conflict_person:
        emp = engine.employee(s, analysis.conflict_person)
        conflict_name = (emp or {}).get("display_name")
        dock_end = analysis.dock.get("planned_end_at")
    out = []
    for o in s.snapshot["pickups"]:
        t = pickup_view.pickup_task(s, o["order_name"], o["fulfillment_order_id"])
        fid = str(o["fulfillment_order_id"])
        at_risk = fid in risk
        meta = pickup_view.enrich_pickup_row(s, o, task=t)
        risk_reason = None
        if at_risk and conflict_name:
            risk_reason = (
                f"{meta['assignee_name'] or conflict_name} is on the protected unloading crew"
                + (f" through {fmt_time(dock_end)}" if dock_end else "")
                + "; this order may miss the promise time unless the plan is approved."
            )
        out.append(
            {
                "order_id": fid,
                "order_name": o["order_name"],
                "status": o["status"],
                "promise_at": o["fulfill_by"],
                "exposure": o["order_total"],
                "task_id": t["task_id"] if t else None,
                "at_risk": at_risk,
                "risk_reason": risk_reason,
                **meta,
            }
        )
    out.sort(key=lambda row: (0 if row["at_risk"] else 1, row["promise_at"], row["order_name"]))
    return _ok(out, request)


@router.get("/inventory")
def inventory(request: Request):
    s = store.load()
    return _ok(
        [
            {
                "sku": i["sku"],
                "title": i["title"],
                "department": i["department"],
                "zone_label": next((z["zone_name"] for z in s.snapshot["zones"] if z["zone_id"] == i["zone_id"]), i["zone_id"]),
                "on_hand": i["sellable_on_hand"],
                "reserved": i["active_reserved_sellable"],
                "available": i["available_to_promise"],
            }
            for i in s.snapshot["inventory"]
        ],
        request,
    )


@router.get("/rules")
def rules(request: Request):
    s = store.load()
    return _ok(
        [
            {
                "rule_id": r["rule_id"],
                "rule_name": r["rule_name"],
                "description": r["rule_description"],
                "rule_type": r["rule_type"],
                "hard": r["is_hard_constraint"],
                "policy_version": r["policy_version"],
            }
            for r in s.snapshot["rules"]
        ],
        request,
    )


@router.get("/rules/executions")
def rule_executions(request: Request):
    return _ok(list(reversed(store.load().rule_executions)), request)


@router.get("/audit")
def audit_log_view(request: Request):
    def fn(s, _e):
        s.flags["audit_viewed"] = True
        return [
            {**a, "actor": (engine.employee(s, a["actor"]) or {}).get("display_name", a["actor"])}
            for a in reversed(s.audit)
        ]

    return _ok(store.transact(fn), request)


@router.get("/executed")
def executed(request: Request):
    return _ok(list(reversed(store.load().executed)), request)


@router.get("/sops/{sop_id}/pdf")
def sop_pdf(sop_id: str, request: Request):
    require_user(request)
    s = store.load()
    doc = next((d for d in s.snapshot["sop_documents"] if d["sop_id"] == sop_id and d["document_status"] == "approved"), None)
    if not doc:
        raise AppError(404, "NOT_FOUND", "SOP not found.")
    path = REPO_ROOT / "source_fixtures" / "sop_pdfs" / f"{sop_id}.pdf"
    if not path.is_file():
        raise AppError(404, "NOT_FOUND", "PDF not generated. Run scripts/build_sop_pdfs.py.")
    return FileResponse(path, media_type="application/pdf", filename=f"{sop_id}.pdf")


@router.get("/sop")
def sop_list(request: Request):
    s = store.load()
    return _ok(
        [
            {
                "sop_id": d["sop_id"],
                "version_id": d["version_id"],
                "sop_title": d["title"],
                "version_label": d["version_id"].split("@", 1)[-1] if "@" in d["version_id"] else "",
                "process_area": d["process_area"],
                "sections": [
                    {"section_id": x["section_id"], "section_anchor": x["section_anchor"], "section_title": x["section_title"]}
                    for x in s.snapshot["sop_sections"]
                    if x["version_id"] == d["version_id"]
                ],
            }
            for d in s.snapshot["sop_documents"]
            if d["document_status"] == "approved"
        ],
        request,
    )


@router.get("/sop/{version}/sections/{section}")
def sop_section(version: str, section: str, request: Request):
    s = store.load()
    sec = next((x for x in s.snapshot["sop_sections"] if x["section_id"] == section and x["version_id"] == version), None)
    if not sec:
        raise AppError(404, "NOT_FOUND", "Section not found.")
    doc = next((d for d in s.snapshot["sop_documents"] if d["version_id"] == sec["version_id"]), None)
    return _ok(
        {
            "section_id": sec["section_id"],
            "version_id": sec["version_id"],
            "sop_title": (doc or {}).get("title", sec["sop_id"]),
            "version_label": sec["version_id"].split("@", 1)[-1] if "@" in sec["version_id"] else "",
            "section_anchor": sec["section_anchor"],
            "section_title": sec["section_title"],
            "excerpt": sec["body_text"],
            "body_text": sec["body_text"],
        },
        request,
    )


@router.post("/assistant/chat")
def assistant_chat(request: Request, body: dict):
    require_csrf(request)
    emp = _employee_id(request)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    s0 = store.load()
    role = _role_of(s0, emp)
    q = str(body.get("message") or "").strip()
    anchor = body.get("anchor") if isinstance(body.get("anchor"), dict) else None
    history = body.get("history") if isinstance(body.get("history"), list) else None
    out = _run_lumix(
        plan=lambda: plan_chat(q, history=history, anchor=anchor, app_role=role, employee_id=emp),
        emp=emp,
        intent="store_chat",
        question=q,
        anchor=anchor,
    )
    return _ok(out, request)


@router.get("/assistant/warmup")
def assistant_warmup(request: Request):
    """Cheap no-op that touches LumiX modules so first user-facing call is faster."""
    import threading

    def _probe() -> None:
        try:
            from backend.app.lumix.service import lumi_available

            lumi_available()
        except Exception:
            pass

    threading.Thread(target=_probe, daemon=True).start()
    return _ok({"ok": True}, request)


@router.get("/assistant/briefing")
def assistant_briefing(request: Request):
    emp = _employee_id(request)
    if not emp:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    if _role_of(store.load(), emp) != "lead":
        raise AppError(403, "FORBIDDEN_ROLE", "Briefing is for leads.")
    out = _run_lumix(plan=plan_briefing, emp=emp, intent="morning_briefing", question="morning briefing", anchor=None, log=False)
    return _ok(out, request)


def _log_lumix_path(*, intent: str, question: str, out: dict[str, Any]) -> None:
    from backend.app.config import get_settings
    from backend.app.lumix import bedrock

    settings = get_settings()
    meta = out.get("meta") if isinstance(out.get("meta"), dict) else {}
    composer = str(meta.get("composer") or ("degraded" if out.get("degraded") else "unknown"))
    if composer == "llm":
        answer = "MODEL"
    elif composer == "facts":
        answer = "FALLBACK"
    else:
        answer = composer.upper()
    planner = meta.get("planner") if isinstance(meta.get("planner"), dict) else {}
    tools = planner.get("tools") or []
    tool_str = ",".join(tools) if isinstance(tools, list) else str(tools)
    reasons: list[str] = []
    if settings.lumix_mode != "real":
        reasons.append("LUMIX_MODE!=real")
    if not bedrock.llm_available():
        reasons.append("bedrock_off")
    elif bedrock.last_invoke_error():
        reasons.append(bedrock.last_invoke_error()[:120])
    elif composer == "facts":
        reasons.append("model_draft_rejected_or_empty")
    why = f" ({'; '.join(reasons)})" if reasons and answer == "FALLBACK" else ""
    _log.info(
        "[LumiX] %s answer=%s%s | composer=%s | planner=%s | tools=[%s] | mode=%s",
        intent,
        answer,
        why,
        composer,
        planner.get("source", "?"),
        tool_str,
        settings.lumix_mode,
    )
    _log.info("[LumiX] question: %s", (question or "")[:240])


def _run_lumix(*, plan, emp: str, intent: str, question: str, anchor: dict | None, log: bool = True) -> dict:
    """plan (LLM, no lock) -> gather (inside the state lock, fast) -> compose (LLM, no lock) -> audit log."""
    try:
        planned = plan()
        gathered = store.transact(lambda s, _e: lumix_gather(s, planned))
        out = lumix_compose(gathered)
        _log_lumix_path(intent=intent, question=question, out=out)
    except Exception:
        _log.exception("LumiX chat failed")
        s = store.load()
        out = {
            "status": "degraded",
            "blocks": [{"kind": "paragraph", "text": "LumiX could not read store data right now. Try again in a moment."}],
            "citations": [],
            "evidence_refs": [],
            "trace_id": s.next_id("TRC"),
            "degraded": True,
            "answered_at": s.logical_now(),
            "clarification_question": None,
        }
    if log:
        try:
            s = store.load()
            log_interaction(
                store_id=s.snapshot["store"]["store_id"],
                asked_by=emp,
                role=_lumix_role(s, emp),
                intent=intent,
                question=question,
                context_task_id=None,
                situation_id=(anchor or {}).get("id") if (anchor or {}).get("kind") == "situation" else None,
                proposal_id=(anchor or {}).get("id") if (anchor or {}).get("kind") == "proposal" else None,
                response=out,
            )
        except Exception:
            _log.exception("LumiX interaction log failed")
    return out


def _lumix_role(state, emp: str) -> str:
    e = next((x for x in state.snapshot["employees"] if x["employee_id"] == emp), None)
    r = (e or {}).get("role", "associate")
    return r if r in ("store_manager", "shift_lead", "associate") else "associate"


@router.post("/assistant/feedback", status_code=204)
def assistant_feedback(request: Request):
    require_csrf(request)
    return Response(status_code=204)


# demo
def _presenter_steps(s):
    sc = s.scenarios["scenarios"][0]
    rows = [
        ("Setup", "Reset the scenario", s.flags.get("reset")),
        ("Setup", "Lead signs in", s.flags.get("lead_login")),
        ("Detect", "Situation detected and ranked", s.flags.get("situation_detected")),
        ("Decide", "Proposal ready with alternatives", s.flags.get("proposal_ready")),
        ("Decide", "Lead approves and publishes", s.flags.get("approved")),
    ]
    return [{"step": i + 1, "group": g, "label": label, "done": bool(done)} for i, (g, label, done) in enumerate(rows)]


@router.get("/demo/state")
def demo_state(request: Request):
    s = store.load()
    return _ok(
        {
            "scenarios": [
                {k: sc.get(k) for k in ("scenario_id", "name", "description", "calm_at", "event_at", "kind")}
                for sc in s.scenarios["scenarios"]
            ],
            "steps": _presenter_steps(s),
            "lumix_degraded": s.lumix_degraded,
            "stale_feed": s.stale_feed,
            "database_is_demo": True,
        },
        request,
    )


@router.post("/demo/{action}")
def demo_action(action: str, request: Request, body: dict | None = None):
    require_csrf(request)
    body = body or {}
    s0 = store.load()
    emp = _employee_id(request)
    user = next((u for u in s0.snapshot["users"] if u["employee_id"] == emp), None)
    if not emp or not user or not user.get("is_demo_admin"):
        raise AppError(403, "FORBIDDEN_ROLE", "Demo controls need a demo admin.")

    if action == "reset":
        from src.db import get_admin_conn
        from src.reset_demo import reset_demo_database

        settings = get_settings()
        try:
            with get_admin_conn(dbname=settings.pgdatabase) as conn:
                reset_demo_database(conn, settings.pgdatabase)
        except Exception as exc:
            msg = str(exc).lower()
            if "permission denied" in msg or "insufficientprivilege" in msg.replace(" ", ""):
                raise AppError(
                    503,
                    "DEMO_RESET_PRIVILEGE",
                    "Demo reset needs the database admin user (postgres). Set PGPASSWORD and PGADMIN_USER in the backend environment, or run: python -m src.reset_demo --confirm-demo",
                ) from exc
            raise
        flags = {"reset": True, "lead_login": s0.flags.get("lead_login", False), "associate_login": s0.flags.get("associate_login", False)}
        store.reset_state(flags)
        from backend.app.events import bus

        bus.publish("reset", {})
        return _ok({"ok": True}, request)

    def fn(s, emit):
        def set_clock(at: str, mode: str) -> None:
            from backend.app.runtime.heartbeats import touch_heartbeats

            s.clock.set_anchor(at, "running" if mode == "running" else "paused")
            touch_heartbeats(s)
            persist.persist_clock(s)

        if action == "replay":
            from backend.app.runtime.demo_baseline import clear_scenario_runtime, restore_calm_baseline

            until = body.get("until") or s.logical_now()
            set_clock(until, "running")
            for sc in s.scenarios["scenarios"]:
                if sc.get("kind"):  # extra stories (e.g. a call-out) only start when the presenter injects them
                    continue
                if engine.ms(until) < engine.ms(sc["event_at"]):
                    restore_calm_baseline(s)
                    persist.flush(s)
                    break
                clear_scenario_runtime(s, sc["scenario_id"])
                detect(s, sc, emit)
            emit("clock", {})
        elif action == "inject":
            sc = scenario_by_id(s, body.get("scenario_id") or "")
            if not sc:
                raise AppError(404, "NOT_FOUND", "Unknown scenario.")
            if s.logical_ms() < engine.ms(sc["event_at"]):
                set_clock(sc["event_at"], "running")
            detect(s, sc, emit)
            emit("clock", {})
        elif action == "clock":
            set_clock(s.logical_now(), body.get("mode") or "paused")
            emit("clock", {})
        elif action == "lumix":
            s.lumix_degraded = bool(body.get("degraded"))
        elif action == "stale":
            feed = body.get("feed")
            s.stale_feed = feed
            if feed:
                now = s.logical_now()
                for h in s.heartbeats:
                    if h["source_system"] != feed:
                        h["last_observed_at"] = now
            else:
                from backend.app.runtime.heartbeats import touch_heartbeats

                touch_heartbeats(s)
            persist.persist_clock(s)
            emit("freshness", {})
        else:
            raise AppError(404, "NOT_FOUND", "Unknown demo action.")
        return {"ok": True}

    return _ok(store.transact(fn), request)