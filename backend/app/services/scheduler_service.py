"""Pay-cycle scheduler tick (Phase 7.6).

Daily scan per user in their timezone: execute the current cycle when a
matching income event exists and no execution yet; otherwise skip with a
once-per-cycle `income_missing` notification. Missed *current* cycles are
backfilled by the next tick; stale past cycles are never auto-executed
(docs/PRD.md rule 13).
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.integrations.payments.port import PaymentProvider
from app.models import IncomeEvent, Notification, SplitExecution, User
from app.services import execution_service, income_service
from app.services.notifications_service import notify

logger = logging.getLogger(__name__)


def _already_notified(db: Session, user_id: uuid.UUID, cycle_key: str) -> bool:
    return (
        db.scalar(
            select(Notification).where(
                Notification.user_id == user_id,
                Notification.type == "income_missing",
                Notification.body.contains(cycle_key),
            )
        )
        is not None
    )


def run_tick(
    db: Session,
    *,
    provider: PaymentProvider | None = None,
    now: datetime | None = None,
) -> dict:
    executed: list[str] = []
    skipped_missing: list[str] = []
    failed: list[dict] = []
    users = db.scalars(select(User).where(User.status == "active")).all()
    for user in users:
        cycle: str | None = None
        try:
            cycle = income_service.derive_pay_cycle_key(user, now)
            if db.scalar(
                select(SplitExecution).where(
                    SplitExecution.user_id == user.id,
                    SplitExecution.pay_cycle_key == cycle,
                )
            ) is not None:
                continue
            event = db.scalar(
                select(IncomeEvent)
                .where(
                    IncomeEvent.user_id == user.id,
                    IncomeEvent.pay_cycle_key == cycle,
                )
                .order_by(IncomeEvent.received_at.desc())
                .limit(1)
            )
            if event is None:
                if not _already_notified(db, user.id, cycle):
                    notify(
                        db, user,
                        type="income_missing",
                        title="No income recorded for this pay cycle",
                        body=f"We have not recorded income for cycle {cycle} yet, so your split has not run. Add or simulate income to run it.",
                        email_subject="PaySplit: income not recorded yet",
                        email_text=f"No income has been recorded for cycle {cycle}, so your scheduled split did not run.",
                    )
                    db.commit()
                skipped_missing.append(str(user.id))
                continue
            execution_service.execute_split(
                db,
                user,
                income_event_id=event.id,
                idempotency_key=f"scheduler:{user.id}:{cycle}",
                provider=provider,
            )
            executed.append(str(user.id))
        except ApiError as exc:
            db.rollback()
            failed.append({"user_id": str(user.id), "code": exc.code})
            logger.info("scheduler_skip user=%s cycle=%s code=%s", user.id, cycle, exc.code)
        except Exception:
            db.rollback()
            failed.append({"user_id": str(user.id), "code": "ERROR"})
            logger.exception("scheduler_failed user=%s cycle=%s", user.id, cycle)
    return {"executed": executed, "skipped_missing": skipped_missing, "failed": failed}
