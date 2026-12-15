"""Phase 7.6/8 + OTP tests: scheduler, dashboard, history, webhooks, reconcile."""

import hashlib
import hmac
import re
import time
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.auth as auth_routes
import app.api.v1.payments as payments_routes
import app.models  # noqa: F401
from app.config import get_settings
from app.database import Base, get_db
from app.integrations.payments.hepaid import HePaidPaymentProvider
from app.integrations.payments.port import PaymentTransferResult
from app.main import app
from app.models import (
    ExecutionAllocation,
    IncomeEvent,
    IncomeSource,
    KycVerification,
    HePaidVirtualAccount,
    Notification,
    PaymentAttempt,
    SplitExecution,
    User,
)
from app.security.tokens import create_access_token
from app.services import execution_service, reconciliation_service, scheduler_service


class FakeProvider:
    name = "fake"

    def __init__(self, outcomes=None):
        self.outcomes = list(outcomes or [])
        self.calls = []
        self.statuses = {}

    def create_transfer(self, *, idempotency_key, amount_minor, currency, destination):
        self.calls.append({"key": idempotency_key, "amount": amount_minor})
        outcome = self.outcomes.pop(0) if self.outcomes else "success"
        result = PaymentTransferResult(
            status=outcome,
            provider_reference=f"ref-{len(self.calls)}",
            failure_code=None if outcome == "success" else "FAKE_DECLINED",
        )
        self.statuses[result.provider_reference] = result
        return result

    def get_transaction_status(self, provider_reference):
        return self.statuses[provider_reference]


@pytest.fixture()
def env(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    sent = []

    def capture(to, subject, text):
        sent.append({"to": to, "subject": subject, "text": text})
        return True

    monkeypatch.setattr(auth_routes, "send_email", capture)
    yield TestClient(app), factory, sent
    app.dependency_overrides.clear()


def _user(factory, email="ada@example.com", **kw) -> User:
    with Session(factory.kw["bind"]) as db:
        user = User(full_name="Ada", email=email, password_hash="unused", **kw)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def _headers(factory, **kw):
    user = _user(factory, **kw)
    return user, {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _wallet_setup(client, factory, save=20_000_000):
    user, headers = _headers(factory)
    wallet = client.post("/api/v1/wallets", headers=headers, json={"name": "Savings"}).json()
    client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Savings", "destination_type": "wallet", "destination_id": wallet["id"],
            "allocation_type": "fixed", "fixed_amount_minor": save,
        },
    )
    event = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 60_000_000, "pay_cycle_key": "2026-01"},
    ).json()
    return user, headers, wallet, event


def test_scheduler_tick_executes_once_and_notifies_missing(env):
    client, factory, _ = env
    user, _, _, _ = _wallet_setup(client, factory)
    missing_user = _user(factory, email="missing@example.com")

    with Session(factory.kw["bind"]) as db:
        # Point the first user's event at the scheduler's current cycle.
        from app.models import IncomeEvent
        from app.services import income_service

        event = db.scalar(select(IncomeEvent))
        db_user = db.get(User, user.id)
        event.pay_cycle_key = income_service.derive_pay_cycle_key(db_user)
        db.commit()

        summary = scheduler_service.run_tick(db)
        assert str(user.id) in summary["executed"]
        assert str(missing_user.id) in summary["skipped_missing"]

        again = scheduler_service.run_tick(db)
        assert again["executed"] == []  # duplicate cycle prevented
        notes = db.scalars(
            select(Notification).where(
                Notification.user_id == missing_user.id,
                Notification.type == "income_missing",
            )
        ).all()
        assert len(notes) == 1  # notified once per cycle


def test_internal_tick_requires_secret(env, monkeypatch):
    client, _, _ = env
    monkeypatch.setattr(get_settings(), "scheduler_tick_secret", "tick-secret")
    assert client.post("/api/v1/internal/scheduler/tick").status_code == 403
    ok = client.post(
        "/api/v1/internal/scheduler/tick", headers={"X-Scheduler-Secret": "tick-secret"}
    )
    assert ok.status_code == 200 and "executed" in ok.json()


