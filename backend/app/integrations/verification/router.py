"""Region router: selects the adapter by user country."""

from app.config import get_settings
from app.integrations.verification.dojah import DojahVerificationProvider
from app.integrations.verification.port import VerificationProvider


def get_verification_provider(country_code: str) -> VerificationProvider | None:
    settings = get_settings()
    if (country_code or "").upper() == "NG" and all((
        settings.dojah_app_id,
        settings.dojah_public_key or settings.dojah_api_key,
        settings.dojah_widget_id,
        settings.dojah_webhook_secret,
    )):
        return DojahVerificationProvider()
    return None
