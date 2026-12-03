# Store Operations POC — Real-World Store Situations Catalog (15 Scenarios)

**Purpose:** This document defines **15 realistic, multi-system retail store situations** encountered by **Store Managers / Shift Leads** and **Store Associates** during a 16-hour store operating day (`06:00–22:00`, trading hours `09:00–21:00`).  
**How to Use This Document:** Present these situations to any downstream **planning, scheduling, or decision-engine tool** to evaluate whether its data model, rule engine, and workflow logic can detect conflicts, compute feasible alternatives, enforce hard constraints, guide associates via scoped SOPs, and handle failure/infeasible cases without breaking.

---

## Summary Matrix of All 15 Store Situations

| ID | Situation Title | Primary Source Trigger | Core Conflict / Tradeoff | Key Hard Constraint Tested |
|---|---|---|---|---|
| **SIT-01** | Late Truck Arrival During Peak BOPIS Pickup Crunch | Oracle WMS (`shipment_checkin`) | Dock unload overlaps 8 urgent pickups due in 25 min | Protected 2-person dock crew; contiguous 4-min pickup windows |
| **SIT-02** | Partial / Short Shipment & Damaged Merchandise on Receipt | Oracle WMS (`receipt_confirmation`) | Expected replenishment is short & damaged; open customer orders depend on stock | Separate `accepted`, `damaged`, `rejected` counts; never add damaged units to sellable stock |
| **SIT-03** | Wrong SKU / Unmapped Item Delivered on Inbound ASN | Oracle WMS (`receipt_scan`) | Physical box contains unmapped/wrong SKU not on PO | Quarantine bad mapping; do not silently map to expected SKU or corrupt book stock |
| **SIT-04** | Phantom Inventory During Urgent BOPIS Pickup | Planner (`task_blocker`) + Inventory | Book says available, shelf & backroom empty while customer deadline looms | Blocker ≠ automatic write-off or fulfillment; re-evaluate pickup risk |
| **SIT-05** | 48-Hour Unclaimed Pickup No-Show & Cycle-Count Variance | Shopify OMS + Clock + Inventory | Staged order expires after 48h; return-to-shelf reveals physical count mismatch > 5 | Release reservation only on explicit event; strict `> 5` variance threshold (`RULE-009`) |
| **SIT-06** | Sudden BOPIS + Ship-From-Store Surge (Infeasible Demand) | Shopify OMS (order burst) | 12+ urgent pickups arrive when max qualified capacity is 8 | Honest infeasible state reporting (`at_risk_count`); never fake 100% completion |
| **SIT-07** | Mid-Shift Associate Call-Out Leaving Critical Zone Uncovered | Roster (`called_out`) | Fitting room / returns desk drops below safe coverage; flex capacity vanishes | Minimum floor coverage (`RULE-003`); no double-counting staff across zones |
| **SIT-08** | Overlapping Break Conflict & Weekly Overtime Cap | Roster (`work_intervals`) | Two associates' breaks collide; only backup worker is near 40-hr weekly limit | Break stagger within legal window (`RULE-004`); actual workweek hours vs. remaining cap (`RULE-010`) |
| **SIT-09** | Expired Skill Certification Blocking Reassignment | Roster (`employee_skills`) | Nearest available associate's forklift / LP / electronics cert expired yesterday | Skill & cert validity checked at exact task execution time (`RULE-005`) |
| **SIT-10** | Critical EAS Alarm / ORC Incident During Break Window | LP System (`lp_incident`) | `critical` LP alert triggers while only LP-certified associate is on break or across store | Severity boundary (`critical` triggers `RULE-008`, `high` does not); zone travel cost & valid break protection |
| **SIT-11** | Register Void Spike & Cash Till Variance Over Threshold | POS / LP (`void_spike`, `cash_variance`) | 5 voids in 30 min + till short `-$23.50` while checkout queue builds | Separation of POS audit task from customer blame; manager-only approval authority |
| **SIT-12** | Mid-Day POS Terminal Outage + Sales Floor Spill Hazard | Facilities / Safety (`task_blocker`) | Register 4 freezes while liquid spill blocks Aisle 3 during peak traffic | Safety work is non-deferrable & priority 1 (`is_deferrable = FALSE`); checkout throughput impact |
| **SIT-13** | High-Value Return Fraud Flag & Disputed Price Match | OMS / Customer Service | Customer disputes fraud hold / demands competitor price match above associate limit | Role-scoped SOP authority limits; associate cannot override manager-level compensation |
| **SIT-14** | Promotional End-Cap Reset Due Before Evening Rush | Visual Merch / Planner | Mandatory promo reset competes with floor replenishment & pickup support | Distinguish deferrable routine work from fixed promotional hard deadlines |
| **SIT-15** | Shift Handover with Unresolved Blockers + Stale Workforce Feed | Cross-Shift + Middleware (`source_heartbeats`) | Incoming lead takes over 3 open blockers while roster heartbeat is >10 min stale | Stale-evidence guard (`STALE_SOURCE`); optimistic lock (`row_version`) prevents overwriting newer edits |

