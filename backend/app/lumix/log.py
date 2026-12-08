"""Persist LumiX answers to lumix_interactions (store_app)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from psycopg.rows import dict_row
from psycopg import Connection

from backend.app.config import get_settings


def _map_status(api_status: str) -> str:
    mapping = {
        "answered": "ok",
        "refused": "error",
        "degraded": "degraded",
        "no_guidance": "no_applicable_sop",
        "needs_clarification": "ok",
    }
    return mapping.get(api_status, "ok")


def _db_role(app_role: str, employee_role: str | None = None) -> str:
    if app_role == "lead":
        if employee_role == "store_manager":
            return "store_manager"
        return "shift_lead"
    if app_role in ("store_manager", "shift_lead", "associate"):
        return app_role
    return "associate"


def log_interaction(
    *,
    store_id: str,
    asked_by: str,
    role: str,
    intent: str,
    question: str,
    context_task_id: str | None,
    situation_id: str | None,
    proposal_id: str | None,
    response: dict[str, Any],
    on_behalf_of: str | None = None,
    model_id: str | None = None,
) -> None:
    blocks = response.get("blocks") or []
    parts = []
    for b in blocks:
        if b.get("kind") == "paragraph":
            parts.append(str(b.get("text", "")))
        elif b.get("kind") == "steps":
            parts.extend(str(x) for x in (b.get("items") or []))
    summary = " ".join(parts)[:4000] or response.get("status", "ok")
    evidence = {
        "citations": response.get("citations") or [],
        "evidence_refs": response.get("evidence_refs") or [],
        "intent": intent,
        "degraded": bool(response.get("degraded")),
    }
    asked_at = response.get("answered_at")
    if isinstance(asked_at, str):
        asked_dt = datetime.fromisoformat(asked_at.replace("Z", "+00:00"))
    else:
        asked_dt = datetime.now(timezone.utc)
    resp_dt = datetime.now(timezone.utc)
    status = _map_status(str(response.get("status", "answered")))

    # Runtime proposals/situations are in-memory until W5/W6; FK columns must stay null for now.
    db_situation_id = None
    db_proposal_id = None

    db_role = _db_role(role)
    settings = get_settings()
    dsn = settings.store_app_dsn()
    try:
        with Connection.connect(dsn, row_factory=dict_row, autocommit=False) as conn:
            with conn.cursor() as cur:
                cur.execute(
                """
                INSERT INTO lumix_interactions (
                    store_id, asked_by, role, question, context_task_id,
                    response_summary, evidence_sources, tool_calls,
                    model_id, trace_id, asked_at, response_at,
                    intent, situation_id, proposal_id, request_id, on_behalf_of, status
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s::jsonb, %s::jsonb,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    store_id,
                    asked_by,
                    db_role,
                    question,
                    context_task_id,
                    summary,
                    json.dumps(evidence),
                    json.dumps([]),
                    model_id or ("fallback" if status != "ok" or response.get("degraded") else "sop-retrieval"),
                    response.get("trace_id"),
                    asked_dt,
                    resp_dt,
                    intent,
                    db_situation_id,
                    db_proposal_id,
                    response.get("trace_id"),
                    on_behalf_of,
                    status,
                ),
            )
            conn.commit()
    except Exception:
        # Logging must never break the assistant response path.
        return