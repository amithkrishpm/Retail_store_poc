# Final polish prompt – G10X Store Operations POC

Paste everything below the line into the coding agent. Execute the workstreams in order (WS1 → WS6). After each workstream run the checks listed in "Acceptance" before starting the next. Do not weaken any existing test or eval expectation; fix behaviour instead.

---

## Context (read first)

- Repo: FastAPI backend (`backend/app`), React 18 + Vite + TypeScript strict + Tailwind tokens frontend (`frontend/src`), PostgreSQL. LumiX is the core of the product.
- Demo is tomorrow. One story: **SIT-0002 "Late inbound truck during the pickup peak"** (Black Friday 2026-11-27, event at 1:55 PM America/New_York, scenario `inbound_delay` in `frontend/src/mocks/data/scenarios.json`). The demo walks: calm dashboard → event → situation → proposal review (alternatives, modify, request another solution with constraints) → approve → associate view (David Kim) → task help → blocker → replanning → LumiX Q&A → stale-feed and degraded-LumiX drills → audit.
- Live runtime authority is `RuntimeState` (in memory). The DB (`evidence.*` views via `lumix_reader`) holds history, knowledge, inventory, orders, staff directory. LumiX chat is already fixed: `plan_chat` → `gather` (live + DB tools in `backend/app/lumix/tools`) → `compose` (Bedrock Nova Pro + `_verify` + `_ensure_coverage`). Do not regress it: `python scripts/eval_lumix.py` must stay 22/22, `pytest -q` green, `npx tsc --noEmit` clean.
- Theme: maroon/red, sand, Manrope, existing tokens. No raw hex in components (there is a test). Keep professional, not plain: keep cards, gradients on key headers, status colours, motion that already exists.
- Demo credentials: password `g10x-demo-only`; leads `sarah.mitchell@example.invalid`, `james.rodriguez@example.invalid`; associates `emily.chen@example.invalid`, `david.kim@example.invalid`.
- PowerShell host: no `sed`; avoid `\"` escapes; write script files instead of long one-liners.
- Guiding rule for everything below: **if the presenter cannot explain in one sentence why an element exists for a store manager, remove it.** Hide engineering detail behind a single "Technical details" disclosure rather than deleting audit-relevant data.

---

## WS1 – One LumiX (merge "Ask LumiX" drawer and the chat dock)

### Problem (root cause)
Two assistants with different brains:
- `ChatDock` → `/assistant/chat` → grounded pipeline (live + DB tools, history, anchor). Good.
- `AssistantDrawer` ("Ask LumiX", "Why this plan?") → `/proposals/{id}/explain` and `/situations/{id}/explain` → `backend/app/lumix/service.py` `explain_proposal` / `explain_situation` → SOP-retrieval-only generation, never given the live situation/proposal facts. That produced the bad screenshots: unrelated SOP text (greeting/EAS, 48-hour reservation), made-up counts ("6 of 8 covered"), 24-hour raw times, markdown `**` shown literally, a "message to the shift lead" nobody asked for.

### Required behaviour
1. **One assistant surface** per role.
   - Lead: the floating dock (`ChatDock`) is the only LumiX surface. Delete the lead-side `AssistantDrawer` entry points as separate UIs. The buttons "Ask LumiX" (situation detail) and "Why this plan?" (proposal review) must call `useAssistant.openWith(anchor, autoAsk)` which opens the dock, sets the anchor chip ("About: PRP-xxxx") and sends a canned question ("Why this plan?" / "Explain this situation"). The dock keeps free chat after that, with `anchor` and `history` already wired.
   - Associate: keep the task-scoped "Get help" sheet inside Task detail, but it must call the same backend pipeline with `mode="procedure_help"`, task anchor, and role=associate (see WS4). Remove the global chat dock from the associate shell if it is still mounted there; associates get procedure help, not store-wide analytics.
2. **Remove duplicates in the UI**: no second "Ask" button on the same page, no drawer + dock open at once.
3. Remove or rewire dead code: `AssistantDrawer.tsx` lead usage, unused `useLumixExplain*` hooks (keep only what the associate sheet needs), MSW handlers for removed routes.

### Acceptance
- On `/lead/proposals/:id` there is exactly one LumiX button besides the dock launcher, and it opens the dock with the anchor chip and a structured answer.
- No component imports `AssistantDrawer` in the lead tree. `tsc` clean, no unused exports.

