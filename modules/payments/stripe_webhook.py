"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 QuickPrompt Solutions™ / Miller Sovereign Holdings
Authors: QuickPrompt Solutions™ — Cory Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
Distribution or relicensing without explicit sovereign license grant is prohibited.
"""

#!/usr/bin/env python3
"""Stripe webhook listener for x402 payment settlement confirmations.

Receives Stripe webhook events (invoice.paid, payment_intent.succeeded/failed,
charge.refunded), verifies Stripe's signature with pure-Python HMAC (zero
dependencies), and converts events into idempotent x402 settlement records.

Works with FastAPI, a built-in stdlib HTTP server for local testing, or as a
direct callable from any framework.

Usage:
    python stripe_webhook_x402.py                       # run tests + demo
    python stripe_webhook_x402.py serve 8000            # run local webhook server
    python stripe_webhook_x402.py replay <event_json>   # test-drive one event
"""

import hashlib
import hmac
import http.server
import json
import logging
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union

try:
    from modules.governance.gate import evaluate as _cra_gate_evaluate
except Exception:  # standalone copy without the governance package
    _cra_gate_evaluate = None  # CONFIRMED settlements fail closed below


# ---------------------------------------------------------------------------
# Strict settlement record schema
# ---------------------------------------------------------------------------

X402_SETTLEMENT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": [
        "settlement_id",
        "x402_tx_hash",
        "amount",
        "currency",
        "status",
        "stripe_event_id",
        "stripe_object_id",
        "created_at",
    ],
    "properties": {
        "settlement_id": {"type": "string"},
        "x402_tx_hash": {"type": "string"},
        "amount": {"type": "integer"},
        "currency": {"type": "string"},
        "status": {"type": "string", "enum": ["CONFIRMED", "FAILED", "REFUNDED", "IGNORED"]},
        "stripe_event_id": {"type": "string"},
        "stripe_object_id": {"type": "string"},
        "created_at": {"type": "integer"},
        "metadata": {"type": "object"},
    },
}


class SettlementStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    IGNORED = "IGNORED"


@dataclass
class SettlementRecord:
    settlement_id: str
    x402_tx_hash: str
    amount: int
    currency: str
    status: SettlementStatus
    stripe_event_id: str
    stripe_object_id: str
    created_at: int
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


# ---------------------------------------------------------------------------
# Stripe signature verification (pure Python — no `stripe` package required)
# ---------------------------------------------------------------------------


def _normalize_secrets(
    endpoint_secret: Union[bytes, Sequence[bytes]],
) -> List[bytes]:
    if isinstance(endpoint_secret, (bytes, bytearray)):
        raw = [bytes(endpoint_secret)]
    else:
        raw = [bytes(s) for s in endpoint_secret]
    return [s for s in raw if len(s.strip()) >= 16]


def load_webhook_secrets_from_env(
    primary_env: str = "STRIPE_WEBHOOK_SECRET",
    previous_env: str = "STRIPE_WEBHOOK_SECRET_PREVIOUS",
) -> Tuple[bytes, List[bytes]]:
    """Fail-closed loader for vault/runtime-injected webhook signing secrets."""
    primary = os.environ.get(primary_env, "").strip().encode("utf-8")
    if len(primary) < 16:
        raise RuntimeError(
            f"{primary_env} is not configured securely (must be injected from vault/runtime, >=16 bytes)."
        )
    previous: List[bytes] = []
    prev_raw = os.environ.get(previous_env, "").strip()
    if prev_raw:
        for item in prev_raw.split(","):
            cand = item.strip().encode("utf-8")
            if len(cand) >= 16 and cand != primary:
                previous.append(cand)
    return primary, previous


def verify_stripe_signature(
    payload: bytes,
    sig_header: str,
    endpoint_secret: Union[bytes, Sequence[bytes]],
    tolerance_seconds: int = 300,
    clock: Optional[float] = None,
) -> Tuple[bool, Optional[str]]:
    """Verifies Stripe's 't=TIMESTAMP,v1=SIGNATURE' header with overlap-rotation support."""
    secrets_list = _normalize_secrets(endpoint_secret)
    if not sig_header or not secrets_list:
        return False, "missing signature header or endpoint secret"

    timestamp_str: Optional[str] = None
    signatures: List[str] = []
    for pair in sig_header.split(","):
        kv = pair.split("=", 1)
        if len(kv) == 2:
            if kv[0].strip() == "t" and timestamp_str is None:
                timestamp_str = kv[1].strip()
            elif kv[0].strip() == "v1" and kv[1].strip():
                signatures.append(kv[1].strip())

    if timestamp_str is None or not timestamp_str.isdigit() or not signatures:
        return False, "malformed Stripe-Signature header"

    event_time = int(timestamp_str)
    now = int(clock if clock is not None else time.time())
    if abs(now - event_time) > tolerance_seconds:
        return False, f"signature timestamp outside {tolerance_seconds}s tolerance"

    signed_payload = f"{timestamp_str}.".encode("utf-8") + payload
    matched = False
    for secret in secrets_list:
        computed = hmac.new(secret, signed_payload, hashlib.sha256).hexdigest()
        for s in signatures:
            if hmac.compare_digest(computed.lower(), s.lower()):
                matched = True
    if matched:
        return True, None
    return False, "no v1 signature matched computed HMAC"


