"""Keep source-feed freshness aligned with the store clock (except during a stale-feed drill).

Updates are in-memory on ``RuntimeState`` only. ``store_app`` may SELECT ``source_heartbeats``
but not UPDATE (see migrations/007_roles_and_grants.sql); replay/reset re-seeds via ``store_ingest``.
"""

from __future__ import annotations

from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState


def touch_heartbeats(state: RuntimeState) -> None:
    """Refresh feed observation times to logical now so feeds do not go stale while the clock runs."""
    now = state.logical_now()
    frozen = state.stale_feed
    for h in state.heartbeats:
        if frozen and h["source_system"] == frozen:
            continue
        h["last_observed_at"] = now