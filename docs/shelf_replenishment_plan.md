# Use Case 2: Priority Shelf Replenishment, the "Ripple" of the Late Truck

Core technical and product plan. Status: PLAN, no code written yet. Date: 9 Dec 2026.

Inputs read: `Store_Task_Prioritization_Use_Cases.docx` (use case 2), the meeting note (decisions D1, D2; requirements A1-A15 and B1-B7), `Shelf Replenishment - User Journey.pdf` (7 wireframes), and the current code (migrations 001-009, `runtime/engine.py`, `replan.py`, `staffing.py`, `callout.py`, `views.py`, router, frontend features).

---

## 0. The one-paragraph pitch

It is Black Friday. The late truck (use case 1) pulled the dock crew and David Kim away from the floor for ninety minutes. Nobody refilled the electronics shelves, and walk-in sales ran at three times normal. At 2:40 PM LumiX raises a second situation: **five fast-selling electronics products will be empty on the shelf before the 5 PM peak, although the backroom has stock** (some of it is still on pallets at Dock 1 from the late truck). The manager sees the cause chain from the truck to the shelf, gets a ranked refill sequence with its trade-offs, adjusts it, publishes it to the associate's phone, watches the shelf fill, and closes the loop with a readiness check. One continuous story, one guided flow, the same pattern as use case 1.

**Why this is the right use case to build, in business terms**

| Value | How the demo shows it |
|---|---|
| Lost sales avoided | "$X of sales at risk before the peak" next to "$0 after the plan", with the formula visible |
| Labour used where it earns money | Routine restock is merged into the priority sequence, nothing extra is added |
| Manager time | Ranked sequence in one screen, one click to publish |
| Reliability of the store | Mandatory work and original deadlines are protected, shown as checks |
| Honesty about data | Confidence note, plus a "backroom is empty" branch that refuses to fake a fix |
| Habit forming (Vivek) | Same six-step journey as the truck: See, Understand, Decide, Adjust, Publish, Track |

---

## 1. What the sources actually ask for (decoded)

### 1.1 Use case docx (#2, "High-Priority Shelf Replenishment Before Peak Demand")

Scenario: fast movers unavailable or near minimum shelf stock shortly before an expected demand peak.

Required capabilities: (1) find products with backroom stock but not enough on the shelf, (2) prioritise by sales velocity, estimated lost-sales exposure and effort, (3) separate urgent from can-wait, (4) recommend the sequence, (5) let the shift lead publish the revised task order.
Required inputs: shelf and backroom inventory, sales velocity, expected demand by window, minimum shelf presentation quantity, replenishment effort, associate location and availability.
KPIs: shelf availability at peak, time to shelf, estimated lost sales avoided, task adherence.

### 1.2 Meeting note

- D2: shelf replenishment, connected to the truck story, shown as **one use case with one flow**. B2, B3, B7: the cause and effect from situation one to situation two must be visible.
- B4: LumiX gives a connected plan. B5/B6: same guided flow, step by step.
- A10-A13 (apply to this flow too): obvious next action, LumiX entry points, durations as hours and minutes, traffic-light colours.
- Open ambiguity (section 9 of the note): "backroom becomes empty" could mean shelf empty or a real stock-out. **We resolve it by modelling both** and showing the difference.

### 1.3 PDF journey (7 screens): what to keep, what to improve

| PDF screen | Keep | My improvement |
|---|---|---|
| 01 Today's priorities | Alert with trade-off and "Review plan" | Not a card on a home page: a **pop-up alert** (your idea) plus a persistent dashboard "Shelf watch" tile that turns amber earlier, as foreshadowing |
| 02 Availability diagnosis | Table of shelf / backroom / proposed units, evidence, caveat | Visual **shelf gauges** (floor vs minimum vs capacity, time-to-empty) instead of a table; the table is one click away |
| 03 Recommended sequence | Rank, units, effort, trade-offs | Add the **associate lane timeline**, per-product shelf before/after, and an honest "if we wait" counterfactual |
| 04 Edit plan | Owner, times, units, live validation | Drag or keyboard reorder, qty steppers, live checks (capacity, overlap, mandatory work), reason capture |
| 05 Publish confirmation | Confirmation dialog | Keep, add "who gets notified, what moves, what is protected" |
| 06 Live replenishment | Progress, per-product status, report blocked | Live gauges filling, units on shelf counter, blocked path that **re-plans** (reuses the blocker engine) |
| 07 Verify and close | Readiness confirmation, outcome, feedback | Keep, add restoration of routine tasks and a measured outcome (time to shelf, lost sales avoided estimate) |

Where the sources disagree with each other: the docx says "recommend only, do not assign automatically", the PDF shows a draft banner with "no assignments changed". **We follow both: nothing changes until the manager publishes** (the same rule as use case 1).

---

## 2. The story and how it connects to the late truck (the most important design choice)

### 2.1 Why the connection is real, not decorative

The existing data already contains the hooks. We do not invent a coincidence; we reveal a consequence.

