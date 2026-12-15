"""OTP login: hashed, expiring, attempt-capped one-time passcodes (Phase 3.2)."""

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.models import OtpChallenge, User
from app.services.audit import audit
from app.services.auth_service import get_user_by_email, issue_tokens

OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5


def _hash_code(challenge_id: uuid.UUID, code: str) -> str:
    return hashlib.sha256(f"{challenge_id}:{code}".encode()).hexdigest()


def request_otp(db: Session, email: str) -> tuple[User, str] | None:
    """None for unknown emails (no enumeration); code returned for the mailer only."""
    user = get_user_by_email(db, email)
    if user is None or user.status != "active":
        return None
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = OtpChallenge(
        user_id=user.id,
        code_hash="",  # filled below once the id exists (salt = challenge id)
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=OTP_TTL_MINUTES),
    )
    db.add(challenge)
    db.flush()
    challenge.code_hash = _hash_code(challenge.id, code)
    db.commit()
    return user, code


def verify_otp(db: Session, email: str, code: str) -> tuple[str, str]:
    """Returns (access_token, raw_refresh_token) on success."""
    user = get_user_by_email(db, email)
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired code.")
    challenge = db.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.user_id == user.id,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .limit(1)
    )
    now = datetime.now(timezone.utc)
    if challenge is None:
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired code.")
    expires = challenge.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now or challenge.attempts >= OTP_MAX_ATTEMPTS:
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired code.")
    if not hmac.compare_digest(_hash_code(challenge.id, code), challenge.code_hash):
        challenge.attempts += 1
        db.commit()
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired code.")
    challenge.consumed_at = now
    audit(db, "auth.otp_login", user_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    access, raw_refresh, _session = issue_tokens(db, user)
    return access, raw_refresh
