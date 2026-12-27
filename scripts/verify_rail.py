import argparse
import os
import sys


def verify_settlement_rail(artifact_id: str, primary_id: str) -> bool:
    """Fail closed unless runtime rail identifiers are supplied out of band."""
    expected_artifact = os.environ.get("RAIL_ARTIFACT_ID", "").strip()
    expected_primary = os.environ.get("RAIL_PRIMARY_ID", "").strip()
    if not expected_artifact or not expected_primary:
        print("STATUS: FAIL_CLOSED. Runtime rail identifiers are not configured.")
        return False
    if artifact_id == expected_artifact and primary_id == expected_primary:
        print("STATUS: VERIFIED. Rail identifiers matched runtime configuration.")
        return True
    print("STATUS: REJECTED. Identifier mismatch in pipeline.")
    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--primary", required=True)
    args = parser.parse_args()
    sys.exit(0 if verify_settlement_rail(args.artifact, args.primary) else 1)
