"""Quick smoke test against a running backend (http://127.0.0.1:8000)."""
from __future__ import annotations

import json
import sys
import urllib.request
from http.cookiejar import CookieJar

BASE = "http://127.0.0.1:8000"


def main() -> int:
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def get(path: str):
        return json.loads(opener.open(BASE + path).read())

    def post(path: str, body: dict | None = None):
        csrf = next((c.value for c in jar if c.name == "csrf_token"), None)
        req = urllib.request.Request(
            BASE + path,
            json.dumps(body or {}).encode(),
            {"Content-Type": "application/json", "X-CSRF-Token": csrf or ""},
            method="POST",
        )
        return json.loads(opener.open(req).read())

    ready = get("/ready")
    assert ready["status"] == "ready", ready

    get("/api/v1/auth/config")
    cfg = get("/api/v1/auth/config")
    email = next(a["email"] for a in cfg["demo_accounts"] if "james" in a["email"].lower())
    post("/api/v1/auth/login", {"email": email, "password": cfg["demo_password"]})
    post("/api/v1/demo/replay", {"until": "2026-11-27T19:00:00Z"})
    sits = get("/api/v1/situations")
    assert sits, "expected situation after replay"
    pid = sits[0]["current_proposal_id"]
    assert pid, "expected proposal"
    exp = post(f"/api/v1/proposals/{pid}/explain", {})
    assert exp["status"] in ("answered", "degraded"), exp

    print("smoke ok:", len(sits), "situations,", exp["status"])
    return 0


if __name__ == "__main__":
    sys.exit(main())