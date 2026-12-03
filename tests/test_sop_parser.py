"""P1.W1.T06 - SOP sections come from the real documents, not placeholders."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.reset_demo import reset_demo_database
from src.sop_parser import SopParseError, parse_sop_markdown

FIXTURES = Path(__file__).resolve().parent.parent / "source_fixtures"

SAMPLE = """# Title
**SOP ID:** SOP-X-001 | **Version:** v1.0 | **Status:** approved

## Procedure Sections

### S01: First Step
Do the first thing.
Then more.

### S02: Second Step
Do the second thing.
"""


def test_parse_extracts_ordered_sections():
    secs = parse_sop_markdown(SAMPLE)
    assert [s.anchor for s in secs] == ["S01", "S02"]
    assert secs[0].title == "First Step"
    assert secs[0].body == "Do the first thing.\nThen more."
    assert [s.order_index for s in secs] == [1, 2]


def test_parse_rejects_document_without_sections():
    with pytest.raises(SopParseError):
        parse_sop_markdown("# Title\nno sections here")


def test_parse_rejects_duplicate_anchor_and_empty_body():
    with pytest.raises(SopParseError):
        parse_sop_markdown("### S01: A\nx\n### S01: B\ny\n")
    with pytest.raises(SopParseError):
        parse_sop_markdown("### S01: A\n\n### S02: B\ny\n")


def test_every_fixture_document_parses_to_manifest_section_count():
    manifest = json.loads((FIXTURES / "sop_manifest.json").read_text(encoding="utf-8"))
    for m in manifest:
        text = (FIXTURES / "sop_documents" / m["file_name"]).read_text(encoding="utf-8")
        assert len(parse_sop_markdown(text)) == m["sections_count"], m["sop_id"]


def test_ingested_sections_carry_real_text(empty_test_db):
    conn = empty_test_db
    reset_demo_database(conn, "test_sop_probe")
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM sop_sections WHERE body_text = 'Official procedural guidance.'")
        assert cur.fetchone()[0] == 0
        cur.execute(
            "SELECT section_title, body_text FROM sop_sections "
            "WHERE version_id = 'SOP-RCV-001@v2.0' AND section_anchor = 'S03'"
        )
        title, body = cur.fetchone()
        assert title == "Unload Protocol & Unloader Protection"
        assert "minimum two qualified material handlers" in body