| Existing fact in the repo | Role in the story |
|---|---|
| ASN-2026-11-27-003 (Regional Electronics, 16 cases, 96 units) has lines for iPad Air, Beats Studio, AirPods Pro, Dyson (`wms_shipments.json`) | That is **the stock the shelves need**. It arrives 85 min late and unloads until 2:25 PM, so putaway to the shelf has not happened |
| Dock crew (Marcus Johnson, Tyler Brooks) is protected until 2:25 PM | They cannot refill shelves for 90 minutes |
| David Kim takes Tyler's two pickups (recommended plan) | The one associate who owned the routine electronics restock (`TSK-FLR-010`, 2:45-3:05 PM) is now busy |
| The 8 BOPIS orders are electronics (AirPods, Buds, iPad, Beats, Dyson, Watch) | Same SKUs, same zone `Z-FLOOR-B`, same people |
| The date is 27 Nov 2026 = Black Friday; `SIT-14` in the catalog already mentions a Black Friday peak | A believable reason for a velocity surge and an expected peak |
| `TSK-FLR-010` is deferrable, priority 5, due 5 PM | The plan can **absorb** it, moving routine work without breaking a deadline |

### 2.2 Cause chain (shown on screen as a connected timeline, each node clickable)

```
 1:55 PM  Truck checks in 85 min late            ->  situation 1 (resolved by manager)
 1:55-2:25 Dock crew locked on unloading          ->  nobody refills the floor
 2:00 PM  David Kim covers two pickups            ->  routine restock slips
 11:20 AM last floor refill (ledger)              ->  refill cycle overdue by 1 h 20 min
 12-2 PM  Black Friday walk-ins, 3x normal on 5 SKUs
 2:40 PM  Shelf monitor: 5 products empty before 5 PM  ->  situation 2 (this use case)
 2:25 PM  Truck stock still on Dock 1 pallets     ->  the stock exists, it is just not on the shelf
```

Honesty rule: the pickups themselves only pulled 8 units, so we do **not** claim they emptied the shelves. The statement on screen is computed: "labour diverted from floor: 2 people x 90 min on the dock + 1 person x 20 min on pickups; last refill 11:20 AM, normal cycle 90 min". Every sentence is data-driven (the existing `literals.test.ts` rule still applies: no scenario names in UI source).

### 2.3 One story, two situations, one link

Two `situations` rows (types `inbound_delay` and new `shelf_gap`) joined by a new `situation_links` row (`link_type = ripple`, with evidence). The UI shows them as one story: a "Today's story" strip with the truck node (done, green) leading to the shelf node (active, red). That satisfies B2/B3/B7 without merging the engines.

### 2.4 Where the use case enters the product (the "where do we bring it" plan)

| Moment | Surface | What the manager sees |
|---|---|---|
| Foreshadow (during use case 1) | Dashboard **Shelf watch** tile | Amber: "2 products trending low" (small, ignorable) |
| Trigger | **Alert pop-up** (SSE-driven, one time, dismissible) | "5 products will run out before the 5 PM peak. Backroom has stock." Button: **See what is running out**. Secondary: "Later" (stays on dashboard and in Situations) |
| After dismiss | Dashboard top banner (same pattern as the truck banner), Situations list, LumiX morning briefing tile, sidebar **Shelf** item with a badge | Never lost |
| Entry from anywhere | Inbound page late-truck banner gets a chained note: "This delay also affects shelf stock" (after trigger) | Cross-links both stories |
| Standalone | Presenter console "Shelf alert only" | If the truck story is skipped, UC2 still runs from a calm baseline |

---

## 3. Domain logic: how the recommendation is computed

All of it is deterministic and explainable, like the existing allocator. LumiX narrates; it never decides.

### 3.1 Per-product shelf risk (the detector)

For each sellable product on the floor:

```
effective_floor      = floor_sellable - reserved_for_open_pickups_from_floor
velocity_now         = units sold in the last 90 min / 1.5       (units per hour, from pos_sales_hourly)
velocity_expected    = forecast for the next 3 h (demand_forecast_windows, includes peak multiplier)
time_to_empty_min    = effective_floor / velocity_now * 60
gap_to_minimum       = max(0, min_presentation_qty - effective_floor)
required_by          = min(now + time_to_empty, peak_start)
target_floor_qty     = min(shelf_capacity, ceil(forecast_demand_until_peak_end * safety 1.15) + min_presentation_qty)
proposed_units       = min(backroom_available, target_floor_qty - effective_floor) rounded to case pack
```

Classification (this is the "distinguish urgent from can wait" requirement):

| Class | Rule | UI colour |
|---|---|---|
| Urgent | stock-out before peak start AND backroom_available >= proposed_units | Red |
| Soon | time_to_empty < 2 h OR below minimum, backroom ok | Amber |
| Can wait | time_to_empty beyond the peak window, above minimum | Green |
| Backroom empty | floor low AND backroom_available = 0 | Maroon outline with the label "Not a refill problem" (needs transfer, substitute or a sign) |
| Capacity limited | proposed_units would exceed shelf capacity | Amber note, units trimmed |