---

## Detailed Situation Breakdowns

---

### SIT-01: Late Truck Arrival During Peak BOPIS Pickup Crunch *(Reference Golden Case)*

- **Operational Trigger:**  
  An inbound replenishment truck (`ASN-2026-11-27-003`) scheduled for `12:30` checks in late at the dock at `13:55` (`85 minutes` late) via an Oracle WMS `shipment_checkin` event (`source_revision = 2`).
- **Store Conflict:**  
  At `13:55`, **8 pending BOPIS pickup orders** are due at `14:20` (`25 minutes` away), each requiring `4 contiguous minutes` (`32 worker-minutes` total). Only **1 primary picker** is free continuously from `13:55–14:20` (`25 minutes` → max **6 pickups** = `24 min`), leaving **2 pickups at risk**. Meanwhile, the late truck requires **2 certified dock unloaders** (`13:55–14:25`). Reassigning a dock unloader to pick orders would break dock safety rules.
- **What the System Must Calculate:**
  1. Detect the `85-minute` delay and active dock window (`13:55–14:25`) without modifying sellable inventory on check-in alone.
  2. Enforce hard constraint `RULE-001` (protect 2 qualified unloaders on dock).
  3. Compute primary picker bound: `floor(25 / 4) = 6` pickups; identify **2 at-risk** pickups in baseline (`6/8`).
  4. Search qualified `PICKUP` associates for contiguous free intervals (`>= 4 min`), identifying a flex associate currently assigned to a `deferrable` low-priority floor restock (`due 17:00`). Deferring that task frees a `10-minute` contiguous window (`13:55–14:05`), yielding `floor(10 / 4) = 2` pickups → **8/8 feasible**.
  5. Evaluate counterfactuals automatically: if flex calls out (`6/8`), if approval is delayed to `13:57` (`5 + 2 = 7/8`), or if flex only has fragmented `3 min + 7 min` gaps (`6 + 1 = 7/8`).
- **Shift Lead Experience:** Sees why 2 pickups were at risk, reviews the proposal (keep 2 dock staff protected, defer routine floor restock, assign 2 pickups to flex), asks LumiX *"Why move pickups up?"*, and publishes Revision 2 atomically.
- **Associate Experience & SOP:** Primary/flex pickers receive updated task priorities tied to `SOP-PU-001` (normal pick & stage); dock crew receives `SOP-RCV-001` (2-person unloading safety).
- **Planner Stress-Test Questions:** *Does your planner preserve protected multi-worker dock tasks, model contiguous vs. fragmented time windows, respect `is_deferrable`, and keep proposals separate from published state until human approval?*

---

### SIT-02: Partial / Short Shipment & Damaged High-Demand Merchandise on Receipt

- **Operational Trigger:**  
  A morning/mid-day electronics truck completes RF scanning in Oracle WMS (`receipt_confirmation`), but 1 line expected at `4 CASE × 6 EACH = 24 units` records `20 scanned`: `18 accepted`, `2 damaged`, and `4 units short` against manifest (`shipment_line_status = 'short'`).
- **Store Conflict:**  
  Customer BOPIS and ship-from-store orders were expected to draw from incoming stock, and the store's floor shelf for that high-demand SKU is already near `reorder_point`. If the system blindly adds `24` (expected) or `20` (scanned) units to sellable inventory, the store will oversell `4`–`6` units it cannot physically fulfill.
- **What the System Must Calculate:**
  1. Convert `CASE` to `EACH` via `product_uom_conversion` before updating stock.
  2. Enforce conservation: `accepted (18) + damaged (2) + rejected (0) = scanned (20)`, and `short = expected (24) - scanned (20) = 4`.
  3. Increment `backroom_sellable` by **only `18`**, place **`2` into `nonsellable`** (never double-counted as both `nonsellable` and a write-off), and keep the `4` short units out of stock.
  4. Trigger a short-receipt discrepancy task (`BKT-RECV`) and evaluate whether open unreserved orders now face `available_to_promise = 0`.
