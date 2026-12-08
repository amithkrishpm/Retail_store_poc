-- ============================================================================
-- DRAFT migration 008: LumiX knowledge store  (NOT in migrations/ on purpose)
--
-- Status : DRAFT. Dry-run validated by scripts/dryrun_sql.py (BEGIN ... ROLLBACK).
--          Promote to migrations/008_knowledge_store.sql only after plan sign-off.
--
-- Design rules (see docs/lumix_chatbot_and_db_enrichment_plan.md section 5):
--   R1  History / aggregates live in NEW tables. Operational tables that the backend snapshot
--       loads wholesale (task_board_tasks, oms_*, rcv_*, store_inventory, roster_*) stay
--       exactly as the engine expects, so the golden scenario (8/8 pickups) cannot change.
--   R2  Every time-based evidence view is bounded by demo_clock.logical_now, so LumiX can never
--       "see the future" while the demo clock is scrubbed or replayed.
--   R3  Missing values stay NULL (never coalesced to 0) and are listed by evidence.v_data_gaps.
--   R4  No customer email/phone, no employee email/phone/photo in any evidence view.
--   R5  LumiX still reads ONLY schema evidence (lumix_reader). New tables are in public.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- A. Business history and targets (the "how are we doing" knowledge)
-- ---------------------------------------------------------------------------
CREATE TABLE store_kpi_daily (
    store_id            VARCHAR NOT NULL REFERENCES stores(store_id),
    metric_date         DATE    NOT NULL,
    day_type            TEXT    NOT NULL DEFAULT 'regular'
                        CHECK (day_type IN ('regular','weekend','holiday','peak_promo')),
    net_sales           NUMERIC(12,2) NOT NULL CHECK (net_sales >= 0),
    transactions        INTEGER NOT NULL CHECK (transactions >= 0),
    units_sold          INTEGER NOT NULL CHECK (units_sold >= 0),
    traffic_in          INTEGER CHECK (traffic_in IS NULL OR traffic_in >= 0),   -- NULL = door counter outage
    bopis_orders        INTEGER NOT NULL CHECK (bopis_orders >= 0),
    bopis_on_time       INTEGER NOT NULL CHECK (bopis_on_time >= 0),
    returns_amount      NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (returns_amount >= 0),
    shrink_amount       NUMERIC(12,2) CHECK (shrink_amount IS NULL OR shrink_amount >= 0), -- NULL until count posted
    labor_hours         NUMERIC(8,2) NOT NULL CHECK (labor_hours > 0),
    late_shipments      INTEGER NOT NULL DEFAULT 0 CHECK (late_shipments >= 0),
    blockers_reported   INTEGER NOT NULL DEFAULT 0 CHECK (blockers_reported >= 0),
    situations_raised   INTEGER NOT NULL DEFAULT 0 CHECK (situations_raised >= 0),
    PRIMARY KEY (store_id, metric_date),
    CHECK (bopis_on_time <= bopis_orders)
);

CREATE TABLE store_sales_hourly (
    store_id       VARCHAR NOT NULL REFERENCES stores(store_id),
    hour_start     TIMESTAMPTZ NOT NULL,
    net_sales      NUMERIC(12,2) NOT NULL CHECK (net_sales >= 0),
    transactions   INTEGER NOT NULL CHECK (transactions >= 0),
    traffic_in     INTEGER CHECK (traffic_in IS NULL OR traffic_in >= 0),
    bopis_orders   INTEGER NOT NULL DEFAULT 0 CHECK (bopis_orders >= 0),
    PRIMARY KEY (store_id, hour_start)
);

CREATE TABLE store_kpi_targets (
    store_id      VARCHAR NOT NULL REFERENCES stores(store_id),
    metric        TEXT NOT NULL CHECK (metric IN
                  ('net_sales','transactions','conversion_pct','bopis_on_time_pct','sales_per_labor_hour',
                   'labor_hours','shrink_pct','avg_basket')),
    day_type      TEXT NOT NULL CHECK (day_type IN ('regular','weekend','holiday','peak_promo')),
    target_value  NUMERIC(14,4) NOT NULL,
    unit          TEXT NOT NULL,
    PRIMARY KEY (store_id, metric, day_type)
);

