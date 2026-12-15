"""Select HePaid when its server-side test key is configured."""

from app.config import get_settings
from app.integrations.payments.hepaid import HePaidPaymentProvider
from app.integrations.payments.port import PaymentProvider


def get_payment_provider() -> PaymentProvider | None:
    settings = get_settings()
    if settings.hepaid_secret_key:
        return HePaidPaymentProvider(
            secret_key=settings.hepaid_secret_key,
            base_url=settings.hepaid_base_url,
        )
    return None
