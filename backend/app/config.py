"""Application settings, loaded from environment / `.env` (see `.env.example`)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ".env" (cwd) and "../.env" (repo root when run from backend/) are both
    # honoured, so the documented `cp .env.example .env` at the repo root
    # configures the backend regardless of the working directory.
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: str = "development"
    backend_port: int = 8000
    database_url: str = (
        "postgresql+psycopg://paysplit:change-me-local-only@localhost:5432/paysplit"
    )

    # Auth (frozen v1.1, docs/API-Documentation.md §2)
    jwt_secret_key: str = "change-me-to-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Comma-separated allowed CORS origins (narrow in production).
    cors_origins: str = "http://localhost:5173"

    # Tiered disbursement limits per pay cycle, in minor units (docs/PRD.md rule 12).
    # Tier 0 (unverified) defaults to 0: no external disbursement before KYC.
    unverified_disbursement_limit_minor: int = 0
    verified_disbursement_limit_minor: int = 500_000_000  # NGN 5,000,000 sandbox default

    # Secret guarding POST /internal/scheduler/tick (free external cron).
    scheduler_tick_secret: str = ""
    webhook_secret: str = ""
    enable_scheduler: bool = False

    # HePaid test API (blank = payment integration disabled). Production is not live yet.
    hepaid_secret_key: str = ""
    hepaid_webhook_secret: str = ""
    hepaid_base_url: str = "https://hepaid-be-dev-14573850302.europe-west1.run.app/v1"
    # Dojah EasyOnboard hosted KYC widget (public values are safe in frontend).
    dojah_api_key: str = ""  # Legacy alias; prefer dojah_public_key.
    dojah_public_key: str = ""
    dojah_app_id: str = ""
    dojah_widget_id: str = ""
    # Separate from the Dojah API secret; used only to verify signed webhooks.
    dojah_webhook_secret: str = ""
    dojah_secret_key: str = ""  # Legacy/API secret; never expose to the frontend.
    payout_encryption_key: str = "change-me-generate-a-fernet-key"
    # Transactional email: SMTP (e.g. ZeptoMail) takes precedence when smtp_host is set;
    # otherwise falls back to Brevo HTTP API when brevo_api_key is set.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_ssl: bool = False
    brevo_api_key: str = ""
    # Sender address verified with your SMTP domain (e.g. @talentnation.ai) or Brevo.
    email_from: str = ""
    frontend_base_url: str = "http://localhost:5173"
    sentry_dsn: str = ""

    @property
    def normalized_database_url(self) -> str:
        """Ensure PostgreSQL URLs from Neon/Supabase/Render use the psycopg v3 driver."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_production_secrets(self) -> None:
        """Fail fast when production boots with placeholder or weak secrets."""
        if self.environment.strip().lower() != "production":
            return
        if (
            not self.jwt_secret_key
            or self.jwt_secret_key.startswith("change-me")
            or len(self.jwt_secret_key) < 32
        ):
            raise RuntimeError(
                "JWT_SECRET_KEY must be set to a random secret of at least 32 characters in production."
            )
        if (
            not self.payout_encryption_key
            or self.payout_encryption_key.startswith("change-me")
            or len(self.payout_encryption_key) < 32
        ):
            raise RuntimeError(
                "PAYOUT_ENCRYPTION_KEY must be set to a random secret of at least 32 characters in production."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
