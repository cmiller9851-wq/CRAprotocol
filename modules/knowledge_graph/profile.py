"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def profile(graph: dict[str, Any], targets: list[str] | None = None) -> dict[str, Any]:
    nodes_by_id = graph["nodes_by_id"]
    out_adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
    in_adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in graph["edges"]:
        out_adj[edge["subject"]].append(edge)
        in_adj[edge["object"]].append(edge)

    selected = list(targets) if targets else [node["id"] for node in graph["nodes"]]
    profiles: dict[str, Any] = {}
    conflicts = graph.get("flagged_for_review") or []
    for tid in selected:
        node = nodes_by_id.get(tid)
        if node is None:
            continue
        related = [conflict for conflict in conflicts if tid in (conflict.get("pair") or [])]
        profiles[tid] = {
            "label": node["label"],
            "type": node["type"],
            "meta": node["meta"],
            "source_id": node["source_id"],
            "citation": node["citation"],
            "outgoing_facts": [
                {
                    "relation": edge["relation"],
                    "object": edge["object"],
                    "source_id": edge["source_id"],
                    "passage": edge["passage"],
                }
                for edge in out_adj[tid]
            ],
            "incoming_facts": [
                {
                    "subject": edge["subject"],
                    "relation": edge["relation"],
                    "source_id": edge["source_id"],
                    "passage": edge["passage"],
                }
                for edge in in_adj[tid]
            ],
            "conflicts_or_flags": related,
            "citations": sorted(
                {
                    node["citation"],
                    *[edge["passage"] for edge in out_adj[tid]],
                    *[edge["passage"] for edge in in_adj[tid]],
                }
            ),
        }
    return {"profiles": profiles, "profile_count": len(profiles)}
