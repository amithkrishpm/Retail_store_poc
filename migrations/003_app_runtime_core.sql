-- ============================================================================
-- Migration 003: application runtime core (P1.W2.T02)
-- Users/sessions, logical demo clock, idempotency, append-only audit log,
-- notifications and the simulated outbound-command outbox.
-- ============================================================================

-- Generic guard used by append-only / immutable tables.
CREATE OR REPLACE FUNCTION forbid_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% on % is not allowed: table is append-only/immutable', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'raise_exception';
END;
$$ LANGUAGE plpgsql;

CREATE TABLE app_users (
    user_id         TEXT PRIMARY KEY,                       -- 'USR-EMP-04-002'
    employee_id     VARCHAR(20) NOT NULL UNIQUE,
    store_id        VARCHAR(10) NOT NULL,
    password_hash   TEXT NOT NULL,
    app_role        TEXT NOT NULL CHECK (app_role IN ('lead', 'associate')),
    is_demo_admin   BOOLEAN NOT NULL DEFAULT FALSE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    failed_logins   INT NOT NULL DEFAULT 0 CHECK (failed_logins >= 0),
    locked_until    TIMESTAMPTZ,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (employee_id, store_id) REFERENCES roster_employees (employee_id, store_id)
);

CREATE TABLE app_sessions (
    session_id      TEXT PRIMARY KEY,                       -- SHA-256 of the opaque cookie value
    user_id         TEXT NOT NULL REFERENCES app_users (user_id) ON DELETE CASCADE,
    csrf_token      TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL,
    revoked_at      TIMESTAMPTZ
);
CREATE INDEX idx_app_sessions_user ON app_sessions (user_id);

CREATE TABLE demo_clock (
    store_id         VARCHAR(10) PRIMARY KEY REFERENCES stores (store_id),
    logical_now      TIMESTAMPTZ NOT NULL,
    mode             TEXT NOT NULL CHECK (mode IN ('paused', 'running')),
    snapshot_version INT NOT NULL CHECK (snapshot_version >= 1),
    run_id           VARCHAR(40),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE idempotency_keys (
    idempotency_key TEXT PRIMARY KEY,
    actor_id        VARCHAR(20) NOT NULL,
    endpoint        TEXT NOT NULL,
    request_hash    TEXT NOT NULL,
    response_status INT,
    response_body   JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
    audit_id        BIGSERIAL PRIMARY KEY,
    actor_type      TEXT NOT NULL CHECK (actor_type IN ('user', 'system', 'lumix')),
    actor_id        TEXT,
    actor_role      TEXT,
    action          TEXT NOT NULL,
    entity_type     TEXT NOT NULL,
    entity_id       TEXT NOT NULL,
    before_hash     TEXT,
    after_hash      TEXT,
    idempotency_key TEXT,
    request_id      TEXT,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    logical_at      TIMESTAMPTZ NOT NULL,
    wall_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_entity ON audit_log (entity_type, entity_id);
CREATE INDEX idx_audit_logical ON audit_log (logical_at);
CREATE TRIGGER trg_audit_log_append_only
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION forbid_modification();

CREATE TABLE notifications (
    notification_id BIGSERIAL PRIMARY KEY,
    store_id        VARCHAR(10) NOT NULL REFERENCES stores (store_id),
    recipient_user  TEXT REFERENCES app_users (user_id),     -- NULL = every user with recipient_role
    recipient_role  TEXT CHECK (recipient_role IN ('lead', 'associate')),
    kind            TEXT NOT NULL,                           -- proposal_ready, plan_published, info_requested, blocker_raised, ...
    title           TEXT NOT NULL,
    body            TEXT NOT NULL DEFAULT '',
    entity_type     TEXT,
    entity_id       TEXT,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    logical_at      TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    read_at         TIMESTAMPTZ,
    CHECK (recipient_user IS NOT NULL OR recipient_role IS NOT NULL)
);
CREATE INDEX idx_notifications_user ON notifications (recipient_user, read_at);
CREATE INDEX idx_notifications_role ON notifications (recipient_role, created_at);

-- Simulated effects only: nothing here ever writes to an OMS/WMS-owned column.
CREATE TABLE outbound_commands (
    command_id      BIGSERIAL PRIMARY KEY,
    store_id        VARCHAR(10) NOT NULL REFERENCES stores (store_id),
    situation_id    TEXT,                                    -- FK added in 004
    command_type    TEXT NOT NULL,                           -- hold_order, release_order, escalate, notify, request_cover, ...
    target_type     TEXT NOT NULL,
    target_id       TEXT NOT NULL,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    simulated       BOOLEAN NOT NULL DEFAULT TRUE CHECK (simulated = TRUE),
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'acknowledged', 'failed')),
    attempts        INT NOT NULL DEFAULT 0,
    result          JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at    TIMESTAMPTZ
);
CREATE INDEX idx_outbound_pending ON outbound_commands (status, created_at);
