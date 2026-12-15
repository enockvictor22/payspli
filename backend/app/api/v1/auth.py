"""Auth endpoints (docs/API-Documentation.md §2)."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import get_settings
from app.database import get_db
from app.integrations.email.sender import send_email
from app.models import AuthSession, User
from app.schemas.auth import (
    EmailVerifyRequest,
    ForgotPasswordRequest,
    LoginRequest,
    OtpRequest,
    OtpVerifyRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionPublic,
    TokenResponse,
    UserPublic,
)
from app.security.dependencies import get_current_user
from app.security.rate_limit import limiter
from app.security.tokens import hash_refresh_token
from app.services import auth_service, otp_service
from app.services.audit import audit
from app.services.notifications_service import notify

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "refresh_token"


def _set_refresh_cookie(response: Response, raw_refresh: str) -> None:
    settings = get_settings()
    response.set_cookie(
        REFRESH_COOKIE,
        raw_refresh,
        httponly=True,
        secure=settings.environment == "production" or settings.cookie_samesite == "none",
        samesite=settings.cookie_samesite,
        path="/api/v1/auth",
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
    )


def _token_response(response: Response, access_token: str, raw_refresh: str) -> TokenResponse:
    settings = get_settings()
    _set_refresh_cookie(response, raw_refresh)
    return TokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


def _send_token_email(to: str, subject: str, intro: str, link_path: str, token: str) -> None:
    frontend = get_settings().frontend_base_url.rstrip("/")
    send_email(
        to,
        subject,
        f"{intro}\n\n{frontend}{link_path}?token={token}\n\n"
        "If you did not request this, you can ignore this email.",
    )


@router.post("/register", response_model=UserPublic, status_code=201)
@limiter.limit("20/minute")
def register(
    request: Request,
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user, token = auth_service.register_user(
        db, full_name=payload.full_name, email=payload.email, password=payload.password
    )
    _send_token_email(
        user.email, "Verify your PaySplit email", "Welcome to PaySplit — verify your email:",
        "/verify-email", token,
    )
    return user


@router.post("/login", response_model=TokenResponse)
@limiter.limit("30/minute")
def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = auth_service.authenticate(db, email=payload.email, password=payload.password)
    audit(db, "auth.login", user_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    access, raw_refresh, _ = auth_service.issue_tokens(db, user)
    notify(
        db, user,
        type="security_new_login",
        title="New sign-in",
        body="A new sign-in occurred on your PaySplit account. If this was not you, revoke the session in Settings.",
        email_subject="New PaySplit sign-in",
        email_text="A new sign-in occurred on your PaySplit account. If this was not you, sign in and revoke the session in Settings.",
    )
    db.commit()
    return _token_response(response, access, raw_refresh)


@router.post("/otp/request", status_code=202)
@limiter.limit("10/minute")
def request_otp(request: Request, payload: OtpRequest, db: Session = Depends(get_db)):
    issued = otp_service.request_otp(db, payload.email)
    if issued is not None:
        user, code = issued
        send_email(
            user.email,
            "Your PaySplit sign-in code",
            f"Your one-time sign-in code is {code}. It expires in 10 minutes.",
        )
    return {"status": "ok"}


@router.post("/otp/verify", response_model=TokenResponse)
@limiter.limit("20/minute")
def verify_otp(
    request: Request,
    payload: OtpVerifyRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    access, raw_refresh = otp_service.verify_otp(db, payload.email, payload.code)
    return _token_response(response, access, raw_refresh)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("60/minute")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise ApiError(401, "UNAUTHORIZED", "Refresh token required.")
    _, access, new_raw = auth_service.refresh_tokens(db, raw)
    return _token_response(response, access, new_raw)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        auth_service.revoke_session_by_token(db, raw)
    settings = get_settings()
    response.delete_cookie(
        REFRESH_COOKIE,
        path="/api/v1/auth",
        httponly=True,
        secure=settings.environment == "production" or settings.cookie_samesite == "none",
        samesite=settings.cookie_samesite,
    )
    response.status_code = 204
    return response


@router.get("/sessions", response_model=list[SessionPublic])
def list_sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_hash = ""
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        current_hash = hash_refresh_token(raw)
    sessions = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == user.id)
        .order_by(AuthSession.created_at.desc())
    ).all()
    return [
        SessionPublic(
            id=s.id,
            created_at=s.created_at,
            expires_at=s.expires_at,
            revoked_at=s.revoked_at,
            is_current=s.refresh_token_hash == current_hash,
        )
        for s in sessions
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import uuid

    try:
        parsed = uuid.UUID(session_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Session not found.")
    auth_service.revoke_session(db, user, parsed)
    return Response(status_code=204)


@router.post("/email/verify", response_model=UserPublic)
@limiter.limit("20/minute")
def verify_email(
    request: Request, payload: EmailVerifyRequest, db: Session = Depends(get_db)
):
    return auth_service.verify_email(db, payload.token)


@router.post("/email/resend-verification", status_code=202)
@limiter.limit("10/minute")
def resend_verification(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.email_verified_at is None:
        token = auth_service.resend_verification(db, user)
        _send_token_email(
            user.email, "Verify your PaySplit email", "Verify your email:", "/verify-email", token
        )
    return {"status": "ok"}


@router.post("/password/forgot", status_code=202)
@limiter.limit("10/minute")
def forgot_password(
    request: Request, payload: ForgotPasswordRequest, db: Session = Depends(get_db)
):
    token = auth_service.request_password_reset(db, payload.email)
    if token is not None:
        user = auth_service.get_user_by_email(db, payload.email)
        _send_token_email(
            user.email, "Reset your PaySplit password", "Reset your password:",
            "/reset-password", token,
        )
    return {"status": "ok"}


@router.post("/password/reset", status_code=204)
@limiter.limit("10/minute")
def reset_password(
    request: Request, payload: ResetPasswordRequest, db: Session = Depends(get_db)
):
    auth_service.reset_password(db, payload.token, payload.new_password)
    return Response(status_code=204)
