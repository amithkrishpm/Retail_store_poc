"""P1.W2.T02-T04 - migrations 003 (runtime core), 004 (situation framework), 005 (contract extensions)."""

from __future__ import annotations

import json

import psycopg
import pytest

STORE = "Store-04"

NEW_TABLES = [
    # 003
    "app_users", "app_sessions", "demo_clock", "idempotency_keys", "audit_log", "notifications", "outbound_commands",
    # 004
    "playbook_definitions", "situations", "situation_events", "situation_entities",
    "issue_reports", "information_requests", "proposal_actions", "monitor_results",
]

SITUATION_STATES = [
    "detected", "understanding", "gathering", "needs_info", "escalated", "analysing", "proposed",
    "approved", "approved_modified", "rejected", "alternative_requested", "executing", "monitoring",
    "resolved", "failed", "replanning", "dismissed",
]


def _insert_situation(cur, sid="SIT-T-1", status="detected", dedup="k1"):
    cur.execute(
        """
        INSERT INTO situations (situation_id, store_id, playbook_id, playbook_version, situation_type, category,
                                severity, status, source_kind, dedup_key, title, summary, detected_at)
        VALUES (%s, %s, 'pb', '1', 't', 'c', 'high', %s, 'system', %s, 'T', 'S', now())
        """,
        (sid, STORE, status, dedup),
    )


def test_all_new_tables_exist(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
        have = {r[0] for r in cur.fetchall()}
    assert set(NEW_TABLES) <= have


# ---------- 003 ----------
def test_audit_log_is_append_only(bconn):
    with bconn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO audit_log (actor_type, actor_id, actor_role, action, entity_type, entity_id, logical_at)
            VALUES ('user', 'EMP-04-002', 'lead', 'test', 'situation', 'S1', now()) RETURNING audit_id
            """
        )
        audit_id = cur.fetchone()[0]
    bconn.commit()
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("UPDATE audit_log SET action = 'x' WHERE audit_id = %s", (audit_id,))
    bconn.rollback()
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("DELETE FROM audit_log WHERE audit_id = %s", (audit_id,))
    bconn.rollback()


def test_app_users_role_check_and_employee_fk(bconn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with bconn.cursor() as cur:
            cur.execute(
                "INSERT INTO app_users (user_id, employee_id, store_id, password_hash, app_role) "
                "VALUES ('U1','EMP-04-002',%s,'x','boss')", (STORE,))
    bconn.rollback()
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with bconn.cursor() as cur:
            cur.execute(
                "INSERT INTO app_users (user_id, employee_id, store_id, password_hash, app_role) "
                "VALUES ('U2','EMP-99-999',%s,'x','lead')", (STORE,))
    bconn.rollback()


def test_demo_clock_mode_check(bconn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with bconn.cursor() as cur:
            cur.execute(
                "INSERT INTO demo_clock (store_id, logical_now, mode, snapshot_version) VALUES (%s, now(), 'fast', 1)",
                (STORE,))
    bconn.rollback()


def test_idempotency_key_is_unique(bconn):
    with pytest.raises(psycopg.errors.UniqueViolation):
        with bconn.cursor() as cur:
            for _ in range(2):
                cur.execute(
                    "INSERT INTO idempotency_keys (idempotency_key, actor_id, endpoint, request_hash) "
                    "VALUES ('k','EMP-04-002','/x','h')")
    bconn.rollback()


# ---------- 004 ----------
@pytest.mark.parametrize("state", SITUATION_STATES)
def test_situation_accepts_each_of_the_17_states(bconn, state):
    with bconn.cursor() as cur:
        _insert_situation(cur, status=state)


def test_situation_rejects_unknown_state(bconn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with bconn.cursor() as cur:
            _insert_situation(cur, status="teleported")
    bconn.rollback()


def test_open_dedup_key_is_unique_but_reusable_after_resolution(bconn):
    with bconn.cursor() as cur:
        _insert_situation(cur, "SIT-A", "detected", "dup")
    with pytest.raises(psycopg.errors.UniqueViolation):
        with bconn.cursor() as cur:
            _insert_situation(cur, "SIT-B", "analysing", "dup")
    bconn.rollback()
    with bconn.cursor() as cur:
        _insert_situation(cur, "SIT-A", "resolved", "dup")
        _insert_situation(cur, "SIT-B", "detected", "dup")  # allowed: first one is resolved


def test_situation_entities_composite_pk_and_enums(bconn):
    with bconn.cursor() as cur:
        _insert_situation(cur, "SIT-E")
        cur.execute(
            "INSERT INTO situation_entities VALUES ('SIT-E','shipment','ASN-1',%s,'trigger')", (STORE,))
    with pytest.raises(psycopg.errors.UniqueViolation):
        with bconn.cursor() as cur:
            cur.execute(
                "INSERT INTO situation_entities VALUES ('SIT-E','shipment','ASN-1',%s,'affected')", (STORE,))
    bconn.rollback()


def test_proposal_actions_requires_evidence_and_defaults_pending(bconn):
    with bconn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO decision_proposals (proposal_id, store_id, trigger_event_id, snapshot_version, policy_version,
                generated_at, is_feasible, baseline_metrics, alternatives, recommended_changes, assumptions,
                evidence_refs, lifecycle_status)
            VALUES ('PRP-T', %s, 'evt', 1, 'p1', now(), true, '{}', '[]', '[]', '[]', '[]', 'proposed')
            """, (STORE,))
        cur.execute(
            "INSERT INTO proposal_actions (proposal_id, alternative_id, seq, action_type, params, target_type, "
            "target_id, evidence_ref) VALUES ('PRP-T','ALT-1',1,'defer_task','{}','task','T1',%s) RETURNING status",
            (json.dumps({"kind": "rule", "id": "RULE-001"}),))
        assert cur.fetchone()[0] == "pending"
    with pytest.raises(psycopg.errors.NotNullViolation):
        with bconn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposal_actions (proposal_id, alternative_id, seq, action_type, params, target_type, "
                "target_id) VALUES ('PRP-T','ALT-1',2,'defer_task','{}','task','T1')")
    bconn.rollback()