- **Shift Lead Experience:** Reviews discrepancy summary (`4 short`, `2 damaged`), approves vendor claim / re-order escalation, and sees which unfulfilled orders cannot be promised.
- **Associate Experience & SOP:** Receiving associate gets a follow-up task citing `SOP-RCV-002` (Partial Shipment & Short Receipt) and `SOP-RCV-001` Section `S04` (quarantine damaged cartons).
- **Planner Stress-Test Questions:** *Does your data model distinguish `expected`, `scanned`, `accepted`, `damaged`, and `rejected` quantities in base units after UOM conversion?*

---

### SIT-03: Wrong SKU / Unmapped Item Delivered on Inbound ASN

- **Operational Trigger:**  
  During dock unload, an associate scans a carton barcode `ITM-UNKNOWN-998` (or a valid SKU that does not match the PO line on `ASN-2026-11-27-006`). The WMS feed sends an event containing an unmapped `native_item_code`.
- **Store Conflict:**  
  The physical pallet takes up dock staging space (`Z-DOCK-1`), the PO cannot close cleanly, and an unmapped SKU threatens to either crash the ingestion pipeline or get silently guessed by string similarity into the wrong product inventory.
- **What the System Must Calculate:**
  1. Ingestion adapter rejects/quarantines the unmapped record into `ingestion_rejections` with `rejection_reason = 'UNMAPPED_NATIVE_SKU'` — **never guesses by fuzzy string match**.
  2. Unrelated valid lines on the same shipment or other feeds continue processing cleanly.
  3. A high-priority `investigate_wrong_item` task is surfaced in `BKT-RECV` without mutating `store_inventory` for the ordered SKU.
- **Shift Lead Experience:** Sees quarantine alert + blocked PO closure task; decides whether to hold at dock for carrier return or request vendor ASN correction.
- **Associate Experience & SOP:** Associates scan and isolate the carton in quarantine zone per `SOP-RCV-001#S04` and log details without creating fake stock.
- **Planner Stress-Test Questions:** *Can your ingestion layer isolate bad/unmapped native IDs into quarantine while keeping canonical inventory untouched and unaffected events flowing?*

---

### SIT-04: Phantom Inventory During Urgent BOPIS Pickup

- **Operational Trigger:**  
  At `14:02`, an associate picking urgent order `#10042` (`TSK-PU-002`, due `14:20`) checks both Sales Floor (`floor_sellable = 1`) and Stockroom (`backroom_sellable = 1` in system book), cannot physically find the item (`APL-IPAD-AIR-256-BLK`), and reports a blocker (`blocker_type = 'item_not_found'`).
- **Store Conflict:**  
  System book says stock exists (`available_to_promise >= 0` before blocker), and the customer is arriving in `18 minutes`. The associate cannot fulfill the order, must not silently cancel or write off a `$749.99` iPad on their own, and the Shift Lead's previously published `8/8` readiness assumption is now broken.
- **What the System Must Calculate:**
  1. Transition `TSK-PU-002` to `status = 'blocked'`, `has_blocker = TRUE`, preserving `original_due_at = 14:20`.
  2. Invalidate the `8/8` readiness projection (`7/8` at best; `1` order exposed/at-risk).
  3. **Do not** automatically write off `store_inventory` or cancel `oms_fulfillment_orders` purely from a missing-item report; keep the reservation active until an authorized inventory adjustment or customer resolution occurs.
  4. If a subsequent physical cycle count confirms variance `> 5` units on another high-velocity SKU, trigger `RULE-009`.
- **Shift Lead Experience:** Sees `TSK-PU-002` flagged `blocked` against its `14:20` deadline, sees financial exposure (`$749.99`), and initiates either a manager deep-search, customer-approved substitution (e.g., `APL-IPAD-AIR-256-BLU` if in stock), or cancellation/refund.
- **Associate Experience & SOP:** Opens task help → LumiX **must** cite `SOP-PU-002` (`Missing Item During Pickup Fulfillment`: 3-minute adjacent/backroom search → report blocker `item_not_found` → wait for Lead direction), **not** `SOP-PU-001` (normal pick) and **not** draft/archived versions.
- **Planner Stress-Test Questions:** *Does your system invalidate prior feasibility claims when a blocker occurs, prevent unauthorized inventory write-offs, and route LumiX to the missing-item SOP instead of the normal pick SOP?*

---

### SIT-05: 48-Hour Unclaimed Pickup No-Show & Cycle-Count Variance Discovery

