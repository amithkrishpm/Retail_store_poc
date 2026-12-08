"""Blocker-driven replanning (store-manager-style option ladders)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from backend.app.runtime.engine import (
    MIN,
    _diff,
    employee,
    has_skill,
    iso,
    ms,
    on_shift_at,
    overlaps,
    person,
    roster_of,
    task,
    task_assignees,
)
from backend.app.runtime.format_util import fmt_time
from backend.app.runtime.state import RuntimeState

PICKUP_MIN = 4
BACKROOM_SEARCH_MIN = 5
MISLOC_SEARCH_MIN = 3
TRUCK_PRIORITY_MIN = 3
RUNNER_COLLECT_MIN = 5
SAFETY_GUARD_MIN = 10
SAFETY_CLEAN_MIN = 15
HIGH_VALUE_USD = 200.0
TIGHT_BEFORE_DUE_MIN = 20
MIN_PICKUP_PROF = 3

REASON_DB = {
    "item_not_found": "item_not_found",
    "item_damaged": "item_damaged",
    "wrong_location": "wrong_location",
    "equipment": "equipment_down",
    "safety": "safety_hazard",
    "other": "other",
}

SKU_RE = re.compile(r"\(([A-Z0-9][A-Z0-9-]+)\)")


@dataclass
class BlockerAnalysis:
    situation: dict[str, Any]
    blocked: dict[str, Any]
    blocker: dict[str, Any]
    reason_code: str
    sku: str | None
    product_title: str | None
    unit_price: float
    order_label: str | None
    crew: set[str] = field(default_factory=set)
    pickup_total: int = 8
    tried: list[str] = field(default_factory=list)


def db_blocker_type(reason_code: str) -> str:
    return REASON_DB.get(reason_code, "other")


def _pickup_bucket(state: RuntimeState) -> str:
    sc = state.scenarios.get("scenarios", [{}])[0]
    return sc.get("pickup_bucket", "BKT-PICKUP")


def _dock_task(state: RuntimeState) -> dict[str, Any] | None:
    sc = state.scenarios.get("scenarios", [{}])[0]
    tid = (sc.get("trigger") or {}).get("task_id")
    return task(state, tid) if tid else None


def _sku_from_task(t: dict[str, Any]) -> tuple[str | None, str | None]:
    m = SKU_RE.search(t.get("description") or "")
    if not m:
        return None, None
    sku = m.group(1)
    title = (t.get("description") or "").split("(")[0].replace("Pick", "").strip(" 1x").strip()
    return sku, title


def _inventory_rows(state: RuntimeState, sku: str) -> list[dict[str, Any]]:
    return [r for r in state.snapshot.get("inventory", []) if r["sku"] == sku]


def _sellable_backroom(state: RuntimeState, sku: str) -> int:
    return sum(int(r.get("backroom_sellable") or 0) for r in _inventory_rows(state, sku))


def _sellable_floor(state: RuntimeState, sku: str) -> int:
    return sum(int(r.get("floor_sellable") or 0) for r in _inventory_rows(state, sku))


def _unit_price(state: RuntimeState, sku: str) -> float:
    rows = _inventory_rows(state, sku)
    if rows and rows[0].get("retail_price") is not None:
        return float(rows[0]["retail_price"])
    return 0.0


def _inbound_for_sku(state: RuntimeState, sku: str) -> list[dict[str, Any]]:
    out = []
    for line in state.snapshot.get("shipment_lines", []):
        if line.get("sku") != sku:
            continue
        if line.get("header_status") not in ("in_transit", "arrived"):
            continue
        if line.get("line_status") != "expected":
            continue
        units = int(line.get("base_units_expected") or 0)
        if units > 0:
            out.append(line)
    return out


def substitute_skus_for_sku(state: RuntimeState, sku: str) -> list[str]:
    """Public alias: same SKUs offered for item_not_found substitute plans."""
    return _substitute_skus(state, sku)


def _substitute_skus(state: RuntimeState, sku: str) -> list[str]:
    rows = _inventory_rows(state, sku)
    if not rows:
        return []
    ref = rows[0]
    style = ref.get("parent_style")
    if not style:
        return []
    brand, dept, price = ref.get("brand_name"), ref.get("department"), ref.get("retail_price")
    out: list[str] = []
    for r in state.snapshot.get("inventory", []):
        if r["sku"] == sku:
            continue
        if r.get("parent_style") != style:
            continue
        if brand and r.get("brand_name") != brand:
            continue
        if dept and r.get("department") != dept:
            continue
        if price is not None and r.get("retail_price") != price:
            continue
        atp = int(r.get("available_to_promise") or r.get("sellable_on_hand") or 0)
        if atp >= 1:
            out.append(r["sku"])
    return out


def _on_break(state: RuntimeState, eid: str, t0: int, t1: int) -> bool:
    r = roster_of(state, eid)
    if not r:
        return True
    bs, be = r.get("break_start"), r.get("break_end")
    if not bs or not be:
        return False
    return overlaps(t0, t1, ms(bs), ms(be))


def _manager_ids(state: RuntimeState) -> set[str]:
    return {e["employee_id"] for e in state.snapshot["employees"] if e.get("role") == "store_manager"}


def _role_penalty(state: RuntimeState, eid: str) -> int:
    e = employee(state, eid) or {}
    role = e.get("role", "")
    if role == "store_manager":
        return 5
    if role in ("shift_lead",):
        return 2
    return 0


def _busy_blocks(state: RuntimeState, eid: str) -> list[tuple[int, int]]:
    blocks: list[tuple[int, int]] = []
    for t in state.tasks:
        if t["status"] == "completed":
            continue
        if eid not in task_assignees(state, t):
            continue
        s, e = t.get("planned_start_at"), t.get("planned_end_at")
        if s and e:
            blocks.append((ms(s), ms(e)))
    blocks.sort()
    return blocks


def _first_gap(state: RuntimeState, eid: str, need_min: int, earliest: int, latest: int) -> int | None:
    if not on_shift_at(state, eid, earliest) or not on_shift_at(state, eid, latest):
        return None
    if _on_break(state, eid, earliest, earliest + need_min * MIN):
        return None
    cursor = earliest
    for b0, b1 in _busy_blocks(state, eid):
        if b1 <= cursor:
            continue
        if b0 - cursor >= need_min * MIN and cursor + need_min * MIN <= latest:
            if not _on_break(state, eid, cursor, cursor + need_min * MIN):
                return cursor
        cursor = max(cursor, b1)
        if cursor + need_min * MIN > latest:
            return None
    if cursor + need_min * MIN <= latest and not _on_break(state, eid, cursor, cursor + need_min * MIN):
        return cursor
    return None


def find_helpers(
    state: RuntimeState,
    analysis: BlockerAnalysis,
    *,
    skill: str,
    minutes: int,
    earliest: int,
    latest: int,
    min_prof: int = MIN_PICKUP_PROF,
    exclude: set[str] | None = None,
    constraints: list[str] | None = None,
) -> list[tuple[str, int]]:
    constraints = constraints or []
    exclude = exclude or set()
    exclude |= analysis.crew
    candidates: list[tuple[str, int, int, int]] = []
    now = state.logical_ms()
    for r in state.snapshot["roster"]:
        eid = r["employee_id"]
        if eid in exclude:
            continue
        if "manager_off_floor" in constraints and eid in _manager_ids(state):
            continue
        if not has_skill(state, eid, skill, min_prof, at_ms=now):
            continue
        gap = _first_gap(state, eid, minutes, max(earliest, now), latest)
        if gap is None:
            continue
        finish = gap + minutes * MIN
        candidates.append((eid, finish, _role_penalty(state, eid), len(_busy_blocks(state, eid))))
    candidates.sort(key=lambda x: (x[1], x[2], x[3], x[0]))
    return [(c[0], c[1]) for c in candidates]


def load_blocker_analysis(state: RuntimeState, situation_id: str) -> BlockerAnalysis | None:
    sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
    if not sit or sit.get("type") != "task_blocker":
        return None
    data = sit.get("data") or {}
    tid = data.get("task_id")
    blocked = task(state, tid) if tid else None
    if not blocked:
        return None
    blocker = next((b for b in state.blockers if b.get("situation_id") == situation_id), None)
    if not blocker:
        blocker = {"reason_code": "other", "note": "", "reported_by": blocked.get("assigned_to")}
    reason = blocker.get("reason_code", "other")
    sku, ptitle = _sku_from_task(blocked)
    dock = _dock_task(state)
    crew = set(task_assignees(state, dock)) if dock else set()
    bucket = _pickup_bucket(state)
    pickup_total = len([t for t in state.tasks if t["bucket_id"] == bucket and t["status"] != "completed"])
    tried = list((data.get("tried_options") or []))
    order_label = None
    for p in state.snapshot.get("pickups", []):
        if str(p.get("fulfillment_order_id")) == str(blocked.get("source_reference_id")):
            order_label = p.get("order_name")
            break
    if not order_label and "#" in blocked.get("title", ""):
        order_label = blocked["title"].split("#")[-1].strip()
        order_label = f"#{order_label}" if order_label else None
    return BlockerAnalysis(
        situation=sit,
        blocked=blocked,
        blocker=blocker,
        reason_code=reason,
        sku=sku,
        product_title=ptitle,
        unit_price=_unit_price(state, sku) if sku else 0.0,
        order_label=order_label,
        crew=crew,
        pickup_total=pickup_total,
        tried=tried,
    )


def _pickup_met_count(state: RuntimeState, diffs: list[dict], blocked_id: str) -> tuple[int, int]:
    bucket = _pickup_bucket(state)
    pickups = [t for t in state.tasks if t["bucket_id"] == bucket and t["status"] != "completed"]
    total = len(pickups)
    met = 0
    due_by_task = {d["task_id"]: ms(d["original_due_at"]) for d in diffs if d.get("original_due_at")}
    end_by_task = {d["task_id"]: ms(d["end_after"]) for d in diffs if d.get("end_after")}
    for p in pickups:
        tid = p["task_id"]
        due = due_by_task.get(tid, ms(p["original_due_at"]))
        end = end_by_task.get(tid, ms(p["planned_end_at"]))
        if end <= due:
            met += 1
    return met, total


def _alt_shell(aid: str, kind: str, name: str, summary: str, diffs: list[dict], *, met: int, total: int, extra: dict | None = None) -> dict:
    alt = {
        "alternative_id": aid,
        "kind": kind,
        "name": name,
        "summary": summary,
        "impact_chips": [{"label": f"{met} of {total} on time", "tone": "ok" if met == total else "risk"}],
        "methods": ["rules", "sop"],
        "diffs": diffs,
        "impact": [],
        "reason_codes": [],
        "on_time": {"met": met, "total": total},
        "actions": [],
        "assumptions": [],
        "requires_role": None,
        "infeasible_reason": None,
    }
    if extra:
        alt.update(extra)
    return alt


def _apply_diff_timing(state: RuntimeState, t: dict, who: str, start: int, end: int, change: str, reason: str) -> dict:
    return _diff(state, t, change, {"who": who, "start": start, "end": end}, reason, change in ("reassigned", "moved_up"))


def _spillover_reassigns(
    state: RuntimeState,
    analysis: BlockerAnalysis,
    assignee: str,
    busy_from: int,
    busy_until: int,
    constraints: list[str],
    diffs: list[dict],
) -> None:
    bucket = _pickup_bucket(state)
    for t in state.tasks:
        if t["task_id"] == analysis.blocked["task_id"]:
            continue
        if t["bucket_id"] != bucket or t["status"] == "completed":
            continue
        if assignee not in task_assignees(state, t):
            continue
        ts, te = ms(t["planned_start_at"]), ms(t["planned_end_at"])
        if ts < busy_until and te > busy_from:
            due = ms(t["original_due_at"])
            helpers = find_helpers(
                state,
                analysis,
                skill="PICKUP",
                minutes=PICKUP_MIN,
                earliest=busy_from,
                latest=due,
                exclude={assignee},
                constraints=constraints,
            )
            if not helpers:
                continue
            h, finish = helpers[0]
            start = max(busy_from, state.logical_ms())
            diffs.append(
                _apply_diff_timing(
                    state,
                    t,
                    h,
                    start,
                    start + PICKUP_MIN * MIN,
                    "reassigned",
                    f"Cover while {employee(state, assignee)['display_name']} handles the blocker",
                )
            )


def _option_backroom(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> dict | None:
    sku = analysis.sku
    if not sku:
        return None
    if "backroom_checked" in constraints or "backroom checked" in (analysis.blocker.get("note") or "").lower():
        return _alt_shell(
            "ALT-BACKROOM",
            "infeasible",
            "Search the backroom, then pick",
            "Associate already checked the backroom.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": "Backroom already searched per note or constraint."},
        )
    back = _sellable_backroom(state, sku)
    if back < 1:
        return _alt_shell(
            "ALT-BACKROOM",
            "infeasible",
            "Search the backroom, then pick",
            "No backroom units on the books.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": "Backroom sellable is 0 in inventory."},
        )
    blocked = analysis.blocked
    due = ms(blocked["original_due_at"])
    now = state.logical_ms()
    need = BACKROOM_SEARCH_MIN + PICKUP_MIN
    reporter = analysis.blocker.get("reported_by") or blocked.get("assigned_to")
    searcher = reporter
    start = _first_gap(state, reporter, need, now, due) if reporter else None
    if start is None:
        helpers = find_helpers(state, analysis, skill="PICKUP", minutes=need, earliest=now, latest=due, constraints=constraints)
        if not helpers:
            return _alt_shell(
                "ALT-BACKROOM",
                "infeasible",
                "Search the backroom, then pick",
                "Nobody free before the customer promise.",
                [],
                met=0,
                total=analysis.pickup_total,
                extra={"infeasible_reason": f"Needs {need} min; no qualified gap before {fmt_time(blocked['original_due_at'])}."},
            )
        searcher, finish = helpers[0]
        start = finish - need * MIN
    else:
        finish = start + need * MIN
    if finish > due:
        return _alt_shell(
            "ALT-BACKROOM",
            "infeasible",
            "Search the backroom, then pick",
            "Not enough time before the customer arrives.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": f"Needs {need} min; only {(due - now) // MIN} min left."},
        )
    diffs = [
        _apply_diff_timing(
            state,
            blocked,
            searcher,
            start,
            finish,
            "reassigned" if searcher != blocked.get("assigned_to") else "moved_up",
            f"5-min backroom search (book shows {back} unit) then stage {order_label(analysis)}",
        )
    ]
    _spillover_reassigns(state, analysis, searcher, start, finish, constraints, diffs)
    met, total = _pickup_met_count(state, diffs, blocked["task_id"])
    name = employee(state, searcher) or {}
    return _alt_shell(
        "ALT-BACKROOM",
        "feasible",
        "Search the backroom, then pick",
        f"{name.get('display_name', searcher)} searches stockroom then stages {order_label(analysis)} by {fmt_time(iso(finish))}.",
        diffs,
        met=met,
        total=total,
        extra={"assumptions": ["Backroom has not been searched yet."], "sop_refs": ["SOP-PU-002"]},
    )


def order_label(analysis: BlockerAnalysis) -> str:
    return analysis.order_label or "the order"


def _option_truck(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> dict | None:
    sku = analysis.sku
    if not sku:
        return None
    lines = _inbound_for_sku(state, sku)
    if not lines:
        return _alt_shell(
            "ALT-TRUCK",
            "infeasible",
            "Pull from the inbound truck",
            "No inbound supply for this SKU.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": "No open ASN line for this SKU."},
        )
    dock = _dock_task(state)
    blocked = analysis.blocked
    due = ms(blocked["original_due_at"])
    now = state.logical_ms()
    dock_end = ms(dock["planned_end_at"]) if dock else now + 30 * MIN
    new_dock_end = dock_end + TRUCK_PRIORITY_MIN * MIN
    collect_start = new_dock_end
    pick_end = collect_start + (RUNNER_COLLECT_MIN + PICKUP_MIN) * MIN
    if pick_end > due:
        return _alt_shell(
            "ALT-TRUCK",
            "infeasible",
            "Pull from the inbound truck",
            "Cannot reach staging before the customer promise.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": f"Would finish {fmt_time(iso(pick_end))}, after {fmt_time(blocked['original_due_at'])}."},
        )
    helpers = find_helpers(
        state,
        analysis,
        skill="PICKUP",
        minutes=RUNNER_COLLECT_MIN + PICKUP_MIN,
        earliest=collect_start,
        latest=due,
        constraints=constraints,
    )
    if not helpers:
        return _alt_shell(
            "ALT-TRUCK",
            "infeasible",
            "Pull from the inbound truck",
            "No runner free after priority scan.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": "No qualified runner after dock priority scan."},
        )
    runner, _ = helpers[0]
    diffs: list[dict] = []
    if dock:
        lead = dock.get("assigned_to") or next(iter(analysis.crew), runner)
        diffs.append(
            _apply_diff_timing(
                state,
                dock,
                lead,
                ms(dock["planned_start_at"]),
                new_dock_end,
                "moved_up",
                f"Priority-scan {sku} case before put-away (+{TRUCK_PRIORITY_MIN} min)",
            )
        )
    diffs.append(
        _apply_diff_timing(
            state,
            blocked,
            runner,
            collect_start,
            pick_end,
            "reassigned",
            f"Collect {analysis.product_title or sku} from dock after priority scan",
        )
    )
    met, total = _pickup_met_count(state, diffs, blocked["task_id"])
    ship = lines[0].get("shipment_nbr", "inbound")
    return _alt_shell(
        "ALT-TRUCK",
        "feasible",
        "Pull from the inbound truck",
        f"Priority-scan on {ship}, then {employee(state, runner)['display_name']} stages by {fmt_time(iso(pick_end))}.",
        diffs,
        met=met,
        total=total,
        extra={"assumptions": ["The case is reachable on the trailer."], "sop_refs": ["SOP-RCV-001"]},
    )


def _option_substitute(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> dict | None:
    if "customer_unreachable" in constraints:
        return None
    sku = analysis.sku
    if not sku:
        return None
    alts = _substitute_skus(state, sku)
    if not alts:
        return None
    blocked = analysis.blocked
    due = ms(blocked["original_due_at"])
    who = blocked.get("assigned_to")
    start = max(state.logical_ms(), ms(blocked["planned_start_at"]))
    end = start + PICKUP_MIN * MIN
    if end > due:
        return _alt_shell(
            "ALT-SUBSTITUTE",
            "infeasible",
            "Offer a same-model substitute",
            "No time to wait for customer reply.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": "Pickup window too tight for customer approval."},
        )
    sub = alts[0]
    diffs = [_apply_diff_timing(state, blocked, who, start, end, "moved_up", f"Pick substitute {sub} pending customer OK")]
    met, total = _pickup_met_count(state, diffs, blocked["task_id"])
    return _alt_shell(
        "ALT-SUBSTITUTE",
        "feasible",
        "Offer a same-model substitute",
        f"Text the customer to approve {sub}; pick only after they agree (SOP-PU-002).",
        diffs,
        met=met,
        total=total,
        extra={
            "actions": [{"type": "substitute_offer", "sku": sub, "order": order_label(analysis)}],
            "assumptions": ["Customer reaches their phone."],
        },
    )


def _option_customer(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> dict:
    if "customer_unreachable" in constraints:
        return _alt_shell(
            "ALT-CUSTOMER",
            "infeasible",
            "Tell the customer now",
            "Lead marked customer unreachable.",
            [],
            met=0,
            total=analysis.pickup_total,
            extra={"infeasible_reason": "customer_unreachable constraint."},
        )
    blocked = analysis.blocked
    dock = _dock_task(state)
    ready = ms(dock["planned_end_at"]) + 35 * MIN if dock else ms(blocked["original_due_at"]) + 40 * MIN
    msg = f"{order_label(analysis)}: we are locating your item; estimated ready {fmt_time(iso(ready))}. Reply CANCEL to refund."
    diffs = [
        _apply_diff_timing(
            state,
            blocked,
            blocked.get("assigned_to"),
            ready - PICKUP_MIN * MIN,
            ready,
            "moved_up",
            "Customer notified of revised ready time",
        )
    ]
    met, total = _pickup_met_count(state, diffs, blocked["task_id"])
    extra: dict[str, Any] = {
        "actions": [{"type": "customer_message", "text": msg}],
        "requires_role": "shift_lead",
    }
    if analysis.unit_price >= HIGH_VALUE_USD:
        extra["actions"].append({"type": "customer_refund_request", "order": order_label(analysis)})
        extra["requires_role"] = "store_manager"
    return _alt_shell(
        "ALT-CUSTOMER",
        "feasible",
        "Tell the customer now",
        f"Honest ready time {fmt_time(iso(ready))}; {met} of {total} pickups still on the original promise.",
        diffs,
        met=met,
        total=total,
        extra=extra,
    )


def _option_baseline(state: RuntimeState, analysis: BlockerAnalysis) -> dict:
    blocked = analysis.blocked
    exposure = analysis.unit_price
    met = max(0, analysis.pickup_total - 1)
    return _alt_shell(
        "ALT-BASELINE",
        "baseline",
        "If we do nothing",
        f"Customer arrives with no item; exposure about ${exposure:.0f}.",
        [],
        met=met,
        total=analysis.pickup_total,
        extra={"reason_codes": [{"code": "UNRESOLVED_BLOCKER", "text": f"{blocked['title']} stays blocked."}]},
    )


def _item_ladder(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> list[dict]:
    opts = [
        _option_backroom(state, analysis, constraints),
        _option_truck(state, analysis, constraints),
        _option_substitute(state, analysis, constraints),
        _option_customer(state, analysis, constraints),
        _option_baseline(state, analysis),
    ]
    return [o for o in opts if o]


def _rank_alternatives(alts: list[dict], tried: list[str]) -> tuple[list[dict], str]:
    ladder = ["ALT-BACKROOM", "ALT-TRUCK", "ALT-SUBSTITUTE", "ALT-CUSTOMER", "ALT-REASSIGN", "ALT-EQUIP", "ALT-DEFER"]
    skip = set(tried)
    by_id = {a["alternative_id"]: dict(a) for a in alts}
    recommended_id = "ALT-BASELINE"
    for aid in ladder:
        if aid in skip:
            continue
        cand = by_id.get(aid)
        if cand and cand.get("kind") == "feasible":
            cand["kind"] = "recommended"
            recommended_id = aid
            break
    if recommended_id == "ALT-BASELINE":
        for aid, cand in by_id.items():
            if cand.get("kind") == "feasible" and aid not in skip:
                cand["kind"] = "recommended"
                recommended_id = aid
                break
    out = list(by_id.values())
    order = {"recommended": 0, "feasible": 1, "baseline": 2, "infeasible": 3}
    out.sort(key=lambda x: (order.get(x["kind"], 9), x["alternative_id"]))
    return out, recommended_id


def _generic_ladder(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> list[dict]:
    blocked = analysis.blocked
    due = ms(blocked["original_due_at"])
    now = state.logical_ms()
    dur = int(blocked.get("estimated_duration_minutes") or PICKUP_MIN)
    helpers = find_helpers(state, analysis, skill="PICKUP", minutes=dur, earliest=now, latest=due, constraints=constraints)
    alts: list[dict] = []
    if helpers:
        h, finish = helpers[0]
        start = finish - dur * MIN
        diffs = [
            _apply_diff_timing(state, blocked, h, start, finish, "reassigned", "Reassign to a qualified associate who is free")
        ]
        met, total = _pickup_met_count(state, diffs, blocked["task_id"])
        alts.append(
            _alt_shell(
                "ALT-REASSIGN",
                "feasible",
                "Reassign the task",
                f"{employee(state, h)['display_name']} takes over before {fmt_time(blocked['original_due_at'])}.",
                diffs,
                met=met,
                total=total,
            )
        )
    if blocked.get("is_deferrable") and due > now + dur * MIN:
        start = due - dur * MIN
        diffs = [_apply_diff_timing(state, blocked, blocked.get("assigned_to"), start, due, "deferred", "Defer within its own deadline")]
        met, total = _pickup_met_count(state, diffs, blocked["task_id"])
        alts.append(
            _alt_shell(
                "ALT-DEFER",
                "feasible",
                "Defer until later today",
                "Complete after higher-priority customer work.",
                diffs,
                met=met,
                total=total,
            )
        )
    alts.append(_option_baseline(state, analysis))
    return alts


def _safety_ladder(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> list[dict]:
    blocked = analysis.blocked
    zone = blocked.get("zone_id", "the area")
    note = (analysis.blocker.get("note") or "").lower()
    diffs: list[dict] = []
    now = state.logical_ms()
    reporter = analysis.blocker.get("reported_by") or blocked.get("assigned_to")
    if reporter:
        diffs.append(
            _apply_diff_timing(
                state,
                blocked,
                reporter,
                now,
                now + SAFETY_GUARD_MIN * MIN,
                "moved_up",
                f"Guard and cone off {zone}; do not clean unless trained",
            )
        )
    helpers = find_helpers(
        state,
        analysis,
        skill="PICKUP",
        minutes=SAFETY_CLEAN_MIN,
        earliest=now + SAFETY_GUARD_MIN * MIN,
        latest=now + 120 * MIN,
        constraints=constraints,
    )
    actions = [{"type": "zone_hold", "zone_id": zone}, {"type": "notify", "role": "store_manager", "reason": "safety blocker"}]
    if "hurt" in note or "injur" in note or "bled" in note:
        actions.append({"type": "notify", "role": "store_manager", "reason": "incident_report"})
    met, total = _pickup_met_count(state, diffs, blocked["task_id"])
    alt = _alt_shell(
        "ALT-SAFETY",
        "recommended",
        "Make the area safe first",
        f"Hold {zone}, guard the hazard, then clean up before resuming picks.",
        diffs,
        met=met,
        total=total,
        extra={"actions": actions, "requires_role": "shift_lead"},
    )
    base = _option_baseline(state, analysis)
    base["kind"] = "infeasible"
    base["infeasible_reason"] = "Safety blockers cannot be left unresolved."
    return [alt, base]


def _equipment_ladder(state: RuntimeState, analysis: BlockerAnalysis, constraints: list[str]) -> list[dict]:
    blocked = analysis.blocked
    bucket = blocked.get("bucket_id", "")
    if bucket.startswith("BKT-RCV") or "Receiving" in blocked.get("title", ""):
        dock = _dock_task(state) or blocked
        dur = ms(dock["planned_end_at"]) - ms(dock["planned_start_at"]) + TRUCK_PRIORITY_MIN * MIN
        diffs = [
            _apply_diff_timing(
                state,
                dock,
                dock.get("assigned_to"),
                ms(dock["planned_start_at"]),
                ms(dock["planned_start_at"]) + dur,
                "moved_up",
                "Swap to backup pallet jack; tag out faulty equipment",
            )
        ]
        met, total = _pickup_met_count(state, diffs, blocked["task_id"])
        return [
            _alt_shell(
                "ALT-EQUIP",
                "recommended",
                "Swap equipment and keep unloading",
                "Use backup manual jack; lead tags out the faulty unit.",
                diffs,
                met=met,
                total=total,
                extra={"actions": [{"type": "equipment_tag_out"}], "sop_refs": ["SOP-RCV-004"]},
            ),
            _option_baseline(state, analysis),
        ]
    if blocked.get("is_deferrable"):
        return _generic_ladder(state, analysis, constraints)
    return _generic_ladder(state, analysis, constraints)


def _classify_other(note: str) -> str | None:
    n = note.lower()
    if any(x in n for x in ("can't find", "cannot find", "missing", "not on shelf")):
        return "item_not_found"
    if any(x in n for x in ("broken", "crack", "damaged")):
        return "item_damaged"
    if any(x in n for x in ("scanner", "jack", "forklift", "ladder", "equipment")):
        return "equipment"
    if any(x in n for x in ("spill", "glass", "hurt", "injur", "unsafe")):
        return "safety"
    if any(x in n for x in ("sick", "unwell", "go home", "leave early")):
        return "staffing"
    return None


def build_blocker_alternatives(
    state: RuntimeState,
    situation_id: str,
    constraints: list[str] | None,
    note: str | None,
) -> tuple[list[dict], str, list[str], BlockerAnalysis | None]:
    constraints = list(constraints or [])
    analysis = load_blocker_analysis(state, situation_id)
    if not analysis:
        return [], "ALT-BASELINE", [], None
    if note:
        analysis.blocker["note"] = ((analysis.blocker.get("note") or "") + " " + note).strip()
    reason = analysis.reason_code
    if reason == "other":
        inferred = _classify_other(analysis.blocker.get("note") or "")
        if inferred == "staffing":
            reason = "staffing"
        elif inferred:
            reason = inferred
            analysis.reason_code = reason
    if reason in ("item_not_found", "wrong_location", "item_damaged"):
        if reason == "wrong_location":
            alts = _item_ladder(state, analysis, constraints)
        elif reason == "item_damaged":
            alts = _item_ladder(state, analysis, constraints)
            if analysis.sku and _sellable_floor(state, analysis.sku) + _sellable_backroom(state, analysis.sku) > 1:
                for a in alts:
                    if a["alternative_id"] == "ALT-BACKROOM":
                        a["name"] = "Pick another unit; record damage"
                        if analysis.unit_price >= HIGH_VALUE_USD:
                            a["requires_role"] = "store_manager"
                            a.setdefault("actions", []).append({"type": "inventory_adjustment", "adjustment_type": "damage"})
        else:
            alts = _item_ladder(state, analysis, constraints)
    elif reason == "safety":
        alts = _safety_ladder(state, analysis, constraints)
        return alts, "ALT-SAFETY", [], analysis
    elif reason == "equipment":
        alts = _equipment_ladder(state, analysis, constraints)
    else:
        alts = _generic_ladder(state, analysis, constraints)
    alts, rec = _rank_alternatives(alts, analysis.tried)
    assumptions = []
    for a in alts:
        assumptions.extend(a.get("assumptions") or [])
    return alts, rec, list(dict.fromkeys(assumptions)), analysis


def validate_blocker_mods(state: RuntimeState, analysis: BlockerAnalysis, alt: dict, mods: list[dict]) -> list[dict]:
    issues: list[dict] = []
    now = state.logical_ms()
    for m in mods:
        row = next((d for d in alt["diffs"] if d["task_id"] == m["task_id"]), None)
        if not row:
            continue
        eid = m["employee_id"]
        name = (employee(state, eid) or {}).get("display_name", eid)
        start = ms(row["start_after"])
        end = ms(row["end_after"])
        if eid in analysis.crew and analysis.blocked["task_id"] != m["task_id"]:
            dock = _dock_task(state)
            if dock and m["task_id"] != dock["task_id"]:
                issues.append(
                    {"severity": "hard", "rule_id": "RULE-001", "message": f"{name} must stay on the unload crew.", "task_id": m["task_id"]}
                )
        if not has_skill(state, eid, "PICKUP", MIN_PICKUP_PROF, at_ms=start):
            if not any(has_skill(state, eid, c, 3, at_ms=start) for c in ("RECEIVING", "ELECTRONICS", "FLOOR")):
                issues.append(
                    {"severity": "hard", "rule_id": "RULE-005", "message": f"{name} is not qualified for this work.", "task_id": m["task_id"]}
                )
        if not on_shift_at(state, eid, start):
            issues.append({"severity": "hard", "rule_id": "ROSTER", "message": f"{name} is not on shift.", "task_id": m["task_id"]})
        if _on_break(state, eid, start, end):
            issues.append({"severity": "soft", "rule_id": "RULE-004", "message": f"{name} is on break during this window.", "task_id": m["task_id"]})
        due = ms(row.get("original_due_at") or analysis.blocked["original_due_at"])
        if end > due:
            issues.append(
                {"severity": "hard", "rule_id": "RULE-002", "message": f"Finishes after the customer promise ({fmt_time(iso(due))}).", "task_id": m["task_id"]}
            )
    return issues


def apply_blocker_approval(
    state: RuntimeState,
    proposal_id: str,
    alt: dict,
    mods: list[dict],
    actor: str,
    request_id: str,
    emit: Any,
) -> dict:
    from backend.app.runtime.engine import _execute_plan_approval, notify, task as engine_task

    prop = next(p for p in state.proposals if p["proposal_id"] == proposal_id)
    sit = next(s for s in state.situations if s["situation_id"] == prop["situation_id"])
    analysis = load_blocker_analysis(state, sit["situation_id"])
    res = _execute_plan_approval(state, proposal_id, alt, mods, actor, request_id, emit)
    if analysis:
        b = next((x for x in state.blockers if x.get("situation_id") == sit["situation_id"]), None)
        blocked = engine_task(state, analysis.blocked["task_id"])
        if blocked:
            blocked["status"] = "not_started"
            blocked["has_blocker"] = False
            from backend.app.runtime import persist

            persist.mark_task_dirty(blocked["task_id"])
        if b:
            b["status"] = "in_progress"
            tried = list((sit.get("data") or {}).get("tried_options") or [])
            if alt["alternative_id"] not in tried:
                tried.append(alt["alternative_id"])
            sit["data"] = {**(sit.get("data") or {}), "tried_options": tried}
            reporter = b.get("reported_by")
            if reporter:
                notify(
                    state,
                    reporter,
                    {
                        "kind": "plan_change",
                        "title": "Plan updated for your blocker",
                        "body": alt["summary"],
                        "task_id": analysis.blocked["task_id"],
                        "situation_id": sit["situation_id"],
                    },
                )
    return res