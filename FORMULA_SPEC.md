# QPS candidate formula specification

**Directive:** `QPS_FORMAL_MATHEMATICAL_SYNTHESIS_V1`  
**Owner:** Cory Miller  
**Status:** candidate synthesis, not an established theorem and not a proven novel discovery  
**Revision of record:** this repository's QPS package, Lean file `QPS/Synthesis.lean`, and executable modules listed below

`Q` is an **audit-priority score**. It ranks items for human review. It does **not** certify truth, authorize transactions, or assert asset ownership.

## 1. Recovered sources

Exact source revisions recovered for this synthesis:

| Artifact | Path | Commit |
|---|---|---|
| Wormholio Bayesian engine | `cmiller9851-wq/patriot_palm_tree/wormholio_bayesian_eng.py` | `eea7f58b96bba05a99e95975b435bbaf44742bff` |
| Wormholio enumeration note | `cmiller9851-wq/quickprompt-solutions/docs/production/2026-12-19/wormholio-equations-enumeration-2026-12-19.md` | `1ca24d1a50978689246f2e8c9493c6b65772f184` |
| Singularity oscillation | `CRAprotocol/singularity.py` | `7ce8756964e1a6ee4d510980687572f8a072f77f` |
| CRA Shannon / P_CF spec | `CRAprotocol/docs/math_spec.md` | `00e04cfdea140a0760d4e89b823cc5c44684a896` |
| CRA entropy implementation | `CRAprotocol/scorecard.py` | `4b039ae3288ea2b79a09083da4658ad72fa77b86` |
| CRA reference anomaly kernel | `CRAprotocol/cra_reference/kernel.py` | `d3c080413ca066812688dfb723e874f3742f8788` |
| DQFR quality ratio | `CRAprotocol/src/dqfr/metrics.py` | `7e1f96b1cb1a79d3ebfccbc55b602c6ea625845d` |
| DQFR fulfillment rate | `CRAprotocol/dqfr_sovereign_audit.py` | `ba3478db9135654cb32c3beb409bc4f33789e2e1` |
| DQFR dataset calculator | `CRAprotocol/dqfr_calculator/compute.py` | `622913cdbef59cf7e8a344549722e2e4fad258ed` |
| CRA valuation kernel | `CRAprotocol/cra_mathematical_kernel.py` | `3ff92639813b0c6fef0f833343f06440ea8e1c9f` |
| CPC / solvency kernel in Supreme | `cmiller9851-wq/quickprompt-solutions/supreme/worker.js` | `6db57816437337af3eec557c0870f69c439f424c` |
| FENI phi scaling | `CRAprotocol/cra_feni_enforcer.py` | `05a1172c7006710f3200d136c322400a2a06afed` |
| Solvency write-up | `CRAprotocol/solvency _equation.md` | recovered from `main` at `7601b73de0019c2a6f3578cdc439b5acd049d02c` |

Unrecovered bodies, recorded as gaps: phone/Pythonista `gp_bayesian_engine.py`, ArDrive `quantum_wormholio.py`, Sigma-3 numeric threshold.

## 2. Recovered equations, symbols, domains

### 2.1 Wormholio Bayesian engine

Implemented posterior:

\[
P(\mathrm{Anomaly}\mid x)
=
\frac{w_A}{w_A+w_N},\quad
w_A = \pi_A L_A,\quad
w_N = (1-\pi_A) L_N
\]

Source defaults: \(\pi_A = 0.01\). Likelihoods are multinomial Benford vs uniform leading-digit models, computed in log space with `eps = 1e-12`. Domain of the returned posterior is intended as \([0,1]\). The source raises if no leading digits exist. Wasserstein distance is a separate unbounded diagnostic and is **not** used as \(P\).

### 2.2 Singularity oscillation

\[
A(x) = (x \cdot 1.61803398875)^2
\]

`RESONANCE_TARGET = 3.5e12` Hz. \(A(x)\) is unbounded on \(\mathbb{R}\). The source does not define a \([0,1]\) growth factor.

### 2.3 CRA containment / reflexion / audit

Shannon entropy, bits/token:

\[
H(t) = -\sum_i p_i \log_2 p_i
\]

Published containment-failure map:

\[
P_{CF} \approx 1 - e^{-0.1 \cdot (H(t)-9.96)}
\]

`scorecard.py` implements \(H(t)\) and the breach predicate \(H(t) > 9.96\). It does not implement \(P_{CF}\).

Reference kernel anomaly score is independently constrained to \([0,1]\), with quarantine threshold \(0.85\).

### 2.4 DQFR, three conflicting operationalizations

1. Data Quality Fidelity Ratio: \(\mathrm{DQFR}_{quality} = 100 \cdot (\sum s_i)/(n \cdot 100)\). Empty log returns `0.0`.
2. Direct Query Fulfillment Rate: \(100 \cdot k / m\). Division by zero if the constraint list is empty.
3. Dataset DQFR calculator: a penalized ratio in \([0,1]\).

README/CRA_README use “Direct Query Fulfillment Rate”. `docs/integration_guide.md` and `src/dqfr/metrics.py` use “Data Quality Fidelity Ratio”.

### 2.5 CPC debt is a different \(D\)

Supreme / solvency:

\[
D_{CPC} \in \{0,1\}, \qquad S = C/(D_{CPC}+1)
\]

This \(D_{CPC}\) is authorship-credit debt. It is **not** constraint fidelity.

### 2.6 Other recovered kernels, not mixed into \(Q\)

- CRA valuation weights \(w_i = L_i / \sum L\), with \(\sum L = V_0\) conserved.
- FENI liquidation \(= \mathrm{amount} \cdot \varphi\), \(\varphi = (1+\sqrt{5})/2\).
- QBist bit engine (`qbism.py`).
- Fixed-point grid kernel.

