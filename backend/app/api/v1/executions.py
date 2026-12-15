"""Execution endpoints (docs/API-Documentation.md §6)."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.database import get_db
from app.integrations.payments.factory import get_payment_provider
from app.models import ExecutionAllocation, SplitExecution, User
from app.schemas.core import (
    ExecutionCreate,
    ExecutionList,
    ExecutionPublic,
)
from app.security.dependencies import get_current_user
from app.services import execution_service
from app.services.pagination import paginate

router = APIRouter(prefix="/executions", tags=["executions"])


def _public(db: Session, execution: SplitExecution) -> ExecutionPublic:
    allocations = db.scalars(
        select(ExecutionAllocation)
        .where(ExecutionAllocation.execution_id == execution.id)
        .order_by(ExecutionAllocation.created_at, ExecutionAllocation.id)
    ).all()
    return ExecutionPublic(
        id=execution.id,
        user_id=execution.user_id,
        income_event_id=execution.income_event_id,
        pay_cycle_key=execution.pay_cycle_key,
        idempotency_key=execution.idempotency_key,
        status=execution.status,
        total_income_minor=execution.total_income_minor,
        total_allocated_minor=execution.total_allocated_minor,
        remaining_minor=execution.remaining_minor,
        currency=execution.currency,
        created_at=execution.created_at,
        updated_at=execution.updated_at,
        allocations=list(allocations),
    )


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Execution not found.")


@router.post("", response_model=ExecutionPublic, status_code=201)
def create_execution(
    payload: ExecutionCreate,
    response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    execution, replayed = execution_service.execute_split(
        db,
        user,
        income_event_id=payload.income_event_id,
        idempotency_key=idempotency_key,
        expected_total_allocated_minor=payload.expected_total_allocated_minor,
        expected_remaining_minor=payload.expected_remaining_minor,
        provider=get_payment_provider(),
    )
    if replayed:
        response.status_code = 200
    return _public(db, execution)


@router.get("", response_model=ExecutionList)
def list_executions(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(SplitExecution)
        .where(SplitExecution.user_id == user.id)
        .order_by(SplitExecution.created_at.desc())
    )
    rows, total = paginate(db, stmt, limit, offset)
    return {
        "items": [_public(db, e) for e in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{execution_id}", response_model=ExecutionPublic)
def get_execution(
    execution_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    execution = db.scalar(
        select(SplitExecution).where(
            SplitExecution.id == _parse_id(execution_id),
            SplitExecution.user_id == user.id,
        )
    )
    if execution is None:
        raise ApiError(404, "NOT_FOUND", "Execution not found.")
    return _public(db, execution)


@router.post("/{execution_id}/retry", response_model=ExecutionPublic)
def retry_execution(
    execution_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    execution = execution_service.retry_failed_allocations(
        db,
        user,
        execution_id=_parse_id(execution_id),
        provider=get_payment_provider(),
        idempotency_key=idempotency_key,
    )
    return _public(db, execution)
