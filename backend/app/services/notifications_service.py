"""Notification creation + optional email dispatch (Phase 8.4).

In-app records are always written; email is best-effort via the Brevo
sender (no-op without a configured key) and is only dispatched when the
user's email address has been verified (docs/Security.md §1).
"""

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
    if email_subject and email_text and user.email_verified_at is not None:
        send_email(user.email, email_subject, email_text)
    return notification
