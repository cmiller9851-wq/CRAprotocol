"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)

Cryptographic provenance sealing. Reuses the CRA MerkleTree and the
reference-kernel canonical SHA-256 helpers. Empty leaf sets and placeholder
digests are rejected.

Stage seals form a hash chain. extract is the genesis seal
(previous_stage_sha256 is null). Each later stage embeds the prior stage
SHA-256 in its canonical payload before sealing, and records that same
digest on the seal object. A missing, placeholder, or mismatched link
fails closed.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from src.chain_of_custody.merkle import MerkleTree

from .canonical import canonicalize, is_full_digest, sha256_hex
from .errors import SealError

STAGE_ORDER = ("extract", "resolve", "build", "profile", "query", "evaluate")


def merkle_root_hex(leaves: Sequence[bytes]) -> str:
    if not leaves:
        raise SealError("Merkle seal refused: empty leaf partition")
    tree = MerkleTree(list(leaves))
    root = tree.root()
    if not root:
        raise SealError("Merkle seal refused: empty root")
    digest = root.hex()
    if not is_full_digest(digest):
        raise SealError("Merkle seal refused: placeholder or malformed digest")
    return digest


def leaf_digest(label: str, payload: Any) -> bytes:
    if not label:
        raise SealError("leaf label is required")
    return f"{label}:".encode("utf-8") + canonicalize(payload)


def bind_previous_stage(payload: dict[str, Any], previous_stage_sha256: str | None) -> dict[str, Any]:
    """Copy a stage payload and embed the prior stage digest before sealing."""
    if not isinstance(payload, dict):
        raise SealError("stage payload must be an object")
    if (
        "previous_stage_sha256" in payload
        and payload["previous_stage_sha256"] != previous_stage_sha256
    ):
        raise SealError("previous_stage_sha256 does not match the stage payload")
    bound = dict(payload)
    bound["previous_stage_sha256"] = previous_stage_sha256
    return bound


def seal_payload(stage: str, payload: Any, leaves: Sequence[bytes]) -> dict[str, Any]:
    if stage not in STAGE_ORDER and stage != "graph":
        raise SealError(f"unknown seal stage: {stage}")
    if not leaves:
        raise SealError(f"{stage}: empty leaf partition")
    previous = None
    if stage in STAGE_ORDER:
        if not isinstance(payload, dict) or "previous_stage_sha256" not in payload:
            raise SealError(f"{stage}: missing previous_stage_sha256")
        previous = payload["previous_stage_sha256"]
        _assert_previous_stage_sha256(stage, previous)
    body = canonicalize(payload)
    digest = sha256_hex(body)
    if not is_full_digest(digest):
        raise SealError(f"{stage}: placeholder or malformed SHA-256 digest")
    root = merkle_root_hex(leaves)
    seal = {
        "stage": stage,
        "sha256": digest,
        "merkle_root": root,
        "leaf_count": len(leaves),
        "algorithm": "SHA-256+CRA-MerkleTree",
    }
    if stage in STAGE_ORDER:
        seal["previous_stage_sha256"] = previous
    _assert_seal_shape(seal)
    return seal


def verify_seal(stage: str, payload: Any, leaves: Sequence[bytes], seal: dict[str, Any]) -> bool:
    if not isinstance(seal, dict):
        raise SealError(f"{stage}: missing stage seal")
    if stage in STAGE_ORDER:
        if not isinstance(payload, dict) or "previous_stage_sha256" not in payload:
            raise SealError(f"{stage}: missing previous_stage_sha256")
        if "previous_stage_sha256" not in seal:
            raise SealError(f"{stage}: missing previous_stage_sha256")
        _assert_previous_stage_sha256(stage, payload["previous_stage_sha256"])
        _assert_previous_stage_sha256(stage, seal["previous_stage_sha256"])
        if payload["previous_stage_sha256"] != seal["previous_stage_sha256"]:
            raise SealError(f"{stage}: previous_stage_sha256 mismatch")
    expected = seal_payload(stage, payload, leaves)
    if stage in STAGE_ORDER and seal.get("previous_stage_sha256") != expected["previous_stage_sha256"]:
        raise SealError(f"{stage}: previous_stage_sha256 mismatch")
    return (
        seal.get("sha256") == expected["sha256"]
        and seal.get("merkle_root") == expected["merkle_root"]
        and seal.get("leaf_count") == expected["leaf_count"]
        and seal.get("stage") == expected["stage"]
    )