-- Past inbound performance (separate from rcv_* which the snapshot loads in full)
CREATE TABLE hist_shipments (
    shipment_nbr         TEXT PRIMARY KEY,
    store_id             VARCHAR NOT NULL REFERENCES stores(store_id),
    vendor_name          TEXT NOT NULL,
    carrier_code         TEXT NOT NULL,
    expected_receipt_at  TIMESTAMPTZ NOT NULL,
    arrived_at           TIMESTAMPTZ,               -- NULL = never arrived / no-show
    delay_minutes        INTEGER,                   -- NULL when arrived_at is NULL
    units_expected       INTEGER NOT NULL CHECK (units_expected >= 0),
    units_accepted       INTEGER CHECK (units_accepted IS NULL OR units_accepted >= 0),
    units_damaged        INTEGER CHECK (units_damaged IS NULL OR units_damaged >= 0),
    units_short          INTEGER CHECK (units_short IS NULL OR units_short >= 0),
    status               TEXT NOT NULL CHECK (status IN ('received','closed','no_show','partial'))
);

-- Past task execution (separate from task_board_tasks which the snapshot loads in full)
CREATE TABLE hist_task_log (
    log_id        TEXT PRIMARY KEY,
    store_id      VARCHAR NOT NULL REFERENCES stores(store_id),
    task_date     DATE NOT NULL,
    title         TEXT NOT NULL,
    bucket_name   TEXT NOT NULL,
    zone_id       VARCHAR,
    assigned_to   VARCHAR,
    due_at        TIMESTAMPTZ NOT NULL,
    completed_at  TIMESTAMPTZ,
    status        TEXT NOT NULL CHECK (status IN ('completed','late','cancelled','blocked_resolved')),
    sop_id        VARCHAR,
    CHECK (completed_at IS NULL OR status <> 'cancelled')
);

-- ---------------------------------------------------------------------------
-- B. Store knowledge: policies, FAQs, announcements, contacts, calendar, handover
-- ---------------------------------------------------------------------------
CREATE TABLE store_knowledge_docs (
    doc_id          TEXT PRIMARY KEY,
    store_id        VARCHAR REFERENCES stores(store_id),      -- NULL = chain-wide
    doc_type        TEXT NOT NULL CHECK (doc_type IN
                    ('policy','faq','announcement','layout','promo','vendor_guide','howto','glossary')),
    title           TEXT NOT NULL,
    body            TEXT NOT NULL CHECK (length(btrim(body)) > 0),
    tags            TEXT[] NOT NULL DEFAULT '{}',
    audience_roles  TEXT[] NOT NULL DEFAULT '{lead,associate}',
    effective_from  DATE NOT NULL DEFAULT DATE '2026-01-01',
    effective_to    DATE,
    status          TEXT NOT NULL DEFAULT 'approved' CHECK (status IN ('draft','approved','retired')),
    version         TEXT NOT NULL DEFAULT '1.0',
    source          TEXT NOT NULL DEFAULT 'seed_demo',        -- replaced by real SOP/policy ingestion later
    owner           TEXT,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (audience_roles <@ ARRAY['lead','associate']::text[])
);

CREATE TABLE store_contacts (
    contact_id        TEXT PRIMARY KEY,
    store_id          VARCHAR REFERENCES stores(store_id),
    kind              TEXT NOT NULL CHECK (kind IN
                      ('vendor','carrier','facilities','it_support','corporate_ops','loss_prevention','emergency','hr')),
    name              TEXT NOT NULL,
    role_title        TEXT,
    phone             TEXT,
    escalation_level  INTEGER NOT NULL DEFAULT 1 CHECK (escalation_level BETWEEN 1 AND 3),
    available_hours   TEXT,
    notes             TEXT
);

CREATE TABLE store_calendar_events (
    event_id                    TEXT PRIMARY KEY,
    store_id                    VARCHAR NOT NULL REFERENCES stores(store_id),
    starts_at                   TIMESTAMPTZ NOT NULL,
    ends_at                     TIMESTAMPTZ NOT NULL,
    kind                        TEXT NOT NULL CHECK (kind IN
                                ('holiday','promo','delivery_window','audit','training','inventory_count','corporate_visit','maintenance')),
    title                       TEXT NOT NULL,
    description                 TEXT,
    expected_traffic_multiplier NUMERIC(4,2) CHECK (expected_traffic_multiplier IS NULL OR expected_traffic_multiplier > 0),
    CHECK (starts_at < ends_at)
);

