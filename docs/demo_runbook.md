# Black Friday demo runbook (Store-04)

## Before the room

1. PostgreSQL on **5432**, `.env` with `PGPORT=5432`, role passwords set.
2. `cd store-operations-data` → `$env:PYTHONPATH = (Get-Location).Path`
3. `python -m src.reset_demo --confirm-demo`
4. `python scripts/check_demo_invariants.py` and `python scripts/check_knowledge_coverage.py`
5. Backend: `.\scripts\run_backend.ps1` → `http://127.0.0.1:8000/ready` shows `lumix_mode`.
6. Frontend: `cd frontend` → `npm run dev` with `VITE_API_MOCK=false` in `.env.local`.

## Show flow (≈22 min)

| Step | Actor | Action |
|------|-------|--------|
| 1 | Presenter | Demo console **Reset** → green DB/LumiX lights |
| 2 | Sarah (lead) | Login → **Morning briefing** card on dashboard |
| 3 | Sarah | **Chat dock** (bottom-right): staffing, sales vs target, vendor reliability, low stock |
| 4 | Sarah | Ask conversion on Nov 19 → honest gap |
| 5 | Presenter | Advance clock / **Replay** late truck |
| 6 | Sarah | Situation + proposal → **Why this plan?** → approve |
| 7 | David (associate) | Ack plan change, task help |
| 8 | Emily (associate) | Chat: can’t find blue iPad for #10042 → report blocker |
| 9 | Sarah | Insights → **Ask LumiX patterns** → audit trail |

## Wow lines to land

- “LumiX knew Regional Electronics is late **5 of 8** times before the truck arrived.”
- “Same assistant for the lead, associate, and Insights — all cited from PostgreSQL evidence views.”
- “It refused to approve and refused to guess conversion when the door counter was out.”

## Fallback

If Bedrock is down, chat still answers via **tool-grounded** text (status `answered`, no fluent rewrite).