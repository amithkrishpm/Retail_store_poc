# Build prompt: "Incident Walkthrough" redesign of the situation page (late truck and every other situation)

Paste this whole document to the implementing agent. It is self-contained.

---

## 0. Role and standard

You are a senior product designer and front-end engineer. Redesign the store manager's situation page so it feels like a calm, premium, guided briefing, not a long report. A client who watches the demo should think "I want to use this every morning".

Non-negotiables:
- Exact G10X theme (tokens, Manrope, radii, shadows, gradients). Professional, no gimmicks, no emoji, no decorative clutter.
- Zero regression in behaviour. Approve, modify, reject, alternative, 409 stale handling, idempotency, SSE refresh, LumiX, associate app, blockers, call-out story, demo console all keep working exactly as today.
- Everything is data-driven. No scenario names, shipment numbers, employee names or IDs in UI source (the `literals.test.ts` test enforces this).

Project: `C:\Users\AmithKrishnan(G1)XIN\Downloads\store-operations-data` (FastAPI backend in `backend/app`, React 18 + Vite + TS strict + Tailwind in `frontend/src`, in-memory runtime state, Windows/PowerShell). Backend on port 8040, Vite on 5174.

## 1. What is wrong today (verified from the screenshots and the code)

File: `frontend/src/features/situations/SituationDetailPage.tsx`, opened from the dashboard "See what is wrong" button and the "Start here" tile.

1. **Too much on one page.** One long scroll holds: header, JourneyRail, the 9-step lifecycle stepper, a facts card, "What is affected" with 8 order rows plus 8 order chips, "Why it conflicts", "Why it needs you now", a LumiX read-out with several sub-sections, SOP cards, source chips, the CTA at the very bottom, then the old tabs and a Next step card. The CTA "See recommended plan" is below the fold.
2. **Two steppers stacked** (JourneyRail 6 steps and lifecycle 9 steps). The second one is engineering vocabulary (Solvability, Propose...) and adds noise.
3. **Repeated information.** The title, summary, facts card and LumiX "What happened" all say the same thing. Orders are listed twice (rows and chips).
4. **Weak hierarchy.** Every block is the same white card with a small caps label, so nothing says "this is the problem". The late truck and the 2 at-risk pickups are not visually dominant.
5. **Raw labels.** "BOPIS Pick & Stage Order #10041", "Dock · volume", "Checked in" are system words. A manager thinks in customers, products, times and people.
6. **Misleading number.** "6 of 8 covered" next to a list that marks 2 at risk reads like a contradiction. Say "2 of 8 at risk".
7. **Navigation bug: "View plan" lands in the middle of the page.** Cause: the app uses `createBrowserRouter` with window scrolling, there is no `ScrollRestoration` or scroll reset anywhere (grep confirms none), so a client-side navigation keeps the previous scroll offset. Pickups sheet "View plan" links to `/lead/proposals/:id` and the new page opens mid-scroll.

## 2. The design idea: a one-question-per-screen walkthrough

Take the owner's idea and make it the core: the page becomes a short guided walkthrough, one idea per screen, one big action per screen. Same route, same data, new presentation.

Route stays `/lead/situations/:id`. Step is held in the URL: `?step=what | why | impact | plan` (default `what`), so Back/Forward, refresh and deep links work. `?view=track` keeps meaning tracking (unchanged).

### The four steps (micro-flow inside the "Understand" stage of the existing JourneyRail)

| Step | Question it answers | Screen content | Primary button |
|---|---|---|---|
| 1 What | "What is happening?" | The incident hero (see 3.1) | Continue: "Why is this a problem?" |
| 2 Why | "Why is it a problem?" | Cause and conflict visual (see 3.2) | Continue: "Who is affected?" |
| 3 Impact | "What is at stake?" | Affected pickups, grouped and visual (see 3.3) | Continue: "See the recommended plan" |
| 4 Plan | "What do we do?" | Plan teaser with the recommendation and expected outcome (see 3.4) | "Review and decide" goes to `/lead/proposals/:id` (top of page) |

