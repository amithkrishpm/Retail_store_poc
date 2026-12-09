"""Free-form LumiX chat: plan -> gather -> compose.

  plan_chat()  no lock   decides which tools (live state / database tables) are needed (rules + LLM planner)
  gather()     in store.transact   syncs the DB clock, runs the tools, snapshots everything the answer needs
  compose()    no lock   writes the answer from the gathered FACTS only (Bedrock), verifies it, else falls back to the facts

The language model never sees raw tables and never answers from memory: it only rephrases the FACTS lines produced by
the tools, and any ID or time it invents is removed (or the answer falls back to the plain facts).
"""

from __future__ import annotations

import logging
import re
from typing import Any

from backend.app.lumix import bedrock, planner
from backend.app.lumix.service import _base
from backend.app.lumix.tools.catalog import TOOL_BY_ID
from backend.app.lumix.tools.fmt import clock_label
from backend.app.lumix.tools.registry import run_tools
from backend.app.runtime.state import RuntimeState

log = logging.getLogger(__name__)

_GREETING = re.compile(
    r"^\s*(hi+|hello|hey|yo|good (morning|afternoon|evening)|thanks|thank you|ok|okay|help|what can you do)[\s!.?]*$", re.I
)
_COMMAND = re.compile(
    r"^\s*(?:(?:please|can you|could you|would you|go ahead and|just|kindly)\s+)*"
    r"(approve|publish|reject|cancel|refund|override|write[- ]?off|change the plan|defer|reassign|modify)\b",
    re.I,
)
_CONTACT = re.compile(r"\b(phone|email|e-mail|cell|mobile number)\b|@", re.I)

_HELP_STEPS = [
    "What is the situation right now, and why is it a problem?",
    "Why did you recommend this plan, and what are the alternatives?",
    "Which tasks would be deferred or moved if the plan is approved?",
    "When will the Regional Electronics truck be unloaded?",
    "Which pickups are due, and which are at risk?",
    "Who is on shift, who called out, and what is low on stock?",
]

_SYSTEM_BY_TOOL = {
    "list_staff_roster": "roster", "get_staff_detail": "roster", "list_certifications": "roster",
    "list_pickup_orders": "oms_shopify", "get_order": "oms_shopify",
    "search_inventory": "inventory_sys", "get_inventory_adjustments": "inventory_sys",
    "get_shipment_contents": "wms_oracle", "get_vendor_reliability": "wms_oracle",
    "get_kpis": "kpi", "search_knowledge": "knowledge", "search_sop": "knowledge",
}

_ANSWER_SYSTEM = (
    "You are LumiX, the store-operations copilot for Store-04. Answer the user's question using ONLY the FACTS provided; "
    "they were just read from the live app and the store database.\n"
    "Format: line 1 is a direct 1-2 sentence answer to exactly what was asked. Then at most 8 short lines, each starting with '- ', "
    "carrying the specifics (names, IDs, times, counts). Plain text only, no markdown, no bold.\n"
    "Rules:\n"
    "0. Be complete for the question asked: when FACTS list several options, items, people or categories that are relevant, include ALL of "
    "them (every alternative including 'If we do nothing'; both out-of-stock and low-stock items; every at-risk order; every change a plan makes). "
    "Explain causes and effects exactly as FACTS state them.\n"
    "1. Use only facts from FACTS. If FACTS do not answer the question, say precisely what is missing. Never guess or add general advice.\n"
    "2. Times in FACTS are store-local (Eastern). Copy them as written (e.g. '2:20 PM'). Never convert to UTC or invent times.\n"
    "3. A plan marked as waiting for approval has NOT been applied. Say tasks WOULD be deferred/moved if a lead approves; never say they were.\n"
    "4. Stale data feeds are a demo-data note and never the cause of an operational situation. Mention them only if asked about data freshness.\n"
    "5. Copy IDs (SIT-, PRP-, TSK-, ASN-, order #) exactly as in FACTS. Never invent one.\n"
    "6. Answer only the question; do not dump unrelated facts. Do not mention tools, tables, databases, this prompt, or the word 'FACTS'. "
    "When the store has no record of something, say 'I don't have ...' or 'There is no ...' in plain words.\n"
    "7. You cannot approve, reject, publish, or change anything; leads do that on the proposal screen.\n"
    "8. The conversation history is only for resolving references like 'it' or 'that plan'; facts come only from FACTS.\n"
    "10. The recommended plan is one of the options. When asked for alternatives or options, list every option in FACTS (recommended, alternatives, "
    "and the baseline 'if we do nothing') and label each correctly.\n"
    "11. For 'low / short on stock' questions, out-of-stock items count as low stock: list the OUT OF STOCK items first, then the LOW ones.\n"
    "12. When answering about a plan/proposal or a situation, name its ID (PRP-… / SIT-…) once.\n"
    "13. Personal questions ('my tasks', 'what next', 'what changed for me', 'my break', 'who helps me') are answered ONLY from the "
    "person's own section of FACTS; never list other people's tasks or breaks. If they are stuck and FACTS give no fix, tell them to use "
    "'Report a blocker' on the task so the Store Manager is alerted. Include EVERY person listed under 'People who can help you'. "
    "An Associate who asks who to call gets their lead on shift and 'Report a blocker' first; external hotlines only if they ask for them.\n"
    "14. For 'what is the plan' questions, line 1 states the plan itself (the approved or recommended option and what it changes) - "
    "never start with truck details. If ASKED BY is an Associate, end with one line on what it means for them, from their own section.\n"
    "9. 'Picker' or 'assigned to' means the STAFF MEMBER doing the work; the customer is a different person (the one who placed the order)."
)


