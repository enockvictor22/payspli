"""Wallet and beneficiary use cases (Phase 5.1–5.2)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.models import Beneficiary, User, Wallet
from app.security.encryption import encrypt_details
from app.services import ledger_service
from app.services.audit import audit


def _not_found(what: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", f"{what} not found.")


# --- wallets ---

def create_wallet(db: Session, user: User, *, name: str, currency: str = "NGN") -> Wallet:
    wallet = Wallet(user_id=user.id, name=name, currency=currency)
    db.add(wallet)
    db.flush()
    # Chart of accounts (§3A): each wallet owns wallet:{id} from creation.
    ledger_service.ensure_wallet_account(db, wallet)
    audit(db, "wallet.created", user_id=user.id, entity_type="wallet", entity_id=wallet.id)
    db.commit()
    db.refresh(wallet)
    return wallet


def get_wallet(db: Session, user: User, wallet_id: uuid.UUID) -> Wallet:
    wallet = db.scalar(
        select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user.id)
    )
    if wallet is None:
        raise _not_found("Wallet")
    return wallet


def update_wallet(db: Session, user: User, wallet_id: uuid.UUID, updates: dict) -> Wallet:
    wallet = get_wallet(db, user, wallet_id)
    for field, value in updates.items():
        setattr(wallet, field, value)
    audit(
        db, "wallet.updated", user_id=user.id, entity_type="wallet",
        entity_id=wallet.id, metadata={"fields": sorted(updates)},
    )
    db.commit()
    db.refresh(wallet)
    return wallet


# --- beneficiaries ---

def create_beneficiary(
    db: Session, user: User, *, display_name: str, beneficiary_type: str,
    provider: str, payout_details: dict,
) -> Beneficiary:
    beneficiary = Beneficiary(
        user_id=user.id,
        display_name=display_name,
        beneficiary_type=beneficiary_type,
        provider=provider,
        protected_destination_reference=encrypt_details(payout_details),
    )
    db.add(beneficiary)
    db.flush()
    audit(
        db, "beneficiary.created", user_id=user.id,
        entity_type="beneficiary", entity_id=beneficiary.id,
    )
    db.commit()
    db.refresh(beneficiary)
    return beneficiary


def get_beneficiary(db: Session, user: User, beneficiary_id: uuid.UUID) -> Beneficiary:
    beneficiary = db.scalar(
        select(Beneficiary).where(
            Beneficiary.id == beneficiary_id, Beneficiary.user_id == user.id
        )
    )
    if beneficiary is None:
        raise _not_found("Beneficiary")
    return beneficiary


def update_beneficiary(
    db: Session, user: User, beneficiary_id: uuid.UUID, updates: dict
) -> Beneficiary:
    beneficiary = get_beneficiary(db, user, beneficiary_id)
    fields = []
    for field, value in updates.items():
        if value is None:
            continue
        fields.append(field)
        if field == "payout_details":
            beneficiary.protected_destination_reference = encrypt_details(value)
        else:
            setattr(beneficiary, field, value)
    audit(
        db, "beneficiary.updated", user_id=user.id, entity_type="beneficiary",
        entity_id=beneficiary.id, metadata={"fields": sorted(fields)},
    )
    db.commit()
    db.refresh(beneficiary)
    return beneficiary


def deactivate_beneficiary(db: Session, user: User, beneficiary_id: uuid.UUID) -> Beneficiary:
    return update_beneficiary(db, user, beneficiary_id, {"status": "inactive"})
