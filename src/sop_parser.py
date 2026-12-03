"""Parse SOP markdown documents into ordered, addressable sections."""

from __future__ import annotations

import re
from dataclasses import dataclass


class SopParseError(ValueError):
    """The SOP document is structurally invalid."""


@dataclass(frozen=True)
class SopSection:
    anchor: str
    title: str
    body: str
    order_index: int


_HEADING = re.compile(r"^###\s+(S\d{2,3}):\s*(.+?)\s*$")


def parse_sop_markdown(text: str) -> list[SopSection]:
    """Return sections from `### Sxx: Title` blocks, in document order."""
    blocks: list[tuple[str, str, list[str]]] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        m = _HEADING.match(raw)
        if m:
            blocks.append((m.group(1), m.group(2), []))
        elif blocks:
            if raw.startswith("#"):  # a different heading ends the current section
                blocks.append(("", "", []))
            else:
                blocks[-1][2].append(raw)
    sections: list[SopSection] = []
    seen: set[str] = set()
    for anchor, title, lines in blocks:
        if not anchor:
            continue
        if anchor in seen:
            raise SopParseError(f"duplicate section anchor {anchor}")
        seen.add(anchor)
        body = "\n".join(lines).strip()
        if not body:
            raise SopParseError(f"section {anchor} has an empty body")
        sections.append(SopSection(anchor, title, body, len(sections) + 1))
    if not sections:
        raise SopParseError("document has no '### Sxx: Title' sections")
    return sections
