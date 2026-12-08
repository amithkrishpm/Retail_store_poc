"""Morning briefing is always a short intro plus numbered steps."""

from __future__ import annotations

from backend.app.lumix.chat import _briefing_steps, _compose_briefing


def _gathered():
    return {
        "base": {
            "status": "answered",
            "blocks": [],
            "citations": [],
            "evidence_refs": [],
            "trace_id": "t",
            "degraded": False,
            "answered_at": "2026-11-27T14:00:00Z",
            "clarification_question": None,
        },
        "degraded_base": {"status": "degraded", "blocks": [], "citations": [], "evidence_refs": [], "trace_id": "t", "degraded": True, "answered_at": "2026-11-27T14:00:00Z", "clarification_question": None},
        "now": "2026-11-27T19:00:00Z",
        "now_label": "2:00 PM",
        "question": "morning briefing",
        "history": [],
        "trace": {"source": "briefing"},
        "results": [
            {
                "tool_id": "get_live_status",
                "source_label": "Live status",
                "facts": [
                    "There are no open situations right now.",
                    "0 proposal(s) awaiting a lead decision; 42 open tasks on the task board; 0 open blockers.",
                    "All source data feeds are fresh.",
                ],
            },
            {
                "tool_id": "list_staff_roster",
                "source_label": "Roster",
                "facts": [
                    "Working now (3): A (associate, Z-FLR, 12:00 PM to 8:00 PM); B (associate, Z-DOCK, 12:00 PM to 8:00 PM)",
                    "CALLED OUT today (1): Sofia Martinez (associate, Z-FIT, 10:00 AM to 6:00 PM)",
                ],
            },
            {
                "tool_id": "get_pickups_live",
                "source_label": "Pickups",
                "facts": ["Tracked customer pickups: 8 orders (0 completed, 8 open), due at 2:20 PM; none at risk."],
            },
            {
                "tool_id": "get_live_inbound",
                "source_label": "Inbound",
                "facts": ["ASN-1 from Vendor: at_dock, checked in at 1:55 PM (25 minutes late); dock D-2; 96 units."],
            },
            {
                "tool_id": "get_kpis",
                "source_label": "KPIs",
                "facts": ["Today so far (6 completed trading hour(s)): $24,000 net sales from 340 transactions. That is 26% of the $92,000 Black Friday target."],
            },
        ],
    }


def test_briefing_steps_are_topics_not_name_dump():
    steps = _briefing_steps(_gathered()["results"])
    staff = next(s for s in steps if s.startswith("Staffing:"))
    assert "3 associates on shift" in staff
    assert "Sofia Martinez" in staff
    assert "A (associate" not in staff


def test_compose_briefing_always_has_numbered_block():
    out = _compose_briefing(_gathered())
    kinds = [b["kind"] for b in out["blocks"]]
    assert kinds[0] == "paragraph"
    assert "steps" in kinds
    steps = next(b for b in out["blocks"] if b["kind"] == "steps")
    assert len(steps["items"]) >= 4