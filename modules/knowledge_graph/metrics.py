"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)

Information-theoretic and graph-theoretic governance metrics.
Malformed graphs, empty partitions, and non-convergent matrices fail closed.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from .errors import DominanceError, EntropyError, IntegrityError

POWER_ITERATION_MAX = 10_000
POWER_ITERATION_TOL = 1e-12


def _as_counts(partition: Mapping[str, float] | Sequence[float] | Counter) -> list[float]:
    if partition is None:
        raise EntropyError("empty partition: counts are missing")
    if isinstance(partition, Mapping):
        values = list(partition.values())
    elif isinstance(partition, Counter):
        values = list(partition.values())
    elif isinstance(partition, Sequence) and not isinstance(partition, (str, bytes)):
        values = list(partition)
    else:
        raise EntropyError("malformed partition: counts must be a mapping or sequence")
    if not values:
        raise EntropyError("empty partition: no observations")
    counts: list[float] = []
    for item in values:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise EntropyError("malformed partition: non-numeric count")
        number = float(item)
        if not math.isfinite(number):
            raise EntropyError("malformed partition: non-finite count")
        if number < 0:
            raise EntropyError("malformed partition: negative count")
        counts.append(number)
    if sum(counts) <= 0:
        raise EntropyError("empty partition: total mass is zero")
    return counts


def shannon_entropy(partition: Mapping[str, float] | Sequence[float] | Counter) -> float:
    counts = _as_counts(partition)
    total = sum(counts)
    entropy = 0.0
    for count in counts:
        if count == 0:
            continue
        probability = count / total
        entropy -= probability * math.log2(probability)
    if not math.isfinite(entropy) or entropy < 0:
        raise EntropyError("entropy computation produced a non-finite result")
    return entropy


def normalized_entropy(partition: Mapping[str, float] | Sequence[float] | Counter) -> float:
    counts = _as_counts(partition)
    occupied = sum(1 for count in counts if count > 0)
    if occupied <= 1:
        return 0.0
    entropy = shannon_entropy(counts)
    denom = math.log2(occupied)
    if denom <= 0:
        raise EntropyError("normalized entropy denominator is not positive")
    value = entropy / denom
    if not math.isfinite(value):
        raise EntropyError("normalized entropy is non-finite")
    return value


