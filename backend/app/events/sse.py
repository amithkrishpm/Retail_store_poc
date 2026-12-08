from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

from backend.app.events import bus

router = APIRouter(tags=["stream"])

STREAM_KINDS = (
    "situation_updated",
    "proposal_ready",
    "plan_published",
    "info_requested",
    "blocker_raised",
    "clock",
    "freshness",
    "reset",
)


@router.get("/stream")
async def stream(request: Request):
    async def gen():
        sub_id, queue = bus.subscribe()
        try:
            yield {"event": "ping", "data": "{}"}
            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=25.0)
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    continue
                kind = evt["kind"]
                if kind not in STREAM_KINDS:
                    continue
                yield {"event": kind, "data": json.dumps(evt.get("payload") or {})}
        finally:
            bus.unsubscribe(sub_id)

    return EventSourceResponse(gen())