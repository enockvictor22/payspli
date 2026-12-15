"""HePaid test-mode payment adapter (NGN virtual accounts and payouts).

Secret keys remain server-side. The API returns an envelope and requires
idempotency keys for every write operation.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

from app.integrations.payments.port import PaymentTransferResult


class HePaidAPIError(RuntimeError):
    """Sanitized provider error; never includes a response body or credentials."""

    def __init__(self, code: str, status_code: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class HePaidPaymentProvider:
    name = "hepaid"
    timeout_seconds = 20.0

    def __init__(
        self,
        secret_key: str,
        base_url: str = "https://hepaid-be-dev-14573850302.europe-west1.run.app/v1",
        *,
        transport_factory: Callable[[], httpx.BaseTransport] | None = None,
    ) -> None:
        if not secret_key:
            raise ValueError("HePaid secret key is required")
        self._secret_key = secret_key
        self._base_url = base_url.rstrip("/") + "/"
        self._transport_factory = transport_factory

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        headers = {"Authorization": f"Bearer {self._secret_key}", "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            with httpx.Client(
                base_url=self._base_url,
                timeout=self.timeout_seconds,
                transport=self._transport_factory() if self._transport_factory else None,
                headers=headers,
            ) as client:
                response = client.request(method, path.lstrip("/"), params=params, json=payload)
        except httpx.TimeoutException as exc:
            raise HePaidAPIError("HEPAID_TIMEOUT") from exc
        except httpx.HTTPError as exc:
            raise HePaidAPIError("HEPAID_CONNECTION_ERROR") from exc

        try:
            body = response.json()
        except ValueError as exc:
            raise HePaidAPIError("HEPAID_INVALID_RESPONSE", response.status_code) from exc
        if response.status_code < 200 or response.status_code >= 300:
            error = body.get("error") if isinstance(body, dict) else None
            code = error.get("code") if isinstance(error, dict) else None
            raise HePaidAPIError(str(code or f"HEPAID_HTTP_{response.status_code}"), response.status_code)
        if not isinstance(body, dict) or body.get("success") is not True:
            error = body.get("error") if isinstance(body, dict) else None
            code = error.get("code") if isinstance(error, dict) else None
            raise HePaidAPIError(str(code or "HEPAID_REJECTED"), response.status_code)
        if "data" not in body:
            raise HePaidAPIError("HEPAID_INVALID_RESPONSE", response.status_code)
        return body["data"]

    @staticmethod
    def transfer_reference(idempotency_key: str) -> str:
        """Derive a short provider reference unique to this persisted attempt."""
        digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:40]
        return f"ps_{digest}"

    def list_nigerian_banks(self) -> list[dict[str, str]]:
        rows = self._request("GET", "/banks", params={"currency": "NGN"})
        if not isinstance(rows, list):
            raise HePaidAPIError("HEPAID_INVALID_BANK_LIST")
        return [
            {"name": str(row["name"]), "code": str(row["code"])}
            for row in rows
            if isinstance(row, dict) and row.get("name") and row.get("code")
        ]

    def resolve_account(self, *, account_number: str, bank_code: str) -> dict[str, str]:
        if len(account_number) != 10 or not account_number.isdigit():
            raise ValueError("Nigerian account number must contain exactly 10 digits")
        data = self._request(
            "GET",
            "/banks/resolve",
            params={"currency": "NGN", "bankCode": bank_code, "accountNumber": account_number},
        )
        if not isinstance(data, dict) or not data.get("accountName"):
            raise HePaidAPIError("HEPAID_ACCOUNT_UNRESOLVED")
        return {
            "account_name": str(data["accountName"]),
            "account_number": str(data.get("accountNumber") or account_number),
            "bank_name": str(data.get("bankName") or ""),
            "bank_code": str(data.get("bankCode") or bank_code),
        }

    def create_virtual_account(
        self,
        *,
        reference: str,
        email: str,
        full_name: str,
        external_id: str,
        identity_type: str,
        identity_number: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if identity_type not in {"Bvn", "Nin"} or not re.fullmatch(r"\d{11}", identity_number):
            raise ValueError("Provide an 11-digit BVN or NIN")
        payload = {
            "reference": reference,
            "customer": {"email": email, "name": full_name, "externalId": external_id},
            "accountName": full_name[:80],
            "currency": "NGN",
            "identity": {"type": identity_type, "number": identity_number},
        }
        data = self._request(
            "POST", "/virtual-accounts", payload=payload, idempotency_key=idempotency_key
        )
        if not isinstance(data, dict):
            raise HePaidAPIError("HEPAID_INVALID_VIRTUAL_ACCOUNT")
        accounts = data.get("accounts")
        if not isinstance(accounts, list):
            raise HePaidAPIError("HEPAID_VIRTUAL_ACCOUNT_DETAILS_MISSING")
        return data

    def get_virtual_account(self, reference: str) -> dict[str, Any]:
        data = self._request("GET", f"/virtual-accounts/{quote(reference, safe='')}")
        if not isinstance(data, dict):
            raise HePaidAPIError("HEPAID_INVALID_VIRTUAL_ACCOUNT")
        return data

    def create_transfer(
        self,
        *,
        idempotency_key: str,
        amount_minor: int,
        currency: str,
        destination: dict[str, Any],
    ) -> PaymentTransferResult:
        if amount_minor <= 0:
            raise ValueError("Transfer amount must be positive")
        if currency.upper() != "NGN":
            raise ValueError("HePaid adapter currently supports NGN only")
        reference = self.transfer_reference(idempotency_key)
        account_number = str(destination.get("account_number") or "")
        bank_code = str(destination.get("bank_code") or "")
        account_name = str(destination.get("account_name") or destination.get("name") or "").strip()
        if len(account_number) != 10 or not account_number.isdigit() or not bank_code or not account_name:
            raise ValueError("HePaid transfer requires a 10-digit account number, bank code and verified account name")
        data = self._request(
            "POST",
            "/transfers",
            payload={
                "reference": reference,
                "amount": amount_minor,
                "currency": "NGN",
                "recipient": {
                    "bankCode": bank_code,
                    "bankName": destination.get("bank_name") or None,
                    "accountNumber": account_number,
                    "accountName": account_name,
                },
                "narration": str(destination.get("reason") or "PaySplit salary allocation")[:140],
            },
            idempotency_key=idempotency_key,
        )
        if not isinstance(data, dict):
            raise HePaidAPIError("HEPAID_INVALID_TRANSFER")
        status = str(data.get("status") or "Pending").lower()
        normalized = (
            "success" if status == "succeeded" else
            "reversed" if status == "reversed" else
            "failed" if status == "failed" else "pending"
        )
        failure_reason = data.get("failureReason")
        return PaymentTransferResult(
            status=normalized,
            provider_reference=str(data.get("reference") or reference),
            failure_code=str(failure_reason)[:100] if failure_reason else None,
        )

    def get_transaction_status(self, provider_reference: str) -> PaymentTransferResult:
        try:
            data = self._request("GET", f"/transfers/{quote(provider_reference, safe='')}")
        except HePaidAPIError as exc:
            if exc.status_code == 404 or exc.code == "not_found":
                return PaymentTransferResult(status="not_found", provider_reference=provider_reference)
            raise
        if not isinstance(data, dict):
            raise HePaidAPIError("HEPAID_INVALID_TRANSFER")
        status = str(data.get("status") or "Pending").lower()
        normalized = (
            "success" if status == "succeeded" else
            "reversed" if status == "reversed" else
            "failed" if status == "failed" else "pending"
        )
        failure_reason = data.get("failureReason")
        return PaymentTransferResult(
            status=normalized,
            provider_reference=str(data.get("reference") or provider_reference),
            failure_code=str(failure_reason)[:100] if failure_reason else None,
        )