**Lost-sales exposure (an estimate, labelled as one):**
`unmet_units = max(0, forecast_demand_until_refill_ready - effective_floor)`, `exposure = unmet_units x unit_retail_price` (cost-weighted margin as an optional toggle). The "if we wait" counterfactual simply uses refill_ready = peak start. Never described as "lost revenue", always "sales at risk (estimate)".

### 3.2 Effort and sequencing

Effort per line: `base 4 min + 0.4 min per unit + travel(zone_from -> zone_to)` using the existing `zone_travel_costs`. The first line also pays the dock-staging pickup (stock still at Dock 1) once.

Priority score: `score = (exposure_per_minute_of_delay x urgency_weight) / effort_minutes`, with `urgency_weight` rising as time_to_empty falls. Sequence = highest score first, subject to each product's `required_by`. This is a knapsack-style greedy with deadlines; it is simulated, not assumed, exactly like `staffing.py` simulates on-time counts.

### 3.3 Who does it (reuse the staffing allocator)

Reuse `staffing.py` primitives (`free_gaps`, `first_slot`, `why_not`, qualification via `has_skill`, break and shift windows, protected crews, role penalty that keeps the Store Manager off the floor unless asked). New: required skill `ELECTRONICS` (already in the roster), no protected-crew conflict after 2:25 PM, and **absorb** routine tasks in the same zone (`TSK-FLR-010`) instead of adding work.

### 3.4 Options shown to the manager (alternatives, same card pattern as use case 1)

| Option | Idea | When recommended |
|---|---|---|
| A. Priority sequence, one associate (recommended) | Single qualified person, ranked list, routine restock absorbed | Fits before earliest required_by |
| B. Two associates in parallel | Halves elapsed time (about 50 min to about 28 min) | Earliest stock-out is too close for one person |
| C. Manager covers part | Store manager does the top two products | Only if the manager is on shift and allowed by constraint chips |
| D. If we do nothing (baseline) | Shows stock-outs, ETA, sales at risk | Always shown |
| E. Escalation branch for "backroom empty" lines | Transfer request, substitute, shelf sign, pause the BOPIS promise for that SKU | Only for lines the refill cannot fix |

Constraint chips (existing UI pattern) for this situation: "Keep the Store Manager off the floor", "Move as few people as possible", "Do not defer floor tasks", plus new "Finish before the peak even if it needs two people".

### 3.5 Rules and guardrails (protected by checks the manager sees)

- Original deadlines never move (same invariant as today).
- Mandatory work is never deferred: safety checklist, pickups due, dock crew.
- Only `is_deferrable` tasks can be re-sequenced, and each must still finish before its own `original_due_at`.
- Shelf capacity: `qty_after <= shelf_capacity`.
- No overlapping assignments for any associate; breaks respected.
- Data caveat check (from the PDF): if the last cycle count of a SKU is older than N days or inventory feed is stale, show "verify count before moving stock" and add a verification line to the checklist. This reuses the existing freshness feed machinery.

---

## 4. Database plan

Principles: additive migrations only (`010_shelf_replenishment.sql`, `011_shelf_seed_views.sql`, `012_shelf_grants.sql`), no change to existing columns, the same conventions as 003-009 (store_id, timestamps with time zone, check constraints, indexes, grants like 007), idempotent `CREATE ... IF NOT EXISTS`. The baseline `store_inventory` row values are **not edited**. The UC2 evolution is a **ledger overlay** applied at runtime, so use case 1, the blocker flow and existing tests keep reading the same numbers.

### 4.1 New reference/master tables

| Table | Purpose | Key columns |
|---|---|---|
| `product_shelf_config` | Planogram facts per product and zone | product_id, zone_id, shelf_location_code, facing_qty, shelf_capacity_qty, min_presentation_qty, case_pack_qty, replen_base_minutes, replen_minutes_per_unit, is_fast_mover, demand_class (A/B/C) |
| `demand_events` | Calendar of expected peaks | event_id, store_id, event_tag (`black_friday_peak`), starts_at, ends_at, multiplier, note |
| `demand_forecast_windows` | Expected units per product per window | store_id, product_id, window_start, window_end, expected_units, lower, upper, method (`seed_v1`), event_id |
| `shelf_risk_thresholds` | Retailer-defined thresholds (docx: "retailer-defined") | store_id, department, min_minutes_to_empty, safety_factor, stale_count_days |

### 4.2 Transactional / event tables (the source-system facts)

| Table | Purpose | Key columns |
|---|---|---|
| `pos_sales_hourly` | Hourly sales per product (14 days history + today) | store_id, product_id, hour_start, units_sold, net_sales, txn_count, channel (`in_store`, `bopis`) |
| `inventory_movements` | Ledger: how floor and backroom quantities changed | movement_id, store_id, product_id, occurred_at, movement_type (`sale`, `pickup_stage`, `receipt`, `putaway`, `replenish_move`, `adjustment`), from_location (`floor`, `backroom`, `dock_staging`), to_location, qty, ref_type, ref_id, source (`seed`, `scenario`, `app`) |
| `putaway_lines` | Received stock not yet on shelf (late truck link) | putaway_id, store_id, shipment_nbr, shipment_line, product_id, qty, location (`dock_staging`, `backroom`), status (`awaiting`, `moved`), received_at, moved_at |
| `shelf_risk_assessments` | Detector output, evidence and audit | assessment_id, store_id, situation_id, as_of, product_id, floor_qty, min_qty, velocity_now, velocity_expected, time_to_empty_min, backroom_qty, class, exposure, required_by, inputs_json |

