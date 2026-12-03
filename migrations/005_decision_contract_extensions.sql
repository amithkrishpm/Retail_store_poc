-- ============================================================================
-- Migration 005: decision-contract extensions, invariants and immutability (P1.W2.T04)
-- Additive columns + widened CHECKs on Phase 1 tables; triggers that make the
-- "original deadline/priority are never overwritten" and "history is retained"
-- rules true at the database level.
-- ============================================================================

-- ---- decision_proposals: link to situations, lineage, method trace, impact, solvability ----
ALTER TABLE decision_proposals
    ADD COLUMN situation_id            TEXT REFERENCES situations (situation_id),
    ADD COLUMN supersedes_proposal_id  VARCHAR(40) REFERENCES decision_proposals (proposal_id),
    ADD COLUMN method_trace            JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN impact                  JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN solvability             JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN expires_at              TIMESTAMPTZ;

ALTER TABLE decision_proposals DROP CONSTRAINT decision_proposals_lifecycle_status_check;
ALTER TABLE decision_proposals ADD CONSTRAINT decision_proposals_lifecycle_status_check
    CHECK (lifecycle_status IN (
        'proposed', 'approved', 'approved_modified', 'rejected', 'alternative_requested',
        'stale', 'superseded', 'expired', 'executing', 'executed', 'execution_failed'));
CREATE INDEX idx_proposals_situation ON decision_proposals (situation_id, generated_at);

-- ---- decision_actions: add request_alternative and approval context ----
ALTER TABLE decision_actions DROP CONSTRAINT decision_actions_action_type_check;
ALTER TABLE decision_actions ADD CONSTRAINT decision_actions_action_type_check
    CHECK (action_type IN ('approve', 'reject', 'modify_and_approve', 'request_alternative'));
ALTER TABLE decision_actions
    ADD COLUMN situation_id               TEXT REFERENCES situations (situation_id),
    ADD COLUMN modifications              JSONB,
    ADD COLUMN expected_snapshot_version  INT,
    ADD COLUMN resulting_publication_id   VARCHAR(30) REFERENCES shift_publications (publication_id);

-- ---- rule_execution_log ----
ALTER TABLE rule_execution_log
    ADD COLUMN situation_id          TEXT REFERENCES situations (situation_id),
    ADD COLUMN method                TEXT,
    ADD COLUMN input_snapshot_version INT;

-- ---- lumix_interactions ----
ALTER TABLE lumix_interactions
    ADD COLUMN intent        TEXT,
    ADD COLUMN situation_id  TEXT REFERENCES situations (situation_id),
    ADD COLUMN proposal_id   VARCHAR(40) REFERENCES decision_proposals (proposal_id),
    ADD COLUMN request_id    TEXT,
    ADD COLUMN on_behalf_of  VARCHAR(20) REFERENCES roster_employees (employee_id),
    ADD COLUMN status        TEXT NOT NULL DEFAULT 'ok'
               CHECK (status IN ('ok', 'degraded', 'no_applicable_sop', 'timeout', 'error')),
    ADD COLUMN feedback      TEXT CHECK (feedback IN ('helpful', 'not_helpful'));

-- ---- task_blockers: link to situations, lead acknowledgement ----
ALTER TABLE task_blockers
    ADD COLUMN situation_id     TEXT REFERENCES situations (situation_id),
    ADD COLUMN acknowledged_by  VARCHAR(20) REFERENCES roster_employees (employee_id),
    ADD COLUMN acknowledged_at  TIMESTAMPTZ;

-- ---- task_board_tasks: remember which situation created a task ----
ALTER TABLE task_board_tasks
    ADD COLUMN created_by_situation_id TEXT REFERENCES situations (situation_id);

-- ---- shift_publications: link plans to the decision that produced them; widen trigger set ----
ALTER TABLE shift_publications
    ADD COLUMN situation_id TEXT REFERENCES situations (situation_id),
    ADD COLUMN proposal_id  VARCHAR(40) REFERENCES decision_proposals (proposal_id);
ALTER TABLE shift_publications DROP CONSTRAINT shift_publications_trigger_event_check;
ALTER TABLE shift_publications ADD CONSTRAINT shift_publications_trigger_event_check
    CHECK (trigger_event IN (
        'shift_start', 'truck_arrival', 'blocker_escalation', 'manual_replan', 'staffing_change',
        'situation_approval', 'blocker_replan', 'inbound_disruption'));

-- ---- sop_sections: content hash for citation integrity (backfill BEFORE the immutability trigger) ----
ALTER TABLE sop_sections ADD COLUMN section_sha256 TEXT;
UPDATE sop_sections SET section_sha256 = encode(sha256(convert_to(body_text, 'UTF8')), 'hex');
ALTER TABLE sop_sections ALTER COLUMN section_sha256 SET NOT NULL;

-- The database itself guarantees the hash always matches the stored body text.
CREATE OR REPLACE FUNCTION sop_sections_set_hash() RETURNS trigger AS $$
BEGIN
    NEW.section_sha256 := encode(sha256(convert_to(NEW.body_text, 'UTF8')), 'hex');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_sop_sections_hash
    BEFORE INSERT ON sop_sections
    FOR EACH ROW EXECUTE FUNCTION sop_sections_set_hash();

-- ============================================================================
-- Invariant and immutability triggers
-- ============================================================================

-- Original deadline and priority are write-once (re-planning changes due_at / priority only).
CREATE OR REPLACE FUNCTION protect_original_task_fields() RETURNS trigger AS $$
BEGIN
    IF NEW.original_due_at IS DISTINCT FROM OLD.original_due_at THEN
        RAISE EXCEPTION 'task_board_tasks.original_due_at is immutable (task %)', OLD.task_id
            USING ERRCODE = 'raise_exception';
    END IF;
    IF NEW.original_priority IS DISTINCT FROM OLD.original_priority THEN
        RAISE EXCEPTION 'task_board_tasks.original_priority is immutable (task %)', OLD.task_id
            USING ERRCODE = 'raise_exception';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_protect_original_task_fields
    BEFORE UPDATE ON task_board_tasks
    FOR EACH ROW EXECUTE FUNCTION protect_original_task_fields();

-- Immutable tables (history is never rewritten).
CREATE TRIGGER trg_sop_sections_immutable
    BEFORE UPDATE OR DELETE ON sop_sections
    FOR EACH ROW EXECUTE FUNCTION forbid_modification();
CREATE TRIGGER trg_inventory_adjustments_immutable
    BEFORE UPDATE OR DELETE ON inventory_adjustments
    FOR EACH ROW EXECUTE FUNCTION forbid_modification();
CREATE TRIGGER trg_decision_actions_immutable
    BEFORE UPDATE OR DELETE ON decision_actions
    FOR EACH ROW EXECUTE FUNCTION forbid_modification();

-- Publications: the only permitted change is active -> superseded; never deleted.
CREATE OR REPLACE FUNCTION protect_shift_publications() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'shift_publications rows are never deleted' USING ERRCODE = 'raise_exception';
    END IF;
    IF OLD.status = 'active' AND NEW.status = 'superseded'
       AND (to_jsonb(OLD) - 'status') = (to_jsonb(NEW) - 'status') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'shift_publications are immutable except active -> superseded (publication %)', OLD.publication_id
        USING ERRCODE = 'raise_exception';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_shift_publications_protect
    BEFORE UPDATE OR DELETE ON shift_publications
    FOR EACH ROW EXECUTE FUNCTION protect_shift_publications();

-- Task dependencies must stay acyclic.
CREATE OR REPLACE FUNCTION task_dependency_acyclic() RETURNS trigger AS $$
BEGIN
    IF EXISTS (
        WITH RECURSIVE reach(task_id) AS (
            SELECT d.successor_task_id FROM task_dependencies d
             WHERE d.predecessor_task_id = NEW.successor_task_id
            UNION
            SELECT d.successor_task_id FROM task_dependencies d JOIN reach r ON d.predecessor_task_id = r.task_id
        )
        SELECT 1 FROM reach WHERE task_id = NEW.predecessor_task_id
    ) THEN
        RAISE EXCEPTION 'task dependency % -> % would create a cycle', NEW.predecessor_task_id, NEW.successor_task_id
            USING ERRCODE = 'raise_exception';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_task_dependency_acyclic
    BEFORE INSERT OR UPDATE ON task_dependencies
    FOR EACH ROW EXECUTE FUNCTION task_dependency_acyclic();
