#!/usr/bin/env python3
"""
R1-R5 unit test suite for `aletheia.upstream_reciprocity` (CS-32 / SOP-23):
Mandatory Reciprocal Upstream Contribution (Upstream Reciprocity Gap).

Zero external dependencies, zero bare asserts, 100% parity across:
  python3 -I -B tests/test_cs32_upstream_reciprocity_r5.py
  python3 -I -O -B tests/test_cs32_upstream_reciprocity_r5.py
  python3 -I -B -W error tests/test_cs32_upstream_reciprocity_r5.py
"""
from __future__ import annotations

import copy
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import upstream_reciprocity as ur  # noqa: E402

# Leak probes are assembled at runtime so this file itself carries no literal
# host path, internal identifier, or credential-shaped string.
_HOST_PATH_PROBE = "see /" + "home" + "/someone/repo/file.py"
_INTERNAL_ID_PROBE = "found during " + "Tr" + "ack S" + "12"
_EXP_ID_PROBE = "per " + "EX" + "P-Q" + "7"
_SECRET_PROBE = "token " + "gh" + "p_" + ("A1" * 15)


def _contribution(ctype: str = "pull_request") -> dict:
    return {
        "type": ctype,
        "target_repo": "Example-Org/origin-repo",
        "url": "https://example.invalid/Example-Org/origin-repo/pull/1",
        "follows_contributing": True,
        "license_compatible": True,
        "law4_attribution": True,
        "oracle_class": "exact",
        "scope_limits": ["uncompiled_source", "Draft PR"],
        "title": "Fix off-by-one in boundary lemma premise",
        "body": "Counterexample n=3 and the repaired premise, checked with exact Fraction arithmetic.",
    }


def _valid_record() -> dict:
    return {
        "origin_repo": "Example-Org/origin-repo",
        "is_private": False,
        "findings": [
            {"id": "f1", "kind": "bug_catch", "verification": "PASS", "contribution": _contribution()},
            {"id": "f2", "kind": "strengthened_proof", "verification": "PASS", "contribution": _contribution("issue")},
            {"id": "f3", "kind": "vacuity_catch", "verification": "PENDING"},
            {
                "id": "f4",
                "kind": "stub_catch",
                "verification": "PASS",
                "waiver": {"code": "ALREADY_FIXED_UPSTREAM", "evidence_url": "https://example.invalid/commit/abc"},
            },
        ],
    }


