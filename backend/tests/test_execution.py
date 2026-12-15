"""Phase 7 execution tests (wallet settlement + fake provider in tests only)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database import Base, get_db
from app.integrations.payments.port import PaymentTransferResult
from app.main import app
from app.models import (
    Account,
    ExecutionAllocation,
    KycVerification,
    LedgerJournal,
    SplitExecution,
    User,
)
from app.security.tokens import create_access_token
from app.services import execution_service, ledger_service


class FakeProvider:
    """Test double implementing the PaymentProvider port (tests only)."""

    name = "fake"

    def __init__(self, outcomes: list[str] | None = None):
        self.outcomes = list(outcomes or [])
        self.calls: list[dict] = []
        self.statuses: dict[str, PaymentTransferResult] = {}

    def create_transfer(self, *, idempotency_key, amount_minor, currency, destination):
        self.calls.append(
            {"key": idempotency_key, "amount": amount_minor, "destination": destination}
        )
        outcome = self.outcomes.pop(0) if self.outcomes else "success"
        result = PaymentTransferResult(
            status=outcome,
            provider_reference=f"ref-{len(self.calls)}",
            failure_code=None if outcome == "success" else "FAKE_DECLINED",
        )
        if result.provider_reference:
            self.statuses[result.provider_reference] = result
        return result

    def get_transaction_status(self, provider_reference):
        return self.statuses[provider_reference]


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


def _user(factory, email="ada@example.com") -> User:
    with Session(factory.kw["bind"]) as db:
        user = User(full_name="Ada", email=email, password_hash="unused")
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def _headers(factory, **kwargs) -> tuple[User, dict]:
    user = _make_user(factory, **kwargs)
    return user, {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _make_user(factory, **kwargs):
    return _user(factory, **kwargs)


def _setup_wallet_execution(client, factory, *, income=60_000_000, save=20_000_000):
    user, headers = _headers(factory)
    wallet = client.post("/api/v1/wallets", headers=headers, json={"name": "Savings"}).json()
    rule = client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Savings",
            "destination_type": "wallet",
            "destination_id": wallet["id"],
            "allocation_type": "fixed",
            "fixed_amount_minor": save,
            "priority": 1,
        },
    )
    assert rule.status_code == 201, rule.text
    event = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": income, "pay_cycle_key": "2026-01"},
    )
    assert event.status_code == 201, event.text
    return user, headers, wallet, event.json()


def test_wallet_only_execution_runs_unverified_and_settles(env):
    client, factory = env
    user, headers, wallet, event = _setup_wallet_execution(client, factory)

    response = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-1"},
        json={
            "income_event_id": event["id"],
            "expected_total_allocated_minor": 20_000_000,
            "expected_remaining_minor": 40_000_000,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "success"
    assert body["allocations"][0]["status"] == "success"

    # Replay with the same key returns the original execution (200).
    replay = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-1"},
        json={"income_event_id": event["id"]},
    )
    assert replay.status_code == 200 and replay.json()["id"] == body["id"]

    # New key, same cycle → duplicate rejected.
    duplicate = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-2"},
        json={"income_event_id": event["id"]},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "DUPLICATE_EXECUTION"

    with Session(factory.kw["bind"]) as db:
        wallet_account = db.scalar(
            select(Account).where(Account.account_code == f"wallet:{wallet['id']}")
        )
        assert ledger_service.get_posted_balance(db, wallet_account.id) == 20_000_000
        available = db.scalar(select(Account).where(Account.owner_user_id == user.id))
        assert ledger_service.get_posted_balance(db, available.id) == 40_000_000


def test_plan_changed_guard(env):
    client, factory = env
    _, headers, _, event = _setup_wallet_execution(client, factory)
    response = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-plan"},
        json={
            "income_event_id": event["id"],
            "expected_total_allocated_minor": 999,
            "expected_remaining_minor": 1,
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_CHANGED"


def test_beneficiary_execution_requires_kyc_else_provider(env):
    client, factory = env
    user, headers = _headers(factory)
    beneficiary = client.post(
        "/api/v1/beneficiaries",
        headers=headers,
        json={
            "display_name": "Mother",
            "beneficiary_type": "person",
            "provider": "hepaid",
            "payout_details": {"account_number": "0123456789"},
        },
    ).json()
    client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Mother",
            "destination_type": "beneficiary",
            "destination_id": beneficiary["id"],
            "allocation_type": "fixed",
            "fixed_amount_minor": 10_000_000,
        },
    )
    event = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 60_000_000, "pay_cycle_key": "2026-01"},
    ).json()

    blocked = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-kyc"},
        json={"income_event_id": event["id"]},
    )
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "KYC_REQUIRED"

    with Session(factory.kw["bind"]) as db:
        db.add(
            KycVerification(
                user_id=user.id, provider="fake", status="approved",
                provider_reference="kyc-1",
            )
        )
        db.commit()

    # Approved but no provider configured (factory) → 502, nothing executed.
    no_provider = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-kyc-2"},
        json={"income_event_id": event["id"]},
    )
    assert no_provider.status_code == 502
    with Session(factory.kw["bind"]) as db:
        assert db.scalar(select(SplitExecution)) is None


def _beneficiary_setup(env, *, approve=True):
    client, factory = env
    user, headers = _headers(factory)
    beneficiary = client.post(
        "/api/v1/beneficiaries",
        headers=headers,
        json={
            "display_name": "Mother",
            "beneficiary_type": "person",
            "provider": "fake",
            "payout_details": {"account_number": "0123456789"},
        },
    ).json()
    client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Mother",
            "destination_type": "beneficiary",
            "destination_id": beneficiary["id"],
            "allocation_type": "fixed",
            "fixed_amount_minor": 10_000_000,
        },
    )
    event = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 60_000_000, "pay_cycle_key": "2026-01"},
    ).json()
    if approve:
        with Session(factory.kw["bind"]) as db:
            db.add(
                KycVerification(
                    user_id=user.id, provider="fake", status="approved",
                    provider_reference="kyc-1",
                )
            )
            db.commit()
    return client, factory, user, event


def test_beneficiary_settlement_and_retry_with_fake_provider(env):
    client, factory, user, event = _beneficiary_setup(env)
    provider = FakeProvider(outcomes=["failed", "success"])

    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        execution, replayed = execution_service.execute_split(
            db,
            db_user,
            income_event_id=uuid.UUID(event["id"]),
            idempotency_key="exec-fake-1",
            provider=provider,
        )
        assert not replayed
        assert execution.status == "failed"
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "failed"
        # Draft journal was voided: payable balance unaffected.
        payable = db.scalar(
            select(Account).where(Account.account_code == "system:provider_payable")
        )
        assert ledger_service.get_posted_balance(db, payable.id) == 0
        journal = db.scalar(
            select(LedgerJournal).where(LedgerJournal.journal_type == "split_allocation")
        )
        assert journal.status == "void"

        retried = execution_service.retry_failed_allocations(
            db, db_user, execution_id=execution.id, provider=provider
        )
        assert retried.status == "success"

    # Internal attempt keys remain unique; the HePaid adapter maps each persisted attempt to an idempotent provider request to one
    # stable provider reference. Destination decrypted for provider only.
    keys = [c["key"] for c in provider.calls]
    assert len(keys) == 2 and keys[0] != keys[1]
    assert provider.calls[0]["destination"]["account_number"] == "0123456789"

    with Session(factory.kw["bind"]) as db:
        payable = db.scalar(
            select(Account).where(Account.account_code == "system:provider_payable")
        )
        assert ledger_service.get_posted_balance(db, payable.id) == 10_000_000


def test_tier_limit_rejects_oversized_disbursement(env, monkeypatch):
    from app.config import get_settings

    client, factory, user, event = _beneficiary_setup(env)
    monkeypatch.setattr(get_settings(), "verified_disbursement_limit_minor", 5_000_000)

    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        with pytest.raises(Exception) as excinfo:
            execution_service.execute_split(
                db,
                db_user,
                income_event_id=uuid.UUID(event["id"]),
                idempotency_key="exec-tier",
                provider=FakeProvider(),
            )
        assert getattr(excinfo.value, "code", None) == "TIER_LIMIT_EXCEEDED"
