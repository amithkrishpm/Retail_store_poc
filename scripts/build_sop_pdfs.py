#!/usr/bin/env python3
"""Generate PDF artefacts from SOP markdown (source of truth remains .md)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from src.sop_parser import parse_sop_markdown
FIXTURES = ROOT / "source_fixtures"
OUT = FIXTURES / "sop_pdfs"
MANIFEST = FIXTURES / "sop_manifest.json"


def _wrap(c: canvas.Canvas, text: str, x: float, y: float, width: float, line_h: float = 14) -> float:
    words = text.split()
    line: list[str] = []
    for w in words:
        trial = " ".join(line + [w])
        if c.stringWidth(trial, "Helvetica", 10) <= width:
            line.append(w)
        else:
            if line:
                c.drawString(x, y, " ".join(line))
                y -= line_h
            line = [w]
    if line:
        c.drawString(x, y, " ".join(line))
        y -= line_h
    return y


def build_pdf(sop_id: str, title: str, version: str, owner: str, effective: str, body_md: str, dest: Path) -> None:
    sections = parse_sop_markdown(body_md)
    dest.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(dest), pagesize=letter)
    w, h = letter
    margin = 0.75 * inch
    y = h - margin
    c.setFont("Helvetica-Bold", 14)
    c.drawString(margin, y, "G10X Store 04 — Approved SOP")
    y -= 22
    c.setFont("Helvetica-Bold", 12)
    c.drawString(margin, y, title)
    y -= 16
    c.setFont("Helvetica", 10)
    for meta in (f"SOP ID: {sop_id}  Version: {version}", f"Effective: {effective}  Owner: {owner}"):
        c.drawString(margin, y, meta)
        y -= 14
    y -= 8
    for sec in sections:
        if y < margin + 60:
            c.showPage()
            y = h - margin
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin, y, f"{sec.anchor}: {sec.title}")
        y -= 16
        c.setFont("Helvetica", 10)
        y = _wrap(c, sec.body, margin, y, w - 2 * margin)
        y -= 10
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(w / 2, margin * 0.6, "Approved SOP – Store 04")
    c.save()


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for m in manifest:
        md = (FIXTURES / "sop_documents" / m["file_name"]).read_text(encoding="utf-8")
        build_pdf(
            m["sop_id"],
            m["title"],
            m["version"],
            m.get("owner", "Operations Team"),
            m.get("effective_date", "2026-01-01"),
            md,
            OUT / f"{m['sop_id']}.pdf",
        )
        print(m["sop_id"])
    print(f"Wrote {len(manifest)} PDFs to {OUT}")


if __name__ == "__main__":
    main()