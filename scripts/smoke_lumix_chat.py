"""Quick smoke: login + briefing + chat (requires backend on :8000)."""

from __future__ import annotations

import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000/api/v1"


def main() -> int:
    login = json.dumps({"employee_id": "EMP-04-001", "password": "g10x-demo-only"}).encode()
    req = urllib.request.Request(f"{BASE}/auth/login", data=login, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        cookies = resp.headers.get_all("Set-Cookie") or []
    cookie = "; ".join(c.split(";")[0] for c in cookies)
    for path in ("/assistant/briefing",):
        r = urllib.request.Request(f"{BASE}{path}", headers={"Cookie": cookie})
        with urllib.request.urlopen(r, timeout=20) as resp:
            body = json.loads(resp.read())
        print(path, body.get("status"), (body.get("blocks") or [{}])[0].get("text", "")[:120])
    chat_body = json.dumps({"message": "Who called out today?"}).encode()
    r = urllib.request.Request(
        f"{BASE}/assistant/chat",
        data=chat_body,
        headers={"Cookie": cookie, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(r, timeout=25) as resp:
        body = json.loads(resp.read())
    print("chat", body.get("status"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("FAIL", exc)
        sys.exit(1)