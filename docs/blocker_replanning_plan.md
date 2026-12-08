# Blocker replanning — design and implementation prompt

Status: **design, not yet implemented**. This document is written so it can be handed to an engineer
(or a coding agent) as the complete brief for the change. Read sections 1–4 for the reasoning,
section 5 for the per-reason playbooks, and sections 8–13 for exactly what to build.

---

## 1. What happens today, and why it is not enough

When an associate taps **I'm blocked** on a task:

1. `POST /tasks/{id}/blockers` creates an in-memory blocker, marks the task as blocked, creates a
   `task_blocker` situation with status `analysing`, notifies leads and emits `blocker_raised`.
2. The lead opens the blocker queue and can **Acknowledge**, **Resolve** or **Replan**.
3. **Replan** only sets the situation status to `replanning`. The chosen reason and note are thrown
   away, no proposal is built, nobody is reassigned and nothing is published.

Structural gaps:

- `engine.situation_analysis()` returns `None` for anything that is not the golden inbound-delay
  scenario, so `create_proposal`, `proposal_view`, `/validate` and `/approve` cannot work for a
  blocker situation.
- `has_skill()` ignores certification expiry, so RULE-005 is only half enforced. For example, Liam's
  expired ELECTRONICS certification would still be accepted.
- Blockers are never persisted. `task_blockers` exists in the schema, but a backend restart loses
  every blocker.
- The blocker reasons in the UI (`item_damaged`, `wrong_location`, `equipment`, `safety`) do not
  match the `task_blockers.blocker_type` CHECK values (`equipment_down`, `safety_hazard`, …).

## 2. How a real store manager replans: the principles the engine must follow

Every alternative the engine produces must be explainable through these rules. If an option breaks
one, it is shown as infeasible with the reason. It is never silently dropped and never silently
recommended.

| # | Principle | What it means in code |
|---|---|---|
| P1 | **Safety first, always** | A safety blocker outranks every deadline. Work in the hazard zone stops. It is never deferrable (SIT-12). |
| P2 | **The customer promise is fixed** | `original_due_at` never moves. A plan either meets it or says honestly that it does not, and then offers a customer-facing action. |
| P3 | **Smallest change that works** | Prefer the fewest people moved, the fewest tasks touched, and no role escalation (associate before shift lead before store manager). |
| P4 | **Hard rules are walls** | RULE-001 (dock crew of 2 stays together), RULE-003 (at least 2 floor staff), RULE-005 (skill plus valid cert), on-shift only, no double-booking. |
| P5 | **Soft rules are warnings** | RULE-002 (pickup finishing within 20 min of its deadline), RULE-004 (break stagger), RULE-010 (overtime). An option may break them, but it gets flagged. |
| P6 | **No silent money or stock moves** | No write-off, refund, substitution or cancellation without explicit approval (SOP-PU-002). Customer-facing actions need a lead. Refunds and high-value write-offs (≥ $200) need the store manager. |
| P7 | **Act on evidence, not hope** | Every option cites what it relies on: book inventory, an inbound ASN line, a free window in someone's schedule, an SOP. Anything uncertain is listed under *assumptions* (for example "the case is reachable on the trailer"). |
| P8 | **Don't strand the reporter** | If the reporter's time is used for a search, their later work is checked and moved when needed. If they are pulled off the task, they get a next task. |
| P9 | **Fix the root cause later, not now** | A phantom-inventory or wrong-location problem gets a follow-up task (cycle count, relabel) after peak. It never steals people from the customer promise now. |
| P10 | **Escalate, don't loop** | If the same task is blocked again after a plan was approved, the next plan starts one rung higher on the option ladder. It does not repeat the option that already failed. |

## 3. Facts the planner gathers before proposing anything (`BlockerContext`)

Everything below comes from runtime state and the snapshot. Nothing is invented.

