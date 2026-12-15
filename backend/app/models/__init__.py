"""SQLAlchemy models — mirror of database/schema.sql and docs/Database-Design.md.

Importing this package registers every table on Base.metadata (required for
Alembic autogenerate and metadata.create_all in tests).
"""

from app.models.destinations import Beneficiary, Wallet
from app.models.income import HePaidVirtualAccount, IncomeEvent, IncomeSource
from app.models.ledger import Account, LedgerEntry, LedgerJournal
from app.models.ops import AuditLog, IdempotencyRecord, Notification, WebhookEvent
from app.models.payments import PaymentAttempt, Transaction
from app.models.splits import ExecutionAllocation, SplitExecution, SplitRule
from app.models.user import AuthSession, OtpChallenge, User
from app.models.verification import KycVerification

__all__ = [
    "Account",
    "AuditLog",
    "AuthSession",
    "Beneficiary",
    "ExecutionAllocation",
    "IdempotencyRecord",
    "IncomeEvent",
    "IncomeSource",
    "HePaidVirtualAccount",
    "KycVerification",
    "LedgerEntry",
    "LedgerJournal",
    "Notification",
    "OtpChallenge",
    "PaymentAttempt",
    "SplitExecution",
    "SplitRule",
    "Transaction",
    "User",
    "Wallet",
    "WebhookEvent",
]
