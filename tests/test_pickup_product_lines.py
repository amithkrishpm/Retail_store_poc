"""Pickup list exposes OMS product titles and same-style substitute SKUs when applicable."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.clock import ClockState
from backend.app.runtime.pickups import enrich_pickup_row, pickup_task
from backend.app.runtime.state import RuntimeState


def _state_from_snapshot() -> RuntimeState:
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


def test_at_risk_pickups_show_product_and_substitute():
    s = _state_from_snapshot()
    targets = {"#10047", "#10048"}
    for order in s.snapshot["pickups"]:
        if order["order_name"] not in targets:
            continue
        t = pickup_task(s, order["order_name"], order["fulfillment_order_id"])
        meta = enrich_pickup_row(s, order, task=t)
        assert meta["product_line"], order["order_name"]
        assert meta["sku"]
    air = enrich_pickup_row(
        s,
        next(o for o in s.snapshot["pickups"] if o["order_name"] == "#10047"),
        task=pickup_task(s, "#10047", 6001000010017),
    )
    assert air["product_line"] == "Apple AirPods Pro 2nd Gen USB-C"
    assert air["substitute_sku"] is None
    assert air["substitute_product_line"] is None
    buds = enrich_pickup_row(
        s,
        next(o for o in s.snapshot["pickups"] if o["order_name"] == "#10048"),
        task=pickup_task(s, "#10048", 6001000010018),
    )
    assert buds["product_line"] == "Samsung Galaxy Buds3 Pro Silver"
    assert buds["substitute_sku"] == "SMG-GBUDS3-PRO-GRY"
    assert buds["substitute_product_line"] == "Samsung Galaxy Buds3 Pro Graphite"