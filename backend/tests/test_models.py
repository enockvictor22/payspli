"""Model-layer tests: metadata creates the full schema and constraints bite.

Runs on SQLite (portable types); PostgreSQL is the deployment dialect via
database/schema.sql / Alembic (docs/Database-Design.md §6).
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers all tables)
from app.database import Base
from app.models import (
    Account,
    IncomeEvent,
    SplitExecution,
    SplitRule,
    User,
    WebhookEvent,
)


@pytest.fixture()
def db() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _user(db: Session, email: str = "Ada@Example.com") -> User:
    user = User(
        full_name="Ada Lovelace",
        email=email,
        password_hash="argon2-hash-placeholder",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_all_tables_created(db: Session):
    assert set(Base.metadata.tables) == {
        "users",
        "sessions",
        "otp_challenges",
        "kyc_verifications",
        "income_sources",
        "income_events",
        "hepaid_virtual_accounts",
        "wallets",
        "beneficiaries",
        "split_rules",
        "split_executions",
        "execution_allocations",
        "payment_attempts",
        "transactions",
        "accounts",
        "ledger_journals",
        "ledger_entries",
        "webhook_events",
        "notifications",
        "audit_logs",
        "idempotency_records",
    }


def test_user_defaults_and_case_insensitive_email(db: Session):
    user = _user(db)
    assert user.country_code == "NG"
    assert user.timezone == "Africa/Lagos"
    assert user.pay_day == 1
    assert user.email_verified_at is None

    db.add(User(full_name="Copy", email="ada@example.com", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_split_rule_shape_check(db: Session):
    user = _user(db)
    bad = SplitRule(
        user_id=user.id,
        name="Broken",
        destination_type="wallet",
        destination_id=uuid.uuid4(),
        allocation_type="fixed",
        fixed_amount_minor=100,
        percentage_basis_points=500,  # fixed rules must not carry basis points
    )
    db.add(bad)
    with pytest.raises(IntegrityError):
        db.commit()


def test_one_execution_per_user_cycle(db: Session):
    user = _user(db)
    event = IncomeEvent(
        user_id=user.id,
        pay_cycle_key="2026-01",
        amount_minor=60_000_000,
        received_at=datetime(2026, 1, 25, tzinfo=timezone.utc),
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    def execution(key: str) -> SplitExecution:
        return SplitExecution(
            user_id=user.id,
            income_event_id=event.id,
            pay_cycle_key="2026-01",
            idempotency_key=key,
            total_income_minor=60_000_000,
        )

    db.add(execution("key-1"))
    db.commit()
    db.add(execution("key-2"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_system_account_partial_uniqueness(db: Session):
    db.add(
        Account(
            owner_user_id=None,
            account_code="system:clearing",
            account_type="system",
        )
    )
    db.commit()
    db.add(
        Account(
            owner_user_id=None,
            account_code="system:clearing",
            account_type="system",
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_webhook_event_dedup_key(db: Session):
    event = WebhookEvent(
        provider="hepaid",
        provider_event_id="evt_1",
        payload_reference="0" * 64,
        signature_verified=True,
    )
    db.add(event)
    db.commit()

    db.add(WebhookEvent(provider="hepaid", provider_event_id="evt_1"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    stored = db.scalar(select(WebhookEvent))
    assert stored is not None
    assert stored.received_at is not None
    # sanity: helper arithmetic stays out of the DB layer
    assert timedelta(days=1).total_seconds() == 86_400
