import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

_MOD_PATH = Path(__file__).resolve().parents[1] / "modules" / "payments" / "stripe_webhook.py"
_SPEC = importlib.util.spec_from_file_location("cra_stripe_webhook", _MOD_PATH)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

SettlementStatus = _MOD.SettlementStatus
StripeWebhookProcessor = _MOD.StripeWebhookProcessor
load_webhook_secrets_from_env = _MOD.load_webhook_secrets_from_env
make_test_signature = _MOD.make_test_signature
verify_stripe_signature = _MOD.verify_stripe_signature


class TestCRAStripeWebhookZeroExposure(unittest.TestCase):
    def test_fail_closed_when_env_secret_missing(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                load_webhook_secrets_from_env()

    def test_fail_closed_on_short_secret(self) -> None:
        with self.assertRaises(ValueError):
            StripeWebhookProcessor(b"short")

    def test_overlap_rotation_primary_and_previous(self) -> None:
        primary = b"whsec_cra_primary_signing_secret_0001"
        previous = b"whsec_cra_previous_signing_secret_0002"
        proc = StripeWebhookProcessor(primary, previous_secrets=[previous])

        payload_primary = json.dumps({
            "id": "evt_cra_p1",
            "type": "invoice.paid",
            "data": {"object": {"id": "in_1", "amount_paid": 1000, "currency": "usd", "metadata": {"x402_tx_hash": "0x111"}}},
        }).encode("utf-8")
        ok, _, rec = proc.process(payload_primary, make_test_signature(payload_primary, primary))
        self.assertTrue(ok)
        self.assertEqual(rec.status, SettlementStatus.CONFIRMED)

        payload_prev = json.dumps({
            "id": "evt_cra_p2",
            "type": "invoice.paid",
            "data": {"object": {"id": "in_2", "amount_paid": 2000, "currency": "usd", "metadata": {"x402_tx_hash": "0x222"}}},
        }).encode("utf-8")
        ok, _, rec = proc.process(payload_prev, make_test_signature(payload_prev, previous))
        self.assertTrue(ok)
        self.assertEqual(rec.status, SettlementStatus.CONFIRMED)

        # After removing previous secret (rotation drain), previous secret fails closed
        proc_drained = StripeWebhookProcessor(primary)
        ok, _, rec = proc_drained.process(payload_prev, make_test_signature(payload_prev, previous))
        self.assertFalse(ok)
        self.assertIsNone(rec)

    def test_stale_timestamp_and_non_numeric_rejected(self) -> None:
        primary = b"whsec_cra_primary_signing_secret_0001"
        payload = b'{"id":"evt_stale"}'
        ok, _ = verify_stripe_signature(
            payload, make_test_signature(payload, primary, timestamp=1000), primary, clock=1301
        )
        self.assertFalse(ok)
        ok, _ = verify_stripe_signature(payload, "t=notanumber,v1=" + "a" * 64, primary, clock=1301)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
