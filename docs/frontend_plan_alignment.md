# Frontend: alignment with the Design Master Prompt Plan

Source plan: *G10X Store Operations Frontend Design Master Prompt Plan* (docx), together with
`Store_Operations_Technical_Implementation_Plan.md` §21 (frontend) and §22 (API).

The build follows the plan. This file records **only** the places where the build differs, and why.
Everything not listed here is implemented as the plan describes.

## How to run

```powershell
cd frontend
npm install
npm run dev            # http://localhost:5173  (mock API, no backend needed)
npm run typecheck      # TypeScript strict
npm test               # contrast, no-raw-colour, no-scenario-literal, generic-card tests
npm run build
node scripts/walkthrough.mjs   # scripted end-to-end demo run with screenshots (needs Edge + dev server)
```

Demo accounts are listed on the login screen. The shared demo password comes from
`GET /auth/config` and is only returned in demo mode.

## What is real and what is mocked

| Part | Status |
|---|---|
| UI, routing, role guards, design system | Real, production code |
| `/api/v1` contract (types, client, Idempotency-Key, problem+json, 409/422 handling) | Real, matches Plan §22 |
| API server | **Mocked in the browser** (MSW). The FastAPI backend (W3–W7) does not exist yet |
| Data | Real rows exported from the PostgreSQL demo DB (`scripts/export_frontend_snapshot.py`) |
| Engine, rules and solver results | Mock implementation of the golden case only; the real solver comes with the backend |
| LumiX | Mock, read-only, keyword retrieval over the real approved SOP sections (D-09: real model later via `.env`) |
| Outbound actions (messages, task-system writes) | Simulated and labelled "Simulated" |

Setting `VITE_API_MOCK=false` points the same UI at the real backend (Vite proxies `/api` to `127.0.0.1:8000`).

## Changes from the plan

1. **Mock API instead of a running backend.** There is no backend yet, so the full `/api/v1` contract is implemented
   with MSW in the browser. State is kept in `localStorage` and events go over `BroadcastChannel`, so a lead window
   and an associate window in the same browser share one store and see each other's changes live. Sessions are per
   tab (`sessionStorage`), so two people can be signed in side by side.
2. **Two extra colour tokens.** `success` (#1E9E5A) is 3.4:1 on white and fails WCAG AA for text, so `success-ink`
   (#14733F) is used for success text. Amber is set to #8A5300 so it passes AA on white, sand and its tint.
   All pairs are checked by `tokens.test.ts`.
3. **Page title sits in the page body, not the 64 px top bar.** The deck-style 32 px light title does not fit a 64 px
   bar next to the clock, freshness, bell and LumiX controls. The top bar keeps the store and role; each page opens
   with the maroon breadcrumb and the 32 px title.
4. **Tailwind v4** (`@tailwindcss/vite` + `@config`) rather than v3. The tokens still come from `src/styles/tokens.ts`.
5. **Demo password in `/auth/config`.** It is returned only when demo mode is on, so it never sits in UI code.
6. **The associate in the demo is David Kim.** In the data he owns the two pickups that clash with the deferrable
   floor task, so he is the person whose plan changes when the recommended plan is approved.
7. **Gaps are real gaps.** The zone travel-time table is empty in the database, so the proposal shows
   "Walking time between zones is not recorded; assumed 0 minutes" as a gap instead of inventing a number.
8. **Baseline "6 of 8" rule is shown as an assumption.** By task priority alone the data would not produce the at-risk
   count. The golden-case rule (a person booked on two tasks at once counts as unavailable for the pickups) is applied
   and stated in the proposal's assumptions.
9. **Replan from a blocker (Phase 1)** moves the blocker's situation to Replanning and records the constraint; it does
   not yet generate a new proposal, because the generic solver comes with the backend.
10. **"Mark done" instead of "Mark picked".** The task-detail primary action must work for every task type, not only
    pickups (no scenario wording in UI code).
11. **Report-an-issue (Phase 3) is a guided form.** "Something is blocking my task" leads to the real blocker flow on
    that task. Other store issues show "arrives in a later release". Photos are a placeholder, as the plan says.
12. **Read-only `GET /sop` endpoint** was added so Playbooks can list approved procedures. It returns approved
    versions only and is read-only.
13. **Proposals are frozen at creation.** The alternatives, solvability and deadline of a proposal are stored when it is
    created, so a decided proposal never changes under the reviewer. (Found during the browser walkthrough.)
14. **Overlapping bars are stacked** in the shift timeline, so a double-booked person shows as two sub-rows instead of
    one bar hiding another.

## Guard rails enforced by tests

- Every token pair in `contrastPairsAA` meets 4.5:1.
- No raw hex/rgb/hsl values anywhere in `src/` outside `tokens.ts` (mocks and tests excluded).
- Orange is never a text colour (icons only).
- No scenario IDs or names (ASN, TSK, EMP, DOCK, RULE, people) in UI code; they arrive from the API.
- An unknown `presentation.card_type` renders the generic card with its headline and facts.
