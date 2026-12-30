// Supreme-compatible QPS review-priority functional.
// Identical algebra to QPS/Synthesis.lean and QPS/functional.py.
// Q prioritizes review only. It never certifies truth, authorizes a
// transaction, or asserts asset ownership.

const PURPOSE = "REVIEW_PRIORITY_ONLY";
const FORMULA_ID = "QPS_CANDIDATE_V1";
const DEFAULT_WEIGHT = 1 / 3;
const LORENTZ_SCALER = 1.61803398875;

function domainError(message) {
  const err = new RangeError(message);
  err.code = "QPS_DOMAIN";
  return err;
}

function finiteNumber(value, label) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw domainError(label + " must be a finite number");
  }
  return value;
}

function unit(value, label) {
  const n = finiteNumber(value, label);
  if (n < 0 || n > 1) throw domainError(label + " must lie in [0, 1]");
  return n;
}

function positive(value, label) {
  const n = finiteNumber(value, label);
  if (!(n > 0)) throw domainError(label + " must be positive");
  return n;
}

function nonNegative(value, label) {
  const n = finiteNumber(value, label);
  if (n < 0) throw domainError(label + " must be non-negative");
  return n;
}

function weights(alpha = DEFAULT_WEIGHT, beta = DEFAULT_WEIGHT, gamma = DEFAULT_WEIGHT) {
  const a = nonNegative(alpha, "alpha");
  const b = nonNegative(beta, "beta");
  const g = nonNegative(gamma, "gamma");
  if (Math.abs(a + b + g - 1) > 1e-12) {
    throw domainError("weights must satisfy alpha + beta + gamma = 1");
  }
  return [a, b, g];
}

function mix(P, G, R, alpha = DEFAULT_WEIGHT, beta = DEFAULT_WEIGHT, gamma = DEFAULT_WEIGHT) {
  const [a, b, g] = weights(alpha, beta, gamma);
  return a * unit(P, "P") + b * unit(G, "G") + g * unit(R, "R");
}

function qPriority(D, P, G, R, alpha = DEFAULT_WEIGHT, beta = DEFAULT_WEIGHT, gamma = DEFAULT_WEIGHT) {
  return (1 - unit(D, "D")) * mix(P, G, R, alpha, beta, gamma);
}

function constraintFidelity(satisfied, total) {
  const s = nonNegative(satisfied, "satisfied");
  const t = positive(total, "total");
  if (s > t) throw domainError("satisfied cannot exceed total");
  return s / t;
}

function bayesPosterior(priorAnomaly, likelihoodAnomaly, likelihoodNormal) {
  const piA = unit(priorAnomaly, "prior_anomaly");
  const lA = positive(likelihoodAnomaly, "likelihood_anomaly");
  const lN = positive(likelihoodNormal, "likelihood_normal");
  const evidence = piA * lA + (1 - piA) * lN;
  if (!(evidence > 0)) throw domainError("Bayes evidence must be positive");
  return (piA * lA) / evidence;
}

function singularityAcceleratedState(inputSignal, scaler = LORENTZ_SCALER) {
  const x = finiteNumber(inputSignal, "input_signal");
  const phi = finiteNumber(scaler, "scaler");
  return (x * phi) ** 2;
}

function singularityGrowth(acceleratedState, reference = 1) {
  const a = nonNegative(acceleratedState, "accelerated_state");
  const ref = positive(reference, "reference");
  const denom = a + ref;
  if (!(denom > 0)) throw domainError("growth denominator must be positive");
  return a / denom;
}

function residualFromAnomaly(anomalyScore) {
  return unit(anomalyScore, "anomaly_score");
}

function evaluate(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw domainError("QPS input object required");
  }
  const alpha = input.alpha === undefined ? DEFAULT_WEIGHT : input.alpha;
  const beta = input.beta === undefined ? DEFAULT_WEIGHT : input.beta;
  const gamma = input.gamma === undefined ? DEFAULT_WEIGHT : input.gamma;
  const [a, b, g] = weights(alpha, beta, gamma);
  const D = unit(input.D, "D");
  const P = unit(input.P, "P");
  const G = unit(input.G, "G");
  const R = unit(input.R, "R");
  const Q = qPriority(D, P, G, R, a, b, g);
  return {
    formula_id: FORMULA_ID,
    purpose: PURPOSE,
    Q, D, P, G, R,
    alpha: a, beta: b, gamma: g,
    authorizes_transaction: false,
    certifies_truth: false,
    asserts_asset_ownership: false,
  };
}

function rankReviews(items) {
  if (!Array.isArray(items)) throw domainError("items must be an array");
  return items
    .map((item, index) => ({ ...evaluate(item), index, id: item.id }))
    .sort((a, b) => (b.Q - a.Q) || (a.index - b.index));
}

export {
  PURPOSE,
  FORMULA_ID,
  DEFAULT_WEIGHT,
  LORENTZ_SCALER,
  weights,
  mix,
  qPriority,
  constraintFidelity,
  bayesPosterior,
  singularityAcceleratedState,
  singularityGrowth,
  residualFromAnomaly,
  evaluate,
  rankReviews,
};
