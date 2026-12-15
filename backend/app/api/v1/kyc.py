"""KYC session and status endpoints."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.database import get_db
from app.integrations.verification.router import get_verification_provider
from app.models import User
from app.security.dependencies import get_current_user
from app.security.rate_limit import limiter
from app.services import kyc_service

router = APIRouter(prefix="/kyc", tags=["kyc"])


@router.post("/sessions", status_code=201)
@limiter.limit("10/minute")
def start_kyc_session(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    provider = get_verification_provider(user.country_code or "NG")
    if provider is None:
        raise ApiError(502, "PROVIDER_ERROR", "Identity verification is not available for your region yet.")
    verification, redirect_url = kyc_service.start_verification(db, user, provider)
    settings = get_settings()
    # These are widget-only public identifiers. API and webhook secrets stay server-side.
    return {
        "id": str(verification.id),
        "provider": verification.provider,
        "provider_reference": verification.provider_reference,
        "status": verification.status,
        "redirect_url": redirect_url,
        "widget": {
            "app_id": settings.dojah_app_id,
            "public_key": settings.dojah_public_key or settings.dojah_api_key,
            "widget_id": settings.dojah_widget_id,
            "type": "custom",
        },
    }


@router.get("/status")
def kyc_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    provider = get_verification_provider(user.country_code or "NG")
    latest = kyc_service.refresh_status(db, user, provider)
    if latest is None:
        return {"status": "not_started", "provider": None, "provider_reference": None}
    return {
        "status": latest.status,
        "provider": latest.provider,
        "provider_reference": latest.provider_reference,
        "submitted_at": latest.submitted_at.isoformat() if latest.submitted_at else None,
        "verified_at": latest.verified_at.isoformat() if latest.verified_at else None,
    }
