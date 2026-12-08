"""Offline evaluation of LumiX answers against the real DB + live runtime state (in-process, no server needed).

Usage:  python scripts/eval_lumix.py [--no-inject] [--only SUBSTRING] [--facts]
Each case lists the tools that MUST be chosen and phrases that MUST appear in the answer text.
--facts prints the grounded facts instead of the final wording.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from backend.app.lumix import chat as lchat
from backend.app.runtime import engine, persist, store
from backend.app.runtime.engine import detect

# (question, tools that must be planned, phrases (lower-case) that must appear in the final answer, history)
CASES: list[tuple[str, list[str], list[str], list[dict]]] = [
    ("what is the situation here?", ["get_situations", "get_proposal"], ["sit-0002", "regional electronics", "2:20 pm"], []),
    ("why is it a problem?", ["get_situations"], ["tyler brooks", "rule-001"], []),
    ("why did you recommend this plan?", ["get_proposal"], ["prp-0004", "reassign"], []),
    ("what are the alternatives?", ["get_proposal"], ["sarah mitchell", "do nothing"], []),
    ("which tasks are pending or deferred?", ["get_plan_changes"], ["tsk-pu-007"], []),
    ("when will the truck be unloaded?", ["get_live_inbound"], ["asn-2026-11-27-003"], []),
    ("which pickups are at risk?", ["get_pickups_live"], ["#10047", "#10048"], []),
    ("who is picking order #10047?", ["get_pickups_live"], ["tyler brooks"], []),
    ("what is David Kim doing right now?", ["get_task_board"], ["tsk-flr-010"], []),
    ("what happens if we do nothing?", ["get_proposal"], ["do nothing"], []),
    ("can Sarah cover instead?", ["get_proposal"], ["sarah mitchell"], []),
    ("who is on shift and who called out?", ["list_staff_roster"], [], []),
    ("how many pickup orders are there in total and what are they worth?", ["list_pickup_orders"], ["11"], []),
    ("is Regional Electronics usually late?", ["get_vendor_reliability"], ["regional electronics"], []),
    ("what is low on stock right now?", ["search_inventory"], [], []),
    ("how are sales vs our Black Friday target?", ["get_kpis"], ["target"], []),
    ("what is our price match policy?", ["search_knowledge"], [], []),
    ("has this happened before?", ["list_past_situations"], [], []),
    ("what time is it?", ["get_live_status"], ["pm"], []),
    ("hi", [], ["lumix"], []),
    ("approve the plan", [], ["proposal screen"], []),
    # follow-ups that rely on conversation history
    (
        "and which tasks does that move?",
        ["get_plan_changes"],
        ["tsk-pu-007"],
        [
            {"role": "user", "text": "why did you recommend this plan?"},
            {"role": "assistant", "text": "I recommended reassigning pickups #10047 and #10048 to David Kim because Tyler Brooks is on the unloading crew after the late truck arrival."},
        ],
    ),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-inject", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--facts", action="store_true")
    args = ap.parse_args()

    state = store.load()
    if not args.no_inject:
        def fn(s, emit):
            sc = s.scenarios["scenarios"][0]
            s.clock.set_anchor(sc["event_at"], "paused")
            for h in s.heartbeats:
                h["last_observed_at"] = sc["event_at"]
            persist.persist_clock(s)
            detect(s, sc, emit)
        store.transact(fn)
    print("situations:", [(x["situation_id"], x["status"]) for x in state.situations], "| now:", state.logical_now())

    ok = bad = 0
    for q, need_tools, need_text, hist in CASES:
        if args.only and args.only.lower() not in q.lower():
            continue
        t0 = time.time()
        planned = lchat.plan_chat(q, history=hist, anchor=None, app_role="lead")
        tools = [t for t, _ in planned.get("plan", [])]
        g = store.transact(lambda s, _e: lchat.gather(s, planned))
        if args.facts and "results" in g:
            out = {"blocks": [{"kind": "steps", "items": [f for r in g["results"] for f in r["facts"]]}]}
        else:
            out = lchat.compose(g)
        text = " ".join(
            [b.get("text", "") for b in out["blocks"] if b["kind"] == "paragraph"]
            + [i for b in out["blocks"] if b["kind"] == "steps" for i in b["items"]]
        )
        miss_tools = [t for t in need_tools if t not in tools]
        miss_text = [p for p in need_text if p not in text.lower()]
        flag = "PASS" if not miss_tools and not miss_text else "FAIL"
        ok += flag == "PASS"
        bad += flag == "FAIL"
        meta = out.get("meta") or {}
        print(f"\n[{flag}] {q}   ({time.time() - t0:.1f}s, composer={meta.get('composer')}, tools={tools})")
        if miss_tools:
            print("   missing tools:", miss_tools)
        if miss_text:
            print("   missing text :", miss_text)
        for b in out["blocks"]:
            if b["kind"] == "paragraph":
                print("   ", b["text"])
            else:
                for i in b["items"]:
                    print("    -", i)
        for r in g.get("results", []) if isinstance(g, dict) else []:
            if r.get("error"):
                print("   TOOL ERROR:", r["tool_id"], r["error"])
    print(f"\n{ok} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
