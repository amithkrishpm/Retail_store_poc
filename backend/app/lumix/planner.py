"""Decides WHICH tools (tables / live state) LumiX must read to answer a question.

Two layers, merged:
  1. rules  - regexes for the demo domain; deterministic, always available.
  2. LLM    - a Bedrock planner that sees the tool catalog and the conversation; handles unusual phrasing and follow-ups.
If neither selects anything, the default plan reads the live situation, its plan and the status.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from backend.app.lumix import bedrock
from backend.app.lumix.tools.catalog import TOOL_BY_ID, catalog_text

log = logging.getLogger(__name__)

MAX_TOOLS = 7
Plan = list[tuple[str, dict[str, Any]]]

BRIEFING_PLAN: Plan = [
    ("get_live_status", {}),
    ("get_situations", {}),
    ("list_staff_roster", {}),
    ("get_pickups_live", {}),
    ("get_live_inbound", {}),
    ("get_kpis", {}),
]

DEFAULT_PLAN: Plan = [("get_live_status", {}), ("get_situations", {}), ("get_proposal", {})]

_R = re.compile

# Personal questions: answered from the asker's own live work, never from the whole store.
_MY = _R(
    r"\b(my|mine)\b.*\b(task|tasks|work|workload|plan|pickups?|orders?|break|lunch|shift|schedule|hours|assignment|assigned|list|day|due|deadline|change[sd]?)\b"
    r"|\bwhat (should|do) i (do|work on|pick)\b|\bwhat('s| is) (next|up next)\b|\bwhat (do|should) i do (next|now|first)\b"
    r"|\b(helping|help) me\b|\bwho (can|will|is) help\w* me\b|\bwhat changed (for|in|on) (me|my)\b|\bwhy did my\b"
    r"|\b(am i|do i have)\b.*\b(blocked|tasks?|break|late|behind|on track)\b|\bwhich (task|pickup|order)s?\b.*\b(urgent|first|next|most)\b"
    r"|\bwhat (are|were) my\b|\bwhen (is|are|do) (my|i)\b|\bthis (task|pickup|order|job)\b",
    re.I,
)
# Topics that may accompany a personal question and still need their own tool.
_MY_EXTRA = {"get_live_inbound", "search_sop", "search_knowledge", "get_order", "get_contacts", "search_inventory"}
RULES: list[tuple[re.Pattern[str], list[str]]] = [
    (_R(r"\b(situation|issue|problem|risk|wrong|happening|going on|incident|alert|trouble|urgent|concern|worr)", re.I), ["get_situations", "get_proposal"]),
    (
        _R(
            r"\b(late truck|truck.{0,24}late|delayed (truck|shipment|inbound|delivery)|unload(ing)? crew|unloading crew|"
            r"dock crew|pickup peak|at[- ]risk pickups?|cannot leave the dock|no free picker)\b",
            re.I,
        ),
        ["get_situations", "get_live_inbound", "get_proposal", "get_pickups_live"],
    ),
    (_R(r"\b(proposal|plan|recommend|alternative|option|approve|approval|do nothing|baseline|cover|reassign|instead|other solution)\w*", re.I), ["get_proposal", "get_plan_changes"]),
    (_R(r"\b(defer|deferred|postpone|put off|pending|on hold|moved?|moved up|reschedul|changes?|reprioriti|bump)\w*", re.I), ["get_plan_changes", "get_task_board"]),
    (_R(r"\b(truck|shipment|inbound|deliver|unload|receiv|dock|asn|vendor|carrier|arriv|check(ed)?[ -]?in|regional electronics)\w*", re.I), ["get_live_inbound"]),
    (_R(r"\b(usually|history|historical|reliab|often|pattern|always|typically|track record|on[- ]time)\b", re.I), ["get_vendor_reliability", "list_past_situations"]),
    (_R(r"\b(contents?|what'?s on the (truck|shipment)|what is on the (truck|shipment)|what('s| is) (coming|arriving))", re.I), ["get_shipment_contents"]),
    (_R(r"\b(pickup|pick-up|pick up|bopis|click and collect|curbside)\w*", re.I), ["get_pickups_live"]),
    # "who is picking the remaining orders", "which associates have the other 6 orders", "who is assigned to #10041"
    (
        _R(
            r"\b(pick(s|ing|ed|er|ers)?|picked|assigned|handling|handles|doing|working on|has|have|covering)\b.{0,40}\b(orders?|pickups?)\b"
            r"|\b(orders?|pickups?)\b.{0,40}\b(pick(s|ing|ed|er|ers)?|assigned|handled|handling|covered|covering|has|have)\b"
            r"|\b(remaining|other|rest of the|those|these|\d+)\s+(open\s+)?(orders?|pickups?)\b",
            re.I,
        ),
        ["get_pickups_live"],
    ),
    (_R(r"\b(how many|total|all)\b.*\b(pickup|order)", re.I), ["list_pickup_orders"]),
    (_R(r"(#\s*\d{3,8}|\border (number|id)?\s*\d{3,8})", re.I), ["get_order", "get_pickups_live"]),
    (_R(r"\b(on shift|staff|roster|schedul\w*|call(ed)?[ -]?out|sick|absent|break|free|available|team|crew|associates?|coverage|who('s| is) (working|free|available|here|in|on)|who can (cover|work|do|help))\b", re.I), ["get_staff_live", "list_staff_roster"]),
    (_R(r"\b(cert|certif|skill|qualified|trained|licen[cs]e|forklift)\w*", re.I), ["list_certifications", "get_staff_detail"]),
    (_R(r"\b(hours|overtime|weekly|how long has)\b", re.I), ["get_staff_detail"]),
    (_R(r"\b(task|doing|assigned|overdue|in progress|todo|to-do|restock|workload|busy|double[- ]?book|working on|work on|working now)\w*", re.I), ["get_task_board"]),
    (_R(r"\b(blocker|blocked|stuck|equipment)\w*", re.I), ["get_blockers_live"]),
    (_R(r"\b(can'?t find|cannot find|couldn'?t find|not on the shelf|item not found|missing item|stuck)\b", re.I), ["search_sop", "get_order"]),
    (_R(r"\b(sales|revenue|target|kpi|conversion|traffic|basket|transactions?|bopis on[- ]time|performance|how are we doing)\b", re.I), ["get_kpis"]),
    (_R(r"\b(missing|not recorded|no data|data gap|why is .* (missing|blank|empty|n/?a))", re.I), ["get_data_gaps"]),
    (_R(r"\b(stock|inventory|sku|reorder|out of|in stock|units? (left|available)|ipad|iphone|airpod|macbook|sneaker|tv|laptop|do we have)\w*", re.I), ["search_inventory"]),
    (_R(r"\b(adjust|cycle count|damag(e|ed)|shrink|write[- ]?off|why did (the )?stock)\w*", re.I), ["get_inventory_adjustments"]),
    (_R(r"\b(polic(y|ies)|price match|return|refund policy|allowed|permitted|can an? (associate|lead)|who can approve|authority|exchange|break rules?|faq)\w*", re.I), ["search_knowledge", "search_sop"]),
    (_R(r"\b(sop|procedure|how (do|should) (i|we)|steps?|process|instructions?|checklist|guideline)\b", re.I), ["search_sop"]),
    (_R(r"\b(before|last time|previous|past|precedent|happened (earlier|before)|earlier)\b", re.I), ["list_past_situations", "get_decision_history"]),
    (_R(r"\b(who approved|approved by|decision|decided|timeline|what happened|activity|published|publication|notified|log)\w*", re.I), ["get_activity", "get_decision_history"]),
    (_R(r"\b(handover|hand-over|shift notes?|previous shift|last shift)\b", re.I), ["get_handover_notes"]),
    (_R(r"\b(escalat|contact|regional manager|district|who do i call|who should i call|manager on duty)\w*", re.I), ["get_contacts"]),
    (_R(r"\b(theft|stolen|shoplift|loss prevention|\blp\b|security|tag alarm)\w*", re.I), ["get_loss_prevention"]),
    (_R(r"\b(calendar|event|promotion|promo|black friday|holiday|expected traffic|busy day)\w*", re.I), ["get_calendar"]),
    (_R(r"\b(time is it|current time|what time|clock|right now|status|summary|overview|update|how('s| is) (the )?(store|day|shift))\b", re.I), ["get_live_status"]),
    (_R(r"\b(briefing|brief me|morning|catch me up|start of (my )?shift)\b", re.I), ["__briefing__"]),
]

_TOOL_Q = {
    "get_task_board", "get_staff_live", "get_pickups_live", "get_live_inbound", "get_staff_detail", "get_order", "search_inventory",
    "search_knowledge", "search_sop", "get_vendor_reliability", "get_shipment_contents", "get_task_history", "get_inventory_adjustments",
    "list_staff_roster",
}


_PLANISH = _R(r"\b(plan|proposal|recommend\w*|alternative|option|approve|defer\w*|situation|why|baseline|do nothing|what happens)\b", re.I)
_MISSING_ITEM = _R(r"\b(can'?t find|cannot find|couldn'?t find|not on the shelf|item not found|missing item)\b", re.I)


def _args(tool: str, question: str) -> dict[str, Any]:
    if tool == "search_sop" and _MISSING_ITEM.search(question):
        return {"q": "missing item pickup not found backroom search blocker shift lead substitute"}
    return {"q": question} if tool in _TOOL_Q else {}


def rules_plan(question: str) -> Plan:
    plan: Plan = []
    seen: set[str] = set()
    mine = bool(_MY.search(question))
    if mine:
        seen.add("get_my_work")
        plan.append(("get_my_work", {}))
    for pat, tools in RULES:
        if not pat.search(question):
            continue
        for t in tools:
            if mine and t not in _MY_EXTRA:
                continue
            if t == "__briefing__":
                for bt, ba in BRIEFING_PLAN:
                    if bt not in seen:
                        seen.add(bt)
                        plan.append((bt, ba))
                continue
            if t not in seen:
                seen.add(t)
                plan.append((t, _args(t, question)))
    return plan


_PLANNER_SYSTEM = (
    "You are the routing brain of a store-operations assistant. Given the user's question (and prior conversation), choose the "
    "tools whose data is needed to answer it exactly. Output ONLY a JSON array, e.g. "
    '[{"tool":"get_situations","args":{}},{"tool":"search_inventory","args":{"q":"ipad"}}]. No prose.\n'
    "Rules:\n"
    "- Questions about situations, problems, risks, proposals/plans, deferred or moved tasks, the inbound truck, customer pickups, "
    "the task board, or what staff are doing NOW must use the LIVE tools (get_situations, get_proposal, get_plan_changes, "
    "get_live_inbound, get_pickups_live, get_task_board, get_staff_live). The database does not know the live plan.\n"
    "- For 'what is the situation / what is wrong / why' include get_situations and get_proposal.\n"
    "- Use database tools for history, policies, SOPs, inventory, orders, KPIs, rosters and certifications.\n"
    "- Resolve pronouns ('it', 'that plan', 'the truck') from the conversation.\n"
    "- Choose 1 to 5 tools. Put a short search phrase in args.q when a tool accepts it.\n"
    "- If the question has nothing to do with this store's operations (general knowledge, chit-chat, other companies), output [].\n\n"
    "TOOLS:\n" + catalog_text()
)


def _llm_plan(question: str, history: list[dict[str, str]]) -> Plan | None:
    """None = planner unavailable/failed; [] = planner says the question is not about store operations."""
    msgs: list[dict[str, str]] = []
    for h in history[-4:]:
        msgs.append({"role": "user" if h["role"] == "user" else "assistant", "content": h["text"][:500]})
    # Bedrock requires alternating roles starting with user
    if msgs and msgs[0]["role"] != "user":
        msgs = msgs[1:]
    merged: list[dict[str, str]] = []
    for m in msgs:
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1]["content"] += "\n" + m["content"]
        else:
            merged.append(m)
    if merged and merged[-1]["role"] == "user":
        merged[-1]["content"] += "\n" + question
    else:
        merged.append({"role": "user", "content": question})
    text = bedrock.complete_sync(system=_PLANNER_SYSTEM, messages=merged, max_tokens=250, temperature=0.0, timeout=12)
    if not text:
        return None
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return None
    try:
        items = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    plan: Plan = []
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and it.get("tool") in TOOL_BY_ID:
            args = it.get("args") if isinstance(it.get("args"), dict) else {}
            if it["tool"] in _TOOL_Q and not args.get("q"):
                args = {**args, "q": question}
            plan.append((it["tool"], args))
    return plan


def make_plan(question: str, history: list[dict[str, str]] | None, anchor: dict[str, Any] | None, app_role: str = "lead") -> tuple[Plan, dict[str, Any]]:
    """Return (plan, trace) - trace explains how the tools were chosen (for logs/eval)."""
    history = history or []
    plan = rules_plan(question)
    source = "rules"
    # short follow-up with no keywords: reuse the previous user question's topic
    if not plan and history:
        last_user = next((h["text"] for h in reversed(history) if h["role"] == "user"), "")
        if last_user:
            plan = rules_plan(last_user)
            source = "rules(previous question)"
    mine = bool(_MY.search(question))
    llm_raw = None if mine else _llm_plan(question, history)  # personal questions are fully determined by the rules
    llm = llm_raw or []
    out_of_scope = llm_raw == [] and not plan and not (anchor and anchor.get("kind") in ("proposal", "situation"))
    merged: Plan = []
    seen: set[str] = set()
    anchored = bool(anchor and anchor.get("kind") in ("proposal", "situation"))
    # An open proposal screen is context, not the question: only lead with its tools when the question is about the plan itself.
    plan_first = anchored and (not plan or bool(_PLANISH.search(question)))
    if plan_first:
        for t in ("get_proposal", "get_situations"):
            seen.add(t)
            merged.append((t, {}))
    for tid, args in plan + llm:  # deterministic rules first (never truncated away), LLM adds context-aware extras
        if tid not in seen:
            seen.add(tid)
            merged.append((tid, args))
    if anchored and not plan_first:
        for t in ("get_proposal", "get_situations"):
            if t not in seen:
                seen.add(t)
                merged.append((t, {}))
    if not merged:
        merged = list(DEFAULT_PLAN)
        source = "default"
    elif llm:
        source = "llm+" + source
    if app_role == "associate" and any(t in ("get_proposal", "get_contacts") for t, _ in merged) and not any(t == "get_my_work" for t, _ in merged):
        merged.append(("get_my_work", {}))  # a plan question from an associate also needs "what does it mean for me"
    merged = merged[:MAX_TOOLS]
    return merged, {
        "source": source, "tools": [t for t, _ in merged], "llm": [t for t, _ in llm], "rules": [t for t, _ in plan],
        "out_of_scope": out_of_scope,
    }
