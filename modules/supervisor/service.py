"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 QuickPrompt Solutions™ / Miller Sovereign Holdings
Authors: QuickPrompt Solutions™ — Cory Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
Distribution or relicensing without explicit sovereign license grant is prohibited.
"""

import asyncio
import os
import time
from typing import Any, Dict, List, Tuple, Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from modules.supervisor import (
    Supervisor,
    AgentSpec,
    RetryPolicy,
    AgentStatus,
)
from modules.telemetry import MapboxClient, DistanceMatrixProcessor, make_synthetic_fleet
from modules.payments.middleware import X402PaywallMiddleware
from modules.payments.cdp_sweep import (
    CdpSweepEngine,
    PRIMARY_WALLET,
    DEFAULT_SWEEP_DESTINATION,
)

app = FastAPI(title="CRA Supervisor & Telemetry Runtime", version="1.0.0")

_supervisor: Supervisor | None = None
_fleet = None


# ---------------------------------------------------------------------------
# Settlement gateway: verifies X402-Payment headers, records revenue
# ---------------------------------------------------------------------------
class SettlementGateway:
    def __init__(self, recipient: str, default_price: float = 0.01):
        self.recipient = recipient
        self.default_price = default_price
        self.ledger: List[Dict[str, Any]] = []

    def verify(self, header: str, expected_amount: float = None) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        if not isinstance(header, str) or not header.strip():
            return False, "empty payment header", None
        header = header.strip()
        # Fail closed: no dev/mock/demo tokens and no bare transaction
        # hashes are accepted as payment proof. A header is only valid
        # after cryptographic x402 verification with an operator-configured
        # secret (X402_ENABLED=1 + X402_SIGNING_SECRET); x402 is off by
        # default, so verification rejects until explicitly configured.
        if os.environ.get("X402_ENABLED", "").strip().lower() not in {"1", "true", "yes"}:
            return False, "x402 verification is disabled", None
        secret = os.environ.get("X402_SIGNING_SECRET", "")
        if not secret:
            return False, "x402 signing secret is not configured", None
        from modules.payments.x402_core import X402Verifier, X402VerifyWrapper
        amount_micro = int(round((expected_amount or self.default_price) * 1_000_000))
        result = X402VerifyWrapper(X402Verifier(secret.encode("utf-8"))).verify(
            header, amount_micro, self.recipient
        )
        if not result.success:
            return False, result.error_code.value, None
        rec = {"tx_hash": result.payload.get("tx_hash"),
               "amount_usdc": expected_amount or self.default_price,
               "rail": "x402", "timestamp": time.time()}
        self.ledger.append(rec)
        return True, "OK", rec

    def revenue_summary(self) -> Dict[str, Any]:
        return {
            "settlements_count": len(self.ledger),
            "total_revenue_usdc": round(sum(r["amount_usdc"] for r in self.ledger), 4),
            "primary_wallet": self.recipient,
            "default_price_usdc": self.default_price,
            "latest_settlements": self.ledger[-50:],
        }


gateway = SettlementGateway(
    recipient=os.environ.get("X402_RECIPIENT", PRIMARY_WALLET),
    default_price=float(os.environ.get("X402_PRICE_USDC", "0.01")),
)

sweep_engine = CdpSweepEngine(
    primary_wallet=os.environ.get("X402_RECIPIENT", PRIMARY_WALLET),
    sweep_destination=os.environ.get("SWEEP_DESTINATION", DEFAULT_SWEEP_DESTINATION),
    min_threshold_usdc=float(os.environ.get("SWEEP_THRESHOLD_USDC", "5.0")),
    cooldown_seconds=int(os.environ.get("SWEEP_COOLDOWN_SECONDS", "1800")),
    dry_run=os.environ.get("SWEEP_LIVE", "0") != "1",
)

if os.environ.get("X402_PAYWALL_ENABLED", "1") == "1":
    app.add_middleware(
        X402PaywallMiddleware,
        verifier=gateway,
        protected_prefixes={"/telemetry/", "/tasks/"},
        exempt_paths={"/health", "/docs", "/openapi.json", "/redoc", "/revenue", "/events", "/tasks", "/sweep"},
        default_price_usdc=gateway.default_price,
        recipient_address=gateway.recipient,
    )


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def startup():
    global _supervisor, _fleet
    _supervisor = Supervisor()
    policy = RetryPolicy(
        max_attempts=int(os.environ.get("RETRY_MAX_ATTEMPTS", "5")),
        base_backoff_s=float(os.environ.get("RETRY_BASE_BACKOFF", "0.25")),
        jitter=True,
    )
    hb = float(os.environ.get("HEARTBEAT_INTERVAL", "0.5"))

    async def telemetry_worker(payload):
        fleet = _fleet or make_synthetic_fleet(seed=7)
        sp = fleet.get(payload.get("vid", "veh_0"))
        return sp.stats().to_dict() if sp else None

    async def matrix_worker(payload):
        client = MapboxClient()
        coords = [tuple(c) for c in payload.get("coords", [])]
        mat = client.matrix(coords)
        return DistanceMatrixProcessor(mat).eta_matrix_minutes()

    async def sweep_worker(payload):
        force = payload.get("force", False) if isinstance(payload, dict) else False
        return await asyncio.to_thread(sweep_engine.sweep, force)

    _supervisor.register(AgentSpec("telemetry-worker", telemetry_worker, policy, heartbeat_interval_s=hb))
    _supervisor.register(AgentSpec("matrix-worker", matrix_worker, policy, heartbeat_interval_s=hb))
    _supervisor.register(AgentSpec("sweep-agent", sweep_worker, policy, heartbeat_interval_s=60.0))
    await _supervisor.start()


@app.on_event("shutdown")
async def shutdown():
    if _supervisor:
        await _supervisor.stop(drain_timeout=1.0)


# ---------------------------------------------------------------------------
# Observability (free)
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    if _supervisor is None:
        raise HTTPException(503, "not ready")
    st = _supervisor.status()
    ok = any(v in (AgentStatus.RUNNING, AgentStatus.STARTING) for v in st.values())
    return JSONResponse(
        {"status": "healthy" if ok else "degraded", "agents": {k: v.value for k, v in st.items()}},
        status_code=200 if ok else 503,
    )


@app.get("/tasks")
async def list_tasks():
    return {"summary": _supervisor.ledger.summary(), "records": _supervisor.ledger.export()[-100:]}


@app.get("/events")
async def list_events(kind: str | None = None):
    return {"events": _supervisor.events(kind)[-200:]}


@app.get("/revenue")
async def revenue():
    data = gateway.revenue_summary()
    data["sweep"] = await asyncio.to_thread(sweep_engine.status)
    return data


@app.get("/sweep")
async def sweep_status():
    return await asyncio.to_thread(sweep_engine.status)


@app.post("/sweep")
async def run_sweep(force: bool = False):
    return await asyncio.to_thread(sweep_engine.sweep, force=force)


# ---------------------------------------------------------------------------
# Protected paid endpoints (x402 paywall enforced by middleware)
# ---------------------------------------------------------------------------
@app.post("/tasks/enqueue")
async def enqueue(body: Dict[str, Any]):
    agent = body.get("agent", "telemetry-worker")
    payload = body.get("payload", {})
    try:
        rec = _supervisor.enqueue(agent, payload)
    except KeyError as e:
        raise HTTPException(400, str(e))
    return rec.to_dict()


@app.post("/telemetry/matrix")
async def matrix(body: Dict[str, Any]):
    coords = [tuple(c) for c in body.get("coords", [])]
    client = MapboxClient()
    mat = client.matrix(coords)
    proc = DistanceMatrixProcessor(mat, labels=body.get("labels"))
    return {"etas_min": proc.eta_matrix_minutes(), "anomalies": len(proc.congestion_anomalies())}
