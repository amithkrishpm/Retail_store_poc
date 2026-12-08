"""Store-local formatting (mirrors frontend/src/lib/format.ts)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

STORE_TZ = ZoneInfo("America/New_York")


def fmt_time(iso: str | None) -> str:
    if not iso:
        return "—"
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    local = dt.astimezone(STORE_TZ)
    return local.strftime("%I:%M %p").lstrip("0")  # 2:25 PM, same style as the rest of the app


def fmt_money(amount: float) -> str:
    return f"${amount:,.0f}"