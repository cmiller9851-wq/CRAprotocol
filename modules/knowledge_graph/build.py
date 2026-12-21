"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

from typing import Any

from .canonical import canonicalize
from .errors import CitationError, IntegrityError


def _require_cited_entity(entity: dict[str, Any]) -> None:
    if not entity.get("id"):
        raise IntegrityError("entity missing id")
    if not entity.get("source_id"):
        raise CitationError(f"entity {entity.get('id')} missing source_id")
    if not (entity.get("citation") or entity.get("passage") or entity.get("field")):
        raise CitationError(f"entity {entity.get('id')} missing citation")


def _require_cited_fact(fact: dict[str, Any]) -> None:
    if not fact.get("source_id"):
        raise CitationError("fact missing immutable source_id")
    if not fact.get("passage"):
        raise CitationError("fact missing passage citation")
    if not fact.get("subject") or not fact.get("relation") or not fact.get("object"):
        raise IntegrityError("fact missing subject, relation, or object")


def build(resolution: dict[str, Any]) -> dict[str, Any]:
    nodes_by_id: dict[str, dict[str, Any]] = {}
    for entity in resolution["entities"]:
        _require_cited_entity(entity)
        existing = nodes_by_id.get(entity["id"])
        if existing is None:
            nodes_by_id[entity["id"]] = {
                "id": entity["id"],
                "type": entity["type"],
                "label": entity["label"],
                "source_id": entity["source_id"],
                "citation": entity.get("citation") or entity.get("passage"),
                "meta": entity.get("meta") or {},
            }
        else:
            # Keep the lexicographically first citation for determinism.
            if entity.get("citation", "") < existing.get("citation", ""):
                existing["citation"] = entity["citation"]
                existing["source_id"] = entity["source_id"]

    nodes = [nodes_by_id[key] for key in sorted(nodes_by_id)]

    seen: set[tuple[str, str, str, str, str]] = set()
    edges: list[dict[str, Any]] = []
    dangling: list[dict[str, Any]] = []
    for fact in resolution["facts"]:
        _require_cited_fact(fact)
        key = (
            fact["subject"],
            fact["relation"],
            fact["object"],
            fact["source_id"],
            fact["passage"],
        )
        if key in seen:
            continue
        seen.add(key)
        edge = {
            "subject": fact["subject"],
            "relation": fact["relation"],
            "object": fact["object"],
            "source_id": fact["source_id"],
            "passage": fact["passage"],
        }
        if edge["subject"] not in nodes_by_id or edge["object"] not in nodes_by_id:
            dangling.append(edge)
        edges.append(edge)

    edges.sort(key=lambda item: (item["subject"], item["relation"], item["object"], item["passage"]))
    if dangling:
        raise IntegrityError(
            "referential integrity failed: "
            + ", ".join(
                f"{edge['subject']} -[{edge['relation']}]-> {edge['object']}" for edge in dangling
            )
        )
    if not nodes:
        raise IntegrityError("build produced an empty node partition")
    if not edges:
        raise IntegrityError("build produced an empty edge partition")

    canonical_bytes = canonicalize({"nodes": nodes, "edges": edges})
    return {
        "nodes": nodes,
        "edges": edges,
        "nodes_by_id": nodes_by_id,
        "dangling_edge_count": 0,
        "canonical_sha256_input_bytes": len(canonical_bytes),
        "flagged_for_review": resolution.get("flagged_for_review") or [],
        "merged_aliases": resolution.get("merged_aliases") or [],
    }