- **Operational Trigger:**  
  Logical clock reaches `48+ hours` after `oms_fulfillment_orders.pickup_ready_at` (`pickup_collected_at IS NULL`) for an older order from 2 days prior, triggering a `Return staged pickup to shelf` task (`SOP-PU-003`). When the associate returns the item to its home shelf (`LVI-501-ORIG-32-34`), a spot count reveals `5` units physically on hand vs. `12` in book (`absolute variance = 7`).
- **Store Conflict:**  
  Held inventory is locked away from walk-in shoppers while the customer never showed up, and the shelf count discrepancy exceeds the store's variance tolerance (`> 5` base units per `RULE-009`). Also, the order must not be auto-refunded by the clock alone without explicit return-to-shelf authorization.
- **What the System Must Calculate:**
  1. Identify orders past the `48-hour` hold policy from multi-day history (`>= 7 days` prior data).
  2. Generate return-to-shelf task; only upon explicit completion/authorization move `staged_sellable` → `floor_sellable` and update `inventory_reservations.status = 'released'`.
  3. Record physical count observation (`counted = 5`, `book = 12`, `variance = -7`) separately from an approved stock correction.
  4. Evaluate `RULE-009` strictly (`abs(variance) > 5` triggers investigation & optional fulfillment hold; boundary `abs(variance) = 5` must **not** trigger).
- **Shift Lead Experience:** Approves release of the expired hold and investigates the `-7` variance (`LP` / shrink review vs. miscount) before approving `inventory_adjustments`.
- **Associate Experience & SOP:** Guided by `SOP-PU-003` (48-Hour Hold & Return-to-Shelf) and `SOP-PU-002#S02` (spot cycle count check).
- **Planner Stress-Test Questions:** *Do you seed multi-day history (not just 1 shift), separate count observations from ledger adjustments, and enforce strict `> 5` boundary logic?*

---

### SIT-06: Sudden BOPIS + Ship-From-Store Surge Exceeding Qualified Staff Capacity (Infeasible Plan)

- **Operational Trigger:**  
  Between `13:45` and `13:55`, an online flash promo pushes **10 or 12 eligible BOPIS + ship-from-store orders** due by `14:20` (`40–48 worker-minutes`), while total contiguous qualified `PICKUP` capacity (primary `25 min` + flex `10 min`) can at best complete **8 orders** (`32 worker-minutes`), and dock crew must remain protected.
- **Store Conflict:**  
  There is **mathematically no feasible schedule** that meets every `14:20` deadline without violating either dock safety (`RULE-001`), minimum floor coverage (`RULE-003`), or non-preemptible task durations. A naive planner might either silently drop tasks, double-book an associate, or falsely claim "all on time."
- **What the System Must Calculate:**
  1. Compute exact capacity ceiling (`6 + 2 = 8` max pickups on time).
  2. Explicitly mark the full-completion goal **infeasible** (`is_feasible = FALSE`, `reason_code = 'INSUFFICIENT_CONTIGUOUS_CAPACITY'`, `at_risk_count = 2` or `4`).
  3. Prioritize which `8` orders get fulfilled first (by earliest deadline, VIP/expedited tag, or order value exposure) and surface the `2–4` at-risk orders transparently to management.
- **Shift Lead Experience:** Sees an honest warning (*"Max achievable by 14:20 = 8/10 orders; 2 orders at risk"*), plus escalation options (store manager `EMP-04-001` steps in for flex coverage, or proactively notify customers of delay).
- **Associate Experience & SOP:** Receives a clean, conflict-free queue of the `8` prioritized picks without impossible overlapping timestamps.
- **Planner Stress-Test Questions:** *Does your planner gracefully report infeasible states and exact `at_risk_count` instead of double-booking employees or silently breaking hard constraints?*

---

### SIT-07: Mid-Shift Associate Call-Out Leaving Critical Zone Uncovered

- **Operational Trigger:**  
  At `09:45` (just before `SHIFT-MID` starts at `10:00`), Roster emits an update marking associate `EMP-04-013` (assigned to `Z-FITTING` fitting rooms) as `status = 'called_out'`. Later, at `13:55`, a second counterfactual removes the flex associate's availability.
- **Store Conflict:**  
  `Z-FITTING` loses coverage (high shrink risk zone), and overall floor headcount risks dropping below `minimum_floor_staff_count = 2` (`RULE-003`). Worse, if the system only checks initial roster plans instead of live attendance/`work_intervals`, it will assign tasks to an absent worker!
