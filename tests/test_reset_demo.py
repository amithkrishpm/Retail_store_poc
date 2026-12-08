"""P1.W1.T08 / T12 - rules seeded from policies.yaml, demo reset, determinism, safety guard."""

from __future__ import annotations

import pytest

from src.policies import PolicyError, RULE_TYPE_BY_ID, load_policies
from src.reset_demo import reset_demo_database
from src.semantic_hash import semantic_hash

STORE = "Store-04"


def test_policies_load_and_cover_rule_001_to_010():
    p = load_policies()
    assert p.policy_version == "1.0.0"
    assert sorted(p.rules) == [f"RULE-{i:03d}" for i in range(1, 11)]
    assert p.rules["RULE-001"].params["min_unloading_staff"] == 2
    assert p.freshness_thresholds_minutes["wms_oracle"] == 10
    assert set(RULE_TYPE_BY_ID) == set(p.rules)


def test_unknown_rule_parameter_is_rejected(tmp_path):
    bad = tmp_path / "policies.yaml"
    bad.write_text(
        'policy_version: "1.0.0"\nfreshness_thresholds_minutes: {planner: 10}\n'
        'rules:\n  RULE-001:\n    name: x\n    hard_constraint: true\n    horizon_minutes: 30\n'
        '    min_unloading_staff: 2\n    dock_protection_minutes: 30\n    surprise_key: 1\n',
        encoding="utf-8",
    )
    with pytest.raises(PolicyError):
        load_policies(bad)


def test_reset_refuses_non_demo_databases(empty_test_db):
    with pytest.raises(RuntimeError):
        reset_demo_database(empty_test_db, "prod_store_ops")


def test_reset_builds_the_corrected_baseline(empty_test_db):
    conn = empty_test_db
    reset_demo_database(conn, "test_reset_probe")
    with conn.cursor() as cur:
        cur.execute("SELECT status, actual_arrival_date, dock_door, source_revision FROM rcv_shipment_headers "
                    "WHERE shipment_nbr = 'ASN-2026-11-27-003'")
        assert cur.fetchone() == ("in_transit", None, None, 1)
        cur.execute("SELECT status FROM task_board_tasks WHERE task_id = 'TSK-RCV-003'")
        assert cur.fetchone()[0] == "not_started"
        cur.execute("SELECT logical_now, mode, snapshot_version FROM demo_clock WHERE store_id = %s", (STORE,))
        logical_now, mode, version = cur.fetchone()
        assert (mode, version) == ("paused", 1)
        assert logical_now.isoformat().startswith("2026-11-27T14:00:00")  # 09:00-05:00 in UTC
        cur.execute("SELECT count(*) FROM task_rules")
        assert cur.fetchone()[0] == 10
        cur.execute("SELECT count(*) FROM evidence.v_source_freshness WHERE is_fresh")
        assert cur.fetchone()[0] == 5
        cur.execute("SELECT app_role, count(*) FROM app_users GROUP BY 1 ORDER BY 1")
        assert dict(cur.fetchall()) == {"associate": 8, "lead": 2}


@pytest.mark.parametrize("runtime_table", [
    "situations", "situation_events", "decision_proposals", "decision_actions", "audit_log",
    "notifications", "outbound_commands", "lumix_interactions", "rule_execution_log",
])
def test_runtime_tables_start_empty(empty_test_db, runtime_table):
    reset_demo_database(empty_test_db, "test_reset_probe")
    # seed_knowledge deliberately plants ONE past situation (SIT-HIST-001 / PRP-HIST-001 / ACT-HIST-001, Nov 16)
    # and one audit entry (Nov 27 11:15 shift publish) as history for LumiX; nothing from the live run may exist.
    seeded_history = {
        "situations": "situation_id NOT LIKE 'SIT-HIST-%'",
        "decision_proposals": "proposal_id NOT LIKE 'PRP-HIST-%'",
        "decision_actions": "action_id NOT LIKE 'ACT-HIST-%'",
        "audit_log": "NOT (entity_id = 'PUB-001' AND action = 'shift_published')",
    }
    where = seeded_history.get(runtime_table, "true")
    with empty_test_db.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {runtime_table} WHERE {where}")
        assert cur.fetchone()[0] == 0


def test_reset_is_deterministic_and_repeatable(empty_test_db):
    conn = empty_test_db
    reset_demo_database(conn, "test_reset_probe")
    first = semantic_hash(conn)
    # dirty the database, then reset again
    with conn.cursor() as cur:
        cur.execute("UPDATE task_board_tasks SET priority = 9 WHERE task_id = 'TSK-PU-001'")
        cur.execute("INSERT INTO audit_log (actor_type, action, entity_type, entity_id, logical_at) "
                    "VALUES ('system','x','y','z', now())")
    conn.commit()
    reset_demo_database(conn, "test_reset_probe")
    assert semantic_hash(conn) == first