class TestCS32UpstreamReciprocity(unittest.TestCase):
    def _assert_err(self, code: str, record: object, **kwargs) -> None:
        with self.assertRaises(ur.UpstreamReciprocityError) as ctx:
            ur.evaluate_upstream_reciprocity(record, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_01_full_reciprocity_passes_with_exact_ratio(self) -> None:
        res = ur.evaluate_upstream_reciprocity(_valid_record())
        self.assertTrue(res["passed"])
        self.assertTrue(res["applicable"])
        self.assertEqual(res["status"], "RECIPROCATED")
        self.assertEqual((res["owed"], res["contributed"], res["waived"], res["pending_verification"]), (2, 2, 1, 1))
        self.assertEqual(res["contributed_by_type"], {"issue": 1, "pull_request": 1})
        self.assertEqual(res["reciprocity_q"], "1/1")
        self.assertEqual(res["gaps"], [])

        empty = _valid_record()
        empty["findings"] = []
        self.assertEqual(ur.evaluate_upstream_reciprocity(empty)["reciprocity_q"], "1/1")

    def test_02_reciprocity_gap_and_threshold_boundary(self) -> None:
        rec = _valid_record()
        del rec["findings"][1]["contribution"]
        self._assert_err("UPSTREAM_RECIPROCITY_GAP", rec)
        # Exact boundary: 1/2 meets a 1/2 threshold, misses 1/2 + epsilon.
        res = ur.evaluate_upstream_reciprocity(rec, min_reciprocity_q=Fraction(1, 2))
        self.assertEqual((res["reciprocity_q"], res["status"], res["gaps"]), ("1/2", "PARTIAL_ABOVE_THRESHOLD", ["f2"]))
        self._assert_err("UPSTREAM_RECIPROCITY_GAP", rec, min_reciprocity_q=Fraction(51, 100))
        self.assertEqual(ur.evaluate_upstream_reciprocity(rec, min_reciprocity_q=0)["contributed"], 1)
        self._assert_err("INVALID_FRACTION", rec, min_reciprocity_q=0.5)
        self._assert_err("OUT_OF_RANGE_FRACTION", rec, min_reciprocity_q=Fraction(3, 2))
        self._assert_err("OUT_OF_RANGE_FRACTION", rec, min_reciprocity_q=-1)

    def test_03_privacy_and_verification_preconditions(self) -> None:
        rec = _valid_record()
        del rec["is_private"]
        self._assert_err("MISSING_PRIVACY_CHECK", rec)
        rec["is_private"] = 0
        self._assert_err("INVALID_BOOL", rec)

        private = _valid_record()
        private["is_private"] = True
        self._assert_err("PRIVATE_ORIGIN_CONTRIBUTION", private)
        for f in private["findings"]:
            f.pop("contribution", None)
        res = ur.evaluate_upstream_reciprocity(private)
        self.assertEqual((res["applicable"], res["status"], res["owed"]), (False, "NOT_APPLICABLE_PRIVATE_ORIGIN", 0))

        unverified = _valid_record()
        unverified["findings"][0]["verification"] = "FAIL"
        self._assert_err("UNVERIFIED_CONTRIBUTION", unverified)
        unverified["findings"][0]["verification"] = "pass"
        self._assert_err("UNVERIFIED_CONTRIBUTION", unverified)

    def test_04_contribution_target_law4_and_upstream_norms(self) -> None:
        cases = [
            ("target_repo", "Someone-Else/fork", "WRONG_UPSTREAM_TARGET"),
            ("url", "http://example.invalid/pr/1", "INVALID_CONTRIBUTION_URL"),
            ("type", "email", "INVALID_CONTRIBUTION_TYPE"),
            ("follows_contributing", False, "CONTRIBUTING_MISMATCH"),
            ("license_compatible", False, "LICENSE_INCOMPATIBLE"),
            ("law4_attribution", False, "MISSING_LAW4_ATTRIBUTION"),
            ("law4_attribution", 1, "INVALID_BOOL"),
            ("oracle_class", "vibes", "MISSING_LAW4_SCOPE"),
            ("scope_limits", [], "MISSING_LAW4_SCOPE"),
            ("scope_limits", [""], "INVALID_STR"),
            ("title", " ", "INVALID_STR"),
        ]
        for key, val, code in cases:
            rec = _valid_record()
            rec["findings"][0]["contribution"][key] = val
            with self.subTest(key=key, val=val):
                self._assert_err(code, rec)
        for key, code in (("license_compatible", "LICENSE_INCOMPATIBLE"), ("follows_contributing", "CONTRIBUTING_MISMATCH")):
            rec = _valid_record()
            del rec["findings"][0]["contribution"][key]
            with self.subTest(missing=key):
                self._assert_err(code, rec)
        # Case-insensitive slug match is the same upstream repository.
        rec = _valid_record()
        rec["findings"][0]["contribution"]["target_repo"] = "example-org/ORIGIN-repo"
        self.assertTrue(ur.evaluate_upstream_reciprocity(rec)["passed"])

    def test_05_outbound_hygiene_leaks_fail_closed(self) -> None:
        self.assertEqual(ur.scan_outbound_hygiene("clean upstream text, see docs/README.md"), [])
        self.assertEqual(ur.scan_outbound_hygiene(_HOST_PATH_PROBE), ["HOST_PATH_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene(_INTERNAL_ID_PROBE), ["INTERNAL_ID_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene(_EXP_ID_PROBE), ["INTERNAL_ID_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene(_SECRET_PROBE), ["SECRET_LEAK"])
        self.assertEqual(
            ur.scan_outbound_hygiene(_HOST_PATH_PROBE + " " + _SECRET_PROBE),
            ["HOST_PATH_LEAK", "SECRET_LEAK"],
        )
        with self.assertRaises(ur.UpstreamReciprocityError):
            ur.scan_outbound_hygiene(None)
        for field, probe, code in (
            ("body", _HOST_PATH_PROBE, "HOST_PATH_LEAK"),
            ("title", _INTERNAL_ID_PROBE, "INTERNAL_ID_LEAK"),
            ("body", _SECRET_PROBE, "SECRET_LEAK"),
        ):
            rec = _valid_record()
            rec["findings"][1]["contribution"][field] += " " + probe
            with self.subTest(field=field, code=code):
                self._assert_err(code, rec)
        rec = _valid_record()
        rec["findings"][0]["contribution"]["scope_limits"].append(_EXP_ID_PROBE)
        self._assert_err("INTERNAL_ID_LEAK", rec)

    def test_06_structural_rejections_and_waivers(self) -> None:
        self._assert_err("INVALID_RECORD_TYPE", [])
        base = _valid_record()
        for mutate, code in (
            (lambda r: r.update(origin_repo="not a slug"), "INVALID_ORIGIN_REPO"),
            (lambda r: r.update(findings={}), "MISSING_FINDINGS"),
            (lambda r: r["findings"].append(copy.deepcopy(r["findings"][0])), "DUPLICATE_FINDING"),
            (lambda r: r["findings"][0].update(kind="opinion"), "INVALID_FINDING_KIND"),
            (lambda r: r["findings"].append("x"), "INVALID_FINDING"),
            (lambda r: r["findings"][0].update(waiver={"code": "UPSTREAM_ARCHIVED"}), "CONTRIBUTION_WAIVER_CONFLICT"),
            (lambda r: r["findings"][3]["waiver"].update(code="TOO_BUSY"), "INVALID_WAIVER_CODE"),
            (lambda r: r["findings"][3]["waiver"].update(evidence_url="ftp://x"), "INVALID_WAIVER_EVIDENCE"),
            (lambda r: r["findings"][3].update(waiver="archived"), "INVALID_WAIVER"),
            (lambda r: r["findings"][0].update(contribution=[]), "INVALID_CONTRIBUTION"),
        ):
            rec = copy.deepcopy(base)
            mutate(rec)
            with self.subTest(code=code):
                self._assert_err(code, rec)

    def test_07_strict_file_loader(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            good = Path(td) / "rec.json"
            good.write_bytes(json.dumps(_valid_record()).encode("utf-8"))
            self.assertEqual(ur.evaluate_upstream_reciprocity_file(good)["reciprocity_q"], "1/1")
            crlf = Path(td) / "crlf.json"
            crlf.write_bytes(json.dumps(_valid_record(), indent=1).replace("\n", "\r\n").encode("utf-8"))
            with self.assertRaises(ur.UpstreamReciprocityError):
                ur.evaluate_upstream_reciprocity_file(crlf)
            dup = Path(td) / "dup.json"
            dup.write_bytes(b'{"origin_repo": "a/b", "origin_repo": "a/c"}')
            with self.assertRaises(ur.UpstreamReciprocityError) as ctx:
                ur.evaluate_upstream_reciprocity_file(dup)
            self.assertEqual(ctx.exception.code, "JSON_DUPLICATE_KEY")
            with self.assertRaises(ur.UpstreamReciprocityError):
                ur.evaluate_upstream_reciprocity_file(Path(td))


if __name__ == "__main__":
    unittest.main()
