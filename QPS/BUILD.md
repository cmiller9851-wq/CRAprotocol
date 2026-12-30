# Reproducible QPS build

These commands rebuild the Lean proofs, audit axioms, and run the executable tests. They do not deploy Supreme and they do not authorize any transaction.

## Prerequisites

- Lean 4 via elan, toolchain `leanprover/lean4:v4.37.1`
- Python 3.10+ 
- Node.js 18+
- `pytest` is optional; the Python suite also runs under `unittest`

## Lean proofs

```bash
curl https://elan.lean-lang.org/elan-init.sh -sSf | sh -s -- -y
export PATH="$HOME/.elan/bin:$PATH"
cd QPS
lake build
lake env lean AxiomAudit.lean
```

Expected:

- `lake build` succeeds
- each audited theorem reports only `propext`, `Classical.choice`, and `Quot.sound`
- `grep -nE '(^|[^[:alnum:]_])(sorry|admit)([^[:alnum:]_]|$)' Synthesis.lean` prints nothing

## Executable checks

From the repository root:

```bash
PYTHONPATH=. python3 -m pytest tests/qps/test_functional.py -q
# or
PYTHONPATH=. python3 -m unittest tests.qps.test_functional -v

node --test tests/qps/qps_priority.test.mjs
```

## One-shot local gate

```bash
bash scripts/qps_local_gate.sh
```

The gate fails closed: any Lean error, unexpected axiom, Python failure, or JS failure is a non-zero exit.

## What this build does not do

- It does not mark a GitHub check as PASS by assertion.
- It does not deploy `quickprompt-solutions` Supreme.
- Production deployment requires owner approval after exact-head CI and independent proof review.
