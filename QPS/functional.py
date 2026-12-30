"""Exact rational implementation of the candidate QPS audit-priority functional.

This module is the executable counterpart of ``QPS/Synthesis.lean``.
It scores review priority only. It does not certify truth, authorize
transactions, or assert asset ownership.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Mapping, Sequence, Union

Number = Union[int, float, str, Fraction]

PURPOSE = "REVIEW_PRIORITY_ONLY"
FORMULA_ID = "QPS_CANDIDATE_V1"
DEFAULT_WEIGHT = Fraction(1, 3)
LORENTZ_SCALER = Fraction("1.61803398875")  # source constant in singularity.py
PCF_THRESHOLD = Fraction("9.96")
PCF_RATE = Fraction("0.1")


class QPSDomainError(ValueError):
    """Raised when an input is outside the declared domain."""


def _rat(value: Number, label: str) -> Fraction:
    if isinstance(value, bool) or value is None:
        raise QPSDomainError(f"{label} must be a real number")
    if isinstance(value, Fraction):
        q = value
    elif isinstance(value, int):
        q = Fraction(value)
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise QPSDomainError(f"{label} must be finite")
        q = Fraction(str(value))
    elif isinstance(value, str):
        try:
            q = Fraction(value)
        except (ValueError, ZeroDivisionError) as exc:
            raise QPSDomainError(f"{label} is not a rational") from exc
    else:
        raise QPSDomainError(f"{label} must be a real number")
    return q


def _unit(value: Number, label: str) -> Fraction:
    q = _rat(value, label)
    if q < 0 or q > 1:
        raise QPSDomainError(f"{label} must lie in [0, 1]")
    return q


def _positive(value: Number, label: str) -> Fraction:
    q = _rat(value, label)
    if q <= 0:
        raise QPSDomainError(f"{label} must be positive")
    return q


def _nonnegative(value: Number, label: str) -> Fraction:
    q = _rat(value, label)
    if q < 0:
        raise QPSDomainError(f"{label} must be non-negative")
    return q


def weights(alpha: Number = DEFAULT_WEIGHT, beta: Number = DEFAULT_WEIGHT, gamma: Number = DEFAULT_WEIGHT) -> tuple[Fraction, Fraction, Fraction]:
    a = _nonnegative(alpha, "alpha")
    b = _nonnegative(beta, "beta")
    g = _nonnegative(gamma, "gamma")
    if a + b + g != 1:
        raise QPSDomainError("weights must satisfy alpha + beta + gamma = 1")
    return a, b, g


def mix(P: Number, G: Number, R: Number, alpha: Number = DEFAULT_WEIGHT, beta: Number = DEFAULT_WEIGHT, gamma: Number = DEFAULT_WEIGHT) -> Fraction:
    a, b, g = weights(alpha, beta, gamma)
    return a * _unit(P, "P") + b * _unit(G, "G") + g * _unit(R, "R")


def q_priority(
    D: Number,
    P: Number,
    G: Number,
    R: Number,
    alpha: Number = DEFAULT_WEIGHT,
    beta: Number = DEFAULT_WEIGHT,
    gamma: Number = DEFAULT_WEIGHT,
) -> Fraction:
    """Return Q = (1 - D) * (αP + βG + γR) on the declared unit domain."""
    d = _unit(D, "D")
    return (1 - d) * mix(P, G, R, alpha, beta, gamma)


def constraint_fidelity(satisfied: Number, total: Number) -> Fraction:
    """D from verified constraint counts. Empty totals are rejected."""
    s = _nonnegative(satisfied, "satisfied")
    t = _positive(total, "total")
    if s > t:
        raise QPSDomainError("satisfied cannot exceed total")
    return s / t


def quality_fidelity(scores: Sequence[Number], max_score: Number = 100) -> Fraction:
    """Map src/dqfr/metrics.py percentage DQFR onto [0, 1]."""
    if not scores:
        raise QPSDomainError("quality fidelity requires a non-empty score list")
    cap = _positive(max_score, "max_score")
    total = Fraction(0)
    for i, score in enumerate(scores):
        q = _rat(score, f"quality_score[{i}]")
        if q < 0 or q > cap:
            raise QPSDomainError("quality scores must lie in [0, max_score]")
        total += q
    return total / (len(scores) * cap)


def fulfillment_fidelity(output: str, constraints: Sequence[str]) -> Fraction:
    """Map dqfr_sovereign_audit.py fulfillment onto [0, 1]."""
    if not isinstance(output, str):
        raise QPSDomainError("output must be a string")
    if not constraints:
        raise QPSDomainError("fulfillment fidelity requires at least one constraint")
    hits = 0
    haystack = output.lower()
    for i, constraint in enumerate(constraints):
        if not isinstance(constraint, str) or constraint == "":
            raise QPSDomainError(f"constraint[{i}] must be a non-empty string")
        if constraint.lower() in haystack:
            hits += 1
    return Fraction(hits, len(constraints))


def bayes_posterior(prior_anomaly: Number, likelihood_anomaly: Number, likelihood_normal: Number) -> Fraction:
    """Exact Wormholio-style two-hypothesis posterior, without eps smoothing."""
    pi_a = _unit(prior_anomaly, "prior_anomaly")
    la = _positive(likelihood_anomaly, "likelihood_anomaly")
    ln = _positive(likelihood_normal, "likelihood_normal")
    pi_n = 1 - pi_a
    evidence = pi_a * la + pi_n * ln
    if evidence <= 0:
        raise QPSDomainError("Bayes evidence must be positive")
    return (pi_a * la) / evidence


def singularity_accelerated_state(input_signal: Number, scaler: Number = LORENTZ_SCALER) -> Fraction:
    """Recover A(x) = (x * LorentzScaler)^2 from singularity.py."""
    x = _rat(input_signal, "input_signal")
    phi = _rat(scaler, "scaler")
    return (x * phi) ** 2


def singularity_growth(accelerated_state: Number, reference: Number = 1) -> Fraction:
    """G = A / (A + A_ref) with A >= 0 and A_ref > 0."""
    a = _nonnegative(accelerated_state, "accelerated_state")
    ref = _positive(reference, "reference")
    denom = a + ref
    if denom <= 0:
        raise QPSDomainError("growth denominator must be positive")
    return a / denom


def residual_from_anomaly(anomaly_score: Number) -> Fraction:
    """Independent residual from cra_reference.kernel anomaly_score in [0, 1]."""
    return _unit(anomaly_score, "anomaly_score")


def residual_from_entropy(entropy_bits: Number) -> Fraction:
    """Domain-repaired P_CF residual. Values at or below 9.96 map to 0.

    The published formula ``1 - exp(-0.1 * (H - 9.96))`` leaves [0, 1] when
    H < 9.96. This repair is a synthesis choice, recorded as such.
    """
    h = _rat(entropy_bits, "entropy_bits")
    if h < 0:
        raise QPSDomainError("entropy_bits must be non-negative")
    drift = h - PCF_THRESHOLD
    if drift <= 0:
        return Fraction(0)
    # Stay in rationals: 1 - e^{-k} is transcendental. Use a rational
    # saturating surrogate with the same repaired domain and range:
    # R = drift / (drift + 1/PCF_RATE) = drift / (drift + 10).
    # This keeps exact arithmetic and matches the published map only in
    # domain/range, not in pointwise values. Recorded as unresolved
    # if a floating exponential is required by a later revision.
    scale = 1 / PCF_RATE
    return drift / (drift + scale)


@dataclass(frozen=True)
class QPSResult:
    q: Fraction
    D: Fraction
    P: Fraction
    G: Fraction
    R: Fraction
    alpha: Fraction
    beta: Fraction
    gamma: Fraction
    purpose: str = PURPOSE
    formula_id: str = FORMULA_ID

    def as_dict(self) -> dict:
        def f(x: Fraction) -> str:
            return str(x)

        return {
            "formula_id": self.formula_id,
            "purpose": self.purpose,
            "Q": f(self.q),
            "D": f(self.D),
            "P": f(self.P),
            "G": f(self.G),
            "R": f(self.R),
            "alpha": f(self.alpha),
            "beta": f(self.beta),
            "gamma": f(self.gamma),
            "authorizes_transaction": False,
            "certifies_truth": False,
            "asserts_asset_ownership": False,
        }


def evaluate(
    *,
    D: Number,
    P: Number,
    G: Number,
    R: Number,
    alpha: Number = DEFAULT_WEIGHT,
    beta: Number = DEFAULT_WEIGHT,
    gamma: Number = DEFAULT_WEIGHT,
) -> QPSResult:
    a, b, g = weights(alpha, beta, gamma)
    d = _unit(D, "D")
    p = _unit(P, "P")
    growth = _unit(G, "G")
    r = _unit(R, "R")
    q = q_priority(d, p, growth, r, a, b, g)
    return QPSResult(q=q, D=d, P=p, G=growth, R=r, alpha=a, beta=b, gamma=g)


def rank_reviews(items: Iterable[Mapping[str, Number]]) -> list[dict]:
    """Sort review candidates by descending Q. Ties keep input order."""
    scored = []
    for index, item in enumerate(items):
        result = evaluate(
            D=item["D"],
            P=item["P"],
            G=item["G"],
            R=item["R"],
            alpha=item.get("alpha", DEFAULT_WEIGHT),
            beta=item.get("beta", DEFAULT_WEIGHT),
            gamma=item.get("gamma", DEFAULT_WEIGHT),
        )
        payload = result.as_dict()
        payload["index"] = index
        if "id" in item:
            payload["id"] = item["id"]
        scored.append(payload)
    scored.sort(key=lambda row: (-Fraction(row["Q"]), row["index"]))
    return scored
