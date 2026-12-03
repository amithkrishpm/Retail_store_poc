"""P1.W2.T05/T06 - evidence views v2, SOP eligibility function, roles and grants."""

from __future__ import annotations

import json

import psycopg
import pytest

STORE = "Store-04"
AS_OF = "2026-11-27T13:55:00-05:00"
FORBIDDEN_COLUMNS = {"email", "phone", "customer_first_name", "customer_last_name", "customer_email",
                     "customer_phone", "password_hash", "address_line1"}


# ---------------- views v2 ----------------
def test_store_snapshot_reads_the_logical_clock(bconn):
    with bconn.cursor() as cur:
        cur.execute("INSERT INTO demo_clock (store_id, logical_now, mode, snapshot_version, run_id) "
                    "VALUES (%s, %s, 'paused', 3, 'RUN-X')", (STORE, AS_OF))
        cur.execute("SELECT logical_now, snapshot_version, run_id, clock_mode FROM evidence.v_store_snapshot "
                    "WHERE store_id = %s", (STORE,))
        logical_now, version, run_id, mode = cur.fetchone()
    from datetime import datetime
    assert logical_now == datetime.fromisoformat(AS_OF)  # same instant, whatever the display zone
    assert logical_now.utcoffset().total_seconds() == 0  # D-10: connections are pinned to UTC
    assert (version, run_id, mode) == (3, "RUN-X", "paused")


def test_source_freshness_uses_logical_clock_without_hardcoded_fallback(bconn):
    with bconn.cursor() as cur:
        cur.execute("INSERT INTO demo_clock (store_id, logical_now, mode, snapshot_version) "
                    "VALUES (%s, %s, 'paused', 1)", (STORE, AS_OF))
        cur.execute("SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name='source_heartbeats'")
        cols = [r[0] for r in cur.fetchall()]
    assert "last_observed_at" in cols
    with bconn.cursor() as cur:
        cur.execute("SELECT pg_get_viewdef('evidence.v_source_freshness'::regclass)")
        definition = cur.fetchone()[0]
    assert "2026-11-27" not in definition, "hard-coded clock fallback must be gone"
    assert "demo_clock" in definition


def test_task_workload_exposes_status_and_actuals(bconn):
    with bconn.cursor() as cur:
        cur.execute("SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='evidence' AND table_name='v_task_workload'")
        cols = {r[0] for r in cur.fetchall()}
    assert {"status", "actual_started_at", "actual_completed_at", "blocker_reason", "plan_revision"} <= cols


def test_new_evidence_views_exist(bconn):
    with bconn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.views WHERE table_schema='evidence'")
        have = {r[0] for r in cur.fetchall()}
    assert {"v_task_assignments", "v_roster_today", "v_employee_skills", "v_open_blockers",
            "v_situations", "v_proposals"} <= have


def test_evidence_views_expose_no_pii_columns(bconn):
    with bconn.cursor() as cur:
        cur.execute("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema='evidence'")
        leaked = [(t, c) for t, c in cur.fetchall() if c in FORBIDDEN_COLUMNS]
    assert leaked == []


# ---------------- SOP eligibility ----------------
def _doc(cur, vid, *, status="approved", scope="global", store=None, roles=("shift_lead", "associate"),
         eff="2026-01-01", end=None):
    cur.execute(
        """
        INSERT INTO sop_documents (version_id, sop_id, scope_type, store_id, title, process_area, document_status,
            applicable_roles, effective_date, effective_end_date, next_review_date, version_major, version_minor,
            compliance_category, author, approved_by, approved_at, source_uri, file_path, content_sha256,
            created_at, updated_at)
        VALUES (%s, %s, %s, %s, 'T', 'receiving', %s, %s, %s, %s, '2027-01-01', 1, 0, 'internal', 'a',
                'b', now(), 'u', 'f', 'h', now(), now())
        """,
        (vid, vid.split("@")[0], scope, store, status, list(roles), eff, end),
    )