def test_dashboard_transactions_receipt_and_statement(env):
    client, factory, _ = env
    _, headers, wallet, event = _wallet_setup(client, factory)
    executed = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "ops-1"},
        json={"income_event_id": event["id"]},
    )
    assert executed.status_code == 201, executed.text

    dash = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    body = dash.json()
    assert body["available_balance_minor"] == 40_000_000
    assert body["pending_outgoing_minor"] == 0
    assert body["wallets"][0]["balance_minor"] == 20_000_000
    assert body["kyc_status"] == "not_started"
    assert len(body["recent_transactions"]) == 1

    txns = client.get("/api/v1/transactions?status=success", headers=headers)
    assert txns.json()["total"] == 1
    txn_id = txns.json()["items"][0]["id"]

    receipt = client.get(f"/api/v1/transactions/{txn_id}/receipt", headers=headers)
    assert receipt.status_code == 200 and "20000000" in receipt.text
    pdf = client.get(f"/api/v1/transactions/{txn_id}/receipt?format=pdf", headers=headers)
    assert pdf.content.startswith(b"%PDF")

    statement = client.get("/api/v1/statements?format=csv", headers=headers)
    assert statement.status_code == 200 and "Savings" in statement.text


def test_notifications_listing_and_mark_read(env):
    client, factory, _ = env
    _, headers, _, event = _wallet_setup(client, factory)
    client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "ops-notif"},
        json={"income_event_id": event["id"]},
    )
    listing = client.get("/api/v1/notifications", headers=headers)
    assert listing.json()["total"] >= 1
    note = listing.json()["items"][0]
    patched = client.patch(f"/api/v1/notifications/{note['id']}", headers=headers)
    assert patched.status_code == 200 and patched.json()["read_at"] is not None


def test_data_export_contains_records_without_secrets(env):
    client, factory, _ = env
    _, headers, _, _ = _wallet_setup(client, factory)
    exported = client.get("/api/v1/users/me/export", headers=headers)
    assert exported.status_code == 200
    payload = exported.json()
    assert payload["user"]["email"] == "ada@example.com"
    assert "password_hash" not in str(payload)
    assert len(payload["wallets"]) == 1 and len(payload["split_rules"]) == 1


def test_otp_request_and_verify(env):
    client, _, sent = env
    registered = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ada", "email": "ada@example.com", "password": "correct-horse-1"},
    )
    assert registered.status_code == 201

    requested = client.post("/api/v1/auth/otp/request", json={"email": "ada@example.com"})
    assert requested.status_code == 202
    otp_mail = sent[-1]
    code = re.search(r"code is (\d{6})", otp_mail["text"]).group(1)

    wrong = client.post(
        "/api/v1/auth/otp/verify", json={"email": "ada@example.com", "code": "000000"}
    )
    assert wrong.status_code == 401

    ok = client.post(
        "/api/v1/auth/otp/verify", json={"email": "ada@example.com", "code": code}
    )
    assert ok.status_code == 200 and ok.json()["access_token"]
    assert client.cookies.get("refresh_token")

    reused = client.post(
        "/api/v1/auth/otp/verify", json={"email": "ada@example.com", "code": code}
    )
    assert reused.status_code == 401


