# G10X Store Operations POC — Capabilities, Components, and Workflows

**Document purpose:** Standalone reference for what this proof-of-concept **actually implements today** (not a product roadmap). Use it to judge whether new retail use cases fit the existing architecture or need extra development.

**POC scope:** One store — **Riverside Mall, Store 04** — on a **simulated Black Friday** (`2026-11-27`). Data is **seeded** into PostgreSQL; live operations run in an **in-memory runtime** layered on that snapshot. There is **no** production integration to real Shopify, Oracle WMS, or POS feeds.

---

## 1. What this POC demonstrates

| Capability | Description |
|------------|-------------|
| **Operational situation detection** | System detects store problems (late truck, staff call-out, associate-reported blocker) and opens a **situation** with severity and narrative. |
| **Decision proposals** | For each open situation, the engine builds **alternatives** (including “do nothing”), simulates outcomes (e.g. pickups on time), recommends one option, and waits for **human approval**. Nothing changes on the floor until a lead approves and publishes. |
| **Staff-aware replanning** | Reassignments and deferrals use **roster, shifts, breaks, skills, existing tasks, and hard rules** (e.g. protected dock crew). Candidate selection is **algorithmic** from live task-board + roster data (`backend/app/runtime/staffing.py`). |
| **Associate execution** | Associates see tasks, report **blockers**, complete work, get **notifications** and plan-change banners, and can ask **LumiX** for task help grounded in live plan data. |
| **LumiX assistant** | Chat and briefing **query tools** over (a) **live runtime state** and (b) **PostgreSQL evidence views** (history, inventory, KPIs, SOPs, policies). Optional AWS Bedrock LLM rewrites answers; if unavailable, **tool-grounded fallback** still answers. |
| **Auditability** | Approvals, task moves, and some assistant interactions are logged (in-memory audit queue + DB tables where persisted). |
| **Demo presenter mode** | Reset DB, replay demo clock, inject scripted scenarios, simulate stale feeds and degraded LumiX. |

**Human-in-the-loop invariant:** Proposals are **recommendations**. Publishing updates tasks, assignments, notifications, and timeline — only after lead action (with validation against rules).

---

## 2. Technology stack

| Layer | Technology |
|-------|------------|
| **Frontend** | React 18, TypeScript (strict), Vite, React Router, TanStack Query, Zustand, Tailwind (design tokens), Framer Motion |
| **Backend** | Python 3.12, FastAPI, Uvicorn |
| **Database** | PostgreSQL (schemas: operational baseline + `store_app` runtime tables + `evidence` read views for LumiX) |
| **Assistant** | LumiX: rule/LLM **planner** → **tools** → optional **Bedrock** compose; verification against tool facts |
| **Realtime** | Server-Sent Events (`GET /api/v1/stream`): `proposal_ready`, `plan_published`, `situation_updated`, `blocker_raised`, `clock`, `reset`, etc. |
| **Auth** | Session cookies, CSRF on mutations, demo password from `GET /api/v1/auth/config` |

**Run modes:** Production demo uses **live API** (`VITE_API_MOCK=false`) proxying to backend. An **MSW mock mode** exists for offline UI dev; it is not the reference demo path.

---

## 3. Architecture (logical)

```mermaid
flowchart TB
  subgraph ui [React UI]
    Lead[Lead app: dashboard, situations, proposals, queues]
    Assoc[Associate app: tasks, alerts]
    LumiX[Chat dock + morning briefing]
    Pres[Presenter console]
  end

  subgraph api [FastAPI /api/v1]
    RT[Runtime store singleton]
    Eng[Decision engine]
    Lx[LumiX chat + explain]
  end

  subgraph mem [In-memory runtime state]
    Tasks[Tasks + assignments]
    Sit[Situations + proposals + blockers]
    Pub[Publications + notifications]
    Clock[Demo logical clock]
  end

  subgraph pg [PostgreSQL]
    Base[Baseline: roster, inventory, OMS, tasks seed, SOPs]
    App[Runtime persistence: tasks, assignments, situations, proposals, audit]
    Ev[evidence.* views for LumiX reader]
  end

  ui --> api
  api --> RT
  RT --> mem
  Eng --> RT
  Lx --> RT
  Lx --> Ev
  RT -->|load snapshot| Base
  RT -->|write-through on approve / tasks| App
```

**Critical behavior:**

