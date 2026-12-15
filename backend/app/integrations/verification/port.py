"""Verification provider port (docs/System-Architecture.md §5, Scope Appendix B)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VerificationResult:
    # Provider-normalized subset: pending | in_review | approved | rejected
    status: str
    provider_reference: str | None = None
    redirect_url: str | None = None


class VerificationProvider(Protocol):
    name: str
    country_code: str

    def start_verification(self, user) -> VerificationResult: ...

    def get_status(self, provider_reference: str) -> VerificationResult: ...
