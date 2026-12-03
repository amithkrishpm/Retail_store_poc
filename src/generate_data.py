"""
Deterministic Synthetic Fixture Generator for Store Operations POC (Phase 1).
Emits source-shaped JSON/JSONL fixtures, canonical mappings, SOP files, and scenario events.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
MASTER_DIR = REPO_ROOT / "master_data"
FIXTURES_DIR = REPO_ROOT / "source_fixtures"
SOP_DOCS_DIR = FIXTURES_DIR / "sop_documents"
SCENARIOS_DIR = REPO_ROOT / "scenarios"
MANIFESTS_DIR = REPO_ROOT / "manifests"

STORE_ID = "Store-04"
STORE_TZ = "America/New_York"
DEMO_DATE_STR = "2026-11-27"
DEMO_TZ_OFFSET = timezone(timedelta(hours=-5))

ZONES = [
    {"zone_id": "Z-FLOOR-A", "zone_name": "Sales Floor Section A (Apparel)", "zone_type": "sales_floor", "capacity_staff": 8},
    {"zone_id": "Z-FLOOR-B", "zone_name": "Sales Floor Section B (Electronics)", "zone_type": "sales_floor", "capacity_staff": 6},
    {"zone_id": "Z-FLOOR-C", "zone_name": "Sales Floor Section C (Footwear & Acc)", "zone_type": "sales_floor", "capacity_staff": 6},
    {"zone_id": "Z-STOCK-1", "zone_name": "Stockroom Main", "zone_type": "stockroom", "capacity_staff": 6},
    {"zone_id": "Z-STOCK-2", "zone_name": "Stockroom Overflow", "zone_type": "stockroom", "capacity_staff": 4},
    {"zone_id": "Z-DOCK-1", "zone_name": "Receiving Dock Bay 1", "zone_type": "receiving_dock", "capacity_staff": 4},
    {"zone_id": "Z-DOCK-2", "zone_name": "Receiving Dock Bay 2", "zone_type": "receiving_dock", "capacity_staff": 4},
    {"zone_id": "Z-FITTING", "zone_name": "Fitting Rooms", "zone_type": "fitting_room", "capacity_staff": 3},
    {"zone_id": "Z-CHECKOUT", "zone_name": "Checkout Counters", "zone_type": "checkout", "capacity_staff": 8},
    {"zone_id": "Z-BREAKRM", "zone_name": "Staff Break Room", "zone_type": "break_room", "capacity_staff": 10},
]

EMPLOYEES = [
    {"id": "EMP-04-001", "first": "Sarah", "last": "Mitchell", "role": "store_manager", "max_h": 40, "skills": [("CASHIER", 5), ("RECEIVING", 5), ("PICKUP", 5), ("RETURNS", 5), ("CUSTOMER_SERVICE", 5), ("LOSS_PREVENTION", 5)]},
    {"id": "EMP-04-002", "first": "James", "last": "Rodriguez", "role": "shift_lead", "max_h": 40, "skills": [("CASHIER", 4), ("RECEIVING", 4), ("PICKUP", 4), ("RETURNS", 4), ("CUSTOMER_SERVICE", 4)]},
    {"id": "EMP-04-003", "first": "Priya", "last": "Sharma", "role": "shift_lead", "max_h": 40, "skills": [("CASHIER", 4), ("VISUAL_MERCH", 4), ("CUSTOMER_SERVICE", 4), ("LOSS_PREVENTION", 4)]},
    {"id": "EMP-04-004", "first": "Marcus", "last": "Johnson", "role": "associate", "max_h": 40, "skills": [("RECEIVING", 5), ("FORKLIFT", 5), ("ELECTRONICS", 3)]},
    {"id": "EMP-04-005", "first": "Emily", "last": "Chen", "role": "associate", "max_h": 32, "skills": [("CASHIER", 4), ("PICKUP", 4), ("FITTING_ROOM", 4), ("CUSTOMER_SERVICE", 4)]},
    {"id": "EMP-04-006", "first": "David", "last": "Kim", "role": "associate", "max_h": 35, "skills": [("ELECTRONICS", 4), ("PICKUP", 4), ("CUSTOMER_SERVICE", 3)]},
    {"id": "EMP-04-007", "first": "Aisha", "last": "Okafor", "role": "associate", "max_h": 40, "skills": [("CASHIER", 4), ("RETURNS", 4), ("LOSS_PREVENTION", 4)]},
    {"id": "EMP-04-008", "first": "Tyler", "last": "Brooks", "role": "associate", "max_h": 40, "skills": [("RECEIVING", 4), ("FORKLIFT", 4), ("PICKUP", 3)]},
    {"id": "EMP-04-009", "first": "Megan", "last": "Rivera", "role": "associate", "max_h": 25, "skills": [("VISUAL_MERCH", 4), ("FITTING_ROOM", 4), ("PICKUP", 4)]},
    {"id": "EMP-04-010", "first": "Jordan", "last": "Patel", "role": "associate", "max_h": 30, "skills": [("CASHIER", 4), ("CUSTOMER_SERVICE", 4), ("ELECTRONICS", 3)]},
    {"id": "EMP-04-011", "first": "Chloe", "last": "Nguyen", "role": "associate", "max_h": 20, "skills": [("CASHIER", 3), ("FITTING_ROOM", 3), ("PICKUP", 3)]},
    {"id": "EMP-04-012", "first": "Liam", "last": "O'Brien", "role": "specialist", "max_h": 40, "skills": [("ELECTRONICS", 5), ("LOSS_PREVENTION", 5), ("CUSTOMER_SERVICE", 4)]},
    {"id": "EMP-04-013", "first": "Sofia", "last": "Martinez", "role": "seasonal", "max_h": 20, "skills": [("CASHIER", 3), ("FITTING_ROOM", 3)]},
    {"id": "EMP-04-014", "first": "Noah", "last": "Williams", "role": "seasonal", "max_h": 20, "skills": [("CASHIER", 2), ("PICKUP", 2)]},
]

PRODUCTS_RAW = [
    # Electronics
    ("PRD-E01", "APL-IPAD-AIR-256-BLK", "Apple iPad Air 256GB Space Black", "Apple", "electronics", "Black", "256GB", 599.00, 749.99),
    ("PRD-E02", "APL-IPAD-AIR-256-BLU", "Apple iPad Air 256GB Sky Blue", "Apple", "electronics", "Blue", "256GB", 599.00, 749.99),
    ("PRD-E03", "BTS-STU-PRO-BLK", "Beats Studio Pro Headphones Black", "Beats", "electronics", "Black", "One Size", 220.00, 349.99),
    ("PRD-E04", "BTS-STU-PRO-NVY", "Beats Studio Pro Headphones Navy", "Beats", "electronics", "Navy", "One Size", 220.00, 349.99),
    ("PRD-E05", "DYS-V15-DETECT", "Dyson V15 Detect Cordless Vacuum", "Dyson", "electronics", "Yellow/Nickel", "Standard", 520.00, 749.99),
    ("PRD-E06", "APL-WTCH-SE-44-MID", "Apple Watch SE 44mm Midnight", "Apple", "electronics", "Midnight", "44mm", 180.00, 249.99),
    ("PRD-E07", "APL-AIRPOD-PRO2", "Apple AirPods Pro 2nd Gen USB-C", "Apple", "electronics", "White", "One Size", 175.00, 249.99),
    ("PRD-E08", "SMG-GBUDS3-PRO-SLV", "Samsung Galaxy Buds3 Pro Silver", "Samsung", "electronics", "Silver", "One Size", 150.00, 229.99),
    # Apparel Men
    ("PRD-M01", "NKE-DRI-FIT-TEE-L-NVY", "Nike Dri-FIT Legend Tee L Navy", "Nike", "apparel_men", "Navy", "L", 18.00, 35.00),
    ("PRD-M02", "NKE-DRI-FIT-TEE-M-BLK", "Nike Dri-FIT Legend Tee M Black", "Nike", "apparel_men", "Black", "M", 18.00, 35.00),
    ("PRD-M03", "LVI-501-ORIG-32-34", "Levi's 501 Original Fit Jeans 32x34", "Levi's", "apparel_men", "Medium Stonewash", "32x34", 35.00, 69.50),
    ("PRD-M04", "LVI-501-ORIG-30-32", "Levi's 501 Original Fit Jeans 30x32", "Levi's", "apparel_men", "Dark Indigo", "30x32", 35.00, 69.50),
    ("PRD-M05", "TNF-NUTPS-JKT-M-BLK", "The North Face 1996 Nuptse Jacket M", "The North Face", "apparel_men", "Black", "M", 170.00, 330.00),
    ("PRD-M06", "ADI-TIRO-PANT-L-BLK", "Adidas Tiro 23 League Pants L Black", "Adidas", "apparel_men", "Black", "L", 28.00, 55.00),
    ("PRD-M07", "NKE-ELMNT-HOOD-XL-GRY", "Nike Club Fleece Hoodie XL Grey", "Nike", "apparel_men", "Grey Heather", "XL", 34.00, 65.00),
    # Apparel Women
    ("PRD-W01", "NKE-DRI-FIT-TEE-S-RSE", "Nike Dri-FIT One Luxe Tee S Rose", "Nike", "apparel_women", "Rose", "S", 18.00, 35.00),
    ("PRD-W02", "ADI-UB-22-W-8-BLK", "Adidas Ultraboost 22 Running Shoes W8", "Adidas", "apparel_women", "Core Black", "W8", 100.00, 190.00),
    ("PRD-W03", "TNF-NUTPS-JKT-S-RSE", "The North Face Nuptse Jacket S Rose", "The North Face", "apparel_women", "Rose Dawn", "S", 170.00, 330.00),
    ("PRD-W04", "LLL-ALN-PANT-6-BLK", "Lululemon Align High-Rise Pant 25\" 6", "Lululemon", "apparel_women", "Black", "6", 50.00, 98.00),
    # Footwear
    ("PRD-F01", "NKE-AF1-LOW-10-WHT", "Nike Air Force 1 '07 Low 10 White", "Nike", "footwear", "Triple White", "M10", 60.00, 115.00),
    ("PRD-F02", "NKE-AF1-LOW-9-WHT", "Nike Air Force 1 '07 Low 9 White", "Nike", "footwear", "Triple White", "M9", 60.00, 115.00),
    ("PRD-F03", "NB-574-9-GRY", "New Balance 574 Core 9 Grey", "New Balance", "footwear", "Grey", "M9", 45.00, 89.99),
    ("PRD-F04", "ADI-SAMBA-OG-10-WHT", "Adidas Samba OG 10 Cloud White", "Adidas", "footwear", "White/Black", "M10", 52.00, 100.00),
    ("PRD-F05", "NKE-DUNK-LOW-11-PND", "Nike Dunk Low Retro 11 Panda", "Nike", "footwear", "White/Black", "M11", 58.00, 110.00),
    ("PRD-F06", "CRX-CLSC-CLG-9-BLK", "Crocs Classic Clog 9 Black", "Crocs", "footwear", "Black", "M9/W11", 22.00, 49.99),
    # Accessories
    ("PRD-A01", "RBN-WFR-CLB-BLK", "Ray-Ban Classic Wayfarer Club Black", "Ray-Ban", "accessories", "Black", "Standard", 85.00, 163.00),
    ("PRD-A02", "RBN-AVTR-GLD", "Ray-Ban Aviator Classic Gold", "Ray-Ban", "accessories", "Gold/G15", "Standard", 90.00, 171.00),
    ("PRD-A03", "HSL-LTLAM-BKPK-BLK", "Herschel Little America Backpack 25L", "Herschel", "accessories", "Black", "25L", 55.00, 109.99),
    ("PRD-A04", "NKE-BRSLA-DUFF-GRY", "Nike Brasilia Medium Duffel Bag Grey", "Nike", "accessories", "Flint Grey", "M", 22.00, 45.00),
    # Home
    ("PRD-H01", "DYS-PURIF-TP07-WHT", "Dyson Purifier Cool TP07 White", "Dyson", "home", "White/Silver", "Standard", 340.00, 569.99),
    ("PRD-H02", "KRG-KSLIM-BRWR", "Keurig K-Slim Single Serve Brewer", "Keurig", "home", "Black", "Standard", 55.00, 109.99),
    ("PRD-H03", "YET-RAMB-26-BLK", "YETI Rambler 26 oz Bottle Black", "YETI", "home", "Black", "26 oz", 20.00, 40.00),
    ("PRD-H04", "SMPL-SNSR-SOAP-9-ST", "simplehuman Sensor Pump 9 oz Steel", "simplehuman", "home", "Brushed Steel", "9 oz", 28.00, 55.00),
]

BUCKETS = [
    ("BKT-PICKUP", "Pickup Orders", 1),
    ("BKT-RECV", "Receiving & Putaway", 2),
    ("BKT-FLOOR", "Floor & Replenishment", 3),
    ("BKT-RETURNS", "Returns & Exchanges", 4),
    ("BKT-LP", "Loss Prevention", 5),
    ("BKT-COMPLY", "Compliance & Audits", 6),
    ("BKT-MAINT", "Maintenance & Facilities", 7),
    ("BKT-VMERCH", "Visual Merchandising", 8),
    ("BKT-CUST-SVC", "Customer Service", 9),
    ("BKT-HANDOVER", "Shift Handover", 10),
]

SOPS = [
    {
        "id": "SOP-RCV-001",
        "title": "Standard Dock Receiving Procedure",
        "process_area": "receiving",
        "version": "v2.0",
        "roles": ["shift_lead", "associate"],
        "scope": "global",
        "status": "approved",
        "sections": [
            ("S01", "Pre-Arrival Preparation", "Verify dock doors are clear, inspect safety barriers, confirm pallet jack availability, and check WMS expected schedule."),
            ("S02", "Truck Check-In & Manifest Review", "Check driver credentials, sign bill of lading arrival timestamp, inspect trailer seals, and log dock door assignment in WMS."),
            ("S03", "Unload Protocol & Unloader Protection", "Maintain minimum two qualified material handlers in dock zone throughout powered equipment unloading. Never reassign dock staff during active unload operations."),
            ("S04", "RF Scan & Discrepancy Reporting", "Scan carton LPN barcodes against ASN line items. Immediately quarantine overages, shortages, or damaged units."),
            ("S05", "Staging & Putaway Completion", "Transport accepted cartons to designated stockroom or sales floor putaway zones. Confirm putaway transaction in WMS to release inventory."),
        ]
    },
    {
        "id": "SOP-PU-001",
        "title": "BOPIS Normal Pick & Stage Protocol",
        "process_area": "pickup_fulfillment",
        "version": "v1.2",
        "roles": ["shift_lead", "associate"],
        "scope": "global",
        "status": "approved",
        "sections": [
            ("S01", "Order Queue & Priority Order", "Review open pickup tasks in Planner. Pick in order of earliest promised fulfillment deadline."),
            ("S02", "Optimal Pick Path", "Follow sequential zone routing: Sales Floor A -> B -> C -> Stockroom. Pick exact SKU match including color and size."),
            ("S03", "Item Verification & Scan", "Scan product barcode. If barcode matches order line, place into clean tote bag with order tag."),
            ("S04", "Staging at Pickup Counter", "Place tote on staged shelf in Checkout Zone. Mark fulfillment order as 'Ready for Pickup' in Shopify POS, triggering customer SMS."),
        ]
    },
    {
        "id": "SOP-PU-002",
        "title": "Missing Item During Pickup Fulfillment",
        "process_area": "pickup_fulfillment",
        "version": "v2.1",
        "roles": ["shift_lead", "associate"],
        "scope": "global",
        "status": "approved",
        "sections": [
            ("S01", "Thorough Search Protocol", "If product is not found at primary shelf tag: inspect adjacent facing, top-stock riser, fitting room return rack, and recent arrival staging."),
            ("S02", "System Stock & Recent Sales Check", "Check inventory handheld for recent register transactions, in-transit transfers, or reserved items."),
            ("S03", "Report Blocker & Escalation", "If unresolved after 3 minutes: open task in Planner, report Blocker with reason 'item_not_found', specify exact SKU and zone. Do not cancel order or write off inventory without Lead approval."),
            ("S04", "Customer Communication & Resolution", "Shift Lead reviews blocker, authorizes backroom deep-search, offers pre-approved substitute variant if accepted by customer, or initiates refund."),
        ]
    },
    {
        "id": "SOP-PU-003",
        "title": "Customer Pickup Hold & Return-to-Shelf Policy",
        "process_area": "pickup_fulfillment",
        "version": "v1.0",
        "roles": ["shift_lead", "associate"],
        "scope": "global",
        "status": "approved",
        "sections": [
            ("S01", "48-Hour Reservation Window", "Orders marked 'Ready for Pickup' remain reserved at staging shelves for exactly 48 hours."),
            ("S02", "Automated Customer Reminders", "System generates 24-hour reminder SMS and 44-hour final notice prior to reservation expiration."),
            ("S03", "Return to Shelf Protocol", "After 48 hours without collection, Lead authorizes release. Associate returns items to floor/stockroom and system releases reservation."),
        ]
    },
    {
        "id": "SOP-LP-001",
        "title": "Electronic Article Surveillance (EAS) Alarm Response",
        "process_area": "loss_prevention",
        "version": "v1.5",
        "roles": ["shift_lead", "associate", "specialist"],
        "scope": "global",
        "status": "approved",
        "sections": [
            ("S01", "Customer Greeting & Approach", "When EAS tower sounds: approach customer with a polite greeting. Assume tag deactivation oversight."),
            ("S02", "Receipt & Bag Check", "Ask customer politely: 'May we inspect your receipt to ensure the cashier deactivated all tags?' Check receipt line by line."),
            ("S03", "De-escalation & Incident Log", "Never physically touch or detain customer. If customer refuses and departs, note description and record LP incident in log."),
        ]
    },
]


def make_dt(hour: int, minute: int = 0, day_offset: int = 0) -> str:
    base = datetime.fromisoformat(f"{DEMO_DATE_STR}T00:00:00").replace(tzinfo=DEMO_TZ_OFFSET)
    dt = base + timedelta(days=day_offset, hours=hour, minutes=minute)
    return dt.isoformat()


def generate_all(seed: int = 42) -> dict[str, Any]:
    random.seed(seed)
    
    # 1. Master Data
    products = []
    for item in PRODUCTS_RAW:
        pid, sku, title, brand, dept, color, size, cost, retail = item
        products.append({
            "product_id": pid,
            "canonical_sku": sku,
            "parent_style": sku.rsplit("-", 2)[0] if "-" in sku else sku,
            "title": title,
            "brand": brand,
            "department": dept,
            "color": color,
            "size_label": size,
            "base_uom": "EACH",
            "unit_cost": cost,
            "unit_retail_price": retail,
            "gtin": f"088{random.randint(1000000000, 9999999999)}",
            "is_active": True,
            "created_at": make_dt(6, 0, -30)
        })

    # UOM conversions
    uom_conversions = []
    for p in products:
        uom_conversions.append({
            "product_id": p["product_id"],
            "source_uom": "EACH",
            "base_uom": "EACH",
            "multiplier": 1,
            "effective_from": "2026-01-01"
        })
        uom_conversions.append({
            "product_id": p["product_id"],
            "source_uom": "CASE",
            "base_uom": "EACH",
            "multiplier": 12 if p["department"] in ("apparel_men", "apparel_women", "footwear") else 6,
            "effective_from": "2026-01-01"
        })

    # Entity Mappings (native <-> canonical)
    mappings = [
        {"source_system": "oms_shopify", "entity_type": "store", "native_id": "shop-004", "scope_key": "GLOBAL", "canonical_id": STORE_ID},
        {"source_system": "wms_oracle", "entity_type": "store", "native_id": "RCV-04", "scope_key": "GLOBAL", "canonical_id": STORE_ID},
        {"source_system": "planner", "entity_type": "store", "native_id": "PLAN-STORE-04", "scope_key": "GLOBAL", "canonical_id": STORE_ID},
        {"source_system": "roster", "entity_type": "store", "native_id": "North-4", "scope_key": "GLOBAL", "canonical_id": STORE_ID},
        {"source_system": "sop_sharepoint", "entity_type": "store", "native_id": "SITE-RIVERSIDE", "scope_key": "GLOBAL", "canonical_id": STORE_ID},
    ]
    for p in products:
        mappings.append({"source_system": "oms_shopify", "entity_type": "product_variant", "native_id": f"SHOP-{p['canonical_sku']}", "scope_key": "GLOBAL", "canonical_id": p["canonical_sku"]})
        mappings.append({"source_system": "wms_oracle", "entity_type": "product_variant", "native_id": f"ITM-{p['product_id']}", "scope_key": "GLOBAL", "canonical_id": p["canonical_sku"]})
        mappings.append({"source_system": "inventory_sys", "entity_type": "product_variant", "native_id": f"INV-{p['canonical_sku']}", "scope_key": "GLOBAL", "canonical_id": p["canonical_sku"]})
    for e in EMPLOYEES:
        mappings.append({"source_system": "roster", "entity_type": "employee", "native_id": f"W-{e['id']}", "scope_key": "GLOBAL", "canonical_id": e["id"]})
        mappings.append({"source_system": "planner", "entity_type": "employee", "native_id": f"USR-{e['id']}", "scope_key": "GLOBAL", "canonical_id": e["id"]})

    # 2. Roster / Shifts
    shifts = [
        {"shift_id": "SHIFT-OPEN", "shift_name": "Opening Shift", "shift_date": DEMO_DATE_STR, "start": make_dt(6, 0), "end": make_dt(15, 0), "min_headcount": 4, "break_minutes": 30},
        {"shift_id": "SHIFT-MID", "shift_name": "Mid-Day Shift", "shift_date": DEMO_DATE_STR, "start": make_dt(10, 0), "end": make_dt(18, 0), "min_headcount": 4, "break_minutes": 30},
        {"shift_id": "SHIFT-CLOSE", "shift_name": "Closing Shift", "shift_date": DEMO_DATE_STR, "start": make_dt(14, 0), "end": make_dt(22, 0), "min_headcount": 4, "break_minutes": 30},
        {"shift_id": "SHIFT-RECV", "shift_name": "Receiving Window", "shift_date": DEMO_DATE_STR, "start": make_dt(11, 0), "end": make_dt(15, 0), "min_headcount": 2, "break_minutes": 0},
        {"shift_id": "SHIFT-FLEX", "shift_name": "Flex Floor Coverage", "shift_date": DEMO_DATE_STR, "start": make_dt(12, 0), "end": make_dt(20, 0), "min_headcount": 1, "break_minutes": 30},
    ]

    assignments = [
        # Opening
        {"id": "SA-001", "shift_id": "SHIFT-OPEN", "emp_id": "EMP-04-002", "role": "shift_lead", "zone_id": "Z-CHECKOUT", "start": make_dt(6, 0), "end": make_dt(15, 0), "break_start": make_dt(10, 0), "break_end": make_dt(10, 30), "status": "active"},
        {"id": "SA-002", "shift_id": "SHIFT-OPEN", "emp_id": "EMP-04-004", "role": "receiving", "zone_id": "Z-DOCK-1", "start": make_dt(6, 0), "end": make_dt(15, 0), "break_start": make_dt(12, 0), "break_end": make_dt(12, 30), "status": "active"},
        {"id": "SA-003", "shift_id": "SHIFT-OPEN", "emp_id": "EMP-04-005", "role": "pickup", "zone_id": "Z-FLOOR-A", "start": make_dt(6, 0), "end": make_dt(15, 0), "break_start": make_dt(11, 0), "break_end": make_dt(11, 30), "status": "active"},
        {"id": "SA-004", "shift_id": "SHIFT-OPEN", "emp_id": "EMP-04-008", "role": "receiving", "zone_id": "Z-DOCK-2", "start": make_dt(6, 0), "end": make_dt(15, 0), "break_start": make_dt(12, 15), "break_end": make_dt(12, 45), "status": "active"},
        {"id": "SA-005", "shift_id": "SHIFT-OPEN", "emp_id": "EMP-04-012", "role": "floor", "zone_id": "Z-FLOOR-B", "start": make_dt(6, 0), "end": make_dt(15, 0), "break_start": make_dt(10, 30), "break_end": make_dt(11, 0), "status": "active"},
        # Mid-Day
        {"id": "SA-006", "shift_id": "SHIFT-MID", "emp_id": "EMP-04-003", "role": "shift_lead", "zone_id": "Z-CHECKOUT", "start": make_dt(10, 0), "end": make_dt(18, 0), "break_start": make_dt(14, 30), "break_end": make_dt(15, 0), "status": "scheduled"},
        {"id": "SA-007", "shift_id": "SHIFT-MID", "emp_id": "EMP-04-006", "role": "floor", "zone_id": "Z-FLOOR-B", "start": make_dt(10, 0), "end": make_dt(18, 0), "break_start": make_dt(13, 0), "break_end": make_dt(13, 30), "status": "active"},
        {"id": "SA-008", "shift_id": "SHIFT-MID", "emp_id": "EMP-04-009", "role": "floor", "zone_id": "Z-FLOOR-A", "start": make_dt(10, 0), "end": make_dt(18, 0), "break_start": make_dt(14, 15), "break_end": make_dt(14, 45), "status": "active"},
        {"id": "SA-009", "shift_id": "SHIFT-MID", "emp_id": "EMP-04-013", "role": "fitting_room", "zone_id": "Z-FITTING", "start": make_dt(10, 0), "end": make_dt(18, 0), "break_start": make_dt(13, 30), "break_end": make_dt(14, 0), "status": "called_out"},
        # Closing
        {"id": "SA-010", "shift_id": "SHIFT-CLOSE", "emp_id": "EMP-04-007", "role": "returns", "zone_id": "Z-CHECKOUT", "start": make_dt(14, 0), "end": make_dt(22, 0), "break_start": make_dt(17, 30), "break_end": make_dt(18, 0), "status": "scheduled"},
        {"id": "SA-011", "shift_id": "SHIFT-CLOSE", "emp_id": "EMP-04-010", "role": "floor", "zone_id": "Z-FLOOR-C", "start": make_dt(14, 0), "end": make_dt(22, 0), "break_start": make_dt(18, 0), "break_end": make_dt(18, 30), "status": "scheduled"},
        {"id": "SA-012", "shift_id": "SHIFT-CLOSE", "emp_id": "EMP-04-011", "role": "fitting_room", "zone_id": "Z-FITTING", "start": make_dt(14, 0), "end": make_dt(22, 0), "break_start": make_dt(18, 30), "break_end": make_dt(19, 0), "status": "scheduled"},
        {"id": "SA-013", "shift_id": "SHIFT-CLOSE", "emp_id": "EMP-04-014", "role": "cashier", "zone_id": "Z-CHECKOUT", "start": make_dt(14, 0), "end": make_dt(22, 0), "break_start": make_dt(19, 0), "break_end": make_dt(19, 30), "status": "scheduled"},
        # Flex
        {"id": "SA-014", "shift_id": "SHIFT-FLEX", "emp_id": "EMP-04-001", "role": "store_manager", "zone_id": "Z-CHECKOUT", "start": make_dt(12, 0), "end": make_dt(20, 0), "break_start": make_dt(16, 0), "break_end": make_dt(16, 30), "status": "active"},
    ]

    # 3. OMS Orders & Fulfillment Orders (Shopify-Style)
    orders = []
    fulfillment_orders = []
    order_line_items = []

    # 8 BOPIS pickups due at 14:20 (The Golden Scenario)
    for i in range(1, 9):
        oid = 5001000010040 + i
        foid = 6001000010010 + i
        lid = 7001000010020 + i
        prod = products[i - 1]
        orders.append({
            "order_id": oid,
            "order_name": f"#1004{i}",
            "native_order_id": f"gid://shopify/Order/{oid}",
            "store_id": STORE_ID,
            "customer_first_name": f"Customer{i}",
            "customer_last_name": "Test",
            "customer_email": f"customer{i}.test@example.invalid",
            "customer_phone": f"+1555010{i:04d}",
            "financial_status": "paid",
            "fulfillment_status": "unfulfilled",
            "subtotal_amount": prod["unit_retail_price"],
            "discount_amount": 0.00,
            "tax_amount": 0.00,
            "order_total": prod["unit_retail_price"],
            "currency": "USD",
            "source_name": "web",
            "source_revision": 1,
            "created_at": make_dt(11, 30 + i * 5),
            "updated_at": make_dt(11, 35 + i * 5),
        })
        fulfillment_orders.append({
            "fulfillment_order_id": foid,
            "order_id": oid,
            "store_id": STORE_ID,
            "status": "open",
            "delivery_method_type": "pickup",
            "assigned_location_name": "Riverside Mall – Store 04",
            "fulfill_at": make_dt(14, 20),
            "fulfill_by": make_dt(14, 20),
            "pickup_ready_at": None,
            "pickup_collected_at": None,
            "request_status": "accepted",
            "source_revision": 1,
            "created_at": make_dt(11, 30 + i * 5),
            "updated_at": make_dt(11, 35 + i * 5),
        })
        order_line_items.append({
            "line_item_id": lid,
            "fulfillment_order_id": foid,
            "order_id": oid,
            "store_id": STORE_ID,
            "product_id": prod["product_id"],
            "native_sku": f"SHOP-{prod['canonical_sku']}",
            "sku": prod["canonical_sku"],
            "product_title": prod["title"],
            "variant_title": f"{prod['color']} / {prod['size_label']}",
            "quantity": 1,
            "fulfilled_quantity": 0,
            "unit_price": prod["unit_retail_price"],
            "line_total": prod["unit_retail_price"],
            "requires_shipping": False,
            "fulfillment_status": "unfulfilled",
            "location_id": "shop-004",
            "created_at": make_dt(11, 30 + i * 5),
        })

    # Morning completed pickups & other orders
    for i in range(1, 15):
        oid = 5001000010010 + i
        foid = 6001000010040 + i
        lid = 7001000010050 + i
        prod = products[10 + (i % 15)]
        orders.append({
            "order_id": oid,
            "order_name": f"#1001{i:02d}",
            "native_order_id": f"gid://shopify/Order/{oid}",
            "store_id": STORE_ID,
            "customer_first_name": f"Buyer{i}",
            "customer_last_name": "Smith",
            "customer_email": f"buyer{i}.smith@example.invalid",
            "customer_phone": f"+1555020{i:04d}",
            "financial_status": "paid",
            "fulfillment_status": "fulfilled" if i <= 5 else "unfulfilled",
            "subtotal_amount": prod["unit_retail_price"],
            "discount_amount": 0.00,
            "tax_amount": 0.00,
            "order_total": prod["unit_retail_price"],
            "currency": "USD",
            "source_name": "web" if i % 2 == 0 else "pos",
            "source_revision": 1,
            "created_at": make_dt(7, i * 10),
            "updated_at": make_dt(8, i * 10),
        })
        fulfillment_orders.append({
            "fulfillment_order_id": foid,
            "order_id": oid,
            "store_id": STORE_ID,
            "status": "closed" if i <= 5 else "open",
            "delivery_method_type": "pickup" if i <= 8 else ("shipping" if i <= 12 else "local_delivery"),
            "assigned_location_name": "Riverside Mall – Store 04",
            "fulfill_at": make_dt(9, 30 + i * 15),
            "fulfill_by": make_dt(10, i * 15) if i <= 5 else make_dt(16, 0),
            "pickup_ready_at": make_dt(9, 0) if i <= 5 else None,
            "pickup_collected_at": make_dt(9, 45) if i <= 5 else None,
            "request_status": "accepted",
            "source_revision": 1,
            "created_at": make_dt(7, i * 10),
            "updated_at": make_dt(8, i * 10),
        })
        order_line_items.append({
            "line_item_id": lid,
            "fulfillment_order_id": foid,
            "order_id": oid,
            "store_id": STORE_ID,
            "product_id": prod["product_id"],
            "native_sku": f"SHOP-{prod['canonical_sku']}",
            "sku": prod["canonical_sku"],
            "product_title": prod["title"],
            "variant_title": f"{prod['color']} / {prod['size_label']}",
            "quantity": 1,
            "fulfilled_quantity": 1 if i <= 5 else 0,
            "unit_price": prod["unit_retail_price"],
            "line_total": prod["unit_retail_price"],
            "requires_shipping": i > 8,
            "fulfillment_status": "fulfilled" if i <= 5 else "unfulfilled",
            "location_id": "shop-004",
            "created_at": make_dt(7, i * 10),
        })

    # 4. Receiving (Oracle WMS-Style)
    shipments = [
        # On-time morning replenishment
        {
            "shipment_header_id": 80001,
            "shipment_nbr": "ASN-2026-11-27-001",
            "company_code": "G10X",
            "facility_code": STORE_ID,
            "native_facility_code": "RCV-04",
            "extern_shipment_nbr": "PO-90021",
            "vendor_name": "Nike Distribution Center",
            "vendor_code": "V-NKE-01",
            "status": "received",
            "shipped_date": make_dt(4, 0, -1),
            "expected_receipt_date": make_dt(7, 30),
            "actual_arrival_date": make_dt(7, 28),
            "receipt_completed_at": make_dt(8, 45),
            "bill_of_lading": "BOL-NKE-4401",
            "carrier_code": "FEDEX-FREIGHT",
            "mode_of_transport": "truck",
            "total_cases": 12,
            "total_units": 144,
            "dock_door": "DOCK-1",
            "processing_status": "complete",
            "receipt_num": "RCV-1001",
            "source_revision": 2,
            "lines": [
                {"line_nbr": 1, "product_idx": 8, "uom": "CASE", "multiplier": 12, "shipped": 6, "scanned": 72, "accepted": 72, "damaged": 0, "rejected": 0, "status": "received", "zone": "Z-FLOOR-A"},
                {"line_nbr": 2, "product_idx": 9, "uom": "CASE", "multiplier": 12, "shipped": 6, "scanned": 72, "accepted": 72, "damaged": 0, "rejected": 0, "status": "received", "zone": "Z-FLOOR-A"},
            ]
        },
        # THE LATE TRUCK (ASN-003): Expected 12:30, Arrives 13:55 (85 min delay)
        {
            "shipment_header_id": 80003,
            "shipment_nbr": "ASN-2026-11-27-003",
            "company_code": "G10X",
            "facility_code": STORE_ID,
            "native_facility_code": "RCV-04",
            "extern_shipment_nbr": "PO-90045",
            "vendor_name": "Regional Electronics Logistics",
            "vendor_code": "V-ELEC-04",
            # BASELINE (09:00, revision 1): truck still in transit. The check-in at 13:55
            # (status at_dock, arrival time, dock door) arrives ONLY via replay as revision 2.
            "status": "in_transit",
            "shipped_date": make_dt(6, 0, -1),
            "expected_receipt_date": make_dt(12, 30),
            "actual_arrival_date": None,
            "receipt_completed_at": None,
            "bill_of_lading": "BOL-REL-9921",
            "carrier_code": "XPO-LOGISTICS",
            "mode_of_transport": "truck",
            "total_cases": 16,
            "total_units": 96,
            "dock_door": None,
            "processing_status": "pending",
            "receipt_num": None,
            "source_revision": 1,
            "lines": [
                {"line_nbr": 1, "product_idx": 0, "uom": "CASE", "multiplier": 6, "shipped": 4, "scanned": 0, "accepted": 0, "damaged": 0, "rejected": 0, "status": "expected", "zone": "Z-STOCK-1"},
                {"line_nbr": 2, "product_idx": 2, "uom": "CASE", "multiplier": 6, "shipped": 4, "scanned": 0, "accepted": 0, "damaged": 0, "rejected": 0, "status": "expected", "zone": "Z-STOCK-1"},
                {"line_nbr": 3, "product_idx": 6, "uom": "CASE", "multiplier": 6, "shipped": 4, "scanned": 0, "accepted": 0, "damaged": 0, "rejected": 0, "status": "expected", "zone": "Z-STOCK-1"},
                {"line_nbr": 4, "product_idx": 4, "uom": "CASE", "multiplier": 6, "shipped": 4, "scanned": 0, "accepted": 0, "damaged": 0, "rejected": 0, "status": "expected", "zone": "Z-STOCK-1"},
            ]
        },
        # Afternoon shipment in transit
        {
            "shipment_header_id": 80004,
            "shipment_nbr": "ASN-2026-11-27-004",
            "company_code": "G10X",
            "facility_code": STORE_ID,
            "native_facility_code": "RCV-04",
            "extern_shipment_nbr": "PO-90050",
            "vendor_name": "Footwear Express",
            "vendor_code": "V-FTW-02",
            "status": "in_transit",
            "shipped_date": make_dt(8, 0),
            "expected_receipt_date": make_dt(15, 30),
            "actual_arrival_date": None,
            "receipt_completed_at": None,
            "bill_of_lading": "BOL-FTW-1102",
            "carrier_code": "OLD-DOMINION",
            "mode_of_transport": "truck",
            "total_cases": 10,
            "total_units": 120,
            "dock_door": "DOCK-2",
            "processing_status": "pending",
            "receipt_num": None,
            "source_revision": 1,
            "lines": [
                {"line_nbr": 1, "product_idx": 19, "uom": "CASE", "multiplier": 12, "shipped": 5, "scanned": 0, "accepted": 0, "damaged": 0, "rejected": 0, "status": "expected", "zone": "Z-FLOOR-C"},
                {"line_nbr": 2, "product_idx": 21, "uom": "CASE", "multiplier": 12, "shipped": 5, "scanned": 0, "accepted": 0, "damaged": 0, "rejected": 0, "status": "expected", "zone": "Z-FLOOR-C"},
            ]
        }
    ]

    # 5. Inventory & Reservations
    inventory = []
    reservations = []
    adjustments = []

    for idx, p in enumerate(products):
        # Base inventory
        floor = 15 if idx < 10 else 25
        backroom = 20 if idx < 10 else 40
        staged = 1 if idx < 8 else 0
        nonsellable = 2 if idx == 1 else 0 # 2 damaged iPads
        reserved = 1 if idx < 8 else 0

        inventory.append({
            "product_id": p["product_id"],
            "sku": p["canonical_sku"],
            "zone_id": "Z-FLOOR-A" if "apparel" in p["department"] else ("Z-FLOOR-B" if p["department"] == "electronics" else "Z-FLOOR-C"),
            "floor_sellable": floor,
            "backroom_sellable": backroom,
            "staged_sellable": staged,
            "nonsellable": nonsellable,
            "active_reserved_sellable": reserved,
            "reorder_point": 8,
            "last_cycle_count_date": "2026-11-25",
            "last_cycle_count_qty": floor + backroom + staged + nonsellable,
            "as_of_time": make_dt(9, 0),
        })

    # Reservations for the 8 pickups
    for i in range(1, 9):
        foid = 6001000010010 + i
        oid = 5001000010040 + i
        lid = 7001000010020 + i
        prod = products[i - 1]
        reservations.append({
            "reservation_id": f"RES-PU-{i:03d}",
            "store_id": STORE_ID,
            "product_id": prod["product_id"],
            "zone_id": "Z-CHECKOUT",
            "order_id": oid,
            "fulfillment_order_id": foid,
            "line_item_id": lid,
            "quantity": 1,
            "status": "active",
            "expires_at": make_dt(14, 20, 2), # 48h hold
            "created_at": make_dt(11, 35),
            "updated_at": make_dt(11, 35),
        })

    # 6. Tasks (Planner-Style)
    tasks = []
    # 8 BOPIS Pickup Tasks due at 14:20
    for i in range(1, 9):
        tid = f"TSK-PU-{i:03d}"
        foid = 6001000010010 + i
        prod = products[i - 1]
        tasks.append({
            "task_id": tid,
            "native_task_id": f"PLN-{tid}",
            "store_id": STORE_ID,
            "bucket_id": "BKT-PICKUP",
            "title": f"BOPIS Pick & Stage Order #1004{i}",
            "description": f"Pick 1x {prod['title']} ({prod['canonical_sku']}) and stage at Checkout Counter.",
            "status": "not_started",
            "priority": 1,
            "original_priority": 1,
            "percent_complete": 0,
            "estimated_duration_minutes": 4, # Exact 4 contiguous minutes
            "remaining_duration_minutes": 4,
            "required_staff_count": 1,
            "is_deferrable": False,
            "is_preemptible": False,
            "zone_id": "Z-CHECKOUT",
            "assigned_to": "EMP-04-005" if i <= 6 else "EMP-04-006", # Primary picker Emily Chen (6 tasks), David Kim flex (2 tasks)
            "assigned_by": "EMP-04-002",
            "earliest_start_at": make_dt(13, 55),
            "original_due_at": make_dt(14, 20),
            "due_at": make_dt(14, 20),
            "planned_start_at": make_dt(13, 55 + (i - 1) * 4) if i <= 6 else make_dt(13, 55 + (i - 7) * 4),
            "planned_end_at": make_dt(13, 59 + (i - 1) * 4) if i <= 6 else make_dt(13, 59 + (i - 7) * 4),
            "source_type": "oms_pickup",
            "source_reference_id": str(foid),
            "sop_id": "SOP-PU-001",
            "sop_version_id": "SOP-PU-001@v1.2",
            "order_hint": f"00{i}",
        })

    # One Routine Deferrable Task assigned to Flex associate EMP-04-006
    tasks.append({
        "task_id": "TSK-FLR-010",
        "native_task_id": "PLN-TSK-FLR-010",
        "store_id": STORE_ID,
        "bucket_id": "BKT-FLOOR",
        "title": "Restock Floor Displays in Electronics",
        "description": "Routine restock of headphone demo units from stockroom.",
        "status": "not_started",
        "priority": 5,
        "original_priority": 5,
        "percent_complete": 0,
        "estimated_duration_minutes": 20,
        "remaining_duration_minutes": 20,
        "required_staff_count": 1,
        "is_deferrable": True, # Can be postponed to allow pickup flex capacity
        "is_preemptible": True,
        "zone_id": "Z-FLOOR-B",
        "assigned_to": "EMP-04-006", # Flex associate
        "assigned_by": "EMP-04-002",
        "earliest_start_at": make_dt(13, 0),
        "original_due_at": make_dt(17, 0),
        "due_at": make_dt(17, 0),
        "planned_start_at": make_dt(13, 55),
        "planned_end_at": make_dt(14, 15),
        "source_type": "manual",
        "source_reference_id": "ROUTINE-FLR-010",
        "sop_id": None,
        "sop_version_id": None,
        "order_hint": "050",
    })

    # Dock Unloading Task (ASN-003): Requires 2 protected material handlers
    tasks.append({
        "task_id": "TSK-RCV-003",
        "native_task_id": "PLN-TSK-RCV-003",
        "store_id": STORE_ID,
        "bucket_id": "BKT-RECV",
        "title": "Unload Late Truck ASN-2026-11-27-003",
        "description": "Unload 16 cases from trailer at Dock Bay 1. Requires 2 certified unloaders.",
        "status": "not_started",  # truck has not arrived at the 09:00 baseline
        "priority": 1,
        "original_priority": 1,
        "percent_complete": 0,
        "estimated_duration_minutes": 30,
        "remaining_duration_minutes": 30,
        "required_staff_count": 2, # Two unloaders protected
        "is_deferrable": False,
        "is_preemptible": False,
        "zone_id": "Z-DOCK-1",
        "assigned_to": "EMP-04-004", # Marcus Johnson & Tyler Brooks
        "assigned_by": "EMP-04-002",
        "earliest_start_at": make_dt(13, 55),
        "original_due_at": make_dt(14, 30),
        "due_at": make_dt(14, 30),
        "planned_start_at": make_dt(13, 55),
        "planned_end_at": make_dt(14, 25),
        "source_type": "receiving",
        "source_reference_id": "ASN-2026-11-27-003",
        "sop_id": "SOP-RCV-001",
        "sop_version_id": "SOP-RCV-001@v2.0",
        "order_hint": "010",
    })

    # Other operational background tasks (completed morning tasks, etc.)
    tasks.append({
        "task_id": "TSK-CMP-001",
        "native_task_id": "PLN-TSK-CMP-001",
        "store_id": STORE_ID,
        "bucket_id": "BKT-COMPLY",
        "title": "Morning Store Safety Checklist",
        "description": "Verify emergency exits and first aid kit inspections.",
        "status": "completed",
        "priority": 1,
        "original_priority": 1,
        "percent_complete": 100,
        "estimated_duration_minutes": 15,
        "remaining_duration_minutes": 0,
        "required_staff_count": 1,
        "is_deferrable": False,
        "is_preemptible": False,
        "zone_id": "Z-FLOOR-A",
        "assigned_to": "EMP-04-002",
        "assigned_by": "EMP-04-001",
        "earliest_start_at": make_dt(6, 15),
        "original_due_at": make_dt(7, 0),
        "due_at": make_dt(7, 0),
        "planned_start_at": make_dt(6, 15),
        "planned_end_at": make_dt(6, 30),
        "actual_started_at": make_dt(6, 15),
        "actual_completed_at": make_dt(6, 28),
        "completed_by": "EMP-04-002",
        "source_type": "compliance",
        "source_reference_id": "CHK-SAFE-01",
        "sop_id": None,
        "sop_version_id": None,
        "order_hint": "001",
    })

    # Baseline Shift Publication (Revision 1)
    publications = [
        {
            "publication_id": "PUB-001",
            "store_id": STORE_ID,
            "shift_id": "SHIFT-OPEN",
            "published_by": "EMP-04-002",
            "published_at": make_dt(6, 15),
            "revision": 1,
            "task_snapshot": [t["task_id"] for t in tasks],
            "trigger_event": "shift_start",
            "notes": "Initial morning published shift schedule.",
            "status": "active",
            "idempotency_key": "IDEMP-PUB-001-REV1",
        }
    ]

    return {
        "store": {
            "store_id": STORE_ID,
            "store_name": "Riverside Mall – Store 04",
            "timezone": STORE_TZ,
            "address_line1": "100 Riverside Mall Way",
            "city": "Hackensack",
            "state": "NJ",
            "zip": "07601",
            "store_type": "Full-line",
            "operating_open_time": "06:00:00",
            "operating_close_time": "22:00:00",
            "trading_open_time": "09:00:00",
            "trading_close_time": "21:00:00",
            "created_at": make_dt(6, 0, -60)
        },
        "zones": ZONES,
        "products": products,
        "uom_conversions": uom_conversions,
        "mappings": mappings,
        "employees": EMPLOYEES,
        "shifts": shifts,
        "assignments": assignments,
        "orders": orders,
        "fulfillment_orders": fulfillment_orders,
        "order_line_items": order_line_items,
        "shipments": shipments,
        "inventory": inventory,
        "reservations": reservations,
        "sops": SOPS,
        "buckets": BUCKETS,
        "tasks": tasks,
        "publications": publications,
    }


def derive_task_assignments(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Baseline (revision 1) assignments for every task that is not yet completed.

    One row per assigned worker. Multi-worker tasks list every required worker explicitly; the dock
    unloading task needs two certified receivers (EMP-04-004 and EMP-04-008).
    """
    extra_workers = {"TSK-RCV-003": ["EMP-04-008"]}
    rows: list[dict[str, Any]] = []
    for t in tasks:
        if t["status"] in ("completed", "cancelled") or not t.get("assigned_to"):
            continue
        for idx, emp in enumerate([t["assigned_to"], *extra_workers.get(t["task_id"], [])]):
            rows.append({
                "task_assignment_id": f"TA-{t['task_id']}-{emp[-3:]}",
                "task_id": t["task_id"],
                "store_id": t["store_id"],
                "employee_id": emp,
                "assignment_role": "primary" if idx == 0 else "secondary",
                "planned_start_at": t["planned_start_at"],
                "planned_end_at": t["planned_end_at"],
                "assignment_state": "planned",
                "plan_revision": 1,
            })
    return rows


