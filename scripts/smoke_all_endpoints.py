"""Hit every read endpoint + LumiX chat/briefing like the browser does (cookies + CSRF).

Usage:  python scripts/smoke_all_endpoints.py [--base http://127.0.0.1:8010]
Without --inject it does not call approve/reject/demo actions, so runtime state is not changed.
With --inject it triggers the demo late-truck scenario and checks LumiX's answers about the situation, plan and tasks.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

LEAD_EMAIL = "sarah.mitchell@example.invalid"
ASSOCIATE_EMAIL = "david.kim@example.invalid"
PASSWORD = "g10x-demo-only"

CHAT_QUESTIONS = [
    "hi",
    "Who can cover fitting rooms this afternoon?",
    "How are sales vs our Black Friday target?",
    "Is Regional Electronics usually late?",
    "What's low on stock right now?",
    "What is our price match policy?",
    "Which pickups are due soon?",
    "Can you approve the plan?",
]

# Asked only after the demo situation exists (--inject). (question, phrases that must appear in the answer, lower-case)
SITUATION_QUESTIONS = [
    ("What is the situation here?", ["sit-", "regional electronics"]),
    ("Why is it a problem?", ["david kim"]),
    ("Why did you recommend this plan?", ["prp-", "defer"]),
    ("What are the alternatives?", ["sarah mitchell", "do nothing"]),
    ("Which tasks are pending or deferred?", ["tsk-flr-010"]),
    ("When will the Regional Electronics truck be unloaded?", ["2:25 pm"]),
    ("Which pickups are at risk?", ["#10047", "#10048"]),
]


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, object, float]:
        headers = {"Accept": "application/json"}
        data = None
        if method != "GET":
            headers["Content-Type"] = "application/json"
            csrf = next((c.value for c in self.jar if c.name == "csrf_token"), "")
            headers["X-CSRF-Token"] = csrf
            data = json.dumps(body or {}).encode()
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        t0 = time.perf_counter()
        try:
            with self.opener.open(req, timeout=60) as resp:
                raw = resp.read()
                status = resp.status
        except urllib.error.HTTPError as e:
            raw = e.read()
            status = e.code
        dt = time.perf_counter() - t0
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = raw[:200]
        return status, payload, dt


def _unwrap(payload):
    return payload.get("data", payload) if isinstance(payload, dict) else payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8010")
    ap.add_argument("--inject", action="store_true", help="inject the demo late-truck situation first (changes runtime state)")
    args = ap.parse_args()

    failures: list[str] = []

    def check(c: Client, method: str, path: str, body: dict | None = None, ok=(200, 204)):
        status, payload, dt = c.call(method, path, body)
        mark = "OK  " if status in ok else "FAIL"
        print(f"{mark} {status} {dt:5.2f}s {method:4} {path}")
        if status not in ok:
            failures.append(f"{method} {path} -> {status}: {json.dumps(payload, default=str)[:300]}")
        return _unwrap(payload)

    lead = Client(args.base)
    check(lead, "GET", "/ready")
    check(lead, "GET", "/health")
    cfg = check(lead, "GET", "/api/v1/auth/config")
    if isinstance(cfg, dict):
        print(f"     demo_mode={cfg.get('demo_mode')} accounts={[a['email'] for a in cfg.get('demo_accounts', [])]}")
    check(lead, "POST", "/api/v1/auth/login", {"email": LEAD_EMAIL, "password": PASSWORD})
    check(lead, "GET", "/api/v1/auth/me")

    for path in [
        "/api/v1/clock",
        "/api/v1/freshness",
        "/api/v1/dashboard/summary",
        "/api/v1/events/feed",
        "/api/v1/timeline?view=current",
        "/api/v1/situations",
        "/api/v1/proposals",
        "/api/v1/tasks",
        "/api/v1/tasks/plan-change",
        "/api/v1/blockers/reasons",
        "/api/v1/blockers",
        "/api/v1/notifications",
        "/api/v1/staff",
        "/api/v1/shipments",
        "/api/v1/pickups",
        "/api/v1/inventory",
        "/api/v1/rules",
        "/api/v1/rules/executions",
        "/api/v1/audit",
        "/api/v1/executed",
        "/api/v1/sop",
        "/api/v1/demo/state",
    ]:
        check(lead, "GET", path)

    sits = check(lead, "GET", "/api/v1/situations")
    if isinstance(sits, list) and sits:
        sid = sits[0].get("situation_id")
        check(lead, "GET", f"/api/v1/situations/{sid}")
        check(lead, "GET", f"/api/v1/situations/{sid}/events")
        pid = sits[0].get("current_proposal_id")
        if pid:
            check(lead, "GET", f"/api/v1/proposals/{pid}")
            check(lead, "POST", f"/api/v1/proposals/{pid}/explain")
    else:
        print("     (no situations yet: trigger the scenario from the Demo console to test proposal endpoints)")

    tasks = check(lead, "GET", "/api/v1/tasks")
    if isinstance(tasks, list) and tasks:
        check(lead, "GET", f"/api/v1/tasks/{tasks[0].get('task_id')}")

    print("\n--- LumiX briefing (lead) ---")
    brief = check(lead, "GET", "/api/v1/assistant/briefing")
    _print_answer(brief)

    print("\n--- LumiX chat (lead) ---")
    for q in CHAT_QUESTIONS:
        ans = check(lead, "POST", "/api/v1/assistant/chat", {"message": q})
        print(f"     Q: {q}")
        _print_answer(ans)
        if isinstance(ans, dict) and not ans.get("blocks"):
            failures.append(f"chat '{q}' returned no blocks")

    if args.inject:
        print("\n--- LumiX on the live situation (demo scenario injected) ---")
        sc_list = (check(lead, "GET", "/api/v1/demo/state") or {}).get("scenarios", [])
        if sc_list:
            check(lead, "POST", "/api/v1/demo/inject", {"scenario_id": sc_list[0]["scenario_id"]})
        history: list[dict] = []
        for q, needles in SITUATION_QUESTIONS:
            ans = check(lead, "POST", "/api/v1/assistant/chat", {"message": q, "history": history[-6:]})
            print(f"     Q: {q}")
            _print_answer(ans)
            text = _answer_text(ans).lower()
            missing = [n for n in needles if n not in text]
            if missing:
                failures.append(f"chat '{q}' is missing {missing}")
            history += [{"role": "user", "text": q}, {"role": "assistant", "text": _answer_text(ans)[:600]}]
        print("     (follow-up with history + proposal anchor)")
        sits = check(lead, "GET", "/api/v1/situations") or []
        pid = sits[0].get("current_proposal_id") if sits else None
        ans = check(
            lead, "POST", "/api/v1/assistant/chat",
            {"message": "and which tasks does that move?", "history": history[-4:], "anchor": {"kind": "proposal", "id": pid} if pid else None},
        )
        _print_answer(ans)
        if "tsk-flr-010" not in _answer_text(ans).lower():
            failures.append("follow-up 'which tasks does that move' did not name TSK-FLR-010")
        ans = check(lead, "POST", "/api/v1/assistant/chat", {"message": "approve the plan"})
        if (ans or {}).get("status") != "refused":
            failures.append("'approve the plan' must be refused (leads approve on the proposal screen)")

    print("\n--- Associate ---")
    assoc = Client(args.base)
    check(assoc, "GET", "/api/v1/auth/config")
    check(assoc, "POST", "/api/v1/auth/login", {"email": ASSOCIATE_EMAIL, "password": PASSWORD})
    check(assoc, "GET", "/api/v1/tasks")
    check(assoc, "GET", "/api/v1/notifications")
    ans = check(assoc, "POST", "/api/v1/assistant/chat", {"message": "What's low on stock right now?"})
    _print_answer(ans)

    print()
    if failures:
        print(f"{len(failures)} FAILURE(S):")
        for f in failures:
            print(" -", f)
        return 1
    print("ALL ENDPOINTS OK")
    return 0


def _answer_text(ans) -> str:
    if not isinstance(ans, dict):
        return ""
    parts: list[str] = []
    for b in ans.get("blocks") or []:
        parts.append(str(b.get("text", "")) if b.get("kind") == "paragraph" else " ".join(str(i) for i in b.get("items") or []))
    return " ".join(parts)


def _print_answer(ans) -> None:
    if not isinstance(ans, dict):
        return
    print(f"     status={ans.get('status')} evidence={[e.get('label') for e in ans.get('evidence_refs') or []]}")
    for b in ans.get("blocks") or []:
        if b.get("kind") == "paragraph":
            print(f"       {str(b.get('text'))[:160]}")
        else:
            for it in (b.get("items") or [])[:4]:
                print(f"       - {str(it)[:150]}")


if __name__ == "__main__":
    sys.exit(main())
