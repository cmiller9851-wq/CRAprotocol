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

import httpx
import pytest

from modules.supervisor import service
from modules.supervisor.service import app

ADMIN_TOKEN = "sweep-admin-test-token-0123456789"


class _FakeSweepEngine:
    """Records sweep calls; never touches the network or a live wallet."""

    def __init__(self):
        self.dry_run = True
        self.calls = []

    def sweep(self, force=False):
        self.calls.append(force)
        return {"status": "simulated", "force": force, "dry_run": self.dry_run}

    def status(self):
        return {"mode": "dry-run", "dry_run": self.dry_run}


@pytest.fixture()
def fake_engine(monkeypatch):
    fake = _FakeSweepEngine()
    monkeypatch.setattr(service, "sweep_engine", fake)
    monkeypatch.delenv("SWEEP_FORCE_ENABLED", raising=False)
    return fake


async def _post_sweep(params=None, headers=None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.post("/sweep", params=params or {}, headers=headers or {})


@pytest.mark.asyncio
async def test_sweep_fails_closed_when_admin_token_unset(fake_engine, monkeypatch):
    monkeypatch.delenv("SWEEP_ADMIN_TOKEN", raising=False)
    for params in ({}, {"force": "true"}):
        r = await _post_sweep(params=params)
        assert r.status_code == 503
    assert fake_engine.calls == []


@pytest.mark.asyncio
async def test_sweep_fails_closed_when_admin_token_too_short(fake_engine, monkeypatch):
    monkeypatch.setenv("SWEEP_ADMIN_TOKEN", "short")
    r = await _post_sweep(headers={"Authorization": "Bearer short"})
    assert r.status_code == 503
    assert fake_engine.calls == []


@pytest.mark.asyncio
async def test_sweep_rejects_missing_and_wrong_token(fake_engine, monkeypatch):
    monkeypatch.setenv("SWEEP_ADMIN_TOKEN", ADMIN_TOKEN)
    r = await _post_sweep(params={"force": "true"})
    assert r.status_code == 401
    r = await _post_sweep(headers={"Authorization": "Bearer wrong-token-0123456789"})
    assert r.status_code == 401
    r = await _post_sweep(headers={"X-Sweep-Admin-Token": "wrong-token-0123456789"})
    assert r.status_code == 401
    assert fake_engine.calls == []


@pytest.mark.asyncio
async def test_sweep_with_admin_token_runs_unforced(fake_engine, monkeypatch):
    monkeypatch.setenv("SWEEP_ADMIN_TOKEN", ADMIN_TOKEN)
    r = await _post_sweep(headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    assert r.status_code == 200
    assert fake_engine.calls == [False]

    r = await _post_sweep(headers={"X-Sweep-Admin-Token": ADMIN_TOKEN})
    assert r.status_code == 200
    assert fake_engine.calls == [False, False]


@pytest.mark.asyncio
async def test_force_requires_explicit_enable_env(fake_engine, monkeypatch):
    monkeypatch.setenv("SWEEP_ADMIN_TOKEN", ADMIN_TOKEN)
    headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}

    # Authenticated, but force not enabled in the environment -> 403, no sweep.
    r = await _post_sweep(params={"force": "true"}, headers=headers)
    assert r.status_code == 403
    monkeypatch.setenv("SWEEP_FORCE_ENABLED", "0")
    r = await _post_sweep(params={"force": "true"}, headers=headers)
    assert r.status_code == 403
    assert fake_engine.calls == []

    # Explicitly enabled -> force is honored, but dry-run is never bypassed.
    monkeypatch.setenv("SWEEP_FORCE_ENABLED", "1")
    r = await _post_sweep(params={"force": "true"}, headers=headers)
    assert r.status_code == 200
    assert fake_engine.calls == [True]
    assert fake_engine.dry_run is True
    assert r.json()["dry_run"] is True
    assert r.json()["status"] == "simulated"