# ---------- 005 ----------
def test_decision_actions_accepts_request_alternative(bconn):
    with bconn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO decision_proposals (proposal_id, store_id, trigger_event_id, snapshot_version, policy_version,
                generated_at, is_feasible, baseline_metrics, alternatives, recommended_changes, assumptions,
                evidence_refs, lifecycle_status)
            VALUES ('PRP-T2', %s, 'evt', 1, 'p1', now(), true, '{}', '[]', '[]', '[]', '[]', 'alternative_requested')
            """, (STORE,))
        cur.execute(
            "INSERT INTO decision_actions (action_id, proposal_id, store_id, actor_id, actor_role, action_type, "
            "expected_revision, reason_code, idempotency_key, acted_at) "
            "VALUES ('DA-1','PRP-T2',%s,'EMP-04-002','shift_lead','request_alternative',1,'WANT_OTHER','ik-1',now())",
            (STORE,))


def test_original_deadline_and_priority_are_immutable(bconn):
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("UPDATE task_board_tasks SET original_due_at = original_due_at + interval '1 hour' "
                        "WHERE task_id = 'TSK-PU-001'")
    bconn.rollback()
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("UPDATE task_board_tasks SET original_priority = 9 WHERE task_id = 'TSK-PU-001'")
    bconn.rollback()
    # current due_at and priority remain freely changeable (that is what re-planning does)
    with bconn.cursor() as cur:
        cur.execute("UPDATE task_board_tasks SET due_at = due_at + interval '10 minutes', priority = 2 "
                    "WHERE task_id = 'TSK-PU-001'")


def test_sop_sections_are_immutable(bconn):
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("UPDATE sop_sections SET body_text = 'tampered'")
    bconn.rollback()


def test_publication_only_allows_active_to_superseded(bconn):
    with bconn.cursor() as cur:
        cur.execute("SELECT publication_id FROM shift_publications LIMIT 1")
        pid = cur.fetchone()[0]
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("UPDATE shift_publications SET notes = 'edited' WHERE publication_id = %s", (pid,))
    bconn.rollback()
    with bconn.cursor() as cur:
        cur.execute("UPDATE shift_publications SET status = 'superseded' WHERE publication_id = %s", (pid,))


def test_task_dependency_cycle_is_rejected(bconn):
    with bconn.cursor() as cur:
        cur.execute("INSERT INTO task_dependencies VALUES ('TSK-PU-001','TSK-PU-002','finish_to_start')")
        cur.execute("INSERT INTO task_dependencies VALUES ('TSK-PU-002','TSK-PU-003','finish_to_start')")
    with pytest.raises(psycopg.errors.RaiseException):
        with bconn.cursor() as cur:
            cur.execute("INSERT INTO task_dependencies VALUES ('TSK-PU-003','TSK-PU-001','finish_to_start')")
    bconn.rollback()


def test_existing_baseline_rows_survive_the_migrations(bconn):
    with bconn.cursor() as cur:
        cur.execute("SELECT count(*) FROM task_board_tasks")
        assert cur.fetchone()[0] > 0
        cur.execute("SELECT count(*) FROM sop_sections")
        assert cur.fetchone()[0] > 0
