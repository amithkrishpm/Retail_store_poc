"""Global runtime store with transact + SSE emit."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Callable, TypeVar

from backend.app.events import bus
from backend.app.runtime import persist
from backend.app.runtime.snapshot import load_snapshot_from_db
from backend.app.runtime.state import RuntimeState, fresh_state, load_scenarios

T = TypeVar("T")
_log = logging.getLogger(__name__)

_lock = threading.RLock()
_state: RuntimeState | None = None


def _load_snapshot() -> dict[str, Any]:
    try:
        return load_snapshot_from_db()
    except Exception:
        # Never swallow this quietly: the fallback is stale demo data, not the live database.
        _log.exception("Snapshot load from PostgreSQL FAILED - falling back to the bundled mock snapshot (data is NOT live)")
        snap_path = (
            Path(__file__).resolve().parent.parent.parent.parent
            / "frontend"
            / "src"
            / "mocks"
            / "data"
            / "snapshot.json"
        )
        return json.loads(snap_path.read_text(encoding="utf-8"))


def load() -> RuntimeState:
    global _state
    with _lock:
        if _state is not None:
            return _state
    snapshot = _load_snapshot()
    scenarios = load_scenarios()
    with _lock:
        if _state is None:
            _state = fresh_state(snapshot, scenarios)
        return _state


def reset_state(keep_flags: dict[str, bool] | None = None) -> RuntimeState:
    global _state
    snapshot = _load_snapshot()
    scenarios = load_scenarios()
    with _lock:
        _state = fresh_state(snapshot, scenarios)
        if keep_flags:
            _state.flags.update(keep_flags)
        return _state


def transact(fn: Callable[[RuntimeState, Callable[..., None]], T]) -> T:
    with _lock:
        state = load()
        queued: list[tuple[str, dict[str, Any]]] = []

        def emit(kind: str, payload: dict[str, Any] | None = None) -> None:
            queued.append((kind, payload or {}))

        result = fn(state, emit)
        persist.flush(state)
        for kind, payload in queued:
            bus.publish(kind, payload)
        return result