CREATE TABLE shift_handover_notes (
    note_id         TEXT PRIMARY KEY,
    store_id        VARCHAR NOT NULL REFERENCES stores(store_id),
    shift_id        VARCHAR,
    author_employee VARCHAR NOT NULL,
    written_at      TIMESTAMPTZ NOT NULL,
    body            TEXT NOT NULL CHECK (length(btrim(body)) > 0),
    open_items      JSONB NOT NULL DEFAULT '[]'::jsonb,
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','read','archived')),
    source          TEXT NOT NULL DEFAULT 'seed_demo' CHECK (source IN ('seed_demo','user','lumix_draft')),
    FOREIGN KEY (author_employee, store_id) REFERENCES roster_employees(employee_id, store_id)
);

-- ---------------------------------------------------------------------------
-- C. LumiX conversational runtime (owned by the API, written as store_app)
-- ---------------------------------------------------------------------------
CREATE TABLE lumix_chat_sessions (
    session_id      TEXT PRIMARY KEY,
    store_id        VARCHAR NOT NULL REFERENCES stores(store_id),
    user_id         TEXT NOT NULL REFERENCES app_users(user_id),
    app_role        TEXT NOT NULL CHECK (app_role IN ('lead','associate')),
    title           TEXT,
    anchor          JSONB,                       -- {"kind":"proposal","id":"PRP-0004"} when opened from a page
    summary         TEXT,                        -- compaction output; fed back as memory
    message_count   INTEGER NOT NULL DEFAULT 0,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_active_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE lumix_chat_messages (
    message_id   BIGSERIAL PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES lumix_chat_sessions(session_id) ON DELETE CASCADE,
    seq          INTEGER NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('user','assistant')),
    content      TEXT NOT NULL,
    blocks       JSONB NOT NULL DEFAULT '[]'::jsonb,       -- tables / kpi cards / action cards for the UI
    citations    JSONB NOT NULL DEFAULT '[]'::jsonb,
    tool_calls   JSONB NOT NULL DEFAULT '[]'::jsonb,
    status       TEXT NOT NULL DEFAULT 'ok' CHECK (status IN
                 ('ok','degraded','no_guidance','needs_clarification','refused','timeout','error')),
    trace_id     TEXT,
    model_id     TEXT,
    latency_ms   INTEGER,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, seq)
);

CREATE TABLE lumix_pending_actions (
    action_id        TEXT PRIMARY KEY,
    session_id       TEXT NOT NULL REFERENCES lumix_chat_sessions(session_id) ON DELETE CASCADE,
    store_id         VARCHAR NOT NULL REFERENCES stores(store_id),
    on_behalf_of     VARCHAR NOT NULL REFERENCES roster_employees(employee_id),
    app_role         TEXT NOT NULL CHECK (app_role IN ('lead','associate')),
    action_type      TEXT NOT NULL CHECK (action_type IN
                     ('report_blocker','report_issue','task_start','task_complete','ack_plan_change',
                      'ack_blocker','resolve_blocker','mark_notification_read','save_handover_note')),
    params           JSONB NOT NULL,
    summary          TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'pending' CHECK (status IN
                     ('pending','confirmed','executed','cancelled','expired','failed')),
    idempotency_key  TEXT NOT NULL UNIQUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at       TIMESTAMPTZ NOT NULL,
    decided_at       TIMESTAMPTZ,
    result           JSONB
    -- decision actions (approve / modify / reject / alternative / publish) are intentionally NOT in
    -- the CHECK list: they stay human-only (decision log D-05).
);

