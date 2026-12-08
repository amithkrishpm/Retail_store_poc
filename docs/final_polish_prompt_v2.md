# Final polish prompt v2 – "Looks real, nothing excess, nothing missing"

Paste everything below the line into the coding agent. It supersedes the WS3 parts of `docs/final_polish_prompt.md` where they conflict. Do the workstreams in order (A → H). After each, run its acceptance checks. Never weaken an existing test or eval expectation; update tests that enumerate removed routes/labels instead.

---

## 0. Ground rules

- The product is a **real-looking store operations tool for the Store Manager (SM) and associates**. Nothing the audience can see may say or imply "demo", "synthetic", "confidential", "scenario", "mock", "POC", "simulated", "Phase", "later phase", "coming soon", or expose revision/snapshot/trace jargon.
- **Only what the one demo story uses stays.** Story: Black Friday, late Electronics truck → 2 of 8 pickups at risk → LumiX explains → SM compares options, tries a rule-breaking edit, requests another solution, approves → associate (David Kim) sees the change, asks LumiX for help, reports a blocker → SM replans and approves → SM asks LumiX free questions → SM sees a stale-data guard.
- Hidden presenter tools (reset, replay, inject, stale-feed and degraded-LumiX drills) stay, but are not reachable from any navigation and use no "demo" wording in the URL.
- Stack: FastAPI (`backend/app`), React 18 + Vite + TS strict + Tailwind tokens (`frontend/src`), Postgres. Demo password for seeded accounts: `g10x-demo-only`. PowerShell host: no `sed`, avoid `\"`, chain with `;` not `&&`.
- Keep the theme (maroon/red, sand, Manrope), cards, status colours and the motion that already exists. Not plain, not cluttered.

---

## A. Root-cause fixes first (these can break the live demo)

### A1. "5 feeds stale" appears by itself and disables Approve
**Evidence:** screenshots show the clock paused at 2:07 PM with "5 feeds stale".
**Root cause:** `freshness_view` (`backend/app/runtime/views.py`) marks a feed stale when `logical_now − last_observed_at > 10 min`. Heartbeats are only refreshed when the presenter presses Replay/Clock (`set_clock` in `router.py`). With the clock running, ten minutes after the last replay every feed is stale, so the stale banner shows and Approve is disabled.
**Fix:**
1. In normal operation the feeds must *observe continuously*: whenever the logical clock advances (tick, `GET /clock`, any read that computes freshness) set each heartbeat's `last_observed_at = logical_now`, **except** the feed named in `state.stale_feed` (the failure drill), whose `last_observed_at` is frozen at the moment the drill started.
2. Persist heartbeats consistently (`persist.persist_clock` already syncs the DB clock).
3. Add `tests/test_freshness.py`: advance the clock 60 minutes → `all_fresh` is true; start the stale drill on `oms_shopify` → only that feed is stale and approve returns the 409/422 "needs fresh Order system data"; clear the drill → fresh again.
4. The audience-facing "All feeds fresh" chip stays; the "5 stale" amber chip must never appear except during the drill.

### A2. Associate LumiX says it cannot find an answer
**Reproduced.** Findings from running `task_help` for real tasks:
- `TSK-FLR-010` (restock) and `TSK-CMP-001` (safety checklist) have `sop_version_id = None`, so the local fallback in `lumix/service.py::task_help` has no candidate sections → `"No approved guidance found. Your lead has been notified."`. Only the pickup and receiving tasks are linked.
- When the real LumiX engine answers, `runner.ask` hands it **all 89 eligible sections** (`sections or _snapshot_sections` prefers the unfiltered list), so the staging question returned steps from the safety checklist, ID check, etc., and the text contains `**bold**` markdown.
- A real-engine call takes ~12–15 s. `AssistantDrawer.tsx` (`TaskHelpPanel`) aborts after **8 s** (`TIMEOUT_MS`) and shows a timeout answer; the call also runs inside `store.transact`, holding the global lock for the whole LLM call, which freezes the rest of the app.
- Local fallback needs lexical overlap after stop-word removal, so natural questions ("what do I do first?") match nothing.

