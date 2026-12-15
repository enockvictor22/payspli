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


def test_rule_rename_before_settlement_still_settles_transaction(env):
    from app.models import PaymentAttempt, SplitRule, Transaction
    from app.integrations.payments.port import PaymentTransferResult

    client, factory, user, event = _beneficiary_setup(env)
    provider = FakeProvider(outcomes=["pending"])

    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        execution, _ = execution_service.execute_split(
            db,
            db_user,
            income_event_id=uuid.UUID(event["id"]),
            idempotency_key="exec-rename-1",
            provider=provider,
        )
        assert execution.status == "pending"
        # User renames the rule while transfer is still in flight.
        rule = db.scalar(select(SplitRule))
        rule.name = "Renamed Mother Support"
        db.commit()

        attempt = db.scalar(select(PaymentAttempt))
        tx = db.scalar(select(Transaction))
        assert tx.execution_allocation_id == attempt.execution_allocation_id
        assert tx.payment_attempt_id == attempt.id

        execution_service.apply_payment_result(
            db,
            attempt,
            PaymentTransferResult(status="success", provider_reference=attempt.provider_reference),
        )
        db.commit()
        db.refresh(tx)
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "success"
        assert tx.status == "success"


def test_retry_reuses_attempt_when_provider_already_settled_or_reversed(env):
    from app.integrations.payments.port import PaymentTransferResult
    from app.models import PaymentAttempt

    client, factory, user, event = _beneficiary_setup(env)
    provider = FakeProvider(outcomes=["failed"])

    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        execution, _ = execution_service.execute_split(
            db,
            db_user,
            income_event_id=uuid.UUID(event["id"]),
            idempotency_key="exec-retry-settled",
            provider=provider,
        )
        assert execution.status == "failed"
        attempt = db.scalar(select(PaymentAttempt))
        # Simulate provider actually having settled the original attempt.
        provider.statuses[attempt.provider_reference] = PaymentTransferResult(
            status="success", provider_reference=attempt.provider_reference
        )
        retried = execution_service.retry_failed_allocations(
            db,
            db_user,
            execution_id=execution.id,
            provider=provider,
            idempotency_key="retry-key-1",
        )
        assert retried.status == "success"
        # No duplicate submit_transfer was issued.
        assert len(provider.calls) == 1
        attempts = db.scalars(select(PaymentAttempt)).all()
        assert len(attempts) == 1 and attempts[0].status == "success"
        # Replaying with the same idempotency_key is a no-op.
        replayed = execution_service.retry_failed_allocations(
            db,
            db_user,
            execution_id=execution.id,
            provider=provider,
            idempotency_key="retry-key-1",
        )
        assert replayed.status == "success" and len(provider.calls) == 1


def test_indeterminate_hepaid_timeout_keeps_allocation_pending(env):
    from app.integrations.payments.hepaid import HePaidAPIError
    from app.models import PaymentAttempt

    client, factory, user, event = _beneficiary_setup(env)

    class TimeoutProvider(FakeProvider):
        def create_transfer(self, **kwargs):
            raise HePaidAPIError("HEPAID_TIMEOUT", status_code=504)

    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        execution, _ = execution_service.execute_split(
            db,
            db_user,
            income_event_id=uuid.UUID(event["id"]),
            idempotency_key="exec-timeout-1",
            provider=TimeoutProvider(),
        )
        assert execution.status == "pending"
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "pending"
        attempt = db.scalar(select(PaymentAttempt))
        assert attempt.status == "pending"
        journal = db.scalar(
            select(LedgerJournal).where(LedgerJournal.journal_type == "split_allocation")
        )
        # Draft journal stays draft (NOT voided) while outcome is indeterminate.
        assert journal.status == "draft"


def test_reversed_allocation_cannot_be_overwritten_by_late_success(env):
    from app.integrations.payments.port import PaymentTransferResult
    from app.models import PaymentAttempt

    client, factory, user, event = _beneficiary_setup(env)
    provider = FakeProvider(outcomes=["pending"])

    with Session(factory.kw["bind"]) as db:
        db_user = db.get(User, user.id)
        execution, _ = execution_service.execute_split(
            db,
            db_user,
            income_event_id=uuid.UUID(event["id"]),
            idempotency_key="exec-rev-guard",
            provider=provider,
        )
        attempt = db.scalar(select(PaymentAttempt))
        execution_service.apply_payment_result(
            db, attempt, PaymentTransferResult(status="success", provider_reference=attempt.provider_reference)
        )
        execution_service.apply_payment_result(
            db, attempt, PaymentTransferResult(status="reversed", provider_reference=attempt.provider_reference)
        )
        db.commit()
        # Late duplicate success webhook must NOT undo the reversal.
        applied = execution_service.apply_payment_result(
            db, attempt, PaymentTransferResult(status="success", provider_reference=attempt.provider_reference)
        )
        db.commit()
        assert applied is False
        allocation = db.scalar(select(ExecutionAllocation))
        assert allocation.status == "failed"
        assert allocation.failure_code == "TRANSFER_REVERSED"
        journal = db.scalar(
            select(LedgerJournal).where(LedgerJournal.journal_type == "split_allocation")
        )
        assert journal.status == "reversed"


