"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .errors import GovernanceFailure, KnowledgeGraphError
from .pipeline import run_pipeline_from_path, serialize_report

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_GOVERNANCE = 2
EXIT_FAIL_CLOSED = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m modules.knowledge_graph",
        description=(
            "Deterministic CRA knowledge-graph and AI-governance pipeline. "
            "Account identifiers are read only from the supplied corpus."
        ),
    )
    parser.add_argument(
        "--corpus",
        "--index",
        dest="corpus",
        required=True,
        help="Path to MASTER_INDEX.json or a typed entity/fact corpus.",
    )
    parser.add_argument(
        "--out",
        dest="out",
        default=None,
        help="Optional path for the canonical graph and governance report.",
    )
    parser.add_argument(
        "--allow-failing-verdict",
        action="store_true",
        help="Write a FAIL report instead of raising; exit code remains non-zero.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    corpus_path = Path(args.corpus)
    if not corpus_path.is_file():
        print(f"corpus not found: {corpus_path}", file=sys.stderr)
        return EXIT_USAGE

    fail_closed = not args.allow_failing_verdict
    try:
        report = run_pipeline_from_path(corpus_path, fail_closed=fail_closed)
    except GovernanceFailure as exc:
        verdict = exc.verdict or {"verdict": "FAIL", "violated_invariants": [str(exc)]}
        _emit(verdict, args.out)
        print("GOVERNANCE FAIL", file=sys.stderr)
        return EXIT_GOVERNANCE
    except KnowledgeGraphError as exc:
        print(f"FAIL-CLOSED: {exc}", file=sys.stderr)
        return EXIT_FAIL_CLOSED
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"corpus error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    _emit(report, args.out)
    verdict = (report.get("governance") or {}).get("verdict")
    if verdict != "PASS":
        print("GOVERNANCE FAIL", file=sys.stderr)
        return EXIT_GOVERNANCE
    return EXIT_OK


def _emit(payload: dict, out_path: str | None) -> None:
    text = serialize_report(payload) if "schema_version" in payload else json.dumps(
        payload, indent=2, sort_keys=True
    ) + "\n"
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
    sys.stdout.write(text)


if __name__ == "__main__":
    raise SystemExit(main())
