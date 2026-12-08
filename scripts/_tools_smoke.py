"""Run EVERY LumiX tool once against the real DB + live state and report errors / empty facts."""
from backend.app.lumix.tools.catalog import TOOLS
from backend.app.lumix.tools.registry import run_tools
from backend.app.runtime import store

SAMPLE_Q = {
    "get_staff_detail": "Marcus", "get_order": "#10042", "search_inventory": "airpods", "get_shipment_contents": "Regional Electronics",
    "get_vendor_reliability": "Regional Electronics", "search_knowledge": "price match", "search_sop": "receiving shipment",
    "get_task_history": "restock", "get_inventory_adjustments": "ipad", "get_task_board": "David", "get_staff_live": "David",
    "get_pickups_live": "#10047", "list_staff_roster": "fitting", "get_live_inbound": "",
}
s = store.load()
ctx = {"store_id": s.snapshot["store"]["store_id"], "app_role": "lead", "now": s.logical_now(), "question": "", "anchor_proposal": None}
bad = 0
for spec in TOOLS:
    q = SAMPLE_Q.get(spec.id)
    args = {"q": q} if q is not None else {}
    ctx["question"] = q or ""
    r = run_tools([(spec.id, args)], s, ctx)[0]
    status = "ERROR " + r["error"] if r.get("error") else f"ok ({len(r['facts'])} facts)"
    bad += bool(r.get("error"))
    print(f"{spec.id:28s} {status}")
    if r.get("error") or "-v" in __import__("sys").argv:
        for f in r["facts"][:3]:
            print("      ", f[:200])
print("errors:", bad)