def make_test_signature(payload: bytes, endpoint_secret: bytes, timestamp: Optional[int] = None) -> str:
    ts = timestamp if timestamp is not None else int(time.time())
    signed = f"{ts}.".encode("utf-8") + payload
    sig = hmac.new(endpoint_secret, signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


# ---------------------------------------------------------------------------
# Settlement ledger (idempotent, thread-safe in memory; plug your DB here)
# ---------------------------------------------------------------------------


class SettlementLedger:
    def __init__(self) -> None:
        self.records: Dict[str, SettlementRecord] = {}
        self.seen_events: Set[str] = set()

    def record(self, rec: SettlementRecord) -> None:
        self.records[rec.settlement_id] = rec
        self.seen_events.add(rec.stripe_event_id)

    def by_tx_hash(self, tx_hash: str) -> List[SettlementRecord]:
        return [r for r in self.records.values() if r.x402_tx_hash == tx_hash]


# ---------------------------------------------------------------------------
# Webhook processor
# ---------------------------------------------------------------------------

SettlementCallback = Callable[[SettlementRecord], None]


class StripeWebhookProcessor:
    """Consumes verified Stripe events and emits x402 settlement records."""

    EVENT_MAP = {
        "invoice.paid": SettlementStatus.CONFIRMED,
        "invoice.payment_succeeded": SettlementStatus.CONFIRMED,
        "invoice.finalized": None,  # no-op
        "payment_intent.succeeded": SettlementStatus.CONFIRMED,
        "payment_intent.payment_failed": SettlementStatus.FAILED,
        "payment_intent.canceled": SettlementStatus.FAILED,
        "charge.refunded": SettlementStatus.REFUNDED,
    }

    def __init__(
        self,
        endpoint_secret: bytes,
        ledger: Optional[SettlementLedger] = None,
        on_settlement: Optional[SettlementCallback] = None,
        logger: Optional[logging.Logger] = None,
        previous_secrets: Optional[Sequence[bytes]] = None,
    ):
        self.endpoint_secret = bytes(endpoint_secret).strip()
        if len(self.endpoint_secret) < 16:
            raise ValueError("endpoint_secret must be at least 16 bytes (fail-closed)")
        self.previous_secrets: List[bytes] = [
            bytes(s).strip() for s in (previous_secrets or []) if len(bytes(s).strip()) >= 16
        ]
        self.ledger = ledger or SettlementLedger()
        self.on_settlement = on_settlement
        self.log = logger or logging.getLogger("stripe.webhook")
        self._gate_prev_sha256: Optional[str] = None

    def process(self, raw_body: bytes, sig_header: str) -> Tuple[bool, str, Optional[SettlementRecord]]:
        ok, reason = verify_stripe_signature(
            raw_body, sig_header, [self.endpoint_secret, *self.previous_secrets]
        )
        if not ok:
            self.log.warning("signature verification failed: %s", reason)
            return False, reason or "signature failure", None

        try:
            event = json.loads(raw_body.decode("utf-8"))
        except Exception as e:
            return False, f"JSON decode error: {e}", None

        event_id = event.get("id")
        event_type = event.get("type")
        if not event_id or not event_type:
            return False, "event missing id or type", None

        # Stripe retries on network failures; deduplicate by event id
        if event_id in self.ledger.seen_events:
            self.log.info("duplicate event %s (idempotent no-op)", event_id)
            return True, "duplicate (ignored)", None

        status = self.EVENT_MAP.get(event_type, SettlementStatus.IGNORED)
        if status is None:  # explicit no-op
            self.ledger.seen_events.add(event_id)
            return True, "no-op event", None

        obj = (event.get("data") or {}).get("object") or {}
        meta = obj.get("metadata") or {}
        tx_hash = meta.get("x402_tx_hash", "none")
        amount = obj.get("amount", obj.get("amount_paid", 0)) or 0
        currency = obj.get("currency", "usd")
        obj_id = obj.get("id", "none")

        # CRA x SAEL gate: a settlement may only move to CONFIRMED when
        # Gate 1 (verified counterparty signature: Stripe's webhook HMAC,
        # verified above) and Gate 3 (external finality anchor: the Stripe
        # ledger object id) both pass. Gate 2 is the gate's SHA-256 proof
        # chain, linked across confirmations via _gate_prev_sha256.
        # Fail closed: no gate, no anchor, or BLOCKED -> nothing recorded,
        # event not marked seen, so a corrected redelivery can confirm.
        gate_receipt: Optional[Dict[str, Any]] = None
        if status == SettlementStatus.CONFIRMED:
            if _cra_gate_evaluate is None:
                return False, "CRA gate unavailable; settlement confirmation blocked (fail-closed)", None
            anchor = obj_id if obj_id and obj_id != "none" else None
            receipt = _cra_gate_evaluate(
                {
                    "id": event_id,
                    "action": f"stripe_settlement_confirm:{event_type}",
                    "gate1": {"type": "counterparty_signature", "verified": True, "ref": event_id},
                    "gate3": {"type": "bank_ledger", "verified": bool(anchor), "ref": anchor},
                    "remediation": "redeliver with the Stripe ledger object id present",
                },
                previous_stage_sha256=self._gate_prev_sha256,
            )
            if receipt["disposition"] != "ALLOW":
                reasons = "; ".join(
                    g["reason"] for g in receipt["gates"].values() if not g["pass"]
                )
                self.log.warning("CRA gate blocked settlement %s: %s", event_id, reasons)
                return False, f"CRA gate blocked settlement confirmation: {reasons}", None
            self._gate_prev_sha256 = receipt["receipt_sha256"]
            gate_receipt = {
                "disposition": receipt["disposition"],
                "receipt_sha256": receipt["receipt_sha256"],
                "external_anchor": receipt["external_anchor"],
                "gates": receipt["gates"],
                "sael": receipt["sael"],
            }

        rec = SettlementRecord(
            settlement_id=f"set_{event_id}",
            x402_tx_hash=tx_hash,
            amount=amount,
            currency=currency,
            status=status,
            stripe_event_id=event_id,
            stripe_object_id=obj_id,
            created_at=int(time.time()),
            metadata={
                "event_type": event_type,
                "customer": obj.get("customer"),
                "invoice": obj.get("invoice"),
                "recipient": meta.get("x402_recipient"),
                "cra_gate": gate_receipt,
            },
        )
        self.ledger.record(rec)
        self.log.info(
            "x402 settlement %s tx=%s status=%s amount=%s",
            rec.settlement_id, tx_hash[:18] if tx_hash else "n/a", rec.status.value, amount
        )
        if self.on_settlement is not None:
            try:
                self.on_settlement(rec)
            except Exception as e:
                self.log.error("settlement callback error: %s", e)

        return True, "OK", rec


# ---------------------------------------------------------------------------
# FastAPI router (mount in any FastAPI app)
# ---------------------------------------------------------------------------


def make_fastapi_router(processor: StripeWebhookProcessor):
    """Returns a FastAPI APIRouter exposing POST /stripe with full verification."""
    from fastapi import APIRouter, Header, HTTPException, Request

    router = APIRouter()

    @router.post("/stripe")
    async def stripe_webhook(
        request: Request,
        stripe_signature: str = Header(None, alias="Stripe-Signature"),
    ):
        app_env = os.environ.get("APP_ENV", "production").strip().lower()
        fwd_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
        host = (request.headers.get("host") or "").split(":")[0].strip().lower()
        allow_local = app_env in {"development", "test"} and host in {"localhost", "127.0.0.1", "testserver"}
        if not allow_local and (request.url.scheme != "https" or (fwd_proto and fwd_proto != "https")):
            raise HTTPException(status_code=403, detail="HTTPS is required for webhook delivery")
        body = await request.body()
        ok, reason, rec = processor.process(body, stripe_signature or "")
        if not ok:
            raise HTTPException(status_code=401, detail=reason)
        return {"received": True, "event": rec.stripe_event_id if rec else None}

    return router


# ---------------------------------------------------------------------------
# Stdlib HTTP test server (zero-dep local testing)
# ---------------------------------------------------------------------------


def run_test_server(port: int = 8000, endpoint_secret: Optional[bytes] = None) -> None:
    if endpoint_secret is not None:
        secret, previous = endpoint_secret, []
    else:
        secret, previous = load_webhook_secrets_from_env()
    proc = StripeWebhookProcessor(secret, previous_secrets=previous)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            sig = self.headers.get("Stripe-Signature", "")
            ok, reason, rec = proc.process(body, sig)
            code = 200 if ok else 400
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({
                "received": ok, "reason": reason, "record": rec.to_dict() if rec else None
            }).encode("utf-8"))

        def log_message(self, fmt, *args):
            logging.getLogger("stripe.webhook").info(fmt, *args)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    srv = http.server.HTTPServer(("0.0.0.0", port), Handler)
    logging.getLogger("stripe.webhook").info("Stripe webhook listener on port %d", port)
    srv.serve_forever()