| Fact | Source |
|---|---|
| Blocked task, its bucket/category (pickup, receiving, floor, compliance), zone, duration, `original_due_at`, deferrable flag | `state.tasks` |
| Reporter, reporter's remaining tasks today, shift end, break window | tasks, `roster`, `work_intervals` |
| Reason code, free-text note, lead constraints chosen in the Replan dialog | blocker plus replan request |
| `now` (logical clock) and **slack = original_due_at − now** | `state.logical_now()` |
| For pickups: order number, SKU, qty, product name, price, reservation | `pickups` / OMS line items (snapshot) |
| Book inventory for that SKU by bucket: floor, backroom, staged, nonsellable, reserved, ATP | `store_inventory` (snapshot — **add the bucket columns**) |
| Inbound supply of that SKU: open ASN lines, truck status, dock task, crew, unload window | `rcv_shipment_headers` + **`rcv_shipment_lines` (add to snapshot)** |
| Same-model variants with stock (substitute candidates): same brand, category and price, different colour or size | `product_master` + inventory |
| Who could help: on shift, not on break, not protected dock crew, has the skill at the required proficiency with a valid cert, free window long enough before the deadline | roster, skills, tasks |
| Parent situation (for example the published late-truck plan this pickup was part of) | `situations` |
| Earlier blockers and plans on this task (`tried_options`) | situation data |

Real data in this demo that makes the plans realistic:

- AirPods Pro (#10047): book says floor 2, backroom 1, staged 0, reserved 1. That is exactly the
  kind of phantom count where a floor search fails.
- The **late Regional Electronics truck ASN-2026-11-27-003 carries 4 cases × 6 = 24 AirPods Pro**
  (line 3), plus iPad Air Space Black, Beats Studio Pro Black and Dyson V15. They are destined for
  Z-STOCK-1 and unloaded by Marcus and Tyler.
- iPad Air 256GB comes in Space Black and Sky Blue. Same price, so it is a legitimate substitute
  pair (relevant for SIT-04 on #10042).
- Chloe (PICKUP 3) and Jordan (ELECTRONICS 3) start at 2:00 PM. Megan's break is 2:15–2:45 PM.
  Sarah (store manager) has PICKUP 5. Noah has PICKUP 2, which is below the minimum of 3, so he is
  not eligible.

## 4. Shared building blocks

### 4.1 People finder — `find_helpers(ctx, need)`

`need = {skill, min_proficiency, minutes, earliest, latest, zone, exclude}`

For each employee: on shift for the whole window → not on break in the window → not in the
protected dock crew while the unload runs (RULE-001) → skill ≥ min **and** cert not expired at the
logical date (RULE-005; fix `has_skill` to check expiry) → earliest gap ≥ `minutes` in their task
list that ends ≤ `latest`.

Removing the person from their current activity must not take the floor below 2 (RULE-003).

Score, lowest first:

1. `finish_time` (earlier is better)
2. role penalty (associate 0, shift lead 2, store manager 5; manager excluded when the
   `manager_off_floor` constraint is set)
3. number of their tasks that must move
4. zone distance (same zone 0, adjacent 1, other 2)
5. `employee_id` as a deterministic tie-break

It returns candidates with the reason each was kept or rejected, for the trace and the "why not X"
answers.

### 4.2 Time math

- A pickup pick takes 4 min (policy).
- A floor search takes 3 min and has already been done by the reporter (SOP-PU-002 S01).
- A backroom search takes 5 min. Retrieving a priority case from the dock adds 3 min to the unload.
- Hazard: making the area safe takes 10 min; a spill clean-up takes 15 min.
- All durations live in `config/policies.yaml` under a new `replan:` block. Nothing is hardcoded.
- An option is **on time** if `planned_end ≤ original_due_at`. It is **tight** (RULE-002 warning) if
  it finishes within 20 min of the deadline.

### 4.3 Alternative shape (extends today's shape, backwards compatible)

```jsonc
{
  "alternative_id": "ALT-BACKROOM",
  "kind": "recommended | feasible | infeasible | baseline",
  "title": "Search the backroom, then pick",
  "summary": "Megan checks Z-STOCK-1 (book shows 1 unit) and picks; David's next pickup moves to Chloe.",
  "diffs": [ /* existing diff rows; change ∈ moved_up | reassigned | deferred | created | cancelled */ ],
  "actions": [ /* NEW: non-task actions, see 4.4 */ ],
  "impact": { "on_time": "8/8", "people_moved": 2, "customer_contact": false, "exposure": 0 },
  "assumptions": ["Backroom has not been searched yet (note does not say so)"],
  "rules": [ /* rules checked with pass | warn | fail */ ],
  "sop_refs": ["SOP-PU-002 S02"],
  "requires_role": "shift_lead | store_manager",
  "infeasible_reason": null
}
```

### 4.4 Non-task actions

These are executed on approval. Each one is recorded and audited.

| `type` | Executes as | Approval |
|---|---|---|
| `customer_message` | `outbound_commands` row (channel `sms`, simulated) with the exact text | lead |
| `customer_refund_request` | `outbound_commands` row (`oms_refund_request`, simulated); the order is flagged | **store manager** |
| `substitute_offer` | message to the customer; the pickup becomes *awaiting customer reply* | lead |
| `inventory_adjustment` | `inventory_adjustments` + `store_inventory` update (only `damage`, `correction` after a count) | lead; store manager if value ≥ $200 or the variance > 5 (RULE-009) |
| `equipment_tag_out` | notification to the store manager plus a maintenance task | lead |
| `zone_hold` | marks a zone unavailable until the hazard task completes; tasks in it are paused | automatic for safety |
| `notify` | notification to a named person or role | none |

## 5. Playbooks: what the engine proposes for each reason

Each playbook is an **option ladder**. The engine evaluates every rung, marks the infeasible ones
with a reason, and recommends the best feasible rung by this ranking:

1. Meets `original_due_at`.
2. No customer impact (no substitution, no delay).
3. Fewest people moved.
4. Fewest assumptions.
5. Lowest role needed.

A **baseline** ("If we do nothing") is always included, with its consequence spelled out.

### 5.1 `item_not_found`: "I can't find the item"

What it really means: the floor search (SOP-PU-002 S01, 3 min) failed. The system count is probably
wrong (phantom inventory), the unit is misplaced, or it is in the backroom.

Ladder:

| Rung | Option | Feasible when | What changes |
|---|---|---|---|
| A | **Search the backroom, then pick** | backroom book ≥ qty, the note does not say the backroom was checked, and someone can search (5) plus pick (4) before the deadline | `created` task "Backroom search: {item} for #{order}" (Z-STOCK-1). The pickup is re-timed after it, done by the same person (the reporter if free, otherwise the best helper). The reporter's later pickups are re-checked; any that would break the deadline or go tight are `reassigned` to a helper. |
| B | **Pull it from the inbound truck** | an open ASN line carries the SKU, the truck is checked in (or arrives early enough), and unload + priority scan + pick ≤ deadline | The dock crew stays put (RULE-001), and the unload task gets `+3 min` "priority-scan {item} case". A runner (best PICKUP helper, not crew) gets a `created` task "Collect {item} from Dock {n}" and the re-timed pickup. Assumption: the case is reachable on the trailer. The unit is received before it is sold (stock +1 floor-staged). |
| C | **Offer a same-model substitute** | a same brand/category/price variant has ATP ≥ qty | `substitute_offer` action. The pickup stays scheduled with the new SKU *pending customer reply*. If the customer declines, the order falls through to D. Never swap without consent. |
| D | **Tell the customer now** | always (the fallback when nothing above meets the deadline) | `customer_message` with an honest ready time (for example "after the electronics delivery is put away, around 3:00 PM") or the choice to cancel. The pickup task is re-timed to that time and flagged *at risk*. `customer_refund_request` is offered separately and needs the store manager. |
| — | **If we do nothing** | baseline | The customer arrives to no item. The order fails, the exposure is the line value, and the on-time count drops by one. |

Always attached (all rungs): a **follow-up cycle count** for the SKU in its floor and backroom
zones. It is a deferrable `created` task after peak, given to an ELECTRONICS/INVENTORY-qualified
associate, with **no write-off now**. If the count later shows a variance above 5, RULE-009 routes
it to the store manager.

Recommendation rule:

- A if it is feasible and the backroom has not been ruled out.
- Otherwise B if feasible.
- Otherwise C if a substitute exists, shown as recommended only with the label "needs customer
  agreement".
- Otherwise D.

**Worked example (demo data).** David or Megan reports item_not_found on #10047 (AirPods Pro,
$249.99, due 2:20 PM) at 1:58 PM.

- **A — recommended.** Megan searches Z-STOCK-1 from 2:00 to 2:05 (book shows 1 unit), then picks
  and stages from 2:05 to 2:09. That is 11 min early and before her 2:15 break. Her next pickup would
  end at 2:13, which is tight under RULE-002, so #10048 is `reassigned` to Chloe (on shift from
  2:00, PICKUP 3) for 2:00–2:04. Result: 8/8 on time, 2 people touched.
