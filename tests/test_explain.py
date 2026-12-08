"""Structured explain endpoints use live plan facts, not markdown SOP dumps."""

from __future__ import annotations

import re

import pytest

from backend.app.lumix.service import lumix_service
from backend.app.runtime import store
from backend.app.runtime.engine import detect


@pytest.fixture()
def inbound_state():
    s = store.reset_state()
    sc = s.scenarios["scenarios"][0]
    s.clock.set_anchor(sc["event_at"], "running")
    detect(s, sc, lambda *_a, **_k: None)
    yield s
    store.reset_state()


def _no_markdown(blocks: list[dict]) -> None:
    blob = " ".join(
        b.get("text", "") + " ".join(b.get("items") or []) for b in blocks
    )
    assert "**" not in blob
    assert "###" not in blob


def test_explain_proposal_has_sections(inbound_state):
    s = inbound_state
    pid = next(p["proposal_id"] for p in s.proposals if p["status"] == "proposed")
    out = lumix_service.explain_proposal(s, pid)
    headings = [b["text"] for b in out["blocks"] if b.get("kind") == "heading"]
    # The plan comes first (a paragraph before any heading), then the supporting sections.
    assert out["blocks"][0]["kind"] == "paragraph"
    assert headings[:2] == ["What happened", "What changes"]
    assert "Why this plan" in headings
    assert "How the options compare" in headings
    assert headings[-1] == "What happens next"
    _no_markdown(out["blocks"])
    assert len(out["citations"]) <= 2
    # Internal record IDs mean nothing to a floor lead: the explanation must not leak them.
    blob = str(out["blocks"])
    for internal in ("PRP-", "SIT-", "TSK-", "RULE-", "ALT-"):
        assert internal not in blob, internal
    assert pid not in blob


def test_explain_situation_uses_store_times(inbound_state):
    s = inbound_state
    sit = next(x for x in s.situations if x["type"] == "inbound_delay")
    out = lumix_service.explain_situation(s, sit["situation_id"])
    _no_markdown(out["blocks"])
    blob = " ".join(b.get("text", "") for b in out["blocks"])
    assert re.search(r"\d{1,2}:\d{2}\s?(AM|PM)", blob)
    assert "Z" not in blob