import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.governance.gate import evaluate, verify_chain

ITEM = {"id": "1", "action": "x",
        "gate1": {"type": "court_order", "verified": True, "ref": "a"},
        "gate3": {"type": "bank_ledger", "verified": True, "ref": "b"}}


class ReceiptAttributionTest(unittest.TestCase):
    def setUp(self):
        self.receipt = evaluate(ITEM, ts="2027-01-01T00:00:00Z")

    def test_valid_receipt_verifies(self):
        self.assertTrue(verify_chain([self.receipt]))

    def test_tampered_attribution_fails(self):
        for field in ("origin", "license", "entity", "framework"):
            tampered = copy.deepcopy(self.receipt)
            tampered["sael"][field] = "Someone Else"
            self.assertFalse(verify_chain([tampered]), field)

    def test_tampered_disposition_and_receipt_hash_fail(self):
        for mutate in (
            lambda r: r.update(disposition="BLOCKED"),
            lambda r: r.update(receipt_sha256="f" * 64),
            lambda r: r["proof_chain"][1]["payload"].update(sael={}),
            lambda r: r["proof_chain"][0]["payload"].update(action="other"),
        ):
            tampered = copy.deepcopy(self.receipt)
            mutate(tampered)
            self.assertFalse(verify_chain([tampered]))

    def test_legacy_payload_stripped_receipt_still_checked(self):
        legacy = copy.deepcopy(self.receipt)
        for stage in legacy["proof_chain"]:
            stage.pop("payload", None)
        self.assertTrue(verify_chain([legacy]))
        legacy["sael"] = {"license": "FAKE", "origin": "Someone Else",
                          "entity": "Other", "framework": "Other"}
        self.assertFalse(verify_chain([legacy]))


if __name__ == "__main__":
    unittest.main()