- **What the System Must Calculate:**
  1. Remove all `EMP-04-013` availability intervals from `work_intervals` (`absence` overrides `scheduled_shift`).
  2. Re-evaluate `RULE-003` (minimum 2 floor staff per interval, **without double-counting staff currently assigned to dock or on break**).
  3. Block optional/non-essential backroom moves and flag uncovered fitting room duties to the Shift Lead.
  4. In the flex call-out counterfactual (`C03`), cap pickup capacity at `6/8` rather than reassigning dock workers.
- **Shift Lead Experience:** Receives immediate coverage alert at `09:45` / `10:00` and reassigns a floor-qualified associate (`EMP-04-009`) or covers `Z-FITTING` via rotation.
- **Associate Experience & SOP:** Remaining floor associate receives fitting-room rotation checklist citing `SOP-LP-002` (Fitting Room Monitoring).
- **Planner Stress-Test Questions:** *Does your capacity calculation distinguish planned roster from live attendance/call-outs and prevent double-counting dock/break staff toward floor minimums?*

---

### SIT-08: Overlapping Break Conflict & Weekly Overtime Cap Approaching

- **Operational Trigger:**  
  Two key associates (`EMP-04-004` and `EMP-04-005`) have scheduled meal breaks starting within `10 minutes` of each other (`12:00` and `12:05`), creating a coverage hole during lunch rush (`RULE-004`). Meanwhile, `EMP-04-009` (part-time, `max_weekly_minutes = 1500` / `25 hrs`) already has `23.5 hours` (`1410 min`) of prior actual clock intervals in the Sunday–Saturday workweek (`remaining = 90 min < 120 min` threshold for `RULE-010`).
- **Store Conflict:**  
  If both associates take breaks together, receiving/floor coverage drops below minimum. However, moving a break arbitrarily late could violate synthetic break-window policy. And assigning extra flex work to `EMP-04-009` risks pushing her over her `25-hour` weekly cap.
- **What the System Must Calculate:**
  1. Derive `worked_minutes_to_date` from actual clock intervals across the past `7 days` (`work_intervals` where `interval_kind = 'actual_clock'`, subtracting unpaid breaks per `policies.yaml`), **not** from planned shift lengths.
  2. Add committed remaining shift minutes to check `remaining_allowable_minutes < 120` → fire `RULE-010` (`Overtime Warning`: distinguish soft warning vs. hard cap).
  3. For `RULE-004` (Break Stagger): propose shifting one break by `15 minutes` **only if** the new break still sits inside the allowed synthetic meal-window; if no legal move exists, escalate to Lead.
- **Shift Lead Experience:** Sees exact remaining weekly minutes per employee (`90 min left for EMP-04-009`) and approves a compliant `15-minute` break stagger.
- **Associate Experience & SOP:** Associate sees updated break time clearly on their shift view before their break starts.
- **Planner Stress-Test Questions:** *Do you compute overtime from multi-day actual clock history minus unpaid breaks, and validate that staggered breaks stay inside legal/policy windows?*

---

### SIT-09: Expired Skill Certification Blocking Task Reassignment

- **Operational Trigger:**  
  At `14:00`, a pallet in `Z-DOCK-1` requires powered forklift movement (`FORKLIFT` skill, `require_valid_cert = TRUE`) or a pickup crunch needs an extra picker whose `PICKUP` certification (`cert_expires`) expired on `2026-11-26` (yesterday). Meanwhile, a seasonal associate (`EMP-04-014`) on shift lacks `RECEIVING` and `LOSS_PREVENTION` skills entirely.
- **Store Conflict:**  
  On paper, there are "3 free associates" standing on the floor, so a skill-blind scheduler thinks capacity is plenty. In reality, none of the free workers hold a valid, non-expired certification for the task (`RULE-005`).
- **What the System Must Calculate:**
  1. Join `task_skill_requirements` against `employee_skills` and verify `proficiency >= min_proficiency` **AND** `(cert_expires IS NULL OR cert_expires >= task_date)` at the exact scheduled time.
  2. Reject assigning an expired-cert worker (`SKILL_NOT_VALID` — counterfactual `C06`).
  3. Trigger `RULE-005` (Skill Coverage Alert) parameterized by required `skill_code` (works uniformly for `FORKLIFT`, `RECEIVING`, `PICKUP`, `LOSS_PREVENTION`).
- **Shift Lead Experience:** Sees why the idle associate wasn't auto-assigned (*"EMP-04-009 PICKUP cert expired 2026-11-26"*) and routes the task to a certified lead/specialist or marks compliance renewal needed.
- **Associate Experience & SOP:** Uncertified associates are never pushed hazardous or restricted tasks; compliance/certification renewal task is logged in `BKT-COMPLY`.
- **Planner Stress-Test Questions:** *Does your scheduler check `cert_expires` against the logical task timestamp and parameterize skill coverage across any skill code?*

