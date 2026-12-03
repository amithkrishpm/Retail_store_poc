"""
Source Adapter and Ingestion Engine for Store Operations POC (Phase 1).
Validates, maps native identifiers to canonical IDs, records version history, and populates PostgreSQL.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.db import PgConnection, get_conn
from src.sop_parser import parse_sop_markdown

REPO_ROOT = Path(__file__).resolve().parent.parent
MASTER_DIR = REPO_ROOT / "master_data"
FIXTURES_DIR = REPO_ROOT / "source_fixtures"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _available_minutes(sa: dict[str, Any]) -> int:
    """Shift length minus the (unpaid) break, derived rather than hard-coded."""
    start, end = datetime.fromisoformat(sa["start"]), datetime.fromisoformat(sa["end"])
    minutes = int((end - start).total_seconds() // 60)
    if sa.get("break_start") and sa.get("break_end"):
        minutes -= int((datetime.fromisoformat(sa["break_end"]) - datetime.fromisoformat(sa["break_start"])).total_seconds() // 60)
    return minutes


def ingest_baseline(conn: PgConnection) -> dict[str, int]:
    """Ingest reference master data and baseline shift state."""
    counts = {}

    with conn.cursor() as cur:
        # 1. Store
        st = load_json(MASTER_DIR / "store.json")
        cur.execute(
            """
            INSERT INTO stores (
                store_id, store_name, timezone, address_line1, city, state, zip,
                store_type, operating_open_time, operating_close_time, trading_open_time, trading_close_time, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (store_id) DO UPDATE SET store_name = EXCLUDED.store_name;
            """,
            (
                st["store_id"], st["store_name"], st["timezone"], st["address_line1"],
                st["city"], st["state"], st["zip"], st["store_type"],
                st["operating_open_time"], st["operating_close_time"],
                st["trading_open_time"], st["trading_close_time"], st["created_at"]
            )
        )
        counts["stores"] = 1

        # 2. Zones
        zones = load_json(MASTER_DIR / "store_zones.json")
        for z in zones:
            cur.execute(
                """
                INSERT INTO store_zones (zone_id, store_id, zone_name, zone_type, capacity_staff)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (zone_id) DO NOTHING;
                """,
                (z["zone_id"], st["store_id"], z["zone_name"], z["zone_type"], z["capacity_staff"])
            )
        counts["store_zones"] = len(zones)

        # 3. Product Master
        products = load_json(MASTER_DIR / "products.json")
        for p in products:
            cur.execute(
                """
                INSERT INTO product_master (
                    product_id, canonical_sku, parent_style, title, brand, department,
                    color, size_label, base_uom, unit_cost, unit_retail_price, gtin, is_active, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (product_id) DO NOTHING;
                """,
                (
                    p["product_id"], p["canonical_sku"], p["parent_style"], p["title"],
                    p["brand"], p["department"], p["color"], p["size_label"],
                    p["base_uom"], p["unit_cost"], p["unit_retail_price"], p["gtin"],
                    p["is_active"], p["created_at"]
                )
            )
        counts["product_master"] = len(products)

        # 4. UOM Conversions
        conversions = load_json(MASTER_DIR / "uom_conversions.json")
        for c in conversions:
            cur.execute(
                """
                INSERT INTO product_uom_conversion (product_id, source_uom, base_uom, multiplier, effective_from)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (product_id, source_uom, effective_from) DO NOTHING;
                """,
                (c["product_id"], c["source_uom"], c["base_uom"], c["multiplier"], c["effective_from"])
            )
        counts["product_uom_conversion"] = len(conversions)

        # 5. Entity Mappings
        mappings = load_json(MASTER_DIR / "entity_mappings.json")
        for m in mappings:
            cur.execute(
                """
                INSERT INTO source_entity_mapping (
                    source_system, entity_type, native_id, scope_key, canonical_id, effective_from, is_active
                ) VALUES (%s, %s, %s, %s, %s, NOW(), TRUE)
                ON CONFLICT DO NOTHING;
                """,
                (m["source_system"], m["entity_type"], m["native_id"], m["scope_key"], m["canonical_id"])
            )
        counts["source_entity_mapping"] = len(mappings)

        # 6. Employees & Skills
        employees = load_json(FIXTURES_DIR / "roster_employees.json")
        for e in employees:
            cur.execute(
                """
                INSERT INTO roster_employees (
                    employee_id, store_id, first_name, last_name, display_name, email,
                    phone, role, employment_type, max_weekly_minutes, hire_date, is_active, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (employee_id) DO NOTHING;
                """,
                (
                    e["id"], st["store_id"], e["first"], e["last"],
                    f"{e['first']} {e['last']}", f"{e['first'].lower()}.{e['last'].lower()}@example.invalid",
                    "+15551234567", e["role"], "full_time" if e["max_h"] >= 35 else "part_time",
                    e["max_h"] * 60, "2024-01-15", True
                )
            )
            for scode, prof in e["skills"]:
                cur.execute(
                    """
                    INSERT INTO employee_skills (employee_id, skill_code, skill_name, proficiency, certified_on)
                    VALUES (%s, %s, %s, %s, '2025-01-01')
                    ON CONFLICT (employee_id, skill_code) DO NOTHING;
                    """,
                    (e["id"], scode, scode.replace("_", " ").title(), prof)
                )
        counts["roster_employees"] = len(employees)

        # 7. Shifts & Shift Assignments
        shifts = load_json(FIXTURES_DIR / "roster_shifts.json")
        for sh in shifts:
            cur.execute(
                """
                INSERT INTO roster_shifts (shift_id, store_id, shift_name, shift_date, start_time, end_time, min_headcount, break_duration_minutes, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'published', NOW())
                ON CONFLICT (shift_id) DO NOTHING;
                """,
                (sh["shift_id"], st["store_id"], sh["shift_name"], sh["shift_date"], sh["start"], sh["end"], sh["min_headcount"], sh["break_minutes"])
            )
        counts["roster_shifts"] = len(shifts)

        assignments = load_json(FIXTURES_DIR / "roster_assignments.json")
        for sa in assignments:
            cur.execute(
                """
                INSERT INTO roster_shift_assignments (
                    assignment_id, shift_id, store_id, employee_id, role_during_shift,
                    zone_id, planned_start, planned_end, break_start, break_end, status, available_minutes, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (assignment_id) DO NOTHING;
                """,
                (
                    sa["id"], sa["shift_id"], st["store_id"], sa["emp_id"], sa["role"],
                    sa["zone_id"], sa["start"], sa["end"], sa["break_start"], sa["break_end"],
                    sa["status"], _available_minutes(sa)
                )
            )
        counts["roster_shift_assignments"] = len(assignments)

        # 8. SOPs & Sections
        sop_manifest = load_json(FIXTURES_DIR / "sop_manifest.json")
        # Read from markdown docs directly
        sections_count = 0
        for sm in sop_manifest:
            cur.execute(
                """
                INSERT INTO sop_documents (
                    version_id, sop_id, scope_type, store_id, title, process_area,
                    document_status, applicable_roles, effective_date, next_review_date,
                    version_major, version_minor, compliance_category, author, approved_by,
                    approved_at, source_uri, file_path, content_sha256, created_at, updated_at
                ) VALUES (%s, %s, %s, NULL, %s, %s, %s, %s, '2026-01-01', '2027-01-01', 2, 0, 'internal', 'Operations Team', 'Compliance Lead', NOW(), %s, %s, %s, NOW(), NOW())
                ON CONFLICT (version_id) DO NOTHING;
                """,
                (
                    sm["version_id"], sm["sop_id"], sm["scope_type"], sm["title"],
                    sm["process_area"], sm["document_status"], sm["applicable_roles"],
                    f"https://g10xretail.sharepoint.com/sops/{sm['sop_id']}",
                    sm["file_name"], sm["content_sha256"]
                )
            )
            # Sections are parsed from the real SOP document
            doc_text = (FIXTURES_DIR / "sop_documents" / sm["file_name"]).read_text(encoding="utf-8")
            parsed = parse_sop_markdown(doc_text)
            if len(parsed) != sm["sections_count"]:
                raise ValueError(f"{sm['sop_id']}: manifest says {sm['sections_count']} sections, parsed {len(parsed)}")
            for ps in parsed:
                sec_idx = ps.order_index
                sec_id = f"{sm['version_id']}#{ps.anchor}"
                cur.execute(
                    """
                    INSERT INTO sop_sections (
                        section_id, sop_id, version_id, section_anchor, section_number,
                        section_title, body_text, applicable_roles, keywords, order_index
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (section_id) DO NOTHING;
                    """,
                    (
                        sec_id, sm["sop_id"], sm["version_id"], ps.anchor, f"{sec_idx}.0",
                        ps.title, ps.body, sm["applicable_roles"],
                        ["standard", sm["process_area"]], sec_idx
                    )
                )
                sections_count += 1
        counts["sop_documents"] = len(sop_manifest)
        counts["sop_sections"] = sections_count

        # 9. OMS Orders & Lines
        orders = load_json(FIXTURES_DIR / "oms_orders.json")
        for o in orders:
            cur.execute(
                """
                INSERT INTO oms_orders (
                    order_id, order_name, native_order_id, store_id, customer_first_name,
                    customer_last_name, customer_email, customer_phone, financial_status,
                    fulfillment_status, subtotal_amount, discount_amount, tax_amount,
                    order_total, currency, source_name, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (order_id) DO NOTHING;
                """,
                (
                    o["order_id"], o["order_name"], o["native_order_id"], o["store_id"],
                    o["customer_first_name"], o["customer_last_name"], o["customer_email"],
                    o["customer_phone"], o["financial_status"], o["fulfillment_status"],
                    o["subtotal_amount"], o["discount_amount"], o["tax_amount"],
                    o["order_total"], o["currency"], o["source_name"], o["created_at"], o["updated_at"]
                )
            )
        counts["oms_orders"] = len(orders)

        fos = load_json(FIXTURES_DIR / "oms_fulfillment_orders.json")
        for f in fos:
            cur.execute(
                """
                INSERT INTO oms_fulfillment_orders (
                    fulfillment_order_id, order_id, store_id, status, delivery_method_type,
                    assigned_location_name, fulfill_at, fulfill_by, pickup_ready_at, pickup_collected_at,
                    request_status, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (fulfillment_order_id) DO NOTHING;
                """,
                (
                    f["fulfillment_order_id"], f["order_id"], f["store_id"], f["status"],
                    f["delivery_method_type"], f["assigned_location_name"], f["fulfill_at"],
                    f["fulfill_by"], f["pickup_ready_at"], f["pickup_collected_at"],
                    f["request_status"], f["created_at"], f["updated_at"]
                )
            )
        counts["oms_fulfillment_orders"] = len(fos)

        lines = load_json(FIXTURES_DIR / "oms_line_items.json")
        for l in lines:
            cur.execute(
                """
                INSERT INTO oms_order_line_items (
                    line_item_id, fulfillment_order_id, order_id, store_id, product_id,
                    native_sku, sku, product_title, variant_title, quantity, fulfilled_quantity,
                    unit_price, line_total, requires_shipping, fulfillment_status, location_id, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (line_item_id) DO NOTHING;
                """,
                (
                    l["line_item_id"], l["fulfillment_order_id"], l["order_id"], l["store_id"],
                    l["product_id"], l["native_sku"], l["sku"], l["product_title"],
                    l["variant_title"], l["quantity"], l["fulfilled_quantity"], l["unit_price"],
                    l["line_total"], l["requires_shipping"], l["fulfillment_status"], l["location_id"], l["created_at"]
                )
            )
        counts["oms_order_line_items"] = len(lines)

        # 10. WMS Shipments & Lines
        shipments = load_json(FIXTURES_DIR / "wms_shipments.json")
        total_ship_lines = 0
        for s in shipments:
            cur.execute(
                """
                INSERT INTO rcv_shipment_headers (
                    shipment_header_id, shipment_nbr, company_code, facility_code,
                    native_facility_code, extern_shipment_nbr, vendor_name, vendor_code,
                    status, shipped_date, expected_receipt_date, actual_arrival_date,
                    receipt_completed_at, bill_of_lading, carrier_code, mode_of_transport,
                    total_cases, total_units, dock_door, processing_status, receipt_num, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                ON CONFLICT (shipment_header_id) DO NOTHING;
                """,
                (
                    s["shipment_header_id"], s["shipment_nbr"], s["company_code"], s["facility_code"],
                    s["native_facility_code"], s["extern_shipment_nbr"], s["vendor_name"], s["vendor_code"],
                    s["status"], s["shipped_date"], s["expected_receipt_date"], s["actual_arrival_date"],
                    s["receipt_completed_at"], s["bill_of_lading"], s["carrier_code"], s["mode_of_transport"],
                    s["total_cases"], s["total_units"], s["dock_door"], s["processing_status"], s["receipt_num"]
                )
            )
            for l in s["lines"]:
                # Lookup product
                prod = products[l["product_idx"]]
                cur.execute(
                    """
                    INSERT INTO rcv_shipment_lines (
                        shipment_line_id, shipment_header_id, store_id, line_nbr, product_id,
                        native_item_code, item_code, item_description, po_nbr, uom,
                        uom_multiplier, quantity_shipped, base_units_expected, base_units_scanned,
                        base_units_accepted, base_units_damaged, base_units_rejected, lpn_nbr,
                        container_type, transaction_type, shipment_line_status, putaway_zone, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'receive', %s, %s, NOW())
                    ON CONFLICT (shipment_line_id) DO NOTHING;
                    """,
                    (
                        s["shipment_header_id"] * 100 + l["line_nbr"], s["shipment_header_id"], st["store_id"],
                        l["line_nbr"], prod["product_id"], f"ITM-{prod['product_id']}", prod["canonical_sku"],
                        prod["title"], s["extern_shipment_nbr"], l["uom"], l["multiplier"],
                        l["shipped"], l["shipped"] * l["multiplier"], l["scanned"],
                        l["accepted"], l["damaged"], l["rejected"], f"LPN-{s['shipment_header_id']}-{l['line_nbr']}",
                        "carton", l["status"], l["zone"]
                    )
                )
                total_ship_lines += 1
        counts["rcv_shipment_headers"] = len(shipments)
        counts["rcv_shipment_lines"] = total_ship_lines

        # 11. Inventory & Reservations
        invs = load_json(FIXTURES_DIR / "store_inventory.json")
        for i in invs:
            cur.execute(
                """
                INSERT INTO store_inventory (
                    store_id, product_id, sku, zone_id, floor_sellable, backroom_sellable,
                    staged_sellable, nonsellable, active_reserved_sellable, reorder_point,
                    last_cycle_count_date, last_cycle_count_qty, as_of_time, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (store_id, product_id, zone_id) DO NOTHING;
                """,
                (
                    st["store_id"], i["product_id"], i["sku"], i["zone_id"],
                    i["floor_sellable"], i["backroom_sellable"], i["staged_sellable"],
                    i["nonsellable"], i["active_reserved_sellable"], i["reorder_point"],
                    i["last_cycle_count_date"], i["last_cycle_count_qty"], i["as_of_time"]
                )
            )
        counts["store_inventory"] = len(invs)

        resvs = load_json(FIXTURES_DIR / "inventory_reservations.json")
        for r in resvs:
            cur.execute(
                """
                INSERT INTO inventory_reservations (
                    reservation_id, store_id, product_id, zone_id, order_id,
                    fulfillment_order_id, line_item_id, quantity, status, expires_at, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (reservation_id) DO NOTHING;
                """,
                (
                    r["reservation_id"], r["store_id"], r["product_id"], r["zone_id"],
                    r["order_id"], r["fulfillment_order_id"], r["line_item_id"],
                    r["quantity"], r["status"], r["expires_at"], r["created_at"], r["updated_at"]
                )
            )
        counts["inventory_reservations"] = len(resvs)

        # 12. Buckets, Publications, Source References, Tasks
        buckets = load_json(FIXTURES_DIR / "task_buckets.json")
        for b in buckets:
            cur.execute(
                """
                INSERT INTO task_board_buckets (bucket_id, store_id, bucket_name, order_hint, created_at)
                VALUES (%s, %s, %s, %s, NOW())
                ON CONFLICT (bucket_id) DO NOTHING;
                """,
                (b[0], st["store_id"], b[1], b[2])
            )
        counts["task_board_buckets"] = len(buckets)

        pubs = load_json(FIXTURES_DIR / "shift_publications.json")
        for pub in pubs:
            cur.execute(
                """
                INSERT INTO shift_publications (
                    publication_id, store_id, shift_id, published_by, published_at,
                    revision, task_snapshot, trigger_event, notes, status, idempotency_key
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (publication_id) DO NOTHING;
                """,
                (
                    pub["publication_id"], pub["store_id"], pub["shift_id"], pub["published_by"],
                    pub["published_at"], pub["revision"], json.dumps(pub["task_snapshot"]),
                    pub["trigger_event"], pub["notes"], pub["status"], pub["idempotency_key"]
                )
            )
        counts["shift_publications"] = len(pubs)

        tasks = load_json(FIXTURES_DIR / "task_board_tasks.json")
        for t in tasks:
            # Register source reference
            cur.execute(
                """
                INSERT INTO source_reference_registry (source_type, source_reference_id, store_id, target_table, source_system)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING;
                """,
                (t["source_type"], t["source_reference_id"], st["store_id"], "task_board_tasks", "planner")
            )
            cur.execute(
                """
                INSERT INTO task_board_tasks (
                    task_id, native_task_id, store_id, bucket_id, title, description,
                    status, priority, original_priority, percent_complete, estimated_duration_minutes,
                    remaining_duration_minutes, required_staff_count, is_deferrable, is_preemptible,
                    zone_id, assigned_to, assigned_by, earliest_start_at, original_due_at, due_at,
                    planned_start_at, planned_end_at, source_type, source_reference_id, sop_id, sop_version_id,
                    order_hint, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                ON CONFLICT (task_id) DO NOTHING;
                """,
                (
                    t["task_id"], t["native_task_id"], t["store_id"], t["bucket_id"], t["title"],
                    t["description"], t["status"], t["priority"], t["original_priority"],
                    t["percent_complete"], t["estimated_duration_minutes"], t["remaining_duration_minutes"],
                    t["required_staff_count"], t["is_deferrable"], t["is_preemptible"],
                    t["zone_id"], t["assigned_to"], t["assigned_by"], t["earliest_start_at"],
                    t["original_due_at"], t["due_at"], t["planned_start_at"], t["planned_end_at"],
                    t["source_type"], t["source_reference_id"], t["sop_id"], t["sop_version_id"], t["order_hint"]
                )
            )
        counts["task_board_tasks"] = len(tasks)

        assignments_t = load_json(FIXTURES_DIR / "task_assignments.json")
        for ta in assignments_t:
            cur.execute(
                """
                INSERT INTO task_assignments (
                    task_assignment_id, task_id, store_id, employee_id, assignment_role,
                    planned_start_at, planned_end_at, assignment_state, plan_revision
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (task_assignment_id) DO NOTHING;
                """,
                (ta["task_assignment_id"], ta["task_id"], ta["store_id"], ta["employee_id"], ta["assignment_role"],
                 ta["planned_start_at"], ta["planned_end_at"], ta["assignment_state"], ta["plan_revision"]),
            )
        counts["task_assignments"] = len(assignments_t)

        reqs = load_json(FIXTURES_DIR / "task_skill_requirements.json")
        for r in reqs:
            cur.execute(
                """
                INSERT INTO task_skill_requirements (
                    task_id, skill_code, min_proficiency, require_valid_cert, required_count, all_workers_must_qualify
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING;
                """,
                (r["task_id"], r["skill_code"], r["min_proficiency"], r["require_valid_cert"],
                 r["required_count"], r["all_workers_must_qualify"]),
            )
        counts["task_skill_requirements"] = len(reqs)

        conn.commit()

    return counts


if __name__ == "__main__":
    with get_conn() as conn:
        res = ingest_baseline(conn)
        print("Baseline ingestion successful!")
        print(json.dumps(res, indent=2))
