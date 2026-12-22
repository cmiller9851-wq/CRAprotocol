"""CRA x SAEL governance gate tests + Stripe settlement caller wiring.

Origin: Cory Michael Miller, QuickPrompt Solutions (SAEL v1.0.1).
"""
import json
import unittest

from modules.governance.gate import evaluate, evaluate_all, verify_chain

TS = "2026-12-22T19:54:34Z"
OK = {"id": "a", "action": "x",
      "gate1": {"type": "human_authority_key", "verified": True, "ref": "cory"},
      "gate3": {"type": "onchain_tx", "verified": True, "ref": "0xabc"},
      "remediation": "none"}


class TestGate(unittest.TestCase):
    def test_allow_all_gates(self):
        self.assertEqual(evaluate(OK, ts=TS)["disposition"], "ALLOW")

    def test_unilateral_blocked(self):
        i = {**OK, "gate1": {"type": "counterparty_signature", "verified": True,
                             "ref": "x", "unilateral": True}}
        self.assertEqual(evaluate(i, ts=TS)["disposition"], "BLOCKED")

    def test_arweave_not_gate3(self):
        i = {**OK, "gate3": {"type": "arweave_anchor", "verified": True, "ref": "tx"}}
        r = evaluate(i, ts=TS)
        self.assertEqual(r["disposition"], "BLOCKED")
        self.assertFalse(r["gates"]["gate3_external_finality"]["pass"])

    def test_missing_blocked(self):
        self.assertEqual(evaluate({"id": "b", "action": "y"}, ts=TS)["disposition"], "BLOCKED")

    def test_unverified_blocked(self):
        i = {**OK, "gate1": {"type": "scoped_token", "verified": False, "ref": "k"}}
        self.assertEqual(evaluate(i, ts=TS)["disposition"], "BLOCKED")

    def test_deterministic(self):
        self.assertEqual(evaluate(OK, ts=TS), evaluate(OK, ts=TS))

    def test_chain_links_and_tamper(self):
        rs = evaluate_all([OK, {**OK, "id": "c"}], TS)
        self.assertTrue(verify_chain(rs))
        rs[1]["proof_chain"][0]["previous_stage_sha256"] = "f" * 64
        self.assertFalse(verify_chain(rs))

    def test_sael_attribution(self):
        self.assertIn("Cory Michael Miller", evaluate(OK, ts=TS)["sael"]["origin"])


class TestStripeSettlementCaller(unittest.TestCase):
    """Real caller: StripeWebhookProcessor.process gates CONFIRMED settlements."""

    SECRET = b"gate-caller-test-secret-0123456789"

    def _proc(self, calls=None):
        from modules.payments.stripe_webhook import StripeWebhookProcessor
        return StripeWebhookProcessor(
            self.SECRET,
            on_settlement=(calls.append if calls is not None else None),
        )

    def _send(self, proc, event):
        from modules.payments.stripe_webhook import make_test_signature
        payload = json.dumps(event).encode("utf-8")
        return proc.process(payload, make_test_signature(payload, self.SECRET))

    def test_confirmed_settlement_allowed_with_gate_receipt(self):
        calls = []
        proc = self._proc(calls)
        ok, _, rec = self._send(proc, {
            "id": "evt_gate_ok", "type": "invoice.paid",
            "data": {"object": {"id": "in_gate1", "amount_paid": 500,
                                "currency": "usd",
                                "metadata": {"x402_tx_hash": "0xabc"}}},
        })
        self.assertTrue(ok)
        self.assertEqual(rec.status.value, "CONFIRMED")
        gate = rec.metadata["cra_gate"]
        self.assertEqual(gate["disposition"], "ALLOW")
        self.assertEqual(gate["external_anchor"], "in_gate1")
        self.assertEqual(len(gate["receipt_sha256"]), 64)
        self.assertEqual(len(calls), 1)

    def test_confirmed_without_stripe_object_id_blocked_fail_closed(self):
        calls = []
        proc = self._proc(calls)
        ok, reason, rec = self._send(proc, {
            "id": "evt_gate_blocked", "type": "invoice.paid",
            "data": {"object": {"amount_paid": 500, "currency": "usd",
                                "metadata": {"x402_tx_hash": "0xabc"}}},
        })
        self.assertFalse(ok)
        self.assertIsNone(rec)
        self.assertIn("CRA gate blocked", reason)
        self.assertEqual(proc.ledger.records, {})
        self.assertEqual(calls, [])
        # Not marked seen: a corrected redelivery can still confirm.
        ok2, _, rec2 = self._send(proc, {
            "id": "evt_gate_blocked", "type": "invoice.paid",
            "data": {"object": {"id": "in_gate2", "amount_paid": 500,
                                "currency": "usd",
                                "metadata": {"x402_tx_hash": "0xabc"}}},
        })
        self.assertTrue(ok2)
        self.assertEqual(rec2.status.value, "CONFIRMED")

    def test_failed_event_not_gated(self):
        proc = self._proc()
        ok, _, rec = self._send(proc, {
            "id": "evt_gate_failed", "type": "payment_intent.payment_failed",
            "data": {"object": {"amount": 500, "currency": "usd", "metadata": {}}},
        })
        self.assertTrue(ok)
        self.assertEqual(rec.status.value, "FAILED")
        self.assertIsNone(rec.metadata["cra_gate"])


if __name__ == "__main__":
    unittest.main()
