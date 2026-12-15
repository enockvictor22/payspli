"""Income sources and income events (Database-Design.md §3)."""

import uuid
from datetime import datetime

from sqlalchemy import CHAR, BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, JSON, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class IncomeSource(Base):
    __tablename__ = "income_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    external_reference: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class HePaidVirtualAccount(Base):
    """HePaid DVA registry; identity numbers are passed through, never stored."""

    __tablename__ = "hepaid_virtual_accounts"
    __table_args__ = (
        UniqueConstraint("user_id", name="hepaid_virtual_accounts_user_key"),
        CheckConstraint(
            "status IN ('provisioning', 'active', 'failed', 'inactive')",
            name="hepaid_virtual_accounts_status_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    income_source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("income_sources.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    provider_reference: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    provider_account_id: Mapped[str | None] = mapped_column(Text, unique=True)
    account_name: Mapped[str | None] = mapped_column(Text)
    accounts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="NGN")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="provisioning")
    identity_type: Mapped[str | None] = mapped_column(Text)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class IncomeEvent(Base):
    __tablename__ = "income_events"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="income_events_amount_positive"),
        Index("income_events_user_received_idx", "user_id", text("received_at DESC")),
        Index("income_events_user_cycle_idx", "user_id", "pay_cycle_key"),
        Index(
            "income_events_external_reference_unique_idx",
            "external_reference",
            unique=True,
            postgresql_where=text("external_reference IS NOT NULL"),
            sqlite_where=text("external_reference IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    pay_cycle_key: Mapped[str] = mapped_column(Text, nullable=False)
    income_source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("income_sources.id", ondelete="SET NULL")
    )
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="NGN")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="recorded")
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    external_reference: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