def source_attribution_partition(edges: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    if not edges:
        raise EntropyError("empty partition: no cited edges for source attribution")
    counts: Counter[str] = Counter()
    for edge in edges:
        source_id = edge.get("source_id")
        if not source_id or not isinstance(source_id, str):
            raise EntropyError("malformed partition: edge missing source_id")
        counts[source_id] += 1
    if not counts:
        raise EntropyError("empty partition: no source identifiers")
    return dict(sorted(counts.items()))


def relation_distribution_partition(edges: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    if not edges:
        raise EntropyError("empty partition: no edges for relation distribution")
    counts: Counter[str] = Counter()
    for edge in edges:
        relation = edge.get("relation")
        if not relation or not isinstance(relation, str):
            raise EntropyError("malformed partition: edge missing relation")
        counts[relation] += 1
    return dict(sorted(counts.items()))


def build_authority_matrix(
    node_ids: Sequence[str],
    edges: Sequence[Mapping[str, Any]],
) -> tuple[list[str], np.ndarray]:
    if not node_ids:
        raise DominanceError("empty partition: graph has no nodes")
    if len(set(node_ids)) != len(node_ids):
        raise DominanceError("malformed graph: duplicate node identifiers")
    if not edges:
        raise DominanceError("empty partition: graph has no edges")

    index = {node_id: i for i, node_id in enumerate(node_ids)}
    n = len(node_ids)
    matrix = np.zeros((n, n), dtype=np.float64)
    active: set[int] = set()
    for edge in edges:
        subject = edge.get("subject")
        obj = edge.get("object")
        if subject not in index or obj not in index:
            raise IntegrityError("malformed graph: dangling edge in dominance matrix")
        # Authority: a subject pointing at an object confers authority on the object.
        matrix[index[obj], index[subject]] += 1.0
        active.add(index[subject])
        active.add(index[obj])
    if not active:
        raise DominanceError("empty partition: no incident nodes")
    ordered = sorted(active)
    directed = matrix[np.ix_(ordered, ordered)]
    # Eigenvector centrality uses the symmetrized non-negative matrix so
    # dangling sinks cannot collapse iteration. A unit diagonal shift keeps
    # the Perron vector unchanged while making bipartite graphs aperiodic.
    sub = directed + directed.T
    sub = sub + np.eye(sub.shape[0], dtype=np.float64)
    active_ids = [node_ids[i] for i in ordered]
    return active_ids, sub


def perron_frobenius_scores(
    matrix: np.ndarray,
    *,
    max_iter: int = POWER_ITERATION_MAX,
    tol: float = POWER_ITERATION_TOL,
) -> np.ndarray:
    array = np.asarray(matrix, dtype=np.float64)
    if array.ndim != 2 or array.shape[0] != array.shape[1]:
        raise DominanceError("malformed matrix: expected a square adjacency matrix")
    n = array.shape[0]
    if n == 0:
        raise DominanceError("empty partition: matrix has dimension zero")
    if not np.isfinite(array).all():
        raise DominanceError("malformed matrix: non-finite entries")
    if (array < 0).any():
        raise DominanceError("malformed matrix: negative entries")
    if float(array.sum()) <= 0:
        raise DominanceError("empty partition: zero matrix")
    if max_iter < 1:
        raise DominanceError("malformed iteration bound")
    if tol <= 0:
        raise DominanceError("malformed convergence tolerance")

    vector = np.full(n, 1.0 / n, dtype=np.float64)
    converged = False
    for _ in range(max_iter):
        nxt = array @ vector
        mass = float(np.linalg.norm(nxt, 1))
        if mass <= 0 or not math.isfinite(mass):
            raise DominanceError("empty partition: power iteration collapsed")
        nxt = nxt / mass
        delta = float(np.linalg.norm(nxt - vector, 1))
        vector = nxt
        if delta < tol:
            converged = True
            break
    if not converged:
        raise DominanceError("non-convergent matrix: power iteration exceeded bound")

    product = array @ vector
    eigenvalue = float(np.linalg.norm(product, 1))
    if eigenvalue <= 0 or not math.isfinite(eigenvalue):
        raise DominanceError("non-convergent matrix: Perron root is not positive")
    residual = float(np.linalg.norm(product - eigenvalue * vector, 1))
    if residual > max(1e-8, tol * 100):
        raise DominanceError("non-convergent matrix: eigenvector residual exceeds bound")
    if (vector < -1e-15).any():
        raise DominanceError("malformed matrix: Perron vector is not non-negative")
    vector = np.clip(vector, 0.0, None)
    total = float(vector.sum())
    if total <= 0:
        raise DominanceError("empty partition: Perron vector has zero mass")
    return vector / total


def dominance_ranking(
    node_ids: Sequence[str],
    edges: Sequence[Mapping[str, Any]],
    *,
    max_iter: int = POWER_ITERATION_MAX,
    tol: float = POWER_ITERATION_TOL,
) -> dict[str, Any]:
    active_ids, matrix = build_authority_matrix(node_ids, edges)
    scores = perron_frobenius_scores(matrix, max_iter=max_iter, tol=tol)
    ranking = [
        {"id": node_id, "authority": float(scores[i])}
        for i, node_id in enumerate(active_ids)
    ]
    ranking.sort(key=lambda item: (-item["authority"], item["id"]))
    isolated = sorted(set(node_ids) - set(active_ids))
    return {
        "active_partition": active_ids,
        "isolated_nodes": isolated,
        "ranking": ranking,
        "scores": {item["id"]: item["authority"] for item in ranking},
        "converged": True,
        "method": "power_iteration_perron_frobenius",
    }


def degree_conflict_scores(
    node_ids: Sequence[str],
    edges: Sequence[Mapping[str, Any]],
    conflicts: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, float]]:
    if not node_ids:
        raise DominanceError("empty partition: graph has no nodes")
    out_degree = {node_id: 0 for node_id in node_ids}
    in_degree = {node_id: 0 for node_id in node_ids}
    for edge in edges:
        subject = edge.get("subject")
        obj = edge.get("object")
        if subject not in out_degree or obj not in in_degree:
            raise IntegrityError("malformed graph: dangling edge in degree scoring")
        out_degree[subject] += 1
        in_degree[obj] += 1
    conflict_hits = {node_id: 0 for node_id in node_ids}
    for conflict in conflicts:
        pair = conflict.get("pair") or []
        for node_id in pair:
            if node_id in conflict_hits:
                conflict_hits[node_id] += 1
        flagged = conflict.get("id")
        if isinstance(flagged, str) and flagged in conflict_hits:
            conflict_hits[flagged] += 1
    scores: dict[str, dict[str, float]] = {}
    for node_id in node_ids:
        degree = out_degree[node_id] + in_degree[node_id]
        ratio = (conflict_hits[node_id] / degree) if degree else 0.0
        scores[node_id] = {
            "out_degree": float(out_degree[node_id]),
            "in_degree": float(in_degree[node_id]),
            "conflict_count": float(conflict_hits[node_id]),
            "conflict_ratio": float(ratio),
        }
    return scores


def entropy_report(edges: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    sources = source_attribution_partition(edges)
    relations = relation_distribution_partition(edges)
    source_h = shannon_entropy(sources)
    relation_h = shannon_entropy(relations)
    source_norm = normalized_entropy(sources)
    relation_norm = normalized_entropy(relations)
    total = sum(sources.values())
    max_share = max(sources.values()) / total
    return {
        "source_attribution": {
            "partition": sources,
            "shannon_entropy": source_h,
            "normalized_entropy": source_norm,
            "max_source_share": max_share,
        },
        "relation_distribution": {
            "partition": relations,
            "shannon_entropy": relation_h,
            "normalized_entropy": relation_norm,
        },
        "provenance_concentration": max_share >= 0.95 and len(sources) > 1,
    }