def _section(cur, vid, anchor="S01", roles=("shift_lead", "associate")):
    cur.execute(
        """
        INSERT INTO sop_sections (section_id, sop_id, version_id, section_anchor, section_number, section_title,
                                  body_text, applicable_roles, keywords, order_index)
        VALUES (%s, %s, %s, %s, '1', 'Title', 'Body text', %s, ARRAY['k'], 1)
        """,
        (f"{vid}#{anchor}", vid.split("@")[0], vid, anchor, list(roles)),
    )


def _eligible(cur, store=STORE, role="associate", as_of=AS_OF):
    cur.execute("SELECT section_id FROM evidence.eligible_sop_sections(%s, %s, %s::timestamptz)", (store, role, as_of))
    return {r[0] for r in cur.fetchall()}


def test_eligibility_excludes_non_approved_documents(bconn):
    with bconn.cursor() as cur:
        for i, status in enumerate(("draft", "in_review", "archived", "superseded")):
            vid = f"X-{status}@v1.0"
            _doc(cur, vid, status=status)
            _section(cur, vid)
        _doc(cur, "X-ok@v1.0")
        _section(cur, "X-ok@v1.0")
        got = _eligible(cur)
    assert "X-ok@v1.0#S01" in got
    assert not {g for g in got if g.startswith(("X-draft", "X-in_review", "X-archived", "X-superseded"))}


def test_eligibility_respects_effective_window(bconn):
    with bconn.cursor() as cur:
        _doc(cur, "W-future@v1.0", eff="2027-01-01")
        _section(cur, "W-future@v1.0")
        _doc(cur, "W-ended@v1.0", eff="2025-01-01", end="2026-06-01")
        _section(cur, "W-ended@v1.0")
        _doc(cur, "W-live@v1.0", eff="2026-01-01", end="2027-06-01")
        _section(cur, "W-live@v1.0")
        got = _eligible(cur)
    assert "W-live@v1.0#S01" in got
    assert "W-future@v1.0#S01" not in got
    assert "W-ended@v1.0#S01" not in got


def test_eligibility_scopes_by_store(bconn):
    with bconn.cursor() as cur:
        cur.execute("INSERT INTO stores SELECT 'Store-99', store_name, timezone, address_line1, city, state, zip, "
                    "store_type, operating_open_time, operating_close_time, trading_open_time, trading_close_time, "
                    "created_at FROM stores WHERE store_id = %s", (STORE,))
        _doc(cur, "S-mine@v1.0", scope="store", store=STORE)
        _section(cur, "S-mine@v1.0")
        _doc(cur, "S-other@v1.0", scope="store", store="Store-99")
        _section(cur, "S-other@v1.0")
        _doc(cur, "S-global@v1.0")
        _section(cur, "S-global@v1.0")
        got = _eligible(cur)
    assert {"S-mine@v1.0#S01", "S-global@v1.0#S01"} <= got
    assert "S-other@v1.0#S01" not in got


def test_eligibility_respects_document_and_section_roles(bconn):
    with bconn.cursor() as cur:
        _doc(cur, "R-doc@v1.0", roles=("store_manager",))
        _section(cur, "R-doc@v1.0", roles=("store_manager",))
        _doc(cur, "R-mixed@v1.0", roles=("shift_lead", "associate"))
        _section(cur, "R-mixed@v1.0", "S01", roles=("shift_lead", "associate"))
        _section(cur, "R-mixed@v1.0", "S02", roles=("shift_lead",))     # lead-only section
        assoc = _eligible(cur, role="associate")
        lead = _eligible(cur, role="shift_lead")
        mgr = _eligible(cur, role="store_manager")
    assert "R-doc@v1.0#S01" not in assoc and "R-doc@v1.0#S01" not in lead
    assert "R-mixed@v1.0#S02" not in assoc
    assert {"R-mixed@v1.0#S01", "R-mixed@v1.0#S02"} <= lead
    assert {"R-doc@v1.0#S01", "R-mixed@v1.0#S01", "R-mixed@v1.0#S02"} <= mgr


