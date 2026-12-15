"""Dojah hosted EasyOnboard KYC adapter for Nigeria."""

from uuid import uuid4

from app.integrations.verification.port import VerificationResult


class DojahVerificationProvider:
    name = "dojah"
    country_code = "NG"

    def start_verification(self, user) -> VerificationResult:
        # Opaque reference only: never place BVN/NIN or other PII in the ID.
        return VerificationResult(
            status="pending",
            provider_reference=f"PS-{uuid4().hex.upper()}",
        )

    def get_status(self, provider_reference: str) -> VerificationResult:
        # EasyOnboard status is accepted only through the signed webhook.
        return VerificationResult(status="pending", provider_reference=provider_reference)
