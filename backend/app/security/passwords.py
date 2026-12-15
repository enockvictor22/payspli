"""Password hashing with Argon2 (docs/Security.md §1)."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerificationError

_hasher = PasswordHasher()
_dummy_hash: str | None = None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHash):
        return False


def verify_dummy(password: str) -> None:
    """Burn equivalent hashing time for unknown users (timing-attack hygiene)."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash("dummy-password-for-timing-parity")
    verify_password(password, _dummy_hash)
