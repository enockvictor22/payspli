"""Current-user profile endpoints (docs/API-Documentation.md §2)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AuditLog,
    Beneficiary,
    IncomeEvent,
    IncomeSource,
    Notification,
    SplitExecution,
    SplitRule,
    Transaction,
    User,
    Wallet,
)
from app.schemas.auth import MeUpdate, UserPublic
from app.security.dependencies import get_current_user
from app.security.encryption import masked_destination
from app.services.audit import audit

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserPublic)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.get("/me/export")
def export_my_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Full JSON export of the caller's own records (no secrets, masked payouts)."""

    def dump(obj, fields):
        return {f: (str(getattr(obj, f)) if getattr(obj, f) is not None else None) for f in fields}

    wallets = db.scalars(select(Wallet).where(Wallet.user_id == user.id)).all()
    beneficiaries = db.scalars(
        select(Beneficiary).where(Beneficiary.user_id == user.id)
    ).all()
    sources = db.scalars(
        select(IncomeSource).where(IncomeSource.user_id == user.id)
    ).all()
    events = db.scalars(
        select(IncomeEvent).where(IncomeEvent.user_id == user.id)
    ).all()
    rules = db.scalars(select(SplitRule).where(SplitRule.user_id == user.id)).all()
    executions = db.scalars(
        select(SplitExecution).where(SplitExecution.user_id == user.id)
    ).all()
    transactions = db.scalars(
        select(Transaction).where(Transaction.user_id == user.id)
    ).all()
    notifications = db.scalars(
        select(Notification).where(Notification.user_id == user.id)
    ).all()
    audit_rows = db.scalars(select(AuditLog).where(AuditLog.user_id == user.id)).all()

    payload = {
        "user": dump(
            user,
            ["id", "full_name", "email", "email_verified_at", "country_code",
             "status", "timezone", "pay_day", "created_at"],
        ),
        "wallets": [dump(w, ["id", "name", "currency", "status", "created_at"]) for w in wallets],
        "beneficiaries": [
            {
                **dump(b, ["id", "display_name", "beneficiary_type", "provider", "status", "created_at"]),
                "masked_destination": masked_destination(b.protected_destination_reference),
            }
            for b in beneficiaries
        ],
        "income_sources": [
            dump(s, ["id", "provider", "display_name", "external_reference", "status"])
            for s in sources
        ],
        "income_events": [
            dump(e, ["id", "pay_cycle_key", "amount_minor", "currency", "status",
                     "received_at", "is_simulated"])
            for e in events
        ],
        "split_rules": [
            dump(r, ["id", "name", "destination_type", "destination_id", "allocation_type",
                     "fixed_amount_minor", "percentage_basis_points", "priority", "is_active"])
            for r in rules
        ],
        "executions": [
            dump(x, ["id", "pay_cycle_key", "status", "total_income_minor",
                     "total_allocated_minor", "remaining_minor", "currency", "created_at"])
            for x in executions
        ],
        "transactions": [
            dump(t, ["id", "type", "description", "amount_minor", "currency", "status", "created_at"])
            for t in transactions
        ],
        "notifications": [
            dump(n, ["id", "type", "title", "body", "read_at", "created_at"])
            for n in notifications
        ],
        "audit_log": [dump(a, ["id", "action", "entity_type", "entity_id", "created_at"]) for a in audit_rows],
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="paysplit-export.json"'},
    )


@router.patch("/me", response_model=UserPublic)
def update_me(
    payload: MeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(user, field, value)
    if updates:
        audit(
            db,
            "user.profile_updated",
            user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            metadata={"fields": sorted(updates)},
        )
        db.commit()
        db.refresh(user)
    return user
