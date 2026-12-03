# Store Operations POC — Complete Database Architecture & Table Reference

**Target Engine:** PostgreSQL 18+ (`store_ops_poc_demo`)  
**Scope:** Phase 1 — Canonical Schema, Source-Native Contracts, Deterministic Fixtures, Replay & Read-Only Evidence Views  
**Fictional Demo Store:** `Store-04` (`Riverside Mall – Store 04`, `America/New_York`, demo date `2026-11-27`)  
**Source Files Covered:**
- `migrations/001_initial_schema.sql` (40 tables + `evidence` schema)
- `migrations/002_views_and_roles.sql` (7 read-only evidence views + `lumix_reader` role)
- `src/generate_data.py`, `src/ingest.py`, `src/replay.py`, `src/db.py`, `src/oracle.py`
- `config/generator.yaml`, `config/policies.yaml`, `manifests/generation_manifest.json`

---

## 1. Purpose & Big Picture (For a New Reader)

This database powers a **Store Operations Proof-of-Concept (POC)** built for two primary store personas — the **Shift Lead / Store Manager** and **Store Associates** — plus a read-only AI assistant (**LumiX**).

Real retail stores do not run on one monolithic database. They rely on separate enterprise systems:
1. **OMS (Shopify-style)** — Customer orders, local pickup (BOPIS) promises, shipping, and local delivery.
2. **Receiving / WMS (Oracle WMS-style)** — Inbound truck ASNs, dock check-ins, carton counts, and damaged/short receipts.
3. **Task Board (Microsoft Planner-style)** — Store work items, swim-lane buckets, deadlines, effort estimates, and blockers.
4. **Workforce / Roster (Shifts-style)** — Staff directory, skills/certifications, shift windows, breaks, and attendance.
5. **SOP Library (SharePoint-style)** — Version-controlled Standard Operating Procedures scoped by store and role.
6. **Inventory & Loss Prevention** — Zone-level stock balances, order reservations, ledger adjustments, and security incidents.

This PostgreSQL database brings those independent feeds together into **one normalized, constraint-enforced operational store database** (`public` schema), while maintaining raw event audit trails, replay determinism, and a **read-only view layer** (`evidence` schema) for LumiX.

### How Data Flows Into the Database

```mermaid
flowchart TD
    G["src/generate_data.py (seed=42)"] --> M["master_data/*.json<br/>Store, Zones, Products, UOM, Native Mappings"]
    G --> F["source_fixtures/*.json & sop_documents/*.md<br/>OMS, WMS, Roster, Inventory, Tasks, SOPs"]
    G --> S["scenarios/late_truck_event.json<br/>Future Replay Event (13:55)"]
    M --> I["src/ingest.py (Baseline 09:00 ET)"]
    F --> I
    I --> PG[("PostgreSQL: store_ops_poc_demo<br/>40 Tables in public schema")]
    S --> R["src/replay.py (Replay up to 13:55 ET)"]
    R --> PG
    PG --> V["7 Read-Only Views in evidence schema"]
    V -. "SELECT only (lumix_reader)" .-> L["LumiX (Read-Only Evidence)"]
    PG -. "Phase 2" .-> D["Decision Engine & Shift Lead Approval API"]
```

### Important Distinction: Schema Readiness vs. Currently Seeded Data

Every table described in this document is **created by `migrations/001_initial_schema.sql`**. However, to avoid pre-seeding future demo answers and to separate Phase 1 P0 from P1/Phase 2 work, the tables fall into three population states:

| Population State | What It Means | Tables |
|---|---|---|
| **Populated by `src/ingest.py` (Baseline 09:00 ET)** | Loaded from `master_data/` and `source_fixtures/` for the P0 core store world (`Store-04`). | `stores` (1), `store_zones` (10), `product_master` (33), `product_uom_conversion` (66), `source_entity_mapping` (132), `roster_employees` (14), `employee_skills` (47), `roster_shifts` (5), `roster_shift_assignments` (14), `sop_documents` (5), `sop_sections` (19), `oms_orders` (22), `oms_fulfillment_orders` (22), `oms_order_line_items` (22), `rcv_shipment_headers` (3), `rcv_shipment_lines` (8), `store_inventory` (33), `inventory_reservations` (8), `task_board_buckets` (10), `shift_publications` (1), `source_reference_registry` (11), `task_board_tasks` (11) |
| **Populated by `src/replay.py` (13:55 Event)** | Populated when replaying the 13:55 late-truck event envelope (`evt-wms-000103`). | `source_event_log` (1), `replay_runs` (1), updates `rcv_shipment_headers` (`ASN-2026-11-27-003`) |
| **Schema-Ready / Unseeded P1 & Phase 2 Contracts** | Constraints, FKs, and indexes exist in `001_initial_schema.sql`, ready for P1 fixtures or Phase 2 runtime actions (intentionally empty at baseline). | **P1 Breadth:** `zone_travel_costs`, `work_intervals`, `inventory_adjustments`, `task_rules`, `task_skill_requirements`, `task_dependencies`, `task_assignments`, `task_blockers`, `lp_incidents`, `source_heartbeats`, `ingestion_rejections`, `source_data_versions`<br>**Phase 2 Runtime (must start empty):** `decision_proposals`, `decision_actions`, `rule_execution_log`, `lumix_interactions` |

> [!NOTE]
> `migrations/001_initial_schema.sql` defines **40 tables** in `public` (plus `schema_migrations` created by `src/db.py`), and `migrations/002_views_and_roles.sql` defines **7 views** in `evidence`. Note that `store_ops_poc_demo` is **not yet running as a live PostgreSQL instance** because PostgreSQL port binding requires running outside the sandbox; all SQL migrations and Python ingestion/replay scripts are ready on disk.

---

## 2. Complete Table-by-Table Reference (All 40 Tables)

### Domain 1: Core Reference & Master Data (6 Tables)

