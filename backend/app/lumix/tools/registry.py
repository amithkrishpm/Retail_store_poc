"""Tool registry: runs live-state tools (RuntimeState) and database tools (evidence.* views).

`run_tools(plan, state, ctx)` executes a list of (tool_id, args) and returns one result dict per tool:
    {tool_id, source, source_label, facts: [str], data, error?}
A failing tool never breaks the others.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.app.database import get_lumix_conn
from backend.app.lumix.tools import db_tools, live
from backend.app.lumix.tools.catalog import TOOL_BY_ID, TOOLS
from backend.app.runtime.state import RuntimeState

log = logging.getLogger(__name__)


def list_tool_ids() -> list[str]:
    return [t.id for t in TOOLS]


def run_tools(plan: list[tuple[str, dict[str, Any]]], state: RuntimeState, ctx: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    conn_cm = None
    conn = None
    try:
        for tool_id, args in plan:
            spec = TOOL_BY_ID.get(tool_id)
            if spec is None:
                continue
            base = {"tool_id": tool_id, "source": tool_id, "source_label": spec.source_label, "kind": spec.kind}
            try:
                if spec.kind == "live":
                    data, facts = live.IMPL[tool_id](state, args or {}, ctx)
                else:
                    if conn is None:
                        conn_cm = get_lumix_conn()
                        conn = conn_cm.__enter__()
                    try:
                        with conn.cursor() as cur:
                            data, facts = db_tools.IMPL[tool_id](cur, args or {}, ctx)
                    except Exception:
                        conn.rollback()
                        raise
                results.append({**base, "facts": facts, "data": data})
            except Exception as exc:  # noqa: BLE001 - one tool must not break the answer
                log.exception("lumix tool %s failed", tool_id)
                results.append({**base, "facts": [], "data": None, "error": f"{type(exc).__name__}: {exc}"})
    finally:
        if conn_cm is not None:
            try:
                conn_cm.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                pass
    return results
