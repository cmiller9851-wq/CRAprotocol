"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

import re
from typing import Any

from .errors import ResolutionError

BACKTICK_RE = re.compile(r"`([^`]+)`")
SUPERSEDE_MARKERS = ("archive", "supersede", "superseded", "consolidate", "v1", "legacy")


def _alias_map(merges: list[dict[str, Any]]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for merge in merges:
        canonical = merge["canonical_id"]
        mapping[canonical] = canonical
        for alias in merge.get("aliases") or []:
            mapping[str(alias)] = canonical
    return mapping


def _confirmed_aliases(corpus: dict[str, Any], extraction: dict[str, Any]) -> list[dict[str, Any]]:
    merges: list[dict[str, Any]] = []
    source_id = extraction["source_id"]
    owner = corpus.get("owner")
    owner_id = extraction.get("owner_id")
    if isinstance(owner, str) and owner_id:
        aliases = [owner]
        if "(" in owner and owner.endswith(")"):
            display = owner[: owner.rfind("(")].strip()
            handle = owner[owner.rfind("(") + 1 : -1].strip()
            if display:
                aliases.append(display)
            if handle:
                aliases.append(handle)
        merges.append(
            {
                "canonical_id": owner_id,
                "aliases": sorted(set(aliases)),
                "status": "merged",
                "source_id": source_id,
                "passage": "owner",
            }
        )

    explicit = corpus.get("alias_merges") or []
    for item in explicit:
        if not isinstance(item, dict) or not item.get("canonical_id"):
            raise ResolutionError("alias_merges entries require canonical_id")
        merges.append(
            {
                "canonical_id": item["canonical_id"],
                "aliases": list(item.get("aliases") or []),
                "status": "merged",
                "source_id": item.get("source_id") or source_id,
                "passage": item.get("passage") or "alias_merges",
            }
        )
    return merges


def _conflict(
    pair: list[str],
    status: str,
    reason: str,
    source_id: str,
    passage: str,
) -> dict[str, Any]:
    ordered = sorted(pair)
    return {
        "pair": ordered,
        "status": status,
        "reason": reason,
        "source_id": source_id,
        "passage": passage,
    }


def _flag_conflicts(corpus: dict[str, Any], extraction: dict[str, Any]) -> list[dict[str, Any]]:
    source_id = extraction["source_id"]
    flags: list[dict[str, Any]] = []
    accounts = extraction.get("discovered_accounts") or {}
    canonical = [aid for aid, info in accounts.items() if info.get("role") == "canonical_own"]
    legacy = [aid for aid, info in accounts.items() if info.get("role") == "legacy_isolated"]
    platform = [aid for aid, info in accounts.items() if info.get("role") == "connect_platform"]
    for left in canonical:
        for right in legacy:
            flags.append(
                _conflict(
                    [f"stripe:{left}", f"stripe:{right}"],
                    "kept_separate_conflict",
                    "Canonical live own account versus legacy isolated account discovered in corpus findings",
                    source_id,
                    "verified_audit_findings+schemas",
                )
            )
        for right in platform:
            flags.append(
                _conflict(
                    [f"stripe:{left}", f"stripe:{right}"],
                    "kept_separate_role",
                    "Canonical own account and Connect platform account are distinct roles",
                    source_id,
                    "schemas",
                )
            )

    repo_ids = extraction.get("repo_ids") or {}
    repositories = corpus.get("repositories") or []
    names = set(repo_ids)
    for index, repo in enumerate(repositories):
        if not isinstance(repo, dict) or not repo.get("name"):
            continue
        name = str(repo["name"])
        action = str(repo.get("next_scaling_action") or "")
        mentioned = [token for token in BACKTICK_RE.findall(action) if token in names and token != name]
        lowered = action.lower()
        if mentioned and any(marker in lowered for marker in SUPERSEDE_MARKERS):
            status = (
                "kept_separate_superseded"
                if "archive" in lowered or "supersede" in lowered or "v1" in lowered
                else "kept_separate_review"
            )
            for other in mentioned:
                flags.append(
                    _conflict(
                        [f"repo:{name}", f"repo:{other}"],
                        status,
                        action,
                        source_id,
                        f"repositories[{index}].next_scaling_action",
                    )
                )

    explicit = corpus.get("conflicts") or corpus.get("flagged_for_review") or []
    for item in explicit:
        if not isinstance(item, dict) or not item.get("pair"):
            raise ResolutionError("conflict entries require a pair")
        flags.append(
            _conflict(
                [str(item["pair"][0]), str(item["pair"][1])],
                str(item.get("status") or "kept_separate_review"),
                str(item.get("reason") or "explicit corpus conflict"),
                str(item.get("source_id") or source_id),
                str(item.get("passage") or "conflicts"),
            )
        )

    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for flag in flags:
        key = (flag["pair"][0], flag["pair"][1], flag["status"])
        unique[key] = flag
    return [unique[key] for key in sorted(unique)]


def resolve(corpus: dict[str, Any], extraction: dict[str, Any]) -> dict[str, Any]:
    merges = _confirmed_aliases(corpus, extraction)
    flags = _flag_conflicts(corpus, extraction)
    mapping = _alias_map(merges)

    blocked = {tuple(flag["pair"]) for flag in flags}
    for merge in merges:
        canonical = merge["canonical_id"]
        for alias in merge.get("aliases") or []:
            pair = tuple(sorted((canonical, str(alias))))
            if pair in blocked:
                raise ResolutionError(
                    f"refusing silent merge of conflicting pair {pair[0]} / {pair[1]}"
                )

    entities = []
    for entity in extraction["entities"]:
        rewritten = dict(entity)
        rewritten["id"] = mapping.get(entity["id"], entity["id"])
        entities.append(rewritten)

    facts = []
    for fact in extraction["facts"]:
        rewritten = dict(fact)
        rewritten["subject"] = mapping.get(fact["subject"], fact["subject"])
        rewritten["object"] = mapping.get(fact["object"], fact["object"])
        facts.append(rewritten)

    ids = {entity["id"] for entity in entities}
    for flag in flags:
        left, right = flag["pair"]
        if left == right:
            raise ResolutionError("conflict pair collapsed onto a single identifier")
        # Conflicting accounts/repos must remain distinct after resolution.
        if left in mapping and mapping[left] == mapping.get(right, right) and left != right:
            raise ResolutionError(f"silent merge detected for conflict pair {left} / {right}")

    return {
        "entities": entities,
        "facts": facts,
        "merged_aliases": merges,
        "flagged_for_review": flags,
        "alias_map": mapping,
        "source_id": extraction["source_id"],
        "entity_ids": sorted(ids),
    }