### 4.3 Use-case domain tables

| Table | Purpose | Key columns |
|---|---|---|
| `situation_links` | Story linkage (truck -> shelf) | link_id, parent_situation_id, child_situation_id, link_type (`ripple`), explanation, evidence_json |
| `replenishment_plans` | One per proposal option published | plan_id, situation_id, proposal_id, status (`draft`, `published`, `active`, `completed`, `closed`, `superseded`), required_by, owner_employee_id, published_at, published_by, expected_finish_at, plan_revision |
| `replenishment_plan_items` | The ranked lines | plan_item_id, plan_id, rank, product_id, qty_proposed, qty_final, qty_moved, effort_minutes, floor_before, floor_after_expected, status (`next`, `in_progress`, `done`, `short`, `blocked`), reason_codes_json, edited_reason |
| `replenishment_confirmations` | Associate and manager confirmations | confirmation_id, plan_item_id, employee_id, qty_moved, outcome (`done`, `short`, `blocked`, `count_mismatch`), note, at |
| `replenishment_outcomes` | Verify and close, KPI facts | outcome_id, plan_id, shelf_ready_confirmed, closed_by, closed_at, time_to_shelf_min, sales_at_risk_before, sales_at_risk_after, feedback (`successful`, `partial`, `blocked`), comment |

Plan items materialise as ordinary `task_board_tasks` rows (`source_type = 'replenishment'`, `source_reference_id = plan_item_id`, `bucket_id = BKT-REPLEN` new bucket, `checklist_json` carries lines) **only on publish**. Before publish they exist only in the proposal's `frozen` JSON, as today. This keeps the associate app, the task board, plan revisions and notifications working with zero new associate-side plumbing.

### 4.4 Existing tables that get rows (no schema change)

- `playbook_definitions`: new playbook `shelf_replenishment`.
- `task_rules`: RULE-REP-001 priority before peak, RULE-REP-002 protect mandatory work, RULE-REP-003 respect capacity, RULE-REP-004 verify counts when stale.
- `task_board_buckets`: `BKT-REPLEN`.
- `sop_documents` and `sop_sections`: **SOP-REP-001** priority replenishment, **SOP-REP-002** backroom discrepancy and transfer, **SOP-REP-003** shelf readiness verification (fixtures `source_fixtures/sop_documents/*.md`, `sop_manifest.json`, then `seed_knowledge.py` so LumiX can cite them).
- `source_heartbeats`: add a `pos_sales` feed (the `inventory_sys` feed already exists) and its label in `feed_labels`.

### 4.5 Synthetic data (what the seeder generates, all seeded and reproducible)

| Dataset | Volume | Rules |
|---|---|---|
| `product_shelf_config` | 34 rows (one per product) | Capacity 12-30, minimum 4-6, case packs 6 and 12; electronics fast movers flagged |
| `pos_sales_hourly` | 14 days x 14 hours x 34 products, about 6,600 rows, plus today up to 2:40 PM | Base rate by department and price; weekday curve; Black Friday today; the five story SKUs at about 3x; seeded noise |
| `demand_events` | 1-2 rows | Black Friday peak 5-8 PM, multiplier 1.8 |
| `demand_forecast_windows` | 34 products x 6 windows | Derived from history x event multiplier, with a confidence band |
| `inventory_movements` | about 500 rows today | Opening counts, receipts, sales ticks, last floor refill at 11:20 AM, pickup staging; the replay overlay applies those after the baseline snapshot time |
| `putaway_lines` | 4-6 rows | ASN-003 electronics lines awaiting putaway at Dock 1 |
| Tuned story set | 7 SKUs | See 4.6 |

### 4.6 The golden story set (illustrative numbers, fixed by the seeder and asserted by tests)

At 2:40 PM store time:

| Product | Floor | Min | Cap | Velocity/h | Empty in | Backroom | Class | Proposed |
|---|---|---|---|---|---|---|---|---|
| AirPods Pro 2 | 3 | 6 | 24 | 6.5 | 28 min | 24 (on Dock 1 pallets) | Urgent | 18 |
| Galaxy Buds3 Pro Silver | 4 | 6 | 20 | 5.0 | 48 min | 20 | Urgent | 14 |
| Beats Studio Pro Black | 5 | 6 | 16 | 4.0 | 75 min | 18 | Urgent | 11 |
| Apple Watch SE 44mm | 4 | 4 | 12 | 2.4 | 1 h 40 min | 16 | Urgent (before peak) | 8 |
| iPad Air Space Black | 6 | 6 | 15 | 3.2 | 1 h 52 min | 24 | Urgent (before peak) | 9 |
| Dyson V15 Detect | 9 | 4 | 12 | 0.8 | over 8 h | 15 | Can wait | 0 |
| Galaxy Buds3 Pro Grey | 1 | 4 | 12 | 1.1 | 55 min | 0 | Backroom empty | escalate |

