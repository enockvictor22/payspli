"""Auth API tests: registration, email verification, sessions, reset.

Uses an in-memory SQLite database via dependency override; outbound email is
captured by monkeypatching the route module's send_email (no network).
"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.auth as auth_routes
import app.models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.models import Account, AuditLog, User


@pytest.fixture()
def env(monkeypatch):
    # StaticPool: one shared connection, so the in-memory DB survives
    # across the TestClient's worker threads.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    sent: list[dict] = []

    def capture_send_email(to: str, subject: str, text: str) -> bool:
        sent.append({"to": to, "subject": subject, "text": text})
        return True

    monkeypatch.setattr(auth_routes, "send_email", capture_send_email)
    yield TestClient(app), sent, factory
    app.dependency_overrides.clear()


def _token_from(email: dict) -> str:
    match = re.search(r"token=([A-Za-z0-9_\-\.]+)", email["text"])
    assert match, email["text"]
    return match.group(1)


def _register(client, email="ada@example.com", password="correct-horse-1"):
    return client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ada Lovelace", "email": email, "password": password},
    )


def test_register_creates_user_account_and_verification_email(env):
    client, sent, factory = env
    response = _register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ada@example.com"
    assert body["email_verified_at"] is None
    assert "password" not in body

    with Session(factory.kw["bind"]) as db:
        user = db.scalar(select(User))
        assert user is not None
        account = db.scalar(select(Account).where(Account.owner_user_id == user.id))
        assert account is not None and account.account_code == "user:available"
        assert user.password_hash.startswith("$argon2")

    assert len(sent) == 1 and sent[0]["to"] == "ada@example.com"
    token = _token_from(sent[0])

    verified = client.post("/api/v1/auth/email/verify", json={"token": token})
    assert verified.status_code == 200
    assert verified.json()["email_verified_at"] is not None

    # Reusing the same token is harmless (idempotent state).
    again = client.post("/api/v1/auth/email/verify", json={"token": token})
    assert again.status_code == 200


def test_register_duplicate_email_conflict(env):
    client, _, _ = env
    assert _register(client).status_code == 201
    duplicate = _register(client, email="ADA@example.com")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_refresh_rotation_and_logout(env):
    client, sent, _ = env
    _register(client)
    client.post("/api/v1/auth/email/verify", json={"token": _token_from(sent[0])})

    wrong = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "nope-nope-1"}
    )
    assert wrong.status_code == 401

    login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "correct-horse-1"}
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    assert login.json()["expires_in"] == 15 * 60
    first_refresh = client.cookies.get("refresh_token")
    assert first_refresh

    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200 and me.json()["email"] == "ada@example.com"

    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    second_refresh = client.cookies.get("refresh_token")
    assert second_refresh and second_refresh != first_refresh

    # Rotated-away token must no longer work.
    stale_client = TestClient(app)
    stale_client.cookies.set("refresh_token", first_refresh)
    assert stale_client.post("/api/v1/auth/refresh").status_code == 401

    logout_response = client.post("/api/v1/auth/logout")
    assert logout_response.status_code == 204
    set_cookie = logout_response.headers.get("set-cookie", "")
    assert "refresh_token=" in set_cookie and "Max-Age=0" in set_cookie
    assert not client.cookies.get("refresh_token")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_session_listing_and_revocation_isolation(env):
    client, sent, _ = env
    _register(client)
    token = _token_from(sent[0])
    client.post("/api/v1/auth/email/verify", json={"token": token})
    login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "correct-horse-1"}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions.status_code == 200
    assert len(sessions.json()) == 1
    assert sessions.json()[0]["is_current"] is True
    session_id = sessions.json()[0]["id"]

    assert client.delete(
        f"/api/v1/auth/sessions/{uuid.uuid4()}", headers=headers
    ).status_code == 404
    assert client.delete(
        f"/api/v1/auth/sessions/{session_id}", headers=headers
    ).status_code == 204
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_password_reset_requires_verified_email_and_revokes_sessions(env):
    client, sent, _ = env
    _register(client)

    # Unverified: forgot-password sends nothing (no enumeration, no reset).
    forgot = client.post(
        "/api/v1/auth/password/forgot", json={"email": "ada@example.com"}
    )
    assert forgot.status_code == 202
    assert len(sent) == 1  # only the original verification email

    client.post("/api/v1/auth/email/verify", json={"token": _token_from(sent[0])})
    login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "correct-horse-1"}
    )
    assert login.status_code == 200

    client.post("/api/v1/auth/password/forgot", json={"email": "ada@example.com"})
    assert len(sent) == 2
    reset_token = _token_from(sent[1])

    reset = client.post(
        "/api/v1/auth/password/reset",
        json={"token": reset_token, "new_password": "new-secret-123"},
    )
    assert reset.status_code == 204

    # Password-reset tokens are single-use: replaying the same token fails.
    replay_reset = client.post(
        "/api/v1/auth/password/reset",
        json={"token": reset_token, "new_password": "attacker-password-1"},
    )
    assert replay_reset.status_code == 400

    # Old refresh session revoked; old password dead; new password works.
    assert client.post("/api/v1/auth/refresh").status_code == 401
    old_login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "correct-horse-1"}
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "new-secret-123"}
    )
    assert new_login.status_code == 200


def test_profile_patch_and_audit_trail(env):
    client, sent, factory = env
    _register(client)
    client.post("/api/v1/auth/email/verify", json={"token": _token_from(sent[0])})
    login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "correct-horse-1"}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    patched = client.patch(
        "/api/v1/users/me", headers=headers, json={"timezone": "Europe/London", "pay_day": 25}
    )
    assert patched.status_code == 200
    assert patched.json()["timezone"] == "Europe/London"
    assert patched.json()["pay_day"] == 25

    with Session(factory.kw["bind"]) as db:
        actions = [row.action for row in db.scalars(select(AuditLog)).all()]
    assert "auth.register" in actions
    assert "auth.login" in actions
    assert "user.profile_updated" in actions


def test_unauthenticated_me_is_401_with_error_envelope(env):
    client, _, _ = env
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert body["error"]["request_id"].startswith("req_")


def test_profile_patch_rejects_invalid_timezone(env):
    client, sent, _ = env
    _register(client)
    client.post("/api/v1/auth/email/verify", json={"token": _token_from(sent[0])})
    login = client.post(
        "/api/v1/auth/login", json={"email": "ada@example.com", "password": "correct-horse-1"}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    bad = client.patch(
        "/api/v1/users/me", headers=headers, json={"timezone": "Not/A_Real_Zone"}
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"


def test_production_secret_validation():
    from app.config import Settings

    weak_jwt = Settings(
        environment="production",
        jwt_secret_key="change-me-to-a-long-random-secret",
        payout_encryption_key="x" * 40,
    )
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        weak_jwt.validate_production_secrets()

    weak_enc = Settings(
        environment="production",
        jwt_secret_key="y" * 40,
        payout_encryption_key="short",
    )
    with pytest.raises(RuntimeError, match="PAYOUT_ENCRYPTION_KEY"):
        weak_enc.validate_production_secrets()

    strong = Settings(
        environment="production",
        jwt_secret_key="a" * 40,
        payout_encryption_key="b" * 40,
    )
    strong.validate_production_secrets()
