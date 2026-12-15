"""Income source/event endpoints (docs/API-Documentation.md §5)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import IncomeSource, User
from app.schemas.core import (
    IncomeEventPublic,
    IncomeSourceCreate,
    IncomeSourceList,
    IncomeSourcePublic,
    SimulateIncomeRequest,
)
from app.security.dependencies import get_current_user
from app.services import income_service
from app.services.pagination import paginate

router = APIRouter(tags=["income"])


@router.get("/income-sources", response_model=IncomeSourceList)
def list_income_sources(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(IncomeSource)
        .where(IncomeSource.user_id == user.id)
        .order_by(IncomeSource.created_at)
    )
    rows, total = paginate(db, stmt, limit, offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


@router.post("/income-sources", response_model=IncomeSourcePublic, status_code=201)
def create_income_source(
    payload: IncomeSourceCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return income_service.create_income_source(
        db, user,
        provider=payload.provider,
        display_name=payload.display_name,
        external_reference=payload.external_reference,
    )


@router.post("/income-events/simulate", response_model=IncomeEventPublic, status_code=201)
def simulate_income(
    payload: SimulateIncomeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a clearly labeled sandbox income event (+ recognition journal)."""
    return income_service.record_income_event(
        db, user,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        income_source_id=payload.income_source_id,
        pay_cycle_key=payload.pay_cycle_key,
        is_simulated=True,
    )
