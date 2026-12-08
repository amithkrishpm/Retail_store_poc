"""Export the demo database baseline as JSON for the frontend mock API.

The mock API (frontend/src/mocks) serves the /api/v1 contract from this snapshot until the FastAPI
backend exists, so the UI renders real records instead of invented ones. Customer PII is not exported.

Usage:  python scripts/export_frontend_snapshot.py
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import REPO_ROOT, get_conn  # noqa: E402

OUT = REPO_ROOT / "frontend" / "src" / "mocks" / "data" / "snapshot.json"

QUERIES: dict[str, str] = {
    "store": "SELECT store_id, store_name, timezone, city, state FROM stores",
    "zones": "SELECT zone_id, zone_name, zone_type FROM store_zones ORDER BY zone_id",
    "employees": "SELECT employee_id, display_name, first_name, role, employment_type, email FROM roster_employees ORDER BY employee_id",
    "skills": "SELECT employee_id, skill_code, skill_name, proficiency, certified_on, cert_expires FROM employee_skills ORDER BY employee_id, skill_code",
    "roster": (
        "SELECT assignment_id, shift_id, employee_id, role_during_shift, zone_id, planned_start, planned_end, "
        "break_start, break_end, status, available_minutes FROM roster_shift_assignments ORDER BY assignment_id"
    ),
    "buckets": "SELECT bucket_id, bucket_name FROM task_board_buckets ORDER BY order_hint",
    "tasks": (
        "SELECT task_id, bucket_id, title, description, status, priority, original_priority, estimated_duration_minutes, "
        "required_staff_count, is_deferrable, zone_id, assigned_to, original_due_at, due_at, planned_start_at, planned_end_at, "
        "source_type, source_reference_id, checklist_json, sop_id, sop_version_id, plan_revision FROM task_board_tasks ORDER BY task_id"
    ),
    "task_assignments": (
        "SELECT task_assignment_id, task_id, employee_id, assignment_role, planned_start_at, planned_end_at, "
        "assignment_state, plan_revision FROM task_assignments ORDER BY task_assignment_id"
    ),
    "skill_requirements": (
        "SELECT task_id, skill_code, min_proficiency, require_valid_cert, required_count FROM task_skill_requirements ORDER BY task_id"
    ),
    "shipments": (
        "SELECT shipment_header_id, shipment_nbr, vendor_name, status, expected_receipt_date, actual_arrival_date, "
        "carrier_code, total_cases, total_units, dock_door, processing_status FROM rcv_shipment_headers ORDER BY shipment_header_id"
    ),
    "pickups": (
        "SELECT f.fulfillment_order_id, o.order_name, f.status, f.fulfill_by, f.pickup_ready_at, o.order_total "
        "FROM oms_fulfillment_orders f JOIN oms_orders o USING (order_id, store_id) "
        "WHERE f.delivery_method_type = 'pickup' ORDER BY f.fulfill_by, f.fulfillment_order_id"
    ),
    "pickup_lines": (
        "SELECT l.fulfillment_order_id, l.sku, l.product_title, l.variant_title, l.quantity, l.unit_price "
        "FROM oms_order_line_items l "
        "JOIN oms_fulfillment_orders f ON f.fulfillment_order_id = l.fulfillment_order_id "
        "WHERE f.delivery_method_type = 'pickup' ORDER BY l.fulfillment_order_id, l.line_item_id"
    ),
    "inventory": (
        "SELECT i.sku, p.title, p.department, p.parent_style, p.brand AS brand_name, "
        "p.unit_retail_price AS retail_price, i.zone_id, i.sellable_on_hand, i.active_reserved_sellable, "
        "i.available_to_promise "
        "FROM store_inventory i JOIN product_master p USING (product_id) ORDER BY i.sku"
    ),
    "sop_documents": (
        "SELECT version_id, sop_id, title, process_area, document_status, applicable_roles, effective_date FROM sop_documents ORDER BY sop_id"
    ),
    "sop_sections": (
        "SELECT section_id, sop_id, version_id, section_anchor, section_title, body_text, order_index FROM sop_sections "
        "ORDER BY version_id, order_index"
    ),
    "rules": (
        "SELECT rule_id, rule_name, rule_description, rule_type, is_hard_constraint, policy_version, priority_order "
        "FROM task_rules ORDER BY rule_id"
    ),
    "heartbeats": "SELECT source_system, last_observed_at, freshness_threshold_minutes FROM source_heartbeats ORDER BY source_system",
    "clock": "SELECT logical_now, mode, snapshot_version FROM demo_clock",
    "users": "SELECT u.user_id, u.employee_id, u.app_role, u.is_demo_admin FROM app_users u ORDER BY u.employee_id",
}


def _jsonable(v):
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def export() -> dict:
    data: dict = {}
    with get_conn() as conn, conn.cursor() as cur:
        for key, sql in QUERIES.items():
            cur.execute(sql)
            cols = [d.name for d in cur.description]
            data[key] = [{c: _jsonable(v) for c, v in zip(cols, row)} for row in cur.fetchall()]
    data["store"] = data["store"][0]
    data["clock"] = data["clock"][0]
    return data


if __name__ == "__main__":
    snapshot = export()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}: " + ", ".join(f"{k}={len(v) if isinstance(v, list) else 1}" for k, v in snapshot.items()))