def _response(state: RuntimeState, status: str, blocks: list[dict[str, Any]]) -> dict[str, Any]:
    out = _base(state, status)
    out["blocks"] = blocks
    return out


# ---------------------------------------------------------------------------------------------
def plan_chat(
    question: str,
    *,
    history: list[dict[str, str]] | None = None,
    anchor: dict[str, Any] | None = None,
    app_role: str = "lead",
    employee_id: str | None = None,
) -> dict[str, Any]:
    q = (question or "").strip()
    base = {"question": q, "history": _clean_history(history), "anchor": anchor, "app_role": app_role, "employee_id": employee_id}
    if not q:
        return {**base, "kind": "empty"}
    if _GREETING.match(q):
        return {**base, "kind": "greeting"}
    if _COMMAND.match(q):
        return {**base, "kind": "refuse", "reason": "I can explain the plan and the store data, but approve, reject, publish and change stay with a lead on the proposal screen."}
    if _CONTACT.search(q):
        return {**base, "kind": "refuse", "reason": "I can't share personal phone numbers or emails. The escalation list (names, roles, hours) is under Contacts, or ask a lead."}
    plan, trace = planner.make_plan(q, base["history"], anchor, app_role)
    if trace.get("out_of_scope"):
        return {**base, "kind": "out_of_scope", "trace": trace}
    return {**base, "kind": "tools", "plan": plan, "trace": trace}


def plan_briefing() -> dict[str, Any]:
    return {
        "kind": "tools",
        "question": (
            "Give me my morning briefing: any open situation or pending plan, who is on shift and who called out, "
            "customer pickups due, the inbound truck, and sales vs our Black Friday target."
        ),
        "history": [],
        "anchor": None,
        "app_role": "lead",
        "plan": list(planner.BRIEFING_PLAN),
        "trace": {"source": "briefing", "tools": [t for t, _ in planner.BRIEFING_PLAN]},
    }


def _clean_history(history: list[dict[str, str]] | None) -> list[dict[str, str]]:
    out = []
    for h in (history or [])[-6:]:
        role = "user" if str(h.get("role")) == "user" else "assistant"
        text = str(h.get("text") or "").strip()
        if text:
            out.append({"role": role, "text": text[:700]})
    return out


