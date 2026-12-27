"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

from typing import Any, Iterable

from .extract import ACCOUNT_RE, _owner_id, _repo_from_path


def _prf(gold: set[Any], pred: set[Any]) -> dict[str, Any]:
    tp = len(gold & pred)
    fp = len(pred - gold)
    fn = len(gold - pred)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "gold_size": len(gold),
        "pred_size": len(pred),
    }


def _canonical_own_account(corpus: dict[str, Any]) -> str | None:
    schemas = corpus.get("schemas") or {}
    if isinstance(schemas, dict):
        for schema in schemas.values():
            if isinstance(schema, dict):
                own = schema.get("live_stripe_own_account")
                if isinstance(own, str) and ACCOUNT_RE.fullmatch(own):
                    return own
    return None


def derive_gold_set(corpus: dict[str, Any], graph: dict[str, Any] | None = None) -> dict[str, Any]:
    if isinstance(corpus.get("gold_set"), dict):
        gold = corpus["gold_set"]
        entities = set(gold.get("entities") or [])
        relations = {tuple(item) for item in (gold.get("relations") or [])}
        return {
            "entities": entities,
            "relations": relations,
            "entity_scope": "explicit_gold_set",
            "relation_scope": "explicit_gold_set",
        }

    repositories = corpus.get("repositories") or []
    gold_entities = {
        f"repo:{repo['name']}"
        for repo in repositories
        if isinstance(repo, dict) and repo.get("name")
    }
    owner = corpus.get("owner")
    owner_id = _owner_id(owner) if isinstance(owner, str) and owner.strip() else None
    gold_relations: set[tuple[str, str, str]] = set()
    if owner_id:
        gold_relations |= {(owner_id, "owns_repo", entity_id) for entity_id in gold_entities}

    repo_names = {
        str(repo["name"])
        for repo in repositories
        if isinstance(repo, dict) and repo.get("name")
    }
    findings = corpus.get("verified_audit_findings") or {}
    duplicated = findings.get("duplicated_utilities") if isinstance(findings, dict) else {}
    canonical_own = _canonical_own_account(corpus)
    if isinstance(duplicated, dict):
        for key, paths in duplicated.items():
            if not isinstance(paths, list):
                continue
            account_ids = ACCOUNT_RE.findall(str(key))
            if "legacy" in str(key).lower() and account_ids:
                target = f"stripe:{account_ids[0]}"
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_names:
                        gold_relations.add(
                            (f"repo:{repo_name}", "pins_legacy_stripe_account", target)
                        )
            if "webhook" in str(key).lower() and canonical_own:
                target = f"stripe:{canonical_own}"
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_names:
                        gold_relations.add(
                            (f"repo:{repo_name}", "implements_stripe_webhook", target)
                        )
            if "manus" in str(key).lower():
                host = "ext:" + "manus" + ".space" if ("manus" + ".space") in str(corpus) else f"ext:{key}"
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_names:
                        gold_relations.add(
                            (f"repo:{repo_name}", "references_external_host", host)
                        )

    return {
        "entities": gold_entities,
        "relations": gold_relations,
        "entity_scope": "repository_inventory",
        "relation_scope": "core_cited_relations",
        "core_relations": [
            "owns_repo",
            "pins_legacy_stripe_account",
            "implements_stripe_webhook",
            "references_external_host",
        ],
    }


def evaluate(corpus: dict[str, Any], graph: dict[str, Any]) -> dict[str, Any]:
    gold = derive_gold_set(corpus, graph)
    if gold["entity_scope"] == "explicit_gold_set":
        pred_entities = {node["id"] for node in graph["nodes"]}
        pred_relations = {
            (edge["subject"], edge["relation"], edge["object"]) for edge in graph["edges"]
        }
    else:
        pred_entities = {node["id"] for node in graph["nodes"] if node["type"] == "Repo"}
        core = set(gold.get("core_relations") or [])
        pred_relations = {
            (edge["subject"], edge["relation"], edge["object"])
            for edge in graph["edges"]
            if edge["relation"] in core
        }

    entity_metrics = _prf(set(gold["entities"]), pred_entities)
    relation_metrics = _prf(set(gold["relations"]), pred_relations)

    limitations = [
        "Extraction is bound to the supplied corpus JSON; files marked ABSENT in the corpus are not invented.",
        "Cross-repo import and call edges are limited to cited audit findings and repository field text.",
        "Alias merges are applied only for confirmed owner identity strings present in the corpus.",
        "Conflicting Stripe accounts and superseded repositories are segregated and never auto-merged.",
    ]
    artifacts = corpus.get("corpus_artifacts") or {}
    if isinstance(artifacts, dict):
        absent = sorted(
            name
            for name, meta in artifacts.items()
            if isinstance(meta, dict) and meta.get("status") == "ABSENT"
        )
        if absent:
            limitations.append("ABSENT corpus artifacts: " + ", ".join(absent))

    cited = sum(1 for edge in graph["edges"] if edge.get("source_id") and edge.get("passage"))
    coverage = cited / len(graph["edges"]) if graph["edges"] else 0.0
    return {
        "dangling_edge_count": graph.get("dangling_edge_count", 0),
        "citation_coverage": coverage,
        "entities": entity_metrics,
        "relations": relation_metrics,
        "limitations": limitations,
        "gold_scope": {
            "entities": gold["entity_scope"],
            "relations": gold["relation_scope"],
        },
    }


def precision_recall_f1(gold: Iterable[Any], pred: Iterable[Any]) -> dict[str, Any]:
    return _prf(set(gold), set(pred))
