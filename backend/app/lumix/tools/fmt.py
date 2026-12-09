"""Store-local formatting for LumiX tool output (so the model never has to convert UTC)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from backend.app.runtime.format_util import STORE_TZ


def parse_iso(v: Any) -> datetime:
    dt = v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def local(v: Any) -> datetime:
    return parse_iso(v).astimezone(STORE_TZ)


def t12(v: Any) -> str:
    """'2:20 PM' in store time."""
    if not v:
        return "n/a"
    return local(v).strftime("%I:%M %p").lstrip("0")


def day_t12(v: Any) -> str:
    """'Fri Nov 27, 2:20 PM' in store time."""
    if not v:
        return "n/a"
    d = local(v)
    return f"{d.strftime('%a %b')} {d.day}, {t12(v)}"


def clock_label(v: Any) -> str:
    """'Friday, November 27 at 1:55 PM' in store time."""
    d = local(v)
    return f"{d.strftime('%A, %B')} {d.day} at {t12(v)}"


def window(a: Any, b: Any) -> str:
    if not a or not b:
        return "n/a"
    return f"{t12(a)}-{t12(b)}"


def minutes_between(a: Any, b: Any) -> int:
    return round((parse_iso(b) - parse_iso(a)).total_seconds() / 60)


from backend.app.runtime.format_util import duration_minutes  # noqa: E402,F401  (single implementation)


def money(v: Any) -> str:
    try:
        return f"${float(v):,.2f}".replace(".00", "")
    except (TypeError, ValueError):
        return "n/a"


def jsonable(v: Any) -> Any:
    """Make a DB value safe + readable for the model: datetimes become store-local labels."""
    if isinstance(v, datetime):
        return day_t12(v)
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v
