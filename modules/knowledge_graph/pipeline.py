"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)

Canonical deterministic pipeline:
extract -> resolve -> build -> profile -> query -> evaluate
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .build import build
from .canonical import canonical_dumps, sha256_bytes, source_id_for
from .errors import GovernanceFailure
from .evaluate import evaluate
from .extract import extract
from .governance import enforce_governance
from .profile import profile
from .provenance import leaves_for_records, seal_graph, seal_payload
from .query import run_queries
from .resolve import resolve

SCHEMA_VERSION = "1.0.0"


def load_corpus(path: str | Path) -> tuple[dict[str, Any], str, bytes]:
    corpus_path = Path(path)
    payload = corpus_path.read_bytes()
    corpus = json.loads(payload.decode("utf-8"))
    if not isinstance(corpus, dict):
        raise ValueError("corpus JSON must be an object")
    return corpus, source_id_for(corpus_path.name, payload), payload


def run_pipeline(
    corpus: dict[str, Any],
    *,
    source_id: str,
    fail_closed: bool = True,
    profile_targets: list[str] | None = None,
) -> dict[str, Any]:
    extraction = extract(corpus, source_id)
    extract_payload = {
        "entities": extraction["entities"],
        "facts": extraction["facts"],
        "source_id": extraction["source_id"],
    }
    extract_leaves = leaves_for_records("entity", extraction["entities"]) + leaves_for_records(
        "fact", extraction["facts"]
    )
    extract_seal = seal_payload("extract", extract_payload, extract_leaves)

    resolution = resolve(corpus, extraction)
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
    resolve_seal = seal_payload("resolve", resolve_payload, resolve_leaves)

    graph = build(resolution)
    build_payload = {"nodes": graph["nodes"], "edges": graph["edges"]}
    build_leaves = leaves_for_records("node", graph["nodes"]) + leaves_for_records(
        "edge", graph["edges"]
    )
    build_seal = seal_payload("build", build_payload, build_leaves)

    profiles = profile(graph, profile_targets)
    profile_records = [
        {"id": key, **value} for key, value in sorted(profiles["profiles"].items())
    ]
    profile_seal = seal_payload(
        "profile",
        profiles,
        leaves_for_records("profile", profile_records),
    )

    queries = run_queries(graph, extraction)
    query_seal = seal_payload(
        "query",
        queries,
        leaves_for_records("query", queries["queries"]),
    )

    evaluation = evaluate(corpus, graph)
    evaluate_seal = seal_payload(
        "evaluate",
        evaluation,
        leaves_for_records(
            "evaluate",
            [
                {"kind": "entities", **evaluation["entities"]},
                {"kind": "relations", **evaluation["relations"]},
                {"kind": "limitations", "limitations": evaluation["limitations"]},
            ],
        ),
    )

    graph_seal = seal_graph(graph["nodes"], graph["edges"])
    seals = {
        "extract": extract_seal,
        "resolve": resolve_seal,
        "build": build_seal,
        "profile": profile_seal,
        "query": query_seal,
        "evaluate": evaluate_seal,
        "graph": graph_seal,
    }

    governance = enforce_governance(
        corpus=corpus,
        extraction=extraction,
        resolution=resolution,
        graph=graph,
        evaluation=evaluation,
        seals=seals,
        fail_closed=fail_closed,
    )

    report = {
        "schema_version": SCHEMA_VERSION,
        "source_id": source_id,
        "pipeline": ["extract", "resolve", "build", "profile", "query", "evaluate"],
        "counts": {
            "nodes": len(graph["nodes"]),
            "edges": len(graph["edges"]),
            "merged_aliases": len(resolution["merged_aliases"]),
            "flagged_conflicts": len(resolution["flagged_for_review"]),
            "profiles": profiles["profile_count"],
            "queries": queries["query_count"],
        },
        "step_1_extract": extract_payload,
        "step_2_resolution": {
            "merged_aliases": resolution["merged_aliases"],
            "flagged_for_review": resolution["flagged_for_review"],
        },
        "step_3_graph": {
            "nodes": graph["nodes"],
            "edges": graph["edges"],
            "dangling_edge_count": graph["dangling_edge_count"],
        },
        "step_4_profiles": profiles["profiles"],
        "step_5_queries": queries["queries"],
        "step_6_evaluation": evaluation,
        "seals": seals,
        "governance": governance,
    }
    report["report_sha256"] = sha256_bytes(canonical_dumps(_without_report_digest(report)).encode("utf-8"))
    return report


def run_pipeline_from_path(
    path: str | Path,
    *,
    fail_closed: bool = True,
    profile_targets: list[str] | None = None,
) -> dict[str, Any]:
    corpus, source_id, _payload = load_corpus(path)
    return run_pipeline(
        corpus,
        source_id=source_id,
        fail_closed=fail_closed,
        profile_targets=profile_targets,
    )


def serialize_report(report: dict[str, Any]) -> str:
    return canonical_dumps(report)


def _without_report_digest(report: dict[str, Any]) -> dict[str, Any]:
    clone = dict(report)
    clone.pop("report_sha256", None)
    return clone


def verify_report_digest(report: dict[str, Any]) -> bool:
    expected = sha256_bytes(canonical_dumps(_without_report_digest(report)).encode("utf-8"))
    return report.get("report_sha256") == expected
