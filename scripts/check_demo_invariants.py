"""G0: golden late-truck / 8-pickup demo invariants (run after reset or seed changes)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from backend.app.config import get_settings
from psycopg import connect

STORE = "Store-04"
GOLDEN_PICKUP_FO_IDS = [
    "6001000010011",
    "6001000010012",
    "6001000010013",
    "6001000010014",
    "6001000010015",
    "6001000010016",
    "6001000010017",
    "6001000010018",
]
GOLDEN_PICKUP_TASKS = [f"TSK-PU-{i:03d}" for i in range(1, 9)]
PICKUP_DUE_UTC = "2026-11-27 19:20:00+00:00"


def fail(msg: str) -> None:
    print(f"  FAIL {msg}")
    raise SystemExit(1)


def ok(msg: str) -> None:
    print(f"  OK   {msg}")


def main() -> int:
    dsn = get_settings().store_app_dsn()
    print("G0 golden invariants")
    with connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM oms_fulfillment_orders f "
                "WHERE f.store_id = %s AND f.delivery_method_type = 'pickup' AND f.status = 'open' "
                "AND f.fulfill_by = %s::timestamptz",
                (STORE, PICKUP_DUE_UTC),
            )
            n = cur.fetchone()[0]
            if n != 8:
                fail(f"expected 8 open urgent pickups due {PICKUP_DUE_UTC}, got {n}")
            ok("8 open pickup orders due 14:20 ET")

            cur.execute(
                "SELECT task_id FROM task_board_tasks WHERE task_id = ANY(%s) ORDER BY 1",
                (GOLDEN_PICKUP_TASKS,),
            )
            tasks = [r[0] for r in cur.fetchall()]
            if tasks != GOLDEN_PICKUP_TASKS:
                fail(f"missing pickup tasks: {set(GOLDEN_PICKUP_TASKS) - set(tasks)}")

            cur.execute(
                "SELECT estimated_duration_minutes, required_staff_count, is_deferrable "
                "FROM task_board_tasks WHERE task_id = ANY(%s)",
                (GOLDEN_PICKUP_TASKS,),
            )
            for dur, staff, defer in cur.fetchall():
                if dur != 4 or staff != 1 or defer:
                    fail("pickup task duration/staff/deferrable changed")
            ok("pickup tasks 4 min, 1 staff, not deferrable")

            cur.execute(
                "SELECT task_id, status, assigned_to, source_reference_id FROM task_board_tasks "
                "WHERE task_id = 'TSK-RCV-003'"
            )
            row = cur.fetchone()
            if not row or row[2] != "EMP-04-004" or row[1] not in ("not_started", "in_progress"):
                fail(f"TSK-RCV-003 unexpected: {row}")
            ok(f"TSK-RCV-003 {row[1]}, Marcus assigned")

            cur.execute(
                "SELECT shipment_nbr, status FROM rcv_shipment_headers WHERE shipment_nbr = 'ASN-2026-11-27-003'"
            )
            asn = cur.fetchone()
            if not asn or asn[1] not in ("in_transit", "at_dock", "in_receiving"):
                fail(f"ASN-003 status unexpected: {asn}")
            ok("ASN-2026-11-27-003 present")

            cur.execute(
                "SELECT is_deferrable, assigned_to FROM task_board_tasks WHERE task_id = 'TSK-FLR-010'"
            )
            flr = cur.fetchone()
            if not flr or not flr[0] or flr[1] != "EMP-04-006":
                fail(f"TSK-FLR-010 deferrable flex task unexpected: {flr}")
            ok("TSK-FLR-010 deferrable, David Kim")

            cur.execute(
                "SELECT r.rule_id FROM task_rules r WHERE r.rule_id = 'RULE-001' AND r.is_hard_constraint"
            )
            if not cur.fetchone():
                fail("RULE-001 missing")
            ok("RULE-001 hard constraint")

            for fo in GOLDEN_PICKUP_FO_IDS:
                cur.execute(
                    "SELECT li.sku, i.available_to_promise, i.active_reserved_sellable "
                    "FROM oms_order_line_items li "
                    "JOIN store_inventory i ON i.sku = li.sku AND i.store_id = li.store_id "
                    "WHERE li.fulfillment_order_id = %s",
                    (int(fo),),
                )
                for sku, atp, res in cur.fetchall():
                    if atp is not None and atp < 1:
                        fail(f"golden order {fo} SKU {sku} ATP={atp}")
            ok("golden pickup SKUs ATP >= 1")

    print("G0 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())