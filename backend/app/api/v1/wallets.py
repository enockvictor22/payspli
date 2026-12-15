"""Wallet endpoints (docs/API-Documentation.md §4)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Wallet
from app.schemas.core import WalletCreate, WalletList, WalletPublic, WalletUpdate
from app.security.dependencies import get_current_user
from app.services import destinations_service
from app.services.pagination import paginate

router = APIRouter(prefix="/wallets", tags=["wallets"])


@router.get("", response_model=WalletList)
def list_wallets(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Wallet).where(Wallet.user_id == user.id).order_by(Wallet.created_at)
    rows, total = paginate(db, stmt, limit, offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=WalletPublic, status_code=201)
def create_wallet(
    payload: WalletCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return destinations_service.create_wallet(db, user, name=payload.name, currency=payload.currency)


@router.get("/{wallet_id}", response_model=WalletPublic)
def get_wallet(
    wallet_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import uuid

    try:
        parsed = uuid.UUID(wallet_id)
    except ValueError:
        from app.api.errors import ApiError

        raise ApiError(404, "NOT_FOUND", "Wallet not found.")
    return destinations_service.get_wallet(db, user, parsed)


@router.patch("/{wallet_id}", response_model=WalletPublic)
def update_wallet(
    wallet_id: str,
    payload: WalletUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import uuid

    from app.api.errors import ApiError

    try:
        parsed = uuid.UUID(wallet_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Wallet not found.")
    return destinations_service.update_wallet(
        db, user, parsed, payload.model_dump(exclude_unset=True)
    )
