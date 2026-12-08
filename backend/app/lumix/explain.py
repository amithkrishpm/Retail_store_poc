"""Grounded, structured explanations for proposals and situations (no SOP-only guessing)."""

from __future__ import annotations

import re
from typing import Any

from backend.app.lumix.sanitize import sanitize_block, sanitize_blocks, strip_markdown
from backend.app.lumix.tools.fmt import minutes_between, money, t12
from backend.app.lumix.tools.live import get_live_inbound, get_plan_changes, get_proposal, get_situations
from backend.app.runtime import engine
from backend.app.runtime.state import RuntimeState
from backend.app.runtime.views import proposal_view, situation_view

_ID = re.compile(r"\b(?:SIT|PRP|TSK|RULE|ALT|ASN|PUB|BLK)-[A-Z0-9][A-Z0-9-]*\b|#\d{4,8}")
_TIME = re.compile(r"\b\d{1,2}:\d{2}\s?(?:AM|PM)\b", re.I)

_SOP_BY_SITUATION: dict[str, list[str]] = {
    "inbound_delay": ("SOP-RCV-002@v1.0#S02", "SOP-PU-005@v1.0#S03"),
    "task_blocker": ("SOP-PU-002@v2.1#S02", "SOP-PU-002@v2.1#S03"),
    "staff_callout": ("SOP-PU-002@v2.1#S02", "SOP-PU-002@v2.1#S03"),
}


def _ctx(state: RuntimeState) -> dict[str, Any]:
    return {"now": state.logical_now(), "store_id": state.snapshot["store"]["store_id"]}


def _corpus(facts: list[str]) -> str:
    return "\n".join(facts)


def _verify_text(text: str, corpus: str) -> str | None:
    if not text.strip():
        return None
    bad = [x for x in _ID.findall(text) if x not in corpus]
    low = corpus.lower()
    bad += [x for x in _TIME.findall(text) if re.sub(r"\s", "", x).lower() not in re.sub(r"\s", "", low)]
    if bad or re.search(r"\bUTC\b|\d{2}:\d{2}Z", text):
        return None
    return text


def _verify_items(items: list[str], corpus: str) -> list[str]:
    keep: list[str] = []
    for it in items:
        ok = _verify_text(it, corpus)
        if ok:
            keep.append(ok)
    return keep


def _pick_sops(state: RuntimeState, sit_type: str, pv: dict | None, max_n: int = 2) -> list[dict[str, Any]]:
    keys = list(_SOP_BY_SITUATION.get(sit_type, _SOP_BY_SITUATION["inbound_delay"]))
    if pv:
        for c in pv.get("trace", {}).get("sop_citations", [])[:max_n]:
            ref = f"{c.get('sop_id')}@{c.get('version', 'v1')}#{c.get('section_id', '').split('@')[-1]}"
            if ref not in keys:
                keys.insert(0, c.get("section_id") or ref)
    cites: list[dict[str, Any]] = []
    for key in keys:
        sec = key.split("#")[-1] if "#" in key else key
        c = engine.citation(state, sec) or engine.citation(state, key)
        if c and not any(x["section_id"] == c["section_id"] for x in cites):
            cites.append(c)
        if len(cites) >= max_n:
            break
    return cites


def _heading(title: str) -> dict[str, Any]:
    return {"kind": "heading", "text": title}


def _section(blocks: list[dict], corpus: str) -> list[dict]:
    out: list[dict] = []
    for b in blocks:
        b = sanitize_block(b)
        if b.get("kind") == "paragraph" and b.get("text"):
            t = _verify_text(b["text"], corpus)
            if t:
                out.append({"kind": "paragraph", "text": t})
        elif b.get("items"):
            items = _verify_items(b["items"], corpus)
            if items:
                out.append({"kind": "bullets", "items": items})
        elif b.get("kind") == "heading" and b.get("text"):
            out.append(b)
        elif b.get("kind") == "callout" and b.get("text"):
            t = _verify_text(b["text"], corpus)
            if t:
                out.append({"kind": "callout", "text": t, "tone": b.get("tone", "neutral")})
    return out


_REF = re.compile(r"\s*\((?:RULE|SOP|ALT|PRP|SIT|TSK|ASN|BLK)-[A-Za-z0-9@#.\-]+\)")


def _plain(text: str) -> str:
    """Drop internal reference IDs such as '(RULE-001)' from a user-facing sentence."""
    return strip_markdown(_REF.sub("", text or "")).strip()


def _name(d: dict | None) -> str | None:
    return (d or {}).get("display_name")


