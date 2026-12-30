"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

import copy
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from modules.knowledge_graph.build import build
from modules.knowledge_graph.canonical import is_full_digest, sha256_bytes, source_id_for
from modules.knowledge_graph.cli import EXIT_FAIL_CLOSED, EXIT_GOVERNANCE, EXIT_OK, EXIT_USAGE, main
from modules.knowledge_graph.errors import (
    CitationError,
    DominanceError,
    EntropyError,
    GovernanceFailure,
    IntegrityError,
    SealError,
    UnsupportedClaimError,
)
from modules.knowledge_graph.evaluate import evaluate, precision_recall_f1
from modules.knowledge_graph.extract import extract
from modules.knowledge_graph.governance import enforce_governance
from modules.knowledge_graph.metrics import (
    dominance_ranking,
    entropy_report,
    normalized_entropy,
    perron_frobenius_scores,
    shannon_entropy,
)
from modules.knowledge_graph.pipeline import (
    run_pipeline,
    run_pipeline_from_path,
    serialize_report,
    verify_report_digest,
)
from modules.knowledge_graph.profile import profile
from modules.knowledge_graph.provenance import (
    STAGE_ORDER,
    merkle_root_hex,
    seal_graph,
    seal_payload,
    verify_seal,
    verify_stage_chain,
)
from modules.knowledge_graph.query import cited_claim, traverse
from modules.knowledge_graph.resolve import resolve

ROOT = Path(__file__).resolve().parents[2]
MASTER_INDEX = ROOT / "tests" / "fixtures" / "MASTER_INDEX.json"
MODULE_DIR = ROOT / "modules" / "knowledge_graph"


def _source_id() -> str:
    payload = MASTER_INDEX.read_bytes()
    return source_id_for(MASTER_INDEX.name, payload)


def _corpus() -> dict:
    return json.loads(MASTER_INDEX.read_text(encoding="utf-8"))


def _tiny_corpus() -> dict:
    return {
        "entities": [
            {
                "id": "owner:alpha",
                "type": "Person",
                "label": "Alpha",
                "citation": "entities[0]",
            },
            {
                "id": "repo:one",
                "type": "Repo",
                "label": "one",
                "citation": "entities[1]",
            },
            {
                "id": "repo:two",
                "type": "Repo",
                "label": "two",
                "citation": "entities[2]",
            },
        ],
        "facts": [
            {
                "subject": "owner:alpha",
                "relation": "owns_repo",
                "object": "repo:one",
                "passage": "facts[0]",
            },
            {
                "subject": "owner:alpha",
                "relation": "owns_repo",
                "object": "repo:two",
                "passage": "facts[1]",
            },
            {
                "subject": "repo:one",
                "relation": "depends_on",
                "object": "repo:two",
                "passage": "facts[2]",
            },
        ],
        "gold_set": {
            "entities": ["owner:alpha", "repo:one", "repo:two"],
            "relations": [
                ["owner:alpha", "owns_repo", "repo:one"],
                ["owner:alpha", "owns_repo", "repo:two"],
                ["repo:one", "depends_on", "repo:two"],
            ],
        },
        "alias_merges": [
            {"canonical_id": "owner:alpha", "aliases": ["Alpha"], "passage": "alias_merges[0]"}
        ],
        "conflicts": [
            {
                "pair": ["repo:one", "repo:two"],
                "status": "kept_separate_review",
                "reason": "distinct repositories",
                "passage": "conflicts[0]",
            }
        ],
    }


def test_extract_binds_every_fact_to_source_and_passage():
    extraction = extract(_corpus(), _source_id())
    assert extraction["entities"]
    assert extraction["facts"]
    for entity in extraction["entities"]:
        assert entity["source_id"] == _source_id()
        assert entity["citation"]
    for fact in extraction["facts"]:
        assert fact["source_id"] == _source_id()
        assert fact["passage"]
    repo_ids = {entity["id"] for entity in extraction["entities"] if entity["type"] == "Repo"}
    assert len(repo_ids) == 55
    accounts = extraction["discovered_accounts"]
    assert accounts
    roles = {info["role"] for info in accounts.values()}
    assert "canonical_own" in roles
    assert "legacy_isolated" in roles


