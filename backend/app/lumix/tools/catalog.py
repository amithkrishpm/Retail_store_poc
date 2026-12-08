"""Tool catalog: what each LumiX tool answers. Used by the planner (LLM + rules) and the docs.

kind = "live": reads the running app state (what the UI shows right now: situations, proposals,
               deferred tasks, truck check-in, task board).
kind = "db":   reads PostgreSQL evidence.* views as the read-only lumix_reader role (history, policies,
               inventory, orders, staff directory, KPIs, SOPs, ...).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    id: str
    kind: str
    source_label: str
    description: str
    args: str = ""


TOOLS: list[ToolSpec] = [
    # ---- live app state -------------------------------------------------------------------
    ToolSpec(
        "get_live_status", "live", "Live store status",
        "Current store time, how many open situations / pending proposals / open tasks / blockers, and which "
        "source data feeds are fresh or stale. Use for 'what time is it', 'any issues', 'overall status', 'is data stale'.",
    ),
    ToolSpec(
        "get_situations", "live", "Open situations",
        "The operational situations the system detected (e.g. late inbound truck putting customer pickups at risk): "
        "severity, status, truck facts, which pickups are at risk and WHY it is a problem (who is double-booked, which "
        "rule protects the unloading crew), money at risk. Use for 'what is the situation / problem / issue / risk / "
        "what is happening', 'why was it a problem', 'what went wrong'.",
    ),
    ToolSpec(
        "get_proposal", "live", "Recommended plan",
        "The system's proposed plan for a situation: recommended option and why (reason codes, rules), every alternative "
        "including 'do nothing', which tasks change and who moves, approval status and who decided. Use for 'what is the plan', "
        "'why did we choose this plan', 'what are the alternatives', 'what happens if we do nothing', 'can Sarah cover instead'.",
        '{"proposal_id": "PRP-0004"} optional',
    ),
    ToolSpec(
        "get_plan_changes", "live", "Plan changes & deferred tasks",
        "Which tasks are deferred / moved / reassigned by the proposed (not yet approved) plan, which changes were already "
        "published, and which tasks are deferrable candidates. Use for 'which tasks are pending / deferred / postponed / "
        "moved / kept on hold', 'what changes if we approve', 'what did the plan change'.",
    ),
    ToolSpec(
        "get_live_inbound", "live", "Inbound trucks (live)",
        "Live status of every inbound shipment today: vendor, expected time, check-in time, dock, minutes late, and the "
        "unloading task with its crew and time window. Use for 'is the truck late', 'when will unloading happen', "
        "'which dock', 'when does the truck arrive', 'who is unloading'.",
    ),
    ToolSpec(
        "get_pickups_live", "live", "Customer pickups (live)",
        "The tracked customer pickup (BOPIS) orders: deadline, who is assigned, planned pick window, status, which are at "
        "risk. Use for 'which pickups are due', 'how many pickups', 'who is picking order #10047', 'which pickups are at risk'.",
        '{"q": "#10047"} optional',
    ),
    ToolSpec(
        "get_task_board", "live", "Task board (live)",
        "Live task board: every task with assignee, planned window, due time, status, deferrable, blockers. Filter by "
        "person, bucket (pickup, receiving, floor, compliance), status or keyword. Use for 'what is David doing', "
        "'what tasks are pending / overdue / in progress', 'restock task', 'who is assigned to X'.",
        '{"q": "David" | "restock" | "receiving"} optional',
    ),
    ToolSpec(
        "get_staff_live", "live", "Staff (live)",
        "Staff on the roster right now: role, zone, shift and break times, current task, booked minutes, on-shift-now flag, "
        "skills. Use for 'who is free', 'who can pick up orders', 'what is Marcus doing right now', 'who is on break'.",
        '{"q": "David"} optional',
    ),
    ToolSpec(
        "get_blockers_live", "live", "Task blockers",
        "Blockers reported by associates on tasks (item not found, equipment problem, safety...). Use for 'any blockers', "
        "'why is task X stuck', 'what did Emily report'.",
    ),
    ToolSpec(
        "get_my_work", "live", "Your tasks & plan changes",
        "The SIGNED-IN person's own work: their open tasks (times, deadlines, blockers), what to do next, what changed for "
        "them in the latest published plan, their shift and break, and who can help them. Use whenever the question is "
        "about 'my tasks', 'what should I do next', 'my pickup', 'what changed for me', 'my break', 'who is helping me'.",
    ),
    ToolSpec(
        "get_activity", "live", "Activity log",
        "Chronological events this shift (situation detected, proposal ready, approved, published, resolved), plus plan "
        "publications with who was notified. Use for 'what happened', 'who approved', 'timeline', 'was the plan published'.",
    ),
    # ---- PostgreSQL ----------------------------------------------------------------------
    ToolSpec(
        "list_staff_roster", "db", "Roster (database)",
        "Today's roster from the database: who is working, scheduled later, or called out, with role and zone. Use for "
        "'who called out', 'who works fitting rooms', 'who is scheduled tonight', 'who can cover <zone>'.",
        '{"q": "fitting"} optional zone/role/name filter',
    ),
    ToolSpec(
        "get_staff_detail", "db", "Staff profile (database)",
        "One employee: assignment, weekly hours worked and overtime headroom, certifications / skills. Use for "
        "'how many hours has Marcus worked', 'is David certified for pickups', 'overtime for Emily'.",
        '{"q": "Marcus"}',
    ),
    ToolSpec(
        "list_certifications", "db", "Certifications",
        "Expired or expiring certifications by employee. Use for 'whose certification expired', 'forklift certs', 'who is qualified'.",
    ),
    ToolSpec(
        "list_pickup_orders", "db", "Pickup orders (database)",
        "All open customer pickup orders in the order system grouped by deadline, with masked customer and order total. "
        "Use for 'how many pickup orders in total', 'pickups due later', 'order values'.",
    ),
    ToolSpec(
        "get_order", "db", "Order detail",
        "One order by number (e.g. #10042): state, deadline, total, and its line items (what the customer ordered). Use for "
        "'what is in order #10042', 'what did the customer order'.",
        '{"q": "#10042"}',
    ),
    ToolSpec(
        "search_inventory", "db", "Inventory",
        "Inventory by SKU or product words (available to promise, reorder point, out-of-stock, inbound units, drift); with "
        "no query it lists items at/below reorder. Use for 'what is low on stock', 'do we have iPads', 'AirPods stock'.",
        '{"q": "airpods"} optional',
    ),
    ToolSpec(
        "get_shipment_contents", "db", "Shipment contents",
        "What is on a shipment (SKUs, units expected/scanned/damaged). Use for 'what is on the Regional Electronics truck'.",
        '{"q": "ASN-2026-11-27-003" | "Regional Electronics"}',
    ),
    ToolSpec(
        "get_vendor_reliability", "db", "Vendor history",
        "Historical delivery reliability per vendor: shipments, average and worst delay, on-time %, damaged/short units. "
        "Use for 'is Regional Electronics usually late', 'which vendor is least reliable'.",
        '{"q": "Regional Electronics"} optional',
    ),
    ToolSpec(
        "get_kpis", "db", "Sales KPIs",
        "Today's sales so far, the Black Friday target, last peak day, recent daily sales, conversion, BOPIS on-time %. "
        "Use for 'how are sales', 'are we on target', 'conversion', 'traffic'.",
    ),
    ToolSpec(
        "search_knowledge", "db", "Store policies",
        "Approved store policies / FAQs / playbooks (price match authority, breaks, returns, handover...). Use for any "
        "'what is our policy', 'can an associate do X', 'who can approve Y'.",
        '{"q": "price match"}',
    ),
    ToolSpec(
        "search_sop", "db", "SOP library",
        "Approved SOP sections the user's role may see (receiving, pickups, returns, safety...). Use for 'how do I do X', "
        "'what does the SOP say about receiving', 'steps for BOPIS'.",
        '{"q": "receiving"}',
    ),
    ToolSpec(
        "list_past_situations", "db", "Past situations",
        "Previous situations and their outcomes (e.g. the Nov 16 late electronics truck and what was decided). Use for "
        "'has this happened before', 'what did we do last time', 'pattern'.",
    ),
    ToolSpec(
        "get_decision_history", "db", "Decision history",
        "Recorded decisions on proposals (approve / reject / modify) with who and when. Use for 'who approved the plan', 'past decisions'.",
    ),
    ToolSpec(
        "get_task_history", "db", "Task history",
        "Completed tasks from previous days with minutes vs due time. Use for 'are restock tasks usually late', 'how long do tasks take'.",
        '{"q": "restock"} optional',
    ),
    ToolSpec(
        "get_calendar", "db", "Calendar",
        "Store calendar events (Black Friday, promotions) and expected traffic multiplier. Use for 'what events today', 'expected traffic'.",
    ),
    ToolSpec(
        "get_handover_notes", "db", "Shift handover notes",
        "Latest shift handover notes and open items. Use for 'any handover notes', 'what did the last shift leave open'.",
    ),
    ToolSpec(
        "get_contacts", "db", "Escalation contacts",
        "Escalation contacts (name, role, level, hours; no phone numbers). Use for 'who do I escalate to', 'regional manager'.",
    ),
    ToolSpec(
        "get_loss_prevention", "db", "Loss prevention",
        "Loss-prevention incidents (theft, tag alarms) and status. Use for 'any LP incidents', 'security'.",
    ),
    ToolSpec(
        "get_inventory_adjustments", "db", "Inventory adjustments",
        "Recent stock adjustments, cycle count corrections, damages. Use for 'why did stock change', 'adjustments'.",
        '{"q": "ipad"} optional',
    ),
    ToolSpec(
        "get_data_gaps", "db", "Data gaps",
        "What is NOT recorded in the data (missing traffic count, shipment with no dock door, task without SOP). Use for "
        "'why is conversion missing', 'what data is missing'.",
    ),
]

TOOL_BY_ID = {t.id: t for t in TOOLS}


def catalog_text() -> str:
    lines = []
    for t in TOOLS:
        arg = f" args={t.args}" if t.args else ""
        lines.append(f"- {t.id}{arg}: {t.description}")
    return "\n".join(lines)
