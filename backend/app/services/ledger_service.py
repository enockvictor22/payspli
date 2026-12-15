"""Double-entry ledger primitives (docs/Database-Design.md §3A, §7).

Journals start `draft` and become `posted` only when their allocation
settles; balances derive from posted journals only. Callers own the
surrounding transaction (functions flush, routes/services commit).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import Account, LedgerEntry, LedgerJournal


@dataclass(frozen=True)
class JournalEntrySpec:
    account_id: uuid.UUID
    entry_side: str  # "debit" | "credit"
    amount_minor: int
    currency: str = "NGN"


def ensure_account(
    db: Session,
    *,
    owner_user_id: uuid.UUID | None,
    account_code: str,
    account_type: str,
    currency: str = "NGN",
) -> Account:
    account = db.scalar(
        select(Account).where(
            Account.owner_user_id.is_(owner_user_id)  # type: ignore[arg-type]
            if owner_user_id is None
            else Account.owner_user_id == owner_user_id,
            Account.account_code == account_code,
            Account.currency == currency,
        )
    )
    if account is None:
        account = Account(
            owner_user_id=owner_user_id,
            account_code=account_code,
            account_type=account_type,
            currency=currency,
        )
        db.add(account)
        db.flush()
    return account


def ensure_system_account(db: Session, account_code: str, currency: str = "NGN") -> Account:
    return ensure_account(
        db, owner_user_id=None, account_code=account_code, account_type="system", currency=currency
    )


def ensure_user_available_account(db: Session, user_id: uuid.UUID, currency: str = "NGN") -> Account:
    return ensure_account(
        db, owner_user_id=user_id, account_code="user:available", account_type="available", currency=currency
    )


def ensure_wallet_account(db: Session, wallet) -> Account:
    return ensure_account(
        db,
        owner_user_id=wallet.user_id,
        account_code=f"wallet:{wallet.id}",
        account_type="wallet",
        currency=wallet.currency,
    )


def _validate_balanced(entries: list[JournalEntrySpec]) -> str:
    if not entries:
        raise ValueError("journal needs at least one entry")
    currencies = {e.currency for e in entries}
    if len(currencies) != 1:
        raise ValueError("mixed currencies in one journal")
    for entry in entries:
        if entry.entry_side not in ("debit", "credit"):
            raise ValueError(f"invalid entry_side {entry.entry_side!r}")
        if entry.amount_minor <= 0:
            raise ValueError("entry amount_minor must be > 0")
    debits = sum(e.amount_minor for e in entries if e.entry_side == "debit")
    credits = sum(e.amount_minor for e in entries if e.entry_side == "credit")
    if debits != credits:
        raise ValueError(f"unbalanced journal: debits {debits} != credits {credits}")
    return next(iter(currencies))


def post_journal(
    db: Session,
    *,
    journal_type: str,
    entries: list[JournalEntrySpec],
    status: str = "posted",
    execution_id: uuid.UUID | None = None,
    transaction_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
) -> LedgerJournal:
    """Create a journal + entries. `draft` journals do not affect balances."""
    if status not in ("draft", "posted"):
        raise ValueError("post_journal creates draft or posted journals only")
    _validate_balanced(entries)
    journal = LedgerJournal(
        execution_id=execution_id,
        transaction_id=transaction_id,
        journal_type=journal_type,
        status=status,
        idempotency_key=idempotency_key,
        posted_at=datetime.now(timezone.utc) if status == "posted" else None,
    )
    db.add(journal)
    db.flush()
    for entry in entries:
        db.add(
            LedgerEntry(
                journal_id=journal.id,
                account_id=entry.account_id,
                entry_side=entry.entry_side,
                amount_minor=entry.amount_minor,
                currency=entry.currency,
            )
        )
    db.flush()
    return journal


def mark_journal_posted(db: Session, journal: LedgerJournal) -> None:
    if journal.status != "draft":
        raise ValueError(f"only draft journals can post (got {journal.status!r})")
    journal.status = "posted"
    journal.posted_at = datetime.now(timezone.utc)
    db.flush()


def void_journal(db: Session, journal: LedgerJournal) -> None:
    if journal.status != "draft":
        raise ValueError(f"only draft journals can be voided (got {journal.status!r})")
    journal.status = "void"
    db.flush()


def reverse_journal(db: Session, original: LedgerJournal) -> LedgerJournal:
    """Compensating journal with flipped sides; original becomes `reversed`."""
    if original.status != "posted":
        raise ValueError(f"only posted journals can be reversed (got {original.status!r})")
    entries = db.scalars(
        select(LedgerEntry).where(LedgerEntry.journal_id == original.id)
    ).all()
    flipped = [
        JournalEntrySpec(
            account_id=e.account_id,
            entry_side="credit" if e.entry_side == "debit" else "debit",
            amount_minor=e.amount_minor,
            currency=e.currency,
        )
        for e in entries
    ]
    reversal = post_journal(
        db,
        journal_type=f"{original.journal_type}_reversal",
        entries=flipped,
        execution_id=original.execution_id,
        transaction_id=original.transaction_id,
        idempotency_key=f"reverse:{original.id}",
    )
    original.status = "reversed"
    db.flush()
    return reversal


def record_income_recognition(db: Session, user_id: uuid.UUID, event) -> LedgerJournal:
    """Dr system:clearing / Cr user:available. Idempotent per income event."""
    existing = db.scalar(
        select(LedgerJournal).where(
            LedgerJournal.idempotency_key == f"income:{event.id}"
        )
    )
    if existing is not None:
        return existing
    clearing = ensure_system_account(db, "system:clearing", event.currency)
    available = ensure_user_available_account(db, user_id, event.currency)
    return post_journal(
        db,
        journal_type="income_recognition",
        entries=[
            JournalEntrySpec(clearing.id, "debit", event.amount_minor, event.currency),
            JournalEntrySpec(available.id, "credit", event.amount_minor, event.currency),
        ],
        idempotency_key=f"income:{event.id}",
    )


def get_posted_balance(db: Session, account_id: uuid.UUID, currency: str = "NGN") -> int:
    """Credits minus debits over posted *and reversed* journals (Database-Design §3A).

    A reversed journal's entries still count alongside its compensating
    reversal journal, so the pair nets to zero; drafts/voids never count.
    """
    total = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    LedgerEntry.amount_minor
                    * case(
                        (LedgerEntry.entry_side == "credit", 1),
                        else_=-1,
                    )
                ),
                0,
            )
        )
        .join(LedgerJournal, LedgerJournal.id == LedgerEntry.journal_id)
        .where(
            LedgerEntry.account_id == account_id,
            LedgerEntry.currency == currency,
            LedgerJournal.status.in_(["posted", "reversed"]),
        )
    )
    return int(total or 0)


def get_pending_outgoing(db: Session, user_id: uuid.UUID, currency: str = "NGN") -> int:
    """Amount reserved by draft journals debiting the user's available account."""
    available = db.scalar(
        select(Account).where(
            Account.owner_user_id == user_id,
            Account.account_code == "user:available",
            Account.currency == currency,
        )
    )
    if available is None:
        return 0
    total = db.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount_minor), 0))
        .join(LedgerJournal, LedgerJournal.id == LedgerEntry.journal_id)
        .where(
            LedgerEntry.account_id == available.id,
            LedgerEntry.entry_side == "debit",
            LedgerEntry.currency == currency,
            LedgerJournal.status == "draft",
        )
    )
    return int(total or 0)