- **B — feasible.** ASN-003 line 3 carries 24 AirPods. Marcus and Tyler priority-scan the AirPods
  case (unload ends 2:28 instead of 2:25, still within its due time). Chloe collects at 2:05 and
  stages by 2:10. Assumption: the case is accessible on the trailer.
- **C — not shown.** AirPods Pro have no same-price variant in the catalog. (For #10042, iPad Sky
  Blue, C would offer Space Black.)
- **D — feasible fallback.** Text the customer a 3:00 PM ready time, or offer cancellation.
- **Follow-up:** Jordan cycle-counts AirPods in Z-FLOOR-B and Z-STOCK-1 at 4:00 PM.

If the associate blocks the task **again** after A is approved, the new plan starts at B (P10).

### 5.2 `wrong_location`: "The item isn't where the system says"

What it means: the item exists but the location in the system or on the label is wrong. The
associate may have found the empty slot, or knows the item sits somewhere else (staging, returns
rack, another bay).

Ladder:

- **A — Check the usual mis-slot spots.** The staging shelf, the returns/recovery cart (Aisha, the
  returns associate, can check) and the adjacent bay. This is a 3-min `created` "Location check"
  task for the reporter, with the pickup re-timed after it.
- **B to D** are the same as item_not_found B to D.

Follow-up: a "Correct location / relabel {item}" deferrable task after peak, plus a
`notify` to the inventory lead. No inventory adjustment, because the count is not wrong, only the
place.

If the note says the associate *can see it but can't reach it* (high shelf, locked case), the
blocker is reclassified as `equipment` (5.4) with the assumption shown.

### 5.3 `item_damaged`: "The item is damaged"

What it means: the unit exists but cannot be sold. **Never hand a damaged unit to a customer.**

Ladder:

- **A — Pick another unit.** Feasible when the sellable book after removing the damaged unit is
  still ≥ qty. The pickup is re-timed by +3 min (or moved to a helper if the reporter would run
  late). Action: `inventory_adjustment` of type `damage`, −1 sellable and +1 nonsellable, with the
  reason recorded. This needs the **store manager when the unit is ≥ $200** (AirPods qualifies), so
  `requires_role = store_manager`. A `created` task "Move damaged {item} to RTV hold".
- **B to D** — if no other sellable unit exists, use item_not_found B to D (inbound truck,
  substitute, customer).

Baseline: the order fails, or a damaged item is handed over, which is a customer complaint.

### 5.4 `equipment`: "Equipment problem" (scanner, pallet jack, forklift, ladder, POS)

The right answer depends on **which task** is blocked.

| Task type | Ladder |
|---|---|
| **Receiving / unload** (TSK-RCV-003) | **A** Swap to backup equipment: a manual pallet jack from Dock 2. If the backup is powered, it needs a valid FORKLIFT cert for the operator. Unload +N min; check that it still ends before its due time. **B** Add a third receiving-qualified person for hand-unload (James RECEIVING 4, Sarah RECEIVING 5); RULE-003 must still hold on the floor. **C** Keep the unload going slower and **defer the put-away** that depends on it. Always: an `equipment_tag_out` action and a `created` "Equipment check" task for the shift lead. **Never** keep using the faulty equipment (SOP-RCV-004). |
| **Pickup** (scanner or handheld down) | **A** Borrow a device. A 2-min `created` "Swap scanner at checkout" task, then re-time the pickups. **B** If the deadline would be tight, `reassign` the reporter's remaining pickups to a helper with working kit. |
| **Floor / restock** (deferrable) | **A** Defer the task until after the equipment check (still before its own `due_at`, SIT-14). Give the reporter their next task. No customer impact. |
| Can't reach the item (ladder) | **A** A ladder-certified helper retrieves it (2 min), then the pick goes ahead. **B** item_not_found B to D. |