**Fix (design):**
1. **Task → SOP mapping** (new `config/task_sop_map.yaml`, loaded once): by `task_id`, `bucket_id`, and title regex, each listing primary and secondary SOP ids. Required entries: pickups (`BKT-PICKUP`) → `SOP-PU-001`, `SOP-PU-004`, `SOP-PU-005`, `SOP-PU-002`; `TSK-RCV-003` → `SOP-RCV-002`, `SOP-RCV-001`, `SOP-RCV-004`; `TSK-FLR-010` → `SOP-FLR-001`; `TSK-CMP-001` → `SOP-CMP-001`; blocker reasons: `item_not_found` → `SOP-PU-004`, `SOP-PU-002`; `safety`/`equipment` → `SOP-RCV-004`, `SOP-LEAD-002`. Unknown tasks fall back to the process area. Also set `sop_id/sop_version_id` on the seeded tasks in `generate_data.py`/ingest so the DB agrees.
2. **New task-help pipeline** (replace `lumix_service.task_help` body; keep the route):
   - plan (no lock): classify intent with rules → `how_to`, `missing_item`, `can_i_defer`, `who_to_tell`, `what_next`, `other`.
   - gather (inside `store.transact`, milliseconds): candidate sections only from the mapped SOPs, ranked by intent keywords, then tokens; max 2 sections.
   - compose (no lock): deterministic answer = the matching section steps in order as a numbered list, each step is a sentence from the SOP, with citation `{sop_id, version, section_id, section_title}`. LLM polish is optional and must be verified (reuse `_verify` rules) and time-boxed to 6 s; if it fails the deterministic answer ships.
   - If the question is genuinely outside the mapped SOPs say: "That is not covered in the procedures for this task. Report a blocker and your store manager will respond." and show the blocker button. Never "Your lead has been notified" unless a notification was really created.
3. Call `strip_markdown`/`sanitize_blocks` on the output.
4. Frontend: raise the timeout to 20 s with a visible "Looking up the procedure…" state; add 3 starter chips by task bucket (e.g. pickups: "What do I do if I can't find the item?", "How do I stage this order?", "Who do I tell?"); show steps as a numbered list and the cited SOP as a link that opens the SOP section.
5. Tests (`tests/test_task_help.py`): for each of the four demo tasks, ≥ 3 natural questions return `status=answered`, the expected SOP id, and no `*`. Add 4 eval cases in `scripts/eval_lumix.py` (additive).

### A3. Clock label and jargon
- Replace "Scenario 14:07 ET PAUSED/LIVE" with **"Store time 2:07 PM"** (12-hour, store timezone). No PAUSED/LIVE chip for managers. Presenter console may show the clock mode.
- All times in the whole UI use 12-hour format (timeline axis, "15:12 left" → "15 min left", cards, events).

---

## B. Roles: Store Manager and Associate only

Judgement: the SM and shift lead have the same power in the app, so a second manager login only adds a decision the presenter must explain.
1. Remove the shift-lead account from `demo_accounts` and from the login page. Keep the roster employee record (James Rodriguez) as ordinary staff so assignments and history stay intact. Do **not** change emails or ids in the DB (risky before the demo); simply never show raw account emails in the UI.
2. Display the manager role as **"Store Manager"** everywhere (header, menu, audit/activity text, Staff tab). Sarah Mitchell is the only manager login; Emily Chen / David Kim are the associate logins.
3. Replace "shift lead" with "store manager" in user-facing text: the 21 SOP markdown files, `sop_registry.json` applicable roles (keep the DB role key `shift_lead` internally for permissions, but map labels), LumiX prompts/answers (`explain.py`, `chat.py`, `task help`), error messages (`router.py` line ~78 "Only a Shift Lead or Store Manager can do this" → "Only the store manager can do this."). Regenerate manifest and PDFs (`scripts/refresh_sop_manifest.py`, `scripts/build_sop_pdfs.py`, `scripts/ingest_sops.py`). Keep `tests/test_sop_corpus.py` green.
4. Backend `_require_lead` keeps accepting both internal roles; no migration.

---

## C. Remove every "demo / synthetic / confidential" signal