def _beneficiary_pending(env, *, provider_name: str = "hepaid"):
    client, factory, _ = env
    user, headers = _headers(factory)
    beneficiary = client.post(
        "/api/v1/beneficiaries",
        headers=headers,
        json={
            "display_name": "Mother", "beneficiary_type": "person", "provider": provider_name,
            "payout_details": {"account_number": "0123456789"},
        },
    ).json()
    client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Mother", "destination_type": "beneficiary",
            "destination_id": beneficiary["id"], "allocation_type": "fixed",
            "fixed_amount_minor": 10_000_000,
        },
    )
    event = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 60_000_000, "pay_cycle_key": "2026-01"},
    ).json()
    with Session(factory.kw["bind"]) as db:
        db.add(KycVerification(user_id=user.id, provider="fake", status="approved",
                               provider_reference="kyc-1"))
        db.commit()
        db_user = db.get(User, user.id)
        provider = FakeProvider(outcomes=["pending"])
        provider.name = provider_name
        execution, _ = execution_service.execute_split(
            db, db_user, income_event_id=uuid.UUID(event["id"]),
            idempotency_key="wh-1", provider=provider,
        )
        assert execution.status == "pending"
    return client, factory, user, provider


def _sign_hepaid(secret: str, raw: bytes, timestamp: int) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + raw, hashlib.sha256).hexdigest()


def _hepaid_headers(secret: str, raw: bytes) -> dict[str, str]:
    timestamp = int(time.time())
    return {"HePaid-Signature": f"t={timestamp},v1={_sign_hepaid(secret, raw, timestamp)}"}


def test_hepaid_transfer_webhook_settles_and_dedupes(env, monkeypatch):
    import json as _json

    monkeypatch.setattr(get_settings(), "hepaid_webhook_secret", "whsec_test")
    client, factory, user, provider = _beneficiary_pending(env)
    payload = {
        "id": "evt-transfer-1",
        "type": "transfer.succeeded",
        "data": {"reference": "ref-1", "status": "Succeeded"},
    }
    raw = _json.dumps(payload).encode()
    headers = _hepaid_headers("whsec_test", raw)
    bad = client.post("/api/v1/webhooks/payments/hepaid", content=raw,
                      headers={"HePaid-Signature": "t=1,v1=bad"})
    assert bad.status_code == 403
    ok = client.post("/api/v1/webhooks/payments/hepaid", content=raw, headers=headers)
    assert ok.status_code == 200 and ok.json()["duplicate"] is False
    again = client.post("/api/v1/webhooks/payments/hepaid", content=raw, headers=headers)
    assert again.json()["duplicate"] is True
    with Session(factory.kw["bind"]) as db:
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "success"
        execution = db.get(SplitExecution, allocation.execution_id)
        assert execution.status == "success"