def test_extract_rejects_uncited_facts():
    corpus = _tiny_corpus()
    corpus["facts"][0].pop("passage")
    with pytest.raises(CitationError, match="citation"):
        extract(corpus, "tiny@abc")


def test_resolve_keeps_conflicting_accounts_and_superseded_repos_separate():
    extraction = extract(_corpus(), _source_id())
    resolution = resolve(_corpus(), extraction)
    pairs = {tuple(item["pair"]) for item in resolution["flagged_for_review"]}
    accounts = extraction["discovered_accounts"]
    canonical = next(aid for aid, info in accounts.items() if info["role"] == "canonical_own")
    legacy = next(aid for aid, info in accounts.items() if info["role"] == "legacy_isolated")
    assert tuple(sorted((f"stripe:{canonical}", f"stripe:{legacy}"))) in pairs
    ids = {entity["id"] for entity in resolution["entities"]}
    assert f"stripe:{canonical}" in ids
    assert f"stripe:{legacy}" in ids
    assert "repo:the-coherent-system" in ids
    assert "repo:the_coherent_system-v2" in ids
    assert "repo:quantum-click-train" in ids
    assert "repo:repo" in ids


def test_resolve_refuses_silent_merge_of_conflict_pair():
    corpus = _tiny_corpus()
    corpus["alias_merges"] = [
        {"canonical_id": "repo:one", "aliases": ["repo:two"], "passage": "bad-merge"}
    ]
    extraction = extract(corpus, "tiny@1")
    with pytest.raises(Exception, match="silent merge|conflicting pair"):
        resolve(corpus, extraction)


def test_build_is_deterministically_sorted_and_referentially_intact():
    extraction = extract(_corpus(), _source_id())
    resolution = resolve(_corpus(), extraction)
    graph = build(resolution)
    node_ids = [node["id"] for node in graph["nodes"]]
    assert node_ids == sorted(node_ids)
    edge_keys = [
        (edge["subject"], edge["relation"], edge["object"], edge["passage"])
        for edge in graph["edges"]
    ]
    assert edge_keys == sorted(edge_keys)
    known = set(node_ids)
    assert all(edge["subject"] in known and edge["object"] in known for edge in graph["edges"])
    assert graph["dangling_edge_count"] == 0


def test_build_fail_closed_on_dangling_edges():
    resolution = {
        "entities": [
            {
                "id": "repo:one",
                "type": "Repo",
                "label": "one",
                "source_id": "src@1",
                "citation": "entities[0]",
                "meta": {},
            }
        ],
        "facts": [
            {
                "subject": "repo:one",
                "relation": "owns_repo",
                "object": "repo:missing",
                "source_id": "src@1",
                "passage": "facts[0]",
            }
        ],
        "flagged_for_review": [],
        "merged_aliases": [],
    }
    with pytest.raises(IntegrityError, match="dangling|referential"):
        build(resolution)


def test_build_fail_closed_on_uncited_facts():
    resolution = {
        "entities": [
            {
                "id": "repo:one",
                "type": "Repo",
                "label": "one",
                "source_id": "src@1",
                "citation": "entities[0]",
                "meta": {},
            }
        ],
        "facts": [
            {
                "subject": "repo:one",
                "relation": "self",
                "object": "repo:one",
                "source_id": "src@1",
            }
        ],
        "flagged_for_review": [],
        "merged_aliases": [],
    }
    with pytest.raises(CitationError, match="passage"):
        build(resolution)


