"""LumiX tools that read PostgreSQL through the read-only `lumix_reader` role (evidence.* views only).

Each tool is a function (cursor, args, ctx) -> (data, facts). Times are rendered in store-local time.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from backend.app.lumix.tools.fmt import jsonable, money, parse_iso, t12

Result = tuple[Any, list[str]]
Ctx = dict[str, Any]

_STOP = {
    "the", "and", "for", "are", "was", "were", "what", "whats", "who", "how", "when", "where", "why", "any", "all", "our",
    "have", "has", "had", "with", "that", "this", "from", "right", "now", "about", "there", "their", "them", "you", "your",
    "can", "will", "does", "did", "get", "tell", "show", "list", "give", "much", "many", "much", "today", "currently",
    "stock", "low", "item", "items", "please", "need", "know", "want", "check", "status", "info", "information",
    "shift", "called", "out", "working", "scheduled", "right", "currently", "usually", "late", "before", "total", "worth",
    "policy", "policies",
}


_NO_PHONE = re.compile(r"\s*\|?\s*Call:.*$")


def tokens(q: str) -> list[str]:
    text = re.sub(r"['\u2019]s\b", "", (q or "").lower())  # what's -> what, David's -> david
    return [w for w in re.findall(r"[a-z0-9#][a-z0-9#'-]{2,}", text) if w not in _STOP]


def _like(q: str) -> list[str]:
    """ILIKE patterns for each search word, also trying the singular (iPads -> iPad, AirPods -> AirPod)."""
    out: list[str] = []
    for t in tokens(q):
        t = t.lstrip("#")
        out.append(f"%{t}%")
        if len(t) >= 5 and t.endswith("s") and not t.endswith("ss"):
            out.append(f"%{t[:-1]}%")
    return out


def _rows(cur) -> list[dict[str, Any]]:
    return [{k: jsonable(v) for k, v in row.items()} for row in cur.fetchall()]


def _scalar(cur) -> Any:
    row = cur.fetchone()
    return next(iter(row.values())) if row else None


# ---------------------------------------------------------------------------------------------
def list_staff_roster(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute(
        "SELECT d.employee_id, d.display_name, d.role, d.role_during_shift, d.assigned_zone_id, z.zone_name, "
        "d.assignment_status, d.planned_start, d.planned_end, d.break_start, d.break_end "
        "FROM evidence.v_employee_directory d LEFT JOIN evidence.v_zone_directory z ON z.zone_id = d.assigned_zone_id "
        "WHERE d.assignment_status IS NOT NULL ORDER BY d.planned_start, d.display_name"
    )
    raw = cur.fetchall()
    # Optional narrowing by person or zone name only (never by role/status words, so call-outs can't be hidden).
    pats = [t.lstrip("#") for t in tokens(str(args.get("q") or ""))]
    focus = [r for r in raw if any(p in f"{r['display_name']} {r['zone_name']}".lower() for p in pats)] if pats else []
    shown = focus or raw

    def fmt(r):
        return f"{r['display_name']} ({r['role_during_shift']}, {r['zone_name'] or r['assigned_zone_id']}, {t12(r['planned_start'])} to {t12(r['planned_end'])})"

    # The DB status column is the 9 AM baseline; derive working / later / finished from the store clock instead.
    now = parse_iso(ctx["now"])

    def state_now(r) -> str:
        if r["assignment_status"] == "called_out":
            return "called_out"
        if r["planned_start"] <= now < r["planned_end"]:
            return "active"
        return "scheduled" if now < r["planned_start"] else "finished"

    facts = []
    for status, label in (("active", "Working now"), ("scheduled", "Scheduled later today"), ("finished", "Shift already ended")):
        grp = [r for r in shown if state_now(r) == status]
        if grp:
            facts.append(f"{label} ({len(grp)}): " + "; ".join(fmt(r) for r in grp))
    called = [r for r in raw if r["assignment_status"] == "called_out"]  # always from the full roster
    if called:
        facts.append(f"CALLED OUT today ({len(called)}): " + "; ".join(fmt(r) for r in called))
    else:
        facts.append("Nobody has called out today.")
    return {"roster": [{k: jsonable(v) for k, v in r.items()} for r in shown]}, facts


def get_staff_detail(cur, args: dict, ctx: Ctx) -> Result:
    pats = _like(str(args.get("q") or ""))
    if not pats:
        return {"employees": []}, ["Tell me which employee you mean (e.g. 'Marcus')."]
    cur.execute(
        "SELECT d.employee_id, d.display_name, d.role, d.employment_type, d.role_during_shift, d.assigned_zone_id, d.assignment_status, "
        "d.planned_start, d.planned_end, h.worked_minutes, h.remaining_minutes, h.hours_known, h.max_weekly_minutes "
        "FROM evidence.v_employee_directory d LEFT JOIN evidence.v_employee_hours_week h ON h.employee_id = d.employee_id "
        "WHERE d.display_name ILIKE ANY(%s) ORDER BY d.display_name",
        (pats,),
    )
    emps = _rows(cur)
    facts, out = [], []
    for e in emps:
        cur.execute(
            "SELECT skill_code, skill_name, proficiency, cert_expires, cert_status FROM evidence.v_certifications WHERE employee_id = %s ORDER BY skill_name",
            (e["employee_id"],),
        )
        skills = _rows(cur)
        hrs = (
            f"{e['worked_minutes'] / 60:.1f} hours worked this week, {e['remaining_minutes'] / 60:.1f} hours left before the weekly cap"
            if e.get("hours_known") and e.get("worked_minutes") is not None
            else "weekly hours are not recorded"
        )
        sk = "; ".join(f"{s['skill_name']} (level {s['proficiency']}, cert {s['cert_status']}{', expires ' + s['cert_expires'] if s['cert_expires'] else ''})" for s in skills) or "no skills recorded"
        shift = f"{e['role_during_shift']} in {e['assigned_zone_id']}, {e['planned_start']} to {e['planned_end']}, status {e['assignment_status']}" if e.get("assignment_status") else "not rostered today"
        facts.append(f"{e['display_name']} ({e['role']}, {e['employment_type']}): {shift}. {hrs}. Skills: {sk}.")
        out.append({**e, "skills": skills})
    return {"employees": out}, facts or ["No employee matched that name."]


def list_certifications(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute(
        "SELECT display_name, skill_code, skill_name, cert_status, cert_expires, days_to_expiry "
        "FROM evidence.v_certifications WHERE cert_status IN ('expired','expiring_soon') ORDER BY cert_expires"
    )
    rows = _rows(cur)
    facts = [
        f"{r['display_name']}: {r['skill_name']} certification is {r['cert_status'].replace('_', ' ')} "
        f"({'expired ' + str(-r['days_to_expiry']) + ' days ago' if r['days_to_expiry'] < 0 else 'expires in ' + str(r['days_to_expiry']) + ' days'}, {r['cert_expires']})."
        for r in rows
    ]
    return {"certifications": rows}, facts or ["No certifications are expired or expiring within 30 days."]


def list_pickup_orders(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute(
        "SELECT order_name, fulfillment_state, fulfill_by, minutes_to_deadline, order_total, customer_display, line_count "
        "FROM evidence.v_orders WHERE delivery_method_type = 'pickup' AND fulfillment_state = 'open' ORDER BY fulfill_by, order_name"
    )
    rows = _rows(cur)
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["fulfill_by"], []).append(r)
    facts = [f"Open pickup orders in the order system: {len(rows)} in total."]
    for due, grp in groups.items():
        total = sum(float(g["order_total"]) for g in grp)
        mins = grp[0]["minutes_to_deadline"]
        facts.append(
            f"{len(grp)} order(s) due {due} ({mins} minutes from now), worth {money(total)}: "
            + ", ".join(f"{g['order_name']} ({money(g['order_total'])})" for g in grp)
        )
    return {"open_pickups": rows}, facts if rows else ["There are no open pickup orders."]


def get_order(cur, args: dict, ctx: Ctx) -> Result:
    m = re.search(r"#?\s*(\d{3,8})", str(args.get("q") or ""))
    if not m:
        return {"orders": []}, ["Tell me the order number (e.g. #10042)."]
    cur.execute(
        "SELECT order_name, financial_status, fulfillment_status, fulfillment_state, delivery_method_type, order_total, ordered_at, customer_display, "
        "fulfill_by, minutes_to_deadline, line_count FROM evidence.v_orders WHERE order_name = %s",
        (f"#{m.group(1)}",),
    )
    orders = _rows(cur)
    facts = []
    for o in orders:
        cur.execute(
            "SELECT sku, product_title, variant_title, quantity, fulfilled_quantity, unit_price, line_total FROM evidence.v_order_lines WHERE order_name = %s ORDER BY sku",
            (o["order_name"],),
        )
        lines = _rows(cur)
        o["lines"] = lines
        items = "; ".join(f"{l['quantity']} x {l['product_title']}{' (' + l['variant_title'] + ')' if l.get('variant_title') else ''} [{l['sku']}] at {money(l['unit_price'])}" for l in lines)
        due = f", fulfil by {o['fulfill_by']} ({o['minutes_to_deadline']} min from now)" if o.get("fulfill_by") else ""
        facts.append(
            f"Order {o['order_name']} placed by customer {o['customer_display']}: {o['delivery_method_type']} order, {o['fulfillment_state']}, "
            f"total {money(o['order_total'])}, payment {o['financial_status']}{due}. Items: {items or 'no lines recorded'}."
        )
    return {"orders": orders}, facts or [f"No order {m.group(0)} was found."]


def search_inventory(cur, args: dict, ctx: Ctx) -> Result:
    q = str(args.get("q") or "").strip()
    cols = (
        "sku, title, brand, zone_name, available_to_promise, reorder_point, at_or_below_reorder, out_of_stock, "
        "inbound_units, next_inbound_shipment, drift_since_last_count"
    )
    pats = _like(q)
    if pats:
        cur.execute(
            f"SELECT {cols} FROM evidence.v_inventory_status WHERE sku ILIKE ANY(%s) OR title ILIKE ANY(%s) OR brand ILIKE ANY(%s) "
            "OR department ILIKE ANY(%s) ORDER BY out_of_stock DESC, available_to_promise LIMIT 25",
            (pats, pats, pats, pats),
        )
        rows = _rows(cur)
        facts = []
        for r in rows:
            state = "OUT OF STOCK" if r["out_of_stock"] else ("at or below reorder point" if r["at_or_below_reorder"] else "in stock")
            inb = f"; {r['inbound_units']} units inbound on {r['next_inbound_shipment']}" if r["inbound_units"] else ""
            facts.append(f"{r['title']} [{r['sku']}] ({r['zone_name']}): {r['available_to_promise']} available, reorder point {r['reorder_point']} - {state}{inb}.")
        return {"inventory": rows}, facts or [f"No inventory item matched '{q}'."]
    cur.execute(
        f"SELECT {cols} FROM evidence.v_inventory_status WHERE at_or_below_reorder ORDER BY out_of_stock DESC, available_to_promise, sku LIMIT 30"
    )
    rows = _rows(cur)
    out = [r for r in rows if r["out_of_stock"]]
    low = [r for r in rows if not r["out_of_stock"]]
    facts = [
        f"{len(out) + len(low)} items are short on stock: {len(out)} are completely OUT OF STOCK (0 available) and {len(low)} are LOW "
        "(in stock but at or below their reorder point). Out-of-stock items are the most urgent."
    ]
    for r in out:
        inb = f"; {r['inbound_units']} units inbound on {r['next_inbound_shipment']}" if r["inbound_units"] else ""
        facts.append(f"OUT OF STOCK: {r['title']} [{r['sku']}] - 0 available, reorder point {r['reorder_point']}{inb}.")
    for r in low:
        inb = f"; {r['inbound_units']} units inbound on {r['next_inbound_shipment']}" if r["inbound_units"] else ""
        facts.append(f"LOW: {r['title']} [{r['sku']}] - {r['available_to_promise']} available, reorder point {r['reorder_point']}{inb}.")
    return {"inventory": rows}, facts


def get_shipment_contents(cur, args: dict, ctx: Ctx) -> Result:
    pats = _like(str(args.get("q") or ""))
    base = (
        "SELECT l.shipment_nbr, i.vendor_name, i.status, l.sku, l.item_description, l.base_units_expected, l.base_units_scanned, l.base_units_damaged "
        "FROM evidence.v_inbound_lines l JOIN evidence.v_inbound i ON i.shipment_nbr = l.shipment_nbr "
    )
    if pats:
        cur.execute(base + "WHERE l.shipment_nbr ILIKE ANY(%s) OR i.vendor_name ILIKE ANY(%s) ORDER BY l.shipment_nbr, l.line_nbr LIMIT 40", (pats, pats))
    else:
        cur.execute(base + "WHERE i.status <> 'received' ORDER BY l.shipment_nbr, l.line_nbr LIMIT 40")
    rows = _rows(cur)
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["shipment_nbr"], []).append(r)
    facts = [
        f"{n} from {g[0]['vendor_name']} ({g[0]['status']}): " + "; ".join(f"{x['item_description']} [{x['sku']}] x{x['base_units_expected']}" for x in g)
        for n, g in by.items()
    ]
    return {"shipments": rows}, facts or ["No matching shipment contents found."]


def get_vendor_reliability(cur, args: dict, ctx: Ctx) -> Result:
    pats = _like(str(args.get("q") or ""))
    if pats:
        cur.execute("SELECT * FROM evidence.v_vendor_reliability WHERE vendor_name ILIKE ANY(%s) ORDER BY avg_delay_minutes DESC NULLS LAST", (pats,))
    else:
        cur.execute("SELECT * FROM evidence.v_vendor_reliability ORDER BY avg_delay_minutes DESC NULLS LAST")
    rows = _rows(cur)
    if not rows and pats:
        cur.execute("SELECT * FROM evidence.v_vendor_reliability ORDER BY avg_delay_minutes DESC NULLS LAST")
        rows = _rows(cur)
    facts = [
        f"{v['vendor_name']}: {v['shipments']} past deliveries, average delay {v['avg_delay_minutes']} min, worst delay {v['worst_delay_minutes']} min, "
        f"on time (within 15 min) {v['on_time_pct']}% of the time; {v['units_damaged']} units damaged and {v['units_short']} short in total."
        for v in rows
    ]
    return {"vendors": rows}, facts or ["No delivery history is recorded."]


def get_kpis(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute(
        "SELECT metric_date, day_type, net_sales, transactions, traffic_in, bopis_on_time_pct, conversion_pct, traffic_known "
        "FROM evidence.v_kpi_daily ORDER BY metric_date DESC LIMIT 14"
    )
    daily = _rows(cur)
    cur.execute("SELECT metric_date, day_type, net_sales, transactions FROM evidence.v_kpi_daily WHERE day_type = 'peak_promo' ORDER BY metric_date DESC LIMIT 1")
    peak = _rows(cur)
    cur.execute("SELECT metric, day_type, target_value, unit FROM evidence.v_kpi_targets WHERE day_type = 'peak_promo'")
    targets = _rows(cur)
    cur.execute(
        "SELECT sum(h.net_sales) AS sales, sum(h.transactions) AS tx, count(*) AS hours, max(h.local_hour_start) AS last_hour "
        "FROM evidence.v_sales_hourly h JOIN evidence.v_clock c ON c.store_id = h.store_id WHERE h.local_hour_start::date = c.local_date"
    )
    today = _rows(cur)[0]
    facts = []
    target = next((t for t in targets if t["metric"] == "net_sales"), None)
    if today.get("hours"):
        line = f"Today so far ({today['hours']} completed trading hour(s)): {money(today['sales'])} net sales from {today['tx']} transactions."
        if target and float(target["target_value"]):
            line += f" That is {float(today['sales']) / float(target['target_value']) * 100:.0f}% of the {money(target['target_value'])} Black Friday target."
        facts.append(line)
    else:
        facts.append("No trading hours have completed yet today, so there are no sales numbers for today yet.")
    if target:
        facts.append(f"Black Friday net sales target for the day: {money(target['target_value'])}.")
    if peak:
        facts.append(f"Last peak-promo day ({peak[0]['metric_date']}): {money(peak[0]['net_sales'])} net sales, {peak[0]['transactions']} transactions.")
    if daily:
        d = daily[0]
        facts.append(f"Most recent full day ({d['metric_date']}): {money(d['net_sales'])} net sales, {d['transactions']} transactions, BOPIS on-time {d['bopis_on_time_pct']}%.")
    for d in daily:
        if d.get("traffic_known") is False:
            facts.append(f"Conversion for {d['metric_date']} is not recorded: the door counter captured no traffic that day ({d['transactions']} transactions).")
            break
    return {"today": today, "targets": targets, "last_peak_day": peak, "recent_daily": daily}, facts


def _score(text: str, toks: list[str]) -> int:
    t = text.lower()
    return sum(t.count(w.lstrip("#")) for w in toks)


def search_knowledge(cur, args: dict, ctx: Ctx) -> Result:
    q = str(args.get("q") or ctx.get("question") or "")
    toks = tokens(q)
    if not toks:
        return {"docs": []}, ["Tell me which policy you are asking about."]
    cur.execute("SELECT doc_id, doc_type, title, body, tags, audience_roles, version, owner FROM evidence.v_knowledge_docs")
    role = "lead" if ctx.get("app_role") in ("lead", "store_manager", "shift_lead") else "associate"
    cur_all = [r for r in cur.fetchall() if not r["audience_roles"] or role in r["audience_roles"]]
    scored = []
    for r in cur_all:
        # tags alone are not evidence: the title or the policy text itself must contain the search word
        s = _score(f"{r['title']} {r['title']} {r['body']}", toks)
        if s:
            scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    docs = [r for _, r in scored[:3]]
    facts = [f"{d['title']} [{d['doc_id']}, {d['doc_type']}, v{d['version']}]: {d['body'][:500]}" for d in docs]
    topics = ", ".join(sorted({r["title"] for r in cur_all})) if not docs else ""
    return {"docs": [{k: jsonable(v) for k, v in d.items() if k != 'body'} | {"body": d["body"][:700]} for d in docs]}, facts or [
        f"The store knowledge base has no approved policy about that. Policies on file: {topics}."
    ]


def search_sop(cur, args: dict, ctx: Ctx) -> Result:
    from backend.app.lumix import evidence

    q = str(args.get("q") or ctx.get("question") or "")
    toks = tokens(q)
    if not toks:
        return {"sections": []}, []
    sections = evidence.eligible_sop_sections(ctx["store_id"], ctx.get("app_role", "lead"), ctx["now"])
    area = ctx.get("sop_process_area")
    if area:
        sections = [s for s in sections if (s.get("process_area") or "") == area or area.replace("_", " ") in (s.get("doc_title") or "").lower()]
    scored = []
    for s in sections:
        text = f"{s.get('sop_id', '')} {s.get('doc_title', '')} {s.get('section_title', '')} {' '.join(s.get('keywords') or [])} {s.get('body_text', '')}"
        sc = _score(text, toks)
        if sc >= 1:
            scored.append((sc, s))
    scored.sort(key=lambda x: -x[0])
    top = [s for _, s in scored[:3]]
    facts = [f"SOP {s['sop_id']} / {s.get('section_title')}: {(s.get('body_text') or '')[:520]}" for s in top]
    placeholder = any("placeholder" in (s.get("body_text") or "").lower() for s in top)
    if placeholder:
        facts.append("Note: some SOP text is still placeholder content until the official SOPs are loaded.")
    data = {"sections": [{"sop_id": s["sop_id"], "section": s.get("section_title"), "excerpt": (s.get("body_text") or "")[:600]} for s in top]}
    return data, facts  # empty when nothing matches, so it adds no noise next to other tools


def list_past_situations(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute(
        "SELECT situation_id, title, summary, severity, status, detected_at, outcome FROM evidence.v_situations "
        "WHERE situation_id LIKE 'SIT-HIST%' OR resolved_at IS NOT NULL ORDER BY detected_at DESC LIMIT 10"
    )
    rows = _rows(cur)
    return {"past": rows}, [f"{r['title']} ({r['detected_at']}, {r['severity']}): {r['summary']} Outcome: {r['outcome'] or 'not recorded'}." for r in rows] or ["No past situations are recorded."]


def get_decision_history(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute(
        "SELECT proposal_id, situation_id, actor_name, actor_role, action_type, reason_code, notes, acted_at FROM evidence.v_decision_history ORDER BY acted_at DESC LIMIT 10"
    )
    rows = _rows(cur)
    return {"decisions": rows}, [f"{r['acted_at']}: {r['actor_name']} ({r['actor_role']}) {r['action_type']} proposal {r['proposal_id']}{' - ' + r['notes'] if r.get('notes') else ''}." for r in rows] or ["No decisions have been recorded in the database yet."]


def get_task_history(cur, args: dict, ctx: Ctx) -> Result:
    pats = _like(str(args.get("q") or ""))
    sql = (
        "SELECT bucket_name, count(*) AS n, round(avg(minutes_vs_due)) AS avg_vs_due, max(minutes_vs_due) AS worst, "
        "count(*) FILTER (WHERE minutes_vs_due > 0) AS late_n, min(task_date) AS first_day, max(task_date) AS last_day "
        "FROM evidence.v_hist_tasks "
    )
    if pats:
        cur.execute(sql + "WHERE title ILIKE ANY(%s) OR bucket_name ILIKE ANY(%s) GROUP BY bucket_name ORDER BY n DESC", (pats, pats))
    else:
        cur.execute(sql + "GROUP BY bucket_name ORDER BY n DESC")
    rows = _rows(cur)
    facts = []
    for r in rows:
        avg = int(r["avg_vs_due"] or 0)
        facts.append(
            f"{r['bucket_name']}: {r['n']} completed tasks between {r['first_day']} and {r['last_day']}; on average finished "
            f"{abs(avg)} min {'after' if avg > 0 else 'before'} the due time; {r['late_n']} of {r['n']} were late (worst {r['worst']} min vs due)."
        )
    return {"history": rows}, facts or ["No matching task history is recorded (history only covers past completed tasks)."]


def get_calendar(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute("SELECT title, kind, description, starts_at, ends_at, expected_traffic_multiplier, happening_now FROM evidence.v_calendar ORDER BY starts_at LIMIT 12")
    rows = _rows(cur)
    return {"events": rows}, [
        f"{'HAPPENING NOW: ' if r['happening_now'] else ''}{r['title']} ({r['kind']}), {r['starts_at']} to {r['ends_at']}"
        f"{', expected traffic x' + str(r['expected_traffic_multiplier']) if r['expected_traffic_multiplier'] else ''}. {r['description'] or ''}".strip()
        for r in rows
    ] or ["No calendar events are recorded."]


def get_handover_notes(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute("SELECT author_name, written_at, body, open_items, status FROM evidence.v_handover_notes ORDER BY written_at DESC LIMIT 3")
    rows = _rows(cur)
    return {"notes": rows}, [f"{r['author_name']} at {r['written_at']} ({r['status']}): {r['body']} Open items: {r['open_items'] or 'none'}." for r in rows] or ["There are no handover notes."]


def get_contacts(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute("SELECT kind, name, role_title, escalation_level, available_hours, contact_guidance FROM evidence.v_contacts ORDER BY escalation_level, name")
    rows = _rows(cur)
    return {"contacts": rows}, [
        f"Escalation level {r['escalation_level']}: {r['name']} ({r['role_title']}, {r['kind']}), available {r['available_hours']}. "
        f"{_NO_PHONE.sub('', r['contact_guidance'] or '').strip()}".strip()
        for r in rows
    ] or ["No escalation contacts are recorded."]


def get_loss_prevention(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute("SELECT incident_type, severity, zone_name, reported_at, description, status, resolution FROM evidence.v_lp_incidents ORDER BY reported_at DESC LIMIT 10")
    rows = _rows(cur)
    return {"incidents": rows}, [f"{r['reported_at']} - {r['incident_type']} ({r['severity']}) in {r['zone_name']}: {r['description']} Status: {r['status']}. {r['resolution'] or ''}".strip() for r in rows] or ["No loss-prevention incidents are recorded."]


def get_inventory_adjustments(cur, args: dict, ctx: Ctx) -> Result:
    pats = _like(str(args.get("q") or ""))
    sql = "SELECT sku, title, adjustment_type, quantity_before, quantity_change, quantity_after, reason_code, adjusted_at, notes FROM evidence.v_inventory_adjustments "
    if pats:
        cur.execute(sql + "WHERE sku ILIKE ANY(%s) OR title ILIKE ANY(%s) ORDER BY adjusted_at DESC LIMIT 12", (pats, pats))
    else:
        cur.execute(sql + "ORDER BY adjusted_at DESC LIMIT 12")
    rows = _rows(cur)
    return {"adjustments": rows}, [f"{r['adjusted_at']}: {r['title']} [{r['sku']}] {r['adjustment_type']} {r['quantity_change']:+d} ({r['quantity_before']} to {r['quantity_after']}), reason {r['reason_code']}. {r['notes'] or ''}".strip() for r in rows] or ["No inventory adjustments are recorded."]


def get_data_gaps(cur, args: dict, ctx: Ctx) -> Result:
    cur.execute("SELECT gap_type, entity_id, detail FROM evidence.v_data_gaps LIMIT 20")
    rows = _rows(cur)
    return {"gaps": rows}, [f"Data gap: {r['detail']}" for r in rows] or ["No data gaps are flagged."]


IMPL: dict[str, Callable[..., Result]] = {
    "list_staff_roster": list_staff_roster,
    "get_staff_detail": get_staff_detail,
    "list_certifications": list_certifications,
    "list_pickup_orders": list_pickup_orders,
    "get_order": get_order,
    "search_inventory": search_inventory,
    "get_shipment_contents": get_shipment_contents,
    "get_vendor_reliability": get_vendor_reliability,
    "get_kpis": get_kpis,
    "search_knowledge": search_knowledge,
    "search_sop": search_sop,
    "list_past_situations": list_past_situations,
    "get_decision_history": get_decision_history,
    "get_task_history": get_task_history,
    "get_calendar": get_calendar,
    "get_handover_notes": get_handover_notes,
    "get_contacts": get_contacts,
    "get_loss_prevention": get_loss_prevention,
    "get_inventory_adjustments": get_inventory_adjustments,
    "get_data_gaps": get_data_gaps,
}