def test_hepaid_virtual_account_provisioning_requires_consent_and_does_not_store_identity(env, monkeypatch):
    client, factory, _ = env
    monkeypatch.setattr(get_settings(), "hepaid_secret_key", "hp_test_sk_placeholder")
    provider = HePaidPaymentProvider("hp_test_sk_placeholder")
    monkeypatch.setattr(provider, "create_virtual_account", lambda **kwargs: {
        "id": "hepaid-va-1",
        "reference": kwargs["reference"],
        "status": "Active",
        "currency": "NGN",
        "accountName": "Ada Lovelace",
        "accounts": [{
            "bankCode": "035",
            "bankName": "Wema Bank",
            "accountNumber": "0123456789",
            "accountName": "Ada Lovelace",
        }],
    })
    monkeypatch.setattr(payments_routes, "get_payment_provider", lambda: provider)
    user, headers = _headers(factory, email="dva@example.com")
    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        db_user.full_name = "Ada Lovelace"
        db.commit()

    response = client.post(
        "/api/v1/income-sources/hepaid/virtual-account",
        headers=headers,
        json={"identity_type": "bvn", "identity_number": "12345678901", "consent_accepted": True},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "active"
    assert response.json()["accounts"][0]["account_number"] == "0123456789"
    with Session(factory.kw["bind"]) as db:
        account = db.scalar(select(HePaidVirtualAccount).where(
            HePaidVirtualAccount.user_id == user.id
        ))
        assert account.provider_account_id == "hepaid-va-1"
        assert account.identity_type == "BVN"
        assert "12345678901" not in str(account.accounts)
    fetched = client.get(
        "/api/v1/income-sources/hepaid/virtual-account", headers=headers
    )
    assert fetched.status_code == 200 and fetched.json()["accounts"][0]["account_number"] == "0123456789"


def test_hepaid_virtual_account_credit_books_income_once(env, monkeypatch):
    import json as _json

    client, factory, _ = env
    monkeypatch.setattr(get_settings(), "hepaid_webhook_secret", "whsec_test")
    user = _user(factory, email="salary@example.com")
    with Session(factory.kw["bind"]) as db:
        source = IncomeSource(user_id=user.id, provider="hepaid", display_name="Salary account")
        db.add(source)
        db.flush()
        account = HePaidVirtualAccount(
            user_id=user.id,
            income_source_id=source.id,
            provider_reference="psva_user_salary",
            provider_account_id="hepaid-va-2",
            account_name="Salary User",
            accounts=[{"bank_code": "035", "bank_name": "Wema Bank", "account_number": "0123456789", "account_name": "Salary User"}],
            currency="NGN",
            status="active",
            identity_type="NIN",
            consent_at=datetime.now(timezone.utc),
        )
        db.add(account)
        db.commit()

    payload = {
        "id": "evt-credit-1",
        "type": "virtual_account.credited",
        "createdAt": "2026-12-11T10:30:00+00:00",
        "mode": "Test",
        "data": {
            "transaction": {
                "id": "transaction-1", "reference": "salary-ref-1", "status": "Succeeded",
                "amount": 12500000, "amountPaid": 12500000, "currency": "NGN",
            },
            "virtualAccount": {"reference": "psva_user_salary", "status": "Active"},
        },
    }
    raw = _json.dumps(payload).encode()
    headers = _hepaid_headers("whsec_test", raw)
    response = client.post("/api/v1/webhooks/payments/hepaid", content=raw, headers=headers)
    assert response.status_code == 200
    assert response.json() == {"received": True, "duplicate": False}
    repeated = client.post("/api/v1/webhooks/payments/hepaid", content=raw, headers=headers)
    assert repeated.json()["duplicate"] is True
    with Session(factory.kw["bind"]) as db:
        events = db.scalars(select(IncomeEvent).where(
            IncomeEvent.external_reference == "salary-ref-1"
        )).all()
        assert len(events) == 1
        assert events[0].amount_minor == 12500000
        assert events[0].currency == "NGN"
        assert events[0].is_simulated is False


def test_reconciliation_applies_provider_success(env):
    client, factory, user, provider = _beneficiary_pending(env)
    provider.statuses["ref-1"] = PaymentTransferResult(status="success", provider_reference="ref-1")

    with Session(factory.kw["bind"]) as db:
        summary = reconciliation_service.run_reconciliation(db, provider)
        assert summary["checked"] >= 1 and summary["applied"] == 1
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "success"
        attempt = db.scalar(select(PaymentAttempt))
        assert attempt.reconciled_at is not None
        # Already-reconciled terminal attempt is not re-checked on subsequent ticks.
        second = reconciliation_service.run_reconciliation(db, provider)
        assert second["checked"] == 0 and second["applied"] == 0


def test_reconciliation_applies_provider_failure_on_pending(env):
    client, factory, user, provider = _beneficiary_pending(env)
    provider.statuses["ref-1"] = PaymentTransferResult(
        status="failed", provider_reference="ref-1", failure_code="INSUFFICIENT_LIQUIDITY"
    )

    with Session(factory.kw["bind"]) as db:
        summary = reconciliation_service.run_reconciliation(db, provider)
        assert summary["checked"] == 1 and summary["applied"] == 1
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "failed"


def test_webhook_rejects_unknown_provider_and_scopes_by_provider(env, monkeypatch):
    import json as _json

    monkeypatch.setattr(get_settings(), "hepaid_webhook_secret", "whsec_test")
    client, factory, user, provider = _beneficiary_pending(env, provider_name="other_provider")

    assert client.post("/api/v1/webhooks/payments/unknown", json={}).status_code == 404
    assert client.post("/api/v1/webhooks/kyc/unknown", json={}).status_code == 404

    payload = {
        "id": "evt-cross-provider",
        "type": "transfer.succeeded",
        "data": {"reference": "ref-1", "status": "Succeeded"},
    }
    raw = _json.dumps(payload).encode()
    res = client.post(
        "/api/v1/webhooks/payments/hepaid",
        content=raw,
        headers=_hepaid_headers("whsec_test", raw),
    )
    assert res.status_code == 200
    with Session(factory.kw["bind"]) as db:
        allocation = db.scalar(select(ExecutionAllocation))
        # Must stay pending because PaymentAttempt belongs to "other_provider", not "hepaid".
        assert allocation.status == "pending"


def test_hepaid_provisioning_va_credit_promotes_to_active(env, monkeypatch):
    import json as _json

    client, factory, _ = env
    monkeypatch.setattr(get_settings(), "hepaid_webhook_secret", "whsec_test")
    user = _user(factory, email="prov@example.com")
    with Session(factory.kw["bind"]) as db:
        source = IncomeSource(user_id=user.id, provider="hepaid", display_name="Salary")
        db.add(source)
        db.flush()
        db.add(
            HePaidVirtualAccount(
                user_id=user.id,
                income_source_id=source.id,
                provider_reference="psva_prov_1",
                account_name="Prov User",
                accounts=[],
                currency="NGN",
                status="provisioning",
                identity_type="NIN",
                consent_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    payload = {
        "id": "evt-prov-credit-1",
        "type": "virtual_account.credited",
        "data": {
            "transaction": {
                "id": "tx-prov-1", "reference": "prov-ref-1", "status": "Succeeded",
                "amount": 500000, "amountPaid": 500000, "currency": "NGN",
            },
            "virtualAccount": {"reference": "psva_prov_1", "status": "Active"},
        },
    }
    raw = _json.dumps(payload).encode()
    res = client.post(
        "/api/v1/webhooks/payments/hepaid",
        content=raw,
        headers=_hepaid_headers("whsec_test", raw),
    )
    assert res.status_code == 200
    with Session(factory.kw["bind"]) as db:
        va = db.scalar(select(HePaidVirtualAccount).where(
            HePaidVirtualAccount.provider_reference == "psva_prov_1"
        ))
        assert va.status == "active"
        event = db.scalar(select(IncomeEvent).where(IncomeEvent.external_reference == "prov-ref-1"))
        assert event is not None and event.amount_minor == 500000


def test_scheduler_isolates_invalid_timezone_user(env):
    client, factory, _ = env
    bad_user = _user(factory, email="badtz@example.com")
    good_user, good_headers = _headers(factory, email="goodtz@example.com")

    wallet = client.post("/api/v1/wallets", headers=good_headers, json={"name": "Savings"}).json()
    rule = client.post(
        "/api/v1/split-rules",
        headers=good_headers,
        json={
            "name": "Save",
            "destination_type": "wallet",
            "destination_id": wallet["id"],
            "allocation_type": "percentage",
            "percentage_basis_points": 5000,
        },
    )
    assert rule.status_code == 201
    client.post(
        "/api/v1/income-events/simulate",
        headers=good_headers,
        json={"amount_minor": 100_000, "pay_cycle_key": "2026-01"},
    )
    with Session(factory.kw["bind"]) as db:
        db_bad = db.get(User, bad_user.id)
        db_bad.timezone = "Invalid/Broken_Zone"
        db_bad.automation_mode = "automatic"
        db_good = db.get(User, good_user.id)
        db_good.automation_mode = "automatic"
        db.commit()

        summary = scheduler_service.run_tick(
            db, now=datetime(2026, 1, 25, 10, 0, tzinfo=timezone.utc)
        )
        assert len(summary["failed"]) == 1
        assert len(summary["executed"]) == 1


def test_dashboard_summary_pairs_new_income_with_preview_not_stale_execution(env):
    client, factory, _ = env
    _, headers = _headers(factory, email="dash@example.com")
    wallet = client.post("/api/v1/wallets", headers=headers, json={"name": "Savings"}).json()
    rule = client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Save 50%",
            "destination_type": "wallet",
            "destination_id": wallet["id"],
            "allocation_type": "percentage",
            "percentage_basis_points": 5000,
        },
    )
    assert rule.status_code == 201
    ev1 = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 100_000, "pay_cycle_key": "2026-01"},
    ).json()
    client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "dash-exec-1"},
        json={"income_event_id": ev1["id"]},
    )
    # Record a newer pay-cycle income event that has NOT been split yet.
    client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 200_000, "pay_cycle_key": "2026-02"},
    )
    summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["salary"]["amount_minor"] == 200_000
    assert summary["total_allocated_minor"] == 100_000
    assert summary["allocation_breakdown"][0]["amount_minor"] == 100_000


