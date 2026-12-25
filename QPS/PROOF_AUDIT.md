# QPS proof audit

This audit is independent of the statistical scoring path. Passing it means the Lean kernel accepted the encoded statements. It does not mean the candidate formula is a discovered law, a production control, or a truth certificate.

## Scope

- File under audit: `QPS/Synthesis.lean`
- Assistant: Lean 4.37.1, core library only
- No Mathlib
- No `sorry`, `admit`, or extra `axiom` declarations
- `#print axioms` recorded by `QPS/AxiomAudit.lean`

## Statement fidelity

| Required claim | Encoded theorem | Domain hypotheses used |
|---|---|---|
| \(0 \le Q \le 1\) | `QPS.q_mem_unit` | unit inputs and convex weights |
| monotone in \(P\) | `QPS.q_mono_P` | \(D \in [0,1]\), \(\alpha \ge 0\) |
| monotone in \(G\) | `QPS.q_mono_G` | \(D \in [0,1]\), \(\beta \ge 0\) |
| monotone in \(R\) | `QPS.q_mono_R` | \(D \in [0,1]\), \(\gamma \ge 0\) |
| antitone in \(D\) | `QPS.q_antitone_D` | unit \(D,P,G,R\) and convex weights |
| \(Q=0\) when \(D=1\) | `QPS.q_zero_of_full_fidelity` | none beyond the definition |
| no zero Bayes denominator | `QPS.bayesEvidence_pos` | \(\pi_A \in [0,1]\), \(L_A>0\), \(L_N>0\) |
| no zero growth denominator | `QPS.growthDenom_pos` | \(A \ge 0\), \(A_{ref}>0\) |
| no zero fidelity denominator | `QPS.fidelityDenom_pos` | `total > 0` |
| likelihood-scale invariance | `QPS.bayesPosterior_scale_invariant` | same Bayes domain and \(c>0\) |

The Lean statements match `FORMULA_SPEC.md`. They do **not** claim:

- that recovered source code already computed \(Q\)
- that default weights or \(A_{ref}\) are empirical constants
- that IEEE floating-point Supreme evaluation is bit-identical to \(\mathbb{Q}\)
- that \(Q\) authorizes any action

## Dependency audit

Observed axioms for every registered theorem:

```
[propext, Classical.choice, Quot.sound]
```

These are Lean's standard foundations. No `sorryAx` appears. `native_decide` is unused.

## Vacuity check

The main bound theorem is not vacuous: the hypotheses are satisfiable, for example \(D=P=G=R=0\) and \(\alpha=\beta=\gamma=1/3\). Executable tests evaluate that point and the corner set \(\{0,1\}^4\).

`QPS.q_zero_of_full_fidelity` needs no unit hypotheses on \(P,G,R\) because the factor \(1-D\) is identically zero. That is intentional and is also checked by tests.

## Separation from scoring

Formal verification stops at the algebraic functional and its declared normalizations. Ranking live telemetry, estimating likelihoods from data, and choosing review thresholds remain statistical or operational procedures outside this audit.

## Reproduction

See `QPS/BUILD.md`. A rebuild that prints `sorry`, `admit`, `sorryAx`, or any axiom outside `{propext, Classical.choice, Quot.sound}` is a failed audit.
