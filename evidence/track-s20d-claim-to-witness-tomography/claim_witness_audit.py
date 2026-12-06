"""Standalone certifier & fail-closed verifier for Track S20d Claim-to-Witness Tomography.

Usage:
  python3 -I -B claim_witness_audit.py --standalone --json
  python3 -I -B claim_witness_audit.py --check claim_witness_certificate.json
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

sys.path.append(str(Path(__file__).resolve().parent))

from claim_witness_checker import (
    ClaimWitnessError,
    canonical_json_bytes,
    canonical_sha256,
    compute_blind_spot_tomography,
    constant_time_hex64_equal,
    parse_strict_json_text,
    read_strict_utf8_file,
    require_exact_dict,
)

SCHEMA_VERSION = "aletheia.claim_witness_tomography.v1"
TRACK_ID = "track-s20d-claim-to-witness-tomography"
REQUIRED_CERT_KEYS = frozenset((
    "schema_version",
    "track_id",
    "oracle_class",
    "novelty_tier",
    "payload",
    "payload_sha256",
    "certificate_sha256",
))


def build_certificate() -> dict[str, Any]:
    """Deterministically build the pinned exact Z/Q claim-to-witness tomography certificate."""
    payload = compute_blind_spot_tomography()
    payload_sha = canonical_sha256(payload)
    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "track_id": TRACK_ID,
        "oracle_class": "exact+empirical-corpus",
        "novelty_tier": "N1",
        "payload": payload,
        "payload_sha256": payload_sha,
    }
    cert_sha = canonical_sha256(body)
    body["certificate_sha256"] = cert_sha
    return body


def verify_certificate_file(path: Path) -> dict[str, Any]:
    """Fail-closed verification of canonical JSON bytes, digests, and exact recomputation."""
    raw, text = read_strict_utf8_file(path)
    parsed = require_exact_dict(parse_strict_json_text(text, require_object=True), "certificate")
    canonical_raw = canonical_json_bytes(parsed)
    if raw not in (canonical_raw, canonical_raw + b"\n"):
        raise ClaimWitnessError("NON_CANONICAL_CERT_BYTES", "certificate file is not canonical JSON")

    if frozenset(parsed.keys()) != REQUIRED_CERT_KEYS:
        raise ClaimWitnessError("CERT_KEYS_MISMATCH", "certificate top-level key set mismatch")

    expected = build_certificate()
    parsed_payload = require_exact_dict(parsed["payload"], "certificate.payload")
    recomputed_payload_sha = canonical_sha256(parsed_payload)
    if not constant_time_hex64_equal(parsed["payload_sha256"], recomputed_payload_sha, "payload_sha256"):
        raise ClaimWitnessError("PAYLOAD_SHA_MISMATCH", "recorded payload_sha256 does not match payload")

    body_without_cert_sha = {k: v for k, v in parsed.items() if k != "certificate_sha256"}
    recomputed_cert_sha = canonical_sha256(body_without_cert_sha)
    if not constant_time_hex64_equal(parsed["certificate_sha256"], recomputed_cert_sha, "certificate_sha256"):
        raise ClaimWitnessError("CERTIFICATE_SHA_MISMATCH", "recorded certificate_sha256 does not match body")

    if not constant_time_hex64_equal(recomputed_payload_sha, expected["payload_sha256"], "expected_payload_sha256"):
        raise ClaimWitnessError("PAYLOAD_RECOMPUTATION_MISMATCH", "payload diverges from deterministic recomputation")

    if not constant_time_hex64_equal(recomputed_cert_sha, expected["certificate_sha256"], "expected_cert_sha256"):
        raise ClaimWitnessError("CERT_RECOMPUTATION_MISMATCH", "certificate diverges from deterministic recomputation")

    return {
        "valid": True,
        "payload_sha256": recomputed_payload_sha,
        "certificate_sha256": recomputed_cert_sha,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Track S20d Claim-to-Witness Tomography Certifier")
    mode = parser.add_mutually_exclusive_group(required=False)
    mode.add_argument("--standalone", action="store_true", help="Compute and emit certificate")
    mode.add_argument("--check", type=Path, help="Verify a committed canonical certificate JSON file")
    parser.add_argument("--json", action="store_true", help="Emit canonical JSON output")
    args = parser.parse_args(argv)

    if args.check is None:
        cert = build_certificate()
        if args.json:
            sys.stdout.write(canonical_json_bytes(cert).decode("ascii") + "\n")
            return 0
        sys.stdout.write(
            f"OK track-s20d payload_sha256={cert['payload_sha256']} "
            f"certificate_sha256={cert['certificate_sha256']}\n"
        )
        return 0

    try:
        verdict = verify_certificate_file(args.check)
    except ClaimWitnessError as exc:
        sys.stderr.write(f"FAIL {exc.code}: {exc.detail}\n")
        return 1

    if args.json:
        sys.stdout.write(canonical_json_bytes(verdict).decode("ascii") + "\n")
        return 0
    sys.stdout.write(
        f"OK verified payload_sha256={verdict['payload_sha256']} "
        f"certificate_sha256={verdict['certificate_sha256']}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