def test_notifications_only_email_verified_users(env, monkeypatch):
    from app.services import notifications_service

    client, factory, _ = env
    sent = []
    monkeypatch.setattr(notifications_service, "send_email", lambda to, s, t: sent.append((to, s, t)))
    unverified = _user(factory, email="unverified@example.com")
    verified = _user(factory, email="verified@example.com")

    with Session(factory.kw["bind"]) as db:
        u1 = db.get(User, unverified.id)
        u1.email_verified_at = None
        u2 = db.get(User, verified.id)
        u2.email_verified_at = datetime.now(timezone.utc)
        db.commit()

        notifications_service.notify(
            db, u1, type="test", title="Hi", body="Body",
            email_subject="Subj1", email_text="Text1",
        )
        notifications_service.notify(
            db, u2, type="test", title="Hi", body="Body",
            email_subject="Subj2", email_text="Text2",
        )
        db.commit()

    assert [m[0] for m in sent] == ["verified@example.com"]


def test_database_url_normalization():
    from app.config import Settings

    assert (
        Settings(database_url="postgres://u:p@host:5432/db").normalized_database_url
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        Settings(database_url="postgresql://u:p@host:5432/db").normalized_database_url
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        Settings(database_url="postgresql+psycopg://u:p@host:5432/db").normalized_database_url
        == "postgresql+psycopg://u:p@host:5432/db"
    )


