"""Fail-closed configuration and auth checks for Stage 3 hardening."""
import os

# Service import constructs the gateway and requires a runtime HMAC secret.
os.environ.setdefault("X402_HMAC_SECRET", "service-test-hmac-secret-0123456789")
os.environ.setdefault("X402_RECIPIENT", "0x" + "11" * 20)

import pytest

from modules.payments.stripe_adapter import StripeX402Adapter, discover_accounts, x402_sign
from modules.payments.x402_core import X402ConfigurationError, load_x402_hmac_secret, load_x402_recipient
from modules.supervisor.service import SettlementGateway


def test_hmac_secret_fail_closed_when_missing(monkeypatch):
    monkeypatch.delenv("X402_HMAC_SECRET", raising=False)
    with pytest.raises(X402ConfigurationError):
        load_x402_hmac_secret()


def test_hmac_secret_fail_closed_on_placeholder(monkeypatch):
    monkeypatch.setenv("X402_HMAC_SECRET", "CHANGE_ME_GENERATE_WITH_SECRETS_TOKEN_URLSAFE")
    with pytest.raises(X402ConfigurationError):
        load_x402_hmac_secret()


def test_recipient_fail_closed_when_missing(monkeypatch):
    monkeypatch.delenv("X402_RECIPIENT", raising=False)
    with pytest.raises(X402ConfigurationError):
        load_x402_recipient()


def test_stripe_adapter_fail_closed_without_account(monkeypatch):
    monkeypatch.delenv("STRIPE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("STRIPE_ACCOUNT_ID_TEST", raising=False)
    with pytest.raises(X402ConfigurationError):
        StripeX402Adapter()
    with pytest.raises(X402ConfigurationError):
        discover_accounts()


def test_x402_sign_fail_closed_without_runtime_secret(monkeypatch):
    monkeypatch.delenv("X402_HMAC_SECRET", raising=False)
    monkeypatch.setenv("X402_RECIPIENT", "0x" + "11" * 20)
    with pytest.raises(X402ConfigurationError):
        x402_sign()


def test_settlement_gateway_rejects_dummy_tokens_and_unsigned_hashes():
    gateway = SettlementGateway(
        recipient="0x" + "11" * 20,
        hmac_secret=b"gateway-test-hmac-secret-012345",
    )
    for token in (
        "test_pass_through",
        "dev_bypass",
        "mock_token",
        "valid_token_123",
        "0x" + ("ab" * 32),
    ):
        ok, reason, rec = gateway.verify(token, expected_amount=0.01)
        assert ok is False
        assert rec is None
        assert reason
