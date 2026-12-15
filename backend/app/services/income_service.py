"""Income sources/events and pay-cycle derivation (Phase 5.3–5.4)."""

import re
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.models import IncomeEvent, IncomeSource, User
from app.services import ledger_service
from app.services.audit import audit

_CYCLE_RE = re.compile(r"^(\d{4})-(\d{2})$")


def derive_pay_cycle_key(user: User, when: datetime | None = None) -> str:
    """Cycle anchor: on/after `pay_day` (user tz) belongs to this month, else last month's."""
    tz = ZoneInfo(user.timezone)
    local = (when or datetime.now(timezone.utc)).astimezone(tz)
    year, month = local.year, local.month
    if local.day < user.pay_day:
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return f"{year:04d}-{month:02d}"


def validate_cycle_key(key: str) -> str:
    match = _CYCLE_RE.match(key)
    if not match or not 1 <= int(match.group(2)) <= 12:
        raise ApiError(400, "VALIDATION_ERROR", "pay_cycle_key must be YYYY-MM with month 01-12.")
    return key


def create_income_source(
    db: Session, user: User, *, provider: str, display_name: str,
    external_reference: str | None = None,
) -> IncomeSource:
    source = IncomeSource(
        user_id=user.id, provider=provider, display_name=display_name,
        external_reference=external_reference,
    )
    db.add(source)
    db.flush()
    audit(db, "income_source.created", user_id=user.id, entity_type="income_source", entity_id=source.id)
    db.commit()
    db.refresh(source)
    return source


def get_income_source(db: Session, user: User, source_id: uuid.UUID) -> IncomeSource:
    source = db.scalar(
        select(IncomeSource).where(
            IncomeSource.id == source_id, IncomeSource.user_id == user.id
        )
    )
    if source is None:
        raise ApiError(404, "NOT_FOUND", "Income source not found.")
    return source


def record_income_event(
    db: Session,
    user: User,
    *,
    amount_minor: int,
    currency: str = "NGN",
    income_source_id: uuid.UUID | None = None,
    pay_cycle_key: str | None = None,
    is_simulated: bool = False,
    external_reference: str | None = None,
    received_at: datetime | None = None,
    commit: bool = True,
) -> IncomeEvent:
    if amount_minor <= 0:
        raise ApiError(400, "VALIDATION_ERROR", "amount_minor must be > 0.")
    if income_source_id is not None:
        get_income_source(db, user, income_source_id)  # ownership check (404 if not own)
    cycle = validate_cycle_key(pay_cycle_key) if pay_cycle_key else derive_pay_cycle_key(user, received_at)
    event = IncomeEvent(
        user_id=user.id,
        income_source_id=income_source_id,
        pay_cycle_key=cycle,
        amount_minor=amount_minor,
        currency=currency,
        status="recorded",
        is_simulated=is_simulated,
        external_reference=external_reference,
        received_at=received_at or datetime.now(timezone.utc),
    )
    db.add(event)
    db.flush()
    # Income recognition journal (Phase 6.2) in the same transaction.
    ledger_service.record_income_recognition(db, user.id, event)
    audit(
        db, "income.recorded", user_id=user.id, entity_type="income_event",
        entity_id=event.id, metadata={"simulated": is_simulated, "pay_cycle_key": cycle},
    )
    if commit:
        db.commit()
        db.refresh(event)
    return event