Rules:
- Show a thin 4-dot progress indicator inside the page header ("1 of 4 · What happened"), clickable to jump to any step already visited, plus Back and Continue buttons. Keyboard: Left/Right arrows and Enter work when focus is not in an input.
- Transition between steps: 200 ms cross-fade plus 8 px slide using the existing framer-motion setup and `motion.ease` token. Respect `prefers-reduced-motion` (no slide).
- Each step fits one desktop viewport (about 1280x720) without scrolling. On smaller screens it may scroll, but the primary button is sticky at the bottom.
- "Skip to plan" text link in the header lets an expert jump to step 4 at any time. Nobody is trapped in a tutorial.
- The 9-step lifecycle stepper, SOP cards, data sources, plan history, timeline events and the dismiss/reopen controls move into a collapsed "Details" drawer opened by a quiet "Details" button in the header (a right-side `Sheet`, existing component) with the existing tabs inside it (Overview, Timeline, Data & procedures, Plan history). Nothing is deleted; it is moved out of the main path.
- The old bottom "Next step" card is removed from the main path (the Continue button replaces it). The Ask LumiX header button stays.

## 3. Screen designs (G10X look)

Use only existing tokens/classes: `bg-gradient-red-maroon`, `bg-gradient-maroon-deep`, `bg-gradient-orange-red`, `rounded-card` (16 px), `shadow-card`, `shadow-raised`, `canvas/sand/sand-deep/stone`, `maroon`, `red`, `success`, `amber`, `info`, tints, Manrope. Orange is never text. Contrast must pass AA. No new raw hex anywhere outside `styles/tokens.ts`; if a new token is truly needed, add it there with a contrast pair in `contrastPairsAA`.

### 3.1 Step 1: "What happened" (the hero)
- Full-width hero card, `bg-gradient-red-maroon` for critical or `bg-gradient-orange-red` for high (same rule as the dashboard banner), white text, `shadow-raised`.
- Left: severity chip + type label, then the headline at 32 to 40 px light weight, e.g. "Truck is 1 h 25 min late". Under it one sentence in plain words: "It checked in at 1:55 PM. Unloading now runs until 2:25 PM."
- Right: a large countdown ring or numeral to the original pickup deadline (reuse `DeadlineCountdown` inverse, scaled up). This makes urgency physical.
- Below the hero: a horizontal **truck timeline** (simple SVG or flex): Expected 12:30 PM, Arrived 1:55 PM, Unloading until 2:25 PM, Pickups due 2:20 PM. The gap between expected and arrived is drawn in red with the label "1 h 25 min late". The overlap between unloading end and pickup deadline is hatched (reuse the hatch idea from `timeline.tsx`). One glance explains the whole problem.
- Three KPI tiles under it (big number, small label): "1 h 25 min late", "2 of 8 pickups at risk", "$X exposure" (use exposure already computed in `Analysis.exposure`; hide the tile if 0).
- Other trucks today as small muted chips with a green dot "on time" so the late one is visibly the exception.
- LumiX: a slim one-line "LumiX read-out" strip under the KPIs with the first sentence of the explanation and a "Read more" that expands inline. Do not render the full long explanation here.

### 3.2 Step 2: "Why it is a problem"
- A two-lane mini diagram (reuse `ShiftTimeline` data in `current` mode, filtered to the lanes of the people involved, window about 90 minutes): the protected unloading crew lane with the hatched protected block, and the pickup assignee lane with the pickup bars in red where they overlap. A caption states it plainly: "Tyler Brooks is locked on the unloading crew until 2:25 PM, but holds 2 pickups due 2:20 PM."
- A 3-point "Why it matters" list with icons from lucide: the rule (protected crew, with SOP citation as a small link), the deadline (original deadlines never move), the consequence (customers waiting).
- "What happens if we do nothing": one red line using the baseline alternative's numbers (`6 of 8 on time`).
- Keep SOP links here as small chips that open the existing citation view. Do not show full SOP cards.

### 3.3 Step 3: "What is affected"
- Replace the 8 rows plus 8 chips with a **grouped visual**: a row of 8 compact pickup cards in a responsive grid. At-risk cards first, with a red left bar, red tint and an "At risk" chip; on-track cards in neutral white with a small green check. Each card: customer first name and last initial (or order number if the customer is unknown), product line (use `product_line` from `/pickups`), due time, order value. Click opens the existing pickup sheet via `linkFor("order", id)` (Pickups page with `?pickup=` opens the sheet).
- Header summary in words and numbers: "2 of 8 pickups are at risk" with a segmented 8-block bar (red and green blocks, same idea as `CapacityAtRiskCard`) and "$X in orders".
- Never print the label "BOPIS Pick & Stage Order". Backend should send a clean `customer_label` and `product_line` (see section 5).
- If more than 8 pickups, show the at-risk ones plus "and N more on track" collapsed.