def test_eligibility_unknown_role_gets_nothing(bconn):
    with bconn.cursor() as cur:
        assert _eligible(cur, role="intruder") == set()


# ---------------- roles and grants ----------------
def _as_role(conn, role):
    conn.rollback()
    with conn.cursor() as cur:
        cur.execute(f"SET ROLE {role}")


def test_lumix_reader_cannot_read_public_tables(bconn):
    _as_role(bconn, "lumix_reader")
    for table in ("stores", "roster_employees", "oms_orders", "app_users", "audit_log", "task_board_tasks"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with bconn.cursor() as cur:
                cur.execute(f"SELECT * FROM public.{table} LIMIT 1")
        bconn.rollback()
        _as_role(bconn, "lumix_reader")


def test_lumix_reader_can_read_evidence_and_call_eligibility(bconn):
    _as_role(bconn, "lumix_reader")
    with bconn.cursor() as cur:
        cur.execute("SELECT count(*) FROM evidence.v_task_workload")
        assert cur.fetchone()[0] > 0
        cur.execute("SELECT count(*) FROM evidence.eligible_sop_sections(%s, 'associate', %s::timestamptz)",
                    (STORE, AS_OF))
        assert cur.fetchone()[0] >= 0


def test_lumix_reader_cannot_write_or_create_anything(bconn):
    _as_role(bconn, "lumix_reader")
    statements = [
        "INSERT INTO public.audit_log (actor_type, action, entity_type, entity_id, logical_at) "
        "VALUES ('lumix','x','y','z', now())",
        "UPDATE public.task_board_tasks SET priority = 1",
        "DELETE FROM public.notifications",
        "CREATE TABLE public.evil (x int)",
        "CREATE TABLE evidence.evil (x int)",
        "TRUNCATE public.situations",
    ]
    for stmt in statements:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with bconn.cursor() as cur:
                cur.execute(stmt)
        bconn.rollback()
        _as_role(bconn, "lumix_reader")


def test_store_app_can_write_runtime_tables(bconn):
    _as_role(bconn, "store_app")
    with bconn.cursor() as cur:
        cur.execute(
            "INSERT INTO audit_log (actor_type, action, entity_type, entity_id, logical_at) "
            "VALUES ('system','t','x','1', now())")
        cur.execute("UPDATE task_board_tasks SET priority = 2 WHERE task_id = 'TSK-PU-001'")


def test_store_app_cannot_alter_immutable_or_source_owned_data(bconn):
    _as_role(bconn, "store_app")
    statements = [
        "UPDATE audit_log SET action = 'x'",
        "DELETE FROM audit_log",
        "UPDATE decision_actions SET reason_code = 'x'",
        "UPDATE sop_sections SET body_text = 'x'",
        "UPDATE oms_fulfillment_orders SET status = 'cancelled'",
        "UPDATE rcv_shipment_headers SET status = 'received'",
        "CREATE TABLE public.evil (x int)",
        "DROP TABLE public.situations",
    ]
    for stmt in statements:
        with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.RaiseException)):
            with bconn.cursor() as cur:
                cur.execute(stmt)
        bconn.rollback()
        _as_role(bconn, "store_app")


def test_store_ingest_can_write_source_tables_but_not_runtime_decisions(bconn):
    _as_role(bconn, "store_ingest")
    with bconn.cursor() as cur:
        cur.execute("UPDATE rcv_shipment_headers SET dock_door = dock_door")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with bconn.cursor() as cur:
            cur.execute("UPDATE decision_proposals SET lifecycle_status = 'approved'")
    bconn.rollback()


def test_public_has_no_default_access_to_public_schema_objects(bconn):
    with bconn.cursor() as cur:
        # grantee 0 in aclexplode() is the PUBLIC pseudo-role
        cur.execute(
            "SELECT n.nspname FROM pg_namespace n, aclexplode(n.nspacl) a "
            "WHERE n.nspname IN ('public', 'evidence') AND a.grantee = 0"
        )
        assert cur.fetchall() == []