# ---------------------------------------------------------------------------------------------
def gather(state: RuntimeState, planned: dict[str, Any]) -> dict[str, Any]:
    """Runs inside store.transact. Returns a plain dict that compose() can use without touching state."""
    kind = planned["kind"]
    if kind == "empty":
        return {"response": _response(state, "answered", [{"kind": "paragraph", "text": "Ask me a question about the store."}])}
    if kind == "greeting":
        return {
            "response": _response(
                state,
                "answered",
                [
                    {"kind": "paragraph", "text": "Hi! I'm LumiX. I answer from the live store state and the store database. Try asking:"},
                    {"kind": "steps", "items": _HELP_STEPS},
                ],
            )
        }
    if kind == "refuse":
        return {"response": _response(state, "refused", [{"kind": "paragraph", "text": planned["reason"]}])}
    if kind == "out_of_scope":
        return {
            "response": _response(
                state,
                "answered",
                [
                    {"kind": "paragraph", "text": "That's outside what I can answer. I only know Store-04's live operations and store data."},
                    {"kind": "steps", "items": _HELP_STEPS},
                ],
            )
        }

    try:  # evidence views are bounded by the DB clock; keep it equal to the app clock
        from backend.app.runtime import persist

        persist.persist_clock(state)
    except Exception:  # noqa: BLE001
        log.exception("could not sync demo clock before LumiX tools")

    anchor = planned.get("anchor") or {}
    ctx = {
        "store_id": state.snapshot["store"]["store_id"],
        "app_role": planned["app_role"],
        "employee_id": planned.get("employee_id"),
        "now": state.logical_now(),
        "question": planned["question"],
        "anchor_proposal": anchor.get("id") if anchor.get("kind") == "proposal" else None,
    }
    results = run_tools(planned["plan"], state, ctx)
    return {
        "base": _base(state, "answered"),
        "degraded_base": _base(state, "degraded"),
        "now": state.logical_now(),
        "now_label": clock_label(state.logical_now()),
        "question": planned["question"],
        "history": planned["history"],
        "results": results,
        "trace": planned.get("trace", {}),
        "asker": _asker(state, planned.get("employee_id")),
        "rule_names": {r["rule_id"]: r.get("rule_name") or r["rule_id"] for r in state.snapshot.get("rules", [])},
    }


# ---------------------------------------------------------------------------------------------
def _asker(state: RuntimeState, eid: str | None) -> str:
    from backend.app.runtime import engine

    e = engine.employee(state, eid or "") if eid else None
    if not e:
        return ""
    role = {"store_manager": "Store Manager", "shift_lead": "Store Manager", "associate": "Associate"}.get(e.get("role", ""), "Associate")
    return f"{e['display_name']} ({role})"


def _facts_block(results: list[dict[str, Any]], limit: int = 14000) -> str:
    parts = []
    for r in results:
        if r.get("error") or not r.get("facts"):
            continue
        parts.append(f"[{r['source_label']}]\n" + "\n".join(f"- {f}" for f in r["facts"]))
    return "\n\n".join(parts)[:limit]


def _messages(history: list[dict[str, str]], final_user: str) -> list[dict[str, str]]:
    msgs: list[dict[str, str]] = []
    for h in history:
        if not msgs and h["role"] != "user":
            continue
        if msgs and msgs[-1]["role"] == h["role"]:
            msgs[-1]["content"] += "\n" + h["text"]
        else:
            msgs.append({"role": h["role"], "content": h["text"]})
    if msgs and msgs[-1]["role"] == "user":
        msgs.pop()  # unanswered previous question
    msgs.append({"role": "user", "content": final_user})
    return msgs


_ID = re.compile(r"\b(?:SIT|PRP|TSK|RULE|ALT|ASN|PUB|BLK)-[A-Z0-9][A-Z0-9-]*\b|#\d{4,8}")
_TIME = re.compile(r"\b\d{1,2}:\d{2}\s?(?:AM|PM)\b", re.I)


def _verify(lines: list[str], facts_text: str) -> list[str] | None:
    """Drop lines that mention an ID or clock time that no tool returned; None if nothing trustworthy is left."""
    low = facts_text.lower()
    keep: list[str] = []
    for i, ln in enumerate(lines):
        bad = [x for x in _ID.findall(ln) if x not in facts_text]
        bad += [x for x in _TIME.findall(ln) if re.sub(r"\s", "", x).lower() not in re.sub(r"\s", "", low)]
        if bad or re.search(r"\bUTC\b|\d{2}:\d{2}Z", ln):
            log.warning("LumiX answer line dropped (ungrounded %s): %s", bad, ln[:120])
            if i == 0:
                return None
            continue
        keep.append(ln)
    return keep or None


def _clean(text: str) -> list[str]:
    out = []
    for ln in text.splitlines():
        ln = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ln).replace("**", "").replace("### ", "").strip()
        if ln:
            out.append(ln)
    return out[:10]


