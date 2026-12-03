-- ============================================================================
-- Migration 006: evidence views v2 and SOP eligibility (P1.W2.T05)
-- Read-only evidence for LumiX. Views are owned by the migration owner, so lumix_reader
-- needs NO privileges on public tables. No PII columns are exposed.
-- ============================================================================

-- ---- replace the three views that depended on replay_runs / lacked fields ----
DROP VIEW IF EXISTS evidence.v_store_snapshot;
DROP VIEW IF EXISTS evidence.v_source_freshness;
DROP VIEW IF EXISTS evidence.v_task_workload;

CREATE VIEW evidence.v_store_snapshot AS
SELECT
    s.store_id, s.store_name, s.timezone,
    s.operating_open_time, s.operating_close_time, s.trading_open_time, s.trading_close_time,
    c.logical_now, c.mode AS clock_mode, c.snapshot_version, c.run_id
FROM stores s
LEFT JOIN demo_clock c ON c.store_id = s.store_id;

CREATE VIEW evidence.v_source_freshness AS
SELECT
    h.source_system, h.store_id, h.last_observed_at, h.freshness_threshold_minutes,
    c.logical_now AS scenario_clock,
    EXTRACT(EPOCH FROM (c.logical_now - h.last_observed_at)) / 60.0 AS age_minutes,
    (EXTRACT(EPOCH FROM (c.logical_now - h.last_observed_at)) / 60.0) <= h.freshness_threshold_minutes AS is_fresh
FROM source_heartbeats h
LEFT JOIN demo_clock c ON c.store_id = h.store_id;

CREATE VIEW evidence.v_task_workload AS
SELECT
    t.task_id, t.store_id, t.bucket_id, b.bucket_name, t.title, t.status,
    t.priority, t.original_priority,
    t.estimated_duration_minutes, t.remaining_duration_minutes, t.required_staff_count,
    t.is_deferrable, t.is_preemptible, t.zone_id, t.assigned_to,
    t.earliest_start_at, t.original_due_at, t.due_at, t.planned_start_at, t.planned_end_at,
    t.actual_started_at, t.actual_completed_at,
    t.has_blocker, t.blocker_reason, t.blocker_reported_at,
    t.sop_id, t.sop_version_id, t.plan_revision, t.published_in, t.row_version,
    t.source_type, t.source_reference_id
FROM task_board_tasks t
JOIN task_board_buckets b ON b.bucket_id = t.bucket_id AND b.store_id = t.store_id;

-- ---- new views ----
CREATE VIEW evidence.v_task_assignments AS
SELECT task_assignment_id, task_id, store_id, employee_id, assignment_role,
       planned_start_at, planned_end_at, actual_start_at, actual_end_at, assignment_state, plan_revision
FROM task_assignments;

CREATE VIEW evidence.v_roster_today AS
SELECT
    a.assignment_id, a.shift_id, a.store_id, a.employee_id,
    e.display_name, e.role AS employee_role,
    a.role_during_shift, a.zone_id, a.planned_start, a.planned_end,
    a.actual_clock_in, a.actual_clock_out, a.break_start, a.break_end,
    a.status, a.available_minutes
FROM roster_shift_assignments a
JOIN roster_employees e ON e.employee_id = a.employee_id AND e.store_id = a.store_id;

CREATE VIEW evidence.v_employee_skills AS
SELECT s.employee_id, e.store_id, s.skill_code, s.skill_name, s.proficiency, s.certified_on, s.cert_expires
FROM employee_skills s
JOIN roster_employees e ON e.employee_id = s.employee_id;

CREATE VIEW evidence.v_open_blockers AS
SELECT
    b.blocker_id, b.task_id, b.store_id, b.plan_revision, b.reported_by, b.reported_at,
    b.blocker_type, b.description, b.severity, b.resolution_status, b.situation_id,
    t.title AS task_title, t.original_due_at, t.due_at
FROM task_blockers b
JOIN task_board_tasks t ON t.task_id = b.task_id
WHERE b.resolution_status <> 'resolved';

CREATE VIEW evidence.v_situations AS
SELECT
    situation_id, store_id, playbook_id, playbook_version, situation_type, category, severity, status,
    source_kind, title, summary, detected_at, deadline_at, original_deadline_at,
    current_proposal_id, parent_situation_id, resolved_at, outcome
FROM situations;

CREATE VIEW evidence.v_proposals AS
SELECT
    proposal_id, store_id, situation_id, supersedes_proposal_id, snapshot_version, policy_version,
    generated_at, is_feasible, lifecycle_status, expires_at,
    alternatives, assumptions, evidence_refs, method_trace, impact, solvability
FROM decision_proposals;

-- ---- SOP eligibility: the ONLY way retrieval gets documents (scope-then-retrieve) ----
-- Eligible = approved, inside its effective window (store-local date), global or this store's scope,
-- and role-permitted at BOTH document and section level. Roles inherit downward:
-- store_manager > shift_lead > associate. Unknown roles get nothing.
CREATE OR REPLACE FUNCTION evidence.eligible_sop_sections(p_store text, p_role text, p_as_of timestamptz)
RETURNS TABLE (
    section_id text, sop_id text, version_id text, doc_title text, process_area text,
    section_anchor text, section_number text, section_title text, body_text text,
    keywords text[], checklist_json jsonb, order_index int, section_sha256 text,
    source_uri text, content_sha256 text, effective_date date,
    version_major int, version_minor int
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    WITH st AS (
        SELECT timezone FROM stores WHERE store_id = p_store
    ),
    allowed AS (
        SELECT CASE p_role
            WHEN 'store_manager' THEN ARRAY['store_manager', 'shift_lead', 'associate', 'specialist']
            WHEN 'shift_lead'    THEN ARRAY['shift_lead', 'associate']
            WHEN 'specialist'    THEN ARRAY['specialist', 'associate']
            WHEN 'associate'     THEN ARRAY['associate']
            ELSE ARRAY[]::text[]
        END AS roles
    )
    SELECT s.section_id::text, d.sop_id::text, d.version_id::text, d.title, d.process_area,
           s.section_anchor::text, s.section_number::text, s.section_title, s.body_text,
           s.keywords::text[], s.checklist_json, s.order_index, s.section_sha256,
           d.source_uri, d.content_sha256::text, d.effective_date,
           d.version_major, d.version_minor
    FROM sop_documents d
    JOIN sop_sections s ON s.version_id = d.version_id AND s.sop_id = d.sop_id
    CROSS JOIN st
    CROSS JOIN allowed a
    WHERE d.document_status = 'approved'
      AND d.effective_date <= (p_as_of AT TIME ZONE st.timezone)::date
      AND (d.effective_end_date IS NULL OR d.effective_end_date > (p_as_of AT TIME ZONE st.timezone)::date)
      AND ((d.scope_type = 'global' AND d.store_id IS NULL) OR d.store_id = p_store)
      AND d.applicable_roles::text[] && a.roles
      AND s.applicable_roles::text[] && a.roles
    ORDER BY d.sop_id, s.order_index
$$;

REVOKE ALL ON FUNCTION evidence.eligible_sop_sections(text, text, timestamptz) FROM PUBLIC;

-- ---- grants for the (already existing) read-only role ----
GRANT USAGE ON SCHEMA evidence TO lumix_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO lumix_reader;
GRANT EXECUTE ON FUNCTION evidence.eligible_sop_sections(text, text, timestamptz) TO lumix_reader;
