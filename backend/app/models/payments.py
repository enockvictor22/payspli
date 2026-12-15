"""Payment attempts and user-facing transactions (Database-Design.md §3)."""

import uuid
from datetime import datetime

from sqlalchemy import CHAR, BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Text, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'success', 'failed')",
            name="payment_attempts_status_check",
        ),
        CheckConstraint("amount_minor > 0", name="payment_attempts_amount_positive"),
        CheckConstraint(
            "attempt_number > 0", name="payment_attempts_number_positive"
        ),
        Index("payment_attempts_allocation_idx", "execution_allocation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    execution_allocation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("execution_allocations.id", ondelete="SET NULL")
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(Text, unique=True)
    idempotency_key: Mapped[str | None] = mapped_column(Text, unique=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="NGN")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    attempt_number: Mapped[int] = mapped_column(
        nullable=False, default=1, server_default="1"
    )
    failure_code: Mapped[str | None] = mapped_column(Text)
    provider_status: Mapped[str | None] = mapped_column(Text)
    reconciled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Transaction(Base):
    """User-facing projection of executions/payment attempts; never edited alone."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'success', 'failed', 'retrying')",
            name="transactions_status_check",
        ),
        CheckConstraint(
            "amount_minor >= 0", name="transactions_amount_nonnegative"
        ),
        Index("transactions_user_created_idx", "user_id", text("created_at DESC")),
        Index("transactions_allocation_id_idx", "execution_allocation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    execution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("split_executions.id", ondelete="SET NULL")
    )
    execution_allocation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("execution_allocations.id", ondelete="SET NULL")
    )
    payment_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("payment_attempts.id", ondelete="SET NULL")
    )
    type: Mapped[str] = mapped_column(Text, nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="NGN")
    status: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
