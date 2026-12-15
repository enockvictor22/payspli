"""Access JWTs, opaque refresh tokens, and signed email/reset tokens.

Access: short-lived JWT (15 min default, docs/API-Documentation.md §2).
Refresh: opaque random token; only its SHA-256 hash is stored (sessions table).
Email-verification / password-reset: stateless HMAC-signed tokens (purpose-bound,
expiring) — no extra tables needed in the v1.1 schema.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid

import jwt

from app.config import get_settings


def create_access_token(user_id: uuid.UUID) -> str:
    settings = get_settings()
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": now + settings.access_token_expire_minutes * 60,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> uuid.UUID:
    settings = get_settings()
    payload = jwt.decode(
        token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
    )
    if payload.get("type") != "access":
        raise ValueError("not an access token")
    return uuid.UUID(payload["sub"])


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_signed_token(user_id: uuid.UUID, purpose: str, ttl_minutes: int) -> str:
    settings = get_settings()
    payload = {
        "sub": str(user_id),
        "purpose": purpose,
        "exp": int(time.time()) + ttl_minutes * 60,
    }
    encoded = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(
        settings.jwt_secret_key.encode(), encoded.encode(), hashlib.sha256
    ).digest()
    return f"{encoded}.{_b64encode(signature)}"


def verify_signed_token(token: str, purpose: str) -> uuid.UUID:
    settings = get_settings()
    try:
        encoded, signature = token.split(".", 1)
        expected = hmac.new(
            settings.jwt_secret_key.encode(), encoded.encode(), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected, _b64decode(signature)):
            raise ValueError("bad signature")
        payload = json.loads(_b64decode(encoded))
    except Exception as exc:  # malformed token of any shape
        raise ValueError("invalid token") from exc
    if payload.get("purpose") != purpose:
        raise ValueError("wrong token purpose")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("token expired")
    return uuid.UUID(payload["sub"])
