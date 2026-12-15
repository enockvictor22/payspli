"""Split execution: validation, commit, settlement, retry (Phase 7.1–7.5).

One service path for scheduler and manual runs (docs/System-Architecture.md §8).
Wallet allocations settle internally; beneficiary allocations go through the
PaymentProvider port with one deterministic provider idempotency key per
allocation, reused across retries. Provider outcomes never rewrite planned
amounts: success posts the allocation's journal, failure voids its draft.
"""

import hashlib
import json
import logging
import uuid
from datetime import timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.integrations.payments.port import PaymentProvider, PaymentTransferResult
from app.models import (
    Beneficiary,
    ExecutionAllocation,
    IdempotencyRecord,
    IncomeEvent,
    LedgerJournal,
    PaymentAttempt,
    SplitExecution,
    SplitRule,
    Transaction,
    User,
)
from app.security.encryption import decrypt_details
from app.services import ledger_service
from app.services.audit import audit
from app.services.split_calculation import (
    OverAllocationError,
    SplitRuleInput,
    plan_split,
)

logger = logging.getLogger(__name__)


def _notify_outcome(db: Session, user: User, execution: SplitExecution) -> None:
    """In-app + email on completion; a receipt email per successful disbursement."""
    from app.services.notifications_service import notify

    status = execution.status
    if status == "success":
        ntype, title = "split_executed", "Split executed"
    elif status == "partial":
        ntype, title = "split_partial", "Split partially executed"
    elif status == "failed":
        ntype, title = "split_failed", "Split failed"
    else:
        return
    body = (
        f"Your split for cycle {execution.pay_cycle_key} finished with status '{status}': "
        f"{execution.total_allocated_minor} of {execution.total_income_minor} {execution.currency} minor units allocated."
    )
    notify(
        db, user, type=ntype, title=title, body=body,
        email_subject=f"PaySplit: {title.lower()} ({execution.pay_cycle_key})",
        email_text=body,
    )
    allocations = db.scalars(
        select(ExecutionAllocation).where(
            ExecutionAllocation.execution_id == execution.id,
            ExecutionAllocation.status == "success",
            ExecutionAllocation.destination_type == "beneficiary",
        )
    ).all()
    for allocation in allocations:
        rule = db.get(SplitRule, allocation.split_rule_id) if allocation.split_rule_id else None
        label = rule.name if rule else "Beneficiary"
        notify(
            db, user,
            type="disbursement_receipt",
            title=f"Receipt: {label}",
            body=(
                f"{allocation.actual_amount_minor} {execution.currency} minor units sent to {label} "
                f"in cycle {execution.pay_cycle_key}."
            ),
            email_subject=f"PaySplit receipt: {label}",
            email_text=(
                f"Receipt: {allocation.actual_amount_minor} {execution.currency} minor units "
                f"sent to {label} (cycle {execution.pay_cycle_key}, execution {execution.id})."
            ),
        )


def provider_idempotency_key(execution_id: uuid.UUID, allocation_id: uuid.UUID) -> str:
    return f"paysplit:{execution_id}:{allocation_id}"


def _tier_limit_minor(db: Session, user: User) -> tuple[int, str]:
    """Tier 1 when the latest KYC verification is approved, else Tier 0."""
    from app.models import KycVerification

    latest = db.scalar(
        select(KycVerification)
        .where(KycVerification.user_id == user.id)
        .order_by(KycVerification.created_at.desc())
        .limit(1)
    )
    settings = get_settings()
    if latest is not None and latest.status == "approved":
        return settings.verified_disbursement_limit_minor, "tier1_verified"
    return settings.unverified_disbursement_limit_minor, "tier0_unverified"


def _rule_inputs(rules: list[SplitRule]) -> list[SplitRuleInput]:
    return [
        SplitRuleInput(
            rule_id=str(r.id),
            label=r.name,
            allocation_type=r.allocation_type,
            fixed_amount_minor=r.fixed_amount_minor,
            percentage_basis_points=r.percentage_basis_points,
            priority=r.priority,
            created_at=r.created_at
            if r.created_at.tzinfo
            else r.created_at.replace(tzinfo=timezone.utc),
        )
        for r in rules
    ]


def _aggregate(statuses: list[str]) -> str:
    if not statuses:
        return "success"
    if any(s == "pending" for s in statuses):
        return "pending"
    if all(s == "success" for s in statuses):
        return "success"
    if all(s == "failed" for s in statuses):
        return "failed"
    return "partial"