---

### SIT-10: Critical EAS Alarm / Suspected ORC Incident While LP Staff Are On Break

- **Operational Trigger:**  
  At `16:00`, an EAS security tower sounds at `Z-FITTING` / store exit and specialist `EMP-04-012` logs an `lp_incidents` event (`incident_type = 'orc_alert'` or `'eas_alarm'`, `severity = 'critical'`). At that moment, `EMP-04-012` is on scheduled break (`16:00–16:30`) or stationed in `Z-FLOOR-B`, while `EMP-04-007` (LP-trained) is at `Z-CHECKOUT`.
- **Store Conflict:**  
  A `critical` LP incident requires immediate response (`RULE-008`), whereas a `high` severity incident must **not** trigger the `critical`-only rule (`R09`). The system must neither auto-assign an untrained seasonal worker (`EMP-04-014`) nor claim an associate is "nearest" without observed zone location and `zone_travel_costs` data (`R13`).
- **What the System Must Calculate:**
  1. Evaluate `RULE-008`: trigger **only** on `severity = 'critical'` (verify negative test with `severity = 'high'`).
  2. Use parameterized `RULE-005` (`skill_code = 'LOSS_PREVENTION'`) to find eligible active staff not on break.
  3. Rank eligible responders using observed `zone_id` + `zone_travel_costs` travel minutes (never hallucinate GPS proximity).
  4. If zero eligible LP staff are available without violating checkout/break constraints, escalate to Store Manager / Shift Lead (`no_safe_eligible_worker`).
- **Shift Lead Experience:** Sees critical LP task + travel estimate + break constraint warning; authorizes immediate reassignment or steps in personally.
- **Associate Experience & SOP:** Responding associate sees `SOP-LP-001` (polite receipt check, strict non-detention/de-escalation policy, no accusation of wrongdoing).
- **Planner Stress-Test Questions:** *Does your rule engine enforce strict severity boundaries (`critical` vs. `high`), model `zone_travel_costs` for proximity, and refuse unqualified replacements?*

---

### SIT-11: Register Void Spike & Cash Till Variance Exceeding Threshold

- **Operational Trigger:**  
  At `15:45`, Checkout Register 3 triggers `5` consecutive transaction voids within `30 minutes` (`lp_incidents.incident_type = 'void_spike'`), followed at `18:15` by Register 1 reporting a `-$23.50` till variance (`cash_variance`), exceeding the `±$5.00` SOP tolerance (`SOP-CH-001`).
- **Store Conflict:**  
  A cashier cannot audit their own register variance (segregation of duties), closing Register 3 for reconciliation increases checkout queue wait times during evening traffic, and raw incident logs must not automatically accuse an employee of theft.
- **What the System Must Calculate:**
  1. Generate a `BKT-LP` / `BKT-COMPLY` audit task requiring `shift_lead` or `store_manager` role (`assigned_to <> register_operator`).
  2. Temporarily reduce active checkout lane capacity by 1 terminal during audit (`15 min`), checking floor/cashier coverage.
  3. Keep `lp_incidents` neutral (`status = 'investigating'`), never attributing fault without investigation.
- **Shift Lead Experience:** Performs blind till count and void-log review while assigning backup cashier to Register 2.
- **Associate Experience & SOP:** Shift Lead follows `SOP-CH-001` (Cash Handling & Till Reconciliation — variance threshold `±$5.00`, safe drop verification); cashier receives neutral queue-management instructions.
- **Planner Stress-Test Questions:** *Can your task assignment enforce role/segregation-of-duties constraints (auditor ≠ cashier) and model temporary station downtime?*

---

### SIT-12: Mid-Day POS Terminal Outage + Sales Floor Spill Hazard (Non-Deferrable Safety)

- **Operational Trigger:**  
  At `14:50`, an associate reports two simultaneous operational blockers: (1) a liquid spill in `Z-FLOOR-A` Aisle 3 (`blocker_type = 'safety_hazard'`, `severity = 'critical'`), and (2) POS Terminal 4 crash (`equipment_down`, `severity = 'high'`).
- **Store Conflict:**  
  A customer safety hazard **cannot be deferred** (`is_deferrable = FALSE`, priority `1`) even if BOPIS pickups or visual merchandising resets are underway. Meanwhile, losing POS Terminal 4 slows checkout and forces a cashier shift or IT reboot task.