# ---------------------------------------------------------------------------
# Self-tests
# ---------------------------------------------------------------------------


def _tests() -> None:
    secret = b"whsec_test_secret_0123456789abcdef"
    proc = StripeWebhookProcessor(secret)

    # 1. signature round-trip
    payload = json.dumps({
        "id": "evt_test1",
        "type": "invoice.paid",
        "data": {"object": {
            "id": "in_test1",
            "amount_paid": 500,
            "currency": "usd",
            "metadata": {"x402_tx_hash": "0xabc", "x402_recipient": "0x987"},
        }},
    }).encode("utf-8")
    sig = make_test_signature(payload, secret)
    ok, reason, rec = proc.process(payload, sig)
    assert ok and rec.status == SettlementStatus.CONFIRMED and rec.x402_tx_hash == "0xabc"

    # 2. duplicate event idempotent
    ok, reason, rec2 = proc.process(payload, sig)
    assert ok and rec2 is None and "duplicate" in reason

    # 3. bad signature rejected
    ok, reason, _ = proc.process(payload, "t=1,v1=deadbeef")
    assert not ok

    # 4. payment_failed
    fail_payload = json.dumps({
        "id": "evt_test2", "type": "payment_intent.payment_failed",
        "data": {"object": {"id": "pi_1", "metadata": {"x402_tx_hash": "0xdef"}}},
    }).encode("utf-8")
    ok, _, rec = proc.process(fail_payload, make_test_signature(fail_payload, secret))
    assert ok and rec.status == SettlementStatus.FAILED

    # 5. refund reverses
    refund_payload = json.dumps({
        "id": "evt_test3", "type": "charge.refunded",
        "data": {"object": {"id": "ch_1", "metadata": {"x402_tx_hash": "0xabc"}}},
    }).encode("utf-8")
    proc.process(refund_payload, make_test_signature(refund_payload, secret))
    assert proc.ledger.by_tx_hash("0xabc")[-1].status == SettlementStatus.REFUNDED

    print("ALL 5 WEBHOOK TESTS PASSED.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if len(sys.argv) == 1:
        _tests()
    elif sys.argv[1] == "serve":
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
        run_test_server(port)
    elif sys.argv[1] == "replay" and len(sys.argv) >= 3:
        secret, previous = load_webhook_secrets_from_env()
        payload = open(sys.argv[2], "rb").read()
        proc = StripeWebhookProcessor(secret, previous_secrets=previous)
        sig = make_test_signature(payload, secret)
        ok, reason, rec = proc.process(payload, sig)
        print(json.dumps({"ok": ok, "reason": reason, "record": rec.to_dict() if rec else None}, indent=2))
    else:
        print("Usage: stripe_webhook_x402.py [serve [port] | replay <event.json>]")
        sys.exit(2)
