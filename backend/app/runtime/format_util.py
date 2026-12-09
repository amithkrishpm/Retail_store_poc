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


def duration_minutes(m: int) -> str:
    """Human-readable delay: 85 -> '1 h 25 min', 45 -> '45 min', 120 -> '2 h'."""
    n = abs(int(m))
    if n < 60:
        return f"{n} min"
    h, r = divmod(n, 60)
    return f"{h} h {r} min" if r else f"{h} h"


def fmt_money(amount: float) -> str:
    return f"${amount:,.0f}"