"""
Independent Feasibility & Scheduling Oracle for Store Operations POC (Phase 1).
Evaluates operational conflicts, capacity bounds, and counterfactuals without hardcoding scenario names.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class EvaluationOutcome:
    feasible: bool
    total_pickups: int
    completed_or_scheduled_on_time: int
    at_risk_count: int
    primary_picker_count: int
    flex_associate_count: int
    dock_unloaders_protected: int
    reason_codes: list[str]


def evaluate_pickup_capacity(
    pending_pickups: int = 8,
    pickup_duration_minutes: int = 4,
    evaluation_time_str: str = "13:55",
    pickup_deadline_str: str = "14:20",
    primary_available_minutes: int = 25,     # 13:55 to 14:20
    flex_available_minutes: int = 10,        # 13:55 to 14:05 if routine work deferred
    flex_callout: bool = False,
    flex_fragmented_intervals: list[int] | None = None, # e.g. [3, 7]
    available_dock_unloaders: int = 2,
    required_dock_unloaders: int = 2,
    flex_cert_valid: bool = True,
) -> EvaluationOutcome:
    """
    Independent capacity calculation based strictly on interval arithmetic.
    """
    reasons = []

    # 1. Check Hard Constraint: Protected Dock Unloaders
    if available_dock_unloaders < required_dock_unloaders:
        reasons.append("DOCK_MINIMUM_VIOLATION")

    # 2. Primary Picker Capacity
    # Each task is 4 contiguous minutes non-preemptible
    primary_slots = primary_available_minutes // pickup_duration_minutes # 25 // 4 = 6
    primary_allocated = min(pending_pickups, primary_slots)
    remaining_work = pending_pickups - primary_allocated

    # 3. Flex Capacity
    flex_allocated = 0
    if remaining_work > 0:
        if flex_callout:
            reasons.append("FLEX_ASSOCIATE_CALLED_OUT")
        elif not flex_cert_valid:
            reasons.append("SKILL_NOT_VALID")
        elif flex_fragmented_intervals is not None:
            # Fragmented non-contiguous intervals (e.g. 3 min, 7 min)
            # 3 min cannot fit 4 min task (0 tasks)
            # 7 min can fit one 4 min task (1 task)
            for interval in flex_fragmented_intervals:
                possible_in_interval = interval // pickup_duration_minutes
                can_take = min(remaining_work - flex_allocated, possible_in_interval)
                flex_allocated += can_take
            if flex_allocated < remaining_work:
                reasons.append("INSUFFICIENT_CONTIGUOUS_CAPACITY")
        else:
            # Contiguous window
            flex_slots = flex_available_minutes // pickup_duration_minutes # 10 // 4 = 2
            flex_allocated = min(remaining_work, flex_slots)

    total_scheduled = primary_allocated + flex_allocated
    at_risk = pending_pickups - total_scheduled

    if at_risk > 0:
        reasons.append("PICKUP_DEADLINE_RISK")

    is_feasible = (at_risk == 0) and (available_dock_unloaders >= required_dock_unloaders)

    return EvaluationOutcome(
        feasible=is_feasible,
        total_pickups=pending_pickups,
        completed_or_scheduled_on_time=total_scheduled,
        at_risk_count=at_risk,
        primary_picker_count=primary_allocated,
        flex_associate_count=flex_allocated,
        dock_unloaders_protected=available_dock_unloaders,
        reason_codes=reasons
    )
