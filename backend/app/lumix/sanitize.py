"""Strip markdown decoration from user-facing LumiX strings."""

from __future__ import annotations

import re


def strip_markdown(text: str) -> str:
    if not text:
        return ""
    s = text.replace("**", "").replace("__", "").replace("`", "")
    s = re.sub(r"(?<!\*)\*(?!\*)", "", s)
    s = re.sub(r"^#+\s*", "", s)
    s = re.sub(r"^\s*[-*•]\s+", "", s)
    s = re.sub(r"^\s*\d+[.)]\s+", "", s)
    s = s.replace("_", "")
    return s.strip()


def sanitize_block(block: dict) -> dict:
    out = dict(block)
    if "text" in out and isinstance(out["text"], str):
        out["text"] = strip_markdown(out["text"])
    if "items" in out and isinstance(out["items"], list):
        out["items"] = [strip_markdown(str(x)) for x in out["items"] if strip_markdown(str(x))]
    return out


def sanitize_blocks(blocks: list[dict]) -> list[dict]:
    return [sanitize_block(b) for b in blocks if (b.get("text") or b.get("items"))]