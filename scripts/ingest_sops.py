#!/usr/bin/env python3
"""Upsert SOP documents and sections from fixtures (idempotent). Run after refresh_sop_manifest.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.config import get_settings
from src.db import get_conn
from src.sop_parser import parse_sop_markdown

FIXTURES = ROOT / "source_fixtures"


def ingest(conn) -> dict[str, int]:
    manifest = json.loads((FIXTURES / "sop_manifest.json").read_text(encoding="utf-8"))
    doc_n = sec_n = 0
    with conn.cursor() as cur:
        for sm in manifest:
            doc_text = (FIXTURES / "sop_documents" / sm["file_name"]).read_text(encoding="utf-8")
            parsed = parse_sop_markdown(doc_text)
            if len(parsed) != sm["sections_count"]:
                raise ValueError(f"{sm['sop_id']}: manifest {sm['sections_count']} vs parsed {len(parsed)}")
            cur.execute(
                """
                INSERT INTO sop_documents (
                    version_id, sop_id, scope_type, store_id, title, process_area,
                    document_status, applicable_roles, effective_date, next_review_date,
                    version_major, version_minor, compliance_category, author, approved_by,
                    approved_at, source_uri, file_path, content_sha256, created_at, updated_at
                ) VALUES (%s, %s, %s, NULL, %s, %s, %s, %s, %s, '2027-01-01', 1, 0, 'internal', %s, 'Compliance Lead', NOW(), %s, %s, %s, NOW(), NOW())
                ON CONFLICT (version_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    process_area = EXCLUDED.process_area,
                    document_status = EXCLUDED.document_status,
                    applicable_roles = EXCLUDED.applicable_roles,
                    content_sha256 = EXCLUDED.content_sha256,
                    file_path = EXCLUDED.file_path,
                    updated_at = NOW();
                """,
                (
                    sm["version_id"],
                    sm["sop_id"],
                    sm["scope_type"],
                    sm["title"],
                    sm["process_area"],
                    sm["document_status"],
                    sm["applicable_roles"],
                    sm.get("effective_date", "2026-01-01"),
                    sm.get("owner", "Operations Team"),
                    f"https://g10xretail.sharepoint.com/sops/{sm['sop_id']}",
                    sm["file_name"],
                    sm["content_sha256"],
                ),
            )
            doc_n += 1
            for ps in parsed:
                sec_id = f"{sm['version_id']}#{ps.anchor}"
                kw = ["standard", sm["process_area"], sm["sop_id"].lower()]
                cur.execute(
                    """
                    INSERT INTO sop_sections (
                        section_id, sop_id, version_id, section_anchor, section_number,
                        section_title, body_text, applicable_roles, keywords, order_index
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (section_id) DO UPDATE SET
                        section_title = EXCLUDED.section_title,
                        body_text = EXCLUDED.body_text,
                        keywords = EXCLUDED.keywords,
                        order_index = EXCLUDED.order_index;
                    """,
                    (
                        sec_id,
                        sm["sop_id"],
                        sm["version_id"],
                        ps.anchor,
                        f"{ps.order_index}.0",
                        ps.title,
                        ps.body,
                        sm["applicable_roles"],
                        kw,
                        ps.order_index,
                    ),
                )
                sec_n += 1
    conn.commit()
    return {"sop_documents": doc_n, "sop_sections": sec_n}


def main() -> None:
    settings = get_settings()
    with get_conn(dbname=settings.pgdatabase) as conn:
        counts = ingest(conn)
    print(counts)


if __name__ == "__main__":
    main()