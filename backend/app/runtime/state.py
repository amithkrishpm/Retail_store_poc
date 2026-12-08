"""In-memory runtime state (mirrors frontend mocks/db.ts)."""

from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.app.clock import ClockState

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SCENARIOS_PATH = REPO_ROOT / "frontend" / "src" / "mocks" / "data" / "scenarios.json"


def load_scenarios() -> dict[str, Any]:
    return json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))


@dataclass
class RuntimeState:
    snapshot: dict[str, Any]
    scenarios: dict[str, Any]
    tasks: list[dict[str, Any]]
    shipments: list[dict[str, Any]]
    heartbeats: list[dict[str, Any]]
    clock: ClockState
    plan_revision: int = 1
    publications: list[dict[str, Any]] = field(default_factory=list)
    plan_acks: dict[str, int] = field(default_factory=dict)
    situations: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    proposals: list[dict[str, Any]] = field(default_factory=list)
    blockers: list[dict[str, Any]] = field(default_factory=list)
    notifications: list[dict[str, Any]] = field(default_factory=list)
    audit: list[dict[str, Any]] = field(default_factory=list)
    executed: list[dict[str, Any]] = field(default_factory=list)
    rule_executions: list[dict[str, Any]] = field(default_factory=list)
    flags: dict[str, bool] = field(default_factory=dict)
    lumix_degraded: bool = False
    stale_feed: str | None = None
    idempotency: dict[str, str] = field(default_factory=dict)
    seq: int = 1

    def logical_now(self) -> str:
        return self.clock.logical_now()

    def logical_ms(self) -> int:
        return self.clock.logical_ms()

    def next_id(self, prefix: str) -> str:
        self.seq += 1
        return f"{prefix}-{self.seq:04d}"


def fresh_state(snapshot: dict[str, Any], scenarios: dict[str, Any] | None = None) -> RuntimeState:
    scenarios = scenarios or load_scenarios()
    snap = copy.deepcopy(snapshot)
    clk = snap["clock"]
    return RuntimeState(
        snapshot=snap,
        scenarios=scenarios,
        tasks=copy.deepcopy(snap["tasks"]),
        shipments=copy.deepcopy(snap["shipments"]),
        heartbeats=copy.deepcopy(snap["heartbeats"]),
        clock=ClockState(
            anchor_logical=clk["logical_now"],
            anchor_wall=time.time() * 1000,
            mode="paused",
            snapshot_version=int(clk["snapshot_version"]),
        ),
    )