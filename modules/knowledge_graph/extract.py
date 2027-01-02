"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

import re
from typing import Any

from .errors import CitationError

ACCOUNT_RE = re.compile(r"acct_[A-Za-z0-9]+")
HOST_RE = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.IGNORECASE)
BACKTICK_RE = re.compile(r"`([^`]+)`")
UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)


def _require_citation(record: dict[str, Any], *, kind: str) -> None:
    source_id = record.get("source_id")
    citation = record.get("passage") or record.get("citation") or record.get("field")
    if not source_id or not isinstance(source_id, str):
        raise CitationError(f"{kind} missing immutable source_id")
    if not citation or not isinstance(citation, str):
        raise CitationError(f"{kind} missing passage/field citation")


def _entity(
    eid: str,
    etype: str,
    label: str,
    source_id: str,
    citation: str,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    record = {
        "id": eid,
        "type": etype,
        "label": label,
        "source_id": source_id,
        "citation": citation,
        "meta": meta or {},
    }
    _require_citation({**record, "passage": citation}, kind=f"entity {eid}")
    return record


def _fact(
    subject: str,
    relation: str,
    obj: str,
    source_id: str,
    passage: str,
) -> dict[str, Any]:
    record = {
        "subject": subject,
        "relation": relation,
        "object": obj,
        "source_id": source_id,
        "passage": passage,
    }
    _require_citation(record, kind=f"fact {subject}-{relation}-{obj}")
    return record


def _owner_id(owner: str) -> str:
    handle = owner
    if "(" in owner and owner.endswith(")"):
        handle = owner[owner.rfind("(") + 1 : -1].strip() or owner
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", handle).strip("-")
    return f"owner:{slug or 'unknown'}"


def _repo_from_path(path: str) -> str | None:
    if not path or "/" not in path:
        return path or None
    return path.split("/", 1)[0]


def _discover_accounts(corpus: dict[str, Any]) -> dict[str, dict[str, Any]]:
    accounts: dict[str, dict[str, Any]] = {}

    def remember(account_id: str, role: str, citation: str) -> None:
        current = accounts.get(account_id)
        if current is None or current.get("role") == "discovered":
            accounts[account_id] = {"role": role, "citation": citation}

    schemas = corpus.get("schemas") or {}
    if isinstance(schemas, dict):
        for schema_name, schema in schemas.items():
            if not isinstance(schema, dict):
                continue
            own = schema.get("live_stripe_own_account")
            platform = schema.get("live_stripe_connect_platform")
            if isinstance(own, str) and ACCOUNT_RE.fullmatch(own):
                remember(own, "canonical_own", f"schemas.{schema_name}.live_stripe_own_account")
            if isinstance(platform, str) and ACCOUNT_RE.fullmatch(platform):
                remember(
                    platform,
                    "connect_platform",
                    f"schemas.{schema_name}.live_stripe_connect_platform",
                )

    findings = corpus.get("verified_audit_findings") or {}
    duplicated = findings.get("duplicated_utilities") if isinstance(findings, dict) else {}
    if isinstance(duplicated, dict):
        for key in duplicated:
            for account_id in ACCOUNT_RE.findall(str(key)):
                role = "legacy_isolated" if "legacy" in str(key).lower() else "discovered"
                remember(account_id, role, f"verified_audit_findings.duplicated_utilities.{key}")

    blob = str(corpus)
    for account_id in ACCOUNT_RE.findall(blob):
        remember(account_id, "discovered", "corpus.account_scan")
    return accounts


def extract_generic(corpus: dict[str, Any], source_id: str) -> dict[str, Any]:
    entities = []
    facts = []
    for index, raw in enumerate(corpus.get("entities") or []):
        record = dict(raw)
        record.setdefault("source_id", source_id)
        citation = record.get("citation") or record.get("passage") or record.get("field")
        if citation:
            record["citation"] = citation
        _require_citation({**record, "passage": record.get("citation")}, kind=f"entities[{index}]")
        entities.append(
            _entity(
                str(record["id"]),
                str(record.get("type") or "Entity"),
                str(record.get("label") or record["id"]),
                str(record["source_id"]),
                str(record["citation"]),
                dict(record.get("meta") or {}),
            )
        )
    for index, raw in enumerate(corpus.get("facts") or corpus.get("relations") or []):
        record = dict(raw)
        record.setdefault("source_id", source_id)
        _require_citation(record, kind=f"facts[{index}]")
        facts.append(
            _fact(
                str(record["subject"]),
                str(record["relation"]),
                str(record["object"]),
                str(record["source_id"]),
                str(record["passage"]),
            )
        )
    if not entities:
        raise CitationError("extract produced an empty entity partition")
    return {
        "entities": entities,
        "facts": facts,
        "discovered_accounts": _discover_accounts(corpus),
        "source_id": source_id,
    }


def extract_master_index(corpus: dict[str, Any], source_id: str) -> dict[str, Any]:
    entities: list[dict[str, Any]] = []
    facts: list[dict[str, Any]] = []
    seen_entities: set[str] = set()

    def add_entity(record: dict[str, Any]) -> None:
        if record["id"] not in seen_entities:
            seen_entities.add(record["id"])
            entities.append(record)

    owner = corpus.get("owner")
    owner_eid = None
    if isinstance(owner, str) and owner.strip():
        owner_eid = _owner_id(owner)
        add_entity(_entity(owner_eid, "Person", owner, source_id, "owner"))

    organization = corpus.get("organization")
    org_eid = None
    if isinstance(organization, str) and organization.strip():
        org_eid = "org:" + re.sub(r"[^A-Za-z0-9._-]+", "-", organization).strip("-")
        add_entity(_entity(org_eid, "Organization", organization, source_id, "organization"))
        if owner_eid:
            facts.append(
                _fact(owner_eid, "operates_organization", org_eid, source_id, "organization")
            )

    repositories = corpus.get("repositories") or []
    repo_ids: dict[str, str] = {}
    for index, repo in enumerate(repositories):
        if not isinstance(repo, dict) or not repo.get("name"):
            raise CitationError(f"repositories[{index}] is missing a name")
        name = str(repo["name"])
        rid = f"repo:{name}"
        repo_ids[name] = rid
        citation = f"repositories[{index}]"
        add_entity(
            _entity(
                rid,
                "Repo",
                name,
                source_id,
                citation,
                {
                    "visibility": repo.get("visibility"),
                    "tier": repo.get("tier"),
                    "open_pr_count": repo.get("open_pr_count"),
                    "latest_ci_status": repo.get("latest_ci_status"),
                    "language": repo.get("language"),
                    "stack": repo.get("detected_stack") or [],
                    "full_name": repo.get("full_name"),
                    "default_branch": repo.get("default_branch"),
                    "corpus_artifact_or_spec": repo.get("corpus_artifact_or_spec"),
                    "next_scaling_action": repo.get("next_scaling_action"),
                },
            )
        )
        if owner_eid:
            facts.append(
                _fact(
                    owner_eid,
                    "owns_repo",
                    rid,
                    source_id,
                    f"{citation}.full_name={repo.get('full_name')} "
                    f"visibility={repo.get('visibility')} "
                    f"branch={repo.get('default_branch')} "
                    f"ci={repo.get('latest_ci_status')} "
                    f"open_prs={repo.get('open_pr_count')}",
                )
            )
        if org_eid:
            facts.append(_fact(org_eid, "catalogs_repo", rid, source_id, citation))

    endpoints = corpus.get("live_endpoints") or {}
    serving_repo = repo_ids.get("quickprompt-solutions")
    if isinstance(endpoints, dict):
        for key in sorted(endpoints):
            value = endpoints[key]
            url = value.get("url", str(value)) if isinstance(value, dict) else str(value)
            eid = f"endpoint:{key}"
            citation = f"live_endpoints.{key}"
            add_entity(
                _entity(
                    eid,
                    "Endpoint",
                    f"{key} ({url})",
                    source_id,
                    citation,
                    value if isinstance(value, dict) else {"url": url},
                )
            )
            if serving_repo:
                facts.append(
                    _fact(serving_repo, "serves_endpoint", eid, source_id, f"{citation} -> {url}")
                )
    elif isinstance(endpoints, list):
        for index, endpoint in enumerate(endpoints):
            if not isinstance(endpoint, dict):
                continue
            name = endpoint.get("name") or endpoint.get("worker") or endpoint.get("url")
            eid = f"endpoint:{name}"
            citation = f"live_endpoints[{index}]"
            add_entity(_entity(eid, "Endpoint", str(name), source_id, citation, endpoint))
            if serving_repo:
                facts.append(
                    _fact(serving_repo, "serves_endpoint", eid, source_id, citation)
                )

    artifacts = corpus.get("corpus_artifacts") or {}
    if isinstance(artifacts, dict):
        for key in sorted(artifacts):
            value = artifacts[key]
            aid = f"artifact:{key}"
            citation = f"corpus_artifacts.{key}"
            add_entity(
                _entity(
                    aid,
                    "CorpusArtifact",
                    key,
                    source_id,
                    citation,
                    value if isinstance(value, dict) else {"value": value},
                )
            )
    elif isinstance(artifacts, list):
        for index, artifact in enumerate(artifacts):
            if not isinstance(artifact, dict):
                continue
            name = artifact.get("name") or artifact.get("id") or artifact.get("path")
            aid = f"artifact:{name}"
            citation = f"corpus_artifacts[{index}]"
            add_entity(_entity(aid, "CorpusArtifact", str(name), source_id, citation, artifact))

    accounts = _discover_accounts(corpus)
    for account_id, info in sorted(accounts.items()):
        add_entity(
            _entity(
                f"stripe:{account_id}",
                "StripeAccount",
                f"{account_id} ({info['role']})",
                source_id,
                info["citation"],
                {"role": info["role"], "account_id": account_id},
            )
        )

    schemas = corpus.get("schemas") or {}
    if isinstance(schemas, dict):
        for schema_name, schema in schemas.items():
            if not isinstance(schema, dict):
                continue
            rails = schema.get("rails") or []
            if isinstance(rails, list):
                for rail in rails:
                    rail_id = f"rail:{rail}"
                    citation = f"schemas.{schema_name}.rails"
                    add_entity(
                        _entity(
                            rail_id,
                            "PaymentRail",
                            str(rail),
                            source_id,
                            citation,
                            {
                                "asset": schema.get("x402_asset"),
                                "pay_to": schema.get("x402_pay_to"),
                            },
                        )
                    )
            ddl_path = schema.get("ddl_path")
            corpus_text = str(corpus)
            if "qp-atlas" in corpus_text:
                add_entity(
                    _entity(
                        "db:qp-atlas",
                        "Database",
                        "qp-atlas",
                        source_id,
                        "corpus.qp-atlas",
                        {"ddl_path": ddl_path, "ddl_sha256": schema.get("ddl_sha256")},
                    )
                )
            for uuid in UUID_RE.findall(corpus_text):
                add_entity(
                    _entity(
                        f"db:{uuid}",
                        "Database",
                        uuid,
                        source_id,
                        "corpus.uuid_scan",
                        {"uuid": uuid},
                    )
                )

    findings = corpus.get("verified_audit_findings") or {}
    duplicated = findings.get("duplicated_utilities") if isinstance(findings, dict) else {}
    canonical_own = next(
        (account_id for account_id, info in accounts.items() if info["role"] == "canonical_own"),
        None,
    )

    if isinstance(duplicated, dict):
        for key, paths in duplicated.items():
            if not isinstance(paths, list):
                continue
            citation_prefix = f"verified_audit_findings.duplicated_utilities.{key}"
            account_ids = ACCOUNT_RE.findall(str(key))
            if "legacy" in str(key).lower() and account_ids:
                target = f"stripe:{account_ids[0]}"
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_ids:
                        facts.append(
                            _fact(
                                repo_ids[repo_name],
                                "pins_legacy_stripe_account",
                                target,
                                source_id,
                                f"{citation_prefix}:{path}",
                            )
                        )
            if "webhook" in str(key).lower() and canonical_own:
                target = f"stripe:{canonical_own}"
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_ids:
                        facts.append(
                            _fact(
                                repo_ids[repo_name],
                                "implements_stripe_webhook",
                                target,
                                source_id,
                                f"{citation_prefix}:{path}",
                            )
                        )
            if "manus" in str(key).lower():
                host = ("manus" + ".space") if ("manus" + ".space") in str(corpus) else str(key)
                host_id = f"ext:{host}"
                add_entity(
                    _entity(host_id, "ExternalDependency", host, source_id, citation_prefix)
                )
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_ids:
                        facts.append(
                            _fact(
                                repo_ids[repo_name],
                                "references_external_host",
                                host_id,
                                source_id,
                                f"{citation_prefix}:{path}",
                            )
                        )
            if "cdp" in str(key).lower():
                hosts = sorted({host.lower() for host in HOST_RE.findall(str(corpus)) if "cdp" in host.lower() or "coinbase" in host.lower()})
                host = hosts[0] if hosts else str(key)
                host_id = f"ext:{host}"
                add_entity(
                    _entity(host_id, "ExternalDependency", host, source_id, citation_prefix)
                )
                for path in paths:
                    repo_name = _repo_from_path(str(path))
                    if repo_name in repo_ids:
                        facts.append(
                            _fact(
                                repo_ids[repo_name],
                                "calls_external_api",
                                host_id,
                                source_id,
                                f"{citation_prefix}:{path}",
                            )
                        )

    for index, repo in enumerate(repositories):
        if not isinstance(repo, dict) or not repo.get("name"):
            continue
        rid = repo_ids[str(repo["name"])]
        text_fields = {
            f"repositories[{index}].corpus_artifact_or_spec": str(repo.get("corpus_artifact_or_spec") or ""),
            f"repositories[{index}].next_scaling_action": str(repo.get("next_scaling_action") or ""),
        }
        for citation, text in text_fields.items():
            for account_id in ACCOUNT_RE.findall(text):
                role = accounts.get(account_id, {}).get("role", "discovered")
                relation = (
                    "targets_canonical_stripe_account"
                    if role == "canonical_own"
                    else "references_stripe_account"
                )
                facts.append(
                    _fact(rid, relation, f"stripe:{account_id}", source_id, f"{citation}:{text}")
                )
            if "qp-atlas" in text and "db:qp-atlas" in seen_entities:
                facts.append(_fact(rid, "writes_to_database", "db:qp-atlas", source_id, citation))
            for host in HOST_RE.findall(text):
                host_l = host.lower()
                if host_l.endswith("manus" + ".space") or host_l == "manus" + ".space":
                    host_id = "ext:" + "manus" + ".space"
                    add_entity(
                        _entity(host_id, "ExternalDependency", "manus" + ".space", source_id, citation)
                    )
                    facts.append(
                        _fact(rid, "references_external_host", host_id, source_id, f"{citation}:{text}")
                    )
                if "coinbase.com" in host_l or host_l.startswith("api.cdp."):
                    host_id = f"ext:{host_l}"
                    add_entity(
                        _entity(host_id, "ExternalDependency", host_l, source_id, citation)
                    )
                    facts.append(
                        _fact(rid, "calls_external_api", host_id, source_id, f"{citation}:{text}")
                    )

    if serving_repo and "db:qp-atlas" in seen_entities:
        facts.append(
            _fact(
                serving_repo,
                "writes_to_database",
                "db:qp-atlas",
                source_id,
                "repositories.quickprompt-solutions.corpus_artifact_or_spec",
            )
        )
    if serving_repo and "rail:x402_base_usdc" in {e["id"] for e in entities}:
        facts.append(
            _fact(
                serving_repo,
                "settles_rail",
                "rail:x402_base_usdc",
                source_id,
                "schemas.qp_atlas_d1_unified_ledger.rails",
            )
        )
    if "repo:settlement-reconciliation-monitor" in repo_ids.values() and serving_repo:
        facts.append(
            _fact(
                serving_repo,
                "reconciles_with",
                "repo:settlement-reconciliation-monitor",
                source_id,
                "repositories.settlement-reconciliation-monitor",
            )
        )

    gated = findings.get("gated_financial_and_secret_items") if isinstance(findings, dict) else None
    if isinstance(gated, list):
        for index, item in enumerate(gated):
            gid = f"gate:{index}"
            citation = f"verified_audit_findings.gated_financial_and_secret_items[{index}]"
            add_entity(_entity(gid, "GovernanceGate", str(item), source_id, citation, {"item": item}))
            if owner_eid:
                facts.append(_fact(owner_eid, "requires_human_gate", gid, source_id, citation))

    if not entities:
        raise CitationError("extract produced an empty entity partition")
    return {
        "entities": entities,
        "facts": facts,
        "discovered_accounts": accounts,
        "source_id": source_id,
        "owner_id": owner_eid,
        "repo_ids": repo_ids,
    }


def extract(corpus: dict[str, Any], source_id: str) -> dict[str, Any]:
    if not isinstance(corpus, dict):
        raise CitationError("corpus must be a JSON object")
    if corpus.get("entities") and (corpus.get("facts") or corpus.get("relations")):
        return extract_generic(corpus, source_id)
    if corpus.get("repositories"):
        return extract_master_index(corpus, source_id)
    raise CitationError("corpus is neither a MASTER_INDEX document nor a typed entity/fact set")