### 5.5 `safety`: "Safety concern" (spill, blocked aisle, falling stock, injury)

Safety is different. **The proposal is generated immediately when the blocker is raised**, with no
need to wait for the lead to click Replan. The situation becomes priority 1 and critical. It still
needs one tap to approve the task moves, but the safety instructions go to the reporter at once,
per SOP.

- **Immediately, on report, before approval:** notify the reporter "Stay with the hazard, keep
  people away, don't clean anything you're not trained for." Notify the leads and the store manager.
  The `zone_hold` on the hazard zone is proposed.
- **A — Make it safe, recommended:**
  - `created` "Guard and cone off {zone}" for the reporter (they are already there).
  - `created` "Clean up / make safe {zone}" (10–15 min) for the best helper who is not dock crew,
    is not on a critical pickup and does not break RULE-003.
  - Tasks in the held zone are paused and re-timed after the clean-up. A pickup that cannot wait
    (its deadline falls before the area is safe) is `reassigned` to a helper who picks from stock
    outside the zone if possible; otherwise it falls to the item_not_found B/D logic.
- **B — Escalate:** if the note mentions *injury, hurt, bleeding, fell* or similar, the plan adds a
  `notify` to the store manager marked "Incident report required". The only task change is the
  reporter being removed from all remaining tasks (which are reassigned). It does not try to be
  clever.
- **Baseline:** never recommended. It is shown as "Not allowed — safety blockers can't be left
  unresolved".

### 5.6 `other`: "Something else"

The engine must not make up a problem it cannot see.

1. **Classify the note** with a keyword map (deterministic, testable). An LLM can only *suggest*;
   the keyword result is what is used.
   - can't find / missing → `item_not_found`
   - broken / cracked → `item_damaged`
   - scanner / jack / forklift / ladder → `equipment`
   - spill / glass / hurt → `safety`
   - sick / unwell / have to leave → `staffing`
   - customer angry / wants manager → `customer_escalation`
   - system / app down → `system_error`

   If a class is found, run that playbook with the assumption "Interpreted from the note: '…'".
2. Playbooks for the extra classes:
   - **`staffing`** (associate has to leave): reassign **all** of the reporter's remaining tasks
     today, each to the best helper. Deferrable work is deferred if nobody fits. Check RULE-003.
     Notify the store manager about shift coverage.
   - **`customer_escalation`**: a `notify` to the shift lead or manager to go to the customer
     (`created` 10-min task for the lead). The reporter's next pickups are re-checked.
   - **`system_error`**: switch to the paper/manual SOP fallback if one exists. Otherwise treat it
     like equipment on the task type.
3. **No class found:** the generic ladder.
   - **A** Give the reporter more time (re-time within slack).
   - **B** Reassign the task to the best helper.
   - **C** Defer, if deferrable.

   The proposal is labelled "Reason unclear — check with {reporter}". The lead can use **Contact**
   (an `information_requests` row) before approving.

### 5.7 Matrix: reason × task type (the default recommendation)

| | Pickup | Receiving | Floor/restock | Compliance |
|---|---|---|---|---|
| item_not_found | Backroom → truck → substitute → customer | Report a shortage on the ASN line (`notify`) and keep unloading | Defer the restock; follow-up count | n/a → generic |
| wrong_location | Mis-slot check → as item_not_found | n/a → generic | Relabel follow-up; continue other bays | n/a → generic |
| item_damaged | Another unit (+ damage adj.) → as item_not_found | Record damaged on the ASN line; keep unloading | Pull the unit; continue | n/a |
| equipment | Swap device / reassign | Backup equipment / add a person / defer put-away | Defer | Defer if deferrable, else reassign |
| safety | Make safe; reassign if the deadline can't wait | Stop the unload; make safe; then resume (RULE-001 re-checked) | Make safe; defer | Make safe |
| other | Classify → playbook, else generic | same | same | same |

## 6. Edge cases the engine must handle

1. **Not enough time left** (slack < the fastest option): every on-time option is infeasible with
   the reason "needs X min, only Y min left". D (customer) is recommended.
2. **Nobody qualified is free:** try the shift lead, then the store manager (unless
   `manager_off_floor`). If there is still nobody, recommend D and say so.
