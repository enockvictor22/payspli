"""Deterministic split-allocation planning.

Implements the frozen v1.1 algorithm in docs/PRD.md §7A. Pure functions over
plain inputs: no database, provider, or framework imports, so the money
logic is unit-testable in isolation.
"""

from dataclasses import dataclass
from datetime import datetime


class OverAllocationError(ValueError):
    """Planned allocations exceed the income amount (HTTP 422 OVER_ALLOCATION)."""


@dataclass(frozen=True)
class SplitRuleInput:
    rule_id: str
    label: str
    allocation_type: str  # "fixed" | "percentage"
    fixed_amount_minor: int | None
    percentage_basis_points: int | None
    priority: int
    created_at: datetime


@dataclass(frozen=True)
class PlannedAllocation:
    rule_id: str
    label: str
    amount_minor: int


@dataclass(frozen=True)
class SplitPlan:
    allocations: tuple[PlannedAllocation, ...]
    total_allocated_minor: int
    remaining_minor: int


def plan_split(
    *,
    income_amount_minor: int,
    rules: list[SplitRuleInput],
) -> SplitPlan:
    """Plan allocations for one income amount, or raise OverAllocationError.

    - Order: priority ASC, created_at ASC, rule_id ASC.
    - Percentage: floor(income * basis_points / 10_000) of gross income.
    - Remainder (income - total planned) stays unallocated (>= 0 by validation).
    """
    if income_amount_minor < 0:
        raise ValueError("income_amount_minor must be >= 0")

    ordered = sorted(rules, key=lambda r: (r.priority, r.created_at, r.rule_id))

    allocations: list[PlannedAllocation] = []
    for rule in ordered:
        if rule.allocation_type == "fixed":
            if rule.fixed_amount_minor is None or rule.fixed_amount_minor <= 0:
                raise ValueError(f"fixed rule {rule.rule_id!r} needs fixed_amount_minor > 0")
            if rule.percentage_basis_points is not None:
                raise ValueError(f"fixed rule {rule.rule_id!r} must not set percentage_basis_points")
            amount = rule.fixed_amount_minor
        elif rule.allocation_type == "percentage":
            if rule.percentage_basis_points is None or not (
                1 <= rule.percentage_basis_points <= 10_000
            ):
                raise ValueError(
                    f"percentage rule {rule.rule_id!r} needs 1..10000 basis points"
                )
            if rule.fixed_amount_minor is not None:
                raise ValueError(f"percentage rule {rule.rule_id!r} must not set fixed_amount_minor")
            amount = (income_amount_minor * rule.percentage_basis_points) // 10_000
        else:
            raise ValueError(f"unknown allocation_type {rule.allocation_type!r}")

        allocations.append(
            PlannedAllocation(rule_id=rule.rule_id, label=rule.label, amount_minor=amount)
        )

    total = sum(a.amount_minor for a in allocations)
    if total > income_amount_minor:
        raise OverAllocationError(
            f"planned allocations {total} exceed income {income_amount_minor}"
        )

    return SplitPlan(
        allocations=tuple(allocations),
        total_allocated_minor=total,
        remaining_minor=income_amount_minor - total,
    )