#### 1. `stores`
- **Objective:** Canonical store master record. Separates customer-facing trading hours (`09:00–21:00`) from internal operational staffing hours (`06:00–22:00`).
- **Currently Seeded:** `1` row (`Store-04`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `store_id` | `VARCHAR(10)` | **PRIMARY KEY** (e.g., `'Store-04'`) |
| `store_name` | `TEXT` | `NOT NULL` (e.g., `'Riverside Mall – Store 04'`) |
| `timezone` | `TEXT` | `NOT NULL` (e.g., `'America/New_York'`) |
| `address_line1` | `TEXT` | `NOT NULL` |
| `city` | `TEXT` | `NOT NULL` |
| `state` | `VARCHAR(2)` | `NOT NULL` |
| `zip` | `VARCHAR(10)` | `NOT NULL` |
| `store_type` | `TEXT` | `NOT NULL`, `CHECK (store_type IN ('Full-line', 'Outlet', 'Express'))` |
| `operating_open_time` | `TIME` | `NOT NULL` (`06:00:00` — 16h staffing window start) |
| `operating_close_time` | `TIME` | `NOT NULL` (`22:00:00` — 16h staffing window end) |
| `trading_open_time` | `TIME` | `NOT NULL` (`09:00:00` — customer door open) |
| `trading_close_time` | `TIME` | `NOT NULL` (`21:00:00` — customer door close) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 2. `store_zones`
- **Objective:** Defines physical zones inside a store (`sales_floor`, `stockroom`, `receiving_dock`, `fitting_room`, `checkout`, `break_room`) and max staff capacity. Composite `UNIQUE (zone_id, store_id)` lets downstream tables enforce same-store zone validity.
- **Currently Seeded:** `10` rows (`Z-FLOOR-A`, `Z-FLOOR-B`, `Z-FLOOR-C`, `Z-STOCK-1`, `Z-STOCK-2`, `Z-DOCK-1`, `Z-DOCK-2`, `Z-FITTING`, `Z-CHECKOUT`, `Z-BREAKRM`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `zone_id` | `VARCHAR(20)` | **PRIMARY KEY**, also `UNIQUE (zone_id, store_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` `ON DELETE RESTRICT` |
| `zone_name` | `TEXT` | `NOT NULL` |
| `zone_type` | `TEXT` | `NOT NULL`, `CHECK (zone_type IN ('sales_floor', 'stockroom', 'receiving_dock', 'fitting_room', 'checkout', 'break_room'))` |
| `capacity_staff` | `INT` | `CHECK (capacity_staff IS NULL OR capacity_staff >= 0)` |

---

#### 3. `zone_travel_costs`
- **Objective:** Explicit travel-time matrix (in minutes) between zones so proximity or task-switching rules can account for walking time instead of assuming zero travel.
- **Currently Seeded:** `0` rows (schema-ready P1 table).

| Column | Type | Constraints / Notes |
|---|---|---|
| `from_zone_id` | `VARCHAR(20)` | **PK (part 1)**, **FK** → `store_zones(zone_id)` `ON DELETE RESTRICT` |
| `to_zone_id` | `VARCHAR(20)` | **PK (part 2)**, **FK** → `store_zones(zone_id)` `ON DELETE RESTRICT` |
| `travel_minutes` | `INT` | `NOT NULL`, `CHECK (travel_minutes >= 0)` |
| `effective_version` | `VARCHAR(20)` | **PK (part 3)**, `NOT NULL DEFAULT '1.0'` |

---

#### 4. `product_master`
- **Objective:** Canonical product variant catalog (MDM). Ensures OMS, WMS, and Inventory all map to one consistent SKU, department, cost, and retail price.
- **Currently Seeded:** `33` rows across 6 departments (`electronics`, `apparel_men`, `apparel_women`, `footwear`, `accessories`, `home`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `product_id` | `VARCHAR(30)` | **PRIMARY KEY** (e.g., `'PRD-E01'`) |
| `canonical_sku` | `VARCHAR(40)` | `NOT NULL UNIQUE` (e.g., `'APL-IPAD-AIR-256-BLK'`) |
| `parent_style` | `VARCHAR(40)` | `NOT NULL` |
| `title` | `TEXT` | `NOT NULL` |
| `brand` | `TEXT` | `NOT NULL` |
| `department` | `TEXT` | `NOT NULL`, `CHECK (department IN ('electronics', 'apparel_men', 'apparel_women', 'footwear', 'accessories', 'home'))` |
| `color` | `TEXT` | `NOT NULL` |
| `size_label` | `TEXT` | `NOT NULL` |
| `base_uom` | `VARCHAR(10)` | `NOT NULL DEFAULT 'EACH' CHECK (base_uom IN ('EACH'))` |
| `unit_cost` | `NUMERIC(10,2)` | `NOT NULL CHECK (unit_cost >= 0)` |
| `unit_retail_price` | `NUMERIC(10,2)` | `NOT NULL CHECK (unit_retail_price >= 0)` |
| `gtin` | `VARCHAR(14)` | Nullable synthetic barcode |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 5. `product_uom_conversion`
- **Objective:** Converts vendor/receiving packaging units (`CASE`, `PACK`, `PALLET`) into canonical `EACH` base units (e.g., 1 CASE = 12 EACH for apparel/footwear, 6 EACH for electronics/home).
- **Currently Seeded:** `66` rows (`2` per product: `EACH` ×1 and `CASE` ×6 or ×12).

| Column | Type | Constraints / Notes |
|---|---|---|
| `conversion_id` | `SERIAL` | **PRIMARY KEY** |
| `product_id` | `VARCHAR(30)` | `NOT NULL`, **FK** → `product_master(product_id)` `ON DELETE RESTRICT` |
| `source_uom` | `VARCHAR(15)` | `NOT NULL CHECK (source_uom IN ('EACH', 'CASE', 'PACK', 'PALLET'))` |
| `base_uom` | `VARCHAR(10)` | `NOT NULL DEFAULT 'EACH' CHECK (base_uom = 'EACH')` |
| `multiplier` | `INT` | `NOT NULL CHECK (multiplier > 0)` |
| `effective_from` | `DATE` | `NOT NULL` |
| `effective_to` | `DATE` | Nullable |
| — | — | `UNIQUE (product_id, source_uom, effective_from)` |

---

#### 6. `source_entity_mapping`
- **Objective:** Crosswalk mapping independent native source IDs to canonical IDs (e.g., OMS `shop-004`, WMS `RCV-04`, Planner `PLAN-STORE-04`, Roster `North-4`, SharePoint `SITE-RIVERSIDE` → `Store-04`; `SHOP-<SKU>` / `ITM-<ID>` / `INV-<SKU>` → canonical SKU; `W-<EMP>` / `USR-<EMP>` → `EMP-04-xxx`).
- **Currently Seeded:** `132` rows (5 store mappings + 99 product mappings + 28 employee mappings).

| Column | Type | Constraints / Notes |
|---|---|---|
| `mapping_id` | `SERIAL` | **PRIMARY KEY** |
| `source_system` | `TEXT` | `NOT NULL CHECK (source_system IN ('oms_shopify', 'wms_oracle', 'planner', 'roster', 'inventory_sys', 'sop_sharepoint', 'lp_sys'))` |
| `entity_type` | `TEXT` | `NOT NULL CHECK (entity_type IN ('store', 'product_variant', 'employee', 'zone'))` |
| `native_id` | `TEXT` | `NOT NULL` |
| `scope_key` | `TEXT` | `NOT NULL DEFAULT 'GLOBAL'` |
| `canonical_id` | `TEXT` | `NOT NULL` |
| `effective_from` | `TIMESTAMPTZ` | `NOT NULL` |
| `effective_to` | `TIMESTAMPTZ` | Nullable |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| — | — | `UNIQUE (source_system, entity_type, native_id, scope_key, effective_from)` |
| `idx_sem_lookup` | Index | `(source_system, entity_type, native_id) WHERE is_active = TRUE` |

---

### Domain 2: Workforce / Roster · Shifts-Style (5 Tables)

#### 7. `roster_employees`
- **Objective:** Store personnel directory with role, employment classification, and weekly minute caps (synthetic `@example.invalid` emails only).
- **Currently Seeded:** `14` rows (`EMP-04-001` to `EMP-04-014`: 1 store manager, 2 shift leads, 8 associates, 1 specialist, 2 seasonal).

| Column | Type | Constraints / Notes |
|---|---|---|
| `employee_id` | `VARCHAR(20)` | **PRIMARY KEY**, also `UNIQUE (employee_id, store_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` `ON DELETE RESTRICT` |
| `first_name` | `TEXT` | `NOT NULL` |
| `last_name` | `TEXT` | `NOT NULL` |
| `display_name` | `TEXT` | `NOT NULL` |
| `email` | `TEXT` | `NOT NULL CHECK (email LIKE '%@example.invalid')` |
| `phone` | `TEXT` | `NOT NULL` |
| `role` | `TEXT` | `NOT NULL CHECK (role IN ('store_manager', 'shift_lead', 'associate', 'specialist', 'seasonal'))` |
| `employment_type` | `TEXT` | `NOT NULL CHECK (employment_type IN ('full_time', 'part_time', 'seasonal'))` |
| `max_weekly_minutes` | `INT` | `NOT NULL CHECK (max_weekly_minutes > 0 AND max_weekly_minutes <= 3600)` |
| `hire_date` | `DATE` | `NOT NULL` |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `photo_url` | `TEXT` | Nullable |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 8. `employee_skills`
- **Objective:** Tracks employee qualifications, proficiency levels (1–5), and certification expiry dates so scheduling rules only assign qualified staff.
- **Currently Seeded:** `47` skill rows across the 14 employees.

| Column | Type | Constraints / Notes |
|---|---|---|
| `employee_id` | `VARCHAR(20)` | **PK (part 1)**, **FK** → `roster_employees(employee_id)` `ON DELETE RESTRICT` |
| `skill_code` | `VARCHAR(30)` | **PK (part 2)**, `CHECK (skill_code IN ('CASHIER', 'RECEIVING', 'PICKUP', 'RETURNS', 'FORKLIFT', 'VISUAL_MERCH', 'ELECTRONICS', 'FITTING_ROOM', 'CUSTOMER_SERVICE', 'LOSS_PREVENTION'))` |
| `skill_name` | `TEXT` | `NOT NULL` |
| `proficiency` | `INT` | `NOT NULL CHECK (proficiency BETWEEN 1 AND 5)` |
| `certified_on` | `DATE` | `NOT NULL` |
| `cert_expires` | `DATE` | `CHECK (cert_expires IS NULL OR cert_expires >= certified_on)` |

---

#### 9. `roster_shifts`
- **Objective:** Dated shift blueprints across the 16-hour operating day (`Opening`, `Mid-Day`, `Closing`, `Receiving Window`, `Flex Floor Coverage`), with minimum headcount and break policies.
- **Currently Seeded:** `5` rows (`SHIFT-OPEN`, `SHIFT-MID`, `SHIFT-CLOSE`, `SHIFT-RECV`, `SHIFT-FLEX`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `shift_id` | `VARCHAR(30)` | **PRIMARY KEY**, also `UNIQUE (shift_id, store_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` `ON DELETE RESTRICT` |
| `shift_name` | `TEXT` | `NOT NULL` |
| `shift_date` | `DATE` | `NOT NULL` |
| `start_time` | `TIMESTAMPTZ` | `NOT NULL` (`CHECK (start_time < end_time)`) |
| `end_time` | `TIMESTAMPTZ` | `NOT NULL` |
| `min_headcount` | `INT` | `NOT NULL CHECK (min_headcount >= 1)` |
| `break_duration_minutes` | `INT` | `NOT NULL CHECK (break_duration_minutes >= 0)` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('draft', 'published', 'active', 'completed'))` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 10. `roster_shift_assignments`
- **Objective:** Assigns specific employees to shifts, zones, and shift roles, tracking planned vs. actual clock-in/out, break windows, and attendance status (including `called_out` for `EMP-04-013`).
- **Currently Seeded:** `14` rows (`SA-001` to `SA-014`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `assignment_id` | `VARCHAR(30)` | **PRIMARY KEY** |
| `shift_id` | `VARCHAR(30)` | `NOT NULL`, **FK** → `roster_shifts(shift_id)` & `(shift_id, store_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `employee_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `roster_employees(employee_id)` & `(employee_id, store_id)` |
| `role_during_shift` | `TEXT` | `NOT NULL CHECK (role_during_shift IN ('store_manager', 'shift_lead', 'floor', 'cashier', 'stockroom', 'receiving', 'returns', 'fitting_room', 'pickup'))` |
| `zone_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `store_zones(zone_id, store_id)` |
| `planned_start` / `planned_end` | `TIMESTAMPTZ` | `NOT NULL`, `CHECK (planned_start < planned_end)` |
| `actual_clock_in` / `actual_clock_out` | `TIMESTAMPTZ` | Nullable |
| `break_start` / `break_end` | `TIMESTAMPTZ` | `CHECK (break_start IS NULL OR break_end IS NULL OR break_start < break_end)` |
| `is_paid_break` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('scheduled', 'confirmed', 'active', 'on_break', 'completed', 'no_show', 'called_out', 'swapped'))` |
| `available_minutes` | `INT` | `NOT NULL CHECK (available_minutes >= 0)` |
| `notes` | `TEXT` | Nullable |
| `source_revision` | `INT` | `NOT NULL DEFAULT 1` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 11. `work_intervals`
- **Objective:** Half-open `[start_at, end_at)` time intervals per employee (`scheduled_shift`, `fixed_duty`, `break`, `absence`, `flex`, `actual_clock`) used to calculate exact contiguous free capacity and workweek hours without double-counting.
- **Currently Seeded:** `0` rows (schema-ready P0/P1 contract; Golden oracle currently uses `src/oracle.py` parameters).

| Column | Type | Constraints / Notes |
|---|---|---|
| `interval_id` | `VARCHAR(40)` | **PRIMARY KEY** |
| `employee_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `roster_employees(employee_id, store_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL` |
| `work_date` | `DATE` | `NOT NULL` |
| `interval_kind` | `TEXT` | `NOT NULL CHECK (interval_kind IN ('scheduled_shift', 'fixed_duty', 'break', 'absence', 'flex', 'actual_clock'))` |
| `start_at` / `end_at` | `TIMESTAMPTZ` | `NOT NULL`, `CHECK (start_at < end_at)` |
| `is_paid` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `zone_id` | `VARCHAR(20)` | Nullable, **FK** → `store_zones(zone_id, store_id)` |
| `source_system` | `TEXT` | `NOT NULL DEFAULT 'roster'` |
| `source_revision` | `INT` | `NOT NULL DEFAULT 1` |
| `idx_wi_emp_date` | Index | `(employee_id, work_date, start_at)` |

---

### Domain 3: OMS · Shopify-Style (3 Tables)

#### 12. `oms_orders`
- **Objective:** Customer order header modeled on Shopify Orders (`order_id`, `order_name` like `#10041`, `financial_status`, `fulfillment_status`, and database-enforced total math).
- **Currently Seeded:** `22` rows (`#10041`–`#10048` for the 14:20 pickup crunch + `#100101`–`#100114` background orders).

| Column | Type | Constraints / Notes |
|---|---|---|
| `order_id` | `BIGINT` | **PRIMARY KEY**, also `UNIQUE (order_id, store_id)` |
| `order_name` | `TEXT` | `NOT NULL` (e.g., `'#10041'`) |
| `native_order_id` | `TEXT` | `NOT NULL`, `UNIQUE (native_order_id, store_id)` (e.g., `'gid://shopify/Order/5001000010041'`) |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `customer_first_name` / `last_name` | `TEXT` | `NOT NULL` (synthetic) |
| `customer_email` | `TEXT` | `NOT NULL CHECK (customer_email LIKE '%@example.invalid')` |
| `customer_phone` | `TEXT` | `NOT NULL` |
| `financial_status` | `TEXT` | `NOT NULL CHECK (financial_status IN ('paid', 'partially_refunded', 'refunded', 'pending'))` |
| `fulfillment_status` | `TEXT` | `NOT NULL CHECK (fulfillment_status IN ('unfulfilled', 'partially_fulfilled', 'fulfilled', 'restocked'))` |
| `subtotal_amount` / `discount_amount` / `tax_amount` | `NUMERIC(10,2)` | `NOT NULL CHECK (>= 0)` |
| `order_total` | `NUMERIC(10,2)` | `NOT NULL CHECK (order_total = subtotal_amount - discount_amount + tax_amount)` |
| `currency` | `VARCHAR(3)` | `NOT NULL DEFAULT 'USD' CHECK (currency = 'USD')` |
| `tags` / `note` | `TEXT` | Nullable |
| `source_name` | `TEXT` | `NOT NULL CHECK (source_name IN ('web', 'pos', 'mobile_app', 'phone'))` |
| `source_revision` | `INT` | `NOT NULL DEFAULT 1` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `cancelled_at` / `cancel_reason` | `TIMESTAMPTZ` / `TEXT` | `cancel_reason IN ('customer', 'fraud', 'inventory', 'other')` |

---

#### 13. `oms_fulfillment_orders`
- **Objective:** Models Shopify `FulfillmentOrder` commitments — separates order payment from fulfillment method (`pickup`, `local_delivery`, `shipping`), promised deadlines (`fulfill_at`, `fulfill_by`), and pickup staging/collection timestamps.
- **Currently Seeded:** `22` rows (`8` open pickups due `14:20`, `5` morning closed pickups, `9` open afternoon pickup/shipping/local delivery orders).

| Column | Type | Constraints / Notes |
|---|---|---|
| `fulfillment_order_id` | `BIGINT` | **PRIMARY KEY**, also `UNIQUE (fulfillment_order_id, order_id, store_id)` |
| `order_id` / `store_id` | `BIGINT` / `VARCHAR(10)` | `NOT NULL`, composite **FK** → `oms_orders(order_id, store_id)` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('open', 'in_progress', 'closed', 'cancelled', 'incomplete', 'on_hold'))` |
| `delivery_method_type` | `TEXT` | `NOT NULL CHECK (delivery_method_type IN ('pickup', 'local_delivery', 'shipping'))` |
| `assigned_location_name` | `TEXT` | `NOT NULL` |
| `fulfill_at` / `fulfill_by` | `TIMESTAMPTZ` | `NOT NULL` (promised ready time / hard deadline) |
| `pickup_ready_at` / `pickup_collected_at` | `TIMESTAMPTZ` | `CHECK (pickup_collected_at IS NULL OR pickup_ready_at IS NOT NULL)` |
| `request_status` | `TEXT` | `NOT NULL CHECK (request_status IN ('unsubmitted', 'submitted', 'accepted', 'rejected'))` |
| `source_revision` | `INT` | `NOT NULL DEFAULT 1` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `idx_oms_fo_store_status` | Index | `(store_id, status, fulfill_by)` |

---

#### 14. `oms_order_line_items`
- **Objective:** Line-item SKU quantities, prices, and fulfillment status. Composite FK enforces that a line item cannot point to an `order_id` or `store_id` different from its parent `fulfillment_order`.
- **Currently Seeded:** `22` rows.

| Column | Type | Constraints / Notes |
|---|---|---|
| `line_item_id` | `BIGINT` | **PRIMARY KEY** |
| `fulfillment_order_id`, `order_id`, `store_id` | `BIGINT`, `BIGINT`, `VARCHAR(10)` | `NOT NULL`, composite **FK** → `oms_fulfillment_orders(fulfillment_order_id, order_id, store_id)` |
| `product_id` | `VARCHAR(30)` | `NOT NULL`, **FK** → `product_master(product_id)` |
| `native_sku` | `TEXT` | `NOT NULL` (e.g., `'SHOP-APL-IPAD-AIR-256-BLK'`) |
| `sku` | `VARCHAR(40)` | `NOT NULL`, **FK** → `product_master(canonical_sku)` |
| `product_title` / `variant_title` | `TEXT` | `NOT NULL` |
| `quantity` | `INT` | `NOT NULL CHECK (quantity > 0)` |
| `fulfilled_quantity` | `INT` | `NOT NULL DEFAULT 0 CHECK (fulfilled_quantity >= 0 AND fulfilled_quantity <= quantity)` |
| `unit_price` | `NUMERIC(10,2)` | `NOT NULL CHECK (unit_price >= 0)` |
| `line_total` | `NUMERIC(10,2)` | `NOT NULL CHECK (line_total = unit_price * quantity)` |
| `requires_shipping` | `BOOLEAN` | `NOT NULL` |
| `fulfillment_status` | `TEXT` | `NOT NULL CHECK (fulfillment_status IN ('unfulfilled', 'fulfilled', 'partial', 'cancelled'))` |
| `location_id` | `TEXT` | `NOT NULL` (`'shop-004'`) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

### Domain 4: Receiving · Oracle WMS-Style (2 Tables)

#### 15. `rcv_shipment_headers`
- **Objective:** Inbound ASN/truck header modeled on Oracle WMS Cloud (`IB_SHIPMENT`), tracking expected vs. actual arrival timestamps, BOL, carrier, dock door, and receipt completion separately from check-in.
- **Currently Seeded:** `3` rows (`ASN-2026-11-27-001` morning received, `ASN-2026-11-27-003` late truck expected `12:30` / check-in `13:55`, `ASN-2026-11-27-004` afternoon `in_transit`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `shipment_header_id` | `BIGINT` | **PRIMARY KEY** |
| `shipment_nbr` | `VARCHAR(30)` | `NOT NULL UNIQUE` (e.g., `'ASN-2026-11-27-003'`) |
| `company_code` | `VARCHAR(10)` | `NOT NULL` (`'G10X'`) |
| `facility_code` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` (`'Store-04'`) |
| `native_facility_code` | `TEXT` | `NOT NULL` (`'RCV-04'`) |
| `extern_shipment_nbr` | `VARCHAR(30)` | `NOT NULL` (ERP PO ref) |
| `vendor_name` / `vendor_code` | `TEXT` / `VARCHAR(20)` | `NOT NULL` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('created', 'in_transit', 'at_dock', 'in_receiving', 'received', 'closed', 'cancelled'))` |
| `shipped_date` / `expected_receipt_date` | `TIMESTAMPTZ` | `NOT NULL` |
| `actual_arrival_date` / `receipt_completed_at` | `TIMESTAMPTZ` | Nullable |
| `bill_of_lading` / `carrier_code` | `VARCHAR(30)` / `VARCHAR(20)` | `NOT NULL` |
| `mode_of_transport` | `TEXT` | `NOT NULL CHECK (mode_of_transport IN ('truck', 'parcel', 'ltl'))` |
| `total_cases` / `total_units` | `INT` | `NOT NULL CHECK (>= 0)` |
| `dock_door` / `receipt_num` | `VARCHAR(10)` / `VARCHAR(20)` | Nullable |
| `processing_status` | `TEXT` | `NOT NULL CHECK (processing_status IN ('pending', 'running', 'complete', 'error'))` |
| `source_revision` | `INT` | `NOT NULL DEFAULT 1` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `idx_rcv_hdr_status_eta` | Index | `(facility_code, status, expected_receipt_date)` |

---

#### 16. `rcv_shipment_lines`
- **Objective:** Carton/SKU-level ASN manifest lines with UOM conversion (`base_units_expected = quantity_shipped * uom_multiplier`) and mutually exclusive scan reconciliation (`accepted + damaged + rejected = scanned`).
- **Currently Seeded:** `8` rows (2 on ASN-001, 4 on ASN-003, 2 on ASN-004).

| Column | Type | Constraints / Notes |
|---|---|---|
| `shipment_line_id` | `BIGINT` | **PRIMARY KEY** |
| `shipment_header_id` | `BIGINT` | `NOT NULL`, **FK** → `rcv_shipment_headers(shipment_header_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `line_nbr` | `INT` | `NOT NULL CHECK (line_nbr >= 1)`, `UNIQUE (shipment_header_id, line_nbr)` |
| `product_id` | `VARCHAR(30)` | Nullable (supports wrong-SKU quarantine), **FK** → `product_master(product_id)` |
| `native_item_code` / `item_code` / `item_description` | `TEXT` / `VARCHAR(40)` / `TEXT` | `NOT NULL` |
| `po_nbr` / `uom` / `uom_multiplier` | `VARCHAR(20)` / `VARCHAR(15)` / `INT` | `uom_multiplier > 0` |
| `quantity_shipped` | `INT` | `NOT NULL CHECK (quantity_shipped >= 0)` |
| `base_units_expected` | `INT` | `NOT NULL CHECK (base_units_expected = quantity_shipped * uom_multiplier)` |
| `base_units_scanned`, `accepted`, `damaged`, `rejected` | `INT` | `NOT NULL DEFAULT 0 CHECK (>= 0)`, `CHECK (accepted + damaged + rejected = scanned)` |
| `lpn_nbr` | `VARCHAR(30)` | `NOT NULL` |
| `container_type` | `TEXT` | `NOT NULL CHECK (container_type IN ('carton', 'pallet', 'tote'))` |
| `transaction_type` | `TEXT` | `NOT NULL CHECK (transaction_type IN ('ship', 'receive', 'correct', 'return'))` |
| `shipment_line_status` | `TEXT` | `NOT NULL CHECK (shipment_line_status IN ('expected', 'received', 'short', 'over', 'damaged', 'rejected', 'wrong_sku'))` |
| `putaway_zone` | `VARCHAR(20)` | `NOT NULL`, **FK** → `store_zones(zone_id, store_id)` |
| `received_by` / `received_at` | `VARCHAR(20)` / `TIMESTAMPTZ` | `received_by` **FK** → `roster_employees(employee_id, store_id)` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

### Domain 5: Inventory & Reservations (3 Tables)

#### 17. `store_inventory`
- **Objective:** Location-aware (`store_id × product_id × zone_id`) stock snapshot. Uses PostgreSQL `GENERATED ALWAYS AS ... STORED` columns so physical, sellable, and available-to-promise balances cannot drift out of sync.
- **Currently Seeded:** `33` rows (1 per product).

| Column | Type | Constraints / Notes |
|---|---|---|
| `inventory_id` | `SERIAL` | **PRIMARY KEY** |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `product_id` / `sku` | `VARCHAR(30)` / `VARCHAR(40)` | `NOT NULL`, **FK**s → `product_master(product_id)` & `(canonical_sku)` |
| `zone_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `store_zones(zone_id, store_id)`, `UNIQUE (store_id, product_id, zone_id)` |
| `floor_sellable`, `backroom_sellable`, `staged_sellable`, `nonsellable`, `active_reserved_sellable` | `INT` | `NOT NULL DEFAULT 0 CHECK (>= 0)` |
| `physical_on_hand` | `INT` | **GENERATED:** `floor_sellable + backroom_sellable + staged_sellable + nonsellable` |
| `sellable_on_hand` | `INT` | **GENERATED:** `floor_sellable + backroom_sellable + staged_sellable` |
| `available_to_promise` | `INT` | **GENERATED:** `(floor_sellable + backroom_sellable + staged_sellable) - active_reserved_sellable` |
| — | — | `CHECK (active_reserved_sellable <= floor_sellable + backroom_sellable + staged_sellable)` |
| `reorder_point` | `INT` | `NOT NULL DEFAULT 5 CHECK (reorder_point >= 0)` |
| `last_cycle_count_date` / `qty` | `DATE` / `INT` | `last_cycle_count_qty >= 0` |
| `as_of_time` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `idx_inv_store_sku` | Index | `(store_id, sku)` |

---

#### 18. `inventory_reservations`
- **Objective:** Tracks active BOPIS/order reservations against inventory so stock cannot be double-promised across orders. Partial unique index prevents two active reservations on the same order line.
- **Currently Seeded:** `8` rows (`RES-PU-001` to `RES-PU-008`, 48h hold).

| Column | Type | Constraints / Notes |
|---|---|---|
| `reservation_id` | `VARCHAR(40)` | **PRIMARY KEY** |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `product_id` | `VARCHAR(30)` | `NOT NULL`, **FK** → `product_master(product_id)` |
| `zone_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `store_zones(zone_id, store_id)` |
| `order_id`, `fulfillment_order_id` | `BIGINT` | `NOT NULL`, composite **FK** → `oms_fulfillment_orders(fulfillment_order_id, order_id, store_id)` |
| `line_item_id` | `BIGINT` | `NOT NULL`, **FK** → `oms_order_line_items(line_item_id)` |
| `quantity` | `INT` | `NOT NULL CHECK (quantity > 0)` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('active', 'fulfilled', 'released', 'expired'))` |
| `expires_at`, `created_at`, `updated_at` | `TIMESTAMPTZ` | `created_at` & `updated_at` `NOT NULL` |
| `uq_active_reservation_line` | Unique Index | `(line_item_id) WHERE status = 'active'` |

---

#### 19. `inventory_adjustments`
- **Objective:** Immutable stock movement/adjustment ledger (`opening_balance`, `cycle_count`, `receiving`, `damage`, `theft`, `return`, `transfer`, `markdown`, `correction`, `pickup_collected`) enforcing `quantity_after = quantity_before + quantity_change`.
- **Currently Seeded:** `0` rows (schema-ready P1 ledger).

| Column | Type | Constraints / Notes |
|---|---|---|
| `adjustment_id` | `SERIAL` | **PRIMARY KEY** |
| `store_id` / `product_id` / `sku` / `zone_id` | `VARCHAR` | `NOT NULL`, **FK**s → `stores`, `product_master`, `store_zones(zone_id, store_id)` |
| `adjustment_type` | `TEXT` | `NOT NULL CHECK (...)` |
| `source_uom` | `VARCHAR(15)` | `NOT NULL DEFAULT 'EACH'` |
| `quantity_before` / `change` / `after` | `INT` | `CHECK (quantity_before >= 0)`, `CHECK (quantity_after = quantity_before + quantity_change AND quantity_after >= 0)` |
| `reason_code`, `reference_type`, `reference_id` | `TEXT` | `NOT NULL` |
| `adjusted_by` / `approved_by` | `VARCHAR(20)` | **FK** → `roster_employees(employee_id, store_id)` |
| `adjusted_at` / `notes` | `TIMESTAMPTZ` / `TEXT` | `adjusted_at` `NOT NULL` |

---

### Domain 6: SOP Library · SharePoint-Style (2 Tables)

#### 20. `sop_documents`
- **Objective:** Versioned SharePoint-style SOP catalog. Fixes the `"ALL"` fake-store FK bug via `scope_type` (`'global'` requires `store_id IS NULL`; `'store'` requires non-null `store_id`) and enforces approval metadata before `approved` status. Stores SHA-256 hash of the actual `.md` file.
- **Currently Seeded:** `5` approved global SOP documents (`SOP-RCV-001@v2.0`, `SOP-PU-001@v1.2`, `SOP-PU-002@v2.1`, `SOP-PU-003@v1.0`, `SOP-LP-001@v1.5`) backed by `.md` files in `source_fixtures/sop_documents/`.

| Column | Type | Constraints / Notes |
|---|---|---|
| `version_id` | `VARCHAR(40)` | **PRIMARY KEY** (e.g., `'SOP-PU-002@v2.1'`), also `UNIQUE (sop_id, version_id)` |
| `sop_id` | `VARCHAR(30)` | `NOT NULL` |
| `scope_type` | `TEXT` | `NOT NULL CHECK (scope_type IN ('global', 'store'))` |
| `store_id` | `VARCHAR(10)` | **FK** → `stores(store_id)`, `CHECK ((scope_type = 'global' AND store_id IS NULL) OR (scope_type = 'store' AND store_id IS NOT NULL))` |
| `title` | `TEXT` | `NOT NULL` |
| `process_area` | `TEXT` | `NOT NULL CHECK (process_area IN ('receiving', 'pickup_fulfillment', 'returns', 'loss_prevention', 'cash_handling', 'visual_merchandising', 'safety', 'customer_service', 'opening_closing'))` |
| `document_status` | `TEXT` | `NOT NULL CHECK (document_status IN ('draft', 'in_review', 'approved', 'archived', 'superseded'))` |
| `applicable_roles` | `TEXT[]` | `NOT NULL` |
| `effective_date`, `effective_end_date`, `next_review_date` | `DATE` | `effective_date` & `next_review_date` `NOT NULL` |
| `version_major` / `version_minor` | `INT` | `NOT NULL CHECK (>= 0)` |
| `compliance_category` | `TEXT` | `NOT NULL CHECK (compliance_category IN ('internal', 'osha', 'ada', 'pci_dss'))` |
| `author`, `approved_by`, `approved_at` | `TEXT` / `TIMESTAMPTZ` | `CHECK (document_status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL))` |
| `source_uri`, `file_path`, `content_sha256` | `TEXT` / `VARCHAR(64)` | `NOT NULL` |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `idx_sop_scope_status` | Index | `(sop_id, document_status, scope_type, store_id)` |

---

#### 21. `sop_sections`
- **Objective:** Granular, immutable sections tied to an exact `(sop_id, version_id)` so LumiX can cite an exact approved section anchor rather than an unversioned document name.
- **Currently Seeded:** `19` rows (across the 5 SOP documents).

| Column | Type | Constraints / Notes |
|---|---|---|
| `section_id` | `VARCHAR(50)` | **PRIMARY KEY** (e.g., `'SOP-PU-001@v1.2#S01'`) |
| `sop_id` / `version_id` | `VARCHAR(30)` / `VARCHAR(40)` | `NOT NULL`, composite **FK** → `sop_documents(sop_id, version_id)` |
| `section_anchor` / `section_number` | `VARCHAR(20)` / `VARCHAR(10)` | `NOT NULL`, `UNIQUE (version_id, section_anchor)` |
| `section_title` / `body_text` | `TEXT` | `NOT NULL` |
| `applicable_roles` / `keywords` | `TEXT[]` | `NOT NULL` |
| `has_checklist` / `checklist_json` | `BOOLEAN` / `JSONB` | `has_checklist NOT NULL DEFAULT FALSE` |
| `order_index` | `INT` | `NOT NULL` |

---

### Domain 7: Policies, Task Board · Planner-Style, Blockers & Publications (9 Tables)

#### 22. `task_rules`
- **Objective:** Declarative store policy contracts (`RULE-001` through `RULE-010`) specifying rule type, hard-vs-soft constraint flag, structured JSON conditions/actions, and evaluation priority.
- **Currently Seeded:** `0` rows in DB (defined in `config/policies.yaml` and tested via `src/oracle.py`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `rule_id` | `VARCHAR(30)` | **PRIMARY KEY** |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `policy_version` | `VARCHAR(20)` | `NOT NULL DEFAULT '1.0.0'` |
| `rule_name` / `rule_description` | `TEXT` | `NOT NULL` |
| `rule_type` | `TEXT` | `NOT NULL CHECK (rule_type IN ('deadline_enforcement', 'capacity_protection', 'skill_requirement', 'priority_escalation', 'break_compliance', 'safety_minimum', 'compliance_overdue', 'lp_response', 'inventory_variance', 'overtime_warning'))` |
| `is_hard_constraint` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| `condition_json` / `action_json` | `JSONB` | `NOT NULL` |
| `effective_from` / `is_active` / `priority_order` / `created_at` | `DATE`/`BOOLEAN`/`INT`/`TIMESTAMPTZ` | `NOT NULL` |

---

#### 23. `task_board_buckets`
- **Objective:** Planner-style swim-lane columns organizing all 10 store operational areas.
- **Currently Seeded:** `10` rows (`BKT-PICKUP`, `BKT-RECV`, `BKT-FLOOR`, `BKT-RETURNS`, `BKT-LP`, `BKT-COMPLY`, `BKT-MAINT`, `BKT-VMERCH`, `BKT-CUST-SVC`, `BKT-HANDOVER`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `bucket_id` | `VARCHAR(20)` | **PRIMARY KEY**, `UNIQUE (bucket_id, store_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `bucket_name` | `TEXT` | `NOT NULL` |
| `order_hint` | `INT` | `NOT NULL` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 24. `shift_publications`
- **Objective:** Versioned, immutable snapshots of the published shift plan created by a Shift Lead (`PUB-001` baseline rev 1; future revisions added only through authorized publication actions).
- **Currently Seeded:** `1` baseline row (`PUB-001`, revision `1`, `shift_start` at `06:15` by `EMP-04-002`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `publication_id` | `VARCHAR(30)` | **PRIMARY KEY** |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `shift_id` | `VARCHAR(30)` | `NOT NULL`, **FK** → `roster_shifts(shift_id, store_id)` |
| `published_by` | `VARCHAR(20)` | `NOT NULL`, **FK** → `roster_employees(employee_id, store_id)` |
| `published_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `revision` | `INT` | `NOT NULL CHECK (revision >= 1)`, `UNIQUE (store_id, revision)` |
| `task_snapshot` | `JSONB` | `NOT NULL` |
| `trigger_event` | `TEXT` | `NOT NULL CHECK (trigger_event IN ('shift_start', 'truck_arrival', 'blocker_escalation', 'manual_replan', 'staffing_change'))` |
| `notes` | `TEXT` | Nullable |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('active', 'superseded'))` |
| `idempotency_key` | `TEXT` | `NOT NULL UNIQUE` |

---

#### 25. `source_reference_registry`
- **Objective:** Typed registry replacing unconstrained polymorphic IDs so every task's `(source_type, source_reference_id, store_id)` is verified to exist in the same store.
- **Currently Seeded:** `11` rows (matching the 11 seeded tasks).

| Column | Type | Constraints / Notes |
|---|---|---|
| `source_type` | `TEXT` | **PK (part 1)**, `CHECK (source_type IN ('oms_pickup', 'receiving', 'inventory', 'lp_incident', 'compliance', 'maintenance', 'visual_merch', 'customer_service', 'handover', 'manual'))` |
| `source_reference_id` | `TEXT` | **PK (part 2)** |
| `store_id` | `VARCHAR(10)` | **PK (part 3)**, **FK** → `stores(store_id)` |
| `target_table` | `TEXT` | `NOT NULL` |
| `source_system` | `TEXT` | `NOT NULL` |
| `source_revision` | `INT` | `NOT NULL DEFAULT 1` |

---

#### 26. `task_board_tasks`
- **Objective:** Central operational work table modeled on Planner plus Phase 1 scheduling contracts: explicit lifecycle `status`, `estimated_duration_minutes`, `remaining_duration_minutes`, `is_deferrable`, `is_preemptible`, immutable `original_due_at`, `required_staff_count`, SOP version link, and optimistic concurrency `row_version`.
- **Currently Seeded:** `11` rows (`TSK-PU-001`..`008` at 4 min each, `TSK-FLR-010` deferrable 20 min, `TSK-RCV-003` dock unload 30 min / 2 staff, `TSK-CMP-001` morning safety completed).

| Column | Type | Constraints / Notes |
|---|---|---|
| `task_id` | `VARCHAR(30)` | **PRIMARY KEY**, `UNIQUE (task_id, store_id)` |
| `native_task_id` | `TEXT` | `NOT NULL` (e.g., `'PLN-TSK-PU-001'`) |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `bucket_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `task_board_buckets(bucket_id, store_id)` |
| `title` / `description` | `TEXT` | `NOT NULL` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('not_started', 'in_progress', 'blocked', 'completed', 'cancelled'))` |
| `priority` / `original_priority` | `INT` | `NOT NULL CHECK (BETWEEN 1 AND 10)` |
| `percent_complete` | `INT` | `NOT NULL DEFAULT 0 CHECK (percent_complete IN (0, 25, 50, 75, 100))` |
| `estimated_duration_minutes` | `INT` | `NOT NULL CHECK (> 0)` |
| `remaining_duration_minutes` | `INT` | `NOT NULL CHECK (>= 0 AND <= estimated_duration_minutes)`, `CHECK (status <> 'completed' OR remaining_duration_minutes = 0)` |
| `required_staff_count` | `INT` | `NOT NULL DEFAULT 1 CHECK (>= 1)` |
| `is_deferrable` / `is_preemptible` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| `zone_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `store_zones(zone_id, store_id)` |
| `assigned_to`, `assigned_by`, `completed_by` | `VARCHAR(20)` | Nullable **FK**s → `roster_employees(employee_id, store_id)` |
| `earliest_start_at`, `original_due_at`, `due_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `planned_start_at`, `planned_end_at` | `TIMESTAMPTZ` | `CHECK (planned_start_at IS NULL OR planned_end_at IS NULL OR planned_start_at < planned_end_at)` |
| `actual_started_at`, `actual_completed_at` | `TIMESTAMPTZ` | Nullable |
| `source_type`, `source_reference_id` | `TEXT` | `NOT NULL`, composite **FK** → `source_reference_registry(source_type, source_reference_id, store_id)` |
| `applied_categories` / `checklist_json` | `TEXT[]` / `JSONB` | Default empty array / nullable |
| `has_blocker`, `blocker_reported_at`, `blocker_reason` | `BOOLEAN` / `TIMESTAMPTZ` / `TEXT` | `CHECK (status <> 'blocked' OR has_blocker = TRUE)` |
| `sop_id`, `sop_version_id` | `VARCHAR(30)` / `VARCHAR(40)` | Composite **FK** → `sop_documents(sop_id, version_id)` |
| `plan_revision` / `published_in` / `row_version` | `INT` / `VARCHAR(30)` / `INT` | `published_in` **FK** → `shift_publications(publication_id)` |
| `order_hint` / `created_at` / `updated_at` | `TEXT` / `TIMESTAMPTZ` | `NOT NULL` |
| `idx_tbt_store_status_due` | Index | `(store_id, status, due_at)` |

---

#### 27. `task_skill_requirements`
- **Objective:** Defines required skill codes, minimum proficiency, valid-certification requirement, and headcount for each task.
- **Currently Seeded:** `0` rows (schema-ready P0 contract).

| Column | Type | Constraints / Notes |
|---|---|---|
| `task_id` | `VARCHAR(30)` | **PK (part 1)**, **FK** → `task_board_tasks(task_id)` |
| `skill_code` | `VARCHAR(30)` | **PK (part 2)**, `CHECK (skill_code IN (...))` |
| `min_proficiency` | `INT` | `NOT NULL DEFAULT 1 CHECK (BETWEEN 1 AND 5)` |
| `require_valid_cert` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `required_count` | `INT` | `NOT NULL DEFAULT 1 CHECK (>= 1)` |
| `all_workers_must_qualify` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |

---

#### 28. `task_dependencies`
- **Objective:** Precedence constraints (`finish_to_start`) between predecessor and successor tasks; prevents self-dependencies.
- **Currently Seeded:** `0` rows (schema-ready P0 contract).

| Column | Type | Constraints / Notes |
|---|---|---|
| `predecessor_task_id` | `VARCHAR(30)` | **PK (part 1)**, **FK** → `task_board_tasks(task_id)` |
| `successor_task_id` | `VARCHAR(30)` | **PK (part 2)**, **FK** → `task_board_tasks(task_id)` |
| `dependency_type` | `TEXT` | `NOT NULL DEFAULT 'finish_to_start' CHECK (dependency_type IN ('finish_to_start'))`, `CHECK (predecessor_task_id <> successor_task_id)` |

---

#### 29. `task_assignments`
- **Objective:** Multi-worker assignment slots for team tasks (e.g., 2 dock workers on a 30-min unload = 60 worker-minutes without duplicating the task row).
- **Currently Seeded:** `0` rows (schema-ready P0 contract).

| Column | Type | Constraints / Notes |
|---|---|---|
| `task_assignment_id` | `VARCHAR(40)` | **PRIMARY KEY** |
| `task_id`, `store_id` | `VARCHAR(30)`, `VARCHAR(10)` | `NOT NULL`, composite **FK** → `task_board_tasks(task_id, store_id)` |
| `employee_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `roster_employees(employee_id, store_id)` |
| `assignment_role` | `TEXT` | `NOT NULL DEFAULT 'primary'` |
| `planned_start_at`, `planned_end_at` | `TIMESTAMPTZ` | `NOT NULL`, `CHECK (planned_start_at < planned_end_at)` |
| `actual_start_at`, `actual_end_at` | `TIMESTAMPTZ` | Nullable |
| `assignment_state` | `TEXT` | `NOT NULL CHECK (assignment_state IN ('planned', 'active', 'completed', 'cancelled', 'deferred'))` |
| `plan_revision` | `INT` | `NOT NULL DEFAULT 1` |

---

#### 30. `task_blockers`
- **Objective:** Associate-reported blocker log (`item_not_found`, `equipment_down`, `missing_sop`, `staffing`, `safety_hazard`, `customer_escalation`, `system_error`, `other`) tied to a task and plan revision so Shift Leads see blocked work against original deadlines.
- **Currently Seeded:** `0` rows at baseline (intentionally not pre-seeded for future events).

| Column | Type | Constraints / Notes |
|---|---|---|
| `blocker_id` | `VARCHAR(30)` | **PRIMARY KEY** |
| `task_id`, `store_id` | `VARCHAR(30)`, `VARCHAR(10)` | `NOT NULL`, composite **FK** → `task_board_tasks(task_id, store_id)` |
| `plan_revision` | `INT` | `NOT NULL` |
| `reported_by` / `resolved_by` | `VARCHAR(20)` | **FK**s → `roster_employees(employee_id, store_id)` |
| `reported_at` / `resolved_at` | `TIMESTAMPTZ` | `reported_at` `NOT NULL` |
| `blocker_type` | `TEXT` | `NOT NULL CHECK (...)` |
| `description` | `TEXT` | `NOT NULL` |
| `severity` | `TEXT` | `NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low'))` |
| `resolution_status` | `TEXT` | `NOT NULL CHECK (resolution_status IN ('open', 'acknowledged', 'in_progress', 'resolved', 'escalated'))` |
| `resolution_notes` / `visible_to_lead` | `TEXT` / `BOOLEAN` | `visible_to_lead NOT NULL DEFAULT TRUE` |

---

### Domain 8: Loss Prevention (1 Table)

#### 31. `lp_incidents`
- **Objective:** Captures loss-prevention observations (`eas_alarm`, `fitting_room_shortage`, `suspicious_transaction`, `void_spike`, `cash_variance`, `external_theft`, `orc_alert`) by zone and severity, optionally linking to a generated response task.
- **Currently Seeded:** `0` rows (P1 schema-ready).

| Column | Type | Constraints / Notes |
|---|---|---|
| `incident_id` | `VARCHAR(30)` | **PRIMARY KEY** |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `incident_type` | `TEXT` | `NOT NULL CHECK (...)` |
| `severity` | `TEXT` | `NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low'))` |
| `zone_id` | `VARCHAR(20)` | `NOT NULL`, **FK** → `store_zones(zone_id, store_id)` |
| `reported_by` / `assigned_to` | `VARCHAR(20)` | **FK**s → `roster_employees(employee_id, store_id)` |
| `reported_at` / `resolved_at` | `TIMESTAMPTZ` | `reported_at` `NOT NULL` |
| `description`, `items_involved`, `resolution`, `police_report_nbr` | `TEXT` / `JSONB` | `description` `NOT NULL` |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('reported', 'investigating', 'resolved', 'escalated', 'closed'))` |
| `task_id` | `VARCHAR(30)` | Nullable **FK** → `task_board_tasks(task_id, store_id)` |

---

### Domain 9: Ingestion, Replay, Versioning & Quarantine (5 Tables)

#### 32. `replay_runs`
- **Objective:** Records each deterministic replay execution (`scenario_id`, `generator_seed`, `scenario_clock`, `fixture_hash`, `snapshot_version`, `event_cursor`) for reproducible resets.
- **Currently Populated by `src/replay.py`:** `1` row on replay (`RUN-evt-wms-000103`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `run_id` | `VARCHAR(40)` | **PRIMARY KEY** |
| `scenario_id` | `TEXT` | `NOT NULL` |
| `generator_seed` / `snapshot_version` | `INT` | `NOT NULL` |
| `scenario_clock` / `started_at` / `completed_at` | `TIMESTAMPTZ` | `scenario_clock` & `started_at` `NOT NULL` |
| `fixture_hash` | `VARCHAR(64)` | `NOT NULL` |
| `event_cursor` | `TEXT` | Nullable |
| `run_status` | `TEXT` | `NOT NULL CHECK (run_status IN ('running', 'completed', 'failed'))` |

---

#### 33. `source_heartbeats`
- **Objective:** Tracks last observed timestamp and freshness SLA (default 10 minutes) per source system so stale feeds are flagged before a plan is marked feasible.
- **Currently Seeded:** `0` rows (schema-ready P0 table; `evidence.v_source_freshness` reads it).

| Column | Type | Constraints / Notes |
|---|---|---|
| `source_system` | `TEXT` | **PK (part 1)** |
| `store_id` | `VARCHAR(10)` | **PK (part 2)**, **FK** → `stores(store_id)` |
| `last_observed_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `freshness_threshold_minutes` | `INT` | `NOT NULL DEFAULT 10` |

---

#### 34. `source_event_log`
- **Objective:** Immutable log of every incoming event envelope (`contract_version`, `event_id`, `source_system`, `source_revision`, `event_time`, `available_at`, `ingested_at`, `payload`, `checksum`, `outcome`). Enforces idempotency via `UNIQUE (source_system, event_id)`.
- **Currently Populated by `src/replay.py`:** `1` row (`evt-wms-000103` at `13:55`).

| Column | Type | Constraints / Notes |
|---|---|---|
| `log_id` | `SERIAL` | **PRIMARY KEY** |
| `run_id` | `VARCHAR(40)` | Nullable **FK** → `replay_runs(run_id)` |
| `contract_version`, `event_id`, `source_system`, `source_entity_type`, `source_record_id`, `native_store_id`, `event_type`, `checksum`, `adapter_version` | `TEXT` / `VARCHAR` | `NOT NULL` |
| `source_revision` | `INT` | `NOT NULL` |
| `event_time`, `available_at`, `ingested_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `correlation_id` | `TEXT` | Nullable |
| `payload` | `JSONB` | `NOT NULL` |
| `outcome` | `TEXT` | `NOT NULL CHECK (outcome IN ('accepted', 'noop_duplicate', 'quarantined', 'stale_ignored'))` |
| — | — | `UNIQUE (source_system, event_id)` |

---

#### 35. `ingestion_rejections`
- **Objective:** Quarantine store for invalid payloads, unmapped store/SKU IDs, or out-of-order revision gaps so bad inputs are audited without corrupting canonical tables.
- **Currently Seeded:** `0` rows (runtime quarantine table).

| Column | Type | Constraints / Notes |
|---|---|---|
| `rejection_id` | `SERIAL` | **PRIMARY KEY** |
| `run_id` | `VARCHAR(40)` | Nullable **FK** → `replay_runs(run_id)` |
| `event_id`, `source_system`, `source_entity_type`, `source_record_id`, `rejection_reason` | `TEXT` | `NOT NULL` |
| `source_revision` | `INT` | Nullable |
| `raw_payload` | `JSONB` | `NOT NULL` |
| `rejected_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

#### 36. `source_data_versions`
- **Objective:** Versioned snapshot history of every ingested source record (replacing the SQLite snapshot block from the reference slide). Partial unique index guarantees at most one `is_current = TRUE` revision per source record.
- **Currently Seeded:** `0` rows (schema-ready audit table).

| Column | Type | Constraints / Notes |
|---|---|---|
| `version_id` | `SERIAL` | **PRIMARY KEY** |
| `run_id` | `VARCHAR(40)` | Nullable **FK** → `replay_runs(run_id)` |
| `source_system`, `source_entity_type`, `source_record_id`, `canonical_entity_id`, `checksum` | `TEXT` / `VARCHAR(64)` | `NOT NULL` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `record_payload` | `JSONB` | `NOT NULL` |
| `revision` | `INT` | `NOT NULL`, `UNIQUE (source_system, source_entity_type, source_record_id, revision)` |
| `event_time`, `available_at`, `ingested_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `is_current` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `uq_sdv_current` | Unique Index | `(source_system, source_entity_type, source_record_id) WHERE is_current = TRUE` |

---

### Domain 10: Phase 2 Runtime & Audit Contracts (4 Tables — Intentionally Empty at Baseline)

#### 37. `decision_proposals`
- **Objective:** Stores decision-engine replanning proposals (`baseline_metrics`, `alternatives`, `recommended_changes`, `assumptions`, `evidence_refs`, `is_feasible`) without mutating live operational tables until approved.

| Column | Type | Constraints / Notes |
|---|---|---|
| `proposal_id` | `VARCHAR(40)` | **PRIMARY KEY** |
| `run_id` | `VARCHAR(40)` | **FK** → `replay_runs(run_id)` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `trigger_event_id`, `policy_version` | `TEXT` / `VARCHAR(20)` | `NOT NULL` |
| `snapshot_version` / `generated_at` / `is_feasible` | `INT` / `TIMESTAMPTZ` / `BOOLEAN` | `NOT NULL` |
| `baseline_metrics`, `alternatives`, `recommended_changes`, `assumptions`, `evidence_refs` | `JSONB` | `NOT NULL` |
| `lifecycle_status` | `TEXT` | `NOT NULL CHECK (lifecycle_status IN ('proposed', 'approved', 'rejected', 'superseded', 'expired'))` |

---

#### 38. `decision_actions`
- **Objective:** Audit log of human Shift Lead / Store Manager actions (`approve`, `reject`, `modify_and_approve`) with `expected_revision` and `idempotency_key` for concurrency control.

| Column | Type | Constraints / Notes |
|---|---|---|
| `action_id` | `VARCHAR(40)` | **PRIMARY KEY** |
| `proposal_id` | `VARCHAR(40)` | `NOT NULL`, **FK** → `decision_proposals(proposal_id)` |
| `store_id` / `actor_id` | `VARCHAR(10)` / `VARCHAR(20)` | `NOT NULL`, composite **FK** → `roster_employees(employee_id, store_id)` |
| `actor_role`, `reason_code`, `notes`, `idempotency_key` | `TEXT` | `idempotency_key NOT NULL UNIQUE` |
| `action_type` | `TEXT` | `NOT NULL CHECK (action_type IN ('approve', 'reject', 'modify_and_approve'))` |
| `expected_revision` / `acted_at` | `INT` / `TIMESTAMPTZ` | `NOT NULL` |

---

#### 39. `rule_execution_log`
- **Objective:** Audit trail of when `task_rules` fired, what tasks were affected, proposed vs. applied JSON diffs, and lead approval status.

| Column | Type | Constraints / Notes |
|---|---|---|
| `execution_id` | `SERIAL` | **PRIMARY KEY** |
| `rule_id` | `VARCHAR(30)` | `NOT NULL`, **FK** → `task_rules(rule_id)` |
| `policy_version`, `trigger_event_type`, `trigger_source_id`, `reason_code` | `VARCHAR(20)` / `TEXT` | `NOT NULL` |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `triggered_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `evaluated_outcome` | `TEXT` | `NOT NULL CHECK (evaluated_outcome IN ('triggered', 'not_triggered', 'blocked'))` |
| `proposal_id` | `VARCHAR(40)` | Nullable **FK** → `decision_proposals(proposal_id)` |
| `tasks_affected` | `TEXT[]` | `NOT NULL DEFAULT ARRAY[]::TEXT[]` |
| `changes_proposed` / `changes_applied` | `JSONB` | `changes_proposed` `NOT NULL` |
| `proposed_to` / `approved` / `approved_at` | `VARCHAR(20)` / `BOOLEAN` / `TIMESTAMPTZ` | `proposed_to` **FK** → `roster_employees(employee_id, store_id)` |

---

#### 40. `lumix_interactions`
- **Objective:** Audit log of future LumiX Q&A sessions, recording the asking user/role, question, optional task context, answer summary, cited evidence sources, and read-only tool call trace.

| Column | Type | Constraints / Notes |
|---|---|---|
| `interaction_id` | `SERIAL` | **PRIMARY KEY** |
| `store_id` | `VARCHAR(10)` | `NOT NULL`, **FK** → `stores(store_id)` |
| `asked_by` | `VARCHAR(20)` | `NOT NULL`, **FK** → `roster_employees(employee_id, store_id)` |
| `role` | `TEXT` | `NOT NULL CHECK (role IN ('store_manager', 'shift_lead', 'associate'))` |
| `question` / `response_summary` | `TEXT` | `NOT NULL` |
| `context_task_id` | `VARCHAR(30)` | Nullable **FK** → `task_board_tasks(task_id, store_id)` |
| `evidence_sources` / `tool_calls` | `JSONB` | `NOT NULL` |
| `model_id` / `trace_id` | `TEXT` | Nullable |
| `asked_at` / `response_at` | `TIMESTAMPTZ` | `NOT NULL` |

---

## 3. Read-Only Evidence Views & Security Role (`002_views_and_roles.sql`)

To enforce that **LumiX only reads evidence** and can never mutate operational state:
- Role `lumix_reader` is created with `REVOKE ALL ON SCHEMA public` and `REVOKE ALL ON ALL TABLES IN SCHEMA public`.
- `lumix_reader` receives `USAGE` on schema `evidence` and `SELECT` only on the following **7 views**:

| View Name | Source Tables Joined | Purpose |
|---|---|---|
| `evidence.v_store_snapshot` | `stores` + latest `replay_runs` | Exposes current store hours, timezone, active `scenario_clock`, and `snapshot_version`. |
| `evidence.v_source_freshness` | `source_heartbeats` + `replay_runs` | Computes `age_minutes` and `is_fresh` boolean per source feed against the scenario clock. |
| `evidence.v_pickup_commitments` | `oms_orders` + `oms_fulfillment_orders` + `oms_order_line_items` | Combines order payment status, fulfillment deadline (`fulfill_by`), pickup timestamps, and SKU quantities. |
| `evidence.v_task_workload` | `task_board_tasks` + `task_board_buckets` | Shows remaining task durations, priorities, deadlines, deferral flags, blocker state, and SOP links. |
| `evidence.v_inventory_evidence` | `store_inventory` + `product_master` | Exposes zone stock counts (`floor`, `backroom`, `staged`, `nonsellable`, `reserved`, `available_to_promise`). |
| `evidence.v_approved_sops` | `sop_documents` + `sop_sections` | Filters strictly to `document_status = 'approved'` sections with role scopes, keywords, and SHA-256 hashes. |
| `evidence.v_shipments` | `rcv_shipment_headers` | Exposes inbound ASN status, expected vs. actual arrival timestamps, dock door, and case/unit totals. |

---

## 4. Planned Use Cases & Oracle Coverage

The database is structured to support **10 store operational scenario families (S1–S10)** plus the **P0 Golden Scenario & 14 Counterfactuals (C01–C14)** tested in `tests/test_capacity_oracle.py` and `src/oracle.py`:

1. **S1 — Inbound Disruption:** Late/early trucks, partial receipts, damaged/rejected units, wrong SKU quarantine (`rcv_shipment_headers`, `rcv_shipment_lines`, `ingestion_rejections`).
2. **S2 — BOPIS / Pickup Pressure:** Competing 14:20 pickup deadlines, missing items, active holds, 48-hour no-show expiration (`oms_fulfillment_orders`, `inventory_reservations`, `SOP-PU-001`..`003`).
3. **S3 — Staffing & Coverage Gaps:** Associate call-outs (`SA-009`), break overlaps, skill/certification checks, workweek minute caps (`roster_shift_assignments`, `employee_skills`, `work_intervals`).
4. **S4 — Inventory Discrepancies:** Phantom stock, cycle-count variances, damaged nonsellable stock, immutable adjustment ledger (`store_inventory`, `inventory_adjustments`).
5. **S5 — Customer Escalations:** Returns, exchanges, price matching, wait-time complaints (`BKT-RETURNS`, `BKT-CUST-SVC`, `oms_orders`).
6. **S6 — Loss Prevention:** EAS alarms, fitting-room shortages, void spikes, cash variances, ORC alerts (`lp_incidents`, `BKT-LP`, `SOP-LP-001`).
7. **S7 — Visual Merchandising / Floor Restock:** Deferrable routine tasks (`is_deferrable = TRUE`) that yield associate capacity during crunch windows (`BKT-VMERCH`, `BKT-FLOOR`).
8. **S8 — Facilities & Safety:** Equipment downtime, POS failures, aisle spills (`BKT-MAINT`, `task_blockers`).
9. **S9 — Compliance & Audits:** Morning safety checks, cash audits, expiring certifications (`BKT-COMPLY`, `employee_skills.cert_expires`).
10. **S10 — Shift Handover:** Unresolved blockers carried across shifts, revision snapshots (`BKT-HANDOVER`, `task_blockers`, `shift_publications`).

---

## 5. How the Tables Connect — Concrete End-to-End Example

Consider the **13:55 Late Truck + 8 Urgent Pickups** workflow implemented in `src/generate_data.py`, `src/ingest.py`, `src/replay.py`, and `src/oracle.py`:

```mermaid
flowchart LR
    MAP["source_entity_mapping<br/>RCV-04 / shop-004 / PLAN-STORE-04 → Store-04"] --> ST["stores (Store-04)"]
    EVT["source_event_log (evt-wms-000103 at 13:55)"] --> RCV["rcv_shipment_headers<br/>ASN-2026-11-27-003 (ETA 12:30 → Arr 13:55)"]
    RCV --> REG["source_reference_registry"]
    REG --> TR["task_board_tasks: TSK-RCV-003<br/>Z-DOCK-1, 30 min, 2 staff"]
    OMS["oms_orders #10041..#10048<br/>→ oms_fulfillment_orders (pickup, due 14:20)<br/>→ oms_order_line_items (PRD-E01..E08)"] --> RES["inventory_reservations<br/>RES-PU-001..008"]
    RES --> INV["store_inventory<br/>(available_to_promise)"]
    OMS --> REG
    REG --> TP["task_board_tasks: TSK-PU-001..008<br/>4 min each = 32 worker-min"]
    EMP["roster_employees + employee_skills + roster_shift_assignments<br/>EMP-04-004 & 008 (Dock) | EMP-04-005 (Primary) | EMP-04-006 (Flex)"] --> TR
    EMP --> TP
    EMP --> TF["task_board_tasks: TSK-FLR-010<br/>is_deferrable=TRUE, due 17:00"]
    SOP["sop_documents + sop_sections<br/>SOP-RCV-001@v2.0 | SOP-PU-001@v1.2 | SOP-PU-002@v2.1"] --> TP
```

1. **Cross-System ID Resolution:** `source_entity_mapping` translates WMS facility `RCV-04`, Shopify store `shop-004`, and Planner `PLAN-STORE-04` to `Store-04`.
2. **Late Truck Check-In (`13:55`):** `src/replay.py` records `evt-wms-000103` in `source_event_log`, updates `replay_runs`, and updates `rcv_shipment_headers` row `ASN-2026-11-27-003` (`expected_receipt_date = 12:30` → `actual_arrival_date = 13:55`, `status = 'at_dock'`).
3. **Dock Protection:** `ASN-2026-11-27-003` links via `source_reference_registry` to `TSK-RCV-003` (`required_staff_count = 2`, `zone_id = 'Z-DOCK-1'`, `sop_version_id = 'SOP-RCV-001@v2.0'`), protecting certified unloaders `EMP-04-004` (Marcus Johnson) and `EMP-04-008` (Tyler Brooks).
4. **Pickup Demand & Inventory:** Orders `#10041`–`#10048` in `oms_orders` → `oms_fulfillment_orders` (due `14:20`) → `oms_order_line_items` hold stock in `inventory_reservations` (`RES-PU-001`–`008`) backed by `store_inventory.available_to_promise`, and map via `source_reference_registry` to `TSK-PU-001`–`008` (4 contiguous minutes each = 32 worker-minutes).
5. **Feasibility Math (`src/oracle.py`):** Primary picker `EMP-04-005` (Emily Chen) has 25 min (`13:55–14:20`), fitting **6 pickups** (24 min). Flex associate `EMP-04-006` (David Kim) has deferrable routine task `TSK-FLR-010` (`is_deferrable = TRUE`, due `17:00`); deferring it frees a 10-min window (`13:55–14:05`) for **2 pickups** (8 min) → **8/8 feasible** while keeping 2 dock workers protected.
6. **Blocker & Read-Only SOP Help:** If an item is missing during picking, `task_blockers` records `item_not_found`, and LumiX queries `evidence.v_task_workload` and `evidence.v_approved_sops` (`SOP-PU-002@v2.1`) via `lumix_reader`.
