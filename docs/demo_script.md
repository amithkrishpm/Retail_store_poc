# G10X Store Operations — Easy demo walkthrough

## Start here every time (avoid “invalid” / missing pages)

| Step | What to do |
|------|------------|
| 1 | **PostgreSQL** running; from repo root: `.\scripts\start_demo.ps1` **or** `python -m src.reset_demo --confirm-demo` then `.\scripts\run_backend.ps1` |
| 2 | Second terminal: `cd frontend` → `npm run dev` with **`VITE_API_MOCK=false`** in `.env.local` |
| 3 | Top bar must say **Live API** (green), not “mock API” (amber) |
| 4 | Open **only this URL** for presenter controls: **`http://localhost:5173/login?quick=1&next=/lead/console`** → pick **Sarah Mitchell** → Sign in |
| 5 | On presenter page: **Reset demo** → **Replay to calm moment** → **Pause clock** |

**Correct presenter URL:** `http://localhost:5173/lead/console` (also works: `/demo`, `/presenter`, `/lead/demo` — they all redirect here).

**Wrong (shows “This page does not exist”):** `/lead/demos`, `/console`, `/gallery`, opening console while signed in as **David/Emily** (associates get sent to tasks).

**Presenter login:** Sarah Mitchell or James Rodriguez only (`g10x-demo-only`). David/Emily are for the associate phone window.

**Shortcut:** On any lead screen as Sarah, press **Ctrl+Shift+D** to open presenter controls.

---

**Use this doc while you click.** Each step says where you are, what to click, what the audience should see, and what to say.

**Story in one sentence:** On Black Friday the Electronics truck is very late while customer pickups are due — the system detects it, proposes a plan (with alternatives), the store lead approves, associates get updated tasks, and if the floor hits a snag they can report a blocker and replan.

**Length:** ~12–15 minutes live demo + Q&A.

---

## 0. Map of the app (know this first)

### Store lead (Sarah) — left sidebar

| Menu item | What it is |
|-----------|------------|
| **Dashboard** | Morning briefing, KPIs, shift timeline, red alert when something is wrong |
| **Situations** | List of problems ranked by customer impact |
| **Blockers** | Associates stuck on a task (floor reported “can’t finish”) |
| **Tasks** | All tasks on today’s plan |
| **Staff** | Who is on shift |
| **Inbound** | Trucks / shipments |
| **Pickups** | Customer orders and promise times |
| **SOP library** | Approved procedures LumiX cites |

**Not in the menu (type the URL or bookmark it):**

| URL | What it is |
|-----|------------|
| `http://localhost:5173/lead/console` | **Presenter controls** — reset demo, move clock, failure drills |
| `http://localhost:5173/lead/proposals/…` | Opens when you **Review plan** (you don’t need a separate “Approvals” tab) |

**Bottom-right on every lead screen:** round **LumiX** button → store chat and “Why this plan?”

**Top bar:** store clock, **data freshness** (feeds from Order system, Receiving, etc.)

### Associate (phone-sized window)

| Menu item | What it is |
|-----------|------------|
| **My tasks** | Today’s work + **“Your plan changed”** banner after lead approves |
| **Alerts** | Notifications |

On a task: **Help** (LumiX + SOPs), **Blocked** (report a blocker).

### Logins (password for all: `g10x-demo-only`)