# (question pattern, fact-line pattern that must be represented, answer pattern proving it is represented)
# If the model omitted something the question clearly needs, the exact tool fact is appended - never guessed.
_COVERAGE: list[tuple[re.Pattern[str], re.Pattern[str], re.Pattern[str]]] = [
    (re.compile(r"alternative|option|compar|instead|other (way|plan)|choices?", re.I), re.compile(r"^If we do nothing", re.I), re.compile(r"do nothing|baseline|no action", re.I)),
    (re.compile(r"(low|short|run(ning)? out|out of|need).{0,25}stock|stock.{0,20}(low|short|out)|reorder", re.I), re.compile(r"^OUT OF STOCK", re.I), re.compile(r"out of stock|0 available|zero", re.I)),
    (re.compile(r"call(ed)?[ -]?out|absent|sick|who('s| is) (off|out)|missing", re.I), re.compile(r"^CALLED OUT", re.I), re.compile(r"called out|call-out|absent|sick|nobody", re.I)),
    (re.compile(r"double[- ]?book|conflict|overlap", re.I), re.compile(r"DOUBLE-BOOKED", re.I), re.compile(r"double|overlap|conflict", re.I)),
    # explaining a plan: always cite the proposal ID + its status; explaining a problem: always cite the protecting rule
    (re.compile(r"\b(plan|proposal|recommend\w*)\b", re.I), re.compile(r"^Proposal PRP-", re.I), re.compile(r"PRP-\d+|waiting for (a )?(lead|approval)|(not|never|yet to be) (been )?approved|approved by|not applied", re.I)),
    (re.compile(r"\b(why|problem|issue|wrong|risk)\b", re.I), re.compile(r"^Unloading:.*RULE-\d+", re.I), re.compile(r"RULE-\d+|\brule\b|stay(s)? (on|at) the dock|protect\w* .{0,20}crew", re.I)),
]


def _ensure_coverage(question: str, lines: list[str], results: list[dict[str, Any]]) -> list[str]:
    body = " ".join(lines)
    all_facts = [f for r in results if not r.get("error") for f in r.get("facts", [])]
    for q_pat, fact_pat, ans_pat in _COVERAGE:
        if not q_pat.search(question) or ans_pat.search(body):
            continue
        missing = [f for f in all_facts if fact_pat.search(f)][:6]
        if missing:
            log.info("LumiX coverage guard appended %d fact(s) for %s", len(missing), fact_pat.pattern)
            lines = lines + [m[:420] for m in missing]
            body = " ".join(lines)
    return lines


_RULE_REF = re.compile(r"(?:\b[Rr]ule )?\b(RULE-\d+)\b(?: '[^']*')?")
_PLAN_REF = re.compile(r"\b([Pp])roposal PRP-[A-Z0-9-]+(?: \(revision \d+\))?(?: for situation '[^']*')?")
_SIT_REF = re.compile(r"\b([Ss]ituation) SIT-[A-Z0-9-]+")
_ID_PAREN = re.compile(r"\s*\((?:TSK|PRP|SIT|ALT|PUB|BLK)-[A-Z0-9-]+\)")
_ID_LEAD = re.compile(r"\((?:TSK|PRP|SIT|ALT|PUB|BLK)-[A-Z0-9-]+,\s*")
_ID_BARE = re.compile(r"\s*\b(?:TSK|PRP|SIT|ALT|PUB|BLK)-[A-Z0-9-]+\b")


def _present(line: str, rule_names: dict[str, str]) -> str:
    """Display clean-up: internal record IDs (PRP-, SIT-, TSK-, RULE-) mean nothing on the shop floor.

    Grounding (_verify) has already run on the raw line, so IDs were checked against the tool output; here we only hide them.
    Order numbers (#10047) and truck ASNs are kept - staff use those.
    """
    s = _RULE_REF.sub(lambda m: f"the \"{rule_names.get(m.group(1), 'store')}\" rule", line)
    s = _PLAN_REF.sub(lambda m: "The plan" if m.group(1) == "P" else "the plan", s)
    s = _SIT_REF.sub(r"\1", s)
    s = _ID_PAREN.sub("", s)
    s = _ID_LEAD.sub("(", s)
    s = _ID_BARE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s).strip()
    return s[:1].upper() + s[1:] if s else s


_STOP = {
    "what", "which", "who", "whom", "does", "have", "has", "from", "with", "this", "that", "about", "please", "tell", "show", "give",
    "there", "their", "them", "they", "then", "than", "when", "where", "will", "would", "could", "should", "been", "being", "were",
    "want", "name", "names", "other", "than", "right", "now", "today", "currently", "any", "the", "and", "for", "are", "is", "me", "my",
}


