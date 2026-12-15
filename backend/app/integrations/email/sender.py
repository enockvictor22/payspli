"""Transactional email via Brevo (https://www.brevo.com).

Chosen over Resend because Brevo's free tier works with a verified *sender
address* — no custom domain required (Resend without a domain only delivers
to the account owner's own address). Set BREVO_API_KEY and EMAIL_FROM to a
sender verified in the Brevo dashboard.

Without a configured API key this is a no-op that returns False (local dev);
tokens are never logged. Provider failures return False instead of raising,
so mail problems never break auth flows.
"""

import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def send_email(to: str, subject: str, text: str) -> bool:
    settings = get_settings()
    if not settings.brevo_api_key:
        logger.info("email_skipped_no_brevo_key to=%s subject=%r", to, subject)
        return False
    if not settings.email_from:
        logger.warning("email_skipped_no_sender_configured to=%s subject=%r", to, subject)
        return False
    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": settings.brevo_api_key,
                "accept": "application/json",
                "content-type": "application/json",
            },
            json={
                "sender": {"email": settings.email_from},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
            },
            timeout=10,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        logger.exception("email_send_failed to=%s subject=%r", to, subject)
        return False
