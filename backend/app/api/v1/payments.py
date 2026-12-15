"""HePaid bank-validation and dedicated salary-account endpoints."""

from datetime import datetime, timezone
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.database import get_db
from app.integrations.payments.factory import get_payment_provider
from app.integrations.payments.hepaid import HePaidAPIError, HePaidPaymentProvider
from app.models import HePaidVirtualAccount, IncomeSource, User
from app.security.dependencies import get_current_user
from app.security.rate_limit import limiter
from app.services.audit import audit

router = APIRouter(tags=["hepaid"])


class ResolveAccountRequest(BaseModel):
    account_number: str = Field(pattern=r"^\d{10}$")
    bank_code: str = Field(min_length=1, max_length=16)


class VirtualAccountRequest(BaseModel):
    identity_type: Literal["bvn", "nin"]
    identity_number: str = Field(pattern=r"^\d{11}$")
    consent_accepted: bool


class VirtualAccountResponse(BaseModel):
    provider: str
    status: str
    account_name: str | None
    accounts: list[dict[str, str]]
    currency: str


def _hepaid() -> HePaidPaymentProvider:
    provider = get_payment_provider()
    if not isinstance(provider, HePaidPaymentProvider):
        raise ApiError(503, "PROVIDER_ERROR", "HePaid test API is not configured.")
    return provider


def _account_response(account: HePaidVirtualAccount) -> dict:
    return {
        "provider": "hepaid",
        "status": account.status,
        "account_name": account.account_name,
        "accounts": account.accounts or [],
        "currency": account.currency,
    }


def _apply_provider_account(account: HePaidVirtualAccount, result: dict, fallback_name: str) -> None:
    provider_accounts = result.get("accounts") or []
    account.provider_account_id = str(result.get("id") or "") or None
    account.account_name = str(result.get("accountName") or fallback_name)
    account.accounts = [
        {
            "bank_code": str(item.get("bankCode") or ""),
            "bank_name": str(item.get("bankName") or ""),
            "account_number": str(item.get("accountNumber") or ""),
            "account_name": str(item.get("accountName") or result.get("accountName") or fallback_name),
        }
        for item in provider_accounts
        if isinstance(item, dict) and item.get("accountNumber")
    ]
    account.status = "active" if str(result.get("status", "")).lower() == "active" and account.accounts else "provisioning"


def _new_reference() -> str:
    return f"psva_{uuid.uuid4().hex}"


@router.get("/payments/hepaid/banks")
def list_hepaid_banks(_user: User = Depends(get_current_user)):
    try:
        return {"items": _hepaid().list_nigerian_banks()}
    except HePaidAPIError as exc:
        raise ApiError(502, "PROVIDER_ERROR", "HePaid bank directory is unavailable.") from exc


@router.post("/payments/hepaid/resolve-account")
@limiter.limit("20/minute")
def resolve_hepaid_account(
    request: Request,
    payload: ResolveAccountRequest,
    _user: User = Depends(get_current_user),
):
    try:
        return _hepaid().resolve_account(
            account_number=payload.account_number,
            bank_code=payload.bank_code,
        )
    except ValueError as exc:
        raise ApiError(422, "VALIDATION_ERROR", str(exc)) from exc
    except HePaidAPIError as exc:
        raise ApiError(422, "ACCOUNT_UNVERIFIED", "HePaid could not resolve these bank details.") from exc


@router.get("/income-sources/hepaid/virtual-account", response_model=VirtualAccountResponse)
def get_hepaid_account(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = db.scalar(
        select(HePaidVirtualAccount).where(HePaidVirtualAccount.user_id == user.id)
    )
    if account is None:
        raise ApiError(404, "NOT_FOUND", "No HePaid salary account has been requested.")
    if account.status == "provisioning" and get_settings().hepaid_secret_key:
        try:
            _apply_provider_account(account, _hepaid().get_virtual_account(account.provider_reference), user.full_name or "")
            db.commit()
        except HePaidAPIError:
            # A newly requested account may not yet be visible at the provider.
            pass
    return _account_response(account)


@router.post("/income-sources/hepaid/virtual-account", response_model=VirtualAccountResponse)
@limiter.limit("5/minute")
def create_hepaid_account(
    request: Request,
    payload: VirtualAccountRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.consent_accepted:
        raise ApiError(422, "CONSENT_REQUIRED", "Consent is required to request a dedicated salary account.")
    provider = _hepaid()
    existing = db.scalar(
        select(HePaidVirtualAccount).where(HePaidVirtualAccount.user_id == user.id)
    )
    if existing is not None and existing.status == "active":
        return _account_response(existing)

    source = None
    if existing is None:
        source = IncomeSource(
            user_id=user.id,
            provider="hepaid",
            display_name="HePaid dedicated salary account",
        )
        db.add(source)
        db.flush()
        account = HePaidVirtualAccount(
            user_id=user.id,
            income_source_id=source.id,
            provider_reference=_new_reference(),
            status="provisioning",
            accounts=[],
            identity_type=payload.identity_type.upper(),
            consent_at=datetime.now(timezone.utc),
        )
        db.add(account)
        try:
            db.flush()
            audit(
                db,
                "hepaid.virtual_account_requested",
                user_id=user.id,
                entity_type="hepaid_virtual_account",
                entity_id=account.id,
                metadata={"identity_type": payload.identity_type.upper(), "consent_recorded": True},
            )
            db.commit()
            db.refresh(account)
        except IntegrityError:
            db.rollback()
            account = db.scalar(
                select(HePaidVirtualAccount).where(HePaidVirtualAccount.user_id == user.id)
            )
            if account is None:
                raise ApiError(409, "ACCOUNT_REQUEST_CONFLICT", "A salary account request is already being processed.")
    else:
        account = existing
        if account.status == "failed":
            # A corrected request after a provider 4xx needs a fresh reference/key.
            account.provider_reference = _new_reference()
        account.status = "provisioning"
        account.accounts = []
        account.identity_type = payload.identity_type.upper()
        account.consent_at = datetime.now(timezone.utc)
        audit(
            db,
            "hepaid.virtual_account_requested",
            user_id=user.id,
            entity_type="hepaid_virtual_account",
            entity_id=account.id,
            metadata={"identity_type": payload.identity_type.upper(), "consent_recorded": True},
        )
        db.commit()

    full_name = (user.full_name or "").strip()
    if not full_name:
        account.status = "failed"
        db.commit()
        raise ApiError(422, "PROFILE_NAME_REQUIRED", "Add your name before requesting a HePaid account.")
    try:
        result = provider.create_virtual_account(
            reference=account.provider_reference,
            email=user.email,
            full_name=full_name,
            external_id=str(user.id),
            identity_type="Bvn" if payload.identity_type == "bvn" else "Nin",
            identity_number=payload.identity_number,
            idempotency_key=f"dva:{account.provider_reference}",
        )
        _apply_provider_account(account, result, full_name)
        db.commit()
        db.refresh(account)
        return _account_response(account)
    except HePaidAPIError as exc:
        account.status = "failed"
        db.commit()
        raise ApiError(
            502,
            "PROVIDER_ERROR",
            "HePaid could not provision the account. Verify the BVN/NIN and test-product setup, then try again.",
        ) from exc