def _stems(question: str) -> list[str]:
    q = re.sub(r"\b(other than|except|besides|apart from|excluding|not counting)\s+(the\s+)?\w+", " ", question.lower())  # the excluded person is not what we want
    words = re.findall(r"[a-z0-9#]+", q)
    out: list[str] = []
    for w in words:
        if w in _STOP or len(w) < 3 or w.isdigit() and len(w) < 4:
            continue
        s = w if (w.startswith("#") or w.isdigit()) else w[:4]
        if s not in out:
            out.append(s)
    return out


def _facts_answer(results: list[dict[str, Any]], question: str = "") -> list[str]:
    """No language model available (or its draft was rejected): answer with the facts that match the question, best first.

    Every line is a fact a tool returned, so nothing is invented; we only choose and order them instead of dumping everything.
    """
    lines = [f for r in results if not r.get("error") for f in r.get("facts", [])]
    if not lines:
        return []
    stems = _stems(question)
    if stems:
        scored = []
        for i, ln in enumerate(lines):
            low = ln.lower()
            counts = [len(re.findall(r"(?<![a-z0-9])" + re.escape(s), low)) for s in stems]
            hits = sum(1 for c in counts if c)
            scored.append((hits, i, ln, sum(counts)))
        best = max(h for h, _, _, _ in scored)
        if best > 0:
            floor = max(1, best - 1) if best >= 3 else best
            picked = sorted((t for t in scored if t[0] >= floor), key=lambda t: (-t[0], -t[3], t[1]))[:8]
            return [t[2][:420] for t in picked]
    return [ln[:420] for ln in lines[:12]]


