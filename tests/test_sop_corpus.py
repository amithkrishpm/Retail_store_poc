"""SOP fixtures: manifest, markdown, PDFs, and retrieval smoke."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.lumix.tools.db_tools import search_sop
from src.sop_parser import parse_sop_markdown

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "source_fixtures"
MANIFEST = FIXTURES / "sop_manifest.json"
POLICIES = ROOT / "config" / "policies.yaml"


def test_manifest_matches_markdown_and_pdfs():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert len(manifest) == 21
    for m in manifest:
        md = FIXTURES / "sop_documents" / m["file_name"]
        pdf = FIXTURES / "sop_pdfs" / f"{m['sop_id']}.pdf"
        assert md.is_file(), m["sop_id"]
        assert pdf.is_file(), m["sop_id"]
        assert len(parse_sop_markdown(md.read_text(encoding="utf-8"))) == m["sections_count"]


def test_policy_numbers_appear_in_sops():
    blobs = "\n".join(p.read_text(encoding="utf-8") for p in (FIXTURES / "sop_documents").glob("*.md"))
    assert "30 minutes" in blobs or "30 minute" in blobs  # RULE-001 dock protection
    assert "10:00" in blobs  # RULE-007
    assert "15 minutes" in blobs  # RULE-006
    assert "120 minutes" in blobs  # RULE-010
    assert "10 minutes" in blobs  # RULE-004 stagger


@pytest.mark.parametrize(
    "query,needle",
    [
        ("item not found at pickup staging", "SOP-PU-004"),
        ("postpone defer restock floor display", "SOP-FLR-001"),
        ("late inbound truck unload", "SOP-RCV-002"),
        ("return without receipt", "SOP-RET-001"),
    ],
)
def test_search_sop_keywords_offline(query: str, needle: str, empty_test_db):
    """DB must be seeded; reset_demo loads full manifest."""
    from backend.app.config import get_settings
    from src.db import get_conn
    from src.reset_demo import reset_demo_database

    settings = get_settings()
    with get_conn(dbname=settings.pgdatabase) as conn:
        reset_demo_database(conn, settings.pgdatabase)
    with get_conn(dbname=settings.pgdatabase) as conn:
        with conn.cursor() as cur:
            ctx = {"store_id": "Store-04", "app_role": "associate", "now": "2026-11-27T18:40:00Z", "question": query}
            data, facts = search_sop(cur, {"q": query}, ctx)
    blob = json.dumps(data) + " ".join(facts)
    assert needle in blob, blob[:400]


def test_search_sop_weather_empty(empty_test_db):
    from backend.app.config import get_settings
    from src.db import get_conn
    from src.reset_demo import reset_demo_database

    settings = get_settings()
    with get_conn(dbname=settings.pgdatabase) as conn:
        reset_demo_database(conn, settings.pgdatabase)
    with get_conn(dbname=settings.pgdatabase) as conn:
        with conn.cursor() as cur:
            _, facts = search_sop(cur, {"q": "what is the weather"}, {"store_id": "Store-04", "app_role": "lead", "now": "2026-11-27T18:40:00Z"})
    assert facts == []