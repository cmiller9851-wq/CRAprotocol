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
from .provenance import seal_graph, seal_stage_chain, stage_chain_materials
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
    resolution = resolve(corpus, extraction)
    graph = build(resolution)
    profiles = profile(graph, profile_targets)
    queries = run_queries(graph, extraction)
    evaluation = evaluate(corpus, graph)
    materials = stage_chain_materials(
        extraction=extraction,
        resolution=resolution,
        graph=graph,
        profiles=profiles,
        queries=queries,
        evaluation=evaluation,
    )
    sealed = seal_stage_chain(materials)
    extract_payload = sealed["payloads"]["extract"]
    graph_seal = seal_graph(graph["nodes"], graph["edges"])
    seals = dict(sealed["seals"])
    seals["graph"] = graph_seal

    governance = enforce_governance(
        corpus=corpus,
        extraction=extraction,
        resolution=resolution,
        graph=graph,
        evaluation=evaluation,
        seals=seals,
        fail_closed=fail_closed,
        profile_targets=profile_targets,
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
