"""Beneficiary endpoints (docs/API-Documentation.md §4)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.database import get_db
from app.models import Beneficiary, User
from app.schemas.core import BeneficiaryCreate, BeneficiaryList, BeneficiaryPublic, BeneficiaryUpdate
from app.security.dependencies import get_current_user
from app.security.encryption import masked_destination
from app.services import destinations_service
from app.services.pagination import paginate

router = APIRouter(prefix="/beneficiaries", tags=["beneficiaries"])


def _public(beneficiary: Beneficiary) -> BeneficiaryPublic:
    return BeneficiaryPublic(
        id=beneficiary.id,
        user_id=beneficiary.user_id,
        display_name=beneficiary.display_name,
        beneficiary_type=beneficiary.beneficiary_type,
        provider=beneficiary.provider,
        masked_destination=masked_destination(beneficiary.protected_destination_reference),
        status=beneficiary.status,
        created_at=beneficiary.created_at,
        updated_at=beneficiary.updated_at,
    )


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Beneficiary not found.")


@router.get("", response_model=BeneficiaryList)
def list_beneficiaries(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Beneficiary)
        .where(Beneficiary.user_id == user.id)
        .order_by(Beneficiary.created_at)
    )
    rows, total = paginate(db, stmt, limit, offset)
    return {"items": [_public(b) for b in rows], "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=BeneficiaryPublic, status_code=201)
def create_beneficiary(
    payload: BeneficiaryCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    beneficiary = destinations_service.create_beneficiary(
        db, user,
        display_name=payload.display_name,
        beneficiary_type=payload.beneficiary_type,
        provider=payload.provider,
        payout_details=payload.payout_details,
    )
    return _public(beneficiary)


@router.get("/{beneficiary_id}", response_model=BeneficiaryPublic)
def get_beneficiary(
    beneficiary_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _public(destinations_service.get_beneficiary(db, user, _parse_id(beneficiary_id)))


@router.patch("/{beneficiary_id}", response_model=BeneficiaryPublic)
def update_beneficiary(
    beneficiary_id: str,
    payload: BeneficiaryUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    beneficiary = destinations_service.update_beneficiary(
        db, user, _parse_id(beneficiary_id), payload.model_dump(exclude_unset=True)
    )
    return _public(beneficiary)


@router.delete("/{beneficiary_id}", response_model=BeneficiaryPublic)
def delete_beneficiary(
    beneficiary_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deactivation is soft and reversible via PATCH status=active."""
    beneficiary = destinations_service.deactivate_beneficiary(
        db, user, _parse_id(beneficiary_id)
    )
    return _public(beneficiary)
