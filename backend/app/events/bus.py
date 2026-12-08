"""In-process pub/sub for SSE."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, AsyncIterator

_subscribers: dict[int, asyncio.Queue] = {}
_next_id = 0


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def publish(kind: str, payload: dict[str, Any] | None = None) -> None:
    evt = {"kind": kind, "at": _now_iso(), "payload": payload or {}}
    for q in list(_subscribers.values()):
        try:
            q.put_nowait(evt)
        except asyncio.QueueFull:
            pass


def subscribe() -> tuple[int, asyncio.Queue]:
    global _next_id
    _next_id += 1
    q: asyncio.Queue = asyncio.Queue(maxsize=64)
    _subscribers[_next_id] = q
    return _next_id, q


def unsubscribe(sub_id: int) -> None:
    _subscribers.pop(sub_id, None)