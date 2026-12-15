"""Payment provider port (docs/System-Architecture.md §5, Scope Appendix B).

The split engine, ledger and execution service depend only on this port.
Concrete adapters (e.g. HePaid) are wired in app/integrations/payments/
factory.py once sandbox credentials exist; tests use fakes in the test suite.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PaymentTransferResult:
    status: str  # "success" | "failed" | "pending" | "reversed" | "not_found"
    provider_reference: str | None = None
    failure_code: str | None = None


class PaymentProvider(Protocol):
    name: str

    def create_transfer(
        self,
        *,
        idempotency_key: str,
        amount_minor: int,
        currency: str,
        destination: dict,
    ) -> PaymentTransferResult: ...

    def get_transaction_status(self, provider_reference: str) -> PaymentTransferResult: ...