def test_profile_aggregates_citations_and_conflicts():
    report = run_pipeline(_tiny_corpus(), source_id="tiny@profile")
    profiles = report["step_4_profiles"]
    owner = profiles["owner:alpha"]
    assert owner["outgoing_facts"]
    assert owner["citations"]
    repo = profiles["repo:one"]
    assert repo["conflicts_or_flags"]
    assert repo["incoming_facts"]


def test_query_returns_cited_paths_and_refuses_unsupported_claims():
    report = run_pipeline_from_path(MASTER_INDEX)
    queries = report["step_5_queries"]
    assert queries
    refused = [item for item in queries if item.get("supported") is False]
    assert refused
    graph = {
        "nodes": report["step_3_graph"]["nodes"],
        "edges": report["step_3_graph"]["edges"],
        "nodes_by_id": {node["id"]: node for node in report["step_3_graph"]["nodes"]},
    }
    owner = next(node["id"] for node in graph["nodes"] if node["type"] == "Person")
    walked = traverse(graph, owner, max_hops=2)
    assert walked["path_count"] > 0
    assert all(hop["passage"] and hop["source_id"] for path in walked["paths"] for hop in path["hops"])
    with pytest.raises(UnsupportedClaimError):
        cited_claim(graph, owner, "owns_repo", "repo:does-not-exist")


def test_evaluate_precision_recall_f1_and_limitations():
    metrics = precision_recall_f1({"a", "b"}, {"a", "c"})
    assert metrics["tp"] == 1
    assert metrics["fp"] == 1
    assert metrics["fn"] == 1
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["f1"] == 0.5

    report = run_pipeline_from_path(MASTER_INDEX)
    evaluation = report["step_6_evaluation"]
    assert evaluation["entities"]["precision"] == 1.0
    assert evaluation["entities"]["recall"] == 1.0
    assert evaluation["entities"]["f1"] == 1.0
    assert evaluation["relations"]["precision"] == 1.0
    assert evaluation["relations"]["recall"] == 1.0
    assert evaluation["relations"]["f1"] == 1.0
    assert evaluation["limitations"]
    assert evaluation["citation_coverage"] == 1.0
    assert evaluation["dangling_edge_count"] == 0


def test_pipeline_is_byte_identical_across_runs():
    first = serialize_report(run_pipeline_from_path(MASTER_INDEX))
    second = serialize_report(run_pipeline_from_path(MASTER_INDEX))
    assert first == second
    report = json.loads(first)
    assert verify_report_digest(report)


def _flip_digest(digest: str) -> str:
    flipped = format(int(digest, 16) ^ 1, "064x")
    assert is_full_digest(flipped)
    assert flipped != digest
    return flipped


def test_every_stage_emits_full_sha256_and_merkle_seal():
    report = run_pipeline_from_path(MASTER_INDEX)
    seals = report["seals"]
    seen_sha = set()
    seen_root = set()
    previous = None
    assert report["step_1_extract"]["previous_stage_sha256"] is None
    for stage in STAGE_ORDER:
        seal = seals[stage]
        assert is_full_digest(seal["sha256"])
        assert is_full_digest(seal["merkle_root"])
        assert seal["leaf_count"] >= 1
        assert seal["sha256"] not in seen_sha
        assert seal["merkle_root"] not in seen_root
        assert seal["previous_stage_sha256"] == previous
        seen_sha.add(seal["sha256"])
        seen_root.add(seal["merkle_root"])
        previous = seal["sha256"]
    verify_stage_chain(seals)
    assert set(seals) == set(STAGE_ORDER) | {"graph"}
    graph_seal = seals["graph"]
    assert is_full_digest(graph_seal["sha256"])
    assert is_full_digest(graph_seal["merkle_root"])
    nodes = report["step_3_graph"]["nodes"]
    edges = report["step_3_graph"]["edges"]
    recomputed = seal_graph(nodes, edges)
    assert recomputed["merkle_root"] == graph_seal["merkle_root"]
    tampered = [dict(nodes[0], label="tampered")] + nodes[1:]
    tampered_seal = seal_graph(tampered, edges)
    assert tampered_seal["merkle_root"] != graph_seal["merkle_root"]


