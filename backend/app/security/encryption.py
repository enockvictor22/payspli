"""Application-level encryption for payout destination details at rest.

The configured secret (any string, from environment) is stretched via
SHA-256 into a Fernet key, so deployments set a long random secret rather
than managing raw Fernet key material. Decrypted values are only used
in-process (masked display, provider calls) — never returned by the API.
"""

import base64
import hashlib
import json

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _fernet() -> Fernet:
    secret = get_settings().payout_encryption_key.encode()
    key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(key)


def encrypt_details(details: dict) -> str:
    raw = json.dumps(details, separators=(",", ":"), sort_keys=True).encode()
    return _fernet().encrypt(raw).decode()


def decrypt_details(encrypted: str) -> dict:
    try:
        raw = _fernet().decrypt(encrypted.encode())
    except InvalidToken as exc:
        raise ValueError("stored payout details cannot be decrypted") from exc
    return json.loads(raw)


def mask_details(details: dict) -> str:
    """Masked display value: last 4 of the account-like identifier, if any."""
    for key in ("account_number", "bank_account", "account"):
        value = str(details.get(key, ""))
        if value:
            return f"••••{value[-4:]}"
    return "••••"


def masked_destination(encrypted: str | None) -> str:
    if not encrypted:
        return ""
    try:
        return mask_details(decrypt_details(encrypted))
    except ValueError:
        return "••••"
