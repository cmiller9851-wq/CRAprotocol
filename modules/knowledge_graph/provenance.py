"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)

Cryptographic provenance sealing. Reuses the CRA MerkleTree and the
reference-kernel canonical SHA-256 helpers. Empty leaf sets and placeholder
digests are rejected.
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


def seal_payload(stage: str, payload: Any, leaves: Sequence[bytes]) -> dict[str, Any]:
    if stage not in STAGE_ORDER and stage != "graph":
        raise SealError(f"unknown seal stage: {stage}")
    if not leaves:
        raise SealError(f"{stage}: empty leaf partition")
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
    _assert_seal_shape(seal)
    return seal


def verify_seal(stage: str, payload: Any, leaves: Sequence[bytes], seal: dict[str, Any]) -> bool:
    expected = seal_payload(stage, payload, leaves)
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


def _assert_seal_shape(seal: dict[str, Any]) -> None:
    if not is_full_digest(str(seal.get("sha256", ""))):
        raise SealError("seal SHA-256 is missing, truncated, or a placeholder")
    if not is_full_digest(str(seal.get("merkle_root", ""))):
        raise SealError("seal Merkle root is missing, truncated, or a placeholder")
    leaf_count = seal.get("leaf_count")
    if not isinstance(leaf_count, int) or leaf_count < 1:
        raise SealError("seal leaf_count must be a positive integer")


def leaves_for_records(label: str, records: Iterable[Any]) -> list[bytes]:
    leaves = [leaf_digest(label, record) for record in records]
    if not leaves:
        raise SealError(f"{label}: empty leaf partition")
    return leaves
