"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)

Canonical Knowledge Graph & AI-Governance interface for CRA repositories.
"""

from .build import build
from .cli import main
from .errors import (
    CitationError,
    DominanceError,
    EntropyError,
    GovernanceFailure,
    IntegrityError,
    KnowledgeGraphError,
    SealError,
    UnsupportedClaimError,
)
from .evaluate import evaluate, precision_recall_f1
from .extract import extract
from .governance import enforce_governance, governance_integrity_score
from .metrics import (
    dominance_ranking,
    entropy_report,
    normalized_entropy,
    perron_frobenius_scores,
    shannon_entropy,
)
from .pipeline import run_pipeline, run_pipeline_from_path, serialize_report
from .profile import profile
from .provenance import merkle_root_hex, seal_graph, seal_payload, verify_seal, verify_stage_chain
from .query import cited_claim, run_queries, traverse
from .resolve import resolve

__all__ = [
    "CitationError",
    "DominanceError",
    "EntropyError",
    "GovernanceFailure",
    "IntegrityError",
    "KnowledgeGraphError",
    "SealError",
    "UnsupportedClaimError",
    "build",
    "cited_claim",
    "dominance_ranking",
    "enforce_governance",
    "entropy_report",
    "evaluate",
    "extract",
    "governance_integrity_score",
    "main",
    "merkle_root_hex",
    "normalized_entropy",
    "perron_frobenius_scores",
    "precision_recall_f1",
    "profile",
    "resolve",
    "run_pipeline",
    "run_pipeline_from_path",
    "run_queries",
    "seal_graph",
    "seal_payload",
    "serialize_report",
    "shannon_entropy",
    "traverse",
    "verify_seal",
    "verify_stage_chain",
]