def derive_task_skill_requirements(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Skill needed per task (checked against employee_skills incl. certificate validity)."""
    rows: list[dict[str, Any]] = []
    for t in tasks:
        tid = t["task_id"]
        if tid.startswith("TSK-PU-"):
            rows.append({"task_id": tid, "skill_code": "PICKUP", "min_proficiency": 3, "require_valid_cert": True,
                         "required_count": 1, "all_workers_must_qualify": True})
        elif tid == "TSK-RCV-003":
            rows.append({"task_id": tid, "skill_code": "RECEIVING", "min_proficiency": 3, "require_valid_cert": True,
                         "required_count": 2, "all_workers_must_qualify": True})
        elif tid == "TSK-FLR-010":
            rows.append({"task_id": tid, "skill_code": "ELECTRONICS", "min_proficiency": 3, "require_valid_cert": True,
                         "required_count": 1, "all_workers_must_qualify": True})
    return rows


def write_manifest_and_fixtures(data: dict[str, Any]) -> dict[str, Any]:
    # Ensure directories
    for d in (MASTER_DIR, FIXTURES_DIR, SOP_DOCS_DIR, SCENARIOS_DIR, MANIFESTS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    counts = {}

    # 1. Master Data
    master_files = {
        "store.json": data["store"],
        "store_zones.json": data["zones"],
        "products.json": data["products"],
        "uom_conversions.json": data["uom_conversions"],
        "entity_mappings.json": data["mappings"],
    }
    for fname, content in master_files.items():
        p = MASTER_DIR / fname
        p.write_text(json.dumps(content, indent=2), encoding="utf-8")
        counts[f"master_{fname}"] = len(content) if isinstance(content, list) else 1

    # 2. Source Fixtures
    fixtures = {
        "oms_orders.json": data["orders"],
        "oms_fulfillment_orders.json": data["fulfillment_orders"],
        "oms_line_items.json": data["order_line_items"],
        "wms_shipments.json": data["shipments"],
        "roster_employees.json": data["employees"],
        "roster_shifts.json": data["shifts"],
        "roster_assignments.json": data["assignments"],
        "store_inventory.json": data["inventory"],
        "inventory_reservations.json": data["reservations"],
        "task_buckets.json": data["buckets"],
        "task_board_tasks.json": data["tasks"],
        "task_assignments.json": derive_task_assignments(data["tasks"]),
        "task_skill_requirements.json": derive_task_skill_requirements(data["tasks"]),
        "shift_publications.json": data["publications"],
    }
    for fname, content in fixtures.items():
        p = FIXTURES_DIR / fname
        p.write_text(json.dumps(content, indent=2), encoding="utf-8")
        counts[f"fixture_{fname}"] = len(content)

    # 3. SOP Documents & Manifest
    sop_manifest = []
    for sop in data["sops"]:
        doc_filename = f"{sop['id']}.md"
        doc_path = SOP_DOCS_DIR / doc_filename
        
        md_lines = [
            f"# {sop['title']}",
            f"**SOP ID:** {sop['id']} | **Version:** {sop['version']} | **Status:** {sop['status']}",
            f"**Process Area:** {sop['process_area']} | **Scope:** {sop['scope']}",
            f"**Applicable Roles:** {', '.join(sop['roles'])}",
            "",
            "## Procedure Sections",
            ""
        ]
        for anchor, title, body in sop["sections"]:
            md_lines.extend([
                f"### {anchor}: {title}",
                body,
                ""
            ])
        md_text = "\n".join(md_lines)
        doc_path.write_text(md_text, encoding="utf-8")

        sha256 = hashlib.sha256(md_text.encode("utf-8")).hexdigest()
        sop_manifest.append({
            "sop_id": sop["id"],
            "version_id": f"{sop['id']}@{sop['version']}",
            "title": sop["title"],
            "process_area": sop["process_area"],
            "document_status": sop["status"],
            "scope_type": sop["scope"],
            "applicable_roles": sop["roles"],
            "version": sop["version"],
            "file_name": doc_filename,
            "content_sha256": sha256,
            "sections_count": len(sop["sections"]),
        })

    (FIXTURES_DIR / "sop_manifest.json").write_text(json.dumps(sop_manifest, indent=2), encoding="utf-8")
    counts["sop_documents"] = len(sop_manifest)
    counts["sop_sections"] = sum(s["sections_count"] for s in sop_manifest)

    # 4. Scenario Events (The 13:55 check-in envelope)
    late_truck_event = {
        "contract_version": "1.0",
        "event_id": "evt-wms-000103",
        "source_system": "wms_oracle",
        "source_entity_type": "shipment",
        "source_record_id": "ASN-2026-11-27-003",
        "native_store_id": "RCV-04",
        "event_type": "shipment_checkin",
        "source_revision": 2,
        "event_time": make_dt(13, 55),
        "available_at": make_dt(13, 55),
        "correlation_id": "corr-asn-003",
        "payload": {
            "shipment_nbr": "ASN-2026-11-27-003",
            "facility_code": "RCV-04",
            "status": "at_dock",
            "expected_receipt_date": make_dt(12, 30),
            "actual_arrival_date": make_dt(13, 55),
            "dock_door": "DOCK-1",
            "processing_status": "running",
        }
    }
    (SCENARIOS_DIR / "late_truck_event.json").write_text(json.dumps(late_truck_event, indent=2), encoding="utf-8")

    # Write Manifest
    manifest = {
        "generator_version": "1.0.0",
        "seed": 42,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "store_id": STORE_ID,
        "demo_date": DEMO_DATE_STR,
        "counts": counts,
    }
    (MANIFESTS_DIR / "generation_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return manifest


if __name__ == "__main__":
    data = generate_all(seed=42)
    manifest = write_manifest_and_fixtures(data)
    print("Generation complete! Summary:")
    print(json.dumps(manifest, indent=2))
