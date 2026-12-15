"""Dashboard, transactions, receipts/statements, notifications (Phase 8)."""

import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.database import get_db
from app.models import (
    ExecutionAllocation,
    IncomeEvent,
    KycVerification,
    Notification,
    SplitExecution,
    SplitRule,
    Transaction,
    User,
    Wallet,
)
from app.schemas.core import (
    DashboardSummary,
    NotificationList,
    NotificationPublic,
    TransactionList,
    TransactionPublic,
    WalletBalancePublic,
)
from app.security.dependencies import get_current_user
from app.services import documents, ledger_service, split_rule_service
from app.services.pagination import paginate

router = APIRouter(tags=["operations"])


def _next_split_date(user: User) -> str:
    local = datetime.now(timezone.utc).astimezone(ZoneInfo(user.timezone)).date()
    if local.day <= user.pay_day:
        return date(local.year, local.month, user.pay_day).isoformat()
    year, month = local.year, local.month + 1
    if month == 13:
        month, year = 1, year + 1
    return date(year, month, user.pay_day).isoformat()


@router.get("/dashboard/summary", response_model=DashboardSummary)
def dashboard_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    available = ledger_service.ensure_user_available_account(db, user.id)
    wallets = db.scalars(select(Wallet).where(Wallet.user_id == user.id)).all()
    wallet_accounts = [ledger_service.ensure_wallet_account(db, wallet) for wallet in wallets]
    if db.new:
        db.commit()
    wallet_balances = [
        WalletBalancePublic(
            wallet_id=wallet.id,
            name=wallet.name,
            currency=wallet.currency,
            balance_minor=ledger_service.get_posted_balance(db, account.id, wallet.currency),
        )
        for wallet, account in zip(wallets, wallet_accounts)
    ]
    latest_kyc = db.scalar(
        select(KycVerification.status)
        .where(KycVerification.user_id == user.id)
        .order_by(KycVerification.created_at.desc())
        .limit(1)
    )
    recent = db.scalars(
        select(Transaction)
        .where(Transaction.user_id == user.id)
        .order_by(Transaction.created_at.desc())
        .limit(5)
    ).all()

    latest_event = db.scalar(
        select(IncomeEvent)
        .where(IncomeEvent.user_id == user.id)
        .order_by(IncomeEvent.received_at.desc())
        .limit(1)
    )
    salary = None
    total_allocated = 0
    breakdown = []
    if latest_event is not None:
        salary = {
            "amount_minor": latest_event.amount_minor,
            "currency": latest_event.currency,
            "received_at": latest_event.received_at,
            "pay_cycle_key": latest_event.pay_cycle_key,
        }
        latest_execution = db.scalar(
            select(SplitExecution)
            .where(
                SplitExecution.user_id == user.id,
                SplitExecution.income_event_id == latest_event.id,
            )
            .order_by(SplitExecution.created_at.desc())
            .limit(1)
        )
        if latest_execution is None:
            latest_execution = db.scalar(
                select(SplitExecution)
                .where(
                    SplitExecution.user_id == user.id,
                    SplitExecution.pay_cycle_key == latest_event.pay_cycle_key,
                )
                .order_by(SplitExecution.created_at.desc())
                .limit(1)
            )
        rules_by_id = {
            r.id: r
            for r in db.scalars(
                select(SplitRule).where(SplitRule.user_id == user.id)
            ).all()
        }
        if latest_execution is not None:
            total_allocated = latest_execution.total_allocated_minor
            allocs = db.scalars(
                select(ExecutionAllocation)
                .where(ExecutionAllocation.execution_id == latest_execution.id)
                .order_by(ExecutionAllocation.created_at, ExecutionAllocation.id)
            ).all()
            for alloc in allocs:
                rule = rules_by_id.get(alloc.split_rule_id) if alloc.split_rule_id else None
                breakdown.append(
                    {
                        "label": rule.name if rule else "Allocation",
                        "amount_minor": alloc.actual_amount_minor
                        if alloc.actual_amount_minor is not None
                        else alloc.planned_amount_minor,
                        "destination_type": alloc.destination_type,
                        "destination_id": alloc.destination_id,
                    }
                )
        else:
            try:
                plan = split_rule_service.preview_split(
                    db, user,
                    income_amount_minor=latest_event.amount_minor,
                    currency=latest_event.currency,
                )
                total_allocated = plan["total_allocated_minor"]
                rules_by_str = {str(rid): r for rid, r in rules_by_id.items()}
                for item in plan["allocations"]:
                    rule = rules_by_str.get(item["rule_id"])
                    breakdown.append(
                        {
                            "label": item["label"],
                            "amount_minor": item["amount_minor"],
                            "destination_type": rule.destination_type if rule else "wallet",
                            "destination_id": rule.destination_id if rule else user.id,
                        }
                    )
            except Exception:
                total_allocated = 0
                breakdown = []
    return DashboardSummary(
        available_balance_minor=ledger_service.get_posted_balance(db, available.id),
        pending_outgoing_minor=ledger_service.get_pending_outgoing(db, user.id),
        currency="NGN",
        wallets=wallet_balances,
        next_split_date=_next_split_date(user),
        kyc_status=latest_kyc or "not_started",
        kyc_tier="tier1_verified" if latest_kyc == "approved" else "tier0_unverified",
        recent_transactions=list(recent),
        salary=salary,
        total_allocated_minor=total_allocated,
        allocation_breakdown=breakdown,
    )