def _join(names: list[str]) -> str:
    names = list(dict.fromkeys(n for n in names if n))
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _diff_line(d: dict[str, Any]) -> str:
    title = d.get("task_title", "Task")
    who = _name(d.get("person_after"))
    before = _name(d.get("person_before"))
    new_win = f"{t12(d.get('start_after'))}-{t12(d.get('end_after'))}"
    old_win = f"{t12(d.get('start_before'))}-{t12(d.get('end_before'))}"
    ch = d.get("change")
    if ch == "moved_up":
        return f"Do first: {title} ({who or 'assigned'}, {new_win})"
    if ch == "deferred":
        due = d.get("original_due_at")
        tail = f"; still due by {t12(due)}" if due else ""
        return f"Deferred: {title} moves from {old_win} to {new_win}{tail}"
    if ch == "reassigned":
        return f"Reassigned: {title} goes from {before or 'its owner'} to {who or 'a teammate'} ({new_win})"
    if ch == "created":
        return f"New task: {title} for {who or 'a teammate'} ({new_win})"
    if ch == "cancelled":
        return f"Cancelled: {title}"
    return f"{title}: {who or ''} {new_win}".strip()


def explain_proposal(state: RuntimeState, proposal_id: str) -> dict[str, Any]:
    pv = proposal_view(state, proposal_id)
    if not pv:
        return {"blocks": [{"kind": "paragraph", "text": "This proposal is not available."}], "facts": []}
    ctx = _ctx(state)
    ctx["anchor_proposal"] = proposal_id
    _, prop_facts = get_proposal(state, {"proposal_id": proposal_id}, ctx)
    _, change_facts = get_plan_changes(state, {}, ctx)
    _, sit_facts = get_situations(state, {"situation_id": pv["situation_id"]}, ctx)
    _, ship_facts = get_live_inbound(state, {}, ctx)
    facts = prop_facts + sit_facts + ship_facts + change_facts

    sit = next((s for s in state.situations if s["situation_id"] == pv["situation_id"]), None)
    sit_type = (sit or {}).get("type", "inbound_delay")
    alts = pv["alternatives"]
    rec = next((a for a in alts if a["alternative_id"] == pv["recommended_alternative_id"]), None)
    baseline = next((a for a in alts if a.get("kind") == "baseline"), None)
    due_label = t12(pv.get("original_deadline_at")) if pv.get("original_deadline_at") else None
    blocks: list[dict] = []

    # 1. The plan first, in one sentence a floor lead can act on.
    if rec:
        blocks.append({"kind": "paragraph", "text": _plain(f"{rec['name']}. {rec.get('summary', '')}")})
        ot = rec.get("on_time")
        if ot and baseline and baseline.get("on_time") and baseline is not rec:
            gain = int(ot.get("met", 0)) - int(baseline["on_time"].get("met", 0))
            if gain > 0:
                blocks.append(
                    {
                        "kind": "callout",
                        "tone": "neutral",
                        "text": f"{ot.get('met')} of {ot.get('total')} pickups on time, {gain} more than the baseline plan."
                        + (f" Original deadlines ({due_label}) do not move." if due_label else ""),
                    }
                )

    # 2. What happened (only the facts that explain this situation).
    blocks.append(_heading("What happened"))
    a = engine.situation_analysis(state, pv["situation_id"]) if sit_type == "inbound_delay" else None
    if a:
        ship = next((s for s in state.shipments if s["shipment_nbr"] == a.scenario["trigger"]["shipment_id"]), None)
        if ship and ship.get("actual_arrival_date"):
            late = minutes_between(ship["expected_receipt_date"], ship["actual_arrival_date"])
            blocks.append(
                {
                    "kind": "paragraph",
                    "text": f"The {ship.get('vendor_name', 'inbound')} truck checked in at {t12(ship['actual_arrival_date'])}, {late} minutes after its expected time.",
                }
            )
        crew = _join([_name(engine.person(state, c)) or "" for c in a.crew])
        if crew and a.dock.get("planned_end_at"):
            blocks.append({"kind": "paragraph", "text": f"{crew} must stay on the dock to unload it until {t12(a.dock['planned_end_at'])}."})
        if baseline and baseline.get("on_time"):
            bt = baseline["on_time"]
            missed = int(bt.get("total", 0)) - int(bt.get("met", 0))
            if missed:
                blocks.append(
                    {
                        "kind": "paragraph",
                        "text": f"That leaves {missed} of {bt.get('total')} customer pickups without a free picker before they are due at {due_label}.",
                    }
                )
    elif sit:
        blocks.append({"kind": "paragraph", "text": _plain(f"{sit['title']}. {sit.get('summary', '')}")})

    # 3. What changes
    if rec and rec.get("diffs"):
        diffs = rec["diffs"]
        lines = [_diff_line(d) for d in diffs[:6]]
        if len(diffs) > 6:
            lines.append(f"{len(diffs) - 6} more smaller changes")
        blocks += [_heading("What changes"), {"kind": "bullets", "items": lines}]

    # 4. Why this is the best option
    why: list[str] = []
    if rec:
        why += [_plain(r["text"]) for r in rec.get("reason_codes", []) if r.get("text")]
    why = list(dict.fromkeys(w for w in why if w))
    if why:
        blocks += [_heading("Why this plan"), {"kind": "bullets", "items": why}]

    # 5. How the options compare
    compare: list[str] = []
    for alt in alts:
        ot = alt.get("on_time") or {}
        is_rec = rec is not None and alt["alternative_id"] == rec["alternative_id"]
        label = "If we do nothing" if alt.get("kind") == "baseline" else alt.get("name", "Alternative")
        result = f"{ot.get('met', '?')} of {ot.get('total', '?')} pickups on time" if ot else _plain(alt.get("summary", ""))
        extra = " (recommended)" if is_rec else ""
        if alt.get("requires_role") == "store_manager":
            extra += " - needs the Store Manager's approval"
        compare.append(f"{label}: {result}{extra}")
    if len(compare) > 1:
        blocks += [_heading("How the options compare"), {"kind": "bullets", "items": compare}]

    # 6. What happens next
    people = [_name(d.get("person_after")) or "" for d in (rec or {}).get("diffs", [])] + [_name(d.get("person_before")) or "" for d in (rec or {}).get("diffs", [])]
    who_gets = _join(people)
    blocks.append(_heading("What happens next"))
    if pv.get("status") == "executed":
        by = pv.get("decided_by")
        blocks.append({"kind": "paragraph", "text": f"This plan was approved{' by ' + by if by else ''} and published to the team. LumiX keeps monitoring until the deadline passes."})
    elif pv.get("status") in ("proposed", "monitoring"):
        notified = f"The plan goes straight to {who_gets}, and " if who_gets else "The plan is published to the team and "
        blocks.append({"kind": "paragraph", "text": f"Nothing changes until you approve. {notified}LumiX then monitors the deadline."})
    else:
        blocks.append({"kind": "paragraph", "text": f"This plan is {pv.get('status')}; nothing further will happen from it."})

    cites = _pick_sops(state, sit_type, pv, 2)
    if state.lumix_degraded:
        blocks.insert(0, {"kind": "callout", "tone": "neutral", "text": "LumiX assistant is limited right now; the plan and numbers come directly from the engine."})
    return {"blocks": sanitize_blocks(blocks), "citations": cites, "facts": facts}


