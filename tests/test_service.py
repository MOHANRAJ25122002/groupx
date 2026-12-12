
"""Cycle 3: Tests for PaymentService, monkeypatching, and external isolation.

Lead Test Engineer: Student C
Lead Implementation Engineer: Student A

Workflow (TDD Ping-Pong):
1. Student C writes failing tests (RED) using pytest's monkeypatch fixture.
2. Git commit: test(cycle3): add mocked notification and integration payment tests
3. Student A implements src/campuspay/service.py to make them pass (GREEN).
4. Git commit: feat(cycle3): implement PaymentService with resilient error handling
"""

import pytest
import requests

from campuspay.exceptions import (
    InsufficientFundsError,
    MissingApiKeyError,
    NotificationFailedError,
)
from campuspay.service import PaymentService


class DummyResponse:
    """A fake HTTP response used to avoid real network requests."""

    def __init__(self, status_code=200):
        self.status_code = status_code

    def json(self):
        return {"status": "success"}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(
                f"{self.status_code} Server Error"
            )


def test_notification_missing_api_key_raises(monkeypatch, empty_repo):
    """Notification must fail when the API key is missing."""
    monkeypatch.delenv("CAMPUSPAY_API_KEY", raising=False)

    service = PaymentService(empty_repo)

    with pytest.raises(MissingApiKeyError):
        service.send_payment_notification(
            "alice.epita", 1500, "Cafeteria lunch"
        )


def test_notification_success_mocked(monkeypatch, empty_repo):
    """Verify successful notification without accessing the Internet."""
    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_secret_key_123")

    def fake_post(url, headers, json, timeout):
        assert "Bearer test_secret_key_123" in headers.get(
            "Authorization", ""
        )
        assert json["student_id"] == "alice.epita"
        return DummyResponse(status_code=200)

    monkeypatch.setattr(requests, "post", fake_post)

    service = PaymentService(empty_repo)
    result = service.send_payment_notification(
        "alice.epita", 1500, "Cafeteria lunch"
    )

    assert result is True


def test_notification_network_failure_handled(monkeypatch, empty_repo):
    """Verify that network failures raise NotificationFailedError."""
    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    def fake_failing_post(url, headers, json, timeout):
        raise requests.exceptions.ConnectionError(
            "DNS failure: host unreachable"
        )

    monkeypatch.setattr(requests, "post", fake_failing_post)

    service = PaymentService(empty_repo)

    with pytest.raises(NotificationFailedError, match="Failed to reach notification gateway"):
        service.send_payment_notification(
            "alice.epita", 1500, "Cafeteria lunch"
        )


def test_notification_http_500_raises(monkeypatch, empty_repo):
    """Verify that an HTTP 500 response raises NotificationFailedError."""
    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    monkeypatch.setattr(
        requests,
        "post",
        lambda *args, **kwargs: DummyResponse(status_code=500),
    )

    service = PaymentService(empty_repo)

    with pytest.raises(NotificationFailedError, match="500"):
        service.send_payment_notification(
            "alice.epita", 500, "Coffee"
        )


def test_pay_with_discount_success(monkeypatch, funded_repo):
    """Verify the 20% discount and the resulting wallet balance."""
    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    monkeypatch.setattr(
        requests,
        "post",
        lambda *args, **kwargs: DummyResponse(status_code=200),
    )

    service = PaymentService(funded_repo)
    charged = service.pay_with_discount(
        "alice.epita", 1000, "Algorithms Book"
    )

    assert charged == 800
    assert funded_repo.get_wallet(
        "alice.epita"
    ).balance_cents == 4200


def test_pay_with_discount_insufficient_funds_raises(
    monkeypatch, funded_repo
):
    """Verify Bob's balance is unchanged when a payment fails."""
    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    service = PaymentService(funded_repo)

    with pytest.raises(InsufficientFundsError):
        service.pay_with_discount(
            "bob.epita", 5000, "Computer monitor"
        )

    assert funded_repo.get_wallet(
        "bob.epita"
    ).balance_cents == 2000
