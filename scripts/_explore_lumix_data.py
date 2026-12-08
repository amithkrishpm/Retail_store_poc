"""Read-only exploration helper (no writes)."""
import json

from backend.app.database import get_lumix_conn
from backend.app.runtime import store

with get_lumix_conn() as c, c.cursor() as cur:
    cur.execute(
        "select order_name, fulfillment_state, fulfill_by, order_total, ordered_at "
        "from evidence.v_orders where delivery_method_type='pickup' order by fulfill_by, order_name"
    )
    for r in cur.fetchall():
        print(r["order_name"], r["fulfillment_state"], r["fulfill_by"], r["order_total"], r["ordered_at"])
    cur.execute("select * from evidence.v_clock")
    print(cur.fetchone())

s = store.load()
print([(t["task_id"], t["title"], t["status"], t["due_at"], t["source_reference_id"]) for t in s.tasks if t["bucket_id"] == "BKT-PICKUP"])
print(json.dumps(s.snapshot["rules"][:2], default=str)[:700])
print([(e["employee_id"], e["display_name"]) for e in s.snapshot["employees"]][:8])
print(s.snapshot["task_assignments"][:3])
print(s.snapshot["buckets"])