3. **The reporter is about to go on break or end their shift:** treat their window as ending there.
   The engine never schedules into a break; if a move would, it shows it as a RULE-004 warning.
4. **The same task is blocked again:** read `tried_options` and start one rung higher (P10).
   Mention the earlier attempt in the summary.
5. **Two blockers at once:** each has its own situation. Approving one bumps `plan_revision`, which
   makes the other proposal stale. The existing approve logic already rebuilds a stale proposal;
   reuse it.
6. **The blocked task is part of a published plan** (for example a late-truck pickup): link
   `data.parent_situation_id`. The parent's on-time count shows "7/8 — 1 blocked" until the blocker
   plan is approved, and the parent's timeline shows the blocker.
7. **A blocker on a deferred task:** respect the task's own `due_at` (SIT-14). If the deferral plus
   the blocker pushes it past due, raise it in the summary.
8. **The lead picked constraints in the Replan dialog:**
   - `no_defer_floor`: never defer floor tasks.
   - `manager_off_floor`: exclude Sarah.
   - `min_moves`: choose the option with the fewest people moved even if it is later, as long as it
     is still on time.
   - Add the new reason-specific constraints `backroom_checked` and `customer_unreachable`. The
     first skips rung A; the second skips C and D, which leaves only on-time options or the
     manager-escalation option.
9. **The lead resolves the blocker manually** ("found it") while a proposal is pending: the
   proposal is marked superseded (`reason: blocker resolved`), the task is unblocked, and the
   situation closes.
10. **High-value item** (≥ $200): any option with an inventory adjustment or refund has
    `requires_role = store_manager`. The approve route returns 403 `ROLE_REQUIRED` for a shift lead.

## 7. Lifecycle

```
blocker:   open → acknowledged → in_progress (plan approved) → resolved (task completed / lead resolved)
                                ↘ escalated (RULE-006: not acknowledged in 15 min → store manager notified)
situation: analysing → proposed (proposal built) → monitoring (approved) → resolved (task completed)
           (safety: analysing → proposed immediately, priority 1)
task:      blocked → not_started/in_progress (re-timed by the approved plan) → completed
```

- **Replan** builds the proposal at once, using `create_proposal` with the dialog's constraints and
  note. It sets the blocker to `acknowledged`, the situation to `proposed`, emits `proposal_ready`,
  and the response includes `proposal_id`.
- **Approve** applies the diffs and actions, unblocks the task, sets the blocker to `in_progress`,
  notifies the reporter ("Plan changed for your blocker: …") and everyone moved, writes a
  publication, and emits `plan_published`.
- When the blocked task completes, the blocker becomes `resolved` and the situation `resolved`.

## 8. Backend implementation

### 8.1 New package `backend/app/runtime/replan/`

| File | Responsibility |
|---|---|
| `__init__.py` | `build_blocker_alternatives(state, situation, constraints, note) -> (alts, trace)` |
| `context.py` | `BlockerContext` dataclass plus `load_context(state, situation)` (section 3) |
| `people.py` | `find_helpers`, busy intervals, break windows, RULE-001/003/005 checks (section 4.1) |
| `timing.py` | durations from `policies.yaml: replan:`, on-time/tight checks |
| `classify.py` | keyword classifier for `other` notes (section 5.6) |
| `playbooks/item.py` | item_not_found, wrong_location, item_damaged (shared ladder B–D) |
| `playbooks/equipment.py` | by task type (section 5.4) |
| `playbooks/safety.py` | section 5.5, including the immediate actions |
| `playbooks/staffing.py`, `playbooks/generic.py` | sections 5.6.2 and 5.6.3 |
| `rank.py` | ranking and recommendation (section 5 intro), baseline builder |
| `validate.py` | generic validation of lead modifications for blocker proposals (skill+cert, on shift, break, crew, deadline, double booking) |
| `apply.py` | executes `created` tasks and `actions`, updates the blocker/task/situation, records `tried_options` |

Keep each playbook a pure function: `(ctx) -> list[Alternative]`. No state mutation, so it is
unit-testable.

### 8.2 Hooks into existing code