---

## WS2 – Accurate, structured, markdown-free explanations ("Why this plan?")

### Backend
Replace the logic behind `explain_proposal` and `explain_situation` (`backend/app/lumix/service.py` and the two routes in `backend/app/api/v1/router.py`, around the proposal explain and situation explain handlers) with a **deterministic, fact-built explanation**, optionally polished by the LLM for one summary sentence only.

1. Gather facts through the existing tools inside `store.transact`: `get_situations(id)`, `get_proposal(id)` (use the frozen alternatives list), `get_plan_changes`, `get_staff_live`, `get_pickups_live`, `get_shipments_live`, and the RULE data (`config/policies.yaml`). Never read facts from SOP text.
2. Build this exact section order. Each section is a `block` with `kind` in `heading | paragraph | bullets | facts | callout`, not markdown:
   1. **What happened** – situation title, detected time (12-hour store time, e.g. "1:55 PM ET"), cause (truck ASN, vendor, minutes late).
   2. **Why it matters** – count of pickups at risk with promise times and dollar value, who is affected.
   3. **What we recommend** – the recommended option in one sentence, then bullets of concrete changes (who, which task, from → to time).
   4. **Why this plan** – the reasoning tied to rules: e.g. "RULE-001 keeps 2 unloaders on the dock for 30 minutes, so they cannot take pickups"; "RULE-003 keeps at least 2 on the floor"; why the chosen associate/task was picked (availability, skill, load).
   5. **Other options we compared** – for each frozen alternative: one line with its outcome (pickups on time) and its cost, and why it ranked lower; plus **If we do nothing** with the consequence (pickups missed, value at risk).
   6. **What happens when you approve** – what is published and who is notified, what the deadline guard does afterwards.
   7. **Procedure that applies** – at most **2** SOP sections, selected by relevance to the situation type (see WS4 mapping), shown as title + SOP id + section id + one-line purpose. Never print a full step list here.
3. Numbers must come from the proposal object (counts, times, dollars). Add a final `_verify`: every integer, time and id in the output must exist in the facts (reuse `_verify` logic from `lumix/chat.py`). If verification fails, drop that sentence, never ship it.
4. **Sanitise**: central `strip_markdown(text)` removes `*`, `**`, `#`, backticks, leading `- ` bullets and `_` emphasis from every string returned by any LumiX endpoint (chat, briefing, explain, task help). Apply it in `compose`/`answerText` boundary, not just in the UI. Add unit tests with `**bold**`, `* item`, `### Heading`.
5. **Time format**: all user-facing times use store-local 12-hour format ("1:55 PM"). Never print ISO strings or "13:55". One helper (`fmt.fmt_time`) is already in `lumix/tools/fmt.py`; use it everywhere.
6. **LLM-down path**: same output without the polishing sentence, and a one-line note "LumiX assistant is limited right now; the plan and numbers above come directly from the engine."
7. Response schema (extend, keep old fields for compatibility): `{ "blocks": [...], "citations": [...], "degraded": bool, "trace_id": str }`. Update `types.ts`, MSW mock, and the mock LumiX in `frontend/src/mocks` to emit the same blocks.

### Frontend
- Replace the free-text `AnswerView` rendering with a `StructuredAnswer` component in the dock: `heading` (small maroon label), `paragraph`, `bullets` (real list), `facts` (label/value rows), `callout` (sand background, e.g. the "If we do nothing" warning in amber/red). No raw markdown anywhere.
- Remove from manager-facing answers: the status chip ("answered/limited"), the trace-ID copy button, thumbs up/down, evidence chips with internal ids. Keep: citations as a compact "Sources" row (SOP id + section title, rule ids), and a single "Technical details" disclosure containing trace id for support.
- Free-chat answers (`/assistant/chat`) also render through the same component; the existing text answers are split into paragraphs/bullets by line.

### Acceptance
- Hit `/proposals/{id}/explain` for the SIT-0002 proposal: sections in the order above, no `*` or `#`, times in 12-hour format, the alternatives in the answer equal the alternatives on the proposal page, "If we do nothing" matches the baseline option.
- A new test file `tests/test_explain.py` asserts: no markdown characters; all ids/times/numbers in facts; ≤ 2 SOP citations; degraded path works with Bedrock disabled; explanation for each of the 3 constraint variants references the right option.
- Add a case to `scripts/eval_lumix.py` for "Why this plan?" with an anchor (additive, do not change existing expectations).

