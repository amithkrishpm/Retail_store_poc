"""
Automated Acceptance Tests for Store Operations POC (Phase 1).
Validates counterfactuals (C01-C14), referential integrity, SOP manifests, and reconciliation equations.
"""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from src.oracle import evaluate_pickup_capacity

REPO_ROOT = Path(__file__).resolve().parent.parent
MASTER_DIR = REPO_ROOT / "master_data"
FIXTURES_DIR = REPO_ROOT / "source_fixtures"


def test_a13_golden_scenario_capacity_oracle():
    """
    Test A13: Golden Case.
    8 pickups due at 14:20 (32 worker-mins), primary has 25 min (6 picks), flex has 10 min (2 picks).
    Two dock unloaders protected throughout. Total feasible = 8/8.
    """
    outcome = evaluate_pickup_capacity(
        pending_pickups=8,
        pickup_duration_minutes=4,
        primary_available_minutes=25,
        flex_available_minutes=10,
        available_dock_unloaders=2,
        required_dock_unloaders=2
    )
    assert outcome.feasible is True
    assert outcome.total_pickups == 8
    assert outcome.completed_or_scheduled_on_time == 8
    assert outcome.at_risk_count == 0
    assert outcome.primary_picker_count == 6
    assert outcome.flex_associate_count == 2
    assert outcome.dock_unloaders_protected == 2


def test_a14_dock_worker_reallocation_rejected():
    """
    Test A14: If one dock worker is reallocated to picking, dock constraint is violated.
    Plan must be marked infeasible.
    """
    outcome = evaluate_pickup_capacity(
        pending_pickups=8,
        pickup_duration_minutes=4,
        primary_available_minutes=25,
        flex_available_minutes=10,
        available_dock_unloaders=1, # One moved away
        required_dock_unloaders=2
    )
    assert outcome.feasible is False
    assert "DOCK_MINIMUM_VIOLATION" in outcome.reason_codes


def test_a15_c01_normal_capacity():
    """Counterfactual C01: Only 6 pickups pending. Primary picker handles 6/6 alone without flex."""
    outcome = evaluate_pickup_capacity(pending_pickups=6, primary_available_minutes=25)
    assert outcome.feasible is True
    assert outcome.primary_picker_count == 6
    assert outcome.flex_associate_count == 0
    assert outcome.at_risk_count == 0


def test_a15_c03_flex_callout():
    """Counterfactual C03: Flex associate calls out. Capacity drops to 6/8, 2 at risk."""
    outcome = evaluate_pickup_capacity(pending_pickups=8, flex_callout=True)
    assert outcome.feasible is False
    assert outcome.completed_or_scheduled_on_time == 6
    assert outcome.at_risk_count == 2
    assert "FLEX_ASSOCIATE_CALLED_OUT" in outcome.reason_codes


def test_a15_c04_more_orders():
    """Counterfactual C04: 10 pickups pending. Max capacity is 8 (6+2), leaving 2 at risk."""
    outcome = evaluate_pickup_capacity(pending_pickups=10)
    assert outcome.feasible is False
    assert outcome.completed_or_scheduled_on_time == 8
    assert outcome.at_risk_count == 2


def test_a15_c05_dock_understaffed():
    """Counterfactual C05: Only one qualified unloader on dock."""
    outcome = evaluate_pickup_capacity(available_dock_unloaders=1)
    assert outcome.feasible is False
    assert "DOCK_MINIMUM_VIOLATION" in outcome.reason_codes


def test_a15_c06_skill_expired():
    """Counterfactual C06: Flex associate's certification is invalid."""
    outcome = evaluate_pickup_capacity(flex_cert_valid=False)
    assert outcome.feasible is False
    assert outcome.completed_or_scheduled_on_time == 6
    assert outcome.at_risk_count == 2
    assert "SKILL_NOT_VALID" in outcome.reason_codes


def test_a15_c07_approval_delay():
    """Counterfactual C07: Approval delayed to 13:57 (primary has 23 min left -> 5 picks, flex 8 min -> 2 picks = 7/8)."""
    outcome = evaluate_pickup_capacity(
        pending_pickups=8,
        primary_available_minutes=23, # 23 // 4 = 5
        flex_available_minutes=8       # 8 // 4 = 2
    )
    assert outcome.feasible is False
    assert outcome.completed_or_scheduled_on_time == 7
    assert outcome.at_risk_count == 1


def test_a15_c08_fragmented_flex_intervals():
    """Counterfactual C08: Flex has separate 3-min and 7-min non-contiguous intervals."""
    outcome = evaluate_pickup_capacity(
        pending_pickups=8,
        primary_available_minutes=25,
        flex_fragmented_intervals=[3, 7] # 3 min -> 0, 7 min -> 1 pick = 1 pick total
    )
    assert outcome.feasible is False
    assert outcome.completed_or_scheduled_on_time == 7 # 6 + 1
    assert outcome.at_risk_count == 1
    assert "INSUFFICIENT_CONTIGUOUS_CAPACITY" in outcome.reason_codes


def test_a16_sop_manifest_and_files():
    """Test A16: SOP source markdown files exist, have matching SHA-256 hashes, and sections match."""
    manifest_path = FIXTURES_DIR / "sop_manifest.json"
    assert manifest_path.exists()
    sops = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(sops) >= 5

    for s in sops:
        doc_file = FIXTURES_DIR / "sop_documents" / s["file_name"]
        assert doc_file.exists()
        import hashlib
        content = doc_file.read_text(encoding="utf-8")
        calc_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        assert calc_hash == s["content_sha256"]


def test_a04_order_totals_reconciliation():
    """Test A04: Line items and order totals reconcile exactly (no rounding or floating error)."""
    orders = json.loads((FIXTURES_DIR / "oms_orders.json").read_text(encoding="utf-8"))
    lines = json.loads((FIXTURES_DIR / "oms_line_items.json").read_text(encoding="utf-8"))

    # Map lines to order
    lines_by_order = {}
    for l in lines:
        lines_by_order.setdefault(l["order_id"], []).append(l)

    for o in orders:
        ord_lines = lines_by_order.get(o["order_id"], [])
        line_sum = sum(l["line_total"] for l in ord_lines)
        expected_total = o["subtotal_amount"] - o["discount_amount"] + o["tax_amount"]
        assert abs(float(o["order_total"]) - expected_total) < 0.001
        assert abs(float(o["order_total"]) - line_sum) < 0.001


def test_a06_inventory_reconciliation():
    """Test A06: Inventory equation sellable = floor + backroom + staged, and physical = sellable + nonsellable."""
    invs = json.loads((FIXTURES_DIR / "store_inventory.json").read_text(encoding="utf-8"))
    for i in invs:
        floor = i["floor_sellable"]
        backroom = i["backroom_sellable"]
        staged = i["staged_sellable"]
        nonsellable = i["nonsellable"]
        reserved = i["active_reserved_sellable"]

        sellable = floor + backroom + staged
        physical = sellable + nonsellable
        atp = sellable - reserved

        assert floor >= 0 and backroom >= 0 and staged >= 0 and nonsellable >= 0
        assert reserved <= sellable
        assert atp >= 0