def explain_situation(state: RuntimeState, situation_id: str) -> dict[str, Any]:
    sit = next((s for s in state.situations if s["situation_id"] == situation_id), None)
    if not sit:
        return {"blocks": [{"kind": "paragraph", "text": "This situation is not available."}], "facts": []}
    v = situation_view(state, sit)
    ctx = _ctx(state)
    _, sit_facts = get_situations(state, {"situation_id": situation_id}, ctx)
    corpus = _corpus(sit_facts)
    blocks: list[dict] = [
        _heading("What happened"),
        {"kind": "paragraph", "text": f"{sit['title']}. {strip_markdown(v['summary'])}"},
        {"kind": "paragraph", "text": f"Detected at {t12(sit['detected_at'])}. Status: {sit['status']}."},
        _heading("Why it matters"),
    ]
    if sit["type"] == "inbound_delay":
        a = engine.situation_analysis(state, situation_id)
        if a:
            shipment = next((s for s in state.shipments if s["shipment_nbr"] == a.scenario["trigger"]["shipment_id"]), None)
            if shipment and shipment.get("actual_arrival_date") and shipment.get("expected_receipt_date"):
                late = minutes_between(shipment["expected_receipt_date"], shipment["actual_arrival_date"])
                blocks.append({"kind": "paragraph", "text": f"The truck checked in {late} minutes after its expected time."})
            blocks.append(
                {
                    "kind": "paragraph",
                    "text": f"{len(a.at_risk)} of {len(a.pickups)} open pickups are at risk before {t12(a.due_at)}.",
                }
            )
            totals = {str(p["fulfillment_order_id"]): float(p.get("order_total") or 0) for p in state.snapshot["pickups"]}
            total_val = sum(totals.get(str(p.get("source_reference_id")), 0) for p in a.at_risk)
            if total_val:
                blocks.append({"kind": "paragraph", "text": f"Revenue at risk from late pickups is about {money(total_val)}."})
    cur = v.get("current_proposal_id")
    cites = _pick_sops(state, sit["type"], proposal_view(state, cur) if cur else None, 2)
    if cur and sit.get("status") == "proposed":
        blocks.append(_heading("Recommended next step"))
        blocks.append({"kind": "paragraph", "text": f"A plan is ready for your review ({cur}). Open it to compare options and approve."})
    blocks.append(_heading("Procedure that applies"))
    if cites:
        blocks.append(
            {
                "kind": "bullets",
                "items": [f"{c['sop_title']} ({c['section_id'].split('@')[0]}) — {c['section_title']}" for c in cites],
            }
        )
    out = _section(blocks, corpus)
    if state.lumix_degraded:
        out.insert(0, {"kind": "callout", "tone": "neutral", "text": "LumiX assistant is limited right now; facts above come directly from live store data."})
    return {"blocks": sanitize_blocks(out), "citations": cites, "facts": sit_facts}