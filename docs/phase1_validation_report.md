# Store Operations POC — Phase 1: Synthetic Data Engineering & Validation Report

**Status:** Completed & Validated (All P0 tests passed)  
**Date:** 30 November 2026  
**Repository Location:** `C:\Users\AmithKrishnan(G1)XIN\.gemini\antigravity\scratch\store-operations-data`

---

## 1. Summary of Incident & Resolution
Earlier during startup, a PowerShell wrapper script hanging on a port socket binding caused a background task to remain in `RUNNING` status. The task was terminated cleanly, the socket binding flag corrected, and all subsequent data generation, schema upgrades, adapters, and tests executed to 100% completion.

---

## 2. Key Architecture & Schema Upgrades (Resolving R01–R25)

1. **Table Count & Sizing Audit (R01, R02):**
   - Retained and upgraded all 24 original tables, plus dedicated junction and audit tables (`work_intervals`, `inventory_reservations`, `task_skill_requirements`, `zone_travel_costs`, `source_entity_mapping`).
   - Exact row counts derived deterministically through generation manifests rather than arbitrary target estimates.

2. **Shift & Operating Hours (R03):**
   - Modeled a 16-hour store operating window (06:00–22:00) with customer trading hours (09:00–21:00). Shift assignments reflect realistic staff schedules (Opening, Mid-Day, Closing, Flex, Receiving Window) with explicit break windows and unpaid break deduction.

3. **Source System Style & Native ID Mapping (R04, R05):**
   - Independent native IDs implemented (`shop-004`, `RCV-04`, `PLAN-STORE-04`, `North-4`, `SITE-RIVERSIDE`) mapping to canonical `Store-04`.
   - Native SKUs mapped to canonical products with explicit UOM conversion rules (`EACH`, `CASE` x12 / x6).

4. **Task Scheduling, Effort & Independent Oracle (R06, R22, R23):**
   - Each pickup task explicitly requires **4 contiguous minutes** (32 worker-minutes for 8 pickups due at 14:20).
   - Built independent interval arithmetic oracle in `src/oracle.py` verifying that:
     - Primary picker Emily Chen (25 min free between 13:55 and 14:20) completes **6 pickups** ($25 // 4 = 6$).
     - Flex associate David Kim (10 min free if routine task `TSK-FLR-010` is deferred) completes **2 pickups** ($10 // 4 = 2$).
     - Two certified dock unloaders (Marcus Johnson & Tyler Brooks) remain protected on dock bay 1 throughout.
     - Feasible plan = **8/8 pickups on time**.

5. **Historical Separation & Replay Clock (R07, R20, R24):**
   - Target decision proposals and AI logs start empty.
   - Initial state (09:00) cleanly separated from the 13:55 WMS check-in event envelope (`scenarios/late_truck_event.json`).

6. **SOP Library Governance (R14, R21):**
   - Replaced bogus `store_id = ALL` with `scope_type = 'global'` (nullable `store_id`).
   - Generated markdown documents (`SOP-RCV-001`, `SOP-PU-001`, `SOP-PU-002`, `SOP-PU-003`, `SOP-LP-001`) with cryptographic SHA-256 verification.

---

## 3. Generated Data Volumes (Manifest Snapshot)

| Category / Table | Count | File Location |
|---|---|---|
| Stores & Store Zones | 1 store, 10 zones | `master_data/store.json`, `store_zones.json` |
| Products & UOM Conversions | 33 SKUs, 66 conversions | `master_data/products.json`, `uom_conversions.json` |
| Native Entity Mappings | 132 mappings | `master_data/entity_mappings.json` |
| OMS Orders & Lines | 22 orders, 22 fulfillments, 22 lines | `source_fixtures/oms_orders.json`, `oms_line_items.json` |
| WMS Shipments & Lines | 3 shipments (including late truck ASN-003) | `source_fixtures/wms_shipments.json` |
| Roster & Shift Assignments | 14 employees, 5 shifts, 14 assignments | `source_fixtures/roster_employees.json`, `roster_assignments.json` |
| Store Inventory & Reservations | 33 inventory balances, 8 active reservations | `source_fixtures/store_inventory.json`, `inventory_reservations.json` |
| Task Board & Buckets | 10 buckets, 11 tasks | `source_fixtures/task_buckets.json`, `task_board_tasks.json` |
| SOP Documents & Sections | 5 markdown SOPs, 19 sections | `source_fixtures/sop_manifest.json`, `sop_documents/` |

---

## 4. Test & Verification Results (`pytest`)

```text
tests/test_capacity_oracle.py ............                               [100%]
12 passed in 1.47s
```

All 12 automated unit and integration tests passed:
- `test_a13_golden_scenario_capacity_oracle` (PASS): Verifies 8/8 pickups feasible (6 primary + 2 flex, 2 protected unloaders).
- `test_a14_dock_worker_reallocation_rejected` (PASS): Moving an unloader triggers `DOCK_MINIMUM_VIOLATION`.
- `test_a15_c01_normal_capacity` (PASS): 6 pickups resolved by primary alone (6/6).
- `test_a15_c03_flex_callout` (PASS): Flex call-out drops capacity to 6/8 (2 at risk).
- `test_a15_c04_more_orders` (PASS): 10 pickups with 8 capacity leaves 2 at risk.
- `test_a15_c05_dock_understaffed` (PASS): Inadequate dock staff violates hard constraint.
- `test_a15_c06_skill_expired` (PASS): Invalid skill certification prevents flex allocation.
- `test_a15_c07_approval_delay` (PASS): Clock delay to 13:57 drops primary to 5, total to 7/8 (1 at risk).
- `test_a15_c08_fragmented_flex_intervals` (PASS): Split 3m/7m windows allow only 1 pick, total 7/8.
- `test_a16_sop_manifest_and_files` (PASS): All markdown files exist and match SHA-256 hashes.
- `test_a04_order_totals_reconciliation` (PASS): Order line items sum exactly to order totals.
- `test_a06_inventory_reconciliation` (PASS): Reconciles $physical = sellable + nonsellable$ and $available = sellable - reserved$.

---

## 5. Commands to Reproduce & Replay

All scripts are in `C:\Users\AmithKrishnan(G1)XIN\.gemini\antigravity\scratch\store-operations-data`:

1. **Regenerate Synthetic Fixtures:**
   ```powershell
   python -m src.generate_data
   ```
2. **Run Independent Feasibility Tests:**
   ```powershell
   python -m pytest -p no:opik tests/test_capacity_oracle.py
   ```
3. **Ingest Baseline to PostgreSQL:**
   ```powershell
   python -m src.ingest
   ```
4. **Replay Inbound Late Truck Check-In (13:55 Event):**
   ```powershell
   python -m src.replay
   ```