| Person | Email | Role in the demo |
|--------|--------|------------------|
| Sarah Mitchell | `sarah.mitchell@example.invalid` | Store lead — main laptop |
| David Kim | `david.kim@example.invalid` | Associate — floor restock later; **recommended backup** for pickups #10047–#10048 |
| Emily Chen | `emily.chen@example.invalid` | Associate — six pickups in the same window (#10041–#10046); not free to absorb more |
| Tyler Brooks | `tyler.brooks@example.invalid` | Associate — unload crew **and** scheduled for #10047–#10048 |
| James Rodriguez | `james.rodriguez@example.invalid` | Shift lead — on shift but **not** the default pickup cover (coordination role) |

**Story logic (for Q&A):** The truck was planned to unload around **12:30 PM** and finish **before** the pickup peak (~**1:55 PM**). It arrives **~85 minutes late**, so unloading **starts at arrival** and runs into the pickup window. **Tyler** is on the protected dock crew (RULE-001) and was also supposed to pick **#10047** and **#10048** — that overlap is the problem. **Emily** is already on six pickups; **David** has floor work **after** the peak and is the qualified free associate. The recommended plan **reassigns** those two orders to David, not defer floor work unrelated to the truck.

**Tip:** Open `http://localhost:5173/login?quick=1` — quick sign-in buttons appear.

---

## 1. Before the audience arrives (15–30 min)

Do this once; repeat **Reset** if you practice the full story.

| # | Where | Do this |
|---|--------|---------|
| 1 | Terminal | Start backend: `.\scripts\run_backend.ps1` (note the port, often **8000** or **8010**) |
| 2 | `frontend` folder | `npm run dev` with **`VITE_API_MOCK=false`** in `.env.local` |
| 3 | Browser | Open the app; top bar should show **live API**, not “mock” |
| 4 | Hidden tab | Go to **`/lead/console`** → **Reset demo…** → confirm |
| 5 | Same tab | Click **Replay to calm moment** (clock goes to “quiet” time before the truck problem) |
| 6 | Same tab | Click **Pause clock** (safer on stage — time only moves when you replay/inject) |
| 7 | Main tab | Sign in as **Sarah** → you land on **Dashboard** |
| 8 | Main tab | Click LumiX once and ask anything short (warms up the model) |
| 9 | Second window | From presenter console: **Open associate view in a new window** → sign in as **David** (stay on **My tasks**) |
| 10 | Optional third window | Sign in as **Emily** if you will show the **#10042 blocker** |

**Three browser tabs/windows:**

- **A (projector):** Sarah — full width  
- **B (phone):** David — narrow (~390px) or use presenter **Open associate view**  
- **C (hidden):** Sarah still logged in → **`/lead/console`**

---

## 2. The live demo — step by step

Legend: **CLICK** = mouse action · **SAY** = talk track · **SEE** = point at screen

---

### STEP 1 — Calm store (Dashboard)

| | |
|--|--|
| **Where** | Tab A → sidebar **Dashboard** (`/lead/dashboard`) |
| **SEE** | Green strip: “Store is on plan…” · **LumiX morning briefing** · KPI tiles · **Shift plan timeline** |
| **SAY** | “This is Store 04 on Black Friday, before anything breaks. The lead sees one screen: briefing from live data, how pickups and staffing look, and who is doing what on the timeline.” |
| **Optional CLICK** | Top bar **freshness** — “All feeds fresh” (orders, receiving, tasks, roster, inventory). |

**Do not** go to presenter console yet on the projector.

---

### STEP 2 — Trigger the problem (Presenter → Dashboard)

| | |
|--|--|
| **Where** | Tab C → **`/lead/console`** |
| **CLICK** | **Replay to the event** (or **Inject event now**) |
| **Where** | Tab A → **Dashboard** (switch back to projector) |
| **SEE** | Large **red/orange banner** at top (late truck + pickups). Button like **Review plan** or **View situation**. |
| **SAY** | “The truck checked in late, so the unload window moved into the pickup peak. Tyler is on that unload crew and was also scheduled for two customer orders — with RULE-001 he can’t leave the dock. That’s why two pickups are at risk; it’s caused by the late arrival, not a random scheduling clash.” |

---

### STEP 3 — Open the situation (Dashboard → Situations → detail)

| | |
|--|--|
| **CLICK** | Red banner → primary button (**Review plan** *or* go via situation) |
| **If you land on situation first** | Sidebar **Situations** → open the **top / critical** row |
| **SEE** | Title, severity, status chips · lifecycle stepper: Detected → … → Resolved · tabs **Overview / Timeline / Data & procedures / Plan history** |
| **SAY** | “It’s not just an alarm — summary, evidence, and where we are in the lifecycle. The engine already drafted a plan; a human still approves.” |
| **CLICK (optional)** | Tab **Data & procedures** — point at **Sources used** chips |
| **CLICK** | Main button **Review plan** (or **Review proposal**) |

---

### STEP 4 — Understand the plan (Proposal review) — *centre of the demo*

| | |
|--|--|
| **Where** | **Proposal review** page (`/lead/proposals/…`) |
| **SEE** | Top: countdown to customer deadline · **Rules checked** (hard rules that must not break) |
| **SEE** | Left column: **Alternatives** — **Recommended**, **Alternative**, **If we do nothing**, sometimes **Not feasible** |
| **SAY** | “Recommended: reassign #10047 and #10048 to David — he’s free and qualified while Tyler finishes unloading. Sarah covering pickups is the fallback; doing nothing misses the 2:20 PM deadline on those two orders.” |
| **CLICK** | Select **If we do nothing** briefly → **Impact** panel on the right → back to **Recommended** |
| **SEE** | Middle: **What changes** — task moves, reassignments, deferrals |
| **CLICK** | **Why this plan?** (in the middle card header) |
| **SEE** | LumiX sheet on the right with structured explanation and citations |
| **SAY** | “LumiX explains — it doesn’t decide. Numbers come from this proposal; procedures come from approved SOPs.” |

**Wow 1 — Rules block a bad edit**

| | |
|--|--|
| **CLICK** | Bottom bar → **Modify plan** |
| **CLICK** | On a task row, try to assign someone from the **protected unloading crew** to pickups |
| **SEE** | Red **hard rule** message — **Approve** stays blocked |
| **SAY** | “I’m the manager, but the system won’t let me accidentally break a safety rule — for example two people must stay on the dock.” |
| **CLICK** | **Stop modifying** |

**Wow 2 — Ask for another solution**

| | |
|--|--|
| **CLICK** | **Request another solution…** |
| **CLICK** | Pick a business constraint (e.g. don’t defer floor tasks) → generate |
| **SEE** | Another feasible alternative (or a clear “no feasible plan”) |
| **SAY** | “I steer in plain language — I don’t touch the optimisation engine.” |

---

### STEP 5 — Approve (Proposal review → Dashboard)

| | |
|--|--|
| **CLICK** | Bottom bar → **Approve and publish** → confirm **Publish now** |
| **SEE** | Green **Published** panel — how many associates notified, tasks moved/deferred |
| **CLICK** | **View on timeline** or **Back to overview** |
| **Where** | **Dashboard** |
| **CLICK** | On **Shift plan timeline**, toggle **Before** / **After** |
| **SEE** | Timeline shifts · KPI **Customer pickups on track** improves |
| **SEE** | **Latest activity** list — approval, notifications, task changes (this replaces a separate “Audit” menu) |
| **SAY** | “Nothing changes on the floor until I approve. Now the plan is published, associates are notified, and every step is logged in activity.” |

---

### STEP 6 — Associate sees the plan (David)

| | |
|--|--|
| **Where** | Tab B → **My tasks** (`/associate/tasks`) |
| **SEE** | Banner **Your plan changed** with what moved and why |
| **CLICK** | **Got it** |
| **SEE** | **Up next** — pickup (or new priority task) with deadline |
| **CLICK** | Open that task |
| **SAY** | “This is the same database — lead approves, associate sees it immediately on a simple phone UI.” |

**Optional — Help from SOPs**

| | |
|--|--|
| **CLICK** | **Help** |
| **CLICK** | Ask e.g. “Item not at the staging shelf?” |
| **SEE** | Answer citing **SOP** sections |
| **SAY** | “Answers come from approved procedures, not improvisation.” |

---

### STEP 7 — Blocker and replan (Emily → Sarah)

Use **Emily** for **Order #10042** (blue iPad). Switch Tab B login to `emily.chen@example.invalid` if David doesn’t own that task.

| | |
|--|--|
| **Where** | Tab B (Emily) → **My tasks** → open **BOPIS … Order #10042** |
| **CLICK** | **Blocked** → reason **Item not found** → **Send blocker** |
| **SAY** | “The deadline on the task doesn’t move — the floor reports reality.” |
| **Where** | Tab A → sidebar **Blockers** |
| **SEE** | New blocker row |
| **CLICK** | **Replan…** → **Send to replanning** |
| **SAY** | “That becomes input for a new proposal — still needs my approval.” |
| **CLICK** | Sidebar **Situations** → open same situation → **Review plan** on the **new** proposal (revision 2) |
| **CLICK** | **Approve and publish** again (keep this quick in the room) |

If replan misbehaves on stage: say “a new proposal appears automatically” and jump to Step 8.

---

### STEP 8 — LumiX Q&A (Dashboard + chat)

| | |
|--|--|
| **Where** | Tab A → **Dashboard** |
| **CLICK** | Round **LumiX** button (bottom-right) |
| **ASK** (pick 3–4) | |

Suggested questions (chip buttons may appear):

1. “What is the situation right now, and why is it a problem?”
2. “Which pickups are at risk and who is handling them?”
3. “What’s low on stock right now?”
4. “When will the Regional Electronics truck be unloaded?”
5. “What’s the return policy?” (policy / SOP — not price match)

| **SAY** | “It routes to live plan data, database facts, or policy documents — and cites the source.” |

---

### STEP 9 — Trust & safety (Presenter console) — optional 2 min

| | |
|--|--|
| **Where** | Tab C → **`/lead/console`** → **Failure drills** |

**Stale feed**

| **CLICK** | Choose a feed (e.g. Order system) → **Make stale** |
| **Where** | Tab A → open a **pending** proposal (if any) or replay event again) |
| **SEE** | **Approve** disabled — message about needing fresh data |
| **SAY** | “We don’t approve plans on stale data.” |
| **CLICK** | Presenter → **Restore feed** |

