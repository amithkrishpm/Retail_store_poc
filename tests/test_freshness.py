"""Source heartbeat freshness tracks the logical store clock."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from backend.app.runtime.heartbeats import touch_heartbeats
from backend.app.runtime.state import fresh_state, load_scenarios
from backend.app.runtime.views import freshness_view


def _state():
    root = Path(__file__).resolve().parents[1]
    snap = json.loads((root / "frontend" / "src" / "mocks" / "data" / "snapshot.json").read_text(encoding="utf-8"))
    s = fresh_state(snap, load_scenarios())
    s.clock.mode = "running"
    s.clock.anchor_wall = time.time() * 1000 - 60 * 60_000
    return s


def _old_iso(minutes: int) -> str:
    t = datetime.now(timezone.utc).timestamp() - minutes * 60
    return datetime.fromtimestamp(t, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def test_feeds_stay_fresh_after_logical_clock_advances():
    s = _state()
    for h in s.heartbeats:
        h["last_observed_at"] = _old_iso(90)
    touch_heartbeats(s)
    view = freshness_view(s)
    assert view["all_fresh"] is True


def test_stale_feed_drill_marks_one_source_stale():
    s = _state()
    target = "oms_shopify"
    for h in s.heartbeats:
        h["last_observed_at"] = _old_iso(90)
    s.stale_feed = target
    touch_heartbeats(s)
    view = freshness_view(s)
    stale = [f for f in view["feeds"] if f["is_stale"]]
    assert len(stale) == 1
    assert stale[0]["source_system"] == target