def seal_graph(nodes: Sequence[dict[str, Any]], edges: Sequence[dict[str, Any]]) -> dict[str, Any]:
    leaves = [leaf_digest("node", node) for node in nodes] + [
        leaf_digest("edge", edge) for edge in edges
    ]
    payload = {"nodes": list(nodes), "edges": list(edges)}
    return seal_payload("graph", payload, leaves)


def assert_unique_stage_seals(seals: dict[str, dict[str, Any]]) -> None:
    seen_sha: dict[str, str] = {}
    seen_root: dict[str, str] = {}
    for stage in STAGE_ORDER:
        seal = seals.get(stage)
        if not isinstance(seal, dict):
            raise SealError(f"missing stage seal: {stage}")
        _assert_seal_shape(seal)
        digest = seal["sha256"]
        root = seal["merkle_root"]
        if digest in seen_sha:
            raise SealError(
                f"unmapped stub collision: {stage} SHA-256 matches {seen_sha[digest]}"
            )
        if root in seen_root:
            raise SealError(
                f"unmapped stub collision: {stage} Merkle root matches {seen_root[root]}"
            )
        seen_sha[digest] = stage
        seen_root[root] = stage
    graph_seal = seals.get("graph")
    if not isinstance(graph_seal, dict):
        raise SealError("missing overall graph Merkle seal")
    _assert_seal_shape(graph_seal)
    verify_stage_chain(seals)


def verify_stage_chain(seals: dict[str, dict[str, Any]]) -> None:
    """Fail closed unless each stage seal commits to the prior stage digest."""
    if not isinstance(seals, dict):
        raise SealError("missing stage seals")
    previous_digest: str | None = None
    for stage in STAGE_ORDER:
        seal = seals.get(stage)
        if not isinstance(seal, dict):
            raise SealError(f"missing stage seal: {stage}")
        _assert_seal_shape(seal)
        if seal.get("stage") != stage:
            raise SealError(f"{stage}: seal stage label mismatch")
        if "previous_stage_sha256" not in seal:
            raise SealError(f"{stage}: missing previous_stage_sha256")
        previous = seal["previous_stage_sha256"]
        _assert_previous_stage_sha256(stage, previous)
        if stage != "extract" and previous != previous_digest:
            raise SealError(
                f"{stage}: previous_stage_sha256 does not match the upstream stage digest"
            )
        previous_digest = seal["sha256"]


def stage_chain_materials(
    *,
    extraction: dict[str, Any],
    resolution: dict[str, Any],
    graph: dict[str, Any],
    profiles: dict[str, Any],
    queries: dict[str, Any],
    evaluation: dict[str, Any],
) -> list[tuple[str, dict[str, Any], list[bytes]]]:
    """Canonical unbound payloads and leaves for the six-stage hash chain."""
    extract_payload = {
        "entities": extraction["entities"],
        "facts": extraction["facts"],
        "source_id": extraction["source_id"],
    }
    extract_leaves = leaves_for_records("entity", extraction["entities"]) + leaves_for_records(
        "fact", extraction["facts"]
    )
    resolve_payload = {
        "entities": resolution["entities"],
        "facts": resolution["facts"],
        "merged_aliases": resolution["merged_aliases"],
        "flagged_for_review": resolution["flagged_for_review"],
    }
    resolve_leaves = (
        leaves_for_records("entity", resolution["entities"])
        + leaves_for_records("fact", resolution["facts"])
        + leaves_for_records("alias", resolution["merged_aliases"] or [{"status": "none"}])
        + leaves_for_records("conflict", resolution["flagged_for_review"] or [{"status": "none"}])
    )
    build_payload = {"nodes": graph["nodes"], "edges": graph["edges"]}
    build_leaves = leaves_for_records("node", graph["nodes"]) + leaves_for_records(
        "edge", graph["edges"]
    )
    profile_records = [
        {"id": key, **value} for key, value in sorted(profiles["profiles"].items())
    ]
    query_leaves = leaves_for_records("query", queries["queries"])
    evaluate_leaves = leaves_for_records(
        "evaluate",
        [
            {"kind": "entities", **evaluation["entities"]},
            {"kind": "relations", **evaluation["relations"]},
            {"kind": "limitations", "limitations": evaluation["limitations"]},
        ],
    )
    return [
        ("extract", extract_payload, extract_leaves),
        ("resolve", resolve_payload, resolve_leaves),
        ("build", build_payload, build_leaves),
        ("profile", profiles, leaves_for_records("profile", profile_records)),
        ("query", queries, query_leaves),
        ("evaluate", evaluation, evaluate_leaves),
    ]


