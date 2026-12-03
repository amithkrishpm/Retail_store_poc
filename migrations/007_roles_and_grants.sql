-- ============================================================================
-- Migration 007: application roles, least-privilege grants (P1.W2.T06)
--   store_app    - the API service: writes runtime/decision tables, NEVER source-owned tables
--   store_ingest - adapters/replay: writes source-owned canonical tables
--   lumix_reader - LumiX: SELECT on evidence views + EXECUTE eligible_sop_sections only
-- Roles are created NOLOGIN here; scripts/bootstrap_roles.py enables LOGIN and sets passwords
-- from the environment (no secrets in SQL).
-- ============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'store_app') THEN
        CREATE ROLE store_app NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'store_ingest') THEN
        CREATE ROLE store_ingest NOLOGIN;
    END IF;
END
$$;

-- Nothing is reachable by default.
REVOKE ALL ON SCHEMA public   FROM PUBLIC;
REVOKE ALL ON SCHEMA evidence FROM PUBLIC;
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO store_app, store_ingest;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO store_app, store_ingest;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO store_app, store_ingest;

-- ---- store_app: runtime state it owns ----
GRANT INSERT, UPDATE ON
    app_users, app_sessions, demo_clock, idempotency_keys, notifications, outbound_commands,
    playbook_definitions, situations, situation_entities, issue_reports, information_requests,
    proposal_actions, decision_proposals, rule_execution_log, lumix_interactions,
    task_board_tasks, task_assignments, task_blockers, task_dependencies, shift_publications,
    store_inventory, work_intervals
TO store_app;
GRANT DELETE ON app_sessions TO store_app;
-- append-only for the app (also enforced by triggers)
GRANT INSERT ON audit_log, situation_events, monitor_results, decision_actions, inventory_adjustments TO store_app;

-- ---- store_ingest: source-owned canonical data and feed bookkeeping ----
GRANT INSERT, UPDATE ON
    stores, store_zones, product_master, product_uom_conversion, source_entity_mapping,
    roster_employees, roster_shifts, roster_shift_assignments, employee_skills,
    oms_orders, oms_fulfillment_orders, oms_order_line_items,
    rcv_shipment_headers, rcv_shipment_lines,
    store_inventory, inventory_reservations,
    task_board_buckets, task_board_tasks,
    source_reference_registry, source_event_log, source_data_versions, source_heartbeats,
    ingestion_rejections, replay_runs, demo_clock, task_rules
TO store_ingest;
GRANT INSERT ON sop_documents, sop_sections TO store_ingest;

-- ---- LumiX stays exactly as narrow as before: evidence only ----
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM lumix_reader;
GRANT USAGE ON SCHEMA evidence TO lumix_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO lumix_reader;
GRANT EXECUTE ON FUNCTION evidence.eligible_sop_sections(text, text, timestamptz) TO lumix_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA evidence GRANT SELECT ON TABLES TO lumix_reader;
