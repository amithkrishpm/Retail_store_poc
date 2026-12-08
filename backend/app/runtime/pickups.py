"""Pickup catalog helpers (product lines + substitute SKUs aligned with blocker replan)."""

from __future__ import annotations

import re
from typing import Any

from backend.app.runtime.engine import RuntimeState, task_assignees
from backend.app.runtime.replan import substitute_skus_for_sku


def pickup_line(state: RuntimeState, fulfillment_order_id: str | int) -> dict[str, Any] | None:
    fid = str(fulfillment_order_id)
    lines = state.snapshot.get("pickup_lines") or []
    return next((ln for ln in lines if str(ln.get("fulfillment_order_id")) == fid), None)


def pickup_task(state: RuntimeState, order_name: str, fulfillment_order_id: str | int) -> dict[str, Any] | None:
    fid = str(fulfillment_order_id)
    t = next((x for x in state.tasks if str(x.get("source_reference_id") or "") == fid), None)
    if t:
        return t
    hint = order_name.lstrip("#").strip()
    return next((x for x in state.tasks if hint and hint in str(x.get("title") or "")), None)


def product_title_from_task(task: dict[str, Any] | None) -> str | None:
    if not task:
        return None
    desc = task.get("description") or ""
    m = re.search(r"Pick\s+\d+x\s+(.+?)\s+\(", desc, re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"Pick\s+\d+x\s+(.+?)\s+and\s+stage", desc, re.I)
    if m:
        return m.group(1).strip()
    title = str(task.get("title") or "")
    if title.startswith("BOPIS Pick & Stage "):
        return title.replace("BOPIS Pick & Stage ", "").strip()
    return title or None


def inventory_title(state: RuntimeState, sku: str) -> str | None:
    row = next((i for i in state.snapshot.get("inventory", []) if i.get("sku") == sku), None)
    return row.get("title") if row else None


def enrich_pickup_row(state: RuntimeState, order: dict[str, Any], *, task: dict[str, Any] | None) -> dict[str, Any]:
    line = pickup_line(state, order["fulfillment_order_id"])
    sku = (line or {}).get("sku")
    product_line = (line or {}).get("product_title") or product_title_from_task(task)
    if not sku and task:
        m = re.search(r"\(([A-Z0-9-]+)\)", task.get("description") or "")
        if m:
            sku = m.group(1)
    subs = substitute_skus_for_sku(state, sku) if sku else []
    sub_sku = subs[0] if subs else None
    sub_title = inventory_title(state, sub_sku) if sub_sku else None
    assignee = None
    if task:
        primary = task.get("assigned_to") or (task_assignees(state, task)[0] if task_assignees(state, task) else None)
        if primary:
            from backend.app.runtime import engine

            assignee = (engine.employee(state, primary) or {}).get("display_name")
    return {
        "sku": sku,
        "product_line": product_line,
        "variant_line": (line or {}).get("variant_title"),
        "substitute_sku": sub_sku,
        "substitute_product_line": sub_title,
        "assignee_name": assignee,
        "task_description": (task or {}).get("description"),
    }