- On backend start, runtime loads a **snapshot** from PostgreSQL (tasks, roster, inventory, shipments, etc.).
- **Situations, proposals, publications, blockers** created during the session live **in memory** and are **written through** to DB tables — but **are not fully rehydrated** into a fresh memory image on every request; **backend restart** loses in-session situation state unless you rely on DB reload patterns. **Demo practice: use “Reset demo” after restart.**
- **Demo clock** (`demo_clock`) drives “store time”; many evidence views join `evidence.v_clock` for “today” and “completed hours.”

---

## 4. User roles and applications

| Role (`app_users.app_role`) | UI shell | Typical demo users |
|----------------------------|----------|-------------------|
| **lead** | `/lead/*` — full store oversight | James Rodriguez (`james.rodriguez@example.invalid`) — roster role `shift_lead`, shown in UI as “Store Manager” |
| **lead** (store_manager roster) | Same shell; some alternatives require `store_manager` roster role to approve | Sarah Mitchell |
| **associate** | `/associate/*` — my tasks only | David Kim, Emily Chen, Tyler Brooks, … |
| **demo admin** (`is_demo_admin`) | Presenter console `/lead/console` (also Ctrl+Shift+D when signed in as demo admin) | Demo admin flag on lead users |

**Associate cannot:** approve proposals, acknowledge blockers on behalf of the store, or override plans via chat (refused patterns in task help).

---

## 5. Lead UI — pages and what they do

| Route | Name in nav | Capability |
|-------|-------------|------------|
| `/lead/dashboard` | Dashboard | Metrics summary, **LumiX morning briefing** card, **shift plan timeline** (current / before-after preview when reviewing a proposal), situation highlights |
| `/lead/situations` | Situations | Prioritized list of open situations; navigate to detail |
| `/lead/situations/:id` | Situation detail | Facts, deadlines, link to current proposal, lifecycle, explain via LumiX |
| `/lead/proposals/:id` | Proposal review | Compare alternatives, modify assignees on editable diffs, validate rules, approve / reject / request new options with constraints, explain plan |
| `/lead/blockers` | Blockers | Queue of associate-reported blockers; acknowledge, **replan** (builds proposal), or resolve |
| `/lead/tasks` | Tasks | All store tasks (lead view) |
| `/lead/staff` | Staff | On shift / called out, skills, booked vs available minutes |
| `/lead/inbound` | Inbound | Shipments (expected vs actual arrival, dock) |
| `/lead/inventory` | Pickups | Tab **Pickups**: BOPIS orders, promise time, exposure, at-risk flag. Tab **Inventory**: SKU on hand / reserved / ATP |
| `/lead/playbooks` | SOP library | Read-only SOP list, section text, PDF links |
| `/lead/console` | Presenter (hidden) | Reset demo, replay clock, inject scenarios, failure drills |

**Not wired in main navigation (code exists, route redirects elsewhere):** `/lead/audit`, `/lead/rules`, `/lead/insights` — APIs exist; use chat or direct API for audit/rules; Insights page component exists but route redirects to dashboard.

**Global on lead shell:** LumiX **chat dock** (bottom), freshness indicator, store time, SSE toasts for new proposals/blockers.

---

## 6. Associate UI

| Route | Capability |
|-------|------------|
| `/associate/tasks` | Open tasks assigned to the signed-in user, sorted by plan |
| `/associate/tasks/:id` | Task detail, **complete**, **report blocker** (reason + note), **task help** / LumiX |
| `/associate/notifications` | Plan changes, general alerts |

**Plan change flow:** After lead publishes, associate sees toast + banner; can **ack** plan revision on tasks.

---

## 7. Core domain concepts

### 7.1 Situation

A **situation** is a detected store problem requiring lead attention.

**Implemented situation types:**

| `type` | How it is created | Proposal engine |
|--------|-------------------|-----------------|
| `inbound_delay` | Presenter **replay/inject** scenario `inbound_delay` (late truck checks in) | `engine.analyse` + `staffing.generate_alternatives` |
| `staff_callout` | Presenter **Start this story** on scenario `staff_callout` | `callout.build_callout_alternatives` → same staffing allocator |
| `task_blocker` | Associate **POST** blocker on a task | `replan.build_blocker_alternatives` (SKU/backroom/truck/substitute/customer ladder) |

**Common statuses used:** `proposed`, `monitoring` (after publish), `resolved`, `dismissed`, `rejected`, `analysing` (blocker before replan).

### 7.2 Proposal

- Linked 1:n to situation versions (`proposal_revision`, may **supersede** prior).
- **Frozen** snapshot at creation: `alternatives[]`, `recommended` id, `solvability`, assumptions.
- Lead actions: **validate** modifications, **approve** (publishes), **reject**, **request-alternative** (new proposal with optional **constraints**).

