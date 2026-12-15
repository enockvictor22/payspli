"""Identity use cases: registration, verification, sessions, password reset.

Implements the frozen v1.1 auth decision (docs/API-Documentation.md §2):
Argon2 passwords, 15-minute JWT access tokens, rotating refresh tokens
hashed in `sessions`, signed email-verify/reset tokens. Routes stay thin;
all domain errors raise ApiError with the documented envelope codes.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.models import Account, AuthSession, User
from app.security.passwords import hash_password, verify_dummy, verify_password
from app.security.tokens import (
    create_access_token,
    create_signed_token,
    hash_refresh_token,
    matches_token_context,
    new_refresh_token,
    verify_signed_token,
    verify_signed_token_with_context,
)
from app.services.audit import audit

EMAIL_VERIFY_PURPOSE = "email_verify"
PASSWORD_RESET_PURPOSE = "password_reset"
EMAIL_VERIFY_TTL_MINUTES = 24 * 60
PASSWORD_RESET_TTL_MINUTES = 60


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; PostgreSQL returns aware — normalize both."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User).where(func.lower(User.email) == normalize_email(email))
    )


def register_user(db: Session, *, full_name: str, email: str, password: str) -> tuple[User, str]:
    email = normalize_email(email)
    if get_user_by_email(db, email) is not None:
        raise ApiError(409, "VALIDATION_ERROR", "An account with this email already exists.")
    user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()
    # Ledger account chart (Database-Design.md §3A): available balance per user.
    db.add(
        Account(
            owner_user_id=user.id,
            account_code="user:available",
            account_type="available",
        )
    )
    audit(db, "auth.register", user_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    db.refresh(user)
    token = create_signed_token(user.id, EMAIL_VERIFY_PURPOSE, EMAIL_VERIFY_TTL_MINUTES)
    return user, token


def verify_email(db: Session, token: str) -> User:
    try:
        user_id = verify_signed_token(token, EMAIL_VERIFY_PURPOSE)
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid or expired verification token.")
    user = db.get(User, user_id)
    if user is None:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid or expired verification token.")
    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(timezone.utc)
        audit(db, "auth.email_verified", user_id=user.id, entity_type="user", entity_id=user.id)
        db.commit()
        db.refresh(user)
    return user


def resend_verification(db: Session, user: User) -> str:
    return create_signed_token(user.id, EMAIL_VERIFY_PURPOSE, EMAIL_VERIFY_TTL_MINUTES)


def authenticate(db: Session, *, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None:
        verify_dummy(password)
        raise ApiError(401, "UNAUTHORIZED", "Invalid email or password.")
    if not verify_password(password, user.password_hash):
        raise ApiError(401, "UNAUTHORIZED", "Invalid email or password.")
    if user.status != "active":
        raise ApiError(403, "FORBIDDEN", "This account is not active.")
    return user


def issue_tokens(db: Session, user: User) -> tuple[str, str, AuthSession]:
    settings = get_settings()
    raw_refresh = new_refresh_token()
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hash_refresh_token(raw_refresh),
        expires_at=datetime.now(timezone.utc)
        + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return create_access_token(user.id), raw_refresh, session


def refresh_tokens(db: Session, raw_refresh: str) -> tuple[User, str, str]:
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.refresh_token_hash == hash_refresh_token(raw_refresh)
        )
    )
    now = datetime.now(timezone.utc)
    if session is None or session.revoked_at is not None or _as_utc(session.expires_at) <= now:
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired refresh token.")
    user = db.get(User, session.user_id)
    if user is None or user.status != "active":
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired refresh token.")
    # Rotation: presented token is revoked on use (docs/Security.md §1).
    session.revoked_at = now
    db.commit()
    access, new_raw, _ = issue_tokens(db, user)
    return user, access, new_raw


def revoke_session_by_token(db: Session, raw_refresh: str) -> bool:
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.refresh_token_hash == hash_refresh_token(raw_refresh)
        )
    )
    if session is None or session.revoked_at is not None:
        return False
    session.revoked_at = datetime.now(timezone.utc)
    audit(
        db,
        "auth.logout",
        user_id=session.user_id,
        entity_type="session",
        entity_id=session.id,
    )
    db.commit()
    return True


def revoke_session(db: Session, user: User, session_id: uuid.UUID) -> None:
    session = db.get(AuthSession, session_id)
    if session is None or session.user_id != user.id:
        raise ApiError(404, "NOT_FOUND", "Session not found.")
    if session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        audit(
            db,
            "auth.session_revoked",
            user_id=user.id,
            entity_type="session",
            entity_id=session.id,
        )
        db.commit()


def revoke_all_sessions(db: Session, user: User) -> None:
    now = datetime.now(timezone.utc)
    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)
        )
    ).all()
    for session in sessions:
        session.revoked_at = now
    db.commit()


def request_password_reset(db: Session, email: str) -> str | None:
    """Reset requires a verified email; unknown/unverified yields None (no enumeration)."""
    user = get_user_by_email(db, email)
    if user is None or user.email_verified_at is None:
        return None
    # Bind the token to the current password hash so it becomes invalid on use.
    return create_signed_token(
        user.id,
        PASSWORD_RESET_PURPOSE,
        PASSWORD_RESET_TTL_MINUTES,
        context=user.password_hash,
    )


def reset_password(db: Session, token: str, new_password: str) -> User:
    try:
        user_id, token_context = verify_signed_token_with_context(
            token, PASSWORD_RESET_PURPOSE
        )
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid or expired reset token.")
    user = db.get(User, user_id)
    if user is None or user.email_verified_at is None:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid or expired reset token.")
    if not matches_token_context(token_context, user.password_hash):
        raise ApiError(400, "VALIDATION_ERROR", "Invalid or expired reset token.")
    user.password_hash = hash_password(new_password)
    audit(
        db,
        "auth.password_reset",
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
    )
    db.commit()
    db.refresh(user)
    revoke_all_sessions(db, user)
    return user
