"""Free-staff allocation: who can take on work that is at risk, found from live roster and task-board data.

Nothing here knows about a particular truck, order or person. Given tasks that need a new owner (or a person whose
own task has to move), it

1. lists every employee on the roster and checks them one by one: on shift, not called out, not on the protected
   unloading crew, qualified (skill level and certificate not expired), allowed by the lead's constraints;
2. builds each remaining person's free time: their shift, minus their break, minus every task already on their plate;
3. places the tasks earliest-deadline-first into those free windows, preferring people who cost the store least
   (associates before leads before the Store Manager, people already in the plan before new people, lighter
   workloads first);
4. counts, by simulation, how many tasks finish before their deadline.

The options built from this (reassign, defer, manager cover) are ranked by that simulated result and by how many
people the plan disturbs, so the recommended option changes when the roster or the task board changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.app.runtime.engine import (
    MIN,
    Analysis,
    _diff,
    assignee_window,
    employee,
    has_skill,
    iso,
    ms,
    roster_of,
    task_assignees,
)
from backend.app.runtime.format_util import fmt_time
from backend.app.runtime.state import RuntimeState

DEFAULT_TASK_MIN = 4
MIN_PROFICIENCY = 3
# Cost of pulling a person off their own job to help (store policy knobs, not scenario data).
ROLE_PENALTY = {"store_manager": 5, "shift_lead": 2}
MANAGER_ROLES = ("store_manager",)
LEAD_ROLES = ("store_manager", "shift_lead")


# ----------------------------------------------------------------------------------------------------------------
# Calendars
# ----------------------------------------------------------------------------------------------------------------
def role_penalty(state: RuntimeState, eid: str) -> int:
    return ROLE_PENALTY.get((employee(state, eid) or {}).get("role", ""), 0)


def name_of(state: RuntimeState, eid: str) -> str:
    return (employee(state, eid) or {}).get("display_name", eid)


def busy_blocks(state: RuntimeState, eid: str, ignore: set[str] | None = None) -> list[tuple[int, int]]:
    ignore = ignore or set()
    blocks: list[tuple[int, int]] = []
    for t in state.tasks:
        if t["status"] == "completed" or t["task_id"] in ignore or eid not in task_assignees(state, t):
            continue
        a0, a1 = assignee_window(state, t, eid)
        if a1 > a0:
            blocks.append((a0, a1))
    return blocks


def free_gaps(
    state: RuntimeState,
    eid: str,
    start: int,
    end: int,
    ignore: set[str] | None = None,
    extra_busy: list[tuple[int, int]] | None = None,
) -> list[tuple[int, int]]:
    """Windows inside [start, end] where `eid` is on shift, not on break and not already booked."""
    r = roster_of(state, eid)
    if not r or r.get("status") == "called_out":
        return []
    lo, hi = max(start, ms(r["planned_start"])), min(end, ms(r["planned_end"]))
    if hi <= lo:
        return []
    blocks = busy_blocks(state, eid, ignore) + list(extra_busy or [])
    if r.get("break_start") and r.get("break_end"):
        blocks.append((ms(r["break_start"]), ms(r["break_end"])))
    gaps: list[tuple[int, int]] = []
    cursor = lo
    for b0, b1 in sorted(blocks):
        if b1 <= cursor:
            continue
        if b0 > cursor:
            gaps.append((cursor, min(b0, hi)))
        cursor = max(cursor, b1)
        if cursor >= hi:
            break
    if cursor < hi:
        gaps.append((cursor, hi))
    return [g for g in gaps if g[1] > g[0]]


def first_slot(gaps: list[tuple[int, int]], need: int, earliest: int, latest: int) -> int | None:
    """Earliest start so that [start, start+need] sits in one gap, starts at/after `earliest` and ends by `latest`."""
    for g0, g1 in gaps:
        s = max(g0, earliest)
        if s + need <= min(g1, latest):
            return s
    return None


def booked_minutes(state: RuntimeState, eid: str, start: int, end: int, ignore: set[str] | None = None) -> int:
    total = 0
    for b0, b1 in busy_blocks(state, eid, ignore):
        total += max(0, min(b1, end) - max(b0, start))
    return total // MIN


def task_minutes(t: dict[str, Any]) -> int:
    m = (ms(t.get("planned_end_at")) - ms(t.get("planned_start_at"))) // MIN
    return int(m) if m > 0 else DEFAULT_TASK_MIN


def task_due(t: dict[str, Any]) -> int:
    return ms(t.get("due_at") or t.get("original_due_at"))


# ----------------------------------------------------------------------------------------------------------------
# Eligibility
# ----------------------------------------------------------------------------------------------------------------
def why_not(
    state: RuntimeState,
    eid: str,
    *,
    skill: str,
    now: int,
    protected: dict[str, int],
    roles: tuple[str, ...] | None,
    exclude_roles: tuple[str, ...],
) -> str | None:
    """Plain reason this person cannot be used, or None when they are eligible."""
    r = roster_of(state, eid)
    name = name_of(state, eid)
    role = (employee(state, eid) or {}).get("role", "")
    if not r:
        return f"{name} is not on the roster"
    if r.get("status") == "called_out":
        return f"{name} called out"
    if not (ms(r["planned_start"]) <= now < ms(r["planned_end"])):
        return f"{name} is not on shift"
    if eid in protected:
        return f"{name} is on the unloading crew until {fmt_time(iso(protected[eid]))}"
    if roles is not None and role not in roles:
        return f"{name} is outside this option"
    if role in exclude_roles:
        return f"{name} is a lead or manager (considered in the manager-cover option)"
    if not has_skill(state, eid, skill, MIN_PROFICIENCY, at_ms=now):
        return f"{name} is not qualified for pickups"
    return None


# ----------------------------------------------------------------------------------------------------------------
# Placement
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class Placement:
    task: dict[str, Any]
    eid: str
    start: int
    end: int
    lifted: list[dict[str, Any]] = field(default_factory=list)  # deferrable tasks moved out of the way for this one


@dataclass
class CoverPlan:
    placements: list[Placement] = field(default_factory=list)
    late: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    deferrals: list[tuple[dict[str, Any], str, int, int]] = field(default_factory=list)  # task, who, start, end

    @property
    def people(self) -> list[str]:
        return list(dict.fromkeys(p.eid for p in self.placements))


def plan_cover(
    state: RuntimeState,
    tasks: list[dict[str, Any]],
    *,
    now: int,
    protected: dict[str, int] | None = None,
    roles: tuple[str, ...] | None = None,
    exclude_roles: tuple[str, ...] = (),
    skill: str = "PICKUP",
    allow_defer: bool = False,
) -> CoverPlan:
    """Find a free, qualified person for each task (earliest deadline first) and simulate whether it is on time."""
    protected = protected or {}
    ignore = {t["task_id"] for t in tasks}
    plan = CoverPlan()
    roster_ids = [r["employee_id"] for r in state.snapshot["roster"]]
    eligible: list[str] = []
    for eid in roster_ids:
        reason = why_not(state, eid, skill=skill, now=now, protected=protected, roles=roles, exclude_roles=exclude_roles)
        if reason:
            if roles is None:  # explain exclusions once, for the plain-language "who was checked" line
                plan.skipped.append(reason)
        else:
            eligible.append(eid)
    extra: dict[str, list[tuple[int, int]]] = {e: [] for e in eligible}
    lifted_ids: dict[str, set[str]] = {e: set() for e in eligible}
    used: list[str] = []
    horizon = max((task_due(t) for t in tasks), default=now)
    for t in sorted(tasks, key=lambda x: (task_due(x), ms(x.get("planned_start_at")), x["task_id"])):
        need, due = task_minutes(t) * MIN, task_due(t)
        best: tuple[tuple, str, int, list[dict[str, Any]]] | None = None
        for eid in eligible:
            for lifting in ([False, True] if allow_defer else [False]):
                lifted: list[dict[str, Any]] = []
                skip = set(ignore) | lifted_ids[eid]
                if lifting:
                    lifted = [
                        x
                        for x in state.tasks
                        if x["status"] != "completed"
                        and x.get("is_deferrable")
                        and eid in task_assignees(state, x)
                        and x["task_id"] not in ignore
                        and x["task_id"] not in lifted_ids[eid]
                    ]
                    if not lifted:
                        continue
                    skip |= {x["task_id"] for x in lifted}
                gaps = free_gaps(state, eid, now, max(due, horizon), skip, extra[eid])
                s = first_slot(gaps, need, now, due)
                if s is None:
                    continue
                if lifting:
                    # The lifted tasks must still fit, after this pickup, before their own deadline.
                    trial = extra[eid] + [(s, s + need)]
                    relocated = True
                    for x in lifted:
                        xg = free_gaps(state, eid, now, task_due(x), skip, trial)
                        xs = first_slot(xg, task_minutes(x) * MIN, ms(x["planned_start_at"]), task_due(x))
                        if xs is None:
                            relocated = False
                            break
                        trial = trial + [(xs, xs + task_minutes(x) * MIN)]
                    if not relocated:
                        continue
                key = (
                    1 if lifting else 0,
                    role_penalty(state, eid),
                    0 if eid in used else 1,
                    booked_minutes(state, eid, now, due, skip),
                    s,
                    eid,
                )
                if best is None or key < best[0]:
                    best = (key, eid, s, lifted)
                break  # lifting variant only when the plain one failed
        if best is None:
            plan.late.append(t)
            continue
        _, eid, s, lifted = best
        extra[eid].append((s, s + need))
        for x in lifted:
            lifted_ids[eid].add(x["task_id"])
        plan.placements.append(Placement(t, eid, s, s + need, lifted))
        if eid not in used:
            used.append(eid)
    # Place every lifted task again, after the work that displaced it.
    for eid in eligible:
        for x in [y for y in state.tasks if y["task_id"] in lifted_ids[eid]]:
            xg = free_gaps(state, eid, now, task_due(x), ignore | lifted_ids[eid] - {x["task_id"]}, extra[eid])
            xs = first_slot(xg, task_minutes(x) * MIN, ms(x["planned_start_at"]), task_due(x))
            if xs is None:  # cannot happen (checked above) but never silently drop a task
                plan.late.append(x)
                continue
            extra[eid].append((xs, xs + task_minutes(x) * MIN))
            plan.deferrals.append((x, eid, xs, xs + task_minutes(x) * MIN))
    if roles is None:
        smallest = min((task_minutes(t) for t in tasks), default=DEFAULT_TASK_MIN) * MIN
        sole_picker: str | None = None
        if used and plan.placements and len({p.eid for p in plan.placements}) == 1:
            sole_picker = plan.placements[0].eid
        for eid in eligible:
            if eid in used:
                continue
            gaps = free_gaps(state, eid, now, horizon, ignore)
            if first_slot(gaps, smallest, now, horizon) is None:
                plan.skipped.append(f"{name_of(state, eid)} has no free time before the pickups are due")
            elif sole_picker and sole_picker != eid:
                who = name_of(state, sole_picker)
                n = len(plan.placements)
                plan.skipped.append(
                    f"{name_of(state, eid)} was free and qualified for pickups; "
                    f"{who} already covers all {n} at-risk pickups in one back-to-back block "
                    f"(the optimizer uses as few pickers as possible when one associate can meet every deadline)"
                )
            else:
                plan.skipped.append(f"{name_of(state, eid)} was free but not needed")
    return plan


# ----------------------------------------------------------------------------------------------------------------
# Alternatives for the late-truck situation
# ----------------------------------------------------------------------------------------------------------------
def _crew_until(state: RuntimeState, a: Analysis) -> dict[str, int]:
    end = ms(a.dock["planned_end_at"])
    return {c: end for c in a.crew}


def _joined(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _checked_line(state: RuntimeState, plan: CoverPlan, chosen: list[str]) -> str:
    n_roster = len(state.snapshot["roster"])
    bits = [f"Checked all {n_roster} people on the roster."]
    if chosen:
        bits.append(f"Used: {_joined([name_of(state, e) for e in chosen])}.")
    if plan.skipped:
        shown = plan.skipped[:6]
        extra = len(plan.skipped) - len(shown)
        bits.append("Not used: " + "; ".join(shown) + (f"; and {extra} more" if extra > 0 else "") + ".")
    return " ".join(bits)


@dataclass
class CoverContext:
    """What a cover option needs to know about the problem it is solving."""

    tasks: list[dict[str, Any]]
    total: int
    due_at: str
    protected: dict[str, int] = field(default_factory=dict)
    dock_conflict: bool = False
    late_minutes: int = 0
    dock_end: str | None = None
    conflict_person: str | None = None
    absent: str | None = None  # name of the person who called out


def _context_for_truck(state: RuntimeState, a: Analysis) -> CoverContext:
    return CoverContext(
        tasks=a.at_risk,
        total=len(a.pickups),
        due_at=a.due_at,
        protected=_crew_until(state, a),
        dock_conflict=bool(a.conflict_task and a.conflict_task["task_id"] == a.scenario["trigger"]["task_id"]),
        late_minutes=a.late_minutes,
        dock_end=a.dock["planned_end_at"],
        conflict_person=a.conflict_person,
    )


def _cover_option(
    state: RuntimeState,
    cx: CoverContext,
    *,
    aid: str,
    now: int,
    roles: tuple[str, ...] | None,
    exclude_roles: tuple[str, ...],
    allow_defer: bool = False,
) -> dict | None:
    total = cx.total
    due = fmt_time(cx.due_at)
    plan = plan_cover(
        state,
        cx.tasks,
        now=now,
        protected=cx.protected,
        roles=roles,
        exclude_roles=exclude_roles,
        allow_defer=allow_defer,
    )
    if not plan.placements:
        return None
    conflict_dock = cx.dock_conflict
    diffs: list[dict] = []
    for pl in plan.placements:
        who = name_of(state, pl.eid)
        was = name_of(state, pl.task.get("assigned_to") or "")
        diffs.append(
            _diff(
                state,
                pl.task,
                "reassigned",
                {"who": pl.eid, "start": pl.start, "end": pl.end},
                f"{who} is free {fmt_time(iso(pl.start))}-{fmt_time(iso(pl.end))} and qualified"
                + (f"; {was} stays on the unload crew" if conflict_dock else ""),
                True,
            )
        )
    for x, who, s, e in plan.deferrals:
        diffs.append(_diff(state, x, "deferred", {"who": who, "start": s, "end": e}, "Deferrable task moved to make room", False))
    met = total - len(plan.late)
    people = plan.people
    names = [name_of(state, e) for e in people]
    manager_option = roles is not None
    n = len(plan.placements)
    losers = {p.task.get("assigned_to") for p in plan.placements if p.task.get("assigned_to")}
    affected = set(people) | losers | {w for _, w, _, _ in plan.deferrals}
    if manager_option:
        name = f"{_joined(names)} covers the {n} open pickups"
        summary = "Pulls the Store Manager onto the floor."
    else:
        name = f"Reassign {n} pickups to {_joined(names)}"
        verb = "is" if len(names) == 1 else "are"
        if conflict_dock:
            who_conflict = name_of(state, cx.conflict_person or "")
            summary = (
                f"The truck arrived {cx.late_minutes} min late, so unloading runs through {fmt_time(cx.dock_end)}. "
                f"The optimizer keeps {who_conflict} on the unload crew in that window. "
                f"{_joined(names)} {verb} free and qualified for pickups."
            )
        elif cx.absent:
            summary = f"{cx.absent} called out. {_joined(names)} {verb} free and qualified, so every pickup keeps its deadline." + (
                " A deferrable task moves to make room." if plan.deferrals else ""
            )
        else:
            summary = f"{_joined(names)} {verb} free and qualified, so {name_of(state, cx.conflict_person or '')} keeps the current task."
    reasons = [
        {"code": "DEADLINE_MET", "text": f"All {total} pickups finish before {due}." if met == total else f"{met} of {total} pickups finish before {due}."},
        {"code": "STAFF_CHECKED", "text": _checked_line(state, plan, people)},
    ]
    if cx.absent:
        reasons.insert(1, {"code": "CALL_OUT", "text": f"{cx.absent} called out; their {len(cx.tasks)} open pickups need a new owner."})
    if conflict_dock:
        reasons.insert(1, {"code": "LATE_TRUCK", "text": f"Inbound arrived {cx.late_minutes} min late; unload window shifted to the pickup peak."})
        reasons.insert(
            2,
            {
                "code": "CREW_PROTECTED",
                "text": "Unload crew stays scheduled on the dock until unloading finishes; those hours are not available for pickups.",
            },
        )
    chips = [{"label": f"{met} of {total} on time", "tone": "ok" if met == total else "risk"}]
    chips.append({"label": "Dock crew protected" if conflict_dock else f"{len(affected)} {'person' if len(affected) == 1 else 'people'} affected", "tone": "ok" if conflict_dock else "neutral"})
    return {
        "alternative_id": aid,
        "kind": "feasible",
        "name": name,
        "summary": summary,
        "impact_chips": chips,
        "methods": ["optimisation", "sop"],
        "diffs": diffs,
        "impact": [],
        "reason_codes": reasons,
        "on_time": {"met": met, "total": total},
        "_rank": {
            "late": len(plan.late),
            "penalty": sum(role_penalty(state, e) for e in people),
            "people": len(affected),
            "moves": len(diffs),
        },
    }


def _defer_option(state: RuntimeState, a: Analysis, *, now: int) -> dict | None:
    """Free the at-risk picker's own calendar by deferring deferrable tasks that overlap their pickups."""
    total = len(a.pickups)
    dock_id = a.scenario["trigger"]["task_id"]
    at_risk_ids = {p["task_id"] for p in a.at_risk}
    by_person: dict[str, dict[str, Any]] = {}
    for p in a.at_risk:
        for who in task_assignees(state, p):
            p0, p1 = assignee_window(state, p, who)
            clashes = [
                o
                for o in state.tasks
                if o["task_id"] not in at_risk_ids
                and o["bucket_id"] != a.scenario["pickup_bucket"]
                and o["status"] != "completed"
                and who in task_assignees(state, o)
                and p0 < assignee_window(state, o, who)[1]
                and assignee_window(state, o, who)[0] < p1
            ]
            if not clashes:
                continue
            slot = by_person.setdefault(who, {"pickups": [], "clashes": {}})
            slot["pickups"].append(p)
            for c in clashes:
                slot["clashes"][c["task_id"]] = c
            break
    if not by_person:
        return None
    diffs: list[dict] = []
    late = 0
    first_new: int | None = None
    titles: list[str] = []
    for who, info in by_person.items():
        clashes = list(info["clashes"].values())
        if any(c["task_id"] == dock_id or who in a.crew or not c.get("is_deferrable") for c in clashes):
            return None
        mine = {p["task_id"] for p in info["pickups"]}
        skip = {c["task_id"] for c in clashes} | mine
        extra: list[tuple[int, int]] = []
        for p in sorted(info["pickups"], key=task_due):
            need, due = task_minutes(p) * MIN, task_due(p)
            w0, w1 = assignee_window(state, p, who)
            gaps = free_gaps(state, who, now, due, skip, extra)
            keep = w1 > w0 and first_slot(gaps, w1 - w0, w0, due) == w0  # original slot is free once the clash moves
            s = w0 if keep else first_slot(gaps, need, now, due)
            if s is None:
                late += 1
                continue
            e = w1 if keep else s + need
            extra.append((s, e))
            changed = (s, e) != (w0, w1)
            diffs.append(_diff(state, p, "moved_up", {"start": s, "end": e} if changed else {}, f"Picked before {', '.join(c['title'].lower() for c in clashes)}", True))
        for c in sorted(clashes, key=lambda x: ms(x["planned_start_at"])):
            dur = task_minutes(c) * MIN
            xg = free_gaps(state, who, now, task_due(c), skip, extra)
            xs = first_slot(xg, dur, ms(c["planned_start_at"]), task_due(c))
            if xs is None:
                return None
            extra.append((xs, xs + dur))
            diffs.append(_diff(state, c, "deferred", {"start": xs, "end": xs + dur}, "Deferrable task", False))
            titles.append(c["title"].lower())
            first_new = xs if first_new is None else min(first_new, xs)
    people = [name_of(state, w) for w in by_person]
    n = len(a.at_risk)
    return {
        "alternative_id": "ALT-DEFER",
        "kind": "feasible",
        "name": f"Defer {_joined(list(dict.fromkeys(titles)))} until {fmt_time(iso(first_new or now))}",
        "summary": f"{_joined(people)} picks the {n} open orders first.",
        "impact_chips": [
            {"label": f"{total - late} of {total} on time", "tone": "ok" if late == 0 else "risk"},
            {"label": f"{len(by_person)} {'person' if len(by_person) == 1 else 'people'} affected", "tone": "neutral"},
        ],
        "methods": ["optimisation", "sop"],
        "diffs": diffs,
        "impact": [],
        "reason_codes": [
            {"code": "DEADLINE_MET", "text": f"All {total} pickups finish before {fmt_time(a.due_at)}." if late == 0 else f"{total - late} of {total} pickups finish before {fmt_time(a.due_at)}."},
            {"code": "CREW_PROTECTED", "text": "Unload crew remains on the dock in the optimized schedule."},
            {"code": "DEFERRABLE", "text": f"{_joined(list(dict.fromkeys(titles))).capitalize()} can wait and still finishes before its own deadline."},
        ],
        "on_time": {"met": total - late, "total": total},
        "_rank": {"late": late, "penalty": 0, "people": len(by_person), "moves": len(diffs)},
    }


def rank_key(alt: dict, constraints: list[str]) -> tuple:
    r = alt["_rank"]
    if "min_moves" in constraints:
        return (r["late"], r["moves"], r["people"], r["penalty"], alt["alternative_id"])
    return (r["late"], r["penalty"], r["people"], r["moves"], alt["alternative_id"])


def _rank_and_mark(options: list[dict], baseline_late: int, constraints: list[str]) -> list[dict]:
    usable = [o for o in options if o["kind"] != "infeasible"]
    best = min(usable, key=lambda o: rank_key(o, constraints), default=None)
    if best and best["_rank"]["late"] < baseline_late:
        best["kind"] = "recommended"
    return options


def generate_alternatives(state: RuntimeState, a: Analysis, constraints: list[str]) -> list[dict]:
    """Every workable option for the late-truck situation, computed from the roster and task board."""
    if not a.at_risk:
        return []
    now = max(state.logical_ms(), ms(a.scenario["event_at"]))
    cx = _context_for_truck(state, a)
    options: list[dict] = []
    reassign = _cover_option(state, cx, aid="ALT-REASSIGN", now=now, roles=None, exclude_roles=LEAD_ROLES)
    if reassign:
        options.append(reassign)
    defer = _defer_option(state, a, now=now)
    if defer:
        if "no_defer_floor" in constraints:
            defer["kind"] = "infeasible"
            defer["infeasible_reason"] = "You asked not to defer floor tasks."
        options.append(defer)
    if "manager_off_floor" not in constraints:
        manager = _cover_option(state, cx, aid="ALT-MANAGER", now=now, roles=MANAGER_ROLES, exclude_roles=())
        if manager:
            options.append(manager)
    return _rank_and_mark(options, len(a.at_risk), constraints)


def generate_callout_alternatives(
    state: RuntimeState,
    tasks: list[dict[str, Any]],
    *,
    absent_eid: str,
    total: int,
    due_at: str,
    now: int,
    constraints: list[str],
) -> list[dict]:
    """Options when a person calls out and their open pickups need new owners (same allocator as the late truck)."""
    cx = CoverContext(tasks=tasks, total=total, due_at=due_at, absent=name_of(state, absent_eid))
    options: list[dict] = []
    # Associates, making room by deferring a deferrable task if that is the only way they can fit the work in.
    team = _cover_option(state, cx, aid="ALT-REASSIGN", now=now, roles=None, exclude_roles=LEAD_ROLES, allow_defer=True)
    if team:
        options.append(team)
    # Lead or manager only (policy lets the lead keep the floor clear with `manager_off_floor`).
    if "manager_off_floor" not in constraints:
        lead = _cover_option(state, cx, aid="ALT-LEAD", now=now, roles=LEAD_ROLES, exclude_roles=())
        if lead:
            lead["summary"] = "Pulls a lead or the Store Manager onto the floor."
            options.append(lead)
    return _rank_and_mark(options, len(tasks), constraints)
