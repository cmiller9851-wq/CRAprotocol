"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from .errors import QueryError, UnsupportedClaimError


def _adjacency(graph: dict[str, Any]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    out_adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
    in_adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in graph["edges"]:
        out_adj[edge["subject"]].append(edge)
        in_adj[edge["object"]].append(edge)
    return out_adj, in_adj


def cited_claim(
    graph: dict[str, Any],
    subject: str,
    relation: str,
    obj: str,
) -> dict[str, Any]:
    matches = [
        edge
        for edge in graph["edges"]
        if edge["subject"] == subject and edge["relation"] == relation and edge["object"] == obj
    ]
    if not matches:
        raise UnsupportedClaimError(
            f"unsupported claim: {subject} -[{relation}]-> {obj} has no cited path"
        )
    return {
        "supported": True,
        "subject": subject,
        "relation": relation,
        "object": obj,
        "citations": [
            {"source_id": edge["source_id"], "passage": edge["passage"]} for edge in matches
        ],
        "path": [f"{subject} -[{relation}]-> {obj}"],
    }


def traverse(
    graph: dict[str, Any],
    start: str,
    *,
    max_hops: int = 3,
) -> dict[str, Any]:
    if start not in graph["nodes_by_id"]:
        raise QueryError(f"unknown start node: {start}")
    if max_hops < 1:
        raise QueryError("max_hops must be >= 1")
    out_adj, _ = _adjacency(graph)
    paths: list[dict[str, Any]] = []
    queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(start, [])])
    seen_paths: set[tuple[str, ...]] = set()
    while queue:
        node, path = queue.popleft()
        if len(path) >= max_hops:
            continue
        for edge in out_adj.get(node, []):
            nxt = path + [edge]
            key = tuple(
                f"{item['subject']}|{item['relation']}|{item['object']}|{item['passage']}"
                for item in nxt
            )
            if key in seen_paths:
                continue
            seen_paths.add(key)
            paths.append(
                {
                    "nodes": [start] + [item["object"] for item in nxt],
                    "hops": [
                        {
                            "subject": item["subject"],
                            "relation": item["relation"],
                            "object": item["object"],
                            "source_id": item["source_id"],
                            "passage": item["passage"],
                        }
                        for item in nxt
                    ],
                }
            )
            queue.append((edge["object"], nxt))
    paths.sort(key=lambda item: (len(item["hops"]), item["nodes"], str(item["hops"])))
    return {"start": start, "max_hops": max_hops, "paths": paths, "path_count": len(paths)}


def _nodes_of_type(graph: dict[str, Any], etype: str) -> list[dict[str, Any]]:
    return [node for node in graph["nodes"] if node["type"] == etype]


def run_queries(graph: dict[str, Any], extraction: dict[str, Any] | None = None) -> dict[str, Any]:
    _, in_adj = _adjacency(graph)
    queries: list[dict[str, Any]] = []
    accounts = (extraction or {}).get("discovered_accounts") or {}

    legacy_ids = sorted(
        f"stripe:{account_id}"
        for account_id, info in accounts.items()
        if info.get("role") == "legacy_isolated"
    )
    canonical_ids = sorted(
        f"stripe:{account_id}"
        for account_id, info in accounts.items()
        if info.get("role") == "canonical_own"
    )

    for legacy in legacy_ids:
        repos = sorted(
            {
                edge["subject"]
                for edge in in_adj.get(legacy, [])
                if edge["relation"] == "pins_legacy_stripe_account"
            }
        )
        queries.append(
            {
                "question": f"Which repos still pin legacy Stripe account {legacy}?",
                "answer": repos,
                "path": [f"{legacy} <-[pins_legacy_stripe_account]- Repo"],
                "sources": sorted({edge["source_id"] for edge in in_adj.get(legacy, [])}),
                "supported": True,
            }
        )

    for canonical in canonical_ids:
        repos = sorted(
            {
                edge["subject"]
                for edge in in_adj.get(canonical, [])
                if edge["relation"] == "implements_stripe_webhook"
            }
        )
        queries.append(
            {
                "question": f"Which repos duplicate Stripe webhook ingestion for {canonical}?",
                "answer": repos,
                "path": [f"{canonical} <-[implements_stripe_webhook]- Repo"],
                "sources": sorted(
                    {
                        edge["source_id"]
                        for edge in in_adj.get(canonical, [])
                        if edge["relation"] == "implements_stripe_webhook"
                    }
                ),
                "supported": True,
            }
        )

    failing = sorted(
        node["id"]
        for node in _nodes_of_type(graph, "Repo")
        if (node.get("meta") or {}).get("latest_ci_status") in {"fail", "cancelled", "failure"}
    )
    queries.append(
        {
            "question": "Which repos have non-passing latest CI runs?",
            "answer": failing,
            "path": ["Repo(latest_ci_status in {fail,cancelled,failure})"],
            "sources": sorted({node["source_id"] for node in _nodes_of_type(graph, "Repo")}),
            "supported": True,
        }
    )

    host_nodes = [
        node
        for node in graph["nodes"]
        if node["type"] == "ExternalDependency" and ("manus" + ".space") in node["id"]
    ]
    for host in host_nodes:
        repos = sorted(
            {
                edge["subject"]
                for edge in in_adj.get(host["id"], [])
                if edge["relation"] == "references_external_host"
            }
        )
        queries.append(
            {
                "question": f"Which repos still reference external host {host['label']}?",
                "answer": repos,
                "path": [f"{host['id']} <-[references_external_host]- Repo"],
                "sources": sorted({edge["source_id"] for edge in in_adj.get(host["id"], [])}),
                "supported": True,
            }
        )

    refused = {
        "question": "Does an uncited synthetic claim hold?",
        "supported": False,
        "reason": "unsupported claim refused: no cited path",
        "claim": {
            "subject": "repo:__absent__",
            "relation": "owns_repo",
            "object": "repo:__absent__",
        },
    }
    try:
        cited_claim(graph, "repo:__absent__", "owns_repo", "repo:__absent__")
        refused["supported"] = True
    except UnsupportedClaimError as exc:
        refused["reason"] = str(exc)

    queries.append(refused)
    return {"queries": queries, "query_count": len(queries)}