---

## WS3 – Frontend audit and manager-friendly redesign

### 3A. Navigation: from 20 items to 12 (lead)

Decisions, with the one-sentence reason the presenter will give:

| Item | Decision | Reason |
|---|---|---|
| Dashboard (Command centre) | Keep | Home base; the store right now |
| Situations | Keep; **absorb Needs info, Monitoring, Replanning** as status filter tabs: Open · Waiting for decision · Monitoring · Replanning · Resolved | They were just status filters of the same list; three nav items for one list is confusing |
| Approvals | Keep | The lead's inbox for decisions |
| Executed | Keep, **rename "Published plans"** | Proof that approval changed the store (simulated messages are listed) |
| Blockers | Keep | Associates → lead feedback loop (demo Act 4). Remove the separate "Replanning" nav item |
| Tasks | Keep | Shows the deferred restock with original deadline |
| Staff | Keep | Shows who is protected on the dock |
| Inbound | Keep; add a small "Vendor reliability" line (from `get_vendor_performance`) | Replaces the Insights page |
| Inventory and pickups | Keep, **rename "Pickups and stock"** | Pickup promise times + stock; split into two tabs inside the page |
| Rules | Keep | Hard vs soft rules; answers "why can't it move the crew" |
| Audit trail | Keep | Who approved what; answers accountability questions |
| Playbooks | **Rename "SOP library"** and rebuild (WS4) | The documents LumiX answers from |
| Insights | **Remove** | A page with one button that asks LumiX; the dock does this better |
| Gallery route | **Remove** route and file (`features/gallery`), and its nav/links | Developer component sheet; nobody can justify it |
| Demo console | **Hide** from nav; reachable at `/lead/demo` and via `?presenter=1` or a keyboard shortcut (Ctrl+Shift+D) | Presenter controls; audience should not see Reset buttons |

Update `LeadShell.tsx`, router, route guards, MSW handlers, tests that enumerate routes. Keep deep links working: old `/lead/needs-info`, `/lead/monitoring`, `/lead/replanning` redirect to `/lead/situations?tab=...`.

Associate nav: My tasks, Alerts, Report an issue, Provide info. Judge: **keep** My tasks and Alerts; **merge** Report an issue into Task detail's blocker flow (the standalone "Report an issue" page is a duplicate; if it is for non-task issues, keep and label "Report a store issue"); **remove** "Provide info" unless a lead "needs info" request can actually reach the associate in the demo. If it cannot be triggered, remove the nav item and keep the route hidden.

### 3B. Wording and clutter sweep (every page)

Do a file-by-file pass (`features/**`, `components/**`, `layouts/**`). For each visible string and element, apply the table, and keep a `docs/frontend_audit.md` with columns `Location | Element | Decision | Reason`, so the presenter can read it.

Mandatory changes:
- Remove "(scenario time)", "synthetic feeds", "Snapshot v…", "Plan revision n", "Proposal revision n" from headers. Put revision/snapshot/trace ids inside one collapsed "Technical details" section at the bottom of Proposal review and Situation detail.
- Dashboard subtitle: replace "Published plan revision 1" with "Today's plan · last updated 1:40 PM".
- Dashboard KPI strip: four tiles only, each with a plain label and a one-line hint: "Open situations", "Pickups at risk", "Open blockers", "Data freshness (5 of 5 sources up to date)". Rename "Coverage now" to "On the floor now (working of rostered)" or remove if it duplicates Staff.
- Shift timeline: keep Before/After toggle (the wow moment). Remove the zoom buttons.
- Situation detail: remove the "Solvability" card and `EvidenceGauge` ("checks passed 6/6" has no meaning to a manager). Replace with a single line "Safety checks: all store rules satisfied" (expand to list when clicked). Tabs: keep Overview, Events (rename "Timeline"), Evidence → rename "Data and procedures used", Proposals → rename "Plans history" and label items "Current plan" / "Earlier plan" (not "revision n").
- Remove `MethodChips`/"How this was decided" jargon panels; their useful content is now the "Why this plan" section from WS2.
- Remove the thumbs/trace footer from AnswerView (WS2), any "Beta"/"Preview" labels, lorem or placeholder routes, and any "coming soon" placeholders.
- Empty states: keep, they are good; make sure none mention "engine" without explanation.
- Tooltips: every KPI and badge needs a tooltip in plain language, or remove it.

