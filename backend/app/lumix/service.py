"""LumiX service: mock port with optional lumi-core (LUMIX_MODE=real)."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

from backend.app.config import get_settings
from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState
from backend.app.runtime.views import proposal_view, situation_view

_STOP = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "how", "i", "if", "in",
    "is", "it", "me", "my", "of", "on", "or", "should", "the", "to", "was", "what", "when", "where", "which", "who",
    "why", "with", "you", "your", "this", "that",
}
_REFUSE = re.compile(r"\b(approve|publish|cancel (the )?order|refund|write ?off|change the plan|override)\b", re.I)


def _tokens(text: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9\s]", " ", text.lower()).split() if len(w) > 2 and w not in _STOP]


def _base(state: RuntimeState, status: str) -> dict[str, Any]:
    return {
        "status": status,
        "blocks": [],
        "citations": [],
        "evidence_refs": [],
        "trace_id": state.next_id("TRC"),
        "degraded": status == "degraded",
        "answered_at": state.logical_now(),
        "clarification_question": None,
    }


def _ensure_lumi_path() -> None:
    extra = os.environ.get("LUMI_CORE_SITE_PACKAGES", "").strip()
    if extra and extra not in sys.path:
        sys.path.insert(0, extra)
    if not extra:
        repo_root = Path(__file__).resolve().parents[3]
        user_home = repo_root.parent.parent
        candidate = user_home / "ai-supply-chain-assistant" / "venv" / "Lib" / "site-packages"
        if (candidate / "lumi" / "runtime" / "executor.py").is_file() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))


def lumi_available() -> bool:
    try:
        _ensure_lumi_path()
        import lumi  # noqa: F401

        return True
    except ImportError:
        return False


def _try_real_lumix(state: RuntimeState, intent: str, payload: dict) -> dict | None:
    from backend.app.lumix import runner as lumix_runner

    return lumix_runner.ask(
        intent,
        state,
        question=str(payload.get("question", "")),
        app_role=str(payload.get("app_role", "lead")),
        proposal_id=payload.get("proposal_id"),
        situation_id=payload.get("situation_id"),
        task_id=payload.get("task_id"),
    )


class LumixService:
    def explain_proposal(self, state: RuntimeState, proposal_id: str, *, app_role: str = "lead") -> dict[str, Any]:
        from backend.app.lumix.explain import explain_proposal as build

        pv = proposal_view(state, proposal_id)
        if not pv:
            return {**_base(state, "refused"), "blocks": [{"kind": "paragraph", "text": "LumiX can't help with that here."}]}
        built = build(state, proposal_id)
        status = "degraded" if state.lumix_degraded else "answered"
        return {
            **_base(state, status),
            "blocks": built["blocks"],
            "citations": built["citations"],
            "evidence_refs": pv["evidence_refs"][:5],
        }

    def explain_situation(self, state: RuntimeState, situation_id: str, *, app_role: str = "lead") -> dict[str, Any]:
        from backend.app.lumix.explain import explain_situation as build

        sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
        if not sit:
            return {**_base(state, "refused"), "blocks": [{"kind": "paragraph", "text": "LumiX can't help with that here."}]}
        built = build(state, situation_id)
        v = situation_view(state, sit)
        status = "degraded" if state.lumix_degraded else "answered"
        return {
            **_base(state, status),
            "blocks": built["blocks"],
            "citations": built["citations"],
            "evidence_refs": v["evidence_refs"][:3],
        }

    def task_help(self, state: RuntimeState, task_id: str, question: str, *, app_role: str = "associate") -> dict[str, Any]:
        from backend.app.lumix.task_help import build_task_help

        if _REFUSE.search(question or ""):
            return {
                **_base(state, "refused"),
                "blocks": [{"kind": "paragraph", "text": "That needs your store manager. Use Report a blocker if you are stuck."}],
            }
        built = build_task_help(state, task_id, question or "")
        status = built["status"]
        if status == "needs_clarification":
            return {**_base(state, "needs_clarification"), "clarification_question": "What do you need help with on this task?"}
        if state.lumix_degraded and status == "answered":
            status = "degraded"
        return {
            **_base(state, status),
            "blocks": built.get("blocks") or [],
            "citations": built.get("citations") or [],
        }


lumix_service = LumixService()