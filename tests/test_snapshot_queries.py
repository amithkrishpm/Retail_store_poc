"""Every runtime snapshot query must run against the real schema.

A bad column used to be swallowed by the mock-snapshot fallback, so the live app silently ran on stale data.
"""

from __future__ import annotations

import pytest

from backend.app.runtime.snapshot import QUERIES


def _conn():
    try:
        from backend.app.database import get_conn

        return get_conn()
    except Exception as exc:  # pragma: no cover - no DB in this environment
        pytest.skip(f"database not available: {exc}")


@pytest.mark.parametrize("key", sorted(QUERIES))
def test_snapshot_query_runs(key: str):
    try:
        with _conn() as conn:
            with conn.cursor() as cur:
                cur.execute(QUERIES[key])
                cur.fetchall()
    except Exception as exc:
        text = str(exc).lower()
        if "connect" in text or "password" in text or "authentication" in text or "refused" in text:
            pytest.skip(f"database not reachable: {type(exc).__name__}")
        raise
