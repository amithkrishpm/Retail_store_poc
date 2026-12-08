"""One-off: drop an employee from frontend mock snapshot (fixtures are source of truth for DB reset)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SNAP = REPO / "frontend/src/mocks/data/snapshot.json"


def main() -> None:
    eid = sys.argv[1] if len(sys.argv) > 1 else "EMP-04-002"
    repl = sys.argv[2] if len(sys.argv) > 2 else "EMP-04-003"
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    snap["employees"] = [e for e in snap["employees"] if e.get("employee_id") != eid]
    snap["skills"] = [s for s in snap["skills"] if s.get("employee_id") != eid]
    snap["roster"] = [r for r in snap["roster"] if r.get("employee_id") != eid]
    snap["users"] = [u for u in snap["users"] if u.get("employee_id") != eid]
    for t in snap.get("tasks", []):
        for k in ("assigned_to", "assigned_by", "completed_by"):
            if t.get(k) == eid:
                t[k] = repl
    for ta in snap.get("task_assignments", []):
        if ta.get("employee_id") == eid:
            ta["employee_id"] = repl
    raw = json.dumps(snap).replace(eid, repl)
    snap = json.loads(raw)
    SNAP.write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8")
    print(f"purged {eid} -> {repl} in {SNAP}")


if __name__ == "__main__":
    main()