### 3.4 Step 4: "The plan" (teaser, then the real plan page)
- A calm card with the recommended plan name, one sentence, and a before/after mini visual: "Today: 6 of 8 on time" to "With this plan: 8 of 8 on time". Show who is involved (avatar chips with initials) and "2 tasks change, nothing is deferred".
- Two buttons: primary "Review and decide" (goes to the proposal page) and secondary "Compare other options" (same page, proposal route).
- This step must never approve anything. Approval stays only on the proposal page, behind the existing confirm dialog.

### 3.5 Global polish for this page
- Page background `canvas`, content max width about 1080 px centred, generous spacing (24 to 32 px), 16 px radius, at most one gradient surface per screen (the hero). Red is used only for the problem and the primary action.
- Header: back link to Dashboard, small "Incident" eyebrow, the progress dots, "Skip to plan", "Details", "Ask LumiX".
- Loading: skeletons matching the real layout. Error and forbidden states unchanged.
- Resolved or tracking situations keep the existing tracking panel (unchanged logic); apply the same visual language (summary hero, then task list).

## 4. Make the whole product feel premium (small, safe upgrades)

Do these only if they do not change behaviour; each is cosmetic or navigation.

1. **Scroll fix (required).** Add a `ScrollToTop` component (or React Router `<ScrollRestoration />`) inside both shells that resets window scroll to top on pathname change and on `?step=` change. Must not fire on query changes that only open a sheet (`open`, `pickup`, `risk`). This fixes "View plan opens mid-page" for every link in the app. Also make the pickup sheet "View plan" button close the sheet before navigating.
2. **Dashboard.** Keep the banner, tiles, commitments, timeline. Make the "Start here" tile and the banner CTA open step 1 directly. Give the at-risk tile a subtle pulse ring (disabled under reduced motion). Replace the briefing sentence "all 8 orders ... remain on track" if it contradicts the banner; the headline must come from the same at-risk count the situation uses.
3. **Proposal page.** Unchanged logic. Visual alignment only: reuse the hero style so the walkthrough step 4 feels like the same family. Keep "Back to diagnosis" going to `?step=plan`.
4. **Pickups page.** The at-risk rows get a red left bar. "View situation" goes to `?step=impact`.
5. **Empty and calm states.** A friendly calm card with the last resolved incident summary.
6. **Micro-interactions.** Button press scale 0.98, card hover lift (existing `shadow-raised` on hover), focus rings visible, number count-up on KPI tiles (300 ms, once), no looping animations except the single urgency pulse.
7. **Copy.** Plain words for a store manager. Durations as "1 h 25 min". Times as "2:20 PM". Avoid "solvability", "snapshot", "CP-SAT" in the main path.
8. **Demo feel.** A small "Guided" toggle in the topbar is NOT needed. The walkthrough is the default; the "Skip to plan" link serves experts.

## 5. Backend contract (additive only)

File `backend/app/runtime/views.py`, function `_diagnosis_block` and `situation_view` (mirror in `frontend/src/mocks/views.ts` so mock mode matches).

Keep every existing field. Add optional fields; the frontend must tolerate their absence and fall back to the current sections.

```
diagnosis.steps = {
  what:   { headline, sentence, kpis:[{label,value,tone}], timeline:[{label,at,kind}],   // kind: expected|arrived|unload_end|deadline
            late_minutes, other_shipments:[{id,status:"on_time"|"late"}] },
  why:    { narrative, crew:[{employee_id,name,locked_until}], conflict_pickups:[task_id],
            rules:[{title,summary,sop_section_id?}], if_nothing:{met,total} },
  impact: { at_risk:int, total:int, exposure:number,
            pickups:[{task_id,order_id,customer_label,product_line,due_at,order_value,at_risk}] },
  plan:   { alternative_id,name,summary,before:{met,total},after:{met,total},people:[{employee_id,name}],tasks_changed:int,tasks_deferred:int,proposal_id }
}
```

