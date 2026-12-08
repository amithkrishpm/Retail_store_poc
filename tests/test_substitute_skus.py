"""Same parent_style variants only — not any same-brand/price SKU."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.clock import ClockState
from backend.app.runtime.replan import substitute_skus_for_sku
from backend.app.runtime.state import RuntimeState


def _state() -> RuntimeState:
    snap = json.loads((Path(__file__).resolve().parents[1] / "frontend/src/mocks/data/snapshot.json").read_text(encoding="utf-8"))
    row = snap["clock"][0] if isinstance(snap["clock"], list) else snap["clock"]
    clock = ClockState(
        anchor_logical=row["logical_now"],
        anchor_wall=0.0,
        mode=row.get("mode", "paused"),
        snapshot_version=int(row.get("snapshot_version", 1)),
    )
    return RuntimeState(
        snapshot=snap,
        scenarios={},
        tasks=snap["tasks"],
        shipments=snap.get("shipments", []),
        heartbeats=snap.get("heartbeats", []),
        clock=clock,
    )


def test_airpods_have_no_same_style_variant():
    assert substitute_skus_for_sku(_state(), "APL-AIRPOD-PRO2") == []


def test_galaxy_buds_color_variant():
    assert substitute_skus_for_sku(_state(), "SMG-GBUDS3-PRO-SLV") == ["SMG-GBUDS3-PRO-GRY"]


def test_ipad_color_variant_both_ways():
    s = _state()
    assert "APL-IPAD-AIR-256-BLU" in substitute_skus_for_sku(s, "APL-IPAD-AIR-256-BLK")
    assert "APL-IPAD-AIR-256-BLK" in substitute_skus_for_sku(s, "APL-IPAD-AIR-256-BLU")