Remove or rewrite (list is from a grep; re-grep case-insensitively for `demo|synthetic|confidential|scenario|simulated|mock|poc|later phase|coming soon|gallery`, excluding `mocks/`, tests and the hidden presenter page):
- `DemoBar` ("Demo mode · Synthetic data") in `LeadShell`, `AssociateShell`; delete the component.
- `ConfidentialFooter` and the "Synthetic demo" chip; remove the footer entirely (real tools don't print "Confidential" under every page).
- `ScenarioClockChip` → "Store time" (A3).
- Dashboard KPI hint "5 synthetic feeds" → removed with the tile (see D).
- Executed/Published copy "Outbound messages are simulated in this demo." → removed.
- `LoginPage`: remove the "Demo accounts" expander and any demo text. Keep a **presenter quick-fill** that only renders when the URL contains `?quick=1` (so the presenter can pick Sarah or David in one click without exposing the list to the audience).
- `ApiModeBar` (MSW/old-backend banners) must render only when `import.meta.env.DEV` is true and something is actually wrong; never in a production build.
- Backend strings that the UI shows: event and notification texts, seeded titles ("Demo…"), `policy`/`audit` details. Grep `backend/` and `src/seed_*.py`, `src/generate_data.py` for user-visible "demo"/"synthetic"/"simulated" and reword neutrally ("Notified David Kim", not "Simulated SMS to…").
- Presenter console URL: `/lead/demo` → **`/lead/console`** (no nav link; reachable by URL or Ctrl+Shift+K). Page title "Presenter controls" is fine because only the presenter sees it. Remove the old route; update `docs/demo_script.md`.
- Page `<title>`, favicon alt, meta text: "G10X Store Operations". Remove Gallery code (`features/gallery`) entirely, including any references in tests.
- Keep `DEMO_MODE` as a backend flag guarding Reset/Replay endpoints, but stop sending/using `demo_mode` for any UI chrome.

---

## D. Manager navigation, page by page (final judgement)

Final sidebar (SM): **Dashboard · Situations · Blockers · Tasks · Staff · Inbound · Pickups · SOP library**. (8 items, down from 14.)

| Item | Decision | Reason the presenter can give |
|---|---|---|
| Dashboard | **Keep, simplify** (below) | Home: what's wrong now and what needs a decision |
| Situations | **Keep, reduce filters to an Open / Closed toggle** | The problem list and entry to the plan |
| Approvals | **Remove** (redirect `/lead/approvals` → `/lead/situations`) | Third door to the same proposal; the Situations row, the dashboard card and the badge on Situations already lead there |
| Published plans (Executed) | **Remove** (redirect to dashboard) | It is empty until Approve (it fills with the actions taken after approval: task moves, notifications). That information moves to the proposal page "Published" card and the situation Timeline, which is where the manager looks anyway |
| Blockers | **Keep** | Associate → manager feedback loop (demo Act 4) |
| Tasks | **Keep** | Shows the deferred restock with its original deadline unchanged |
| Staff | **Keep** | Shows who is protected on the dock / who called out |
| Inbound | **Keep** | The late truck is the cause of the story |
| Inventory and pickups | **Keep as "Pickups"**, drop the stock table | Pickups are the customer commitments at risk. Stock questions are answered by LumiX from the database |
| Rules | **Remove the tab** | A policy table with 10 rules, most unused in the story, is something the presenter would have to defend. The rules that matter appear *inside* the proposal as "Rules checked" (see F) with a one-line meaning |
| Audit trail | **Remove the tab** (keep the append-only log in backend) | Never visited in the story. Accountability is shown by "Approved by Sarah Mitchell at 2:41 PM" on the proposal and a "Latest activity" list on the dashboard |
| Insights | Already removed | |
| SOP library | **Keep** | The documents LumiX answers from; Open PDF |
| Presenter console | Hidden | |
| Top-bar "Ask LumiX" button | **Remove** | Duplicate of the floating LumiX button |
| Notification bell (manager) | **Remove for the manager** (keep on associate "Alerts") | Manager sees blockers and approvals via badges and the dashboard |
| User menu | Keep (Sign out) | |

Update `LeadShell.tsx`, `App.tsx` routes (add redirects for removed routes), nav/route tests, `frontend/src/mocks/handlers.ts` if they reference removed pages. Delete dead files (`NeedsInfoQueue`, `MonitoringQueue`, `ReplanningQueue`, `InsightsPage`, `RulesPage`, `AuditPage`, `ExecutedQueue`, `ApprovalsQueue`) once nothing imports them.

### D1. Dashboard (final layout)
1. Title **"Store overview"**; subtitle "Updated 2:07 PM".
2. **Morning briefing** card (LumiX showcase). Keep, structured, no markdown.
3. **Situation banner / calm card** (single place that says "something needs attention" or "Store is on plan").
4. **Pending decision card** (the proposal summary + "Review plan" button): one sentence, e.g. "Defer Electronics restock and reassign 1 pickup — all 8 pickups on time."
5. **Two KPI tiles only**: "Customer pickups on track — 8 of 8" and "Team on the floor — 14 of 14". Remove the tiles *Open situations* (duplicates Situations), *Open blockers* (nav badge), *Source freshness* (the top-bar chip already shows it), and the empty grid cell.
6. **Shift plan timeline** — keep, because Before/After is the visual payoff of approval. Remove the 1h/2h/4h zoom and the "View as list" link; fixed 2-hour window; keep the Before/After toggle only when a proposal exists; 12-hour axis; legend limited to Planned, At risk, Changed, Protected.
7. **Latest activity** (rename of "Live events"): 6 most recent events with plain verbs ("Truck checked in 1:55 PM", "Plan ready", "Plan approved by Sarah Mitchell"). It replaces the Audit tab for the audience. Remove the "Live" jargon.
8. Remove the right-hand "Situations" panel (duplicate of the tab).

### D2. Situations page
- Remove the severity chips, type chips, status-group chips and the search box. Replace with a two-button toggle **Open / Closed**. Rows: severity bar, title, "detected 1:55 PM", status chip, deadline countdown, **Review plan** button when a proposal is waiting.
- Detail page: keep the stepper, summary, "Timeline" / "Data and procedures" / "Plan history" tabs only if each has content; drop "Plan history" when there is one plan; "Dismiss…" button removed (not in the story).

### D3. Pickups, Tasks, Staff, Inbound
- One table each, no secondary controls that aren't used. Remove filters/search where the table has < 15 rows. Times in 12-hour. Remove the "Ask LumiX about this task" button on Tasks (the floating LumiX is the only entry).

---

## E. Associate experience: desktop-proportional, same shell as the manager

- Replace `AssociateShell` (520 px column, bottom tab bar, hand-held layout) with the same two-pane shell as the manager (sidebar + top bar + content, max width 1480). Sidebar items: **My tasks**, **Alerts**. Remove **Report** and **Provide info** from nav and delete `ReportIssuePage` and `ProvideInfoPage` + routes (the blocker is reported from the task).
- `MyTasksPage`: table/cards in a responsive grid (2 columns on desktop), task title, window, due time, status chip. The task with a plan change shows a "Changed by store manager" note and an Acknowledge button.
- `TaskDetailPage`: two columns — left: task details, checklist, change note; right: **LumiX help** panel (always visible, starter chips, answer area) and **Report a blocker** (inline form, 2 steps collapsed into one: reason + optional note). No bottom sheets.
- Keep the layout fluid so it still works on a phone later (mobile can be a follow-up); do not delete responsive classes that already exist.
- Header shows "David Kim · Associate" and Store time; no demo bar.

---

## F. Proposal review (the page the manager must understand in 20 seconds)

Implement exactly as specified in `docs/final_polish_prompt.md` §3C, plus:
- Add **"Rules checked"**: only the rules the runtime actually evaluates in this plan (verify in `engine.py`/`solvability_checks`; display at most those). Each row: ✓/✗, name, one plain sentence, and a pill **"Must always hold"** or **"Preferred"**.
  - Classification (explain this in the tooltip and to the audience): *Must always hold* = rules marked `hard_constraint: true` in `config/policies.yaml` (RULE-001 Protect Unloading Crew, RULE-003 Minimum Floor Coverage, RULE-005 Skill Coverage). These protect safety, legal compliance or customer service and the plan generator treats them as constraints, so no option and no manual edit may break them. *Preferred* = `hard_constraint: false` rules (pickup deadline guard, break stagger, escalations, overtime warning…). The planner optimises for them and the manager may override them.
  - Do not expose rule ids that never influence a plan.
- Replace the top-bar duplicate and the separate "Why this plan?" button with the single LumiX entry (already done) but keep one contextual "Why this plan?" button here.
- After **Approve**, the same page shows a **Published** card: "Approved by Sarah Mitchell at 2:41 PM · 3 associates notified · 2 tasks changed" with the change list, and a button back to the dashboard. This replaces the Published plans tab.
- Remove: snapshot/plan/proposal revision numbers, EvidenceGauge, MethodChips/"How this was decided", "Technical details" only where a support trace id is needed.
- Modify attempt that breaks a "Must always hold" rule: inline message "Not allowed: this would leave only 1 person on the dock (RULE-001: keep 2 for 30 minutes)." with a "Choose another option" button.

---

## G. LumiX final behaviour (manager and associate)

1. Single entry: floating dock only (manager). Associate: task help panel on the task page (A2). No other LumiX buttons.
2. Manager dock: starter chips relevant to the story; answers use structured blocks (headings, bullets, callouts), 12-hour times, no markdown characters, no thumbs, no trace id outside a "Technical details" disclosure.
3. "Why this plan?" path stays deterministic (`lumix/explain.py`); add a unit test that it never contains the words "shift lead" after Workstream B.
4. First-call warm-up: `GET /api/v1/assistant/warmup` (cheap, loads the model client and runs a 1-token probe in a background thread). Call it once after login from the frontend.
5. Latency budgets: task help ≤ 3 s deterministic path; chat ≤ 6 s p95; explain ≤ 1.5 s.

---

## H. Presenter console (hidden)

Route `/lead/console`. Controls: Reset, Replay to calm (1:40 PM), Replay to event (1:55 PM), Inject, Pause/Run clock, Stale feed drill, Degrade LumiX. Remove: custom "replay until HH:MM" form, "Presenter checklist", "Open associate view" links, and any text mentioning "synthetic" (the page is for the presenter only but keep wording neutral). Reset must also re-ingest SOPs (already via baseline) and re-sync the clock/heartbeats (A1).

---

## I. Documentation to update after the work

- `docs/demo_script.md`: new URL for the console, no Approvals/Published plans/Rules/Audit tabs, replace Act 3 "Published plans/Audit" with the Published card and Latest activity, replace Act 6 "Rules tab" with "Rules checked" on the proposal, replace "shift lead" with "store manager", associate on a desktop-width window, new login steps (Sarah and David only; use `/login?quick=1`).
- `docs/frontend_audit.md`: table `Location | Element | Kept/Removed | One-sentence reason` for every route and every control (this is the presenter's cheat sheet).
- A short "How to use each tab in the story" table (copy into the script).

---

## J. Verification (paste real outputs in the final summary)

1. `pytest -q` (all green; new: `test_freshness.py`, `test_task_help.py`, updated SOP tests).
2. `python scripts/eval_lumix.py` (22 existing + new cases pass; no expectation changed).
3. `python scripts/smoke_all_endpoints.py --inject`.
4. `cd frontend; npm run typecheck; npm test; npm run build`.
5. Grep the built bundle (`frontend/dist`) and `frontend/src` (excluding `mocks`, tests, presenter page) case-insensitively for: `demo`, `synthetic`, `confidential`, `scenario`, `simulated`, `mock`, `shift lead`, `gallery` → zero hits in user-visible strings.
6. Browser walkthrough (use the browser tool) of the whole story at 1440 px as Sarah and as David: Reset → calm → event → situation → proposal → Why this plan → Modify (blocked) → Request another solution → Approve → Published card → dashboard After view → David: task, Get help (four questions), Report blocker → Sarah: Blockers → Send to replanning → new proposal → Approve → LumiX Q&A → stale drill → clear. Leave the clock running for 20 minutes and confirm feeds stay fresh (A1). Capture screenshots.
7. Final summary must list: what was removed and why, what remains and how to use it, any rule/feature you could not verify, and the restart commands (`.\scripts\run_backend.ps1 -Port 8010`, `npm run dev`).

### Non-goals
- No new situation types, no new auth, no DB schema changes beyond optional SOP/task mapping columns, no mobile layout, no embeddings, no restyling.
