"""Transactional email dispatch via SMTP (e.g. ZeptoMail) or Brevo HTTP API.

Priority:
1. SMTP when SMTP_HOST is set (supports TLS on 587 via STARTTLS and SSL on 465).
2. Brevo HTTP API when BREVO_API_KEY is set.
3. Safe no-op in local development when neither is configured.

Tokens and message bodies are never logged. Provider failures return False
instead of raising so mail outages never break authentication or settlement.
"""

from email.message import EmailMessage
import logging
import smtplib

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def _send_via_smtp(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    use_ssl: bool,
    sender: str,
    to: str,
    subject: str,
    text: str,
) -> bool:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    try:
        if use_ssl or port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                if username:
                    server.login(username, password)
                server.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                if username:
                    server.login(username, password)
                server.send_message(message)
        return True
    except (smtplib.SMTPException, OSError):
        logger.exception("email_smtp_send_failed to=%s subject=%r", to, subject)
        return False


def _send_via_brevo(*, api_key: str, sender: str, to: str, subject: str, text: str) -> bool:
    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": api_key,
                "accept": "application/json",
                "content-type": "application/json",
            },
            json={
                "sender": {"email": sender},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
            },
            timeout=10,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        logger.exception("email_brevo_send_failed to=%s subject=%r", to, subject)
        return False


def send_email(to: str, subject: str, text: str) -> bool:
    settings = get_settings()
    if settings.smtp_host:
        if not settings.email_from:
            logger.warning("email_skipped_no_sender_configured to=%s subject=%r", to, subject)
            return False
        return _send_via_smtp(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            use_ssl=settings.smtp_use_ssl,
            sender=settings.email_from,
            to=to,
            subject=subject,
            text=text,
        )

    if settings.brevo_api_key:
        if not settings.email_from:
            logger.warning("email_skipped_no_sender_configured to=%s subject=%r", to, subject)
            return False
        return _send_via_brevo(
            api_key=settings.brevo_api_key,
            sender=settings.email_from,
            to=to,
            subject=subject,
            text=text,
        )

    logger.info("email_skipped_no_provider_configured to=%s subject=%r", to, subject)
    return False
