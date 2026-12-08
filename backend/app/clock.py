"""Demo clock: read/write with running-mode interpolation."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal


def _ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def _iso_from_ms(t: int) -> str:
    return datetime.fromtimestamp(t / 1000, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class ClockState:
    anchor_logical: str
    anchor_wall: float
    mode: Literal["paused", "running", "replay"]
    snapshot_version: int

    def logical_now(self) -> str:
        if self.mode != "running":
            return self.anchor_logical
        elapsed = (time.time() * 1000) - self.anchor_wall
        t = _ms(self.anchor_logical) + elapsed
        return _iso_from_ms(int(t // 1000) * 1000)

    def logical_ms(self) -> int:
        return _ms(self.logical_now())

    def set_mode(self, mode: Literal["paused", "running"]) -> None:
        now = self.logical_now()
        self.anchor_logical = now
        self.anchor_wall = time.time() * 1000
        self.mode = mode

    def set_anchor(self, at: str, mode: Literal["paused", "running", "replay"] | None = None) -> None:
        self.anchor_logical = at
        self.anchor_wall = time.time() * 1000
        if mode is not None:
            self.mode = mode

    def to_api(self, *, timezone_label: str, demo_mode: bool) -> dict[str, Any]:
        return {
            "logical_now": self.logical_now(),
            "mode": "running" if self.mode == "running" else "paused",
            "snapshot_version": self.snapshot_version,
            "timezone": timezone_label,
            "demo_mode": demo_mode,
        }