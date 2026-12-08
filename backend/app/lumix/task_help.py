"""Deterministic associate task help from mapped SOP sections."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from backend.app.lumix.sanitize import sanitize_blocks, strip_markdown
from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState

_REPO = Path(__file__).resolve().parents[3]
_MAP_PATH = _REPO / "config" / "task_sop_map.yaml"
_STOP = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "how", "i", "if", "in", "is", "it",
    "me", "my", "of", "on", "or", "should", "the", "this", "to", "was", "what", "when", "where", "which", "who", "why", "with", "you", "your",
}


def _tokens(text: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9\s]", " ", text.lower()).split() if len(w) > 2 and w not in _STOP]


@lru_cache(maxsize=1)
def _map() -> dict[str, Any]:
    return yaml.safe_load(_MAP_PATH.read_text(encoding="utf-8"))


def _sop_ids_for_task(state: RuntimeState, task: dict[str, Any]) -> list[str]:
    m = _map()
    ids: list[str] = []
    tid = task["task_id"]
    if tid in m.get("by_task_id", {}):
        ids.extend(m["by_task_id"][tid])
    bucket = task.get("bucket_id")
    if bucket in m.get("by_bucket_id", {}):
        ids.extend(m["by_bucket_id"][bucket])
    title = task.get("title", "")
    for row in m.get("by_title_regex", []):
        if re.search(row["pattern"], title):
            ids.extend(row["sops"])
    if task.get("sop_version_id"):
        sid = str(task["sop_version_id"]).split("@")[0]
        if sid not in ids:
            ids.insert(0, sid)
    seen: set[str] = set()
    out: list[str] = []
    for x in ids:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _sections_for_sops(state: RuntimeState, sop_ids: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sid in sop_ids:
        for doc in state.snapshot["sop_documents"]:
            if doc["sop_id"] != sid or doc["document_status"] != "approved":
                continue
            for sec in state.snapshot["sop_sections"]:
                if sec["version_id"] != doc["version_id"]:
                    continue
                out.append({**sec, "doc_title": doc["title"], "process_area": doc.get("process_area")})
    if not out and sop_ids:
        area_docs = {d["sop_id"]: d for d in state.snapshot["sop_documents"] if d["document_status"] == "approved"}
        task_areas = {
            d.get("process_area")
            for d in state.snapshot["sop_documents"]
            if d["sop_id"] in sop_ids
        }
        for doc in state.snapshot["sop_documents"]:
            if doc["document_status"] != "approved" or doc.get("process_area") not in task_areas:
                continue
            for sec in state.snapshot["sop_sections"]:
                if sec["version_id"] == doc["version_id"]:
                    out.append({**sec, "doc_title": doc["title"], "process_area": doc.get("process_area")})
    return out


def _intent(question: str) -> str:
    m = _map()
    toks = set(_tokens(question))
    best = "how_to"
    best_n = 0
    for name, kws in m.get("intent_keywords", {}).items():
        n = sum(1 for k in kws if k in toks or k in question.lower())
        if n > best_n:
            best_n = n
            best = name
    if "missing" in question.lower() or "not found" in question.lower():
        return "missing_item"
    if "defer" in question.lower() or "postpone" in question.lower():
        return "can_i_defer"
    return best if best_n else "how_to"


def _score_section(sec: dict[str, Any], intent: str, toks: list[str]) -> float:
    text = f"{sec.get('section_title', '')} {sec.get('body_text', '')}".lower()
    score = sum(1 for t in toks if t in text)
    if intent == "missing_item" and any(w in text for w in ("not found", "missing", "blocker", "search")):
        score += 3
    if intent == "can_i_defer" and any(w in text for w in ("defer", "later", "postpone")):
        score += 3
    if intent == "who_to_tell" and any(w in text for w in ("report", "blocker", "manager", "escalat")):
        score += 3
    return score


def _steps_from_body(body: str) -> list[str]:
    lines = [strip_markdown(ln.strip()) for ln in body.splitlines() if ln.strip()]
    if len(lines) == 1 and "." in lines[0]:
        parts = re.split(r"(?<=[.!?])\s+", lines[0])
        lines = [p.strip() for p in parts if len(p.strip()) > 12]
    return lines[:8]


def build_task_help(state: RuntimeState, task_id: str, question: str) -> dict[str, Any]:
    t = engine.task(state, task_id)
    if not t:
        return {"status": "refused", "blocks": [{"kind": "paragraph", "text": "This task is not available."}], "citations": []}
    sop_ids = _sop_ids_for_task(state, t)
    sections = _sections_for_sops(state, sop_ids)
    if not sections:
        return {
            "status": "no_guidance",
            "blocks": [
                {
                    "kind": "paragraph",
                    "text": "There is no approved procedure loaded for this task. Report a blocker and your store manager will help.",
                }
            ],
            "citations": [],
        }
    intent = _intent(question or "")
    toks = _tokens(question or t.get("title", ""))
    if not question.strip() or intent in ("what_next", "how_to"):
        top = sorted(sections, key=lambda s: s.get("order_index", 0))[:2]
    else:
        scored = sorted(((_score_section(s, intent, toks), s) for s in sections), key=lambda x: -x[0])
        top = [s for sc, s in scored if sc >= 1][:2]
        if not top and scored:
            top = [scored[0][1]]
        if not top:
            top = sorted(sections, key=lambda s: s.get("order_index", 0))[:1]
    items: list[str] = []
    cites = []
    for sec in top:
        items.extend(_steps_from_body(sec["body_text"]))
        c = engine.citation(state, sec["section_id"])
        if c:
            cites.append(c)
    if not items:
        return {
            "status": "no_guidance",
            "blocks": [
                {
                    "kind": "paragraph",
                    "text": "That question is not covered in the procedures for this task. Report a blocker with details from the floor.",
                }
            ],
            "citations": cites,
        }
    blocks = [
        {"kind": "paragraph", "text": f"For {t['title']}:"},
        {"kind": "steps", "items": items},
    ]
    if cites:
        blocks.append(
            {
                "kind": "paragraph",
                "text": f"Source: {cites[0]['sop_title']} ({cites[0]['section_id'].split('@')[0]}, section {cites[0]['section_anchor']}).",
            }
        )
    return {
        "status": "answered",
        "blocks": sanitize_blocks(blocks),
        "citations": cites,
    }