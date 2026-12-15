"""Split-rule endpoints incl. preview (docs/API-Documentation.md §5)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.database import get_db
from app.models import SplitRule, User
from app.schemas.core import (
    PreviewRequest,
    PreviewResponse,
    SplitRuleCreate,
    SplitRuleList,
    SplitRulePublic,
    SplitRuleUpdate,
)
from app.security.dependencies import get_current_user
from app.services import split_rule_service
from app.services.pagination import paginate

router = APIRouter(prefix="/split-rules", tags=["split-rules"])


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Split rule not found.")


@router.get("", response_model=SplitRuleList)
def list_rules(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(SplitRule)
        .where(SplitRule.user_id == user.id)
        .order_by(SplitRule.priority, SplitRule.created_at, SplitRule.id)
    )
    rows, total = paginate(db, stmt, limit, offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


@router.post("/preview", response_model=PreviewResponse)
def preview_rules(
    payload: PreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stateless: applies the frozen algorithm to active rules; creates no records."""
    return split_rule_service.preview_split(
        db, user,
        income_amount_minor=payload.income_amount_minor,
        currency=payload.currency,
    )


@router.post("", response_model=SplitRulePublic, status_code=201)
def create_rule(
    payload: SplitRuleCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return split_rule_service.create_rule(db, user, payload.model_dump())


@router.get("/{rule_id}", response_model=SplitRulePublic)
def get_rule(
    rule_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return split_rule_service.get_rule(db, user, _parse_id(rule_id))


@router.patch("/{rule_id}", response_model=SplitRulePublic)
def update_rule(
    rule_id: str,
    payload: SplitRuleUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return split_rule_service.update_rule(
        db, user, _parse_id(rule_id), payload.model_dump(exclude_unset=True)
    )


@router.delete("/{rule_id}", response_model=SplitRulePublic)
def delete_rule(
    rule_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deactivation is soft and reversible via PATCH is_active=true."""
    return split_rule_service.deactivate_rule(db, user, _parse_id(rule_id))