**Constraint codes (from `scenarios.json`):**

- `no_defer_floor`, `manager_off_floor`, `min_moves` — alter ranking or feasibility of alternatives (by situation type).

### 7.3 Alternative

Each alternative includes: `alternative_id`, `kind` (`recommended` | `feasible` | `baseline` | `infeasible`), human name/summary, `diffs[]` (per-task change), simulated `on_time` `{ met, total }` for pickup bucket, `reason_codes[]`, optional `requires_role`.

**Inbound delay alternatives (typical):** `ALT-REASSIGN`, `ALT-DEFER` (when applicable), `ALT-MANAGER`, `ALT-BASELINE`.

**Blocker alternatives (typical):** `ALT-BACKROOM`, `ALT-TRUCK`, `ALT-SUBSTITUTE`, `ALT-CUSTOMER`, `ALT-REASSIGN`, `ALT-EQUIP`, `ALT-DEFER`, `ALT-SAFETY`, `ALT-BASELINE`.

### 7.4 Publication

On approve: increment `plan_revision`, append to `publications[]`, update tasks/assignments, set `change_note` on tasks, notify assignees, situation → `monitoring`, persist tasks and situation/proposal rows.

### 7.5 Rules

Hard constraints enforced at validate/approve (examples):

- **RULE-001:** Dock / unloading crew cannot be reassigned to pickups when protected.
- **RULE-005:** Pickup skill / certification required.
- Roster / on-shift checks on modifications.

Rules are loaded from snapshot; proposal UI shows rules checked (subset flagged for display).

### 7.6 Source freshness

Five labeled feeds (order system, receiving, task board, roster, inventory). Presenter can mark a feed **stale**; **approve is blocked** while required feeds are stale.

---

## 8. Decision engine components (backend)

| Module | Responsibility |
|--------|----------------|
| `backend/app/runtime/engine.py` | Situation analysis (pickup vs task overlap), dock anchor on late arrival, proposal lifecycle, approve execution, validate mods, `detect()` router |
| `backend/app/runtime/staffing.py` | Free-window calendar, eligibility (shift, break, skill, protected crew), place at-risk pickups, rank alternatives, simulate on-time counts |
| `backend/app/runtime/callout.py` | Call-out scenario detect + proposal packaging |
| `backend/app/runtime/replan.py` | Blocker analysis, inventory-aware option ladder, spillover pickup reassigns |
| `backend/app/runtime/views.py` | API-facing DTOs: situations, proposals, dashboard, timeline, staff, pickups, blockers |
| `backend/app/runtime/persist.py` | Write-through: tasks, assignments, audit, notifications, clock |
| `backend/app/runtime/persist_situations.py` | Situations + decision_proposals rows |
| `backend/app/runtime/store.py` | Global `RuntimeState`, `transact()`, SSE emit |

**At-risk pickups (inbound_delay):** A pickup is at risk if, for some assignee, the pickup window **overlaps** another non-pickup task (often dock unload after late arrival).

**On-time metric:** For proposals, `met` count is **simulated** from planned end times vs pickup due times after applying diffs — not a hardcoded constant in the allocator path.

---

## 9. LumiX assistant

### 9.1 Surfaces

| Surface | Endpoint | Behavior |
|---------|----------|----------|
| **Chat dock** | `POST /api/v1/assistant/chat` | Planner picks tools from question + optional anchor (situation / proposal / task); gathers facts; composes answer |
| **Morning briefing** | `GET /api/v1/assistant/briefing` | Fixed tool bundle → headline + numbered steps + dashboard tiles |
| **Explain proposal** | `POST /api/v1/proposals/:id/explain` | Structured blocks from live facts |
| **Explain situation** | `POST /api/v1/situations/:id/explain` | Same pattern |
| **Task help** | `POST /api/v1/tasks/:id/help` | Associates: live plan Q&A; else SOP-oriented help |

### 9.2 Tool kinds (summary)

- **Live tools** (`backend/app/lumix/tools/live.py`): situations, proposals, plan changes, inbound, pickups, task board, staff, blockers, my work, activity.
- **DB tools** (`backend/app/lumix/tools/db_tools.py`): roster, staff detail, certifications, orders, inventory search, shipment contents, vendor reliability, KPIs/sales, knowledge policies, SOP search, past situations, decision history, task history, calendar, handover, contacts, loss prevention (see `catalog.py` for full list).

