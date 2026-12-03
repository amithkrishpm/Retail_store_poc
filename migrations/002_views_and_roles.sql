-- ============================================================================
-- Store Operations POC — Migration 002: Read-Only Evidence Views & LumiX Role
-- ============================================================================

CREATE OR REPLACE VIEW evidence.v_store_snapshot AS
SELECT
    s.store_id,
    s.store_name,
    s.timezone,
    s.operating_open_time,
    s.operating_close_time,
    s.trading_open_time,
    s.trading_close_time,
    r.run_id,
    r.scenario_id,
    r.scenario_clock,
    r.snapshot_version
FROM stores s
LEFT JOIN LATERAL (
    SELECT run_id, scenario_id, scenario_clock, snapshot_version
    FROM replay_runs
    ORDER BY started_at DESC
    LIMIT 1
) r ON TRUE;

CREATE OR REPLACE VIEW evidence.v_source_freshness AS
SELECT
    h.source_system,
    h.store_id,
    h.last_observed_at,
    h.freshness_threshold_minutes,
    r.scenario_clock,
    EXTRACT(EPOCH FROM (r.scenario_clock - h.last_observed_at)) / 60.0 AS age_minutes,
    (EXTRACT(EPOCH FROM (r.scenario_clock - h.last_observed_at)) / 60.0) <= h.freshness_threshold_minutes AS is_fresh
FROM source_heartbeats h
CROSS JOIN LATERAL (
    SELECT COALESCE(MAX(scenario_clock), '2026-11-27T09:00:00-05:00'::timestamptz) AS scenario_clock
    FROM replay_runs
) r;

CREATE OR REPLACE VIEW evidence.v_pickup_commitments AS
SELECT
    o.order_id,
    o.order_name,
    o.store_id,
    o.financial_status,
    fo.fulfillment_order_id,
    fo.status AS fulfillment_status,
    fo.delivery_method_type,
    fo.fulfill_at,
    fo.fulfill_by,
    fo.pickup_ready_at,
    fo.pickup_collected_at,
    li.line_item_id,
    li.product_id,
    li.sku,
    li.product_title,
    li.quantity,
    li.fulfilled_quantity,
    li.line_total,
    fo.source_revision
FROM oms_orders o
JOIN oms_fulfillment_orders fo ON fo.order_id = o.order_id AND fo.store_id = o.store_id
JOIN oms_order_line_items li ON li.fulfillment_order_id = fo.fulfillment_order_id AND li.order_id = o.order_id;

CREATE OR REPLACE VIEW evidence.v_task_workload AS
SELECT
    t.task_id,
    t.store_id,
    t.bucket_id,
    b.bucket_name,
    t.title,
    t.status,
    t.priority,
    t.original_priority,
    t.estimated_duration_minutes,
    t.remaining_duration_minutes,
    t.required_staff_count,
    t.is_deferrable,
    t.is_preemptible,
    t.zone_id,
    t.assigned_to,
    t.earliest_start_at,
    t.original_due_at,
    t.due_at,
    t.planned_start_at,
    t.planned_end_at,
    t.has_blocker,
    t.sop_id,
    t.sop_version_id,
    t.plan_revision,
    t.row_version
FROM task_board_tasks t
JOIN task_board_buckets b ON b.bucket_id = t.bucket_id AND b.store_id = t.store_id;

CREATE OR REPLACE VIEW evidence.v_inventory_evidence AS
SELECT
    i.store_id,
    i.product_id,
    i.sku,
    pm.title AS product_title,
    pm.department,
    i.zone_id,
    i.floor_sellable,
    i.backroom_sellable,
    i.staged_sellable,
    i.nonsellable,
    i.active_reserved_sellable,
    i.physical_on_hand,
    i.sellable_on_hand,
    i.available_to_promise,
    i.last_cycle_count_date,
    i.last_cycle_count_qty,
    i.as_of_time
FROM store_inventory i
JOIN product_master pm ON pm.product_id = i.product_id;

CREATE OR REPLACE VIEW evidence.v_approved_sops AS
SELECT
    d.version_id,
    d.sop_id,
    d.scope_type,
    d.store_id,
    d.title,
    d.process_area,
    d.document_status,
    d.applicable_roles AS doc_roles,
    d.effective_date,
    d.effective_end_date,
    d.version_major,
    d.version_minor,
    d.source_uri,
    d.content_sha256,
    s.section_id,
    s.section_anchor,
    s.section_number,
    s.section_title,
    s.body_text,
    s.applicable_roles AS section_roles,
    s.keywords,
    s.checklist_json,
    s.order_index
FROM sop_documents d
JOIN sop_sections s ON s.sop_id = d.sop_id AND s.version_id = d.version_id
WHERE d.document_status = 'approved';

CREATE OR REPLACE VIEW evidence.v_shipments AS
SELECT
    h.shipment_header_id,
    h.shipment_nbr,
    h.facility_code AS store_id,
    h.vendor_name,
    h.status,
    h.expected_receipt_date,
    h.actual_arrival_date,
    h.receipt_completed_at,
    h.total_cases,
    h.total_units,
    h.dock_door,
    h.source_revision
FROM rcv_shipment_headers h;

-- Read-only DB role for future LumiX evidence queries
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lumix_reader') THEN
        CREATE ROLE lumix_reader LOGIN PASSWORD 'lumix_ro_demo_only';
    END IF;
END
$$;

REVOKE ALL ON SCHEMA public FROM lumix_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM lumix_reader;
REVOKE ALL ON SCHEMA evidence FROM lumix_reader;
GRANT USAGE ON SCHEMA evidence TO lumix_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO lumix_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA evidence GRANT SELECT ON TABLES TO lumix_reader;
