"""KYC use cases: start, status, webhook normalization (Phase 4)."""

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.integrations.verification.port import VerificationProvider
from app.models import KycVerification, User
from app.services.audit import audit
from app.services.notifications_service import notify

logger = logging.getLogger(__name__)

_PROVIDER_TO_INTERNAL = {
    "pending": "pending",
    "in_review": "in_review",
    "approved": "approved",
    "success": "approved",
    "verified": "approved",
    "rejected": "rejected",
    "failed": "rejected",
    "requires_action": "requires_action",
}


def latest_verification(db: Session, user: User) -> KycVerification | None:
    return db.scalar(
        select(KycVerification)
        .where(KycVerification.user_id == user.id)
        .order_by(KycVerification.created_at.desc())
        .limit(1)
    )


def normalize_status(raw: str | None) -> str:
    return _PROVIDER_TO_INTERNAL.get((raw or "").lower(), "pending")


def start_verification(
    db: Session, user: User, provider: VerificationProvider
) -> tuple[KycVerification, str | None]:
    try:
        result = provider.start_verification(user)
    except Exception:
        logger.exception("kyc_start_failed provider=%s", provider.name)
        raise ApiError(502, "PROVIDER_ERROR", "Identity provider could not start verification.")
    now = datetime.now(timezone.utc)
    verification = KycVerification(
        user_id=user.id,
        provider=provider.name,
        provider_reference=result.provider_reference,
        status=normalize_status(result.status),
        country_code=(user.country_code or "NG").upper(),
        submitted_at=now,
    )
    db.add(verification)
    audit(
        db, "kyc.started", user_id=user.id, entity_type="kyc_verification",
        entity_id=verification.id, metadata={"provider": provider.name},
    )
    db.commit()
    db.refresh(verification)
    return verification, result.redirect_url


def refresh_status(
    db: Session, user: User, provider: VerificationProvider | None
) -> KycVerification | None:
    latest = latest_verification(db, user)
    if latest is None or provider is None or not latest.provider_reference:
        return latest
    # Dojah EasyOnboard is webhook-authoritative; polling must not overwrite a
    # verified state with the adapter's intentionally non-authoritative pending.
    if latest.provider == "dojah":
        return latest
    try:
        result = provider.get_status(latest.provider_reference)
    except Exception:
        logger.exception("kyc_status_refresh_failed provider=%s", provider.name)
        return latest
    return _apply_status(db, latest, normalize_status(result.status))


def _apply_status(
    db: Session,
    verification: KycVerification,
    new_status: str,
    *,
    commit: bool = True,
) -> KycVerification:
    if verification.status == new_status:
        return verification
    # Terminal outcomes are immutable for a session. A retry creates a new row,
    # so a delayed provider event must never undo an approval or rejection.
    if verification.status in {"approved", "rejected", "requires_action"}:
        return verification
    verification.status = new_status
    now = datetime.now(timezone.utc)
    if new_status == "approved":
        verification.verified_at = now
    audit(
        db, "kyc.status_changed", user_id=verification.user_id,
        entity_type="kyc_verification", entity_id=verification.id,
        metadata={"status": new_status},
    )
    user = db.get(User, verification.user_id)
    if user is not None and new_status in ("approved", "rejected"):
        notify(
            db, user,
            type=f"kyc_{new_status}",
            title="Verification approved" if new_status == "approved" else "Verification rejected",
            body=f"Your identity verification is now '{new_status}'.",
            email_subject="PaySplit verification update",
            email_text=f"Your PaySplit identity verification is now '{new_status}'.",
        )
    if commit:
        db.commit()
        db.refresh(verification)
    else:
        db.flush()
    return verification


def handle_webhook(
    db: Session,
    *,
    provider_name: str,
    provider_reference: str,
    raw_status: str | None,
    commit: bool = True,
) -> bool:
    """Update the verification row for a provider reference. False if unknown."""
    verification = db.scalar(
        select(KycVerification).where(
            KycVerification.provider == provider_name,
            KycVerification.provider_reference == provider_reference,
        )
    )
    if verification is None:
        return False
    _apply_status(db, verification, normalize_status(raw_status), commit=commit)
    return True