def test_execute_split_rejects_inactive_destination_and_insufficient_funds(env):
    client, factory = env
    user, headers = _headers(factory)
    wallet = client.post(
        "/api/v1/wallets", headers=headers, json={"name": "Savings"}
    ).json()
    rule_res = client.post(
        "/api/v1/split-rules",
        headers=headers,
        json={
            "name": "Savings",
            "destination_type": "wallet",
            "destination_id": wallet["id"],
            "allocation_type": "fixed",
            "fixed_amount_minor": 10_000_000,
        },
    )
    assert rule_res.status_code == 201
    event = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 20_000_000, "pay_cycle_key": "2026-01"},
    ).json()
    # Deactivate wallet before execution.
    patch_res = client.patch(
        f"/api/v1/wallets/{wallet['id']}", headers=headers, json={"status": "inactive"}
    )
    assert patch_res.status_code == 200
    rejected = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-inactive"},
        json={"income_event_id": event["id"]},
    )
    assert rejected.status_code == 422

    # Reactivate wallet, drain available balance via direct debit journal, and verify INSUFFICIENT_FUNDS.
    client.patch(f"/api/v1/wallets/{wallet['id']}", headers=headers, json={"status": "active"})
    with Session(factory.kw["bind"]) as db:
        available = ledger_service.ensure_user_available_account(db, user.id, "NGN")
        clearing = ledger_service.ensure_system_account(db, "system:income_clearing", "NGN")
        ledger_service.post_journal(
            db,
            journal_type="adjustment",
            entries=[
                ledger_service.JournalEntrySpec(available.id, "debit", 15_000_000, "NGN"),
                ledger_service.JournalEntrySpec(clearing.id, "credit", 15_000_000, "NGN"),
            ],
            status="posted",
        )
        db.commit()
    short = client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": "exec-short"},
        json={"income_event_id": event["id"]},
    )
    assert short.status_code == 422
    assert short.json()["error"]["code"] == "INSUFFICIENT_FUNDS"


def test_zero_amount_percentage_allocation_and_per_user_idempotency_isolation(env):
    client, factory = env
    _, headers_a = _headers(factory, email="user-a@example.com")
    _, headers_b = _headers(factory, email="user-b@example.com")

    wallet_a = client.post("/api/v1/wallets", headers=headers_a, json={"name": "Tiny"}).json()
    rule_a = client.post(
        "/api/v1/split-rules",
        headers=headers_a,
        json={
            "name": "OnePercent",
            "destination_type": "wallet",
            "destination_id": wallet_a["id"],
            "allocation_type": "percentage",
            "percentage_basis_points": 100,
        },
    )
    assert rule_a.status_code == 201
    event_a1 = client.post(
        "/api/v1/income-events/simulate",
        headers=headers_a,
        json={"amount_minor": 50, "pay_cycle_key": "2026-01"},
    ).json()
    event_a2 = client.post(
        "/api/v1/income-events/simulate",
        headers=headers_a,
        json={"amount_minor": 500, "pay_cycle_key": "2026-02"},
    ).json()

    # 1% of 50 minor units rounds to 0 — must succeed without creating an invalid 0-minor journal.
    res_a = client.post(
        "/api/v1/executions",
        headers={**headers_a, "Idempotency-Key": "shared-key"},
        json={"income_event_id": event_a1["id"]},
    )
    assert res_a.status_code == 201
    assert res_a.json()["status"] == "success"
    assert res_a.json()["allocations"][0]["planned_amount_minor"] == 0
    assert res_a.json()["allocations"][0]["actual_amount_minor"] == 0

    # Same user reusing the same Idempotency-Key for a different income_event_id → 409.
    conflict = client.post(
        "/api/v1/executions",
        headers={**headers_a, "Idempotency-Key": "shared-key"},
        json={"income_event_id": event_a2["id"]},
    )
    assert conflict.status_code == 409

    # Different user reusing the same Idempotency-Key → 201 (per-user unique constraint).
    wallet_b = client.post("/api/v1/wallets", headers=headers_b, json={"name": "Savings"}).json()
    rule_b = client.post(
        "/api/v1/split-rules",
        headers=headers_b,
        json={
            "name": "Half",
            "destination_type": "wallet",
            "destination_id": wallet_b["id"],
            "allocation_type": "percentage",
            "percentage_basis_points": 5000,
        },
    )
    assert rule_b.status_code == 201
    event_b = client.post(
        "/api/v1/income-events/simulate",
        headers=headers_b,
        json={"amount_minor": 10_000, "pay_cycle_key": "2026-01"},
    ).json()
    res_b = client.post(
        "/api/v1/executions",
        headers={**headers_b, "Idempotency-Key": "shared-key"},
        json={"income_event_id": event_b["id"]},
    )
    assert res_b.status_code == 201