def seal_stage_chain(
    materials: Sequence[tuple[str, dict[str, Any], Sequence[bytes]]],
) -> dict[str, Any]:
    """Seal extract -> resolve -> build -> profile -> query -> evaluate."""
    seals: dict[str, dict[str, Any]] = {}
    bound_payloads: dict[str, dict[str, Any]] = {}
    previous: str | None = None
    for index, (stage, payload, leaves) in enumerate(materials):
        if index >= len(STAGE_ORDER) or stage != STAGE_ORDER[index]:
            raise SealError(f"stage chain out of order: {stage}")
        bound = bind_previous_stage(payload, previous)
        seal = seal_payload(stage, bound, leaves)
        seals[stage] = seal
        bound_payloads[stage] = bound
        previous = seal["sha256"]
    if tuple(seals) != STAGE_ORDER:
        raise SealError("stage chain is missing a sealed stage")
    verify_stage_chain(seals)
    return {"seals": seals, "payloads": bound_payloads}


def assert_stage_seals(
    materials: Sequence[tuple[str, dict[str, Any], Sequence[bytes]]],
    seals: dict[str, dict[str, Any]],
) -> None:
    """Recompute the stage chain and reject any digest that no longer binds it."""
    verify_stage_chain(seals)
    expected = seal_stage_chain(materials)["seals"]
    for stage in STAGE_ORDER:
        actual = seals.get(stage)
        if actual != expected[stage]:
            raise SealError(
                f"{stage}: previous_stage_sha256 chain mismatch; downstream stage seal is invalid"
            )


def _assert_previous_stage_sha256(stage: str, previous: Any) -> None:
    if stage == "extract":
        if previous is not None:
            raise SealError(
                "extract: previous_stage_sha256 must be null at the genesis seal"
            )
        return
    if stage not in STAGE_ORDER:
        raise SealError(f"{stage}: previous_stage_sha256 is not a stage-chain link")
    if not isinstance(previous, str) or not is_full_digest(previous):
        raise SealError(
            f"{stage}: previous_stage_sha256 is missing, truncated, or a placeholder"
        )


def _assert_seal_shape(seal: dict[str, Any]) -> None:
    if not is_full_digest(str(seal.get("sha256", ""))):
        raise SealError("seal SHA-256 is missing, truncated, or a placeholder")
    if not is_full_digest(str(seal.get("merkle_root", ""))):
        raise SealError("seal Merkle root is missing, truncated, or a placeholder")
    leaf_count = seal.get("leaf_count")
    if not isinstance(leaf_count, int) or isinstance(leaf_count, bool) or leaf_count < 1:
        raise SealError("seal leaf_count must be a positive integer")
    stage = seal.get("stage")
    if stage in STAGE_ORDER:
        if "previous_stage_sha256" not in seal:
            raise SealError(f"{stage}: missing previous_stage_sha256")
        _assert_previous_stage_sha256(stage, seal["previous_stage_sha256"])


def leaves_for_records(label: str, records: Iterable[Any]) -> list[bytes]:
    leaves = [leaf_digest(label, record) for record in records]
    if not leaves:
        raise SealError(f"{label}: empty leaf partition")
    return leaves