Totals: 5 priority products, 60 units, about 49 min for one associate (about 28 min for two), sales at risk before the peak about $4,100 (estimate), about $0 after the plan. The routine electronics restock (`TSK-FLR-010`, 20 min) is absorbed and the leftover routine part moves to after the sequence, still before 5 PM.

### 4.7 Operations

- `scripts/seed_shelf_data.py` (idempotent, seeded RNG, writes via the same ingest path style as `ingest.py`), `scripts/check_shelf_invariants.py` (golden numbers, no negative stock, sum of ledger equals baseline plus movements).
- `reset_demo.py` extended: truncates UC2 runtime tables (plans, items, confirmations, outcomes, assessments, links) and replays the seed.
- `snapshot.py` and `scripts/export_frontend_snapshot.py` extended with `shelf_config`, `sales_hourly` (today and last 3 days only), `movements`, `putaway`, `forecast` so the MSW mock mode and the backend share data.
- Grants and roles: follow `007_roles_and_grants.sql`; the app role gets read on masters and read/write on UC2 domain tables; PII views unaffected.

---

## 5. Backend plan

### 5.1 New modules (nothing existing is rewritten)

```
backend/app/runtime/shelf/
    __init__.py
    risk.py        # velocity, time-to-empty, class, exposure (pure functions, unit-tested)
    overlay.py     # applies the movements ledger up to the logical clock; reset-safe
    planner.py     # sequencing, effort, alternatives (A-E), simulation of outcomes
    detector.py    # monitor tick, creates situation + proposal, links to the truck situation
    story.py       # cause-chain facts (labour diverted, last refill, putaway pending)
    tracking.py    # live progress, KPIs, verify-and-close
```

### 5.2 Integration points (the existing code paths we touch, each with a feature gate)

| Existing code | Change | Safety |
|---|---|---|
| `engine.detect` | Dispatch `sc.kind == "shelf_replenishment"` to `shelf.detector`, same pattern as `staff_callout` | Early return, untouched for other kinds |
| `engine.create_proposal` | New `elif sit.type == "shelf_gap"` branch building `frozen` from `shelf.planner` | Other branches unchanged |
| `engine.apply_approval` | New branch `apply_shelf_approval`: create tasks, absorb or defer routine tasks, plan revision, notifications, persistence | Reuses `move_assignment`, `notify`, `persist.flush`, audit |
| `engine.situation_analysis` | Return None for the new kind (like callout) | Already supported |
| `views.situation_view` | `_walkthrough_steps` gets a `shelf` builder; `_tracking_block` gets shelf tracking | Generic fallbacks stay |
| `views.dashboard_summary` | Optional `shelf_watch` block | Additive key |
| `router.py` | New endpoints below | Additive |
| `lumix/tools/live.py`, `chat.py`, `explain.py` | New tools and briefing tile | Additive |
| `demo_baseline.py` | `restore_calm_baseline` also clears UC2 runtime and overlay | Existing tests keep passing |
| `scenarios.json` (mock and backend) | New scenario `shelf_replenishment` with `trigger: {after: "inbound_delay", at: "...19:40Z"}` | Existing scenarios untouched |
| `frontend/src/lib/api/types.ts` | New types, optional fields | Additive |

A configuration flag `SHELF_USECASE_ENABLED` (default true in demo, false elsewhere) guards the dispatch, so the feature can be turned off without code removal.

### 5.3 New API surface

| Endpoint | Purpose |
|---|---|
| `GET /shelf/overview` | Live shelf board: products, gauges, class, time to empty, peak countdown, story link |
| `GET /shelf/products/{product_id}` | Drill-down: sparkline (hourly sales vs forecast), movements, backroom, putaway, confidence |
| `GET /situations/{id}` (extended) | `diagnosis.steps.what/why`, `plan`, `story` (linked situations), `tracking` for shelf |
| `POST /proposals/{id}/validate` (extended) | Validates edits: capacity, overlap, mandatory deadlines, ordering |
| `POST /proposals/{id}/approve` (extended) | Publishes the replenishment plan |
| `POST /tasks/{task_id}/lines/{line_id}/{action}` | Associate: done, short, blocked, count mismatch per product line |
| `POST /situations/{id}/confirm-readiness` | Manager verify and close, with feedback |
| `POST /demo/shelf-alert` and extended `replay` | Presenter controls (see section 8) |
| SSE events | `shelf_risk_raised`, `replenishment_progress`, `replenishment_complete` |

### 5.4 Blocker path (reuse, do not rebuild)

An associate reporting "stock not found" or "count mismatch" on a line calls the existing blocker flow. `replan.py` already builds ladders (backroom, truck, substitute, customer). We add a shelf ladder: search stock-room staging, request transfer, substitute product, mark shelf sign and update the BOPIS promise. The manager acknowledges and approves exactly as today.

### 5.5 Tracking and verify and close

`_tracking_block` for the shelf: per-line status, units on shelf versus target (from `replenishment_confirmations` plus the overlay), expected finish time, mandatory-work-protected check. Verify and close writes `replenishment_outcomes`, restores routine tasks per the plan, resolves the situation, and computes time to shelf and the avoided-sales estimate.

