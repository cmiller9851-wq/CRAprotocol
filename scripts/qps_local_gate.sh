#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v lake >/dev/null 2>&1; then
  if [[ -x "$HOME/.elan/bin/lake" ]]; then
    export PATH="$HOME/.elan/bin:$PATH"
  else
    echo "FAIL: lake/lean not installed" >&2
    exit 1
  fi
fi

if grep -nE '(^|[^[:alnum:]_])(sorry|admit)([^[:alnum:]_]|$)|^[[:space:]]*axiom ' QPS/Synthesis.lean | grep -vE 'There is no `sorry`'; then
  echo "FAIL: forbidden Lean tokens in Synthesis.lean" >&2
  exit 1
fi

(
  cd QPS
  lake build
  AXIOM_LOG="$(lake env lean AxiomAudit.lean)"
  printf '%s\n' "$AXIOM_LOG"
  if printf '%s\n' "$AXIOM_LOG" | grep -E 'sorryAx|ofReduceBool|Lean.trustCompiler|axiom _'; then
    echo "FAIL: unexpected axiom or sorryAx" >&2
    exit 1
  fi
  if printf '%s\n' "$AXIOM_LOG" | grep -vE 'depends on axioms: \[propext, Classical.choice, Quot.sound\]' | grep 'depends on axioms:'; then
    echo "FAIL: axiom set differs from the audited Lean foundations" >&2
    exit 1
  fi
)

PYTHONPATH=. python3 -m unittest tests.qps.test_functional -v
node --test tests/qps/qps_priority.test.mjs

echo "QPS local gate completed"
