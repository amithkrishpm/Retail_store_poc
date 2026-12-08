"""Read-only probes used for the LumiX knowledge-store plan."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_conn  # noqa: E402

QUERIES = {
    "who holds special skills": (
        "SELECT s.skill_code, s.employee_id, e.display_name, s.proficiency, s.cert_expires "
        "FROM employee_skills s JOIN roster_employees e USING (employee_id) "
        "WHERE s.skill_code IN ('FORKLIFT','LOSS_PREVENTION','ELECTRONICS','VISUAL_MERCH','PICKUP') ORDER BY 1,2"
    ),
    "pickup tasks -> source/order linkage": (
        "SELECT task_id, source_type, source_reference_id, is_deferrable, estimated_duration_minutes, "
        "required_staff_count, assigned_to FROM task_board_tasks ORDER BY task_id"
    ),
    "source registry sample": "SELECT source_type, source_reference_id, store_id FROM source_reference_registry ORDER BY 1,2",
    "fulfillment -> order names": (
        "SELECT f.fulfillment_order_id, o.order_name, o.native_order_id, f.status, f.fulfill_by, l.sku, o.order_total "
        "FROM oms_fulfillment_orders f JOIN oms_orders o USING (order_id, store_id) "
        "JOIN oms_order_line_items l USING (fulfillment_order_id, order_id, store_id) ORDER BY f.fulfillment_order_id"
    ),
    "inventory below reorder / zero": (
        "SELECT sku, available_to_promise, reorder_point FROM store_inventory WHERE available_to_promise <= reorder_point"
    ),
}


def main() -> None:
    with get_conn(autocommit=True) as c:
        cur = c.cursor()
        for name, q in QUERIES.items():
            print(f"\n--- {name}")
            try:
                cur.execute(q)
                cols = [d.name for d in cur.description]
                print(" | ".join(cols))
                for row in cur.fetchall():
                    print(" | ".join(str(v)[:34] for v in row))
            except Exception as exc:  # noqa: BLE001
                print("ERR", str(exc)[:160])


if __name__ == "__main__":
    main()
