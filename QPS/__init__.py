"""Candidate QPS audit-priority synthesis."""

from .functional import (
    FORMULA_ID,
    PURPOSE,
    QPSDomainError,
    QPSResult,
    bayes_posterior,
    constraint_fidelity,
    evaluate,
    fulfillment_fidelity,
    q_priority,
    quality_fidelity,
    rank_reviews,
    residual_from_anomaly,
    residual_from_entropy,
    singularity_accelerated_state,
    singularity_growth,
)

__all__ = [
    "FORMULA_ID",
    "PURPOSE",
    "QPSDomainError",
    "QPSResult",
    "bayes_posterior",
    "constraint_fidelity",
    "evaluate",
    "fulfillment_fidelity",
    "q_priority",
    "quality_fidelity",
    "rank_reviews",
    "residual_from_anomaly",
    "residual_from_entropy",
    "singularity_accelerated_state",
    "singularity_growth",
]