**LumiX degraded**

| **CLICK** | **Degrade LumiX** |
| **Where** | Proposal page → **Why this plan?** |
| **SEE** | Simpler deterministic text; plan/approve still works |
| **SAY** | “If the assistant is down, the rules engine still runs — LumiX explains, it doesn’t decide.” |
| **CLICK** | **Restore LumiX** |

---

### STEP 10 — Close (Dashboard)

| **Where** | Tab A → **Dashboard** |
| **SAY** | “We went from a late truck to a published plan on an associate’s phone, with a human approving, hard rules enforced, and a full trail in activity. The same loop handles call-outs, stock-outs, or bad feeds — detect, propose, explain, approve, execute, replan.” |

---

## 3. Quick navigation cheat sheet

```
Presenter reset:     /lead/console  → Reset → Replay to calm moment
Start story:         /lead/console  → Replay to the event
Calm opening:        Dashboard
Problem appears:     Dashboard (banner) → Situations → Review plan
Main decision:       Proposal review (alternatives, Why this plan?, Approve)
After approve:       Dashboard (Before/After timeline, Latest activity)
Associate:           /associate/tasks (plan changed, Help, Blocked)
Floor issue:         Blockers → Replan → Situations → Review plan
Chat:                LumiX floating button (lead only)
```

