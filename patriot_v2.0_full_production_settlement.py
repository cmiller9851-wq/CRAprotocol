"""Read-only AO observation. No transfer, ledger write or self-attestation."""
import base64
import json
import os
import re
import sys
from urllib.request import HTTPRedirectHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def valid_id(pid):
    if not isinstance(pid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", pid):
        return False
    if re.search("mock|placeholder|dummy|example|test|fake|truncated", pid, re.I):
        return False
    raw = base64.urlsafe_b64decode(pid + "=")
    return len(set(raw)) > 8 and base64.urlsafe_b64encode(raw).decode() == pid + "="


def observe(pid):
    url = "https://cu.ao-testnet.xyz/state/" + pid
    with build_opener(NoRedirect()).open(url, timeout=10) as response:
        if response.geturl() != url:
            raise ValueError("unexpected URL")
        return response.status, json.loads(response.read(1048577))


def evaluate(pid, read=observe):
    if not valid_id(pid):
        return "FAIL"
    try:
        code, state = read(pid)
        if type(code) is not int or not 200 <= code < 300:
            return "FAIL"
        if not isinstance(state, dict) or state.get("process_id") != pid:
            return "FAIL"
        if state.get("status") != "OK" or state.get("error"):
            return "FAIL"
    except Exception:
        return "FAIL"
    # No trusted independent finality provider is bound. Even a successful
    # read is only an observation. Never promote caller-supplied attestations.
    return "BLOCKED_EXTERNAL_FINALITY"


if __name__ == "__main__":
    print(json.dumps({"status": evaluate(os.getenv("AO_PROCESS_ID"))}))
    sys.exit(1)
