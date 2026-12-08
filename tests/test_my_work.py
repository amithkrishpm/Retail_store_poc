"""LumiX answers personal questions from the asker's own work, never from the whole store."""

from __future__ import annotations

import pytest

from backend.app.lumix import chat as lchat
from backend.app.lumix.tools.live import get_my_work
from backend.app.runtime import engine, persist, store
from backend.app.runtime.engine import apply_approval, detect
from backend.app.runtime.views import plan_banner, proposal_view


@pytest.fixture()
def published(monkeypatch):
    s = store.reset_state()
    sc = s.scenarios["scenarios"][0]
    s.clock.set_anchor(sc["event_at"], "running")
    detect(s, sc, lambda *_a, **_k: None)
    monkeypatch.setattr(persist, "queue_assignment", lambda _row: None)
    monkeypatch.setattr(persist, "flush", lambda _s: None)
    pid = next(p["proposal_id"] for p in s.proposals if p["status"] == "proposed")
    pv = proposal_view(s, pid)
    alt = next(a for a in pv["alternatives"] if a["alternative_id"] == pv["recommended_alternative_id"])
    emp = {e["display_name"]: e["employee_id"] for e in s.snapshot["employees"]}
    apply_approval(s, pid, alt, [], emp["Sarah Mitchell"], "r1", lambda *_a, **_k: None)
    yield s, emp
    store.reset_state()


def _facts(s, who: str, question: str = "") -> str:
    _data, facts = get_my_work(s, {}, {"employee_id": who, "question": question})
    return "\n".join(facts)


def test_each_person_sees_only_their_own_tasks(published):
    s, emp = published
    david = _facts(s, emp["David Kim"])
    tyler = _facts(s, emp["Tyler Brooks"])
    emily = _facts(s, emp["Emily Chen"])
    assert "David Kim has" in david and "#10047" in david and "#10048" in david
    assert "Tyler Brooks has" in tyler and "Unload Late Truck" in tyler
    open_tasks = tyler.split("Next up for you")[0]
    assert "BOPIS Pick" not in open_tasks
    assert "Emily Chen has" in emily and "#10041" in emily


def test_changes_are_worded_for_the_viewer(published):
    s, emp = published
    david = _facts(s, emp["David Kim"], "what changed in my plan?")
    assert "now yours" in david or "Plan revision" in david
    tyler = _facts(s, emp["Tyler Brooks"], "what changed in my plan?")
    assert "handed to David Kim" in tyler.lower() or "david kim" in tyler.lower() or "reassigned" in tyler.lower()


def test_banner_is_filtered_per_viewer(published):
    s, emp = published
    david = plan_banner(s, emp["David Kim"])
    tyler = plan_banner(s, emp["Tyler Brooks"])
    david_changes = david.get("changes") or []
    assert any("10047" in c["what"] or "pickup" in c["what"].lower() for c in david_changes)
    tyler_changes = (tyler or {}).get("changes") or []
    assert any("handed" in c["what"].lower() or "no longer" in c["what"].lower() for c in tyler_changes)


def test_notification_text_is_descriptive(published):
    s, emp = published
    note = next(n for n in s.notifications if n["recipient"] == emp["David Kim"] and n["kind"] == "plan_change")
    assert note["body"]


def test_plan_chat_routes_my_work_to_personal_scope(published):
    s, emp = published
    plan = lchat.plan_chat("what are my tasks?", app_role="associate", employee_id=emp["David Kim"])
    tools = [t for t, _ in plan.get("plan", [])]
    assert "get_my_work" in tools