These remain source artifacts. They are not silently folded into \(Q\).

## 3. Conflict resolution

| Conflict | Resolution used by QPS |
|---|---|
| Symbol \(D\) means CPC debt in Supreme and fidelity in this directive | QPS \(D\) is verified constraint fidelity. CPC debt is written \(D_{CPC}\) and is not an input of \(Q\). |
| Three DQFR definitions | Primary \(D\) is constraint fidelity \(k/m\). Quality-score DQFR and fulfillment DQFR are adapters onto \([0,1]\). Empty denominators are rejected. |
| \(P_{CF}\) claimed in \([0,1]\) but is negative for \(H<9.96\) | Residual \(R\) from entropy uses the repaired map \(R=0\) for \(H\le 9.96\). Pointwise equality with the published exponential is **not** claimed. |
| Wormholio `eps` smoother | Formal posterior uses exact positive likelihoods. The `1e-12` smoother remains a numerical implementation detail of the historical engine. |
| Singularity \(A(x)\) unbounded | \(G = A/(A+A_{ref})\) with declared \(A_{ref}>0\). Default \(A_{ref}=1\) is a synthesis parameter. |
| Lorentz scaler vs FENI \(\varphi\) | Recovered \(A(x)\) uses the source constant `1.61803398875`. FENI uses exact \(\varphi\). |

## 4. Candidate functional

\[
Q = (1-D)\,[\alpha P + \beta G + \gamma R]
\]

\[
\alpha+\beta+\gamma=1,\qquad \alpha,\beta,\gamma\ge 0
\]

\[
D,P,G,R \in [0,1]
\]

Default weights, used only when the caller does not supply a simplex point: \(\alpha=\beta=\gamma=1/3\). That default is an assumption, not a recovered constant.

### 4.1 Normalizations

**\(D\)** — verified constraint fidelity:

\[
D = \frac{k}{m},\qquad m>0,\quad 0\le k\le m
\]

Quality adapter: \(D = (\sum s_i)/(n \cdot s_{\max})\) with each \(s_i \in [0,s_{\max}]\), \(n>0\).

**\(P\)** — Wormholio anomaly posterior, exact form:

\[
P = \frac{\pi_A L_A}{\pi_A L_A + (1-\pi_A) L_N}
\]

Domain: \(\pi_A\in[0,1]\), \(L_A>0\), \(L_N>0\). Then the evidence is positive, so the denominator is defined.

**\(G\)** — normalized Singularity growth:

\[
G = \frac{A}{A+A_{ref}},\qquad A\ge 0,\quad A_{ref}>0
\]

\(A\) may be supplied directly or recovered as \(A(x)=(x\cdot 1.61803398875)^2\).

**\(R\)** — independent residual risk, one of:

1. CRA reference `anomaly_score` \(\in[0,1]\).
2. Domain-repaired entropy residual  
   \(R=0\) if \(H\le 9.96\), else \(R = \Delta/(\Delta+10)\) with \(\Delta=H-9.96\).  
   This surrogate preserves the repaired domain and unit range. It is **not** the published exponential.

\(R\) is required to be supplied from a residual channel independent of the algebraic combination. Setting \(R:=1-D\) is rejected as a definition of independence.

## 5. Theorems encoded in Lean 4

Over \(\mathbb{Q}\), under the declared domains:

1. \(0\le Q\le 1\)
2. \(Q\) is monotone in \(P\), \(G\), and \(R\)
3. \(Q\) is antitone in \(D\)
4. \(D=1 \Rightarrow Q=0\)
5. Bayes evidence, growth denominator, and fidelity denominator are positive on their domains
6. The exact Bayes posterior is invariant under common likelihood scaling \(L\mapsto cL\), \(c>0\)

See `THEOREM_REGISTRY.json` and `QPS/PROOF_AUDIT.md`.

## 6. Comparison with published mathematics

The algebra of \(Q\) is a complementary fidelity gate times a convex combination of unit-interval scores. Convex combinations and linear opinion pools are classical. Complementary scoring \(1-D\) is classical. Two-hypothesis Bayes posteriors and invariance under common likelihood scaling are classical consequences of Bayes' theorem.

No originality claim is made for the algebraic skeleton. The portfolio-specific content is the identification of \(D,P,G,R\) with recovered CRA / Wormholio / Singularity / DQFR channels, together with the explicit conflict resolutions above.

## 7. Unresolved assumptions

1. Default weights \(1/3\) are not recovered from source.
2. Default \(A_{ref}=1\) is not recovered from `singularity.py`.
3. Entropy residual uses a rational surrogate, not \(1-e^{-0.1\Delta}\).
4. Historical Wormholio code adds `eps=1e-12` before logarithms; the formal posterior does not.
5. Phone-only Bayesian bodies were not recovered.
6. Sigma-3 numeric threshold remains unknown and is unused.
7. Lean proofs are over \(\mathbb{Q}\). IEEE floating-point evaluation in Supreme JS is a separate runtime representation; tests check agreement within \(10^{-12}\) on shared fixtures.
8. Independent proof review and exact-head CI are required before any production use. Production deployment requires owner approval.

## 8. Implementation map

| Surface | Path | Role |
|---|---|---|
| Lean definitions and proofs | `QPS/Synthesis.lean` | Kernel-checked statements |
| Exact Python functional | `QPS/functional.py` | Rational reference implementation |
| Supreme JS functional | `supreme/qps_priority.js` | Same algebra for Supreme |
| Tests | `tests/qps/` | Property, boundary, mutation, cross-check |
| Registry | `THEOREM_REGISTRY.json` | Theorem inventory |
| Build | `QPS/BUILD.md` | Reproduction instructions |