- **What the System Must Calculate:**
  1. Immediately insert/escalate `TSK-MNT-002` (Spill Clean-up, `priority = 1`, `is_deferrable = FALSE`, `estimated_duration_minutes = 10`).
  2. Temporarily preempt or defer lower-priority `is_deferrable = TRUE` work (e.g., `TSK-VM-001` signage) to free an associate immediately, **without** violating dock protection (`RULE-001`) or protected in-progress tasks (`is_preemptible = FALSE`).
  3. Trigger `RULE-006` if any critical blocker stays unacknowledged `> 15 minutes`.
- **Shift Lead Experience:** Receives immediate high-priority alert; confirms spill containment within minutes and tracks POS reboot status.
- **Associate Experience & SOP:** Assigned associate gets immediate step-by-step checklist from `SOP-SF-001` (wet-floor cones, clear customers, PPE, clean-up, incident log).
- **Planner Stress-Test Questions:** *Does your scheduler treat safety tasks as non-deferrable priority-1 interrupts while respecting `is_preemptible = FALSE` on locked tasks?*

---

### SIT-13: High-Value Return Fraud Flag & Disputed Price Match Escalation

- **Operational Trigger:**  
  At `15:30`, a customer at the Returns Desk requests a cash refund on a high-value electronics item (`DYS-V15-DETECT`, `$749.99`) without a valid matching receipt (`financial_status` / return check flags potential abuse), while another customer at Register 1 demands a competitor price match (`$85` discount) exceeding the associate's POS override limit (`SOP-CS-002`).
- **Store Conflict:**  
  Associates lack system permission to override high-dollar price matches or bypass return fraud flags. If the associate waits passively without escalating, checkout lines back up and customer frustration spikes (`SOP-CS-001`).
- **What the System Must Calculate:**
  1. Associate logs `task_blockers` (`blocker_type = 'customer_escalation'`), generating an urgent `shift_lead` / `store_manager` approval task (`BKT-RETURNS` / `BKT-CUST-SVC`).
  2. Role-scoped SOP filtering ensures LumiX surfaces associate de-escalation steps (`SOP-CS-001` Section `S01–S02`) and explicitly states manager-only override thresholds (`S03–S04`), hiding manager-only override codes from seasonal/associate roles if restricted.
  3. If an approved return occurs, `oms_orders.financial_status` and `inventory_adjustments` (`adjustment_type = 'return'`) reconcile without mixing defective (`nonsellable`) vs. restockable (`floor_sellable`) items.
- **Shift Lead Experience:** Sees escalation with order history, customer wait duration, and policy thresholds; walks to register to resolve.
- **Associate Experience & SOP:** Receives clear script from `SOP-CS-001` & `SOP-CS-002` and knows exact dollar threshold requiring Lead sign-off.
- **Planner Stress-Test Questions:** *Does your SOP layer enforce role-based section scoping (`applicable_roles`) and prevent associates from executing manager-only financial/inventory mutations?*

---

### SIT-14: Promotional End-Cap Planogram Reset Due Before Evening Rush

- **Operational Trigger:**  
  Corporate merchandising schedule sets a hard `17:00` deadline for a Black Friday promotional end-cap reset (`TSK-VM-001`, `30 min`, requires `VISUAL_MERCH` skill) in `Z-FLOOR-A`, plus holiday signage placement (`TSK-VM-002`, `20 min`). Earlier at `13:55`, `TSK-VM-001` was marked `is_deferrable = TRUE` to save the `14:20` pickups — **but it cannot be deferred past `16:30`** or it will miss its `17:00` deadline!
- **Store Conflict:**  
  Deferring routine work at `13:55` solves the pickup crunch, **but** if the system forgets to reschedule the deferred task before its own `due_at` (`17:00`), or assigns it to someone without `VISUAL_MERCH`, the evening promotional display won't be ready for peak shoppers.
- **What the System Must Calculate:**
  1. When `TSK-VM-001` is deferred at `13:55`, verify `new_planned_end_at <= original_due_at` (`17:00`) using `EMP-04-009` (`VISUAL_MERCH`) after `14:45` (post-break).
  2. If the planogram reference image/system is down (`blocker_type = 'system_error'`), log blocker and hold sign-off.
  3. Enforce `task_dependencies` (`finish_to_start`): signage (`TSK-VM-002`) cannot start until fixture reset (`TSK-VM-001`) finishes.
- **Shift Lead Experience:** Sees that deferring `TSK-VM-001` at `13:55` still fits cleanly at `15:00–15:30` before the `17:00` deadline.
- **Associate Experience & SOP:** Follows `SOP-VM-001` checklist (fixture prep → product placement → promotional signage → verification photo).
- **Planner Stress-Test Questions:** *When your planner defers a task to solve a crunch, does it re-place that task in a valid future slot respecting `due_at`, `break` windows, `VISUAL_MERCH` skill, and `task_dependencies`?*

