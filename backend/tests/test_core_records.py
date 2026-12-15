"""Phase 5/6 tests: wallets, beneficiaries, income, rules, ledger primitives."""

import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.models import Account, Beneficiary, IncomeEvent, User
from app.security.tokens import create_access_token
from app.services import income_service, ledger_service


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


def _make_user(factory, email="ada@example.com", pay_day=25, timezone="Africa/Lagos") -> User:
    with Session(factory.kw["bind"]) as db:
        user = User(
            full_name="Ada",
            email=email,
            password_hash="unused-in-these-tests",
            pay_day=pay_day,
            timezone=timezone,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def _headers(factory, **kwargs) -> dict:
    user = _make_user(factory, **kwargs)
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _wallet(client, headers, name="Savings") -> dict:
    response = client.post("/api/v1/wallets", headers=headers, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _beneficiary(client, headers, name="Mother") -> dict:
    response = client.post(
        "/api/v1/beneficiaries",
        headers=headers,
        json={
            "display_name": name,
            "beneficiary_type": "person",
            "provider": "hepaid",
            "payout_details": {"bank_code": "058", "account_number": "0123456789"},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_wallet_creation_creates_ledger_account(env):
    client, factory = env
    headers = _headers(factory)
    wallet = _wallet(client, headers)
    assert wallet["status"] == "active"

    with Session(factory.kw["bind"]) as db:
        account = db.scalar(
            select(Account).where(Account.account_code == f"wallet:{wallet['id']}")
        )
        assert account is not None and account.account_type == "wallet"

    listing = client.get("/api/v1/wallets", headers=headers)
    assert listing.json()["total"] == 1

    other_headers = _headers(factory, email="other@example.com")
    assert client.get(f"/api/v1/wallets/{wallet['id']}", headers=other_headers).status_code == 404


def test_beneficiary_encryption_masking_and_reactivation(env):
    client, factory = env
    headers = _headers(factory)
    created = _beneficiary(client, headers)
    assert created["masked_destination"] == "••••6789"
    assert "0123456789" not in str(created)

    with Session(factory.kw["bind"]) as db:
        stored = db.get(Beneficiary, uuid.UUID(created["id"]))
        assert stored is not None
        assert "0123456789" not in stored.protected_destination_reference

    deactivated = client.delete(f"/api/v1/beneficiaries/{created['id']}", headers=headers)
    assert deactivated.status_code == 200 and deactivated.json()["status"] == "inactive"

    reactivated = client.patch(
        f"/api/v1/beneficiaries/{created['id']}", headers=headers, json={"status": "active"}
    )
    assert reactivated.status_code == 200 and reactivated.json()["status"] == "active"


def test_pay_cycle_derivation(env):
    _, factory = env
    user = _make_user(factory, pay_day=25)
    before = datetime(2026, 1, 10, tzinfo=timezone.utc)
    on_day = datetime(2026, 1, 25, 12, tzinfo=timezone.utc)
    assert income_service.derive_pay_cycle_key(user, before) == "2025-12"
    assert income_service.derive_pay_cycle_key(user, on_day) == "2026-01"


def test_simulated_income_posts_recognition_journal(env):
    client, factory = env
    headers = _headers(factory)
    response = client.post(
        "/api/v1/income-events/simulate",
        headers=headers,
        json={"amount_minor": 60_000_000, "pay_cycle_key": "2026-01"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["is_simulated"] is True
    assert response.json()["pay_cycle_key"] == "2026-01"

    with Session(factory.kw["bind"]) as db:
        user = db.scalar(select(User))
        available = db.scalar(
            select(Account).where(
                Account.owner_user_id == user.id, Account.account_code == "user:available"
            )
        )
        assert available is not None
        assert ledger_service.get_posted_balance(db, available.id) == 60_000_000
        event = db.scalar(select(IncomeEvent))
        assert event is not None and event.is_simulated is True


def test_rules_preview_reproduces_prd_example(env):
    client, factory = env
    headers = _headers(factory)
    savings = _wallet(client, headers)
    mother = _beneficiary(client, headers, "Mother")
    brother = _beneficiary(client, headers, "Brother")

    def rule(payload):
        r = client.post("/api/v1/split-rules", headers=headers, json=payload)
        assert r.status_code == 201, r.text
        return r.json()

    rule({"name": "Tithe", "destination_type": "beneficiary", "destination_id": mother["id"],
          "allocation_type": "percentage", "percentage_basis_points": 1000, "priority": 1})
    rule({"name": "Mother", "destination_type": "beneficiary", "destination_id": mother["id"],
          "allocation_type": "fixed", "fixed_amount_minor": 10_000_000, "priority": 2})
    rule({"name": "Brother", "destination_type": "beneficiary", "destination_id": brother["id"],
          "allocation_type": "fixed", "fixed_amount_minor": 5_000_000, "priority": 3})
    rule({"name": "Savings", "destination_type": "wallet", "destination_id": savings["id"],
          "allocation_type": "fixed", "fixed_amount_minor": 20_000_000, "priority": 4})

    preview = client.post(
        "/api/v1/split-rules/preview", headers=headers, json={"income_amount_minor": 60_000_000}
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert [a["amount_minor"] for a in body["allocations"]] == [
        6_000_000, 10_000_000, 5_000_000, 20_000_000
    ]
    assert body["total_allocated_minor"] == 41_000_000
    assert body["remaining_minor"] == 19_000_000

    too_big = client.post(
        "/api/v1/split-rules/preview", headers=headers, json={"income_amount_minor": 1_000_000}
    )
    assert too_big.status_code == 422
    assert too_big.json()["error"]["code"] == "OVER_ALLOCATION"


def test_cumulative_percentage_validation(env):
    client, factory = env
    headers = _headers(factory)
    wallet = _wallet(client, headers)

    def pct(bps, name):
        return client.post(
            "/api/v1/split-rules", headers=headers,
            json={"name": name, "destination_type": "wallet", "destination_id": wallet["id"],
                  "allocation_type": "percentage", "percentage_basis_points": bps},
        )

    assert pct(6000, "A").status_code == 201
    rejected = pct(5000, "B")
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "VALIDATION_ERROR"


def test_ledger_unbalanced_rejected_and_draft_does_not_move_balance(env):
    _, factory = env
    with Session(factory.kw["bind"]) as db:
        user = _make_user(factory)
        available = ledger_service.ensure_user_available_account(db, user.id)
        payable = ledger_service.ensure_system_account(db, "system:provider_payable")
        db.commit()

        with pytest.raises(ValueError):
            ledger_service.post_journal(
                db,
                journal_type="split_allocation",
                entries=[
                    ledger_service.JournalEntrySpec(available.id, "debit", 100),
                    ledger_service.JournalEntrySpec(payable.id, "credit", 99),
                ],
                status="draft",
            )
        db.rollback()

        draft = ledger_service.post_journal(
            db,
            journal_type="split_allocation",
            entries=[
                ledger_service.JournalEntrySpec(available.id, "debit", 100),
                ledger_service.JournalEntrySpec(payable.id, "credit", 100),
            ],
            status="draft",
        )
        db.commit()
        assert ledger_service.get_posted_balance(db, available.id) == 0
        assert ledger_service.get_pending_outgoing(db, user.id) == 100

        ledger_service.mark_journal_posted(db, draft)
        db.commit()
        assert ledger_service.get_posted_balance(db, available.id) == -100
        assert ledger_service.get_pending_outgoing(db, user.id) == 0

        reversal = ledger_service.reverse_journal(db, draft)
        db.commit()
        assert reversal.status == "posted"
        assert ledger_service.get_posted_balance(db, available.id) == 0
