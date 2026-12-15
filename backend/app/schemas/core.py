"""Schemas for wallets, beneficiaries, income, and split rules."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WalletCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")


class WalletUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    status: str | None = Field(default=None, pattern=r"^(active|inactive)$")


class WalletPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    currency: str
    status: str
    created_at: datetime
    updated_at: datetime


class BeneficiaryCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    beneficiary_type: str = Field(min_length=1, max_length=64)
    provider: str = Field(min_length=1, max_length=64)
    payout_details: dict[str, Any] = Field(min_length=1)


class BeneficiaryUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    beneficiary_type: str | None = Field(default=None, min_length=1, max_length=64)
    provider: str | None = Field(default=None, min_length=1, max_length=64)
    payout_details: dict[str, Any] | None = None
    status: str | None = Field(default=None, pattern=r"^(active|inactive)$")


class BeneficiaryPublic(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    beneficiary_type: str
    provider: str
    masked_destination: str
    status: str
    created_at: datetime
    updated_at: datetime


class IncomeSourceCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    external_reference: str | None = None


class IncomeSourcePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    provider: str
    display_name: str
    external_reference: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class SimulateIncomeRequest(BaseModel):
    amount_minor: int = Field(gt=0)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")
    income_source_id: uuid.UUID | None = None
    pay_cycle_key: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")

    @model_validator(mode="after")
    def _valid_month(self):
        if self.pay_cycle_key is not None:
            month = int(self.pay_cycle_key[5:7])
            if not 1 <= month <= 12:
                raise ValueError("pay_cycle_key month must be 01-12")
        return self


class IncomeEventPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    income_source_id: uuid.UUID | None
    pay_cycle_key: str
    amount_minor: int
    currency: str
    status: str
    received_at: datetime
    is_simulated: bool
    external_reference: str | None
    created_at: datetime


class SplitRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    destination_type: str = Field(pattern=r"^(wallet|beneficiary)$")
    destination_id: uuid.UUID
    allocation_type: str = Field(pattern=r"^(fixed|percentage)$")
    fixed_amount_minor: int | None = Field(default=None, gt=0)
    percentage_basis_points: int | None = Field(default=None, ge=1, le=10_000)
    priority: int = Field(default=0)
    is_active: bool = True

    @model_validator(mode="after")
    def _shape(self):
        if self.allocation_type == "fixed" and (
            self.fixed_amount_minor is None or self.percentage_basis_points is not None
        ):
            raise ValueError("fixed rules need fixed_amount_minor only")
        if self.allocation_type == "percentage" and (
            self.percentage_basis_points is None or self.fixed_amount_minor is not None
        ):
            raise ValueError("percentage rules need percentage_basis_points only")
        return self


class SplitRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    destination_type: str | None = Field(default=None, pattern=r"^(wallet|beneficiary)$")
    destination_id: uuid.UUID | None = None
    allocation_type: str | None = Field(default=None, pattern=r"^(fixed|percentage)$")
    fixed_amount_minor: int | None = Field(default=None, gt=0)
    percentage_basis_points: int | None = Field(default=None, ge=1, le=10_000)
    priority: int | None = None
    is_active: bool | None = None


class SplitRulePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    destination_type: str
    destination_id: uuid.UUID
    allocation_type: str
    fixed_amount_minor: int | None
    percentage_basis_points: int | None
    priority: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PreviewRequest(BaseModel):
    income_amount_minor: int = Field(ge=0)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")


class PreviewAllocation(BaseModel):
    rule_id: uuid.UUID
    label: str
    amount_minor: int


class PreviewResponse(BaseModel):
    currency: str
    income_amount_minor: int
    allocations: list[PreviewAllocation]
    total_allocated_minor: int
    remaining_minor: int


class WalletList(BaseModel):
    items: list[WalletPublic]
    total: int
    limit: int
    offset: int


class BeneficiaryList(BaseModel):
    items: list[BeneficiaryPublic]
    total: int
    limit: int
    offset: int


class IncomeSourceList(BaseModel):
    items: list[IncomeSourcePublic]
    total: int
    limit: int
    offset: int


class SplitRuleList(BaseModel):
    items: list[SplitRulePublic]
    total: int
    limit: int
    offset: int


class ExecutionCreate(BaseModel):
    income_event_id: uuid.UUID
    expected_total_allocated_minor: int | None = Field(default=None, ge=0)
    expected_remaining_minor: int | None = Field(default=None, ge=0)


class ExecutionAllocationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    split_rule_id: uuid.UUID | None
    destination_type: str
    destination_id: uuid.UUID
    planned_amount_minor: int
    actual_amount_minor: int | None
    status: str
    failure_code: str | None


class ExecutionPublic(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    income_event_id: uuid.UUID
    pay_cycle_key: str
    idempotency_key: str
    status: str
    total_income_minor: int
    total_allocated_minor: int
    remaining_minor: int
    currency: str
    created_at: datetime
    updated_at: datetime
    allocations: list[ExecutionAllocationPublic] = []


class ExecutionList(BaseModel):
    items: list[ExecutionPublic]
    total: int
    limit: int
    offset: int


class TransactionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    execution_id: uuid.UUID | None
    payment_attempt_id: uuid.UUID | None
    type: str
    description: str | None
    amount_minor: int
    currency: str
    status: str
    created_at: datetime


class TransactionList(BaseModel):
    items: list[TransactionPublic]
    total: int
    limit: int
    offset: int


class WalletBalancePublic(BaseModel):
    wallet_id: uuid.UUID
    name: str
    currency: str
    balance_minor: int


class SalarySummary(BaseModel):
    amount_minor: int
    currency: str
    received_at: datetime
    pay_cycle_key: str


class AllocationBreakdownItem(BaseModel):
    label: str
    amount_minor: int
    destination_type: str
    destination_id: uuid.UUID


class DashboardSummary(BaseModel):
    available_balance_minor: int
    pending_outgoing_minor: int
    currency: str
    wallets: list[WalletBalancePublic]
    next_split_date: str
    kyc_status: str
    kyc_tier: str
    recent_transactions: list[TransactionPublic]
    salary: SalarySummary | None = None
    total_allocated_minor: int = 0
    allocation_breakdown: list[AllocationBreakdownItem] = []


class NotificationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    type: str
    title: str
    body: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationPublic]
    total: int
    limit: int
    offset: int
