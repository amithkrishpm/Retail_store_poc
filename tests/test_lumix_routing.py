"""LumiX question -> data source routing, grounding verifier and coverage guard (no DB, no LLM)."""

from __future__ import annotations

import pytest

from backend.app.lumix import chat as lchat
from backend.app.lumix import planner
from backend.app.lumix.tools.catalog import TOOL_BY_ID, TOOLS


def _tools(q: str) -> list[str]:
    return [t for t, _ in planner.rules_plan(q)]


@pytest.mark.parametrize(
    "question, must_include",
    [
        # the chat issue: situations + proposals + deferred tasks must come from LIVE state, not just shipments/status
        ("what is the situation here?", ["get_situations", "get_proposal"]),
        ("why is it a problem?", ["get_situations", "get_proposal"]),
        ("why did you recommend this plan?", ["get_proposal"]),
        ("what are the alternatives?", ["get_proposal"]),
        ("what happens if we do nothing?", ["get_proposal"]),
        ("which tasks are pending or deferred?", ["get_plan_changes"]),
        ("what gets postponed if I approve?", ["get_plan_changes"]),
        ("when will the truck be unloaded?", ["get_live_inbound"]),
        ("which pickups are at risk?", ["get_pickups_live"]),
        ("who is picking order #10047?", ["get_pickups_live"]),
        ("what is David Kim doing right now?", ["get_task_board"]),
        ("is Regional Electronics usually late?", ["get_vendor_reliability"]),
        ("who called out today?", ["list_staff_roster"]),
        ("what is low on stock?", ["search_inventory"]),
        ("how are sales vs target?", ["get_kpis"]),
        ("what is our price match policy?", ["search_knowledge"]),
        ("what does the SOP say about receiving?", ["search_sop"]),
        ("has this happened before?", ["list_past_situations"]),
        ("any handover notes?", ["get_handover_notes"]),
        ("who do I escalate to?", ["get_contacts"]),
        ("whose certification is expiring?", ["list_certifications"]),
        ("how many pickup orders in total?", ["list_pickup_orders"]),
    ],
)
def test_question_routes_to_the_right_source(question, must_include):
    got = _tools(question)
    assert all(t in got for t in must_include), (question, got)


def test_who_is_picking_does_not_dump_the_whole_roster():
    assert "list_staff_roster" not in _tools("who is picking order #10047?")


def test_unknown_question_falls_back_to_live_situation_plan():
    plan, trace = planner.make_plan("blorp zibble", [], None)  # no LLM configured in tests -> default plan
    assert [t for t, _ in plan][:2] == ["get_live_status", "get_situations"] or trace["source"].startswith("llm")


def test_proposal_anchor_is_always_included():
    plan, _ = planner.make_plan("anything", [], {"kind": "proposal", "id": "PRP-0004"})
    assert "get_proposal" in [t for t, _ in plan]


def test_follow_up_reuses_previous_topic():
    hist = [{"role": "user", "text": "why did you recommend this plan?"}, {"role": "assistant", "text": "Because ..."}]
    plan, _ = planner.make_plan("and then?", hist, None)
    assert "get_proposal" in [t for t, _ in plan]


def test_search_tokens_ignore_filler_words_and_possessives():
    from backend.app.lumix.tools.db_tools import tokens

    assert tokens("What's low on stock right now?") == []  # -> inventory tool lists everything at/below reorder
    assert tokens("do we have AirPods in stock?") == ["airpods"]
    assert tokens("David's hours this week") == ["david", "hours", "week"]


def test_every_catalog_tool_is_implemented():
    from backend.app.lumix.tools import db_tools, live

    impl = {**live.IMPL, **db_tools.IMPL}
    assert {t.id for t in TOOLS} == set(impl)
    assert all(TOOL_BY_ID[t].kind in ("live", "db") for t in impl)


def test_commands_are_refused_but_questions_about_approval_are_allowed():
    assert lchat.plan_chat("approve the plan")["kind"] == "refuse"
    assert lchat.plan_chat("please publish it")["kind"] == "refuse"
    assert lchat.plan_chat("what changes if we approve?")["kind"] == "tools"
    assert lchat.plan_chat("who approved the last plan?")["kind"] == "tools"
    assert lchat.plan_chat("what is David's email?")["kind"] == "refuse"
    assert lchat.plan_chat("hi")["kind"] == "greeting"


def test_verifier_drops_ungrounded_ids_and_times():
    facts = "Order #10047 is due 2:20 PM. Proposal PRP-0004."
    assert lchat._verify(["Order #10047 is due 2:20 PM"], facts) == ["Order #10047 is due 2:20 PM"]
    assert lchat._verify(["Order #10099 is due 2:20 PM"], facts) is None  # first line invented -> reject answer
    assert lchat._verify(["Fine", "Due at 3:45 PM"], facts) == ["Fine"]
    assert lchat._verify(["Fine", "Arrived 18:55Z UTC"], facts) == ["Fine"]


def test_coverage_guard_appends_the_baseline_and_out_of_stock_when_model_skips_them():
    results = [
        {"facts": ["If we do nothing - 6 of 8 pickups on time.", "Recommended plan: defer"]},
        {"facts": ["OUT OF STOCK: Crocs Classic Clog - 0 available", "LOW: Tee - 2 available"]},
    ]
    out = lchat._ensure_coverage("what are the alternatives?", ["Plan A", "Plan B"], results)
    assert any(x.startswith("If we do nothing") for x in out)
    out = lchat._ensure_coverage("what is low on stock?", ["Tee is low"], results)
    assert any(x.startswith("OUT OF STOCK") for x in out)
    # already covered -> untouched
    same = lchat._ensure_coverage("what are the alternatives?", ["Option 2 is to do nothing"], results)
    assert same == ["Option 2 is to do nothing"]


@pytest.mark.parametrize(
    "question",
    [
        "who is picking the remaining 3 orders",
        "I want the name of associates who has been assigned to pickup the 6 orders other than the david",
        "which orders does David have?",
    ],
)
def test_who_is_picking_questions_reach_the_pickup_data_even_on_the_proposal_screen(question):
    plan, _ = planner.make_plan(question, [], {"kind": "proposal", "id": "PRP-0006"})
    tools = [t for t, _ in plan]
    assert "get_pickups_live" in tools
    assert tools.index("get_pickups_live") < tools.index("get_proposal")  # the question leads, the open screen is only context


def test_plan_questions_on_the_proposal_screen_still_lead_with_the_plan():
    plan, _ = planner.make_plan("why is this plan recommended?", [], {"kind": "proposal", "id": "PRP-0006"})
    assert plan[0][0] == "get_proposal"


def test_fallback_answer_puts_the_matching_facts_first_instead_of_dumping_the_plan():
    results = [
        {"facts": ["Recommended plan: defer restock.", "Change: MOVE UP order #10047 - David Kim picks it first."]},
        {"facts": ["Who is assigned to pick which orders: Emily Chen has 6 orders; David Kim has 2 orders.", "Weather is fine."]},
    ]
    out = lchat._facts_answer(results, "who is picking the orders?")
    assert out[0].startswith("Who is assigned to pick")
    assert "Weather is fine." not in out