**Planner:** Rule-based regex routing + optional LLM planner (`backend/app/lumix/planner.py`). Briefing uses a fixed plan.

**Grounding:** Chat verifies answers against tool facts; can fall back to scored fact lines if model output is unsupported.

**Degraded mode:** Presenter can set `lumix_degraded`; UI indicates limited assistant; facts still from tools.

---

## 10. Implemented demo scenarios (presenter)

Configured in `frontend/src/mocks/data/scenarios.json` (also used by backend `load_scenarios()`):

| `scenario_id` | Trigger | Notes |
|---------------|---------|-------|
| `inbound_delay` | Truck event at `event_at` | Auto on **Replay to event** only (not on calm replay) |
| `staff_callout` | `employee_id` called out at `event_at` | **Manual inject** via “More stories” — not auto on clock replay |

**Presenter actions** (`POST /api/v1/demo/{action}`):

| Action | Effect |
|--------|--------|
| `reset` | Truncate + reseed DB, reset runtime flags, SSE `reset` |
| `replay` | Set clock to `until`, run `detect()` for scenarios **without** `kind` field when time ≥ `event_at` |
| `inject` | Set clock if needed, `detect(scenario)` once |
| `clock` | Pause/run logical clock |
| `lumix` | Toggle degraded flag |
| `stale` | Mark feed stale or restore all |

---

## 11. End-to-end workflows (implemented)

### WF-A — Late inbound truck (golden path)

1. Reset → replay to **calm** (~1:40 PM store time).
2. Replay to **event** (~1:55 PM): shipment arrives late; dock task window moves; engine detects overlap on Tyler’s pickups **#10047–#10048**.
3. Situation `inbound_delay` + proposal auto-created (`proposed`).
4. Lead reviews alternatives → may **modify** assignees → **approve**.
5. Publications update tasks; timeline shows amber “changed” bars; associates notified.
6. LumiX can answer who picks which orders from live tasks.

### WF-B — Staff call-out

1. Reset → calm (do not replay truck event).
2. Inject `staff_callout`: Emily marked **called_out**; six pickups need new owner.
3. Proposal recommends free qualified associate(s); lead approves.
4. Pickup assignees update on task board.

### WF-C — Associate blocker → replan

1. Associate on blocked task: **Report blocker** (`item_not_found`, `equipment`, `safety`, etc.).
2. Task → `blocked`; situation `task_blocker` → `analysing`; lead notified.
3. **Safety** blockers get immediate proposal; others wait until lead **Replan** on blocker queue (optional constraints + note).
4. Engine builds blocker-specific alternatives using inventory/backroom/inbound/substitute data.
5. Lead approves like WF-A; blocker can resolve when task completes or lead resolves.

### WF-D — Associate day

1. Sign in → my tasks → complete / blocker / help.
2. After plan publish: notification + plan-change ack.
3. Task help routes “why did my plan change” questions to LumiX live tools.

---

## 12. Data model (what exists in Postgres)

**Baseline (reseeded on demo reset):**

- Store profile, zones, employees, roster shifts, skills, tasks seed, shipments, OMS orders/lines, `store_inventory`, reservations, rules, SOP documents/sections, heartbeats, users.
- **Knowledge store** (migration 008): daily KPIs, hourly sales, targets, vendor history, knowledge docs, past situations seed, etc.

**Runtime (mutated during session):**

- `demo_clock`, `task_board_tasks` (+ status/times), `task_assignments`, situations, `decision_proposals`, audit, notifications, lumix interaction log (when used), blocker-related state primarily in memory with selective persistence.

**Evidence views (`evidence.*`):** Read-only joins for LumiX (`lumix_reader` role) — clock-bounded inventory, KPIs, staff, orders, etc.

**Important distinctions:**

| Question | Pickups tab | Inventory tab |
|----------|-------------|---------------|
| Customer orders due / exposure | Yes | No |
| At risk (staffing) | Yes | No |
| SKU ATP / reserved | Via order lines in detail | Yes — `sellable_on_hand`, `active_reserved_sellable`, `available_to_promise` |

Pickup **at risk** is **not** ATP=0; it is **scheduling conflict** unless a separate blocker story applies.

**Sales today (briefing):** Sum of **completed** hours from `store_sales_hourly` for demo calendar day vs `store_kpi_targets` peak promo target — seeded; does not update when you approve a plan.

---

## 13. HTTP API surface (grouped)

**Auth:** `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me`, `/api/v1/auth/config`

