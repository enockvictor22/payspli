"""Notification creation + optional email dispatch (Phase 8.4).

In-app records are always written; email is best-effort via the Brevo
sender (no-op without a configured key) and carries no secrets.
"""

import uuid

from sqlalchemy.orm import Session

from app.integrations.email.sender import send_email
from app.models import Notification, User


def notify(
    db: Session,
    user: User,
    *,
    type: str,
    title: str,
    body: str,
    email_subject: str | None = None,
    email_text: str | None = None,
) -> Notification:
    notification = Notification(user_id=user.id, type=type, title=title, body=body)
    db.add(notification)
    db.flush()
    if email_subject and email_text:
        send_email(user.email, email_subject, email_text)
    return notification
