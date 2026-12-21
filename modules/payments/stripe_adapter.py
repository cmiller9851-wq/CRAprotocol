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

Discovers the session's Stripe accounts automatically via the connector, maps
x402 outcomes to Stripe actions (PaymentIntent creation, invoice finalization),
and gates writes behind an explicit dry-run flag so money-moving actions require
confirmation.

Usage:
    python stripe_x402_adapter.py               # dry-run demo (no real charges)
    python stripe_x402_adapter.py --accounts    # list connector-discovered accounts
    python stripe_x402_adapter.py --live        # execute real connector calls
"""

import argparse
import json
import os
import logging
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from .x402_core import X402Signer, X402Verifier, X402VerifyWrapper
# x402 is OFF by default. Signing requires X402_ENABLED=1 plus an
# operator-supplied X402_SIGNING_SECRET and recipient in the environment;
# no signing key, recipient, or account is hardcoded in source.
X402_ENABLED = os.environ.get("X402_ENABLED", "").strip().lower() in {"1", "true", "yes"}


def _x402_secret() -> bytes:
    if not X402_ENABLED:
        raise RuntimeError("x402 is disabled (set X402_ENABLED=1 to enable)")
    secret = os.environ.get("X402_SIGNING_SECRET", "")
    if not secret:
        raise RuntimeError("X402_SIGNING_SECRET is not configured")
    return secret.encode("utf-8")


def x402_sign(*args, **kwargs):
    """Sign an x402 authorization header; fail-closed when x402 is off."""
    secret = kwargs.pop("secret_key", None) or _x402_secret()
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    recipient = kwargs.get("recipient") or os.environ.get("X402_RECIPIENT") or None
    return X402Signer(secret, default_recipient=recipient).create_authorization_header(
        tx_hash=kwargs.get("tx_hash"),
        amount=kwargs.get("amount", 500000),
        recipient=recipient,
    )


def x402_verify(header: str, expected_amount: int = 500000, expected_recipient: Optional[str] = None):
    """Verify an x402 header; fail-closed when x402 is off/unconfigured."""
    recipient = expected_recipient or os.environ.get("X402_RECIPIENT", "")
    if not recipient:
        raise RuntimeError("X402_RECIPIENT is not configured")
    return X402VerifyWrapper(X402Verifier(_x402_secret())).verify(
        header, expected_amount, recipient
    )


# ---------------------------------------------------------------------------
# Account discovery (connector-aware, falls back to safe demo context)
# ---------------------------------------------------------------------------

def discover_accounts() -> List[Dict[str, Any]]:
    """Return Stripe accounts from operator configuration only.

    Set STRIPE_ACCOUNTS_JSON to a JSON list of
    {"stripe_context": "acct_...", "livemode": bool, "name": str} objects,
    or STRIPE_CONTEXT (plus optional STRIPE_LIVEMODE=1) for a single account.
    No account identifiers are hardcoded; unconfigured means no accounts.
    """
    raw = os.environ.get("STRIPE_ACCOUNTS_JSON", "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if isinstance(parsed, list):
            return [a for a in parsed if isinstance(a, dict) and a.get("stripe_context")]
        return []
    context = os.environ.get("STRIPE_CONTEXT", "").strip()
    if context:
        return [{
            "stripe_context": context,
            "livemode": os.environ.get("STRIPE_LIVEMODE", "").strip().lower() in {"1", "true", "yes"},
            "name": os.environ.get("STRIPE_ACCOUNT_NAME", "QuickPrompt Solutions"),
        }]
    return []


def default_context(live: bool = False) -> str:
    accs = [a for a in discover_accounts() if a.get("livemode") == live]
    return accs[0]["stripe_context"] if accs else os.environ.get("STRIPE_CONTEXT", "")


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
        self.stripe_context = stripe_context or default_context(live=livemode)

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
    if not X402_ENABLED:
        print("x402 is disabled (X402_ENABLED not set); aborting fail-closed.")
        return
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
    parser.add_argument("--accounts", action="store_true", help="List discovered Stripe accounts")
    parser.add_argument("--live", action="store_true", help="Use livemode context")
    parser.add_argument("--execute", action="store_true", help="Confirm real writes (dangerous)")
    args = parser.parse_args()

    if args.accounts:
        print(json.dumps(discover_accounts(), indent=2))
    else:
        run_e2e_flow(live=args.live, execute=args.execute)
