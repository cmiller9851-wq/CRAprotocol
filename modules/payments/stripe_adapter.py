"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 QuickPrompt Solutions™ / Miller Sovereign Holdings
Authors: QuickPrompt Solutions™ — Cory Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
Distribution or relicensing without explicit sovereign license grant is prohibited.
"""

#!/usr/bin/env python3
"""Stripe Connector Adapter for x402 — wires verified x402 payment events into
the Stripe connector with zero manual data entry.

Requires runtime Stripe account and x402 signing configuration. Missing
configuration fails closed; there are no hardcoded account IDs, signing keys,
or fallback placeholders.

Usage:
    python stripe_x402_adapter.py               # dry-run demo (no real charges)
    python stripe_x402_adapter.py --accounts    # list configured Stripe accounts
    python stripe_x402_adapter.py --live        # execute real connector calls
"""

import argparse
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .x402_core import (
    X402ConfigurationError,
    X402Signer,
    X402Verifier,
    X402VerifyWrapper,
    load_x402_hmac_secret,
    load_x402_recipient,
)

_STRIPE_ACCOUNT_RE = re.compile(r"^acct_[A-Za-z0-9]+$")


def _require_stripe_account_id(name: str, value: str) -> str:
    account_id = value.strip()
    if not _STRIPE_ACCOUNT_RE.fullmatch(account_id):
        raise X402ConfigurationError(
            f"{name} must be a Stripe account id (acct_...) from runtime configuration"
        )
    return account_id


def x402_sign(
    tx_hash: Optional[str] = None,
    amount: int = 500_000,
    recipient: Optional[str] = None,
    secret_key: Optional[bytes] = None,
) -> str:
    """Sign an x402 authorization header using runtime HMAC configuration."""
    secret = secret_key if secret_key is not None else load_x402_hmac_secret()
    rec = recipient if recipient is not None else load_x402_recipient()
    return X402Signer(secret, default_recipient=rec).create_authorization_header(
        tx_hash=tx_hash, amount=amount, recipient=rec
    )


def x402_verify(header: str, expected_amount: int = 500_000, expected_recipient: Optional[str] = None):
    """Verify an x402 authorization header using runtime HMAC configuration."""
    secret = load_x402_hmac_secret()
    recipient = expected_recipient if expected_recipient is not None else load_x402_recipient()
    wrapper = X402VerifyWrapper(X402Verifier(secret), jitter=False)
    return wrapper.verify(header, expected_amount, recipient)


# ---------------------------------------------------------------------------
# Account discovery (runtime configuration only; fail closed)
# ---------------------------------------------------------------------------


def discover_accounts() -> List[Dict[str, Any]]:
    """Return Stripe accounts from runtime configuration.

    STRIPE_ACCOUNT_ID is the live account. STRIPE_ACCOUNT_ID_TEST is optional
    and used only when livemode is false. Missing configuration raises.
    """
    live_raw = os.environ.get("STRIPE_ACCOUNT_ID", "").strip()
    test_raw = os.environ.get("STRIPE_ACCOUNT_ID_TEST", "").strip()
    accounts: List[Dict[str, Any]] = []
    if live_raw:
        accounts.append({
            "stripe_context": _require_stripe_account_id("STRIPE_ACCOUNT_ID", live_raw),
            "livemode": True,
            "name": os.environ.get("STRIPE_ACCOUNT_NAME", "configured-live"),
        })
    if test_raw:
        accounts.append({
            "stripe_context": _require_stripe_account_id("STRIPE_ACCOUNT_ID_TEST", test_raw),
            "livemode": False,
            "name": os.environ.get("STRIPE_ACCOUNT_NAME_TEST", "configured-test"),
        })
    if not accounts:
        raise X402ConfigurationError(
            "STRIPE_ACCOUNT_ID or STRIPE_ACCOUNT_ID_TEST is required runtime configuration"
        )
    return accounts


def default_context(live: bool = False) -> str:
    accounts = [a for a in discover_accounts() if a.get("livemode") == live]
    if not accounts:
        mode = "live" if live else "test"
        env_name = "STRIPE_ACCOUNT_ID" if live else "STRIPE_ACCOUNT_ID_TEST"
        raise X402ConfigurationError(
            f"{env_name} is required runtime configuration for {mode} Stripe context"
        )
    return accounts[0]["stripe_context"]


# ---------------------------------------------------------------------------
# Connector action builders (x402 outcome -> Stripe API call payloads)
# ---------------------------------------------------------------------------


@dataclass
class StripeConnectorCall:
    tool: str
    arguments: Dict[str, Any]
    description: str


class StripeX402Adapter:
    """Translates verified x402 payments into Stripe connector tool invocations."""

    def __init__(self, stripe_context: Optional[str] = None, livemode: bool = False):
        self.livemode = livemode
        if stripe_context is not None:
            self.stripe_context = _require_stripe_account_id("stripe_context", stripe_context)
        else:
            self.stripe_context = default_context(live=livemode)

    # -- read actions (always safe, executed directly) ----------------------

    def read_balance(self) -> StripeConnectorCall:
        return StripeConnectorCall(
            tool="get_balance_summary",
            arguments={"stripe_context": self.stripe_context, "livemode": self.livemode},
            description="Read balance summary across Stripe accounts",
        )

    # -- write actions (prepared as invocations; executed only when confirmed)

    def prepare_payment_intent(
        self,
        amount_usd_cents: int,
        idempotency_tx_hash: str,
        description: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> StripeConnectorCall:
        meta = metadata or {}
        meta["x402_tx_hash"] = idempotency_tx_hash
        return StripeConnectorCall(
            tool="stripe_api_write",
            arguments={
                "stripe_context": self.stripe_context,
                "resource": "payment_intents",
                "method": "POST",
                "path": "/v1/payment_intents",
                "body": json.dumps({
                    "amount": amount_usd_cents,
                    "currency": "usd",
                    "description": description,
                    "metadata": meta,
                }),
                "intent": f"Create PaymentIntent for x402 payment {idempotency_tx_hash}",
            },
            description=f"Create a Stripe PaymentIntent for ${amount_usd_cents/100:.2f} USD (idempotency key {idempotency_tx_hash[:16]}..)",
        )

    def prepare_invoice(
        self,
        customer_id: str,
        amount_usd_cents: int,
        description: str,
        idempotency_tx_hash: str,
    ) -> StripeConnectorCall:
        return StripeConnectorCall(
            tool="stripe_api_write",
            arguments={
                "stripe_context": self.stripe_context,
                "resource": "invoices",
                "method": "POST",
                "path": "/v1/invoices",
                "body": json.dumps({
                    "customer": customer_id,
                    "auto_advance": True,
                    "description": description,
                    "metadata": {"x402_tx_hash": idempotency_tx_hash},
                }),
                "intent": f"Finalize invoice for x402 payment {idempotency_tx_hash}",
            },
            description=f"Create a Stripe invoice for ${amount_usd_cents/100:.2f} USD to customer {customer_id}",
        )


# ---------------------------------------------------------------------------
# End-to-end connector flow demo
# ---------------------------------------------------------------------------


def run_e2e_flow(live: bool = False, execute: bool = False) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print("\n" + "=" * 70)
    print("  x402 -> STRIPE CONNECTOR AUTO-FLOW (zero manual data entry)")
    print("=" * 70)

    # 1. Sign payment (client)
    print("\n[1] Client signs x402 payment with auto-generated tx_hash...")
    header = x402_sign()
    print("    header:", header[:60] + "...")

    # 2. Verify payment (server) with retry + telemetry + data tracing
    print("\n[2] Server verifies header with replay window, schema checks, retry logic...")
    result = x402_verify(header)
    print("    verified:", result.success, "| code:", result.error_code.value, "| attempts:", result.attempts)

    if not result.success:
        print("    payment rejected — connector flow aborted safely")
        return

    # 3. Connector adapter prepares the settlement action
    adapter = StripeX402Adapter(livemode=live)
    tx = result.payload["tx_hash"]
    amount = result.payload["amount"]  # micro-units
    usd_cents = max(1, amount // 10_000)  # demo scaling: 500,000 micro-units -> 50 cents

    call = adapter.prepare_payment_intent(
        amount_usd_cents=usd_cents,
        idempotency_tx_hash=tx,
        description="x402 agent micropayment settlement",
        metadata={"recipient": result.payload["recipient"]},
    )

    print("\n[3] Prepared connector call:")
    print("    context  :", adapter.stripe_context)
    print("    tool     :", call.tool)
    print("    summary  :", call.description)
    print("    payload  :")
    print(json.dumps(call.arguments, indent=2))

    if not execute:
        print("\n[4] DRY-RUN ONLY (default) — no money moved, no charges created.")
        print("    Re-run with --live only after confirming the payload above.")
    else:
        print("\n[4] LIVE MODE confirmed — hand this prepared call to the Stripe connector tool.")

    # 5. Read-only connector action: balance check
    bal_call = adapter.read_balance()
    print("\n[5] Read-only connector action ready (always safe):")
    print(f"    {bal_call.tool}: {bal_call.description}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", action="store_true", help="List configured Stripe accounts")
    parser.add_argument("--live", action="store_true", help="Use livemode context")
    parser.add_argument("--execute", action="store_true", help="Confirm real writes (dangerous)")
    args = parser.parse_args()

    if args.accounts:
        print(json.dumps(discover_accounts(), indent=2))
    else:
        run_e2e_flow(live=args.live, execute=args.execute)