def _filtered_transactions(
    db: Session,
    user: User,
    *,
    status: str | None,
    date_from: datetime | None,
    date_to: datetime | None,
    search: str | None,
):
    stmt = select(Transaction).where(Transaction.user_id == user.id)
    if status:
        stmt = stmt.where(Transaction.status == status)
    if date_from:
        stmt = stmt.where(Transaction.created_at >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.created_at <= date_to)
    if search:
        stmt = stmt.where(Transaction.description.ilike(f"%{search}%"))
    return stmt.order_by(Transaction.created_at.desc())


@router.get("/transactions", response_model=TransactionList)
def list_transactions(
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = _filtered_transactions(
        db, user, status=status, date_from=date_from, date_to=date_to, search=search
    )
    rows, total = paginate(db, stmt, limit, offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


def _get_transaction(db: Session, user: User, transaction_id: str) -> Transaction:
    try:
        parsed = uuid.UUID(transaction_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Transaction not found.")
    transaction = db.scalar(
        select(Transaction).where(
            Transaction.id == parsed, Transaction.user_id == user.id
        )
    )
    if transaction is None:
        raise ApiError(404, "NOT_FOUND", "Transaction not found.")
    return transaction


def _row(transaction: Transaction) -> dict:
    return {
        "id": str(transaction.id),
        "created_at": transaction.created_at.isoformat() if transaction.created_at else "",
        "type": transaction.type,
        "description": transaction.description or "",
        "amount_minor": transaction.amount_minor,
        "currency": transaction.currency,
        "status": transaction.status,
    }


@router.get("/transactions/{transaction_id}", response_model=TransactionPublic)
def get_transaction(
    transaction_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_transaction(db, user, transaction_id)


@router.get("/transactions/{transaction_id}/receipt")
def download_receipt(
    transaction_id: str,
    format: str = Query("csv", pattern=r"^(csv|pdf)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    transaction = _get_transaction(db, user, transaction_id)
    row = _row(transaction)
    if format == "pdf":
        lines = [
            "PaySplit receipt",
            f"Transaction: {row['id']}",
            f"Date: {row['created_at']}",
            f"Description: {row['description']}",
            f"Amount: {row['amount_minor']} {row['currency']} (minor units)",
            f"Status: {row['status']}",
        ]
        return Response(
            documents.lines_to_pdf(lines),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="receipt-{transaction.id}.pdf"'},
        )
    return Response(
        documents.transactions_to_csv([row]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="receipt-{transaction.id}.csv"'},
    )


@router.get("/statements")
def download_statement(
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    format: str = Query("csv", pattern=r"^(csv|pdf)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = _filtered_transactions(
        db, user, status=None, date_from=date_from, date_to=date_to, search=None
    )
    rows = [_row(t) for t in db.scalars(stmt).all()]
    if format == "pdf":
        lines = ["PaySplit statement"]
        lines += [
            f"{r['created_at']}  {r['description']}  {r['amount_minor']} {r['currency']}  {r['status']}"
            for r in rows
        ]
        return Response(
            documents.lines_to_pdf(lines),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="statement.pdf"'},
        )
    return Response(
        documents.transactions_to_csv(rows),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="statement.csv"'},
    )


@router.get("/notifications", response_model=NotificationList)
def list_notifications(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
    )
    rows, total = paginate(db, stmt, limit, offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


@router.patch("/notifications/{notification_id}", response_model=NotificationPublic)
def mark_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        parsed = uuid.UUID(notification_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Notification not found.")
    notification = db.scalar(
        select(Notification).where(
            Notification.id == parsed, Notification.user_id == user.id
        )
    )
    if notification is None:
        raise ApiError(404, "NOT_FOUND", "Notification not found.")
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification
