"""Split-rule use cases and preview (Phase 5.5–5.6)."""

import uuid
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.models import Beneficiary, SplitRule, User, Wallet
from app.services import destinations_service
from app.services.audit import audit
from app.services.split_calculation import (
    OverAllocationError,
    SplitRuleInput,
    plan_split,
)


def _validate_destination(db: Session, user: User, destination_type: str, destination_id: uuid.UUID) -> None:
    if destination_type == "wallet":
        destinations_service.get_wallet(db, user, destination_id)
    elif destination_type == "beneficiary":
        destinations_service.get_beneficiary(db, user, destination_id)
    else:
        raise ApiError(400, "VALIDATION_ERROR", "destination_type must be wallet or beneficiary.")


def _validate_shape(allocation_type: str, fixed, bps) -> None:
    if allocation_type == "fixed":
        if fixed is None or fixed <= 0 or bps is not None:
            raise ApiError(400, "VALIDATION_ERROR", "Fixed rules need fixed_amount_minor > 0 only.")
    elif allocation_type == "percentage":
        if bps is None or not 1 <= bps <= 10_000 or fixed is not None:
            raise ApiError(400, "VALIDATION_ERROR", "Percentage rules need 1..10000 basis points only.")
    else:
        raise ApiError(400, "VALIDATION_ERROR", "allocation_type must be fixed or percentage.")


def _validate_cumulative_percentage(db: Session, user: User, *, exclude_id, allocation_type, bps, is_active) -> None:
    if allocation_type != "percentage" or not is_active:
        return
    stmt = select(SplitRule.percentage_basis_points).where(
        SplitRule.user_id == user.id,
        SplitRule.is_active.is_(True),
        SplitRule.allocation_type == "percentage",
    )
    if exclude_id is not None:
        stmt = stmt.where(SplitRule.id != exclude_id)
    total = sum(db.scalars(stmt).all()) + (bps or 0)
    if total > 10_000:
        raise ApiError(400, "VALIDATION_ERROR", "Cumulative percentage rules exceed 100%.")


def create_rule(db: Session, user: User, data: dict) -> SplitRule:
    _validate_destination(db, user, data["destination_type"], data["destination_id"])
    _validate_shape(data["allocation_type"], data.get("fixed_amount_minor"), data.get("percentage_basis_points"))
    _validate_cumulative_percentage(
        db, user, exclude_id=None, allocation_type=data["allocation_type"],
        bps=data.get("percentage_basis_points"), is_active=data.get("is_active", True),
    )
    rule = SplitRule(user_id=user.id, **data)
    db.add(rule)
    db.flush()
    audit(db, "rule.created", user_id=user.id, entity_type="split_rule", entity_id=rule.id)
    db.commit()
    db.refresh(rule)
    return rule


def get_rule(db: Session, user: User, rule_id: uuid.UUID) -> SplitRule:
    rule = db.scalar(
        select(SplitRule).where(SplitRule.id == rule_id, SplitRule.user_id == user.id)
    )
    if rule is None:
        raise ApiError(404, "NOT_FOUND", "Split rule not found.")
    return rule


def update_rule(db: Session, user: User, rule_id: uuid.UUID, updates: dict) -> SplitRule:
    rule = get_rule(db, user, rule_id)
    merged = {
        "destination_type": updates.get("destination_type", rule.destination_type),
        "destination_id": updates.get("destination_id", rule.destination_id),
        "allocation_type": updates.get("allocation_type", rule.allocation_type),
        "fixed_amount_minor": updates.get("fixed_amount_minor", rule.fixed_amount_minor),
        "percentage_basis_points": updates.get("percentage_basis_points", rule.percentage_basis_points),
        "is_active": updates.get("is_active", rule.is_active),
    }
    # Switching allocation_type must clear the now-irrelevant field.
    if merged["allocation_type"] == "fixed" and "allocation_type" in updates and rule.allocation_type != "fixed":
        merged["percentage_basis_points"] = None
    if merged["allocation_type"] == "percentage" and "allocation_type" in updates and rule.allocation_type != "percentage":
        merged["fixed_amount_minor"] = None
    _validate_destination(db, user, merged["destination_type"], merged["destination_id"])
    _validate_shape(merged["allocation_type"], merged["fixed_amount_minor"], merged["percentage_basis_points"])
    _validate_cumulative_percentage(db, user, exclude_id=rule.id, **{
        "allocation_type": merged["allocation_type"],
        "bps": merged["percentage_basis_points"],
        "is_active": merged["is_active"],
    })
    for field in ("name", "destination_type", "destination_id", "allocation_type",
                  "fixed_amount_minor", "percentage_basis_points", "priority", "is_active"):
        if field in updates:
            setattr(rule, field, updates[field])
    # Apply the cleared-field consequence of a type switch.
    if merged["allocation_type"] == "fixed":
        rule.percentage_basis_points = None
    else:
        rule.fixed_amount_minor = None
    audit(
        db, "rule.updated", user_id=user.id, entity_type="split_rule", entity_id=rule.id,
        metadata={"fields": sorted(updates)},
    )
    db.commit()
    db.refresh(rule)
    return rule


def deactivate_rule(db: Session, user: User, rule_id: uuid.UUID) -> SplitRule:
    return update_rule(db, user, rule_id, {"is_active": False})


def preview_split(db: Session, user: User, *, income_amount_minor: int, currency: str) -> dict:
    rules = db.scalars(
        select(SplitRule).where(SplitRule.user_id == user.id, SplitRule.is_active.is_(True))
    ).all()
    inputs = [
        SplitRuleInput(
            rule_id=str(r.id),
            label=r.name,
            allocation_type=r.allocation_type,
            fixed_amount_minor=r.fixed_amount_minor,
            percentage_basis_points=r.percentage_basis_points,
            priority=r.priority,
            created_at=r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc),
        )
        for r in rules
    ]
    try:
        plan = plan_split(income_amount_minor=income_amount_minor, rules=inputs)
    except OverAllocationError:
        raise ApiError(422, "OVER_ALLOCATION", "Planned allocations exceed the income amount.")
    return {
        "currency": currency,
        "income_amount_minor": income_amount_minor,
        "allocations": [
            {"rule_id": a.rule_id, "label": a.label, "amount_minor": a.amount_minor}
            for a in plan.allocations
        ],
        "total_allocated_minor": plan.total_allocated_minor,
        "remaining_minor": plan.remaining_minor,
    }
