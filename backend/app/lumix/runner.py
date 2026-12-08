"""W7 entry: DB-backed context + optional lumi-core workflow / Bedrock."""

from __future__ import annotations

from typing import Any

from backend.app.config import get_settings
from backend.app.lumix import bedrock, evidence
from backend.app.lumix.service import _base, lumi_available
from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState
from backend.app.runtime.views import proposal_view, situation_view


def _citations_from_sections(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "sop_id": s["sop_id"],
            "version_id": s["version_id"],
            "section_id": s["section_id"],
            "section_anchor": s.get("section_anchor"),
            "section_title": s.get("section_title"),
            "excerpt": (s.get("body_text") or "")[:240],
        }
        for s in sections[:4]
    ]


def _context_blob(
    state: RuntimeState,
    *,
    intent: str,
    sections: list[dict[str, Any]],
    extra: str,
) -> str:
    store_id = state.snapshot["store"]["store_id"]
    lines = [
        f"Store: {state.snapshot['store']['store_name']} ({store_id})",
        f"Logical time: {state.logical_now()}",
        extra,
    ]
    if sections:
        lines.append("Eligible approved SOP excerpts:")
        for s in sections[:5]:
            title = s.get("section_title") or s.get("section_anchor")
            body = (s.get("body_text") or "").strip()
            lines.append(f"- {s['sop_id']} / {title}: {body[:400]}")
    else:
        lines.append("No eligible SOP sections matched (official SOP content may still be placeholders).")
    lines.append(f"Shift facts: {evidence.store_shift_summary(store_id)}")
    return "\n".join(lines)


def ask(
    intent: str,
    state: RuntimeState,
    *,
    question: str,
    app_role: str,
    proposal_id: str | None = None,
    situation_id: str | None = None,
    task_id: str | None = None,
) -> dict[str, Any] | None:
    settings = get_settings()
    if settings.lumix_mode != "real":
        return None

    store_id = state.snapshot["store"]["store_id"]
    sections = evidence.eligible_sop_sections(store_id, app_role, state.logical_now())
    cites = _citations_from_sections(sections)

    extra = ""
    if intent == "explain_proposal" and proposal_id:
        pv = proposal_view(state, proposal_id)
        if not pv:
            return None
        rec = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
        extra = (
            f"Proposal {proposal_id}: recommended alternative {rec['name']}. "
            f"Reason codes: {[r['text'] for r in rec.get('reason_codes', [])]}"
        )
        question = question or f"Explain why {rec['name']} is recommended."
    elif intent == "explain_situation" and situation_id:
        sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
        if sit:
            v = situation_view(state, sit)
            extra = f"Situation: {v['summary']}. Facts: {v['presentation']['facts']}"
    elif intent == "task_help" and task_id:
        t = engine.task(state, task_id)
        db_task = evidence.planner_task_context(store_id, task_id)
        extra = f"Task {task_id}: {t and t.get('title')}. DB workload: {db_task}"

    if lumi_available():
        from backend.app.lumix import real_engine

        if intent == "task_help" and task_id:
            query, _snapshot_sections = real_engine.build_task_help_query(state, task_id, question)
            real = real_engine.run_lumix(state, intent, query=query, sections=sections or _snapshot_sections)
        elif intent == "explain_proposal" and proposal_id:
            query = real_engine.build_explain_proposal_query(state, proposal_id)
            real = real_engine.run_lumix(state, intent, query=query, sections=sections)
        elif intent == "explain_situation" and situation_id:
            query = real_engine.build_explain_situation_query(state, situation_id)
            real = real_engine.run_lumix(state, intent, query=query, sections=sections)
        else:
            real = None
        if real:
            return real

    blob = _context_blob(state, intent=intent, sections=sections, extra=extra)
    out = bedrock.generate_answer_sync(intent=intent, question=question, context_blob=blob, citations=cites)
    if out:
        base = _base(state, out["status"])
        base["blocks"] = out.get("blocks", [])
        base["citations"] = out.get("citations", [])
        base["degraded"] = False
        return base

    return None