def test_tampered_stage_chain_fails_closed():
    corpus = _tiny_corpus()
    source_id = "tiny@tamper"
    report = run_pipeline(corpus, source_id=source_id)
    extraction = extract(corpus, source_id)
    resolution = resolve(corpus, extraction)
    graph = build(resolution)
    evaluation = evaluate(corpus, graph)

    def govern(seals):
        return enforce_governance(
            corpus=corpus,
            extraction=extraction,
            resolution=resolution,
            graph=graph,
            evaluation=evaluation,
            seals=seals,
            fail_closed=False,
        )

    fresh = govern(report["seals"])
    assert fresh["verdict"] == "PASS"
    assert fresh["violated_invariants"] == []

    mutated_extract = copy.deepcopy(report["seals"])
    mutated_extract["extract"]["sha256"] = _flip_digest(mutated_extract["extract"]["sha256"])
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_stage_chain(mutated_extract)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        govern(mutated_extract)

    mutated_resolve = copy.deepcopy(report["seals"])
    mutated_resolve["resolve"]["sha256"] = _flip_digest(mutated_resolve["resolve"]["sha256"])
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_stage_chain(mutated_resolve)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        govern(mutated_resolve)

    # Rewriting the downstream pointer to the mutated upstream digest still
    # fails closed, because the sealed payload no longer matches.
    rewritten = copy.deepcopy(mutated_extract)
    rewritten["resolve"]["previous_stage_sha256"] = rewritten["extract"]["sha256"]
    verify_stage_chain(rewritten)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        govern(rewritten)

    dropped = copy.deepcopy(report["seals"])
    dropped["resolve"].pop("previous_stage_sha256")
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_stage_chain(dropped)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        govern(dropped)

    altered = copy.deepcopy(report["seals"])
    altered["build"]["previous_stage_sha256"] = altered["extract"]["sha256"]
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_stage_chain(altered)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        govern(altered)

    placeholder = copy.deepcopy(report["seals"])
    placeholder["query"]["previous_stage_sha256"] = "0" * 64
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_stage_chain(placeholder)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        govern(placeholder)

    missing_genesis = copy.deepcopy(report["seals"])
    missing_genesis["extract"].pop("previous_stage_sha256")
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_stage_chain(missing_genesis)

    payload = {"kind": "extract", "previous_stage_sha256": None}
    leaves = [b"extract-leaf"]
    seal = seal_payload("extract", payload, leaves)
    assert seal["previous_stage_sha256"] is None
    detached = dict(seal)
    detached.pop("previous_stage_sha256")
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_seal("extract", payload, leaves, detached)

    previous = seal["sha256"]
    resolve_payload = {"kind": "resolve", "previous_stage_sha256": previous}
    resolve_leaves = [b"resolve-leaf"]
    resolve_seal = seal_payload("resolve", resolve_payload, resolve_leaves)
    rebound = dict(resolve_payload)
    rebound["previous_stage_sha256"] = _flip_digest(previous)
    resealed = seal_payload("resolve", rebound, resolve_leaves)
    assert resealed["sha256"] != resolve_seal["sha256"]
    assert resealed["previous_stage_sha256"] == rebound["previous_stage_sha256"]
    with pytest.raises(SealError, match="previous_stage_sha256"):
        verify_seal("resolve", rebound, resolve_leaves, resolve_seal)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        seal_payload("build", {"previous_stage_sha256": "f" * 64}, [b"build-leaf"])
    with pytest.raises(SealError, match="previous_stage_sha256"):
        seal_payload("extract", {"kind": "extract"}, leaves)
    with pytest.raises(SealError, match="previous_stage_sha256"):
        seal_payload(
            "extract",
            {"kind": "extract", "previous_stage_sha256": previous},
            leaves,
        )


