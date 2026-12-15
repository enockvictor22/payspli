"""Split rules, executions and per-rule allocations (Database-Design.md §3)."""

import uuid
from datetime import datetime

from sqlalchemy import CHAR, BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SplitRule(Base):
    __tablename__ = "split_rules"
    __table_args__ = (
        CheckConstraint(
            "destination_type IN ('wallet', 'beneficiary')",
            name="split_rules_destination_type_check",
        ),
        CheckConstraint(
            "allocation_type IN ('fixed', 'percentage')",
            name="split_rules_allocation_type_check",
        ),
        CheckConstraint(
            "fixed_amount_minor IS NULL OR fixed_amount_minor > 0",
            name="split_rules_fixed_positive",
        ),
        CheckConstraint(
            "percentage_basis_points IS NULL "
            "OR percentage_basis_points BETWEEN 1 AND 10000",
            name="split_rules_bps_range",
        ),
        CheckConstraint(
            "(allocation_type = 'fixed' AND fixed_amount_minor IS NOT NULL "
            "AND percentage_basis_points IS NULL) OR "
            "(allocation_type = 'percentage' AND percentage_basis_points IS NOT NULL "
            "AND fixed_amount_minor IS NULL)",
            name="split_rules_allocation_shape",
        ),
        Index("split_rules_user_priority_idx", "user_id", "priority"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    destination_type: Mapped[str] = mapped_column(Text, nullable=False)
    destination_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    allocation_type: Mapped[str] = mapped_column(Text, nullable=False)
    fixed_amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    percentage_basis_points: Mapped[int | None] = mapped_column()
    priority: Mapped[int] = mapped_column(nullable=False, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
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


class SplitExecution(Base):
    __tablename__ = "split_executions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'pending', 'partial', 'success', 'failed')",
            name="split_executions_status_check",
        ),
        CheckConstraint(
            "total_income_minor >= 0", name="split_executions_income_nonnegative"
        ),
        CheckConstraint(
            "total_allocated_minor >= 0",
            name="split_executions_allocated_nonnegative",
        ),
        CheckConstraint(
            "remaining_minor >= 0", name="split_executions_remaining_nonnegative"
        ),
        UniqueConstraint(
            "user_id", "pay_cycle_key", name="split_executions_user_cycle_key"
        ),
        UniqueConstraint(
            "user_id", "idempotency_key", name="split_executions_user_idempotency_key"
        ),
        Index("split_executions_user_created_idx", "user_id", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    income_event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("income_events.id", ondelete="RESTRICT"), nullable=False
    )
    pay_cycle_key: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    total_income_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_allocated_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )
    remaining_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="NGN")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ExecutionAllocation(Base):
    __tablename__ = "execution_allocations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'success', 'failed')",
            name="execution_allocations_status_check",
        ),
        CheckConstraint(
            "planned_amount_minor >= 0",
            name="execution_allocations_planned_nonnegative",
        ),
        CheckConstraint(
            "actual_amount_minor IS NULL OR actual_amount_minor >= 0",
            name="execution_allocations_actual_nonnegative",
        ),
        Index(
            "execution_allocations_execution_id_idx", "execution_id"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    execution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("split_executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    split_rule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("split_rules.id", ondelete="SET NULL")
    )
    destination_type: Mapped[str] = mapped_column(Text, nullable=False)
    destination_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    planned_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actual_amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    failure_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
