"""Tests for the frozen allocation algorithm (docs/PRD.md §7A)."""

from datetime import datetime, timezone

import pytest

from app.services.split_calculation import (
    OverAllocationError,
    SplitRuleInput,
    plan_split,
)


def _rule(rule_id, label, allocation_type, *, fixed=None, bps=None, priority=0, day=1):
    return SplitRuleInput(
        rule_id=rule_id,
        label=label,
        allocation_type=allocation_type,
        fixed_amount_minor=fixed,
        percentage_basis_points=bps,
        priority=priority,
        created_at=datetime(2026, 1, day, tzinfo=timezone.utc),
    )


def test_prd_illustrative_example():
    rules = [
        _rule("r1", "Tithe", "percentage", bps=1000, priority=1),
        _rule("r2", "Mother", "fixed", fixed=10_000_000, priority=2),
        _rule("r3", "Brother", "fixed", fixed=5_000_000, priority=3),
        _rule("r4", "Savings", "fixed", fixed=20_000_000, priority=4),
    ]
    plan = plan_split(income_amount_minor=60_000_000, rules=rules)
    assert [a.amount_minor for a in plan.allocations] == [
        6_000_000,
        10_000_000,
        5_000_000,
        20_000_000,
    ]
    assert plan.total_allocated_minor == 41_000_000
    assert plan.remaining_minor == 19_000_000


def test_percentage_of_gross_rounded_down_remainder_absorbs_fraction():
    rules = [_rule("r1", "Third", "percentage", bps=3333)]
    plan = plan_split(income_amount_minor=10_001, rules=rules)
    assert plan.allocations[0].amount_minor == 3333  # floor(10001 * 3333 / 10000)
    assert plan.remaining_minor == 10_001 - 3333


def test_priority_then_created_at_then_id_ordering():
    rules = [
        _rule("b", "B", "fixed", fixed=1, priority=1, day=2),
        _rule("a", "A", "fixed", fixed=1, priority=1, day=1),
        _rule("c", "C", "fixed", fixed=1, priority=0, day=3),
    ]
    plan = plan_split(income_amount_minor=100, rules=rules)
    assert [a.rule_id for a in plan.allocations] == ["c", "a", "b"]


def test_over_allocation_rejected():
    rules = [
        _rule("r1", "A", "percentage", bps=6000),
        _rule("r2", "B", "percentage", bps=6000),
    ]
    with pytest.raises(OverAllocationError):
        plan_split(income_amount_minor=100_000, rules=rules)


def test_invalid_rule_shapes_rejected():
    with pytest.raises(ValueError):
        plan_split(income_amount_minor=100, rules=[_rule("r", "X", "fixed")])
    with pytest.raises(ValueError):
        plan_split(
            income_amount_minor=100,
            rules=[_rule("r", "X", "percentage", bps=10_001)],
        )