def _allocation_journal(db: Session, transaction_id: uuid.UUID) -> LedgerJournal | None:
    return db.scalar(
        select(LedgerJournal)
        .where(LedgerJournal.transaction_id == transaction_id)
        .order_by(LedgerJournal.created_at.desc())
        .limit(1)
    )


def _settle_beneficiary_success(
    db: Session,
    *,
    allocation: ExecutionAllocation,
    transaction: Transaction,
    attempt: PaymentAttempt,
    result: PaymentTransferResult,
    user_id: uuid.UUID,
    currency: str,
) -> None:
    attempt.status = "success"
    attempt.provider_reference = result.provider_reference
    attempt.provider_status = result.status
    allocation.status = "success"
    allocation.actual_amount_minor = allocation.planned_amount_minor
    transaction.status = "success"

    available = ledger_service.ensure_user_available_account(db, user_id, currency)
    payable = ledger_service.ensure_system_account(db, "system:provider_payable", currency)
    journal = _allocation_journal(db, transaction.id)
    if journal is not None and journal.status == "draft":
        ledger_service.mark_journal_posted(db, journal)
    elif journal is None or journal.status == "void":
        # Retry-after-failure path: the original draft was voided, post fresh.
        ledger_service.post_journal(
            db,
            journal_type="split_allocation",
            entries=[
                ledger_service.JournalEntrySpec(available.id, "debit", allocation.planned_amount_minor),
                ledger_service.JournalEntrySpec(payable.id, "credit", allocation.planned_amount_minor),
            ],
            status="posted",
            execution_id=allocation.execution_id,
            transaction_id=transaction.id,
            idempotency_key=f"alloc:{allocation.id}:posted",
        )


def _reverse_beneficiary(
    db: Session,
    *,
    allocation: ExecutionAllocation,
    transaction: Transaction,
    attempt: PaymentAttempt,
    result: PaymentTransferResult,
) -> None:
    """Compensate a previously settled payout when HePaid reports a reversal."""
    attempt.status = "failed"
    attempt.provider_reference = result.provider_reference or attempt.provider_reference
    attempt.provider_status = "reversed"
    attempt.failure_code = "TRANSFER_REVERSED"
    allocation.status = "failed"
    allocation.failure_code = "TRANSFER_REVERSED"
    transaction.status = "failed"
    journal = _allocation_journal(db, transaction.id)
    if journal is not None and journal.status == "posted":
        ledger_service.reverse_journal(db, journal)
    elif journal is not None and journal.status == "draft":
        ledger_service.void_journal(db, journal)


def _fail_beneficiary(
    db: Session,
    *,
    allocation: ExecutionAllocation,
    transaction: Transaction,
    attempt: PaymentAttempt,
    result: PaymentTransferResult,
) -> None:
    attempt.status = "failed"
    attempt.provider_reference = result.provider_reference or attempt.provider_reference
    attempt.provider_status = result.status
    attempt.failure_code = result.failure_code or "PROVIDER_ERROR"
    allocation.status = "failed"
    allocation.failure_code = result.failure_code or "PROVIDER_ERROR"
    transaction.status = "failed"
    journal = _allocation_journal(db, transaction.id)
    if journal is not None and journal.status == "draft":
        ledger_service.void_journal(db, journal)


def _find_transaction(db: Session, allocation: ExecutionAllocation) -> Transaction | None:
    rule = db.get(SplitRule, allocation.split_rule_id) if allocation.split_rule_id else None
    return db.scalar(
        select(Transaction).where(
            Transaction.execution_id == allocation.execution_id,
            Transaction.type == "split_allocation",
            Transaction.amount_minor == allocation.planned_amount_minor,
            Transaction.description == (rule.name if rule else None),
        )
    )


def apply_payment_result(
    db: Session, attempt: PaymentAttempt, result: PaymentTransferResult
) -> bool:
    """Apply a provider outcome (webhook/reconciliation) to an attempt's allocation."""
    if attempt.execution_allocation_id is None:
        return False
    allocation = db.get(ExecutionAllocation, attempt.execution_allocation_id)
    execution = db.get(SplitExecution, allocation.execution_id) if allocation else None
    if allocation is None or execution is None:
        return False
    transaction = _find_transaction(db, allocation)
    if transaction is None:
        return False
    if result.status == "success":
        _settle_beneficiary_success(
            db, allocation=allocation, transaction=transaction, attempt=attempt,
            result=result, user_id=execution.user_id, currency=execution.currency,
        )
    elif result.status == "reversed":
        _reverse_beneficiary(
            db, allocation=allocation, transaction=transaction, attempt=attempt, result=result
        )
    elif result.status == "failed":
        _fail_beneficiary(
            db, allocation=allocation, transaction=transaction, attempt=attempt, result=result
        )
    else:
        attempt.provider_status = result.status
        attempt.provider_reference = result.provider_reference or attempt.provider_reference
    statuses = [
        a.status for a in db.scalars(
            select(ExecutionAllocation).where(ExecutionAllocation.execution_id == execution.id)
        ).all()
    ]
    execution.status = _aggregate(statuses)
    db.flush()
    return True


