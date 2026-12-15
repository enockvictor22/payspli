"""Internal endpoints for the free external cron (not user-facing routes)."""

import hmac

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.database import get_db
from app.integrations.payments.factory import get_payment_provider
from app.security.rate_limit import limiter
from app.services import reconciliation_service, scheduler_service

router = APIRouter(prefix="/internal", tags=["internal"])


@router.post("/scheduler/tick")
@limiter.limit("30/minute")
def scheduler_tick(
    request: Request,
    x_scheduler_secret: str = Header(default=""),
    db: Session = Depends(get_db),
):
    expected = get_settings().scheduler_tick_secret
    if not expected:
        raise ApiError(503, "PROVIDER_ERROR", "Scheduler tick is not configured.")
    if not hmac.compare_digest(x_scheduler_secret, expected):
        raise ApiError(403, "FORBIDDEN", "Invalid scheduler secret.")
    provider = get_payment_provider()
    summary = scheduler_service.run_tick(db, provider=provider)
    if provider is not None:
        summary["reconciliation"] = reconciliation_service.run_reconciliation(db, provider)
    return summary
