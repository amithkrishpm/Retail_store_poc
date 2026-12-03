-- ============================================================================
-- Migration 004: situation framework (P1.W2.T03)
-- Generic lifecycle for ANY operational problem: playbooks as data, situations,
-- their event history, linked entities, information requests, proposal actions,
-- issue reports and monitor results.
-- ============================================================================

CREATE TABLE playbook_definitions (
    playbook_id     TEXT NOT NULL,
    version         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('draft', 'active', 'retired')),
    definition      JSONB NOT NULL,
    content_sha256  TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (playbook_id, version)
);

CREATE TABLE situations (
    situation_id         TEXT PRIMARY KEY,
    store_id             VARCHAR(10) NOT NULL REFERENCES stores (store_id),
    playbook_id          TEXT NOT NULL,
    playbook_version     TEXT NOT NULL,
    situation_type       TEXT NOT NULL,
    category             TEXT NOT NULL,
    severity             TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low', 'info')),
    status               TEXT NOT NULL CHECK (status IN (
        'detected', 'understanding', 'gathering', 'needs_info', 'escalated', 'analysing',
        'proposed', 'approved', 'approved_modified', 'rejected', 'alternative_requested',
        'executing', 'monitoring', 'resolved', 'failed', 'replanning', 'dismissed')),
    source_kind          TEXT NOT NULL CHECK (source_kind IN ('system', 'clock', 'associate', 'lead')),
    dedup_key            TEXT NOT NULL,
    title                TEXT NOT NULL,
    summary              TEXT NOT NULL,
    detected_at          TIMESTAMPTZ NOT NULL,
    deadline_at          TIMESTAMPTZ,
    original_deadline_at TIMESTAMPTZ,
    current_proposal_id  VARCHAR(40) REFERENCES decision_proposals (proposal_id),
    parent_situation_id  TEXT REFERENCES situations (situation_id),
    presentation         JSONB NOT NULL DEFAULT '{}'::jsonb,   -- server-driven card payload (card_type, ...)
    row_version          INT NOT NULL DEFAULT 1,
    created_by           VARCHAR(20),
    resolved_at          TIMESTAMPTZ,
    outcome              TEXT
);
CREATE UNIQUE INDEX uq_situation_open_dedup ON situations (store_id, dedup_key)
    WHERE status NOT IN ('resolved', 'dismissed', 'failed');
CREATE INDEX idx_situations_store_status ON situations (store_id, status);

CREATE TABLE situation_events (
    event_id    BIGSERIAL PRIMARY KEY,
    situation_id TEXT NOT NULL REFERENCES situations (situation_id),
    event_kind  TEXT NOT NULL,
    from_status TEXT,
    to_status   TEXT,
    actor_type  TEXT NOT NULL CHECK (actor_type IN ('system', 'user', 'lumix')),
    actor_id    TEXT,
    reason_code TEXT,
    payload     JSONB NOT NULL DEFAULT '{}'::jsonb,
    logical_at  TIMESTAMPTZ NOT NULL,
    wall_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_situation_events_sit ON situation_events (situation_id, event_id);

CREATE TABLE situation_entities (
    situation_id TEXT NOT NULL REFERENCES situations (situation_id),
    entity_type  TEXT NOT NULL CHECK (entity_type IN (
        'task', 'order', 'fulfillment_order', 'shipment', 'employee', 'sku', 'zone',
        'incident', 'blocker', 'shift', 'issue_report')),
    entity_id    TEXT NOT NULL,
    store_id     VARCHAR(10) NOT NULL,
    entity_role  TEXT NOT NULL CHECK (entity_role IN ('trigger', 'affected', 'evidence')),
    PRIMARY KEY (situation_id, entity_type, entity_id)
);
CREATE INDEX idx_situation_entities_entity ON situation_entities (entity_type, entity_id);

CREATE TABLE issue_reports (
    report_id       TEXT PRIMARY KEY,
    store_id        VARCHAR(10) NOT NULL REFERENCES stores (store_id),
    reported_by     VARCHAR(20) NOT NULL REFERENCES roster_employees (employee_id),
    reporter_role   TEXT NOT NULL,
    free_text       TEXT NOT NULL CHECK (length(btrim(free_text)) > 0),
    category_hint   TEXT,
    location_hint   TEXT,
    status          TEXT NOT NULL DEFAULT 'received'
                    CHECK (status IN ('received', 'classified', 'linked', 'needs_info', 'escalated')),
    classification  JSONB,
    situation_id    TEXT REFERENCES situations (situation_id),
    idempotency_key TEXT UNIQUE,
    reported_at     TIMESTAMPTZ NOT NULL
);

CREATE TABLE information_requests (
    request_id          TEXT PRIMARY KEY,
    situation_id        TEXT NOT NULL REFERENCES situations (situation_id),
    question            TEXT NOT NULL,
    why_needed          TEXT NOT NULL,
    missing_fact        TEXT NOT NULL,
    requested_from_role TEXT,
    requested_from_user VARCHAR(20),
    answer_type         TEXT NOT NULL CHECK (answer_type IN (
        'text', 'choice', 'number', 'yes_no', 'task_ref', 'sku_ref', 'time')),
    options             JSONB,
    status              TEXT NOT NULL CHECK (status IN ('open', 'answered', 'declined', 'expired', 'cancelled')),
    answer              JSONB,
    answered_by         VARCHAR(20),
    answered_at         TIMESTAMPTZ,
    expires_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_info_requests_sit ON information_requests (situation_id, status);

CREATE TABLE proposal_actions (
    proposal_id    VARCHAR(40) NOT NULL REFERENCES decision_proposals (proposal_id),
    alternative_id TEXT NOT NULL,
    seq            INT NOT NULL,
    action_type    TEXT NOT NULL,
    params         JSONB NOT NULL,
    target_type    TEXT NOT NULL,
    target_id      TEXT NOT NULL,
    evidence_ref   JSONB NOT NULL,               -- fact | rule | sop section: mandatory
    status         TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'applied', 'failed', 'skipped', 'rolled_back')),
    applied_at     TIMESTAMPTZ,
    result         JSONB,
    PRIMARY KEY (proposal_id, alternative_id, seq)
);

CREATE TABLE monitor_results (
    monitor_id       BIGSERIAL PRIMARY KEY,
    situation_id     TEXT NOT NULL REFERENCES situations (situation_id),
    evaluated_at     TIMESTAMPTZ NOT NULL,               -- logical time
    status           TEXT NOT NULL CHECK (status IN ('on_track', 'at_risk', 'failed', 'resolved', 'unknown')),
    details          JSONB NOT NULL DEFAULT '{}'::jsonb,
    snapshot_version INT
);
CREATE INDEX idx_monitor_results_sit ON monitor_results (situation_id, evaluated_at);

ALTER TABLE outbound_commands
    ADD CONSTRAINT fk_outbound_situation FOREIGN KEY (situation_id) REFERENCES situations (situation_id);