def test_merkle_root_rejects_empty_and_placeholder_partitions():
    with pytest.raises(SealError, match="empty"):
        merkle_root_hex([])
    leaves = [b"alpha", b"beta"]
    root = merkle_root_hex(leaves)
    assert is_full_digest(root)
    payload = {"nodes": [], "edges": []}
    seal = {
        "stage": "graph",
        "sha256": "0" * 64,
        "merkle_root": root,
        "leaf_count": 2,
    }
    assert verify_seal("graph", payload, leaves, seal) is False


def test_shannon_entropy_invariants():
    uniform = shannon_entropy([1, 1, 1, 1])
    concentrated = shannon_entropy([8, 1, 1, 1])
    assert uniform == pytest.approx(2.0)
    assert concentrated < uniform
    assert normalized_entropy([1, 1, 1, 1]) == pytest.approx(1.0)
    assert 0.0 <= normalized_entropy([8, 1, 1, 1]) <= 1.0
    report = entropy_report(
        [
            {"source_id": "a", "relation": "owns_repo"},
            {"source_id": "b", "relation": "owns_repo"},
            {"source_id": "a", "relation": "serves_endpoint"},
        ]
    )
    assert report["source_attribution"]["shannon_entropy"] > 0
    assert report["relation_distribution"]["normalized_entropy"] >= 0


def test_entropy_fail_closed_on_malformed_and_empty_partitions():
    with pytest.raises(EntropyError, match="empty partition"):
        shannon_entropy([])
    with pytest.raises(EntropyError, match="empty partition"):
        shannon_entropy([0, 0, 0])
    with pytest.raises(EntropyError, match="malformed"):
        shannon_entropy([-1, 2])
    with pytest.raises(EntropyError, match="malformed"):
        shannon_entropy(["x", 1])
    with pytest.raises(EntropyError, match="empty partition"):
        entropy_report([])
    with pytest.raises(EntropyError, match="malformed"):
        entropy_report([{"relation": "owns_repo"}])


