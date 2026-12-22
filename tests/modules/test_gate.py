"""CRA x SAEL governance gate tests. Caller wiring tests live in
tests/modules/test_payments.py (CI-listed suite).

Origin: Cory Michael Miller, QuickPrompt Solutions (SAEL v1.0.1).
"""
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


if __name__ == "__main__":
    unittest.main()
