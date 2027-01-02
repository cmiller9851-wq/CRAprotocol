#!/usr/bin/env python3
"""CRA x SAEL v1.0.1 deterministic governance gate. Origin: Cory Michael Miller (@vccmac), QuickPrompt Solutions.
Reasoning/prose = untrusted proposal. Only gate PASS x3 moves state. Fail-closed."""
import hashlib, json, sys
from datetime import datetime, timezone

SAEL = {"license": "SAEL v1.0.1", "origin": "Cory Michael Miller (@vccmac)",
        "entity": "QuickPrompt Solutions", "framework": "CRA Protocol"}
GATE1_TYPES = {"human_authority_key", "scoped_token", "counterparty_signature",
               "obligor_signature_delivered", "court_order"}
GATE3_TYPES = {"bank_ledger", "stripe_treasury", "brokerage_statement", "cap_table",
               "transfer_agent", "delivery_receipt", "onchain_tx", "ci_pass", "ucc_filing"}
# Explicitly never satisfy Gate 3 (provenance only)
PROVENANCE_ONLY = {"arweave_anchor", "local_log", "self_authored_manifest", "html_json"}

def canonical(o): return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
def sha(o): return hashlib.sha256(canonical(o).encode()).hexdigest()

def _gate1(ev):
    if not isinstance(ev, dict): return False, "missing authority evidence"
    if ev.get("unilateral"): return False, "unilateral manifest never passes Gate 1"
    if ev.get("type") not in GATE1_TYPES: return False, f"authority type not accepted: {ev.get('type')}"
    if ev.get("verified") is not True: return False, "authority not verified"
    if not ev.get("ref"): return False, "authority ref missing"
    return True, "pass"

def _gate3(ev):
    if not isinstance(ev, dict): return False, "missing external finality anchor"
    if ev.get("type") in PROVENANCE_ONLY: return False, "provenance only, not external finality"
    if ev.get("type") not in GATE3_TYPES: return False, f"anchor type not accepted: {ev.get('type')}"
    if ev.get("verified") is not True: return False, "anchor not verified"
    if not ev.get("ref"): return False, "anchor ref missing"
    return True, "pass"

def _gate2(stages, initial_prev):
    """Real Gate 2 check: recompute every stage hash and verify linkage."""
    prev = initial_prev
    for s in stages:
        if s.get("previous_stage_sha256") != prev:
            return False, "hash chain linkage broken"
        rec = {k: v for k, v in s.items() if k != "sha256"}
        if sha(rec) != s.get("sha256"):
            return False, "hash chain recomputation mismatch"
        prev = s["sha256"]
    return True, "sha256 hash chain recomputed and linked, SAEL attribution"

def evaluate(item, previous_stage_sha256=None, ts=None):
    """item: {id, action, gate1:{type,verified,ref,unilateral?}, gate3:{...}, remediation}"""
    ts = ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prev = previous_stage_sha256 or ("0" * 64)
    initial_prev = prev
    g1, r1 = _gate1(item.get("gate1"))
    g3, r3 = _gate3(item.get("gate3"))
    stages = []
    for name, payload in [("input", {"id": item["id"], "action": item["action"]}),
                          ("policy", {"gate1": g1, "gate1_reason": r1, "gate3": g3, "gate3_reason": r3, "sael": SAEL}),
                          ("output", {"disposition": "ALLOW" if (g1 and g3) else "BLOCKED"})]:
        rec = {"stage": name, "utc": ts, "previous_stage_sha256": prev, "payload": payload}
        rec["sha256"] = sha(rec)
        stages.append(rec); prev = rec["sha256"]
    g2, r2 = _gate2(stages, initial_prev)
    allow = g1 and g2 and g3
    return {"id": item["id"], "action": item["action"], "disposition": "ALLOW" if allow else "BLOCKED",
            "gates": {"gate1_authority": {"pass": g1, "reason": r1},
                      "gate2_provenance": {"pass": g2, "reason": r2},
                      "gate3_external_finality": {"pass": g3, "reason": r3}},
            "proof_chain": stages,
            "external_anchor": (item.get("gate3") or {}).get("ref") if g3 else None,
            "sael": SAEL, "remediation": None if allow else item.get("remediation"),
            "receipt_sha256": prev}

def verify_chain(receipts):
    """Verify every receipt field, not only hash linkage.

    Attribution (sael origin/license/entity/framework), disposition/gate
    consistency, stage order, stage hash recomputation (when payload is
    present, as in current receipts), linkage, and receipt_sha256 are all
    checked. Legacy receipts whose proof_chain strips payloads still get
    attribution, disposition, linkage, and receipt-hash checks.
    """
    prev = "0" * 64
    for r in receipts:
        if not isinstance(r, dict): return False
        if r.get("sael") != SAEL: return False
        gates = r.get("gates") or {}
        try:
            passes = [gates[k]["pass"] for k in
                      ("gate1_authority", "gate2_provenance", "gate3_external_finality")]
        except (KeyError, TypeError):
            return False
        if not all(isinstance(x, bool) for x in passes): return False
        if r.get("disposition") != ("ALLOW" if all(passes) else "BLOCKED"): return False
        chain = r.get("proof_chain")
        if not isinstance(chain, list) or [s.get("stage") for s in chain] != ["input", "policy", "output"]:
            return False
        for s in chain:
            if s.get("previous_stage_sha256") != prev: return False
            if "payload" in s:
                rec = {k: v for k, v in s.items() if k != "sha256"}
                if sha(rec) != s.get("sha256"): return False
                # Policy stage carries attribution inside the hashed payload.
                if s["stage"] == "policy" and (s["payload"] or {}).get("sael") != SAEL:
                    return False
                if s["stage"] == "input" and ((s["payload"] or {}).get("id") != r.get("id")
                                              or (s["payload"] or {}).get("action") != r.get("action")):
                    return False
                if s["stage"] == "output" and (s["payload"] or {}).get("disposition") != r.get("disposition"):
                    return False
            prev = s["sha256"]
        if r.get("receipt_sha256") != prev: return False
    return True

def evaluate_all(items, ts=None):
    out, prev = [], None
    for it in items:
        r = evaluate(it, prev, ts); out.append(r); prev = r["receipt_sha256"]
    assert verify_chain(out)
    return out

if __name__ == "__main__":
    data = json.load(open(sys.argv[1]))
    print(json.dumps(evaluate_all(data["items"], data.get("ts")), indent=2))