def test_perron_frobenius_star_graph_ranks_hub_first():
    matrix = np.array(
        [
            [0.0, 1.0, 1.0, 1.0],
            [0.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    # Authority rows: hub is node 0 receiving from 1,2,3. The matrix above is
    # column-oriented from hub to leaves; transpose to authority form.
    scores = perron_frobenius_scores(matrix + matrix.T + np.eye(4))
    assert scores[0] == max(scores)
    assert scores.sum() == pytest.approx(1.0)
    ranking = dominance_ranking(
        ["hub", "a", "b", "c"],
        [
            {"subject": "a", "relation": "cites", "object": "hub"},
            {"subject": "b", "relation": "cites", "object": "hub"},
            {"subject": "c", "relation": "cites", "object": "hub"},
        ],
    )
    assert ranking["ranking"][0]["id"] == "hub"
    assert ranking["converged"] is True


def test_dominance_fail_closed_on_malformed_graphs():
    with pytest.raises(DominanceError, match="malformed"):
        perron_frobenius_scores(np.array([1.0, 2.0]))
    with pytest.raises(DominanceError, match="malformed"):
        perron_frobenius_scores(np.array([[1.0, -0.2], [0.0, 1.0]]))
    with pytest.raises(DominanceError, match="malformed"):
        perron_frobenius_scores(np.array([[1.0, math.nan], [0.0, 1.0]]))
    with pytest.raises(Exception, match="dangling|malformed"):
        dominance_ranking(
            ["a"],
            [{"subject": "a", "relation": "x", "object": "missing"}],
        )


def test_dominance_fail_closed_on_empty_partitions():
    with pytest.raises(DominanceError, match="empty partition"):
        perron_frobenius_scores(np.zeros((0, 0)))
    with pytest.raises(DominanceError, match="empty partition"):
        perron_frobenius_scores(np.zeros((3, 3)))
    with pytest.raises(DominanceError, match="empty partition"):
        dominance_ranking([], [])
    with pytest.raises(DominanceError, match="empty partition"):
        dominance_ranking(["a", "b"], [])


def test_dominance_fail_closed_on_non_convergent_matrices():
    oscillating = np.array([[0.0, 2.0], [0.5, 0.0]], dtype=np.float64)
    with pytest.raises(DominanceError, match="non-convergent"):
        perron_frobenius_scores(oscillating, max_iter=40, tol=1e-15)
    with pytest.raises(DominanceError, match="non-convergent"):
        dominance_ranking(
            ["hub", "a", "b", "c"],
            [
                {"subject": "a", "relation": "cites", "object": "hub"},
                {"subject": "b", "relation": "cites", "object": "hub"},
                {"subject": "c", "relation": "cites", "object": "hub"},
            ],
            max_iter=1,
            tol=1e-18,
        )


def test_governance_pass_on_master_index_and_fail_closed_report():
    report = run_pipeline_from_path(MASTER_INDEX)
    governance = report["governance"]
    assert governance["verdict"] == "PASS"
    assert governance["violated_invariants"] == []
    assert governance["fail_closed"] is True
    assert 0.0 <= governance["governance_integrity"]["score"] <= 1.0
    assert governance["entropy"]["source_attribution"]["shannon_entropy"] >= 0.0
    assert governance["dominance"]["converged"] is True
    assert governance["dominance"]["ranking"]


def test_cli_success_and_nonzero_fail_closed_exits(tmp_path):
    out = tmp_path / "report.json"
    assert main(["--corpus", str(MASTER_INDEX), "--out", str(out)]) == EXIT_OK
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["governance"]["verdict"] == "PASS"
    assert payload["seals"]["graph"]["merkle_root"]

    missing = main(["--corpus", str(tmp_path / "missing.json")])
    assert missing == EXIT_USAGE
    assert missing != 0

    bad = tmp_path / "uncited.json"
    corpus = _tiny_corpus()
    corpus["facts"][0].pop("passage")
    bad.write_text(json.dumps(corpus), encoding="utf-8")
    code = main(["--corpus", str(bad)])
    assert code == EXIT_FAIL_CLOSED
    assert code != 0

    dangling = tmp_path / "dangling.json"
    dangling_corpus = _tiny_corpus()
    dangling_corpus["facts"].append(
        {
            "subject": "repo:one",
            "relation": "depends_on",
            "object": "repo:missing",
            "passage": "facts[dangling]",
        }
    )
    dangling.write_text(json.dumps(dangling_corpus), encoding="utf-8")
    code = main(["--corpus", str(dangling)])
    assert code == EXIT_FAIL_CLOSED
    assert code != 0

    proc = subprocess.run(
        [sys.executable, "-m", "modules.knowledge_graph", "--corpus", str(MASTER_INDEX)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT)},
    )
    assert proc.returncode == 0
    printed = json.loads(proc.stdout)
    assert printed["governance"]["verdict"] == "PASS"


def test_module_source_contains_no_hardcoded_stripe_account_ids():
    for path in MODULE_DIR.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not __import__("re").search(r"acct_[A-Za-z0-9]{8,}", text)
        assert "sk_live_" not in text
        assert "whsec_" not in text


def test_cli_governance_fail_exit_when_gold_f1_breaks(tmp_path):
    corpus = _tiny_corpus()
    corpus["gold_set"]["relations"].append(["repo:two", "depends_on", "repo:one"])
    path = tmp_path / "gold-miss.json"
    path.write_text(json.dumps(corpus), encoding="utf-8")
    code = main(["--corpus", str(path)])
    assert code == EXIT_GOVERNANCE
    with pytest.raises(GovernanceFailure):
        run_pipeline(corpus, source_id="tiny@gold")