### 5.6 Non-regression guarantees

1. No existing column or view changes; all new tables are additive.
2. Baseline inventory is read-only; overlay lives in memory and the movements table.
3. Dispatch is by scenario kind and situation type; existing types never enter the new branches.
4. The existing test suites must pass untouched: `test_demo_baseline`, `test_staffing`, `test_callout_story`, the pickup golden numbers (2 of 8), vitest suites.
5. New golden tests (section 10) are added next to them, not in place of them.
6. `check_shelf_invariants.py` joins the existing invariants script in the reset flow.

---

## 6. Frontend and design plan (G10X theme, professional, demo-grade)

Design language: the same tokens (maroon, red gradient for hero actions, sand surfaces, Manrope), no raw hex outside `styles/tokens.ts`, flat cards, one accent, traffic-light status that is also readable without colour (icon plus label). Motion is functional only (200 ms ease-out, reduced-motion respected). Every sentence comes from data.

### 6.1 The journey (six stops, same rail as use case 1: See, Understand, Decide, Adjust, Publish, Track, plus Verify)

| # | Screen | Job of the screen | Primary action |
|---|---|---|---|
| 0 | **Shelf alert pop-up** | Interrupt once, clearly: "5 products will run out before the 5 PM peak. Backroom has stock." Shows a mini gauge row and a countdown to the first stock-out | **See what is running out** |
| 1 | **What is running out** | Hero KPIs (products at risk, units short, sales at risk, first stock-out in), then shelf gauge cards sorted by urgency | Continue; click any gauge for the drill-down sheet |
| 2 | **Why now** | The cause chain from the truck to the shelf, evidence per product (sales sparkline against forecast), data confidence note | **See recommended plan** (hero button, bottom bar) |
| 3 | **Recommended plan** (proposal page, extended) | Ranked sequence, associate lane timeline, trade-offs panel, options A-E, the "if we wait" counterfactual | **Approve and publish**; Modify; Other options; Ask LumiX |
| 4 | **Edit plan** | Reorder, quantities, owner, start, with live validation and an impact preview | Save changes |
| 5 | **Publish confirmation** | Dialog: who is notified, what moves, what is protected | Publish plan |
| 6 | **Live tracking** | Progress ring, units on shelf, per-product status, blocked reporting, reassign | Review remaining work |
| 7 | **Verify and close** | Confirm shelf readiness, outcome summary, restoration, feedback | Confirm and close |

The same two-step walkthrough pattern as use case 1 (What, Why, then the plan page), the same `?step=` URLs, the same "Skip to the plan" strip, so the flow is a reusable pattern as Vivek asked (A15). Step 1 and 2 are not copies: they use shelf-specific visuals.

### 6.2 Key components (new, all in `components/domain/shelf/`)

| Component | Description |
|---|---|
| `ShelfGauge` | Horizontal bar: floor now, minimum marker, capacity end; colour by class; "empty in 28 min" chip; animates when the clock ticks |
| `ShelfRiskCard` | Product title, gauge, backroom and location line, velocity badge ("3.1x normal"), proposed units, click opens the sheet |
| `PeakCountdown` | "Peak starts in 2 h 20 min" with the first stock-out marker on a mini rail |
| `CauseChain` | Horizontal connected nodes (truck, crew, refill cycle, sales surge, shelf gap); done nodes green, active red; links to the truck situation |
| `VelocitySpark` | Tiny hourly sales vs forecast line for each product (SVG, no library) |
| `SequenceTable` | Ranked rows with drag handle and keyboard reorder, units stepper, effort, shelf before to after |
| `LaneTimeline` | Associate lane built on the existing `ShiftTimeline`: what moves, what stays, what is deferred |
| `TradeoffPanel` | Two columns: Protected (mandatory, deadlines kept) and Moved (routine, new time, still before due) |
| `CounterfactualBar` | "Without the plan: 5 stock-outs, about $4,100 at risk. With the plan: 0" |
| `ReadinessChecklist` | Verify and close items with associate confirmation status |
| `OutcomeSummary` | Time to shelf, units moved, sales-at-risk estimate before/after, deadlines met |
| `ShelfAlertModal` | The pop-up; focus trapped, Escape = "Later", SSE-driven, one per situation |

### 6.3 Placement and navigation

- Sidebar: new **Shelf** item (live board, `/lead/shelf`) with a badge; Situations list shows the type "Shelf gap" with the link to its parent story.
- Dashboard: **Shelf watch** tile (amber to red, countdown), the shelf alert banner using the same banner component as the truck banner, and "Today's story" strip once the link exists.
- Associate app: task card type "Priority replenishment" (see 6.5); no other associate screen changes.

### 6.4 Rules that keep the page calm (applying the lessons from the truck walkthrough)

- One idea per screen; no table on steps 1 and 2; details live in sheets.
- One primary button per screen, bottom bar clear of the chat button (reserved right padding).
- Every number clickable to its source (product sheet, movements, sales), none duplicated across tiles (each tile opens a *different* view).
- No sheet or link points at a route that does not exist (we add a route test).
- Scroll resets on step change (`ScrollToTop` already present).
- Durations in hours and minutes everywhere (`fmtDuration`).
- Plan page does not repeat steps 1-2; it starts with the decision.

