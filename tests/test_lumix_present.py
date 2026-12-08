"""LumiX answers hide internal record IDs but keep order numbers and truck ASNs."""

from backend.app.lumix.chat import _present

RULES = {"RULE-001": "Protect Unloading Crew"}


def test_hides_record_ids_keeps_orders_and_asn():
    s = "Task TSK-FLR-010 'Restock Floor Displays in Electronics' (TSK-FLR-010) covers order #10047 on ASN-2026-11-27-003."
    out = _present(s, RULES)
    assert "TSK-" not in out
    assert "#10047" in out and "ASN-2026-11-27-003" in out
    assert "  " not in out


def test_plan_and_situation_references_read_naturally():
    out = _present("Proposal PRP-0006 (revision 1) for situation 'Late truck': a recommended plan is waiting for a lead.", RULES)
    assert out.startswith("The plan: a recommended plan is waiting")
    assert _present("Situation SIT-0004 (critical): Late truck.", RULES) == "Situation (critical): Late truck."


def test_rule_ids_become_rule_names():
    assert _present("The crew stays as per RULE-001.", RULES) == 'The crew stays as per the "Protect Unloading Crew" rule.'
    assert _present("Rule RULE-001 'Protect Unloading Crew' (hard constraint): Keep two on dock.", RULES).startswith('The "Protect Unloading Crew" rule (hard constraint)')