- Source everything from data already computed: `Analysis` (`engine.analyse`), `/pickups` fields, roster, the frozen recommended alternative on the current proposal. No invented numbers.
- `customer_label`: the order's customer name if present in the snapshot, else "Order #<number>". Strip the "BOPIS Pick & Stage Order" prefix server-side.
- `at_risk` must equal `len(a.at_risk)` and the same value drives the title, the dashboard banner, tiles and the walkthrough, so no screen can disagree (today's "6 of 8 covered" wording is replaced by "2 of 8 at risk").
- Same shape for `staff_callout` and `task_blocker` using a generic builder: what (headline, kpis), why (narrative), impact (affected tasks), plan (recommended). Missing sections render nothing. Do not hard-code the truck story in UI code; branch on `card_type` through a registry (like `SITUATION_CARD_REGISTRY`) with a generic fallback so Use Case 2 can plug in a new step set later.
- Lock-in: after approval (`tracking` present) the walkthrough is replaced by tracking, as now.

## 6. Frontend structure

New files (suggested):
- `components/domain/walkthrough/WalkthroughShell.tsx` (progress, Back/Continue, keyboard, URL step sync, transitions)
- `components/domain/walkthrough/steps/WhatStep.tsx`, `WhyStep.tsx`, `ImpactStep.tsx`, `PlanStep.tsx` and `GenericSteps.tsx`
- `components/domain/walkthrough/TruckTimeline.tsx`, `PickupCard.tsx`, `ScrollToTop.tsx`
- `features/situations/DetailsSheet.tsx` (existing tabs relocated)

Edit: `SituationDetailPage.tsx` (compose walkthrough, keep tracking branch and Dismiss/Reopen), `LeadShell.tsx` and `AssociateShell.tsx` (mount scroll reset), `lib/links.ts` (`situationDiagnosisPath(id, {step})`), `lib/api/types.ts` (optional `steps` types), `mocks/views.ts`.

Reuse, do not duplicate: `Button`, `Card`, `Chip`, `Sheet`, `Skeleton`, `DeadlineCountdown`, `ShiftTimeline`, `useSituation`, `useSituationAssist` (call it lazily only when the user expands "Read more", not on page load, to avoid slow first paint), `useTimeline`, `usePickups`.

Performance: step content renders from the single `useSituation` payload; no extra request per step except the optional timeline in step 2 and the optional LumiX expand.

## 7. Accessibility and quality bar

- WCAG AA contrast, visible focus, `aria-current="step"` on the progress dots, `aria-live="polite"` on the step title, all interactive SVG elements keyboard reachable.
- Reduced motion respected. Touch targets at least 44 px on buttons.
- Responsive: 1024 px and up is the target; at 768 px stack vertically with sticky bottom action bar.
- No console errors, no layout shift on step change, no text overflow with long names.

## 8. Do NOT break (regression guard)

- Do not change engine logic, staffing allocator, approval/validation endpoints, replay/reset logic, persistence, SSE event names, or auth.
- Keep these accessible names because e2e scripts click them: "See what is wrong" (dashboard banner), "See recommended plan" (previously the situation page CTA). The new step-4 primary button must keep the accessible name matching `/See recommended plan|Review and decide/` and update `frontend/scripts/e2e_1_lead.mjs`, `e2e_2_modify_approve.mjs`, `e2e_6_callout.mjs`, `e2e_chat.mjs`, `walkthrough.mjs` to click through steps (or navigate straight to `?step=plan`).
- Keep `?view=track`, `/lead/proposals/:id`, `/lead/blockers`, call-out and blocker situations working with the generic steps.
- Tests must stay green: `npm run test -- --run` (tokens, literals, registry, format-duration) and backend `pytest tests/test_demo_baseline.py tests/test_staffing.py tests/test_callout_story.py`. Add tests: step URL sync, Continue/Back, `ScrollToTop` does not fire for sheet query params, at-risk count consistency across title/tile/steps, graceful fallback when `diagnosis.steps` is missing.
- `npx tsc --noEmit` must show no new errors (3 older errors in `mocks/handlers.ts` are known and unrelated).
- No change to which situations appear on the dashboard or their ranking.

## 9. Verification checklist (do all, show evidence)

1. Reset demo, replay to calm, replay to event. Dashboard says 2 of 8 at risk.
2. Click the red banner and the "Start here" tile: both land on step 1 at the top of the page.
3. Walk 1 to 4 with the mouse, then with the keyboard. Browser Back goes to the previous step. Refresh keeps the step.
4. Each step fits one 1280x720 viewport with no scrolling. Take screenshots of all four steps plus the Details sheet.
5. Step 4 "Review and decide" opens the proposal page scrolled to the top. Approve the plan, press Track this, see the tracking panel; dashboard returns to calm.
6. From Pickups, open a pickup, press "View plan": the proposal page opens at the top. Repeat from the dashboard task sheet and from the Inbound sheet.
7. Run the call-out story and a blocker: both show sensible generic steps.
8. Mock mode (`VITE_API_MODE=mock` or the existing flag) shows the same four steps.
9. Run all tests above and report results honestly, including any pre-existing failures.

## 10. Deliverable summary to give back

A short note listing: files changed, the four steps as screenshots, how the scroll bug was fixed, test results, and anything intentionally left for Use Case 2 (a second step set registered through the card registry, and a "Related situation" slot in step 2 for the truck-to-shelf cause and effect link).
