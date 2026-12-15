"""Brevo sender tests: payload shape, header auth, no-key no-op."""

import app.integrations.email.sender as sender
from app.config import get_settings


class _FakeResponse:
    def raise_for_status(self):
        return None


def test_send_email_noops_without_brevo_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "brevo_api_key", "")
    monkeypatch.setattr(get_settings(), "email_from", "me@example.com")

    def fail_post(*args, **kwargs):  # pragma: no cover - must not be called
        raise AssertionError("httpx.post called without an API key")

    monkeypatch.setattr(sender.httpx, "post", fail_post)
    assert sender.send_email("ada@example.com", "Hi", "Body") is False


def test_send_email_posts_brevo_payload(monkeypatch):
    monkeypatch.setattr(get_settings(), "brevo_api_key", "test-api-key")
    monkeypatch.setattr(get_settings(), "email_from", "payees@verified.example")
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _FakeResponse()

    monkeypatch.setattr(sender.httpx, "post", fake_post)
    assert sender.send_email("ada@example.com", "Verify", "Open the link") is True
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["headers"]["api-key"] == "test-api-key"
    assert captured["json"]["sender"] == {"email": "payees@verified.example"}
    assert captured["json"]["to"] == [{"email": "ada@example.com"}]
    assert captured["json"]["subject"] == "Verify"
    assert captured["json"]["textContent"] == "Open the link"
