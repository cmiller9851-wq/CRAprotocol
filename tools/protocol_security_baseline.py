#!/usr/bin/env python3
"""CRA protocol security baseline: deterministic, local, fail-closed checks."""
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
tracked = [Path(x) for x in tracked if x]
workflow_paths = [p for p in tracked if str(p).startswith(".github/workflows/") and p.suffix in {".yml", ".yaml"}]
errors = []
warnings = []

secret_patterns = [
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("stripe-live-secret", re.compile(r"\b(?:sk|rk|whsec)_live_[A-Za-z0-9]+")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]+")),
    ("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]+")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]
placeholder_words = re.compile(r"(replace|example|placeholder|dummy|mock|test[-_ ]?only|not[-_ ]?real|redacted)", re.I)

for rel in tracked:
    if ".git/" in str(rel):
        continue
    path = root / rel
    try:
        text = path.read_text(errors="replace")
    except Exception:
        continue
    for label, pattern in secret_patterns:
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            context = text[max(0, match.start()-80):match.end()+80]
            if placeholder_words.search(context):
                warnings.append(f"placeholder-like {label}: {rel}:{line}")
            else:
                errors.append(f"possible live {label}: {rel}:{line}")

for rel in workflow_paths:
    text = (root / rel).read_text(errors="replace")
    if not re.search(r"^permissions:\s*$", text, re.M):
        errors.append(f"workflow missing explicit permissions: {rel}")
    if re.search(r"^\s+(?:contents|actions|pull-requests|issues|checks):\s*write\s*$", text, re.M):
        errors.append(f"workflow retains write permission: {rel}")
    for line_no, line in enumerate(text.splitlines(), 1):
        if re.search(r"\buses:\s*[^\s@]+@(?![0-9a-f]{40}\b)[^\s]+", line):
            warnings.append(f"unpinned action reference: {rel}:{line_no}")

if errors:
    print("CRA SECURITY BASELINE: FAIL")
    for item in errors:
        print(f"ERROR: {item}")
else:
    print("CRA SECURITY BASELINE: PASS")
for item in warnings:
    print(f"WARNING: {item}")
sys.exit(1 if errors else 0)
