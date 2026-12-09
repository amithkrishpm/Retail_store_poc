# Guided flow for Use Case 1: implementation plan

Source: "Store Intelligence Demo Meeting Needs Decoded and Classified" (8 Dec 2026), requirements A1 to A17.
Scope: Use Case 1 (late truck, plus the other situation types that share the same screens). Use Case 2 is a later prompt, but this plan leaves slots for it (A15, B3).
Rule for the whole change: additive only. No change to the decision engine, approval flow, associate app or blocker flow. G10X tokens only.

## 1. What the meeting asked for, in one sentence

The store manager should find the problem on the dashboard, click through to see exactly what it is and why it matters, then move to the recommendation, edit it, publish it, and finally check it was done. Every element on the way is a link to the next sensible place.

Target journey (one rail, always visible):

| Step | Screen | Today | Change |
|---|---|---|---|
| 1 See | Dashboard | Tiles show data, the red banner jumps straight to the plan | Issue is visible in the tiles; one clear entry point |
| 2 Understand | Situation page | Facts and tabs, LumiX only on request | New diagnosis brief, LumiX narration built in |
| 3 Decide | Proposal review | Exists | Placed after step 2, reasons stay, back link to diagnosis |
| 4 Adjust | Modify plan | Exists | Keep as is |
| 5 Publish | Approve, reject | Exists | Keep; confirmation leads to step 6 |
| 6 Track | Dashboard glance | Missing | Tracking view: tasks, who, done or pending |

## 2. What I found in the code

- `DashboardPage.tsx`: `SituationBanner` navigates straight to `/lead/proposals/:id`, skipping any diagnosis. This is the single biggest gap (A3, A4).
- `MorningBriefing.tsx`: tiles already link (`pickups`, `inbound`, `team`), but they go to generic list pages, `sales` has no link, and the tile never says it is an issue or which one. The tile text comes from the backend (`chat.py` `_briefing_card`), e.g. "85 min late".
- `DashboardSummary` (`commitments.at_risk`, `coverage`, `open_by_severity`) is fetched for nav badges but never shown on the dashboard.
- `ShiftTimeline` bars, deadline markers and lane labels are not clickable. "Latest activity" rows are plain text. Briefing headline is plain text.
- `SituationDetailPage.tsx` has a lifecycle stepper, tabs and a Next step card. It is the natural home for diagnosis and tracking. The card registry (`situation-cards.tsx`, keyed by `presentation.card_type`) is the existing reusable pattern (A15).
- `ProposalReviewPage.tsx`: the approved state shows "Back to overview" and "Situations" only; there is no tracking step (A9).
- `InboundPage`, `InventoryPage` (pickups), `StaffPage`, `TasksPage`: rows open a sheet or nothing. None link to the situation or plan they belong to. Entities on a situation (`presentation.entities`) render as non-clickable chips.
- Durations are shown in minutes in many places (`fmtCountdown`, inbound "+85 min", briefing, LumiX text).
- Status colours: tones `risk, warn, ok, info, neutral` exist; "pending" and "complete" are not clearly distinct everywhere.
- Pickups page connection loss (A16): not reproduced yet. Plan includes a diagnosis task.

## 3. Design (stays inside G10X)

Principles: one primary action per screen, the next click always highlighted, nothing new in colour or type outside `tokens.ts`.

### 3.1 JourneyRail (new, reusable component)
A slim stepper `See · Understand · Decide · Adjust · Publish · Track`, using the same chip styling as the lifecycle stepper on the situation page. Driven only by the situation's status, so it works for any situation type (A15). Done = green with check, current = maroon outline, upcoming = muted. Each done step is a link back. Shown on the situation page, proposal page and approval confirmation; compact version in the dashboard issue card.

### 3.2 Dashboard: the issue lives in the metrics (A1, A2, A10, A13)
1. **Metric tiles become status tiles.** The four briefing tiles get a traffic-light bar (already present), a status word (`Needs you`, `Handled`, `On plan`, `Done`), and a chevron. The tile that carries the problem is raised: "Inbound truck · 1 h 25 min late · 2 pickups at risk" in red with a small "Start here" chip. Only one tile at a time gets "Start here" (the highest-impact open situation), so the manager is led, not shown a menu.
2. **Click on that tile goes to the Understand step** (`/lead/situations/:id`), not to a list page. Tiles with no issue go to their list page as today. `sales` opens LumiX with a prefilled question ("How are sales against target?") because the POC has no sales page.
3. **Add a "Commitments" row** from `DashboardSummary` (customer pickups at risk, coverage now vs required, decisions waiting, blockers open). Each is a clickable tile to its page: Pickups (filtered to at risk), Staff, Situations (filter Decision), Blockers.
4. **Replace the red banner CTA** target with the diagnosis page and rename the button "See what is wrong". Keep the banner look (gradient, countdown). Plan target moves one step later.
5. **Timeline**: bars open a task sheet (title, who, planned, original deadline, why changed), lane headers go to the Staff page for that person, the deadline marker goes to the pickup list, and an amber "moved" bar links to its plan. Keyboard accessible (buttons, focus ring, aria labels).
6. **Latest activity** rows link to their situation (event carries `situation_id`).
7. **Briefing headline** links to the open situation (`open_situation_id` already in the payload).
8. After resolution the calm card says "Resolved at 2:05 PM — view what was done" and links to the tracking view.

