"""Ask LumiX a batch of free-form questions in-process (live state + real DB + Bedrock) and print the answers."""
import sys

from backend.app.lumix import chat as lchat
from backend.app.runtime import persist, store
from backend.app.runtime.engine import detect

QUESTIONS = [
    "is anything running late today?",
    "how many people are working right now?",
    "can Emily Chen pick orders?",
    "how many hours has Marcus worked this week?",
    "what's in order #10042?",
    "do we have iPads in stock?",
    "what is on the Regional Electronics truck?",
    "what's the return policy?",
    "how do I check in a truck at the dock?",
    "what events are happening today?",
    "who do I call about the dock?",
    "how much money is at risk?",
    "tell me about Sofia Martinez",
    "who can cover fitting rooms this afternoon?",
    "which orders are due at 4 PM?",
    "should I approve the plan?",
    "what is the capital of France?",
    "is the data fresh?",
    "any blockers reported?",
    "what happened so far this shift?",
]

state = store.load()


def fn(s, emit):
    sc = s.scenarios["scenarios"][0]
    s.clock.set_anchor(sc["event_at"], "paused")
    for h in s.heartbeats:
        h["last_observed_at"] = sc["event_at"]
    persist.persist_clock(s)
    detect(s, sc, emit)


store.transact(fn)
for q in sys.argv[1:] or QUESTIONS:
    planned = lchat.plan_chat(q, history=[], anchor=None, app_role="lead")
    g = store.transact(lambda s, _e: lchat.gather(s, planned))
    out = lchat.compose(g)
    meta = out.get("meta") or {}
    print(f"\nQ: {q}\n   [{out['status']}, {meta.get('composer')}, tools={[t for t, _ in planned.get('plan', [])]}]")
    for b in out["blocks"]:
        if b["kind"] == "paragraph":
            print("  ", b["text"])
        else:
            for i in b["items"]:
                print("   -", i[:230])