Do not remove: status chips, severity badges, shift timeline, morning briefing, publication banner, freshness chips (they are the trust story), the stale-feed disabled-approve behaviour.

### 3C. Proposal review redesign (the page a manager must understand in 20 seconds)

Current: 3-column layout (alternatives list | changes | impact) with technical headers. Redesign as one vertical flow, keep the sticky action bar:

1. **Header strip**: situation title, severity badge, time detected, "Plan A of 3 considered".
2. **Decision summary card (top, large type)** in three plain columns, left to right with arrows:
   - **The problem** – "Truck arrives 85 min late. 2 of 8 pickups would miss their promise time ($479.98 at risk)."
   - **What we recommend** – one sentence, who does what.
   - **The result** – "All 8 pickups on time. 1 task moves 30 min later, still before its deadline. 0 rules broken."
3. **Compare your options** – three cards side by side (not a sidebar list): **Recommended**, **Alternative**, **If we do nothing**. Each card has: pickups on time (x of 8), who is affected, what it costs (tasks delayed, overtime, manager time), rules respected (✓ list), and a "Choose this option" radio on recommended/alternative. Recommended is visually primary (maroon border, "Recommended" tag); do-nothing is muted with red consequence text. The selected option drives everything below.
4. **What changes if you approve** – a before → after list per person/task ("David Kim: Restock Electronics 2:00 PM → 2:30 PM"; "Priya: new task Pickup #10047 2:05 PM"), grouped by person. Use the existing diff data. Delete raw ids from this list except small grey task ids.
5. **Why this plan** – the structured LumiX explanation (WS2) rendered inline, collapsed by default except the first two sections; plus the "Why this plan?" button opening the dock.
6. **Sticky action bar**: `Reject` (reason required), `Request another solution` (constraint chips: Do not defer floor tasks / Keep the Store Manager off the floor / Move as few people as possible), `Modify plan`, `Approve plan` (primary). Approve disabled with an explanatory tooltip when a feed is stale. Show a single-line consequence beside Approve: "Approving notifies 3 associates and updates 2 tasks."
7. Technical details disclosure at the bottom.

Acceptance: a person who has never seen the app can read the page top to bottom and answer: what is the problem, what is recommended, what are the alternatives, what happens if nothing is done, what do I click. Add a Playwright/RTL test asserting these labels exist in order; add screenshot at 1440 and 1024 widths. Verify keyboard and contrast tests still pass.

### 3D. Dashboard

Keep the structure: briefing, situation banner, KPI strip, timeline, situations panel, events feed, pending proposal card. Add on the pending proposal card a one-line summary ("Defer Electronics restock and reassign 1 pickup; all 8 pickups on time") so the manager can understand the proposal without opening it. Events feed labels: plain verbs ("Truck check-in", "Plan approved"). Cap feed to 6 rows with "View all".

### Acceptance (WS3)
- `docs/frontend_audit.md` exists and covers every route.
- `npx tsc --noEmit`, `npm test`, `npm run build` green. Route guard and nav tests updated, not deleted.
- Manual: walk every route as lead and as associate; no console errors; no leftover text containing "revision", "snapshot", "synthetic", "scenario time", "Solvability", "Gallery".

---

## WS4 – SOP set, PDFs, embedding, and LumiX retrieval

### 4A. Current state
- Markdown fixtures `source_fixtures/sop_documents/*.md` + `source_fixtures/sop_manifest.json`, parsed by `src/sop_parser.py` into sections (`### S01: Title`), exposed through `evidence.eligible_sop_sections(store, role, as_of)` and the `search_sop` tool. Only five SOPs exist (RCV-001, PU-001, PU-002, PU-003, LP-001).
- There are 10 task buckets: Pickup Orders, Receiving & Putaway, Floor & Replenishment, Returns & Exchanges, Loss Prevention, Compliance & Audits, Maintenance & Facilities, Visual Merchandising, Customer Service, Shift Handover. The demo tasks are: Unload Late Truck, Restock Floor Displays in Electronics, Morning Store Safety Checklist, and pickup tasks.