def _facts_by_tool(results: list[dict[str, Any]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in results:
        if r.get("error"):
            continue
        out[r["tool_id"]] = list(r.get("facts") or [])
    return out


def _staff_briefing_line(facts: list[str]) -> str:
    parts: list[str] = []
    for f in facts:
        if f.startswith("Working now"):
            m = re.match(r"Working now \((\d+)\)", f)
            parts.append(f"{m.group(1)} associates on shift now" if m else f.split(":", 1)[0])
        elif f.startswith("CALLED OUT"):
            if "Nobody" in f:
                parts.append("no call-outs today")
            else:
                m = re.match(r"CALLED OUT today \((\d+)\):\s*(.+)", f)
                if m:
                    names = [seg.split("(")[0].strip() for seg in m.group(2).split(";")]
                    n = int(m.group(1))
                    parts.append(f"{n} call-out{'s' if n != 1 else ''}: {', '.join(names)}")
                else:
                    parts.append(f)
        elif f.startswith("Scheduled later today"):
            m = re.match(r"Scheduled later today \((\d+)\)", f)
            if m and int(m.group(1)) > 0:
                parts.append(f"{m.group(1)} more scheduled later today")
    if not parts:
        return "Staffing: see the Staff screen for today’s roster."
    text = "; ".join(parts)
    return f"Staffing: {text[0].upper()}{text[1:]}." if text else "Staffing: see the Staff screen for today’s roster."


def _briefing_intro(results: list[dict[str, Any]]) -> str:
    live = _facts_by_tool(results).get("get_live_status", [])
    open_sit = [f for f in live if f.startswith("Open situation")]
    pending = next((f for f in live if "proposal(s) awaiting" in f), "")
    if open_sit:
        return (
            f"Good morning — {len(open_sit)} open situation{'s' if len(open_sit) != 1 else ''} need your attention; "
            "details are numbered below."
        )
    if "0 proposal" not in pending and "awaiting" in pending:
        return "Good morning — no crisis on the board, but a plan is waiting for your decision. See the numbered briefing below."
    return "Good morning — the store is on plan; nothing needs your decision right now. Here is the numbered rundown."


def _briefing_steps(results: list[dict[str, Any]]) -> list[str]:
    """One readable line per briefing topic (always numbered in the UI)."""
    by_tool = _facts_by_tool(results)
    steps: list[str] = []

    live = by_tool.get("get_live_status", [])
    board_bits = [f for f in live if "situation" in f.lower() or "proposal" in f.lower() or "open tasks" in f.lower() or "blocker" in f.lower()]
    if board_bits:
        steps.append("Situations & decisions: " + " ".join(board_bits[:2])[:400])
    else:
        steps.append("Situations & decisions: There are no open situations or pending plans.")

    sit_facts = by_tool.get("get_situations", [])
    detail = next(
        (f for f in sit_facts if f.startswith("Why it is a problem:") or f.startswith("Situation ") or f.startswith("Open situation")),
        None,
    )
    if detail:
        steps.append(detail[:420])

    staff = by_tool.get("list_staff_roster", [])
    if staff:
        steps.append(_staff_briefing_line(staff))

    pick = by_tool.get("get_pickups_live", [])
    if pick:
        steps.append(f"Customer pickups: {pick[0]}"[:420])

    inbound = by_tool.get("get_live_inbound", [])
    if inbound:
        hot = next((f for f in inbound if "late" in f.lower() or "NOT arrived" in f), inbound[0])
        steps.append(f"Inbound: {hot}"[:420])

    kpi = by_tool.get("get_kpis", [])
    if kpi:
        today = next((f for f in kpi if f.startswith("Today so far")), kpi[0])
        steps.append(f"Sales: {today}"[:420])

    fresh = next((f for f in live if f.startswith("All source") or f.startswith("Data freshness")), None)
    if fresh:
        steps.append(fresh[:420])

    return steps[:7]


def _tool_data(results: list[dict[str, Any]], tool_id: str) -> Any:
    return next((r.get("data") for r in results if r["tool_id"] == tool_id and not r.get("error")), None)


def _briefing_card(results: list[dict[str, Any]], now_iso: str, summary: str | None) -> dict[str, Any]:
    """Structured briefing for the dashboard card: one short headline plus a handful of at-a-glance tiles.

    Everything here is read from the same tool data the numbered text is built from; nothing is invented.
    """
    from backend.app.lumix.tools.fmt import duration_minutes, money, t12

    by_tool = _facts_by_tool(results)
    live = _tool_data(results, "get_live_status") or {}
    sits = live.get("open_situations") or []
    pending = live.get("proposals_awaiting_decision") or []
    feeds = live.get("feeds") or []
    stale = [f["feed"] for f in feeds if f.get("stale")]

    if sits:
        top = sits[0]
        tone = "risk" if top.get("severity") in ("critical", "high") else "warn"
        text = f"{top['title']}"
        text += " — a plan is ready for your decision." if pending else " — being handled."
        if len(sits) > 1:
            text += f" (+{len(sits) - 1} more)"
    else:
        tone = "ok"
        text = "Store is on plan — nothing needs your decision."
    headline = summary or text

    tiles: list[dict[str, Any]] = []

    pick = _tool_data(results, "get_pickups_live") or {}
    prow = pick.get("pickups") or []
    if prow:
        total = len(prow)
        done = sum(1 for r in prow if r.get("status") == "completed")
        at_risk = len(pick.get("at_risk") or [])
        dues = sorted({r["due"] for r in prow if r.get("status") != "completed"})
        if done == total:
            tiles.append({"key": "pickups", "label": "Customer pickups", "value": f"All {total} done", "detail": "Nothing left to stage", "tone": "ok"})
        else:
            tiles.append(
                {
                    "key": "pickups",
                    "label": "Customer pickups",
                    "value": f"{total - at_risk} of {total} on track",
                    "detail": (f"{at_risk} at risk · " if at_risk else "") + (f"due {dues[0]}" if dues else f"{done} done"),
                    "tone": "risk" if at_risk else "ok",
                }
            )

    ships = (_tool_data(results, "get_live_inbound") or {}).get("shipments") or []
    if ships:
        s = next((x for x in ships if x.get("unloading_task")), None) or next((x for x in ships if (x.get("late_minutes") or 0) > 5), None) or ships[0]
        late = int(s.get("late_minutes") or 0)
        arrived = bool(s.get("arrived"))
        if arrived and late > 5:
            value, tone_i = f"{duration_minutes(late)} late", "warn"
        elif arrived:
            value, tone_i = "Arrived on time", "ok"
        elif late > 0:
            value, tone_i = f"{duration_minutes(late)} overdue", "risk"
        else:
            value, tone_i = f"Due {s.get('expected')}", "neutral"
        bits = [s.get("vendor") or "", s.get("dock") or "", f"{s['units']} units" if s.get("units") else ""]
        tiles.append({"key": "inbound", "label": "Inbound truck", "value": value, "detail": " · ".join(b for b in bits if b), "tone": tone_i})

    working = later = 0
    called: list[str] = []
    for f in by_tool.get("list_staff_roster", []):
        m = re.match(r"Working now \((\d+)\)", f)
        if m:
            working = int(m.group(1))
        m = re.match(r"Scheduled later today \((\d+)\)", f)
        if m:
            later = int(m.group(1))
        m = re.match(r"CALLED OUT today \((\d+)\):\s*(.+)", f)
        if m:
            called = [seg.split("(")[0].strip() for seg in m.group(2).split(";")]
    if working or called:
        detail = f"{len(called)} called out: {', '.join(called)}" if called else "No call-outs"
        if later:
            detail += f" · {later} more later"
        tiles.append({"key": "team", "label": "Team on shift", "value": f"{working} working", "detail": detail, "tone": "warn" if called else "ok"})

    kpi = _tool_data(results, "get_kpis") or {}
    today = kpi.get("today") or {}
    if today.get("hours") and today.get("sales") is not None:
        target = next((t for t in kpi.get("targets") or [] if t.get("metric") == "net_sales"), None)
        detail = f"{today.get('tx')} transactions"
        if target and float(target.get("target_value") or 0):
            pct = float(today["sales"]) / float(target["target_value"]) * 100
            detail = f"{pct:.0f}% of {money(target['target_value'])} target · {today.get('tx')} sales"
        tiles.append({"key": "sales", "label": "Sales today", "value": money(today["sales"]), "detail": detail, "tone": "neutral"})

    open_id = sits[0]["id"] if sits else None
    top_type = sits[0].get("type") if sits else None
    primary_key = None
    if open_id and pending:
        if top_type == "inbound_delay":
            primary_key = "inbound"
        elif top_type == "staff_callout":
            primary_key = "pickups"
        else:
            primary_key = "pickups"
    for t in tiles:
        needs = t["tone"] in ("risk", "warn") and bool(pending)
        t["status_label"] = "Needs you" if needs else "On plan" if t["tone"] == "ok" else "Watch"
        t["start_here"] = bool(primary_key and t["key"] == primary_key and pending)
        if t["start_here"] and open_id:
            t["link"] = f"/lead/situations/{open_id}"
        elif t["key"] == "pickups":
            t["link"] = "/lead/inventory" + ("?risk=1" if needs else "")
        elif t["key"] == "inbound":
            t["link"] = f"/lead/situations/{open_id}" if open_id and top_type == "inbound_delay" and pending else "/lead/inbound"
        elif t["key"] == "team":
            t["link"] = "/lead/staff"
        elif t["key"] == "sales":
            t["link"] = "lumix:sales"
        else:
            t["link"] = "/lead/dashboard"

    return {
        "headline": headline,
        "tone": tone,
        "as_of": t12(now_iso),
        "tiles": tiles,
        "fresh": {"ok": not stale, "stale": stale},
        "open_situation_id": open_id,
    }


def _compose_briefing(g: dict[str, Any]) -> dict[str, Any]:
    results = g["results"]
    facts_text = _facts_block(results)
    failed = [r["source_label"] for r in results if r.get("error")]
    intro: str | None = None
    composer = "briefing_template"

    if facts_text and bedrock.llm_available():
        user = (
            f"STORE TIME NOW: {g['now_label']}\n\n"
            f"Write exactly ONE short sentence (max 25 words) for a store manager morning summary. "
            f"Lead with the most urgent item if any; otherwise say the store is on plan. "
            f"Describe the situation as it is NOW: if a plan has already been approved and published, say the plan is in place and "
            f"being monitored, and do not describe its pickups as still at risk.\n\nFACTS:\n{facts_text}"
        )
        text = bedrock.complete_sync(
            system="You write one plain sentence only. No bullets, no markdown.",
            messages=[{"role": "user", "content": user}],
            max_tokens=90,
            temperature=0.0,
        )
        if text:
            verified = _verify(_clean(text), facts_text)
            if verified:
                intro = verified[0]
                composer = "briefing_llm_intro"

    if not intro:
        intro = _briefing_intro(results)

    steps = _briefing_steps(results)
    if not steps:
        out = dict(g["degraded_base"] if failed else g["base"])
        msg = (
            f"I couldn't read {', '.join(failed)} just now. Try again in a moment."
            if failed
            else "I could not build the morning briefing from store data."
        )
        out["blocks"] = [{"kind": "paragraph", "text": msg}]
        return out

    out = dict(g["base"])
    from backend.app.lumix.sanitize import sanitize_blocks

    out["blocks"] = sanitize_blocks([{"kind": "paragraph", "text": intro}, {"kind": "steps", "items": steps}])
    out["evidence_refs"] = _refs(g)
    out["briefing"] = _briefing_card(results, g["now"], intro if composer == "briefing_llm_intro" else None)
    out["meta"] = {"composer": composer, "planner": g.get("trace"), "failed_tools": failed}
    return out


def _refs(g: dict[str, Any]) -> list[dict[str, Any]]:
    refs = []
    for r in g["results"]:
        if r.get("error") or not r.get("facts"):
            continue
        refs.append(
            {
                "ref_id": f"tool:{r['tool_id']}",
                "label": r["source_label"],
                "source_system": _SYSTEM_BY_TOOL.get(r["tool_id"], "planner"),
                "source_label": r["source_label"],
                "observed_at": g["now"],
            }
        )
    return refs


def compose(g: dict[str, Any]) -> dict[str, Any]:
    if "response" in g:
        return g["response"]
    if g.get("trace", {}).get("source") == "briefing":
        return _compose_briefing(g)
    results = g["results"]
    facts_text = _facts_block(results)
    failed = [r["source_label"] for r in results if r.get("error")]
    composer = "facts"
    lines: list[str] | None = None

    if facts_text and bedrock.llm_available():
        who = f"ASKED BY: {g['asker']} - 'my', 'me' and 'I' mean this person; address them as 'you'.\n" if g.get("asker") else ""
        user = f"STORE TIME NOW: {g['now_label']}\n{who}\nFACTS:\n{facts_text}\n\nQUESTION: {g['question']}"
        text = bedrock.complete_sync(
            system=_ANSWER_SYSTEM, messages=_messages(g["history"], user), max_tokens=650, temperature=0.0
        )
        if text:
            lines = _verify(_clean(text), facts_text)
            if not lines:
                # The first draft used an ID or time that no tool returned. Ask once more, strictly from FACTS.
                retry = bedrock.complete_sync(
                    system=_ANSWER_SYSTEM,
                    messages=_messages(
                        g["history"],
                        user
                        + "\n\nIMPORTANT: your previous draft contained a time, name or order number that is not in FACTS. "
                        "Answer again using only values copied exactly from FACTS. If FACTS do not contain the answer, say what is missing.",
                    ),
                    max_tokens=650,
                    temperature=0.0,
                )
                if retry:
                    lines = _verify(_clean(retry), facts_text)
            if lines:
                composer = "llm"
                lines = _ensure_coverage(g["question"], lines, results)
            elif text:
                log.info("LumiX compose: Bedrock replied but wording failed verification → using FALLBACK facts")

    if not lines:
        if facts_text and bedrock.llm_available():
            log.info("LumiX compose: using FALLBACK facts (no verified model wording)")
        elif not bedrock.llm_available():
            log.info("LumiX compose: using FALLBACK facts (Bedrock not configured or in cooldown)")
        lines = _facts_answer(results, g["question"])

    if not lines:
        out = dict(g["degraded_base"] if failed else g["base"])
        msg = (
            f"I couldn't read {', '.join(failed)} just now. Try again in a moment."
            if failed
            else "I looked through the live store state and the database but found nothing that answers that. "
            "I can answer about the current situation and plan, deferred tasks, pickups, the inbound truck, staff, stock, sales, policies and SOPs."
        )
        out["blocks"] = [{"kind": "paragraph", "text": msg}]
        return out

    out = dict(g["base"])
    lines = [x for x in (_present(ln, g.get("rule_names", {})) for ln in lines) if x] or lines
    blocks: list[dict[str, Any]] = [{"kind": "paragraph", "text": lines[0]}]
    if len(lines) > 1:
        # Supporting facts, not an ordered procedure: render as fact rows rather than numbered steps.
        blocks.append({"kind": "bullets", "items": lines[1:]})
    from backend.app.lumix.sanitize import sanitize_blocks

    out["blocks"] = sanitize_blocks(blocks)
    out["evidence_refs"] = _refs(g)
    out["meta"] = {"composer": composer, "planner": g.get("trace"), "failed_tools": failed}
    return out


# ---------------------------------------------------------------------------------------------
def chat(
    state: RuntimeState,
    question: str,
    *,
    app_role: str = "lead",
    anchor: dict[str, Any] | None = None,
    history: list[dict[str, str]] | None = None,
    employee_id: str | None = None,
) -> dict[str, Any]:
    """Single-call convenience (tests, scripts). The API uses plan_chat/gather/compose so no lock is held during LLM calls."""
    planned = plan_chat(question, history=history, anchor=anchor, app_role=app_role, employee_id=employee_id)
    return compose(gather(state, planned))


def morning_briefing(state: RuntimeState, *, app_role: str = "lead") -> dict[str, Any]:
    return compose(gather(state, plan_briefing()))