def _destination_payload(db: Session, allocation: ExecutionAllocation) -> dict:
    beneficiary = db.get(Beneficiary, allocation.destination_id)
    if beneficiary is None or not beneficiary.protected_destination_reference:
        return {}
    payload = decrypt_details(beneficiary.protected_destination_reference)
    payload.setdefault("name", beneficiary.display_name)
    return payload


def _submit_provider_transfer(
    db: Session,
    provider: PaymentProvider,
    *,
    allocation: ExecutionAllocation,
    attempt: PaymentAttempt,
    amount_minor: int,
    currency: str,
) -> PaymentTransferResult:
    """Persist the deterministic provider reference before sending the payout."""
    destination = _destination_payload(db, allocation)
    prepare_reference = getattr(provider, "transfer_reference", None)
    if callable(prepare_reference):
        attempt.provider_reference = prepare_reference(attempt.idempotency_key or "")
        db.commit()

    return provider.create_transfer(
        idempotency_key=attempt.idempotency_key or "",
        amount_minor=amount_minor,
        currency=currency,
        destination=destination,
    )


def execute_split(
    db: Session,
    user: User,
    *,
    income_event_id: uuid.UUID,
    idempotency_key: str,
    expected_total_allocated_minor: int | None = None,
    expected_remaining_minor: int | None = None,
    provider: PaymentProvider | None = None,
) -> tuple[SplitExecution, bool]:
    """Run (or replay) one income event's split. Returns (execution, replayed)."""
    existing = db.scalar(
        select(SplitExecution).where(
            SplitExecution.user_id == user.id,
            SplitExecution.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return existing, True

    event = db.scalar(
        select(IncomeEvent).where(
            IncomeEvent.id == income_event_id, IncomeEvent.user_id == user.id
        )
    )
    if event is None:
        raise ApiError(404, "NOT_FOUND", "Income event not found.")

    rules = db.scalars(
        select(SplitRule)
        .where(SplitRule.user_id == user.id, SplitRule.is_active.is_(True))
        .order_by(SplitRule.priority, SplitRule.created_at, SplitRule.id)
    ).all()
    try:
        plan = plan_split(
            income_amount_minor=event.amount_minor, rules=_rule_inputs(list(rules))
        )
    except OverAllocationError:
        raise ApiError(422, "OVER_ALLOCATION", "Planned allocations exceed the income amount.")

    if expected_total_allocated_minor is not None or expected_remaining_minor is not None:
        if (
            expected_total_allocated_minor != plan.total_allocated_minor
            or expected_remaining_minor != plan.remaining_minor
        ):
            raise ApiError(
                409, "PLAN_CHANGED",
                "The split plan changed since preview; re-preview and re-confirm.",
            )

    rules_by_id = {str(r.id): r for r in rules}
    beneficiary_total = sum(
        a.amount_minor for a in plan.allocations
        if rules_by_id[a.rule_id].destination_type == "beneficiary"
    )
    tier_limit, _tier = _tier_limit_minor(db, user)
    if beneficiary_total > 0:
        from app.models import KycVerification

        latest = db.scalar(
            select(KycVerification.status)
            .where(KycVerification.user_id == user.id)
            .order_by(KycVerification.created_at.desc())
            .limit(1)
        )
        if latest != "approved":
            raise ApiError(403, "KYC_REQUIRED", "Complete identity verification before disbursement.")
        if beneficiary_total > tier_limit:
            raise ApiError(422, "TIER_LIMIT_EXCEEDED", "Planned disbursements exceed your verification-tier limit.")
        if provider is None:
            raise ApiError(502, "PROVIDER_ERROR", "Payment provider is not configured.")

    if db.scalar(
        select(SplitExecution).where(
            SplitExecution.user_id == user.id,
            SplitExecution.pay_cycle_key == event.pay_cycle_key,
        )
    ) is not None:
        raise ApiError(409, "DUPLICATE_EXECUTION", "This pay cycle has already been executed.")

    execution = SplitExecution(
        user_id=user.id,
        income_event_id=event.id,
        pay_cycle_key=event.pay_cycle_key,
        idempotency_key=idempotency_key,
        status="pending",
        total_income_minor=event.amount_minor,
        total_allocated_minor=plan.total_allocated_minor,
        remaining_minor=plan.remaining_minor,
        currency=event.currency,
    )
    db.add(execution)
    db.flush()

    request_hash = hashlib.sha256(
        json.dumps(
            {"income_event_id": str(event.id), "key": idempotency_key},
            sort_keys=True,
        ).encode()
    ).hexdigest()
    db.add(
        IdempotencyRecord(
            user_id=user.id,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_reference=str(execution.id),
        )
    )

    pending_provider_calls: list[tuple[ExecutionAllocation, Transaction, PaymentAttempt]] = []
    available = ledger_service.ensure_user_available_account(db, user.id, event.currency)

    for planned in plan.allocations:
        rule = rules_by_id[planned.rule_id]
        transaction = Transaction(
            user_id=user.id,
            execution_id=execution.id,
            type="split_allocation",
            amount_minor=planned.amount_minor,
            currency=event.currency,
            status="pending",
            description=planned.label,
        )
        db.add(transaction)
        db.flush()
        allocation = ExecutionAllocation(
            execution_id=execution.id,
            split_rule_id=rule.id,
            destination_type=rule.destination_type,
            destination_id=rule.destination_id,
            planned_amount_minor=planned.amount_minor,
            status="pending",
        )
        db.add(allocation)
        db.flush()

        if rule.destination_type == "wallet":
            from app.models import Wallet

            wallet = db.get(Wallet, rule.destination_id)
            wallet_account = ledger_service.ensure_wallet_account(db, wallet)
            ledger_service.post_journal(
                db,
                journal_type="split_allocation",
                entries=[
                    ledger_service.JournalEntrySpec(available.id, "debit", planned.amount_minor, event.currency),
                    ledger_service.JournalEntrySpec(wallet_account.id, "credit", planned.amount_minor, event.currency),
                ],
                status="posted",
                execution_id=execution.id,
                transaction_id=transaction.id,
                idempotency_key=f"alloc:{allocation.id}:posted",
            )
            allocation.status = "success"
            allocation.actual_amount_minor = planned.amount_minor
            transaction.status = "success"
        else:
            payable = ledger_service.ensure_system_account(db, "system:provider_payable", event.currency)
            ledger_service.post_journal(
                db,
                journal_type="split_allocation",
                entries=[
                    ledger_service.JournalEntrySpec(available.id, "debit", planned.amount_minor, event.currency),
                    ledger_service.JournalEntrySpec(payable.id, "credit", planned.amount_minor, event.currency),
                ],
                status="draft",
                execution_id=execution.id,
                transaction_id=transaction.id,
            )
            attempt = PaymentAttempt(
                execution_allocation_id=allocation.id,
                provider=getattr(provider, "name", "unknown"),
                idempotency_key=f"{provider_idempotency_key(execution.id, allocation.id)}:attempt:1",
                amount_minor=planned.amount_minor,
                currency=event.currency,
                status="pending",
                attempt_number=1,
            )
            db.add(attempt)
            db.flush()
            pending_provider_calls.append((allocation, transaction, attempt))

    audit(
        db, "execution.created", user_id=user.id, entity_type="execution",
        entity_id=execution.id, metadata={"pay_cycle_key": event.pay_cycle_key},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "DUPLICATE_EXECUTION", "This pay cycle has already been executed.")

    # Provider submission happens after commit; every attempt is persisted first.
    assert provider is not None or not pending_provider_calls
    for allocation, transaction, attempt in pending_provider_calls:
        try:
            result = _submit_provider_transfer(
                db, provider, allocation=allocation, attempt=attempt,
                amount_minor=allocation.planned_amount_minor,
                currency=execution.currency,
            )
        except Exception:
            logger.exception("provider_transfer_failed allocation=%s", allocation.id)
            result = PaymentTransferResult(status="failed", failure_code="PROVIDER_ERROR")
        if result.status == "success":
            _settle_beneficiary_success(
                db, allocation=allocation, transaction=transaction, attempt=attempt,
                result=result, user_id=user.id, currency=execution.currency,
            )
        elif result.status == "reversed":
            _reverse_beneficiary(
                db, allocation=allocation, transaction=transaction, attempt=attempt, result=result
            )
        elif result.status in {"pending", "not_found"}:
            attempt.provider_status = result.status
            attempt.failure_code = result.failure_code
            attempt.provider_reference = result.provider_reference or attempt.provider_reference
        else:
            _fail_beneficiary(
                db, allocation=allocation, transaction=transaction, attempt=attempt, result=result
            )

    statuses = [
        a.status for a in db.scalars(
            select(ExecutionAllocation).where(ExecutionAllocation.execution_id == execution.id)
        ).all()
    ]
    execution.status = _aggregate(statuses)
    db.commit()
    _notify_outcome(db, user, execution)
    db.commit()
    db.refresh(execution)
    return execution, False


def retry_failed_allocations(
    db: Session,
    user: User,
    *,
    execution_id: uuid.UUID,
    provider: PaymentProvider | None,
) -> SplitExecution:
    execution = db.scalar(
        select(SplitExecution).where(
            SplitExecution.id == execution_id, SplitExecution.user_id == user.id
        )
    )
    if execution is None:
        raise ApiError(404, "NOT_FOUND", "Execution not found.")
    failed = db.scalars(
        select(ExecutionAllocation).where(
            ExecutionAllocation.execution_id == execution.id,
            ExecutionAllocation.status == "failed",
            ExecutionAllocation.destination_type == "beneficiary",
        )
    ).all()
    if failed and provider is None:
        raise ApiError(502, "PROVIDER_ERROR", "Payment provider is not configured.")

    for allocation in failed:
        transaction = _find_transaction(db, allocation)
        last_attempt = db.scalar(
            select(PaymentAttempt)
            .where(PaymentAttempt.execution_allocation_id == allocation.id)
            .order_by(PaymentAttempt.attempt_number.desc())
            .limit(1)
        )
        result: PaymentTransferResult | None = None
        retry_same_attempt = False
        if last_attempt is not None and last_attempt.provider_reference:
            checked = provider.get_transaction_status(last_attempt.provider_reference)  # type: ignore[union-attr]
            if checked.status == "success":
                result = checked  # already paid at provider: settle, do not resubmit
            elif checked.status == "pending":
                continue  # still in flight at provider; leave for reconciliation
            elif checked.status == "reversed":
                result = checked  # reversal is terminal; do not submit another payout
            elif checked.status == "not_found":
                # Safe replay: reuse this attempt's exact reference/idempotency key.
                attempt = last_attempt
                attempt.status = "pending"
                attempt.failure_code = None
                allocation.status = "pending"
                allocation.failure_code = None
                if transaction is not None:
                    transaction.status = "pending"
                retry_same_attempt = True
        if not retry_same_attempt:
            attempt_number = (last_attempt.attempt_number + 1) if last_attempt else 1
            attempt = PaymentAttempt(
                execution_allocation_id=allocation.id,
                provider=getattr(provider, "name", "unknown"),
                idempotency_key=(
                    f"{provider_idempotency_key(execution.id, allocation.id)}:attempt:{attempt_number}"
                ),
                amount_minor=allocation.planned_amount_minor,
                currency=execution.currency,
                status="pending",
                attempt_number=attempt_number,
            )
            db.add(attempt)
            db.flush()
        if result is None:
            try:
                result = _submit_provider_transfer(
                    db, provider, allocation=allocation, attempt=attempt,
                    amount_minor=allocation.planned_amount_minor,
                    currency=execution.currency,
                )
            except Exception:
                logger.exception("provider_retry_failed allocation=%s", allocation.id)
                result = PaymentTransferResult(status="failed", failure_code="PROVIDER_ERROR")
        if transaction is None:
            continue
        if result.status == "success":
            _settle_beneficiary_success(
                db, allocation=allocation, transaction=transaction, attempt=attempt,
                result=result, user_id=user.id, currency=execution.currency,
            )
        elif result.status == "reversed":
            _reverse_beneficiary(
                db, allocation=allocation, transaction=transaction, attempt=attempt, result=result
            )
        elif result.status in {"pending", "not_found"}:
            attempt.provider_status = result.status
            attempt.failure_code = result.failure_code
            attempt.provider_reference = result.provider_reference or attempt.provider_reference
        else:
            _fail_beneficiary(
                db, allocation=allocation, transaction=transaction, attempt=attempt, result=result
            )

    statuses = [
        a.status for a in db.scalars(
            select(ExecutionAllocation).where(ExecutionAllocation.execution_id == execution.id)
        ).all()
    ]
    execution.status = _aggregate(statuses)
    audit(db, "execution.retry", user_id=user.id, entity_type="execution", entity_id=execution.id)
    db.commit()
    _notify_outcome(db, user, execution)
    db.commit()
    db.refresh(execution)
    return execution