### 6.5 Associate experience

A task card "Priority replenishment: 5 products, about 49 min, finish by 3:30 PM". Detail view lists products in order with location (stockroom shelf code to floor bay), required qty, per-line buttons **Done**, **Short** (enter qty), **Blocked** (reuses the blocker sheet), plus Ask LumiX with SOP-REP citations. Progress feeds the manager's live view through SSE.

### 6.6 Mock parity and tests

MSW mock gets the shelf scenario, steps and tracking so the frontend demo works without the backend. Tests: step URL sync, route existence for every link, gauge class mapping, sequence reorder and validation, counterfactual numbers, no raw hex, no scenario literals, accessibility checks (focus, labels, contrast token test).

---

## 7. LumiX integration

New tools (grounded, no free text decisions): `shelf_status`, `product_velocity`, `time_to_empty`, `replenishment_plan_explain`, `cost_of_waiting`, `shelf_story_link` (truck connection), `backroom_alternatives`. Briefing tile: "Shelf: 5 products will empty before the peak", with link. Contextual entry points per step (the A11 requirement): "Why these five products?", "What if we wait?", "Can one person do it?", "Why is Galaxy Buds Grey not in the plan?". Explanations always carry the data caveat when counts are stale. Until Bedrock billing is restored the grounded fallback produces the same structure from tool results.

---

## 8. Demo plan (the flow that must be smooth)

### 8.1 Timeline on the logical clock (store time)

| Time | Event | Who acts |
|---|---|---|
| 1:40 PM | Calm moment. Dashboard shows **Shelf watch** amber, tiny (foreshadow) | Presenter points once, does not dwell |
| 1:55 PM | Truck checks in late (existing) | Act 1, about 4 min: diagnose, plan, approve |
| 2:07-2:25 PM | Tracking shows pickups done | Existing |
| **2:40 PM** | **Time passes** (console "Next: ripple" or automatic after approval). Pop-up: shelf alert | Act 2 starts |
| 2:42-2:50 PM | What, Why, Plan, small Modify, Approve and publish | Manager (Sarah) |
| 2:50-3:25 PM | Associate app: Liam gets the task, marks lines done, one line "short" optional | Presenter switches to the associate phone view |
| 3:25 PM | Verify and close, outcome summary | Manager |

Total target: 12-14 minutes for both acts. A shorter 6-minute path exists (skip modify, skip associate).

### 8.2 Presenter script, high level

1. Open on the dashboard in the calm moment, mention the amber shelf tile. 2. Replay to the event: the truck story (existing script). 3. After approval: "The truck is handled. But look at what the delay did." The alert pops. 4. What: five gauges, the first empties in 28 minutes. 5. Why: the chain from the truck; "the stock is physically in the building, still on Dock 1 pallets". 6. Plan: ranked sequence, "routine restock is absorbed, nothing extra added, deadlines intact". 7. Modify one unit count to show control, validation turns green. 8. Publish, switch to the associate screen, tick two lines, show manager's live gauges filling. 9. Verify and close: outcome "about $4,100 at risk to $0 (estimate)". 10. One LumiX question: "What if we wait 30 minutes?"

Two proof-of-intelligence moments the audience remembers: the **backroom-empty product is not in the plan** (with an honest explanation and an escalation option), and **the routine restock is absorbed rather than added**.

### 8.3 Presenter console additions

Buttons: "Replay to calm", "Replay to the truck event" (existing), **"Fast-forward to the shelf alert"**, "Shelf alert only (standalone)", "Reset demo" (now also clears UC2). A visible "demo clock" chip tells the audience what store time it is. Fallback if the live backend misbehaves: mock mode has the same story.

### 8.4 What can go wrong in the demo, and the mitigation

| Risk | Mitigation |
|---|---|
| Data drift after earlier runs (like the "0 of 8 at risk" bug) | Reset restores UC2 state; invariants script asserts golden numbers before every demo; the run-book gets a pre-flight checklist |
| Clock confusion | Chip shows store time; each act has a fixed anchor time |
| Associate not on shift or unqualified at the anchor time | Roster seed asserted in invariants; allocator "why not" shows who was checked |
| LumiX unavailable | Grounded fallback, same layout |
| Too much on screen | Design rules in 6.4, review on screenshots before sign-off |

---

## 9. KPIs and instrumentation

Stored via `replenishment_outcomes`, `shelf_risk_assessments`, `audit_log`:

| KPI (docx) | Measure |
|---|---|
| Shelf availability at peak | Share of priority products with floor >= minimum at peak start |
| Time to shelf | Plan publish to last line done |
| Estimated lost sales avoided | `sales_at_risk_before - after`, flagged as an estimate |
| Task adherence | Share of lines done in published order |
| Manager override rate | Plans modified or rejected |
| Response time | Alert raised to plan published |

Shown on the close screen for this plan and on the Insights page as a small table. No claim of measured revenue.

---

## 10. Test and verification plan