### 3.3 Understand step: diagnosis brief (A3, A4, A5, A11)
Top of `SituationDetailPage`, above the existing tabs (tabs stay for events, evidence, plan history). For `inbound_delay` it answers, in this order:
1. **What is wrong** (one sentence headline).
2. **Which truck**: shipment card with carrier, dock, expected vs arrived, how late as "1 h 25 min", units, plus the other shipments today marked "on time" so the late one is evident.
3. **What is affected**: "2 of 8 pickups at risk", each pickup a clickable row (customer, due time, items, exposure) with a red/green coverage bar (existing `CapacityAtRiskCard`).
4. **Why it conflicts**: small before-picture of the dock crew and who is pulled in, from the existing timeline view (`current` mode, only the involved lanes).
5. **Why it needs you now**: countdown to the pickup deadline.
6. **LumiX narration inside the page**: the existing explain call runs automatically and renders in a panel titled "LumiX read-out", with 2 or 3 contextual chips ("Which shipment is late?", "Who else is free?"). Not dependent on the user asking (A4).
7. **One button**: "See recommended plan" (existing `next_step`), which goes to the proposal.

The content is server-driven: a new optional `presentation.diagnosis` block (sections with label, value, tone, entity links) filled by `views.situation_view` from data it already computes. A `diagnosis` card registry mirrors `SITUATION_CARD_REGISTRY` with a generic fallback, so call-outs and blockers get a sensible brief today and Use Case 2 only adds a new card type.

### 3.4 Decide, adjust, publish (A6, A7, A8)
No logic change. Add JourneyRail, a "Back to diagnosis" link, and in the approved panel the primary button "Track this" (to tracking). Existing "Back to overview" stays as secondary.

### 3.5 Track step (A9)
When status is approved, executing or monitoring, the situation page shows a **Tracking** panel instead of the diagnosis: tasks changed by the plan with assignee, acknowledged yes or no, and status as traffic-light chips (pending = amber, in progress = blue, done = green, blocked = red), a progress bar ("1 of 2 done"), the After timeline, and pickup coverage updating live over the SSE stream. When the last task completes, the situation resolves (existing behaviour) and the panel shows "All done". Needs a small `tracking` block in `situation_view`; nothing new in the engine.

### 3.6 Time and colour (A12, A13)
- New `fmtDuration(minutes)` in `lib/format.ts` ("1 h 25 min", "45 min", "2 h"). Applied to Inbound page, diagnosis, countdowns where a minute count is shown, staff booked time.
- Backend equivalent helper for `_briefing_card` and the LumiX explain/answer text so chat and tiles match the screens. Existing tests that assert "85 min" strings get updated with the change.
- One status-light map in `lib/status.ts` (risk = needs action, warn = pending, info = in progress, ok = complete, neutral = not started) and a small legend under the timeline. Uses existing token classes only.

### 3.7 Everything is a link (the "no dead ends" rule)
New `lib/links.ts`: `linkFor(kind, id)` returning a route, used everywhere an entity is rendered. Pages read an optional query param and open the matching sheet, so deep links work.

| Place | Element | Goes to |
|---|---|---|
| Dashboard | each tile, headline, banner, timeline bar/lane/deadline, activity row, calm card | see 3.2 |
| Situations list | row, status chip, badge in nav | diagnosis (or proposal when Decision and user chooses) |
| Situation page | entity chips (truck, pickups, people), stepper steps, Plan history | Inbound, Pickups, Staff pages with the row open |
| Proposal | each changed task row, person name, pickup | task sheet, Staff row, Pickups row |
| Inbound | row | sheet with shipment detail, "View situation" when linked |
| Pickups | row sheet | adds "View situation" and "View plan" |
| Staff | row | sheet: today's tasks, shift, "Ask LumiX", link to tasks |
| Tasks | row sheet | adds link to the situation or plan that changed it |
| Blockers queue | item | blocker situation, then its recovery plan |
| Topbar | notifications, stale-data pill, plan banner | situation, Inbound, plan |
| Associate app | notification, plan-change banner, alerts | task, plan change |
| Toasts (proposal ready) | "Review" | diagnosis |

