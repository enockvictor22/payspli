"""HePaid adapter tests use mocked HTTP; no credentials or network access."""

import httpx
import json

from app.integrations.payments.hepaid import HePaidPaymentProvider


def test_transfer_reference_is_deterministic_per_attempt():
    key = "paysplit:exec-id:allocation-id:attempt:2"
    assert HePaidPaymentProvider.transfer_reference(key) == HePaidPaymentProvider.transfer_reference(key)
    assert HePaidPaymentProvider.transfer_reference(key) != HePaidPaymentProvider.transfer_reference(key + "x")


def test_list_banks_uses_hepaid_envelope_and_bearer_auth():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v1/banks"
        assert request.url.params["currency"] == "NGN"
        assert request.headers["Authorization"] == "Bearer hp_test_sk_unit"
        return httpx.Response(200, json={"success": True, "data": [{"code": "035", "name": "Wema Bank"}], "error": None})

    provider = HePaidPaymentProvider(
        "hp_test_sk_unit", base_url="https://example.test/v1",
        transport_factory=lambda: httpx.MockTransport(handler),
    )
    assert provider.list_nigerian_banks() == [{"code": "035", "name": "Wema Bank"}]


def test_create_transfer_sends_reference_and_idempotency_key():
    expected_reference = HePaidPaymentProvider.transfer_reference("attempt-1")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/v1/transfers"
        assert request.headers["Idempotency-Key"] == "attempt-1"
        body = json.loads(request.content)
        assert body["reference"] == expected_reference
        assert body["amount"] == 225000
        assert body["recipient"]["accountName"] == "ADA OBI"
        return httpx.Response(200, json={"success": True, "data": {"reference": expected_reference, "status": "Pending"}, "error": None})

    provider = HePaidPaymentProvider(
        "hp_test_sk_unit", base_url="https://example.test/v1",
        transport_factory=lambda: httpx.MockTransport(handler),
    )
    result = provider.create_transfer(
        idempotency_key="attempt-1", amount_minor=225000, currency="NGN",
        destination={"account_number": "0123456789", "bank_code": "035", "account_name": "ADA OBI"},
    )
    assert result.status == "pending"
    assert result.provider_reference == expected_reference


def test_transfer_status_preserves_reversal(monkeypatch):
    provider = HePaidPaymentProvider("hp_test_sk_unit")
    monkeypatch.setattr(provider, "_request", lambda *_args, **_kwargs: {
        "reference": "ps_reference", "status": "Reversed", "failureReason": "Returned by bank"
    })
    result = provider.get_transaction_status("ps_reference")
    assert result.status == "reversed"
    assert result.provider_reference == "ps_reference"
