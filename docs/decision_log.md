# Decision Log — G10X Store Operations Platform

Status values: **Accepted** (chosen; build on it) · **Open** (needs an input only the owner can give) · **Deferred** (not needed until the stated phase).
Authority: on 3 Dec 2026 Amith confirmed **D-04 = PostgreSQL** and delegated the remaining choices to the architect, who selected the recommended option in each case (Plan §29.1). Any decision can be reopened; changing one after its dependent task has started costs rework (see "If changed later").

| ID | Decision | Choice | Status | If changed later |
|---|---|---|---|---|
| D-01 | Repository | Monorepo: `git init` the existing `store-operations-data` folder; add `backend/`, `lumix/`, `frontend/` inside it | Accepted | Moving files later breaks imports and history |
| D-02 | Schema layout | Keep `public` (40 tables, plus new ones) and `evidence` (read-only views for LumiX). No extra schemas | Accepted | Rework of grants and foreign keys |
| D-03 | Migrations | Keep numbered SQL files, upgrade the runner to record checksums, mark 001/002 as already applied. No Alembic | Accepted | Two competing migration histories |
| D-04 | Database | **PostgreSQL** (confirmed by Amith) | Accepted | Whole data layer rework |
| D-05 | LumiX packaging | Run `lumi-core` 0.1.0 inside the backend as a library, read-only | Accepted (to be confirmed by spike P0.T03) | Integration redesign |
| D-06 | SOP lookup | Filter SOPs to what the user may see first, then search; in-memory index now, a vector store later | Accepted | Slower proof of access rules |
| D-07 | Hold/release order | Recorded as simulated outbound commands; never edits the order system's own fields | Accepted | Unclear source of truth |
| D-08 | Who can approve | Shift Lead and Store Manager; manager-only for configured high-impact actions | Accepted | Over- or under-restriction |
| D-09 | AI model | **Mock-first**: build and test with a mock model and deterministic fallback text; plug in a real model through config when access is confirmed | Open (one question to Amith, below) | None; it is a config switch |
| D-10 | Time zone | Store the time in UTC; show it in `America/New_York`; scenario clock is logical, not wall-clock | Accepted | Off-by-hours bugs |
| D-11 | Login style | Server-side sessions (not JWT) | Accepted | Low |
| D-12 | Demo date and minimum slice | Minimum slice defined below; **date to be set by Amith** | Open | Schedule risk |
| D-13 | Blocker scope in Phase 1 | Phase 1: associate reports a blocker and the lead sees it. Phase 2: automatic monitor and re-plan | Accepted | Phase 1 grows |
| D-14 | Simulated queue/POS/device feeds | Add in Phase 3, clearly labelled simulated | Deferred | Some scenarios not demonstrable |
| D-15 | Unanswered approval | Escalate to the manager after a configurable time; never auto-approve | Deferred (Phase 2) | Stuck proposals |
| D-16 | Complaint authority limits | Needs real limits per role; use placeholder limits until provided | Deferred (Phase 3) | Unsafe complaint handling |
| D-17 | Safety situations | Show SOP steps to the reporter immediately; any assignments still wait for lead approval | Deferred (Phase 3) | Safety UX |
| D-18 | Who edits rules/thresholds | Engineers via config files in Phases 1–3; lead UI with dry-run in Phase 4 | Deferred (Phase 4) | Governance |
| D-19 | Photo on "Report an issue" | Placeholder only | Deferred (Phase 3) | Scope |
| D-20 | Python packages | Add `psycopg` 3, `ortools`, `sse-starlette`, `argon2-cffi`, `lumi-core`; pin in a lock file | Accepted | Reproducibility |

## D-12 minimum demo slice (proposed)
1. Lead and associate log in (separate views).
2. Dashboard shows the live shift and situations.
3. The late-truck situation appears at the logical time 13:55, built as a generic playbook, not hard-coded.
4. System proposes a plan with alternatives, impact and evidence; lead approves, modifies, rejects or asks for another option.
5. Associate sees the changed task, with the original deadline kept.
6. Associate asks for help and gets an SOP answer with a citation.
7. Associate reports an item-not-found blocker and the lead sees it.
8. Every step is audited, and the scenario resets cleanly.

## Inputs still needed from Amith
- The exact path of the `store-operations-data` folder, opened as the Cursor workspace.
- D-09: does `ai-supply-chain-assistant` currently run against a real model on your machine? (yes/no, and which one)
- D-12: the real client-demo date.
- Who approves SOP wording (name or role), before the SOP task.
- Which employees play the lead and associate in the demo (default: `EMP-04-001` lead, one picker as associate).
