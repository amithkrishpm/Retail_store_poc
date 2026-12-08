# G10X Store Operations: demo walkthrough

Two stories, about 6 minutes each. Both use the same free-staff allocator (`backend/app/runtime/staffing.py`).

Before you start: open **Presenter controls** (`/lead/console`) as James Rodriguez, press **Reset demo…**, then **Replay to calm moment (1:40 PM)**. The backend keeps the plan in memory, so reset again after every backend restart.

## How the plan is worked out (say this once)

For each task that needs a new owner, LumiX goes through every person on the roster and asks:

1. Is the person on shift and not called out? Are they on a break?
2. Are they on the protected unloading crew (RULE-001)?
3. Are they qualified for pickups (skill level 3 or higher, certificate not expired)?
4. Are they free for the whole pick window once their own tasks, shift and break are taken out?

It then places the pickups earliest-deadline-first into the free windows. It prefers associates over leads, leads over the Store Manager, people already in the plan over new people, and lighter workloads first. Each option's "8 of 8 on time" is **simulated**, not assumed. The "Why this plan" panel lists who was used and why everyone else was not. Change the roster and the answer changes.

## Story 1: the late truck (1:55 PM)

| Step | Where | What to point out |
|---|---|---|
| 1 | Dashboard at 1:40 PM | Calm. 8 customer pickups due 2:20 PM, all on track. |
| 2 | Presenter controls: **Replay to the event (1:55 PM)** | The truck checks in 85 minutes late. Unloading now runs to 2:25 PM. |
| 3 | Situations, then the new situation | "Late truck puts 2 of 8 pickups at risk". Tyler Brooks is on the unload crew and also holds #10047 and #10048. |
| 4 | Review proposal | Recommended: reassign both pickups to the free, qualified associate (David Kim). 8 of 8 on time, against 6 of 8 if we do nothing. The alternative is the Store Manager covering. |
| 5 | Open "How it was worked out" and the reasons | Marcus and Tyler are on the crew, Sofia called out, and the lead and manager are held back as a separate option. |
| 6 | **Modify plan**: give #10047 to Marcus Johnson | Refused: unloading crew rule. Pick a valid person and approve. |
| 7 | **Approve and publish** | Associates are notified. The Before / After timeline shows the changed bars in amber. |
| 8 | David's phone view (**Open associate view**) | "Your plan changed", with the plain-language reason. |
| 9 | Ask LumiX: "Who is picking the remaining 3 orders?" | Grounded answer from live data, with names and order numbers. |

Optional: tick **Keep the Store Manager off the floor** or **Move as few people as possible** on "Other options". The ranking changes accordingly.

## Story 2: an associate calls out (new)

Start from a **calm** reset (do not replay to the event). In **Presenter controls**, under **More stories**, press **Start this story**.

| Step | Where | What to point out |
|---|---|---|
| 1 | Situations | "Emily Chen called out: 6 pickups need a new owner". Emily shows as **Called out** on the Staff page. |
| 2 | Review proposal | LumiX finds who is free for six 4-minute picks before 2:20 PM. It recommends the associate who can take all six (fewest people disturbed), with the lead covering as the alternative. 8 of 8 on time, against 2 of 8 if we do nothing. |
| 3 | Explain the fallback | If the chosen person were also out, a different person would be chosen; with every associate out it falls back to the lead, then to "do nothing". This is covered by the tests below (there is no roster editor in the app). |
| 4 | **Approve and publish** | All six pickups move to the new owner. The dashboard shows the revision. |
| 5 | Ask LumiX: "Who has Emily's orders now?" | The names come from the live task board. |

## Proof it is not scripted

`tests/test_staffing.py` and `tests/test_callout_story.py` change the roster and the task board (called out, lost the skill, on break, busy, deferrable or not) and check that the chosen people and the recommended option change.

Run them with: `python -m pytest tests/test_staffing.py tests/test_callout_story.py`.