---

## 4. What to say when they ask “why is this here?”

| Question | Short answer |
|----------|----------------|
| Why propose instead of auto-fix? | People and customers are affected — the lead is accountable; nothing publishes without approval. |
| Why couldn’t we move unloaders? | Hard rule: minimum crew on the dock; engine and UI enforce it. |
| Where does LumiX get answers? | Live plan + Postgres data + approved SOPs; citations on screen. |
| Is this real data? | Same *shape* as production feeds; POC uses seeded Black Friday data; SMS/Teams are **Simulated** in activity. |
| Why fixed clock times? | Presenter clock makes the story repeatable; production uses real time. |

---

## 5. If something breaks on stage

| Problem | What to do |
|---------|------------|
| LumiX slow | “Numbers on screen are from the plan” — continue; use **Why this plan?** on proposal page |
| API / backend down | Presenter **Reset**; restart `run_backend.ps1`; **Replay to calm moment** |
| Replan step fails | Skip Step 7 verbally; go to LumiX Q&A |
| Lost your place | **Dashboard** is home; sidebar always shows where you are |

---

## 6. Practice checklist (tick before the real demo)

- [ ] Reset → calm moment → Dashboard looks healthy  
- [ ] Replay/inject → banner → Situations → Proposal review  
- [ ] **Why this plan?** loads with structure (no raw markdown glitches)  
- [ ] Modify plan → hard rule blocks approve  
- [ ] Approve → David sees **Your plan changed**  
- [ ] Emily → blocker on #10042 → Sarah **Blockers** → Replan → second approve  
- [ ] Two LumiX questions return sensible, cited answers  
- [ ] Stale feed disables approve; restore works  

---

## 7. Older script vs this app

The previous script mentioned **Approvals**, **Published plans**, **Audit**, and **Rules** as separate sidebar items. In the **current UI** those flows are folded in:

- **Pending decision** → Dashboard card and **Situations**  
- **After publish** → green banner on proposal + **Latest activity** on Dashboard  
- **Rules** → **Rules checked** on proposal review  
- **Presenter** → only at **`/lead/console`** (Sarah or James can access)

Follow **this** document against the app you have open.