---

### SIT-15: Shift Handover with Unresolved Blockers + Stale Feed & Stale Revision Conflict

- **Operational Trigger:**  
  At `14:00`, Opening Shift Lead (`EMP-04-002`) hands off to Mid-Day Shift Lead (`EMP-04-003`). Simultaneously:
  1. `3` tasks remain open/blocked from morning (`TSK-PU-006` missing item, `TSK-RCV-005` wrong SKU, `TSK-CMP-002` pending cash audit).
  2. The Workforce (`roster`) feed heartbeat is `18 minutes` old (`> 10 min` threshold in `source_heartbeats`).
  3. Both leads have the shift plan open: Lead A tries to publish `revision = 2`, while Lead B tries to publish against stale `expected_revision = 1` (or a new task update changes `row_version` during review, as shown on Slide 3 of the reference deck!).
- **Store Conflict:**  
  If the planner evaluates a plan using stale roster data without warning, it may assign tasks to someone who already clocked out or called off. And if two leads (or a mid-review source update) publish concurrently without optimistic locking, the newer blocker or schedule change gets silently overwritten.
- **What the System Must Calculate:**
  1. Check `evidence.v_source_freshness`: detect `age_minutes > freshness_threshold_minutes` (`18 > 10`) → mark `is_fresh = FALSE` (`STALE_SOURCE`) and **prohibit claiming a fully verified feasible plan** until refreshed.
  2. Enforce optimistic concurrency via `expected_revision` / `row_version` and `idempotency_key`: reject stale publication with a conflict error and trigger a refreshed proposal incorporating the latest task/blocker state.
  3. Carry all open `task_blockers` cleanly into `BKT-HANDOVER` preserving immutable `original_due_at` and full `shift_publications` revision history.
- **Shift Lead Experience:** Incoming Lead sees exact handover queue, stale-feed warning (*"Roster heartbeat 18m old — refresh before publishing"*), and blocked-proposal refresh when a task changes during review.
- **Associate Experience & SOP:** Continues seeing only the latest committed `active` publication version, never half-baked draft proposals.
- **Planner Stress-Test Questions:** *Does your system detect stale source heartbeats (`STALE_SOURCE`), block stale-revision overwrites during concurrent review, and preserve cross-shift handover continuity?*

---

## Planner Evaluation Checklist (Questions to Ask the Planning Tool)

When presenting `SIT-01` through `SIT-15` to the planning tool, verify it answers **YES** with concrete mechanisms for all 10 checks below:

1. **Multi-Source Crosswalk:** Can it ingest independent native IDs (`shop-004`, `RCV-04`, `PLAN-STORE-04`) and quarantine unknown IDs without guessing?
2. **Event Time vs. As-Of Replay:** Can it separate baseline state from future events (`available_at`), handle duplicate/out-of-order revisions idempotently, and detect stale feeds?
3. **Hard vs. Soft Constraints:** Does it strictly protect dock unloaders, minimum floor coverage, safety tasks, valid certifications, and legal break windows while only flexing `is_deferrable` work?
4. **Contiguous Interval Math:** Does it schedule non-preemptible tasks into contiguous `[start, end)` intervals (rejecting `3m + 7m` for a `4m` task) and avoid double-counting multi-worker team tasks?
5. **Honest Infeasibility:** When demand exceeds capacity (`SIT-06`), does it report exact `at_risk_count` and reason codes instead of faking a valid schedule?
6. **Inventory Conservation:** Does it separate `expected`, `scanned`, `accepted`, `damaged`, `short`, `reserved`, and `available_to_promise` without double-counting or auto-writing off phantom stock?
7. **Proposal vs. Publication Separation:** Are generated proposals stored separately from live operational state until an authorized Shift Lead commits a revisioned `shift_publication`?
8. **Optimistic Concurrency & Blocker Handling:** If a task changes or a blocker is reported during lead review, does it reject the stale proposal and recompute?
9. **Scoped Read-Only SOP Guidance:** Can LumiX cite exact approved `(sop_id, version_id, section_anchor)` rules filtered by store and role—excluding drafts, archived versions, and unauthorized overrides?
10. **Strict Rule Boundaries:** Does it enforce exact boundaries (e.g., inventory variance `> 5`, LP severity `critical` vs. `high`, `48-hr` no-show hold, `> 15 min` blocker escalation, `< 120 min` overtime warning)?
