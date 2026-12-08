#!/usr/bin/env python3
"""Rebuild source_fixtures/sop_manifest.json from markdown + scripts/sop_registry.json."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.sop_parser import parse_sop_markdown
FIXTURES = ROOT / "source_fixtures"
DOCS = FIXTURES / "sop_documents"
REGISTRY = Path(__file__).with_name("sop_registry.json")


def main() -> None:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    manifest: list[dict] = []
    for row in registry:
        sid = row["sop_id"]
        fname = f"{sid}.md"
        path = DOCS / fname
        if not path.is_file():
            raise SystemExit(f"Missing markdown: {path}")
        text = path.read_text(encoding="utf-8")
        sections = parse_sop_markdown(text)
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        entry = {
            "sop_id": sid,
            "version_id": f"{sid}@{row['version']}",
            "title": row["title"],
            "process_area": row["process_area"],
            "document_status": "approved",
            "scope_type": row["scope_type"],
            "applicable_roles": row["applicable_roles"],
            "version": row["version"],
            "file_name": fname,
            "content_sha256": sha,
            "sections_count": len(sections),
            "owner": row.get("owner", "Operations Team"),
            "effective_date": row.get("effective_date", "2026-01-01"),
        }
        for extra in ("applies_to_situation_types", "applies_to_task_types", "applies_to_blocker_reasons"):
            if extra in row:
                entry[extra] = row[extra]
        manifest.append(entry)
    out = FIXTURES / "sop_manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(manifest)} SOPs to {out}")


if __name__ == "__main__":
    main()