**Operations:** `/clock`, `/freshness`, `/dashboard/summary`, `/timeline`, `/events/feed`, `/stream` (SSE)

**Situations & decisions:** `/situations`, `/situations/:id`, `/situations/:id/events`, `/situations/:id/{explain|dismiss|reopen}`, `/proposals`, `/proposals/:id`, `/proposals/:id/{validate|approve|reject|request-alternative|explain}`

**Work:** `/tasks`, `/tasks/:id`, `/tasks/:id/{complete|ack|help|blockers}`, `/tasks/plan-change`, `/blockers`, `/blockers/:id/{ack|replan|resolve}`

**Reference:** `/staff`, `/shipments`, `/pickups`, `/inventory`, `/rules`, `/rules/executions`, `/audit`, `/executed`, `/sop`, `/sops/:id/pdf`, `/notifications`

**Assistant:** `/assistant/chat`, `/assistant/briefing`, `/assistant/warmup`, `/assistant/feedback`

**Demo:** `/demo/state`, `/demo/{reset|replay|inject|clock|lumix|stale}`

---

## 14. What is explicitly NOT in this POC

Use this list when scoping new use cases:

- **Multi-store** or enterprise rollup UI.
- **Live ingestion** from real OMS/WMS/POS APIs (events are simulated via seed + presenter clock).
- **Automatic execution** without lead approval (no autonomous publishing).
- **Full 15-scenario catalog** as automated detectors — only **inbound_delay**, **staff_callout**, and **task_blocker** situation pipelines are implemented end-to-end (catalog in `docs/scenario_catalog.md` is a **design reference**, mostly SIT-01/04 aligned with demo).
- **Customer-facing** pickup apps or SMS.
- **Payroll / HR** system write-back (call-out updates roster status in runtime snapshot only).
- **Full POS / cash management** workflows (data may exist in knowledge DB for Q&A only).
- **Mobile native** apps (responsive web only).
- **Insights / Audit dedicated pages** in nav (APIs partially exist; routes redirect).
- **Guaranteed LLM quality** — Bedrock optional; billing/AWS issues → grounded fallback text.
- **Restart-safe situation replay** — in-memory situation state expects demo reset discipline.

---

## 15. Extension patterns (for new use cases)

To add a **fourth automated story**, typically touch:

| Layer | What to add |
|-------|-------------|
| **Scenario config** | New entry in `scenarios.json` with `scenario_id`, `event_at`, `trigger` payload, optional `kind` |
| **Detection** | Branch in `engine.detect()` or dedicated `detect_*()` — mutate snapshot (shipments, roster, tasks) and append situation |
| **Analysis + alternatives** | New module or extend `staffing` / `replan` — produce `diffs` + `on_time` simulation |
| **Proposal freeze** | Hook in `create_proposal()` for new `situation.type` |
| **Views** | `situation_view` presentation card, `constraint_options_by_situation`, type_label |
| **LumiX** | Optional: planner rules, live tool fields, SOP map in `explain.py` |
| **UI** | Presenter inject button if `kind` set; situation card registry if new `card_type` |
| **Tests** | Pytest with static snapshot; e2e script optional |

**Reuse without new engine code:** Any question answerable from existing entities may only need **LumiX planner rules** or **DB seed** changes.

**Reuse with engine code:** Conflicts that need **who is free when**, skill match, deferral, or rule checks should extend **`staffing.py`** or **`replan.py`** rather than hardcoding names.

---

## 16. Golden demo entities (for traceability)

- **8 BOPIS orders:** `#10041`–`#10048`, due **2:20 PM** store time, 4-minute pick tasks.
- **Late truck:** ASN `ASN-2026-11-27-003`, dock crew **Marcus + Tyler**; Tyler also assigned **#10047–#10048**.
- **Call-out story:** Emily **EMP-04-005**, six pickups **#10041–#10046**.
- **Blocker demo (manual):** Emily picks **#10042** blue iPad SKU `APL-IPAD-AIR-256-BLU` — substitution / backroom / truck options in replan ladder.
- **Called out (roster):** Sofia Martinez (seeded; shown on Staff).

---

## 17. Related repo documents

- `docs/demo_walkthrough.md` — presenter steps (short).
- `docs/scenario_catalog.md` — 15 situational **design** briefs (not all implemented).
- `docs/blocker_replanning_plan.md` — blocker engine design alignment.

---

*Generated to reflect the codebase as of the Store Operations POC build. When in doubt, prefer implemented API routes and tests over planning markdown.*