### 4B. Author the SOPs
Keep the existing format exactly (copy `SOP-PU-001.md` structure: header with id, title, version, owner role, audience roles, effective date, then numbered sections `### S01: ...` with short, imperative steps). Each SOP: purpose, when it applies, roles, 5-9 steps, what to do if blocked, who to escalate to. Write for associates in plain language, steps ≤ 20 words. **Numbers must match `config/policies.yaml`** (RULE-001: 2 unloaders, 30 min; RULE-003: min 2 floor staff; RULE-004 break gap 10 min; RULE-005 certification; RULE-006 blocker auto-escalate 15 min; RULE-007 compliance overdue at 10:00; RULE-010 overtime at 120 min remaining; no-show hold 48 h; pickup task 4 min). Do not invent other thresholds; if a number is needed that is not in config, write it as "per store policy" or add it to the manifest as an explicit parameter.

New SOPs (minimum set, in priority order; the first 8 are required for the demo):
1. `SOP-RCV-002` Unloading a late or priority truck (dock crew protection, check-in, counting, escalation). Pairs with RULE-001.
2. `SOP-FLR-001` Restocking floor displays, including **when a restock may be deferred** and how to resume (the deferrable task in the demo).
3. `SOP-PU-004` Pickup when the item is not found or location is wrong (the demo blocker).
4. `SOP-PU-005` Customer is waiting: late pickup communication script and handoff (what to say, when to escalate).
5. `SOP-LEAD-001` Receiving a changed plan: acknowledge, re-read tasks, what to do if you cannot comply (ties to publish and blocker).
6. `SOP-LEAD-002` Reporting a blocker: reasons, what details to give, expected response time (RULE-006).
7. `SOP-CMP-001` Morning store safety checklist (the compliance task; RULE-007 cutoff 10:00).
8. `SOP-RET-001` Returns and refunds (fills the return-policy gap; align with knowledge-base policy text, same numbers).
9. `SOP-LEAD-003` Call-out coverage and fitting-room/zone coverage.
10. `SOP-CMP-002` Meal and break compliance, stagger rule (RULE-004), overtime pre-approval (RULE-010).
11. `SOP-RCV-003` Receiving discrepancies: shortage, damage, wrong item.
12. `SOP-RCV-004` Dock safety, pallet jack and forklift (RULE-005 certification).
13. `SOP-LP-002` High-value electronics handling and locked-case access.
14. `SOP-CS-001` Black Friday queue and crowd management at the counter.
15. `SOP-HAN-001` Shift handover.
16. `SOP-PU-006` Price match at pickup (align with the price-match policy in the knowledge base).

Add each to `sop_manifest.json` with: `sop_id, title, version, status: approved, audience_roles, process_area (map to bucket), applies_to_situation_types, applies_to_task_types, effective_date, owner`.

### 4C. PDFs
- Generate a PDF per SOP from the markdown with a single script `scripts/build_sop_pdfs.py` (reportlab or weasyprint, whichever is already installed; otherwise add to `requirements.txt`). One template: store header, SOP id/version/effective date/owner, numbered sections, footer "Approved SOP – Store 04". Output to `source_fixtures/sop_pdfs/<SOP_ID>.pdf`. Keep markdown as the source of truth; PDFs are artefacts, deterministic (fixed metadata dates).
- The SOP library page (renamed Playbooks) lists SOPs by process area with title, version, audience, "Open PDF" (serve through `GET /api/v1/sops/{sop_id}/pdf`, auth required, role filtered) and a search box.

### 4D. Ingestion and embeddings
- `scripts/ingest_sops.py`: read each PDF with `pypdf` (fallback: the markdown) → extract text → split by section using the same section parser → upsert into the SOP tables (`sop_documents`, `sop_sections` – check existing migrations 008-009 for the exact names) with a content hash so reruns are idempotent. Add migration `010_sop_embeddings` adding `embedding` (jsonb array of floats, or `vector` only if the `pgvector` extension is already installed; probe with `select * from pg_extension`) and `embedding_model`.
- Embedding model: probe Bedrock `amazon.titan-embed-text-v2:0` through the existing LiteLLM/Bedrock path. If it works, store embeddings; at query time embed the question and do cosine similarity in Python (corpus < 300 sections). **If embeddings are not available, ship hybrid keyword + BM25 ranking and say so in the final summary; do not fake it.**
- Retrieval (`search_sop` and the associate help flow): hybrid score = 0.6 × cosine + 0.4 × keyword, then **filter** by: role audience, `process_area` of the task bucket (when anchored on a task), situation type (when anchored on a situation), `status=approved`. Return top 3 sections with a minimum score; below the threshold return "no matching procedure". This fixes the screenshot problem where unrelated SOP sections appeared.
- Citation shape: `{ sop_id, title, section_id, section_title, version }`. The answer must quote or paraphrase the section steps in order, and never add steps that are not in the SOP.