- `engine.create_proposal`: if `situation.type == "task_blocker"`, call
  `replan.build_blocker_alternatives`, freeze the alternatives onto the proposal (like today's frozen
  path) and store `constraints`, `note` and `trace`. The inbound path is unchanged.
- `engine.validate` and `apply_approval`: dispatch on situation type. For blockers, use
  `replan.validate` and `replan.apply`. Keep a single approve route.
- `views.proposal_view`: use the frozen alternatives for blocker proposals. Render `actions`,
  `assumptions`, `requires_role` and `sop_refs`. `rules_checked` comes from the alternative.
- `views.situation_view`: `type_label` per reason ("Item not found — #10047"). `next_step` is
  `acknowledge_blocker` when analysing, `review_proposal` when proposed and `monitor` when
  monitoring.
- `router` `POST /blockers/{id}/replan`: validate the constraints against a reason-aware list, call
  `create_proposal`, return `{proposal_id}`, and emit events. Keep it idempotent with the existing
  `Idempotency-Key` handling.
- `router` `POST /tasks/{id}/blockers`: for `safety`, call `create_proposal` right away (section
  5.5) and send the reporter instructions.
- `router` approve: enforce `requires_role`.
- `engine.has_skill`: add an `at` parameter and reject expired certifications. Update all callers.
- RULE-006 auto-escalation: on each clock tick, open blockers older than 15 min that are not
  acknowledged become `escalated`, with a store-manager notification.

### 8.3 Data and persistence

- **Snapshot** (`snapshot.py`):
  - add the inventory bucket columns (`floor_sellable, backroom_sellable, staged_sellable,
    nonsellable, active_reserved_sellable`);
  - add `rcv_shipment_lines` (shipment, sku via product, units = shipped × multiplier, status,
    zone);
  - add `product_master` brand/category/price/colour/size for substitutes.
  - Update `scripts/export_frontend_snapshot.py` to match.
- **Migration `010_blocker_replanning.sql`:**
  - widen the `task_blockers.blocker_type` CHECK to include `item_damaged` and `wrong_location`;
  - map the UI codes `equipment` → `equipment_down` and `safety` → `safety_hazard` in code (one
    mapping table in `replan/context.py`);
  - `GRANT INSERT ON source_reference_registry TO store_app`, needed for `created` tasks, which use
    `source_type='manual'` and `source_reference_id = <situation_id>`;
  - add `situations.data` keys only. No new columns are needed.
- **Persistence** (`persist.py`, using the same savepoint-per-row pattern):
  - `_write_blocker`: upsert into `task_blockers`;
  - `_write_new_task`: insert into `source_reference_registry` (ON CONFLICT DO NOTHING) and
    `task_board_tasks` with every NOT NULL column filled (bucket from the task kind, `order_hint`,
    `earliest_start_at`, `remaining_duration_minutes = estimated`, `percent_complete = 0`,
    `created_at`/`updated_at`);
  - `_write_outbound_command`;
  - `_write_inventory_adjustment` (respect the CHECK `quantity_after = before + change`).
  - Snapshot load must read open blockers back so they survive a restart.
- **Config:** add a `replan:` block to `config/policies.yaml` (durations, the high-value threshold
  of 200, the tight window reusing RULE-002) and reason-aware constraint options to
  `scenarios.json`.

### 8.4 Events and notifications

- Events: `blocker_raised`, `blocker_acknowledged`, `proposal_ready` (with
  `situation_type=task_blocker`), `plan_published`, `blocker_escalated`, `blocker_resolved`.