## 4. Files affected

Frontend (new): `components/domain/journey-rail.tsx`, `components/domain/diagnosis-cards.tsx`, `components/domain/tracking-panel.tsx`, `components/domain/status-tile.tsx`, `lib/links.ts`.
Frontend (edited): `DashboardPage.tsx`, `MorningBriefing.tsx`, `timeline.tsx`, `SituationDetailPage.tsx`, `ProposalReviewPage.tsx`, `situation-cards.tsx`, `features/ops/pages.tsx`, `features/queues/pages.tsx`, `SituationListPage.tsx`, `topbar.tsx`, `associate/pages.tsx`, `lib/format.ts`, `lib/status.ts`, `lib/api/types.ts`.
Backend (additive): `runtime/views.py` (`diagnosis`, `tracking` blocks), `lumix/chat.py` (tile `target` and duration text), `lumix/tools/fmt.py` (duration helper), `lumix/explain.py` (duration text).
Mocks: `mocks/views.ts` and snapshot so the mock mode shows the same screens.
Docs and scripts: `docs/demo_walkthrough.md`, e2e scripts that click the old banner path (`walkthrough.mjs`, `e2e_1_lead`, `e2e_2_modify_approve`, `e2e_6_callout`).

## 5. Phases

1. **Foundations** (small): `fmtDuration`, status-light map, `links.ts`, JourneyRail, backend duration helper. Unit tests.
2. **Dashboard** : status tiles, commitments row, banner target, clickable timeline and activity.
3. **Diagnosis**: backend `diagnosis` block, card registry, LumiX read-out panel, button into proposal.
4. **Proposal and Track**: rail and back link, approved panel CTA, tracking panel and backend `tracking` block.
5. **Link sweep**: Inbound, Pickups, Staff, Tasks, Blockers, Situations, topbar, associate app, toasts.
6. **Pickups connection loss (A16)**: reproduce, find the cause (request failure, stream reconnect, slow `/pickups`), add retry and a reconnect state.
7. **Verify**: tests, browser walkthrough of the full journey for both stories, screenshots, update demo doc.

## 6. Guardrails against regressions

- Existing tests stay green: tokens (no raw hex), literals (no scenario names or IDs in UI source, so the diagnosis is data-driven, never hard-coded to the truck), registry fallback, contrast.
- New tests: JourneyRail state per status, `fmtDuration`, `linkFor`, diagnosis fallback card, every dashboard tile has a working target (a test that walks the tiles and asserts a route), tracking panel progress.
- API changes are additive optional fields; old clients and mock mode keep working.
- Approve, modify, reject, alternative, 409 refresh and the idempotency key are not touched.
- Motion: reuse the existing framer-motion patterns; "Start here" highlight is a static ring plus a gentle pulse, disabled under reduced motion.

## 7. Acceptance checks (mapped to the meeting)

- A1, A2: from the dashboard, one click on the inbound tile reaches the diagnosis for the late truck.
- A3 to A5: diagnosis shows which truck, how late (1 h 25 min), 2 of 8 pickups at risk with due time, the dock crew conflict, and why now, with no LumiX question typed.
- A6 to A8: diagnosis leads to the plan, plan can be modified, approve ends on a confirmation with a Track button.
- A9: tracking shows the changed tasks and flips to done as the associate completes them; dashboard returns to calm.
- A10, A11: exactly one highlighted next action per screen; LumiX chips at diagnosis and proposal.
- A12, A13: no raw minute counts above 59 anywhere; pending and complete are different colours with a legend.
- A14, A15: the same rail and cards work for the call-out and blocker stories without code changes beyond data.
- A16: pickups page survives a dropped connection with a visible retry.
- "Everything clickable": the link table in 3.7 is walked in the browser, no dead ends.

## 8. Assumptions and open points

- Sales tile opens LumiX (no sales page exists). Say if you want something else.
- Diagnosis is a section at the top of the existing situation page, not a new route, so old links and e2e paths keep working.
- A17 (LumiX describes the problem on click) is met inside the diagnosis page, as the meeting note suggested combining both.
- Use Case 2 hooks left: `presentation.diagnosis` card registry and a reserved "Related situation" row (B3, B7).
- Rough effort: phases 1 to 4 about 3 days, phase 5 and 6 about 1.5 days, phase 7 about 1 day.
