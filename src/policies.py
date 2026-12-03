"""Typed loader for ``config/policies.yaml`` and seeding of ``task_rules`` (P1.W1.T08).

Every rule has a strict parameter model (unknown keys are rejected) so a typo in the YAML fails
loudly instead of silently changing behaviour.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from src.db import PgConnection, REPO_ROOT

POLICIES_PATH = REPO_ROOT / "config" / "policies.yaml"

RULE_TYPE_BY_ID: dict[str, str] = {
    "RULE-001": "capacity_protection",
    "RULE-002": "deadline_enforcement",
    "RULE-003": "safety_minimum",
    "RULE-004": "break_compliance",
    "RULE-005": "skill_requirement",
    "RULE-006": "priority_escalation",
    "RULE-007": "compliance_overdue",
    "RULE-008": "lp_response",
    "RULE-009": "inventory_variance",
    "RULE-010": "overtime_warning",
}

RULE_DESCRIPTIONS: dict[str, str] = {
    "RULE-001": "Keep the minimum unloading crew on the dock for the protection window once a truck is at the dock.",
    "RULE-002": "Escalate pickup orders approaching their pickup deadline.",
    "RULE-003": "Never drop floor coverage below the configured minimum headcount.",
    "RULE-004": "Stagger breaks so consecutive breaks are separated by a minimum gap.",
    "RULE-005": "Only assign work to employees whose required certification is valid at task time.",
    "RULE-006": "Escalate blockers that stay unacknowledged beyond the configured time.",
    "RULE-007": "Flag compliance checklists still open after the daily cut-off time.",
    "RULE-008": "Respond to loss-prevention incidents at or above the trigger severity.",
    "RULE-009": "Flag inventory variance above the strict threshold.",
    "RULE-010": "Warn when an employee's remaining weekly minutes fall below the threshold.",
}

# source_system names used by source_heartbeats / source_entity_mapping
FRESHNESS_KEY_TO_SOURCE_SYSTEM = {
    "oms_shopify": "oms_shopify",
    "wms_oracle": "wms_oracle",
    "planner": "planner",
    "roster": "roster",
    "inventory": "inventory_sys",
}


class PolicyError(ValueError):
    """policies.yaml failed validation."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rule001(_Strict):
    horizon_minutes: int
    min_unloading_staff: int
    dock_protection_minutes: int


class Rule002(_Strict):
    due_within_minutes: int
    escalate_priority: int


class Rule003(_Strict):
    min_floor_staff: int


class Rule004(_Strict):
    min_gap_minutes: int


class Rule005(_Strict):
    require_valid_certification: bool


class Rule006(_Strict):
    unacknowledged_minutes: int


class Rule007(_Strict):
    cutoff_time: str


class Rule008(_Strict):
    trigger_severity: str


class Rule009(_Strict):
    strict_variance_threshold: int


class Rule010(_Strict):
    remaining_minutes_threshold: int


PARAM_MODELS: dict[str, type[BaseModel]] = {
    "RULE-001": Rule001, "RULE-002": Rule002, "RULE-003": Rule003, "RULE-004": Rule004,
    "RULE-005": Rule005, "RULE-006": Rule006, "RULE-007": Rule007, "RULE-008": Rule008,
    "RULE-009": Rule009, "RULE-010": Rule010,
}


@dataclass(frozen=True)
class RuleSpec:
    rule_id: str
    name: str
    hard_constraint: bool
    params: dict[str, Any]

    @property
    def rule_type(self) -> str:
        return RULE_TYPE_BY_ID[self.rule_id]


@dataclass(frozen=True)
class Policies:
    policy_version: str
    freshness_thresholds_minutes: dict[str, int]
    rules: dict[str, RuleSpec]
    raw: dict[str, Any]


def load_policies(path: Path | None = None) -> Policies:
    raw = yaml.safe_load((path or POLICIES_PATH).read_text(encoding="utf-8"))
    try:
        rules: dict[str, RuleSpec] = {}
        for rule_id, body in (raw.get("rules") or {}).items():
            if rule_id not in PARAM_MODELS:
                raise PolicyError(f"Unknown rule id {rule_id}")
            body = dict(body)
            name = body.pop("name")
            hard = bool(body.pop("hard_constraint"))
            params = PARAM_MODELS[rule_id](**body).model_dump()
            rules[rule_id] = RuleSpec(rule_id, name, hard, params)
    except (ValidationError, KeyError) as exc:
        raise PolicyError(f"Invalid policies.yaml: {exc}") from exc
    return Policies(
        policy_version=str(raw["policy_version"]),
        freshness_thresholds_minutes={k: int(v) for k, v in raw["freshness_thresholds_minutes"].items()},
        rules=rules,
        raw=raw,
    )


def seed_task_rules(conn: PgConnection, store_id: str, policies: Policies | None = None) -> int:
    """Insert one ``task_rules`` row per rule (idempotent). Returns the number of rules."""
    policies = policies or load_policies()
    with conn.cursor() as cur:
        for order, rule in enumerate(policies.rules.values(), start=1):
            cur.execute(
                """
                INSERT INTO task_rules (rule_id, store_id, policy_version, rule_name, rule_description, rule_type,
                                        is_hard_constraint, condition_json, action_json, effective_from,
                                        is_active, priority_order, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, '{}'::jsonb, '2026-01-01', TRUE, %s, '2026-09-28T06:00:00-05:00')
                ON CONFLICT (rule_id) DO NOTHING
                """,
                (rule.rule_id, store_id, policies.policy_version, rule.name, RULE_DESCRIPTIONS[rule.rule_id],
                 rule.rule_type, rule.hard_constraint, json.dumps(rule.params), order),
            )
    return len(policies.rules)