- **Unit:** `risk.py` (time to empty, class, capacity trimming, exposure), `planner.py` (sequence respects required_by; absorbs routine task; never exceeds capacity; never defers mandatory), `overlay.py` (ledger replay equals expected quantities at 1:40, 2:40, 3:25).
- **Golden:** the seven SKUs in 4.6 (class, proposed units, totals), the cause-chain facts (labour diverted, last refill), the two stories link.
- **API:** dispatch, validation errors (capacity, overlap, stale revision 409, idempotency), approval publishes tasks and notifies; replan on blocked line.
- **Regression:** existing suites untouched and green; run the demo baseline test with UC2 enabled; assert UC1 numbers unchanged (2 of 8, David Kim plan).
- **Frontend:** vitest for components and routes, tokens and literals tests, tsc.
- **E2E (Playwright, as `scripts/sim_walkthrough.mjs` does today):** reset, truck, approve, ripple alert, walkthrough, plan, modify, publish, associate lines, verify and close; screenshots at each stop and an automatic "no 404 route, no console error, no 401" check (the class of bugs found last round).
- **Data realism review:** a table of the seeded numbers reviewed with you before UI polish.

---

## 11. Phasing, milestones and honest timeline

Meeting dates: progress by Thu 10 or Fri 11 Dec, end demo Mon 14 or Tue 15 Dec. A fully polished version of everything above is more than four working days. So we deliver in **vertical slices**, each demoable.

| Phase | Content | Demoable result |
|---|---|---|
| P0 Foundations (0.5 day) | Migration 010, tables, seed script, invariants, reset extension, feature flag | Data visible, golden numbers pass |
| P1 Detect and explain (1 day) | `risk.py`, `overlay.py`, `detector.py`, `story.py`, situation + link, API overview, dashboard Shelf watch, alert pop-up, steps 1 and 2 | **Slice 1 (by Thu/Fri): the alert and the first two screens with the real cause chain** |
| P2 Plan (1 day) | `planner.py`, options A-E, proposal page extension (sequence, lane, trade-offs, counterfactual), validate, approve and publish, task materialisation | **Slice 2: decision and publish** |
| P3 Associate and track (1 day) | Associate task card, line actions, SSE, live tracking, blocker ladder | **Slice 3: end to end operational** |
| P4 Verify, close, KPIs (0.5 day) | Outcome table, readiness, restoration, Insights table | Complete loop |
| P5 LumiX and SOP (0.5 day) | Tools, briefing tile, SOP-REP-001..003 in the knowledge store | LumiX grounded answers |
| P6 Polish and rehearsal (1 day) | Motion, empty/error states, mock parity, a11y, screenshots review, e2e, run-book update, console buttons | Demo-ready |

Scope tiers if time compresses: **Must** = P0, P1, P2 (alert, what, why, plan, publish); **Should** = P3, P4; **Could** = option C (manager), two-associate option B drag-edit polish, sparkline per product, Insights table.

---

## 12. Ideas added beyond the documents (my contributions)

1. **Ripple link**: the second situation is explained as a consequence of the first, with evidence. This is what makes it one use case.
2. **Foreshadowing**: the Shelf watch tile turns amber during use case 1, so the alert feels earned.
3. **Ledger overlay**: UC2 data evolves with the demo clock, so the shelf gauges move and baseline data is never edited.
4. **Backroom-empty branch**: the tool refuses to fake a refill and offers escalation, answering the ambiguity in the meeting note.
5. **Absorb, do not add**: routine restock merges into the priority sequence; the trade-off panel shows nothing mandatory moves.
6. **Counterfactual**: "if we wait" is a first-class option with a transparent formula.
7. **Stock still on the dock**: refill effort includes dock staging, tying the stock to the late truck.
8. **Data confidence**: stale counts raise a verification line in the checklist.
9. **Alert as a pop-up plus persistent tile**: the interruption you suggested, without losing the item if dismissed.
10. **Measured close**: outcome screen with time to shelf and an estimate clearly labelled as an estimate.

---

## 13. Decisions I need from you (each with my default)

| # | Question | Default |
|---|---|---|
| 1 | Product family for the story: electronics (as above, ties to the truck and pickups) or footwear (the docx example)? | Electronics, because it is the only family connected to the truck and the pickups |
| 2 | Alert trigger: manual console button, automatic after the plan is approved, or both? | Both (automatic after approval with a short "time passes" cue, console as backup) |
| 3 | Include the manager-covers option (C) in the first release? | No, later (Could tier) |
| 4 | Show estimated sales at risk in dollars, or only units? | Dollars, labelled "estimate", with the formula one click away |
| 5 | Associate who executes: let the allocator choose, or pin one for the demo? | Allocator chooses; invariants assert a qualified person exists at 2:40 PM |
| 6 | Add the "Shelf" sidebar item now or only the dashboard tile and situation entry? | Add it (live board is the best "wow" for a client) |
| 7 | Timeline: accept slices (alert and plan by Fri, full loop by Mon), or move the end demo date? | Slices |

Once you confirm (or say "go with the defaults"), implementation starts at P0 and I will report with screenshots at the end of each slice.
