"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)

Containment Reflexion / Governance Integrity scoring with fail-closed gates.
"""

from __future__ import annotations

from typing import Any

from .errors import DominanceError, EntropyError, GovernanceFailure, IntegrityError, SealError
from .metrics import degree_conflict_scores, dominance_ranking, entropy_report
from .profile import profile
from .provenance import (
    assert_stage_seals,
    assert_unique_stage_seals,
    leaf_digest,
    stage_chain_materials,
    verify_seal,
    verify_stage_chain,
)
from .query import run_queries

GIS_WEIGHTS = {
    "referential_integrity": 0.30,
    "citation_coverage": 0.25,
    "conflict_term": 0.20,
    "gold_f1": 0.25,
}


def _conflict_term(conflict_count: int, entity_count: int) -> float:
    density = conflict_count / entity_count if entity_count else 1.0
    return 1.0 / (1.0 + density)


def governance_integrity_score(
    *,
    dangling_edge_count: int,
    citation_coverage: float,
    conflict_count: int,
    entity_count: int,
    entity_f1: float,
    relation_f1: float,
) -> dict[str, Any]:
    integrity = 1.0 if dangling_edge_count == 0 else 0.0
    conflict_term = _conflict_term(conflict_count, entity_count)
    gold_f1 = (entity_f1 + relation_f1) / 2.0
    score = (
        GIS_WEIGHTS["referential_integrity"] * integrity
        + GIS_WEIGHTS["citation_coverage"] * citation_coverage
        + GIS_WEIGHTS["conflict_term"] * conflict_term
        + GIS_WEIGHTS["gold_f1"] * gold_f1
    )
    return {
        "score": score,
        "components": {
            "referential_integrity": integrity,
            "citation_coverage": citation_coverage,
            "conflict_density": (conflict_count / entity_count) if entity_count else 1.0,
            "conflict_term": conflict_term,
            "gold_f1": gold_f1,
        },
        "weights": dict(GIS_WEIGHTS),
    }


def _graph_leaves(graph: dict[str, Any]) -> list[bytes]:
    return [leaf_digest("node", node) for node in graph["nodes"]] + [
        leaf_digest("edge", edge) for edge in graph["edges"]
    ]


def _canonical_and_drift_nodes(
    graph: dict[str, Any], extraction: dict[str, Any]
) -> tuple[list[str], list[str]]:
    accounts = extraction.get("discovered_accounts") or {}
    canonical = []
    drift = []
    owner_id = extraction.get("owner_id")
    if owner_id:
        canonical.append(owner_id)
    for account_id, info in accounts.items():
        node_id = f"stripe:{account_id}"
        if info.get("role") == "canonical_own":
            canonical.append(node_id)
        elif info.get("role") == "legacy_isolated":
            drift.append(node_id)
    for node in graph["nodes"]:
        if node["type"] == "ExternalDependency":
            drift.append(node["id"])
    return sorted(set(canonical)), sorted(set(drift))


def enforce_governance(
    *,
    corpus: dict[str, Any],
    extraction: dict[str, Any],
    resolution: dict[str, Any],
    graph: dict[str, Any],
    evaluation: dict[str, Any],
    seals: dict[str, dict[str, Any]],
    fail_closed: bool = True,
    profile_targets: list[str] | None = None,
) -> dict[str, Any]:
    violated: list[str] = []

    # Pointer, shape, and recomputed-payload checks raise SealError. They are
    # not converted into a PASS verdict.
    verify_stage_chain(seals)
    assert_unique_stage_seals(seals)
    profiles = profile(graph, profile_targets)
    queries = run_queries(graph, extraction)
    assert_stage_seals(
        stage_chain_materials(
            extraction=extraction,
            resolution=resolution,
            graph=graph,
            profiles=profiles,
            queries=queries,
            evaluation=evaluation,
        ),
        seals,
    )

    graph_seal = seals.get("graph")
    if not isinstance(graph_seal, dict):
        raise SealError("missing overall graph Merkle seal")
    if not verify_seal(
        "graph",
        {"nodes": graph["nodes"], "edges": graph["edges"]},
        _graph_leaves(graph),
        graph_seal,
    ):
        violated.append("graph_merkle_mismatch")

    if graph.get("dangling_edge_count", 0) != 0:
        violated.append("dangling_edges")
    if evaluation.get("citation_coverage", 0.0) < 1.0:
        violated.append("uncited_facts")
    if evaluation.get("dangling_edge_count", 0) != 0:
        violated.append("evaluation_dangling_edges")

    entity_ids = {node["id"] for node in graph["nodes"]}
    for flag in resolution.get("flagged_for_review") or []:
        pair = flag.get("pair") or []
        if len(pair) == 2 and pair[0] == pair[1]:
            violated.append("silent_conflict_merge")
        if len(pair) == 2 and (pair[0] in entity_ids) != (pair[1] in entity_ids):
            violated.append(f"conflict_endpoint_missing:{pair[0]}|{pair[1]}")

    entropy = None
    dominance = None
    degrees = None
    try:
        entropy = entropy_report(graph["edges"])
    except EntropyError as exc:
        violated.append(f"entropy_fail_closed:{exc}")
    try:
        node_ids = [node["id"] for node in graph["nodes"]]
        dominance = dominance_ranking(node_ids, graph["edges"])
        degrees = degree_conflict_scores(
            node_ids, graph["edges"], resolution.get("flagged_for_review") or []
        )
    except (DominanceError, IntegrityError) as exc:
        violated.append(f"dominance_fail_closed:{exc}")

    entity_f1 = float(evaluation["entities"]["f1"])
    relation_f1 = float(evaluation["relations"]["f1"])
    if entity_f1 < 1.0:
        violated.append("entity_f1_below_gold")
    if relation_f1 < 1.0:
        violated.append("relation_f1_below_gold")

    gis = governance_integrity_score(
        dangling_edge_count=int(graph.get("dangling_edge_count") or 0),
        citation_coverage=float(evaluation.get("citation_coverage") or 0.0),
        conflict_count=len(resolution.get("flagged_for_review") or []),
        entity_count=len(graph["nodes"]),
        entity_f1=entity_f1,
        relation_f1=relation_f1,
    )

    canonical_nodes, drift_nodes = _canonical_and_drift_nodes(graph, extraction)
    dominance_gap = None
    if dominance is not None:
        scores = dominance["scores"]
        canonical_score = max((scores.get(node_id, 0.0) for node_id in canonical_nodes), default=0.0)
        drift_score = max((scores.get(node_id, 0.0) for node_id in drift_nodes), default=0.0)
        dominance_gap = {
            "canonical_nodes": canonical_nodes,
            "drift_nodes": drift_nodes,
            "canonical_authority": canonical_score,
            "drift_authority": drift_score,
            "gap": canonical_score - drift_score,
        }

    verdict = "PASS" if not violated else "FAIL"
    report = {
        "verdict": verdict,
        "violated_invariants": violated,
        "governance_integrity": gis,
        "entropy": entropy,
        "dominance": dominance,
        "degree_conflict": degrees,
        "dominance_gap": dominance_gap,
        "graph_seal": graph_seal,
        "fail_closed": True,
    }
    if fail_closed and verdict != "PASS":
        raise GovernanceFailure("governance gate failed closed", verdict=report)
    return report
