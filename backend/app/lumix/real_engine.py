"""Run LumiX through lumi-core (Bedrock) for store operations intents."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.app.config import REPO_ROOT, get_settings
from backend.app.lumix.service import _ensure_lumi_path, lumi_available
from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState
from backend.app.runtime.views import proposal_view, situation_view

logger = logging.getLogger(__name__)

PACK_ROOT = REPO_ROOT / "lumix" / "store_ops"
LUMI_YAML = PACK_ROOT / "lumi.yaml"

_STEP_LINE = re.compile(r"^\s*(\d+[\).\]]|[•*-])\s+")


def _apply_aws_env() -> None:
    settings = get_settings()
    mapping = {
        "AWS_REGION": settings.aws_region,
        "AWS_ACCESS_KEY_ID": settings.aws_access_key_id,
        "AWS_SECRET_ACCESS_KEY": settings.aws_secret_access_key,
    }
    for key, value in mapping.items():
        if value and not os.environ.get(key):
            os.environ[key] = value


@lru_cache(maxsize=1)
def _runtime():
    _ensure_lumi_path()
    _apply_aws_env()
    from lumi.adapters.production import ProductionContainer
    from lumi.config import load_lumi_yaml
    from lumi.reasoning_engine import workflow_config_from_yaml

    settings = get_settings()
    lumi_yaml = load_lumi_yaml(LUMI_YAML)
    aliases = {
        **lumi_yaml.models.aliases,
        "answer.strong": settings.lumix_bedrock_model,
        "answer.fast": settings.lumix_bedrock_model_fast,
    }
    lumi_yaml = lumi_yaml.model_copy(
        update={"models": lumi_yaml.models.model_copy(update={"aliases": aliases})}
    )
    container = ProductionContainer.from_lumi_yaml(lumi_yaml)
    workflow = workflow_config_from_yaml(
        lumi_yaml,
        model_alias="answer.strong",
        repo_root=PACK_ROOT,
    )
    return container, workflow


def _approved_sections(
    state: RuntimeState,
    *,
    version_id: str | None = None,
    process_area: str | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sec in state.snapshot["sop_sections"]:
        doc_row = next(
            (d for d in state.snapshot["sop_documents"] if d["version_id"] == sec["version_id"]),
            None,
        )
        if not doc_row or doc_row.get("document_status") != "approved":
            continue
        if version_id or process_area:
            match = sec["version_id"] == version_id if version_id else False
            match = match or (
                bool(process_area) and doc_row.get("process_area") == process_area
            )
            if not match:
                continue
        out.append(sec)
    return out


def _index_sop(state: RuntimeState, sections: list[dict[str, Any]]) -> None:
    if not sections:
        return
    container, _ = _runtime()
    from lumi.adapters.memory.retriever import InMemoryRetriever
    from lumi.contracts.retrieval import RetrievalDocument
    retriever = container.retrievers.get("default")
    if not isinstance(retriever, InMemoryRetriever):
        return
    retriever.clear()
    docs: list[RetrievalDocument] = []
    for sec in sections:
        doc = next(
            (d for d in state.snapshot["sop_documents"] if d["version_id"] == sec["version_id"]),
            None,
        )
        title = (doc or {}).get("title", sec.get("sop_id", "SOP"))
        docs.append(
            RetrievalDocument(
                chunk_id=sec["section_id"],
                document_id=sec["version_id"],
                content=f"{sec['section_title']}\n\n{sec['body_text']}",
                title=title,
                uri=f"sop://{sec['section_id']}",
                metadata={
                    "section_id": sec["section_id"],
                    "version_id": sec["version_id"],
                    "section_anchor": sec.get("section_anchor"),
                    "section_title": sec.get("section_title"),
                },
            )
        )
    retriever.upsert(docs)


def _paragraphs_and_steps(text: str) -> list[dict[str, Any]]:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines:
        return [{"kind": "paragraph", "text": text.strip() or "No answer returned."}]
    steps = [ln for ln in lines if _STEP_LINE.match(ln)]
    if len(steps) >= 2:
        return [
            {"kind": "paragraph", "text": " ".join(ln for ln in lines if ln not in steps)[:500] or "From approved guidance:"},
            {"kind": "steps", "items": [re.sub(r"^\s*\d+[\).\]]\s*", "", s) for s in steps]},
        ]
    return [{"kind": "paragraph", "text": text.strip()}]


def _map_citations(state: RuntimeState, lumi_citations: list[Any]) -> list[dict[str, Any]]:
    cites: list[dict[str, Any]] = []
    seen: set[str] = set()
    for c in lumi_citations:
        locator = getattr(c, "locator", None) or ""
        section_id = None
        if locator.startswith("section_id:"):
            section_id = locator.split(":", 1)[1].strip()
        elif getattr(c, "evidence_id", None) in state.snapshot.get("sop_sections", []):
            section_id = c.evidence_id
        if not section_id:
            continue
        if section_id in seen:
            continue
        row = engine.citation(state, section_id)
        if row:
            seen.add(section_id)
            cites.append(row)
    return cites


def _answer_from_run(
    state: RuntimeState,
    *,
    trace_id: str,
    degraded: bool,
    response: Any,
    run_state: Any,
) -> dict[str, Any] | None:
    _ensure_lumi_path()
    from lumi.contracts.enums import RunStatus

    clarification = run_state.get("clarification") if run_state else None
    if response and response.status == RunStatus.AWAITING_INPUT and clarification:
        return {
            "status": "needs_clarification",
            "blocks": [],
            "citations": [],
            "evidence_refs": [],
            "trace_id": trace_id,
            "degraded": False,
            "answered_at": state.logical_now(),
            "clarification_question": clarification.question,
        }

    if not response or not response.message:
        if response and response.status == RunStatus.FAILED:
            logger.warning("LumiX run failed: %s", response.errors)
        return None

    text = response.message.text().strip()
    if not text:
        return None

    status = "degraded" if degraded else "answered"
    if degraded:
        status = "degraded"

    return {
        "status": status,
        "blocks": _paragraphs_and_steps(text),
        "citations": _map_citations(state, response.citations),
        "evidence_refs": [],
        "trace_id": trace_id,
        "degraded": degraded,
        "answered_at": state.logical_now(),
        "clarification_question": None,
    }


async def _run_query(query: str) -> tuple[Any, Any]:
    container, workflow = _runtime()
    from lumi.contracts.identity import RunContext
    from lumi.reasoning_engine import run_routed_workflow
    ctx = RunContext(run_id=f"run-{uuid4()}", tenant_id="store-ops", user_id="lumix")
    result = await run_routed_workflow(
        workflow,
        query=query,
        container=container,
        context=ctx,
    )
    return result.final_response, result.state


def run_lumix(
    state: RuntimeState,
    intent: str,
    *,
    query: str,
    sections: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    if get_settings().lumix_mode != "real" or not lumi_available():
        return None
    try:
        _index_sop(state, sections or _approved_sections(state))
        trace_id = state.next_id("TRC")
        response, run_state = asyncio.run(_run_query(query))
        return _answer_from_run(
            state,
            trace_id=trace_id,
            degraded=state.lumix_degraded,
            response=response,
            run_state=run_state,
        )
    except Exception:
        logger.exception("LumiX real mode failed for intent=%s", intent)
        return None


def build_task_help_query(state: RuntimeState, task_id: str, question: str) -> tuple[str, list[dict[str, Any]]]:
    t = engine.task(state, task_id)
    if not t:
        return question, []
    doc = next((d for d in state.snapshot["sop_documents"] if d["version_id"] == t.get("sop_version_id")), None)
    area = (doc or {}).get("process_area")
    sections = _approved_sections(state, version_id=t.get("sop_version_id"), process_area=area)
    ctx = (
        f"Task: {t.get('title', task_id)} (id {task_id})\n"
        f"Store: {state.snapshot['store']['store_id']}\n"
        f"Associate question: {question.strip() or 'How should I perform this task?'}\n"
    )
    return f"{ctx}\nAnswer using approved SOP evidence where possible.", sections


def build_explain_proposal_query(state: RuntimeState, proposal_id: str) -> str:
    pv = proposal_view(state, proposal_id)
    if not pv:
        return f"Explain decision proposal {proposal_id}"
    rec = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
    reasons = "; ".join(r.get("text", r.get("code", "")) for r in rec.get("reason_codes", []))
    return (
        f"Explain the recommended plan '{rec['name']}' for proposal {proposal_id} to a shift lead.\n"
        f"Situation context: {pv.get('situation_id')}\n"
        f"Reason codes: {reasons}\n"
        "Do not tell the user to approve; only explain trade-offs and SOP alignment."
    )


def build_explain_situation_query(state: RuntimeState, situation_id: str) -> str:
    sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
    if not sit:
        return f"Explain situation {situation_id}"
    v = situation_view(state, sit)
    facts = "; ".join(f"{f['label']}: {f['value']}" for f in v["presentation"]["facts"])
    return (
        f"Explain this store situation to a shift lead: {v['summary']}\n"
        f"Facts: {facts}\n"
        f"Next step hint: {v['next_step']['description']}\n"
        "Use approved SOP citations only when relevant."
    )