# Backend status (demo)

## Database credentials (important)

| Role | Password env var | Do **not** use |
|------|------------------|----------------|
| `postgres` | `PGPASSWORD` | — |
| `store_app` | `STORE_APP_PASSWORD` | `PGPASSWORD` (often the postgres password) |
| `lumix_reader` | `LUMIX_RO_PASSWORD` | `STORE_APP_PASSWORD` |

Run `python scripts/verify_db.py` before every demo. If you see **connection timeout**, PostgreSQL is usually out of connections from stray uvicorn workers — restart the **postgresql-x64-18** service (Admin) or stop processes on port 8000.

## Run stack

1. PostgreSQL on `55432`, `python scripts/bootstrap_roles.py`, `python -m src.reset_demo --confirm-demo`
2. `pip install -r requirements.txt` (optional `requirements-lumix.txt` when private registry token is available)
3. `.\scripts\run_backend.ps1` → `http://127.0.0.1:8000` (`/ready` checks DB pool)
4. `frontend/.env.local` with `VITE_API_MOCK=false`, then `npm run dev` in `frontend/`

## What uses the database

| Path | DB usage |
|------|----------|
| Startup snapshot | Full baseline via `load_snapshot_from_db()` (`stores`, tasks, roster, SOP, `demo_clock`, `app_users`, …) |
| Auth | `app_users`, `app_sessions` |
| Demo reset | `src.reset_demo.reset_demo_database` |
| Runtime mutations | Task row updates, `demo_clock`, `audit_log`, `notifications` via `persist.flush` |
| LumiX | Answers logged to `lumix_interactions`; SOP text from snapshot (same rows as Postgres) |

Situations, proposals, and blockers are **in-memory** on the API process (parity with MSW mock) until W5/W6 persistence lands.

## LumiX

- **`LUMIX_MODE=mock`:** deterministic SOP keyword retrieval (matches frontend `lumix.ts`).
- **`LUMIX_MODE=real`:** Postgres evidence (`evidence.eligible_sop_sections`, `v_task_workload`) + Bedrock via LiteLLM (`backend.app.lumix.runner`). Pack: `lumix/store_ops/lumi.yaml`. Install: `python scripts/install_lumi_core.py` + AWS keys in `.env`.
- LumiX acts as a **conversational assistant** for all roles; it does **not** approve plans or mutate store state.
- **Demo flow:** Lead → Demo console → Replay / Inject → situations appear (same as walkthrough).

## Tests

- `pytest backend/tests/db` needs a Postgres role that can `CREATE DATABASE`.
- App logic is covered by the frontend MSW contract and manual walkthrough against port 8000.