- Notifications:
  - reporter on approval, with the exact new instruction (for example "Search Z-STOCK-1 for AirPods
    Pro, then pick #10047 by 2:09 PM");
  - every moved person, with what changed;
  - the store manager for `requires_role=store_manager`, safety and escalation.

### 8.5 LumiX

The situation detail and briefing tools already read situations and proposals. Add the blocker
reason, the recommended option title and `assumptions` to the `situation_detail` tool output so the
assistant can answer "why backroom first?". The answer comes from the trace; there is no new
reasoning in the LLM.

## 9. Frontend (kept minimal)

- `ProposalReviewPage`:
  - render an **Other actions** list from `alt.actions`, with an icon per type;
  - render an **Assumptions** list;
  - show a *Needs store manager* chip when `requires_role` is set and disable Approve for shift
    leads, with a tooltip.
- `ReplanDialog`: constraint options come from the reason (for example `backroom_checked` only for
  item reasons). After success, navigate to `/proposals/{proposal_id}`.
- Blocker queue row: show the situation status (`Plan ready` / `Plan approved`) and a link to the
  proposal.
- Associate task detail: show the latest plan instruction for a blocked task once it is approved.
- **Mock parity:** port the item_not_found and safety playbooks to `mocks/engine.ts` with the same
  ids and texts. The others can return the generic ladder in mock mode. Document this in
  `docs/frontend_plan_alignment.md`.

## 10. Tests (`tests/test_blocker_replan.py` plus unit tests per playbook)

1. item_not_found on #10047 with the backroom book at 1 → the recommended option is the backroom
   search. #10048 is reassigned to Chloe, 8/8 on time, and a follow-up count is created with no
   inventory adjustment.
2. The same with the constraint `backroom_checked` → the recommended option is the inbound-truck
   pull. The dock crew count stays 2 (RULE-001) and the unload end stays ≤ due.
3. item_not_found on #10042 (iPad Sky Blue) with the truck unable to make it → substitute Space
   Black offered, labelled as needing customer agreement.
4. item_not_found with 2 min of slack → only D is feasible and recommended, and the others show the
   "needs X min" reason.
5. item_damaged on AirPods → the option needs the store manager. A shift-lead approve gets 403; a
   manager approve writes `inventory_adjustments` (damage, −1/+1) and the store_inventory update.
6. safety on TSK-RCV-003 → the proposal exists immediately after the report, the unload is paused,
   the baseline is not allowed, and the store manager is notified. A note containing "hurt" adds an
   incident report.
7. equipment on TSK-FLR-010 → deferred within its due time, no customer impact.
8. other with the note "feeling sick, need to go home" → classified as staffing, and all of the
   reporter's remaining tasks are reassigned with RULE-003 holding.
9. other with an unclassifiable note → the generic ladder with the "Reason unclear" label.
10. A repeat blocker after approval → starts at rung B; `tried_options` contains A.
11. Helper selection: someone on break, protected crew, an expired cert (Liam ELECTRONICS) or Noah
    (PICKUP 2) is never chosen.
12. Persistence: a blocker plus a created task survive `flush` and a snapshot reload; the created
    task row passes every CHECK and FK.
13. Two blockers: approving one makes the other stale, and approving the stale one returns a
    refreshed proposal.
14. The lead resolves while a proposal is pending → the proposal is superseded and the situation
    closed.

## 11. Demo script addition

1. Start the late-truck demo and approve the plan.
2. Log in as David or Megan. Open #10047 and tap **I'm blocked → Item not found**, with the note
   "Not on shelf B4 or the end cap".
3. Log in as James. In the blocker queue, choose **Replan** → the proposal opens. Three options
   appear: *backroom search* (recommended), *pull from the inbound truck*, *tell the customer*.
   There is also the baseline, and the assumptions are visible.
4. Approve → David/Megan gets "Search Z-STOCK-1…", Chloe gets #10048, and the timeline updates.
   LumiX "why?" answers from the trace.
5. Optionally, report item_not_found again → the new plan recommends the truck pull (escalation).

## 12. Acceptance criteria

- Every reason in the UI produces a proposal with at least one feasible option or an honest
  customer-facing fallback, plus a baseline.
- No approved plan can break RULE-001, RULE-003 or RULE-005, schedule into a break or after a shift
  end, or move `original_due_at`.
- No inventory, refund or substitution happens without an explicit, role-checked approval.
- Every option has a summary a store manager would say out loud, and lists its evidence, its
  assumptions and its rule results.
- Existing inbound-delay tests stay green. The full `pytest` suite and `npm run typecheck` /
  `npm test` pass.

## 13. Out of scope (for this change)

- Real SMS or OMS integration (outbound commands stay simulated).
- Cross-store transfers.
- An optimisation solver. The ladder plus the people finder is deliberate: it is explainable.
- LLM-chosen plans. The LLM may phrase the summaries but never picks or alters an option.
