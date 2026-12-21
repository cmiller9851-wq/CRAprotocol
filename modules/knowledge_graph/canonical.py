"""
SPDX-License-Identifier: SAEL-1.0
Copyright (c) 2026 Cory Michael Miller / QuickPrompt Solutions™
Author: Cory Michael Miller, Sovereign Architect
License: Sovereign Authorship Enforced License (SAEL v1.0)
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from cra_reference.kernel import canonicalize as cra_canonicalize
from cra_reference.kernel import sha256_hex as cra_sha256_hex

HEX64 = 64
PLACEHOLDER_DIGESTS = frozenset(
    {
        "",
        "0" * HEX64,
        "f" * HEX64,
        "deadbeef",
    }
)


def canonicalize(value: Any) -> bytes:
    """Deterministic JSON bytes using the CRA reference canonicalizer."""
    return cra_canonicalize(value)


def sha256_hex(*parts: bytes) -> str:
    return cra_sha256_hex(*parts)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def source_id_for(name: str, payload: bytes) -> str:
    """Bind a corpus name to the full SHA-256 of its bytes."""
    if not name:
        raise ValueError("source name is required")
    return f"{name}@{sha256_bytes(payload)}"


def is_full_digest(value: str) -> bool:
    if not isinstance(value, str) or len(value) != HEX64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return value.lower() == value and value not in PLACEHOLDER_DIGESTS


def canonical_dumps(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
        allow_nan=False,
    ) + "\n"
