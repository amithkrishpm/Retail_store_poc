"""Print sample rows from key tables (read-only inspection for planning)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_conn  # noqa: E402

QUERIES = {
    "stores": "SELECT * FROM stores",
    "store_zones": "SELECT zone_id, zone_name, zone_type FROM store_zones ORDER BY 1",
    "roster_employees": "SELECT employee_id, display_name, role, employment_type, hire_date FROM roster_employees ORDER BY 1",
    "roster_shifts": "SELECT * FROM roster_shifts ORDER BY 1",
    "roster_shift_assignments": "SELECT employee_id, role_during_shift, zone_id, planned_start, planned_end, status FROM roster_shift_assignments ORDER BY 1",
    "employee_skills": "SELECT employee_id, skill_code, proficiency FROM employee_skills ORDER BY 1,2 LIMIT 12",
    "task_board_tasks": "SELECT task_id, title, status, priority, zone_id, assigned_to, due_at, sop_id FROM task_board_tasks ORDER BY 1",
    "task_rules": "SELECT rule_id, rule_name, rule_type, is_hard_constraint FROM task_rules ORDER BY 1",
    "rcv_shipment_headers": "SELECT shipment_nbr, vendor_name, status, expected_receipt_date, total_cases, dock_door FROM rcv_shipment_headers",
    "oms_orders": "SELECT order_id, order_name, financial_status, order_total FROM oms_orders ORDER BY 1 LIMIT 6",
    "oms_fulfillment_orders": "SELECT fulfillment_order_id, status, delivery_method_type, fulfill_by FROM oms_fulfillment_orders ORDER BY 1 LIMIT 6",
    "product_master": "SELECT product_id, sku, title, department, unit_price FROM product_master ORDER BY 1 LIMIT 8",
    "store_inventory": "SELECT sku, zone_id, sellable_on_hand, active_reserved_sellable, available_to_promise FROM store_inventory ORDER BY 1 LIMIT 8",
    "sop_documents": "SELECT sop_id, version_id, title, process_area, document_status FROM sop_documents",
    "sop_sections": "SELECT sop_id, section_anchor, section_title, left(body_text,70) AS body FROM sop_sections ORDER BY sop_id, order_index LIMIT 22",
    "source_heartbeats": "SELECT * FROM source_heartbeats",
    "app_users": "SELECT user_id, employee_id, app_role, is_demo_admin FROM app_users ORDER BY 1",
    "notifications": "SELECT * FROM notifications",
    "lumix_interactions": "SELECT interaction_id, asked_by, role, left(question,60) q, status FROM lumix_interactions",
    "shift_publications": "SELECT * FROM shift_publications",
}


def main() -> None:
    with get_conn(autocommit=True) as c:
        cur = c.cursor()
        for name, sql in QUERIES.items():
            print(f"\n=== {name} ===")
            try:
                cur.execute(sql)
            except Exception as exc:  # noqa: BLE001
                print("ERR", str(exc).split("\n")[0])
                c.rollback()
                continue
            cols = [d.name for d in cur.description]
            print(" | ".join(cols))
            for row in cur.fetchall():
                print(" | ".join(str(v)[:38] for v in row))


if __name__ == "__main__":
    main()
