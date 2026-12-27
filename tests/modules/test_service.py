"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 QuickPrompt Solutions™ / Miller Sovereign Holdings
Authors: QuickPrompt Solutions™ — Cory Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
Distribution or relicensing without explicit sovereign license grant is prohibited.
"""
import os

# Runtime HMAC secret must be present before the service module constructs the gateway.
os.environ.setdefault("X402_HMAC_SECRET", "service-test-hmac-secret-0123456789")
os.environ.setdefault("X402_RECIPIENT", "0x" + "11" * 20)

import pytest
import httpx
from modules.payments.x402_core import X402Signer
from modules.supervisor.service import app, startup, shutdown, gateway, _usdc_to_micro_units


def _signed_payment_header() -> dict:
    secret = os.environ["X402_HMAC_SECRET"].encode("utf-8")
    signer = X402Signer(secret, default_recipient=gateway.recipient)
    header = signer.create_authorization_header(
        amount=_usdc_to_micro_units(gateway.default_price),
        recipient=gateway.recipient,
    )
    return {"X402-Payment": header}


@pytest.mark.asyncio
async def test_service_health_and_endpoints():
    await startup()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        # 1. free endpoints
        r = await c.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"

        # 2. unpaid protected endpoint -> 402 challenge
        r = await c.post("/tasks/enqueue", json={"agent": "telemetry-worker", "payload": {"vid": "veh_0"}})
        assert r.status_code == 402
        assert r.headers.get("X402-Required") == "true"
        body = r.json()
        assert body["protocol"] == "x402"
        assert body["amount"] == gateway.default_price

        # 3. dummy tokens are rejected
        r = await c.post(
            "/tasks/enqueue",
            json={"agent": "telemetry-worker", "payload": {"vid": "veh_0"}},
            headers={"X402-Payment": "test_pass_through"},
        )
        assert r.status_code == 402

        # 4. paid call succeeds + settlement header attached
        r = await c.post(
            "/tasks/enqueue",
            json={"agent": "telemetry-worker", "payload": {"vid": "veh_0"}},
            headers=_signed_payment_header(),
        )
        assert r.status_code == 200
        assert "task_id" in r.json()
        assert r.headers.get("X402-Settlement-Status") == "CONFIRMED"

        # 5. unknown agent -> 400
        r = await c.post(
            "/tasks/enqueue",
            json={"agent": "no-such-agent", "payload": {}},
            headers=_signed_payment_header(),
        )
        assert r.status_code == 400

        # 6. tasks list (free read)
        r = await c.get("/tasks")
        assert "summary" in r.json()

        # 7. paid telemetry matrix
        coords = [(-76.920, 40.290), (-76.884, 40.264), (-77.009, 40.214)]
        r = await c.post(
            "/telemetry/matrix",
            json={"coords": coords, "labels": ["A", "B", "C"]},
            headers=_signed_payment_header(),
        )
        assert r.status_code == 200
        assert len(r.json()["etas_min"]) == 3

        # 8. events list
        r = await c.get("/events")
        assert len(r.json()["events"]) >= 1

        # 9. revenue summary records the settlements
        r = await c.get("/revenue")
        assert r.status_code == 200
        rev = r.json()
        assert rev["settlements_count"] >= 3
        assert rev["total_revenue_usdc"] > 0

        # 10. sweep status endpoint + sweep section in revenue
        assert "sweep" in rev
        assert rev["primary_wallet"].startswith("0x")
        r = await c.get("/sweep")
        assert r.status_code == 200
        sw = r.json()
        assert "primary_wallet" in sw
        assert "sweep_destination" in sw
        assert sw["mode"] == "dry-run"

    await shutdown()