### 4E. Anchor mapping (used by WS2 and task help)

| Anchor | SOPs surfaced |
|---|---|
| Situation type `inbound_delay` | SOP-RCV-002, SOP-PU-005 |
| Task bucket Pickup Orders | SOP-PU-001..006 |
| Task "Restock Floor Displays…" | SOP-FLR-001 |
| Task "Unload Late Truck…" | SOP-RCV-002, SOP-RCV-004 |
| Task "Morning Store Safety Checklist" | SOP-CMP-001 |
| Blocker reason `item_not_found` | SOP-PU-004 |
| Blocker reason `safety` / `equipment` | SOP-RCV-004, SOP-LEAD-002 |

### 4F. Associate task help
Task detail "Get help": preloaded with the task anchor, three starter questions per bucket ("How do I do this?", "What if I can't find the item?", "Who do I tell?"). The answer is a numbered step list from the cited SOP with the SOP id and section; if the question is outside SOPs it says so and offers "Report a blocker".

### Acceptance (WS4)
- `python scripts/build_sop_pdfs.py && python scripts/ingest_sops.py` runs clean twice (idempotent).
- Table of SOPs in the library matches the manifest; PDFs open and are readable.
- New offline tests: manifest ↔ markdown ↔ PDF consistency; every threshold number in SOPs appears in `policies.yaml`; retrieval returns SOP-PU-004 for "item not found at pickup", SOP-FLR-001 for "can I postpone the restock", SOP-RCV-002 for "late truck", SOP-RET-001 for "customer wants to return without a receipt", and nothing for "what's the weather".
- Eval: add 6 SOP cases to `scripts/eval_lumix.py` (additive).

---

## WS5 – Backend hardening that the demo depends on

1. **Replanning loop**: verify blocker → "Send to replanning" → new proposal (previous one `superseded`) → approve works end-to-end for the `item_not_found` blocker on a pickup. Write `tests/test_demo_flow.py` that scripts the whole story over HTTP in-process: reset → replay calm → inject → proposal exists with 3 options → request another solution with each constraint → modify attempting RULE-001 violation (expect 4xx with rule id) → approve → associate sees updated tasks and alert → blocker → replan → approve → audit contains each step.
2. **Stale feed**: approve returns a clear 409/422 with the stale feed label while stale, and succeeds after restore.
3. **Degraded LumiX**: explain and chat respond deterministically in < 2 s with `degraded=true`.
4. **Warm-up**: add an optional `/api/v1/assistant/warmup` (or reuse `/ready`) called once at login so the first on-stage LumiX call is fast.
5. **Reset determinism**: after `reset_demo` the DB and runtime match the calm state, DB clock synced (`persist.persist_clock`), and `GET /ready` returns ok.
6. Latency budget: explain < 1.5 s, chat < 6 s p95, proposal page < 500 ms. Log timings in `log_interaction`.

---

## WS6 – Verification and hand-off

Run, in order, and paste the real outputs in the final summary:
1. `pytest -q`
2. `python scripts/eval_lumix.py` (all cases pass, including new ones)
3. `python scripts/smoke_all_endpoints.py --inject`
4. `cd frontend && npx tsc --noEmit && npm test && npm run build`
5. Start backend on 8010 and Vite against it; use the browser to walk `docs/demo_script.md` end to end and capture screenshots of: calm dashboard, situation, proposal review (1440 px), explanation in the dock, Modify block, approved dashboard After view, associate task + help, blockers, SOP library, audit.
6. Update `docs/demo_script.md` where behaviour differs, remove all **[VERIFY]** markers that you confirmed, and list any that remain.

Final summary must state: what changed per workstream, what was removed and why (link to `docs/frontend_audit.md`), what is still limited (for instance embeddings if Titan is unavailable), the restart command (`.\scripts\run_backend.ps1 -Port 8010`) and a reminder to close test servers on ports 8020-8022.

### Non-goals (do not do)
- No new situation types, no new auth, no schema changes beyond SOP embeddings.
- No visual re-theming; reuse tokens.
- Do not delete audit/history data, tests, or eval cases.