def test_email_sender_smtp_tls_and_ssl(monkeypatch):
    from app.integrations.email import sender

    calls = []

    class DummySMTP:
        def __init__(self, host, port, timeout=None):
            self.host = host
            self.port = port
            calls.append(("init", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            calls.append(("ehlo",))

        def starttls(self):
            calls.append(("starttls",))

        def login(self, user, pwd):
            calls.append(("login", user, pwd))

        def send_message(self, msg):
            calls.append(("send", msg["From"], msg["To"], msg["Subject"]))

    monkeypatch.setattr(sender.smtplib, "SMTP", DummySMTP)
    monkeypatch.setattr(sender.smtplib, "SMTP_SSL", DummySMTP)

    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.zeptomail.com")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_username", "emailapikey")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    monkeypatch.setattr(settings, "email_from", "noreply@talentnation.ai")

    assert sender.send_email("ada@example.com", "Verify", "Hello") is True
    assert ("starttls",) in calls
    assert ("login", "emailapikey", "secret") in calls
    assert ("send", "noreply@talentnation.ai", "ada@example.com", "Verify") in calls

    calls.clear()
    monkeypatch.setattr(settings, "smtp_port", 465)
    assert sender.send_email("ada@example.com", "Receipt", "Paid") is True
    assert ("starttls",) not in calls
    assert ("init", "smtp.zeptomail.com", 465) in calls
    assert ("send", "noreply@talentnation.ai", "ada@example.com", "Receipt") in calls


