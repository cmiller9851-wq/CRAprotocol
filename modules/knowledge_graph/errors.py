"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations


class KnowledgeGraphError(Exception):
    """Base fail-closed error for the knowledge-graph governance pipeline."""


class CitationError(KnowledgeGraphError):
    """Raised when a fact or entity is missing an immutable source citation."""


class IntegrityError(KnowledgeGraphError):
    """Raised when the graph violates referential integrity."""


class ResolutionError(KnowledgeGraphError):
    """Raised when resolution would silently merge a conflicting pair."""


class SealError(KnowledgeGraphError):
    """Raised when a stage or graph seal cannot be produced or verified."""


class EntropyError(KnowledgeGraphError):
    """Raised when Shannon entropy cannot be computed on a valid partition."""


class DominanceError(KnowledgeGraphError):
    """Raised when Perron-Frobenius dominance ranking cannot be certified."""


class QueryError(KnowledgeGraphError):
    """Raised when a query is malformed."""


class UnsupportedClaimError(KnowledgeGraphError):
    """Raised when a claim has no cited supporting path."""


class GovernanceFailure(KnowledgeGraphError):
    """Raised when a fail-closed governance gate rejects the graph."""

    def __init__(self, message: str, verdict: dict | None = None) -> None:
        super().__init__(message)
        self.verdict = verdict or {}
