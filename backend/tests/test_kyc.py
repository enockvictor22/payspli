"""KYC flow tests with a fake verification provider (real adapter pending Gate 0.1)."""

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.config import get_settings
from app.database import Base, get_db
from app.integrations.verification.port import VerificationResult
from app.main import app
from app.models import KycVerification, Notification, User
from app.security.tokens import create_access_token
from app.services import kyc_service


class FakeVerificationProvider:
    name = "fake"
    country_code = "NG"
    status = "pending"

    def start_verification(self, user):
        return VerificationResult(status=self.status, provider_reference="fake-ref-1",
                                  redirect_url="https://provider.example/verify")

    def get_status(self, provider_reference):
        return VerificationResult(status=self.status, provider_reference=provider_reference)


@pytest.fixture()
def env():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app), factory
    app.dependency_overrides.clear()


def _user_headers(factory):
    with Session(factory.kw["bind"]) as db:
        user = User(full_name="Ada", email="ada@example.com", password_hash="unused")
        db.add(user)
        db.commit()
        db.refresh(user)
        uid = user.id
    return uid, {"Authorization": f"Bearer {create_access_token(uid)}"}


def test_kyc_service_start_refresh_and_notify(env):
    _, factory = env
    user_id, _ = _user_headers(factory)
    provider = FakeVerificationProvider()

    with Session(factory.kw["bind"]) as db:
        user = db.get(User, user_id)
        row, redirect = kyc_service.start_verification(db, user, provider)
        assert row.status == "pending" and redirect is not None

        provider.status = "approved"
        refreshed = kyc_service.refresh_status(db, user, provider)
        assert refreshed.status == "approved"
        assert refreshed.verified_at is not None

        notes = db.scalars(
            select(Notification).where(Notification.type == "kyc_approved")
        ).all()
        assert len(notes) == 1


def test_kyc_endpoints_without_provider(env):
    client, factory = env
    _, headers = _user_headers(factory)
    status = client.get("/api/v1/kyc/status", headers=headers)
    assert status.status_code == 200 and status.json()["status"] == "not_started"
    started = client.post("/api/v1/kyc/sessions", headers=headers)
    assert started.status_code == 502


def test_kyc_webhook_updates_status_and_dedupes(env, monkeypatch):
    monkeypatch.setattr(get_settings(), "dojah_webhook_secret", "kyc-secret")
    client, factory = env
    user_id, _ = _user_headers(factory)
    with Session(factory.kw["bind"]) as db:
        db.add(KycVerification(user_id=user_id, provider="dojah",
                               provider_reference="abc-123", status="pending"))
        db.commit()

    payload = {
        "id": "evt-1", "reference_id": "abc-123", "verification_status": "Completed",
        "status": True,
        "data": {"government_data": {"status": True}, "selfie": {"status": True}},
    }
    raw = json.dumps(payload).encode()
    signature = hmac.new(b"kyc-secret", raw, hashlib.sha256).hexdigest()
    headers = {"x-webhook-signature": signature}

    ok = client.post("/api/v1/webhooks/kyc/dojah", content=raw, headers=headers)
    assert ok.status_code == 200 and ok.json()["duplicate"] is False

    again = client.post("/api/v1/webhooks/kyc/dojah", content=raw, headers=headers)
    assert again.json()["duplicate"] is True

    with Session(factory.kw["bind"]) as db:
        row = db.scalar(select(KycVerification))
        assert row.status == "approved" and row.verified_at is not None


def test_dojah_widget_completion_requires_identity_and_liveness(env, monkeypatch):
    monkeypatch.setattr(get_settings(), "dojah_webhook_secret", "widget-secret")
    client, factory = env
    user_id, _ = _user_headers(factory)
    with Session(factory.kw["bind"]) as db:
        db.add_all([
            KycVerification(user_id=user_id, provider="dojah", provider_reference="ref-pass", status="pending"),
            KycVerification(user_id=user_id, provider="dojah", provider_reference="ref-fail", status="pending"),
        ])
        db.commit()

    def post(payload):
        raw = json.dumps(payload, separators=(",", ":")).encode()
        signature = hmac.new(b"widget-secret", raw, hashlib.sha256).hexdigest()
        return client.post("/api/v1/webhooks/kyc/dojah", content=raw,
                           headers={"x-dojah-signature": signature})

    passed = {
        "reference_id": "ref-pass", "verification_status": "Completed", "status": True,
        "data": {"government_data": {"status": True}, "selfie": {"status": True}},
    }
    assert post(passed).status_code == 200
    # Delayed non-terminal deliveries must not undo an approved session.
    assert post({"id": "evt-late", "reference_id": "ref-pass",
                 "verification_status": "Ongoing", "status": False, "data": {}}).status_code == 200

    failed_liveness = {
        "reference_id": "ref-fail", "verification_status": "Completed", "status": False,
        "data": {"government_data": {"status": True}, "selfie": {"status": False}},
    }
    assert post(failed_liveness).status_code == 200

    with Session(factory.kw["bind"]) as db:
        rows = {row.provider_reference: row for row in db.scalars(select(KycVerification)).all()}
        assert rows["ref-pass"].status == "approved"
        assert rows["ref-pass"].verified_at is not None
        assert rows["ref-fail"].status == "rejected"
        assert rows["ref-fail"].verified_at is None


def test_dojah_completed_without_required_steps_stays_in_review(env, monkeypatch):
    monkeypatch.setattr(get_settings(), "dojah_webhook_secret", "widget-secret")
    client, factory = env
    user_id, _ = _user_headers(factory)
    with Session(factory.kw["bind"]) as db:
        db.add(KycVerification(user_id=user_id, provider="dojah",
                               provider_reference="ref-incomplete", status="pending"))
        db.commit()
    payload = {"reference_id": "ref-incomplete", "verification_status": "Completed", "status": True,
               "data": {"government_data": {"status": True}}}
    raw = json.dumps(payload).encode()
    signature = hmac.new(b"widget-secret", raw, hashlib.sha256).hexdigest()
    response = client.post("/api/v1/webhooks/kyc/dojah", content=raw,
                           headers={"x-dojah-signature": signature})
    assert response.status_code == 200
    with Session(factory.kw["bind"]) as db:
        row = db.scalar(select(KycVerification).where(KycVerification.provider_reference == "ref-incomplete"))
        assert row.status == "in_review"
        assert row.verified_at is None


def test_dojah_session_returns_only_public_widget_config(env, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "dojah_app_id", "app-public-id")
    monkeypatch.setattr(settings, "dojah_public_key", "public-widget-key")
    monkeypatch.setattr(settings, "dojah_widget_id", "published-widget-id")
    monkeypatch.setattr(settings, "dojah_webhook_secret", "server-webhook-secret")
    monkeypatch.setattr(settings, "dojah_secret_key", "server-api-secret")
    client, _factory = env
    _user_id, headers = _user_headers(_factory)

    response = client.post("/api/v1/kyc/sessions", headers=headers)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "pending"
    assert data["widget"] == {
        "app_id": "app-public-id", "public_key": "public-widget-key",
        "widget_id": "published-widget-id", "type": "custom",
    }
    assert "server-webhook-secret" not in response.text
    assert "server-api-secret" not in response.text
