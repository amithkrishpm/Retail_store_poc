"""After a published plan, calm replay must put pickups back on Tyler so 2-at-risk returns."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.runtime.demo_baseline import restore_calm_baseline
from backend.app.runtime.engine import analyse, anchor_dock_to_late_arrival, detect, scenario_by_id, task, task_assignees
from backend.app.runtime.state import fresh_state, load_scenarios


SNAPSHOT = Path(__file__).resolve().parent.parent / "frontend/src/mocks/data/snapshot.json"


def test_restore_after_simulated_publish_brings_back_two_at_risk():
    st = fresh_state(json.loads(SNAPSHOT.read_text(encoding="utf-8")), load_scenarios())
    sc = scenario_by_id(st, st.scenarios["scenarios"][0]["scenario_id"])
    # simulate prior approval: David now owns the dock-crew pickups
    for tid in ("TSK-PU-007", "TSK-PU-008"):
        t = task(st, tid)
        t["assigned_to"] = "EMP-04-006"
        for a in st.snapshot["task_assignments"]:
            if a["task_id"] == tid:
                a["employee_id"] = "EMP-04-006"
    a_bad = analyse(st, sc)
    assert len(a_bad.at_risk) == 0

    restore_calm_baseline(st)
    dock = task(st, sc["trigger"]["task_id"])
    anchor_dock_to_late_arrival(st, dock, sc["event_at"])
    a_ok = analyse(st, sc)
    assert len(a_ok.at_risk) == 2
    assert task_assignees(st, task(st, "TSK-PU-007")) == ["EMP-04-008"]

    st.clock.set_anchor(sc["event_at"], "paused")

    def emit(*_):
        pass

    detect(st, sc, emit)
    sit = st.situations[-1]
    assert "2 of 8" in sit["title"]
    prop = next(p for p in st.proposals if p["situation_id"] == sit["situation_id"])
    assert prop["frozen"]["recommended"] == "ALT-REASSIGN"