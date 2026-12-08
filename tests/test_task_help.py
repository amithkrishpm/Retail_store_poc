"""Associate task help is grounded in mapped SOP sections."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from backend.app.lumix.service import lumix_service
from backend.app.runtime.state import fresh_state, load_scenarios


def _state():
    try:
        from backend.app.runtime.snapshot import load_snapshot_from_db

        snap = load_snapshot_from_db()
    except Exception:
        root = Path(__file__).resolve().parents[1]
        snap = json.loads((root / "frontend" / "src" / "mocks" / "data" / "snapshot.json").read_text(encoding="utf-8"))
    return fresh_state(snap, load_scenarios())


@pytest.fixture(autouse=True)
def _require_sop_corpus():
    s = _state()
    ids = {d["sop_id"] for d in s.snapshot["sop_documents"]}
    if not {"SOP-FLR-001", "SOP-CMP-001"}.issubset(ids):
        pytest.skip("full SOP corpus not in snapshot; run scripts/export_frontend_snapshot.py after ingest")


DEMO_TASKS = {
    "TSK-PU-001": "SOP-PU",
    "TSK-RCV-003": "SOP-RCV",
    "TSK-FLR-010": "SOP-FLR",
    "TSK-CMP-001": "SOP-CMP",
}

QUESTIONS = [
    "What do I do first?",
    "How should I handle this?",
    "Who do I tell if I am stuck?",
]


@pytest.mark.parametrize("task_id,prefix", list(DEMO_TASKS.items()))
@pytest.mark.parametrize("question", QUESTIONS)
def test_task_help_answers_from_expected_sop(task_id, prefix, question):
    s = _state()
    out = lumix_service.task_help(s, task_id, question, app_role="associate")
    assert out["status"] in ("answered", "degraded")
    body = " ".join(
        b.get("text", "") if b.get("kind") == "paragraph" else " ".join(b.get("items") or [])
        for b in out.get("blocks") or []
    )
    assert "*" not in body
    cites = out.get("citations") or []
    assert cites, f"expected citation for {task_id}"
    assert any(prefix in (c.get("section_id") or "") or prefix in (c.get("sop_title") or "") for c in cites)