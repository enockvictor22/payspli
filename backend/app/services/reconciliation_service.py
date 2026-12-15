"""Reconciliation: internal state vs provider record of truth (Phase 8.2).

Mismatches are surfaced (notification + audit), never silently overwritten:
provider success settles the allocation via the shared apply path; a provider
failure contradicting an internal success is surfaced without mutating the
posted ledger (reversal is a deliberate, separate operation).
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.integrations.payments.port import PaymentProvider
from app.models import ExecutionAllocation, PaymentAttempt, SplitExecution, User
from app.services import execution_service
from app.services.audit import audit
from app.services.notifications_service import notify

logger = logging.getLogger(__name__)


def run_reconciliation(db: Session, provider: PaymentProvider, *, limit: int = 500) -> dict:
    attempts = db.scalars(
        select(PaymentAttempt)
        .where(
            PaymentAttempt.provider_reference.is_not(None),
            or_(
                PaymentAttempt.status == "pending",
                PaymentAttempt.reconciled_at.is_(None),
            ),
        )
        .order_by(PaymentAttempt.updated_at.desc())
        .limit(limit)
    ).all()
    checked = mismatches = applied = 0
    now = datetime.now(timezone.utc)
    for attempt in attempts:
        try:
            result = provider.get_transaction_status(attempt.provider_reference)  # type: ignore[arg-type]
        except Exception:
            logger.exception("reconcile_query_failed attempt=%s", attempt.id)
            continue
        checked += 1
        attempt.provider_status = result.status
        attempt.reconciled_at = now
        mismatch = result.status != attempt.status and (
            result.status in {"success", "reversed"} or attempt.status == "success"
        )
        if mismatch:
            mismatches += 1
            allocation = (
                db.get(ExecutionAllocation, attempt.execution_allocation_id)
                if attempt.execution_allocation_id
                else None
            )
            user_id = None
            if allocation is not None:
                execution = db.get(SplitExecution, allocation.execution_id)
                user_id = execution.user_id if execution else None
            audit(
                db, "reconciliation.mismatch", user_id=user_id,
                entity_type="payment_attempt", entity_id=attempt.id,
                metadata={"internal": attempt.status, "provider": result.status},
            )
            if user_id is not None:
                user = db.get(User, user_id)
                if user is not None:
                    notify(
                        db, user,
                        type="reconciliation_mismatch",
                        title="Payment mismatch detected",
                        body=(
                            f"Attempt {attempt.id} is '{attempt.status}' internally but "
                            f"'{result.status}' at the provider. Review this transaction."
                        ),
                    )
        # Apply definitive transitions: pending -> success/failed/reversed, or failed -> success.
        should_apply = (
            (attempt.status == "pending" and result.status in {"success", "failed", "reversed"})
            or (attempt.status != "success" and result.status == "success")
        )
        if should_apply:
            if execution_service.apply_payment_result(db, attempt, result):
                applied += 1
        db.flush()
    db.commit()
    return {"checked": checked, "mismatches": mismatches, "applied": applied}