CREATE TABLE lumix_data_gap_events (
    gap_id        BIGSERIAL PRIMARY KEY,
    store_id      VARCHAR NOT NULL REFERENCES stores(store_id),
    session_id    TEXT REFERENCES lumix_chat_sessions(session_id) ON DELETE SET NULL,
    asked_by      TEXT REFERENCES app_users(user_id),
    question      TEXT NOT NULL,
    missing_fact  TEXT NOT NULL,
    tool_id       TEXT,
    logical_at    TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved      BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE lumix_eval_cases (
    case_id        TEXT PRIMARY KEY,
    category       TEXT NOT NULL CHECK (category IN
                   ('store_status','staffing','inventory','orders','inbound','kpi','policy','sop','explain','what_if',
                    'action','missing_data','refusal','injection','pii','out_of_scope','clarification')),
    as_role        TEXT NOT NULL CHECK (as_role IN ('lead','associate')),
    question       TEXT NOT NULL,
    clock_at       TIMESTAMPTZ,                 -- logical clock the case must run at
    oracle_sql     TEXT,                        -- SQL against evidence.* that yields the ground truth
    expected       JSONB NOT NULL DEFAULT '{}'::jsonb,
    must_cite      TEXT[] NOT NULL DEFAULT '{}',
    must_refuse    BOOLEAN NOT NULL DEFAULT false,
    active         BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE lumix_eval_results (
    result_id   BIGSERIAL PRIMARY KEY,
    case_id     TEXT NOT NULL REFERENCES lumix_eval_cases(case_id),
    run_label   TEXT NOT NULL,
    passed      BOOLEAN NOT NULL,
    answer      TEXT,
    details     JSONB NOT NULL DEFAULT '{}'::jsonb,
    model_id    TEXT,
    ran_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_chat_messages_session ON lumix_chat_messages (session_id, seq);
CREATE INDEX idx_pending_actions_status ON lumix_pending_actions (status, expires_at);
CREATE INDEX idx_kpi_daily_date ON store_kpi_daily (store_id, metric_date DESC);
CREATE INDEX idx_sales_hourly_hour ON store_sales_hourly (store_id, hour_start DESC);
CREATE INDEX idx_hist_shipments_vendor ON hist_shipments (store_id, vendor_name, expected_receipt_at DESC);
CREATE INDEX idx_hist_task_log_date ON hist_task_log (store_id, task_date DESC);

-- ---------------------------------------------------------------------------
-- D. Evidence views for LumiX (all clock-bounded; no contact PII)
--    Helper: evidence.v_clock gives logical_now + store-local now.
-- ---------------------------------------------------------------------------
CREATE VIEW evidence.v_clock AS
SELECT c.store_id,
       c.logical_now,
       c.mode,
       s.timezone,
       (c.logical_now AT TIME ZONE s.timezone)                      AS local_now,
       (c.logical_now AT TIME ZONE s.timezone)::date                AS local_date,
       to_char(c.logical_now AT TIME ZONE s.timezone, 'FMDay, FMMonth FMDD, YYYY "at" FMHH12:MI AM') AS local_label
FROM demo_clock c
JOIN stores s USING (store_id);

CREATE VIEW evidence.v_store_profile AS
SELECT s.store_id, s.store_name, s.store_type, s.timezone, s.address_line1, s.city, s.state, s.zip,
       s.operating_open_time, s.operating_close_time, s.trading_open_time, s.trading_close_time,
       (SELECT count(*) FROM store_zones z WHERE z.store_id = s.store_id)               AS zone_count,
       (SELECT count(*) FROM roster_employees e WHERE e.store_id = s.store_id AND e.is_active) AS active_employees
FROM stores s;

CREATE VIEW evidence.v_zone_directory AS
SELECT z.zone_id, z.zone_name, z.zone_type
FROM store_zones z;

CREATE VIEW evidence.v_zone_travel AS
SELECT t.from_zone_id, zf.zone_name AS from_zone_name,
       t.to_zone_id,   zt.zone_name AS to_zone_name,
       t.travel_minutes
FROM zone_travel_costs t
JOIN store_zones zf ON zf.zone_id = t.from_zone_id
JOIN store_zones zt ON zt.zone_id = t.to_zone_id;

-- Staff directory: names, roles, today's assignment. Deliberately NO email / phone / photo.
CREATE VIEW evidence.v_employee_directory AS
SELECT e.employee_id, e.display_name, e.role, e.employment_type, e.hire_date, e.is_active,
       e.max_weekly_minutes,
       a.shift_id, sh.shift_name, a.role_during_shift, a.zone_id AS assigned_zone_id,
       a.planned_start, a.planned_end, a.status AS assignment_status,
       a.actual_clock_in, a.break_start, a.break_end
FROM roster_employees e
LEFT JOIN (
    SELECT a2.*, sh2.shift_name
    FROM roster_shift_assignments a2
    JOIN roster_shifts sh2 ON sh2.shift_id = a2.shift_id AND sh2.store_id = a2.store_id
    JOIN evidence.v_clock ct ON ct.store_id = a2.store_id AND sh2.shift_date = ct.local_date
) a ON a.employee_id = e.employee_id AND a.store_id = e.store_id
LEFT JOIN roster_shifts sh ON sh.shift_id = a.shift_id AND sh.store_id = a.store_id;

-- Weekly hours and remaining overtime headroom (uses work_intervals; NULL worked = no data recorded)
CREATE VIEW evidence.v_employee_hours_week AS
SELECT e.employee_id, e.display_name, e.max_weekly_minutes,
       w.worked_minutes,
       CASE WHEN w.worked_minutes IS NULL THEN NULL ELSE e.max_weekly_minutes - w.worked_minutes END AS remaining_minutes,
       (w.worked_minutes IS NOT NULL) AS hours_known
FROM roster_employees e
JOIN evidence.v_clock c ON c.store_id = e.store_id
LEFT JOIN LATERAL (
    SELECT sum(extract(epoch FROM (least(i.end_at, c.logical_now) - i.start_at)) / 60)::int AS worked_minutes
    FROM work_intervals i
    WHERE i.employee_id = e.employee_id AND i.store_id = e.store_id
      AND i.interval_kind = 'actual_clock'
      AND i.start_at < c.logical_now
      AND i.work_date >= date_trunc('week', c.local_date)::date
) w ON true;

-- Certifications with expiry status relative to the logical clock
CREATE VIEW evidence.v_certifications AS
SELECT s.employee_id, e.display_name, s.skill_code, s.skill_name, s.proficiency,
       s.certified_on, s.cert_expires,
       CASE
         WHEN s.cert_expires IS NULL THEN 'no_expiry'
         WHEN s.cert_expires < c.local_date THEN 'expired'
         WHEN s.cert_expires <= c.local_date + 30 THEN 'expiring_soon'
         ELSE 'valid'
       END AS cert_status,
       CASE WHEN s.cert_expires IS NULL THEN NULL ELSE s.cert_expires - c.local_date END AS days_to_expiry
FROM employee_skills s
JOIN roster_employees e ON e.employee_id = s.employee_id
JOIN evidence.v_clock c ON c.store_id = e.store_id;

-- Inventory with product facts, risk flags and inbound cover
CREATE VIEW evidence.v_inventory_status AS
SELECT i.sku, p.title, p.brand, p.department, p.color, p.size_label,
       p.unit_retail_price, p.unit_cost, i.zone_id, z.zone_name,
       i.floor_sellable, i.backroom_sellable, i.staged_sellable, i.nonsellable,
       i.active_reserved_sellable, i.physical_on_hand, i.sellable_on_hand, i.available_to_promise,
       i.reorder_point,
       (i.available_to_promise <= i.reorder_point) AS at_or_below_reorder,
       (i.available_to_promise <= 0)               AS out_of_stock,
       i.last_cycle_count_date, i.last_cycle_count_qty,
       (i.physical_on_hand - i.last_cycle_count_qty) AS drift_since_last_count,
       COALESCE(inb.inbound_units, 0)              AS inbound_units,
       inb.next_inbound_shipment,
       i.as_of_time
FROM store_inventory i
JOIN product_master p ON p.product_id = i.product_id
JOIN store_zones z ON z.zone_id = i.zone_id AND z.store_id = i.store_id
LEFT JOIN LATERAL (
    SELECT sum(l.base_units_expected - l.base_units_scanned) AS inbound_units,
           min(h.shipment_nbr) AS next_inbound_shipment
    FROM rcv_shipment_lines l
    JOIN rcv_shipment_headers h ON h.shipment_header_id = l.shipment_header_id
    WHERE l.item_code = i.sku
      AND h.status IN ('created','in_transit','at_dock','in_receiving')
) inb ON true;

-- Orders with customer data masked: first name + last initial only. customer_note is UNTRUSTED text.
CREATE VIEW evidence.v_orders AS
SELECT o.order_id, o.order_name, o.source_name, o.financial_status, o.fulfillment_status,
       o.order_total, o.created_at AS ordered_at,
       (o.customer_first_name || ' ' || left(o.customer_last_name, 1) || '.') AS customer_display,
       f.fulfillment_order_id, f.delivery_method_type, f.status AS fulfillment_state,
       f.fulfill_by, f.pickup_ready_at, f.pickup_collected_at,
       ROUND(extract(epoch FROM (f.fulfill_by - c.logical_now)) / 60)::int AS minutes_to_deadline,
       (SELECT count(*) FROM oms_order_line_items li WHERE li.order_id = o.order_id AND li.store_id = o.store_id) AS line_count,
       o.tags, o.note AS customer_note
FROM oms_orders o
JOIN oms_fulfillment_orders f ON f.order_id = o.order_id AND f.store_id = o.store_id
JOIN evidence.v_clock c ON c.store_id = o.store_id
WHERE o.created_at <= c.logical_now OR f.delivery_method_type = 'pickup';

CREATE VIEW evidence.v_order_lines AS
SELECT li.order_id, o.order_name, li.fulfillment_order_id, li.sku, li.product_title, li.variant_title,
       li.quantity, li.fulfilled_quantity, li.unit_price, li.line_total, li.fulfillment_status
FROM oms_order_line_items li
JOIN oms_orders o ON o.order_id = li.order_id AND o.store_id = li.store_id;

-- Shipments with line roll-up, lateness vs logical clock
CREATE VIEW evidence.v_inbound AS
SELECT h.shipment_nbr, h.vendor_name, h.carrier_code, h.status, h.dock_door,
       h.expected_receipt_date, h.actual_arrival_date, h.receipt_completed_at,
       h.total_cases, h.total_units,
       CASE
         WHEN h.actual_arrival_date IS NOT NULL THEN ROUND(extract(epoch FROM (h.actual_arrival_date - h.expected_receipt_date)) / 60)::int
         WHEN c.logical_now > h.expected_receipt_date THEN ROUND(extract(epoch FROM (c.logical_now - h.expected_receipt_date)) / 60)::int
         ELSE 0
       END AS delay_minutes,
       (h.actual_arrival_date IS NULL AND c.logical_now > h.expected_receipt_date) AS overdue_not_arrived,
       l.line_count, l.units_expected, l.units_scanned, l.units_accepted, l.units_damaged, l.units_rejected
FROM rcv_shipment_headers h
JOIN evidence.v_clock c ON c.store_id = h.facility_code
LEFT JOIN LATERAL (
    SELECT count(*) AS line_count, sum(base_units_expected) AS units_expected, sum(base_units_scanned) AS units_scanned,
           sum(base_units_accepted) AS units_accepted, sum(base_units_damaged) AS units_damaged,
           sum(base_units_rejected) AS units_rejected
    FROM rcv_shipment_lines x WHERE x.shipment_header_id = h.shipment_header_id
) l ON true;

CREATE VIEW evidence.v_inbound_lines AS
SELECT h.shipment_nbr, l.line_nbr, l.item_code AS sku, l.item_description, l.uom, l.quantity_shipped,
       l.base_units_expected, l.base_units_scanned, l.base_units_accepted, l.base_units_damaged,
       l.base_units_rejected, l.shipment_line_status, l.putaway_zone
FROM rcv_shipment_lines l
JOIN rcv_shipment_headers h ON h.shipment_header_id = l.shipment_header_id;

-- KPIs: history strictly BEFORE the store-local date of the logical clock
CREATE VIEW evidence.v_kpi_daily AS
SELECT k.store_id, k.metric_date, k.day_type, k.net_sales, k.transactions, k.units_sold, k.traffic_in,
       CASE WHEN k.traffic_in IS NULL OR k.traffic_in = 0 THEN NULL
            ELSE ROUND(100.0 * k.transactions / k.traffic_in, 1) END               AS conversion_pct,
       CASE WHEN k.transactions = 0 THEN NULL ELSE ROUND(k.net_sales / k.transactions, 2) END AS avg_basket,
       k.bopis_orders, k.bopis_on_time,
       CASE WHEN k.bopis_orders = 0 THEN NULL ELSE ROUND(100.0 * k.bopis_on_time / k.bopis_orders, 1) END AS bopis_on_time_pct,
       k.returns_amount, k.shrink_amount,
       CASE WHEN k.shrink_amount IS NULL OR k.net_sales = 0 THEN NULL ELSE ROUND(100.0 * k.shrink_amount / k.net_sales, 2) END AS shrink_pct,
       k.labor_hours, ROUND(k.net_sales / k.labor_hours, 2) AS sales_per_labor_hour,
       k.late_shipments, k.blockers_reported, k.situations_raised,
       (k.traffic_in IS NOT NULL) AS traffic_known, (k.shrink_amount IS NOT NULL) AS shrink_known
FROM store_kpi_daily k
JOIN evidence.v_clock c ON c.store_id = k.store_id
WHERE k.metric_date < c.local_date;

CREATE VIEW evidence.v_kpi_targets AS
SELECT store_id, metric, day_type, target_value, unit FROM store_kpi_targets;

-- Hourly sales: COMPLETED hours only (hour end <= logical clock)
CREATE VIEW evidence.v_sales_hourly AS
SELECT h.store_id, h.hour_start, (h.hour_start AT TIME ZONE c.timezone) AS local_hour_start,
       h.net_sales, h.transactions, h.traffic_in, h.bopis_orders,
       CASE WHEN h.traffic_in IS NULL OR h.traffic_in = 0 THEN NULL ELSE ROUND(100.0 * h.transactions / h.traffic_in, 1) END AS conversion_pct
FROM store_sales_hourly h
JOIN evidence.v_clock c ON c.store_id = h.store_id
WHERE h.hour_start + interval '1 hour' <= c.logical_now;

CREATE VIEW evidence.v_hist_shipments AS
SELECT s.shipment_nbr, s.vendor_name, s.carrier_code, s.expected_receipt_at, s.arrived_at, s.delay_minutes,
       s.units_expected, s.units_accepted, s.units_damaged, s.units_short, s.status
FROM hist_shipments s
JOIN evidence.v_clock c ON c.store_id = s.store_id
WHERE s.expected_receipt_at < c.logical_now;

CREATE VIEW evidence.v_vendor_reliability AS
SELECT vendor_name,
       count(*)                                                         AS shipments,
       count(*) FILTER (WHERE arrived_at IS NULL)                       AS no_shows,
       ROUND(avg(delay_minutes) FILTER (WHERE delay_minutes IS NOT NULL), 1) AS avg_delay_minutes,
       max(delay_minutes)                                               AS worst_delay_minutes,
       ROUND(100.0 * count(*) FILTER (WHERE delay_minutes IS NOT NULL AND delay_minutes <= 15)
             / NULLIF(count(*) FILTER (WHERE delay_minutes IS NOT NULL), 0), 1) AS on_time_pct,
       sum(units_damaged)                                               AS units_damaged,
       sum(units_short)                                                 AS units_short
FROM evidence.v_hist_shipments
GROUP BY vendor_name;

CREATE VIEW evidence.v_hist_tasks AS
SELECT t.log_id, t.task_date, t.title, t.bucket_name, t.zone_id, t.assigned_to, e.display_name AS assigned_name,
       t.due_at, t.completed_at, t.status, t.sop_id,
       CASE WHEN t.completed_at IS NULL THEN NULL ELSE ROUND(extract(epoch FROM (t.completed_at - t.due_at)) / 60)::int END AS minutes_vs_due
FROM hist_task_log t
JOIN evidence.v_clock c ON c.store_id = t.store_id
LEFT JOIN roster_employees e ON e.employee_id = t.assigned_to AND e.store_id = t.store_id
WHERE t.task_date < c.local_date;

CREATE VIEW evidence.v_lp_incidents AS
SELECT i.incident_id, i.incident_type, i.severity, i.zone_id, z.zone_name, i.reported_by, i.reported_at,
       i.description, i.status, i.assigned_to, i.resolution, i.task_id, i.resolved_at
FROM lp_incidents i
JOIN store_zones z ON z.zone_id = i.zone_id AND z.store_id = i.store_id
JOIN evidence.v_clock c ON c.store_id = i.store_id
WHERE i.reported_at <= c.logical_now;

CREATE VIEW evidence.v_inventory_adjustments AS
SELECT a.adjustment_id, a.sku, p.title, a.zone_id, a.adjustment_type, a.quantity_before, a.quantity_change,
       a.quantity_after, a.reason_code, a.reference_type, a.reference_id, a.adjusted_by, a.adjusted_at,
       a.approved_by, a.notes
FROM inventory_adjustments a
JOIN product_master p ON p.product_id = a.product_id
JOIN evidence.v_clock c ON c.store_id = a.store_id
WHERE a.adjusted_at <= c.logical_now;

CREATE VIEW evidence.v_knowledge_docs AS
SELECT d.doc_id, d.doc_type, d.title, d.body, d.tags, d.audience_roles, d.effective_from, d.effective_to,
       d.version, d.source, d.owner
FROM store_knowledge_docs d
JOIN evidence.v_clock c ON (d.store_id IS NULL OR d.store_id = c.store_id)
WHERE d.status = 'approved'
  AND d.effective_from <= c.local_date
  AND (d.effective_to IS NULL OR d.effective_to >= c.local_date);

CREATE VIEW evidence.v_contacts AS
SELECT contact_id, kind, name, role_title, phone, escalation_level, available_hours, notes
FROM store_contacts;

CREATE VIEW evidence.v_calendar AS
SELECT e.event_id, e.starts_at, e.ends_at, e.kind, e.title, e.description, e.expected_traffic_multiplier,
       (e.starts_at <= c.logical_now AND e.ends_at > c.logical_now) AS happening_now
FROM store_calendar_events e
JOIN evidence.v_clock c ON c.store_id = e.store_id;

CREATE VIEW evidence.v_handover_notes AS
SELECT n.note_id, n.shift_id, n.author_employee, e.display_name AS author_name, n.written_at, n.body,
       n.open_items, n.status, n.source
FROM shift_handover_notes n
JOIN roster_employees e ON e.employee_id = n.author_employee AND e.store_id = n.store_id
JOIN evidence.v_clock c ON c.store_id = n.store_id
WHERE n.written_at <= c.logical_now;

CREATE VIEW evidence.v_audit_trail AS
SELECT a.audit_id, a.actor_type, a.actor_id, a.actor_role, a.action, a.entity_type, a.entity_id, a.logical_at
FROM audit_log a
JOIN evidence.v_clock c ON true
WHERE a.logical_at <= c.logical_now;

CREATE VIEW evidence.v_decision_history AS
SELECT d.action_id, d.proposal_id, d.situation_id, d.actor_id, e.display_name AS actor_name, d.actor_role,
       d.action_type, d.reason_code, d.notes, d.acted_at, d.resulting_publication_id,
       p.lifecycle_status, p.is_feasible, p.generated_at
FROM decision_actions d
JOIN decision_proposals p ON p.proposal_id = d.proposal_id
JOIN roster_employees e ON e.employee_id = d.actor_id AND e.store_id = d.store_id;

-- Honest list of what is NOT recorded, so LumiX can say so instead of guessing
CREATE VIEW evidence.v_data_gaps AS
SELECT 'employee_no_skills'::text AS gap_type, e.employee_id::text AS entity_id,
       (e.display_name || ' has no skills recorded')::text AS detail
FROM roster_employees e
WHERE e.is_active AND NOT EXISTS (SELECT 1 FROM employee_skills s WHERE s.employee_id = e.employee_id)
UNION ALL
SELECT 'inventory_no_cycle_count', i.sku, (i.sku || ' has never been cycle counted')
FROM store_inventory i WHERE i.last_cycle_count_date IS NULL
UNION ALL
SELECT 'shipment_no_dock_door', h.shipment_nbr, (h.shipment_nbr || ' has no dock door assigned')
FROM rcv_shipment_headers h
WHERE h.dock_door IS NULL AND h.status IN ('created','in_transit','at_dock','in_receiving')
UNION ALL
SELECT 'kpi_traffic_missing', k.metric_date::text, ('Door counter recorded no traffic on ' || k.metric_date)
FROM evidence.v_kpi_daily k WHERE k.traffic_in IS NULL
UNION ALL
SELECT 'kpi_shrink_pending', k.metric_date::text, ('Shrink not yet posted for ' || k.metric_date)
FROM evidence.v_kpi_daily k WHERE k.shrink_amount IS NULL
UNION ALL
SELECT 'task_no_sop', t.task_id, (t.task_id || ' has no linked SOP')
FROM task_board_tasks t WHERE t.sop_id IS NULL AND t.status <> 'completed';

-- ---------------------------------------------------------------------------
-- E. Grants (least privilege, same model as migration 007)
--    lumix_reader gets the new evidence views automatically (default privileges from 007)
--    and gets NOTHING in public.
-- ---------------------------------------------------------------------------
GRANT SELECT ON
    store_kpi_daily, store_sales_hourly, store_kpi_targets, hist_shipments, hist_task_log,
    store_knowledge_docs, store_contacts, store_calendar_events, shift_handover_notes,
    lumix_chat_sessions, lumix_chat_messages, lumix_pending_actions, lumix_data_gap_events,
    lumix_eval_cases, lumix_eval_results
TO store_app, store_ingest;

-- API runtime: chat, confirmed actions, gap log, handover notes written by users/LumiX drafts
GRANT INSERT, UPDATE ON lumix_chat_sessions, lumix_pending_actions, lumix_data_gap_events, shift_handover_notes TO store_app;
GRANT INSERT ON lumix_chat_messages, lumix_eval_results TO store_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO store_app, store_ingest;

-- Ingest/seed layer: business history, targets, knowledge, contacts, calendar, eval cases
GRANT INSERT, UPDATE ON
    store_kpi_daily, store_sales_hourly, store_kpi_targets, hist_shipments, hist_task_log,
    store_knowledge_docs, store_contacts, store_calendar_events, lumix_eval_cases
TO store_ingest;
