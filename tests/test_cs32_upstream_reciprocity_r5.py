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
        "url": "https://github.com/Example-Org/origin-repo/" + ("pull" if ctype == "pull_request" else "issues") + "/1",
        "follows_contributing": True,
        "license_compatible": True,
        "law4_attribution": True,
        "oracle_class": "exact",
        "scope_limits": ["uncompiled_source", "Draft PR"],
        "title": "Fix off-by-one in boundary lemma premise",
        "body": "Counterexample n=3 and the repaired premise, checked with exact Fraction arithmetic.",
    }


def _waiver() -> dict:
    return {
        "code": "ALREADY_FIXED_UPSTREAM",
        "evidence_url": "https://github.com/Example-Org/origin-repo/commit/abc123",
        "reason": "The upstream maintainers fixed the premise in a later commit.",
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
                "waiver": _waiver(),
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
            ("url", "http://github.com/Example-Org/origin-repo/pull/1", "INVALID_CONTRIBUTION_URL"),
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
            (lambda r: r["findings"][0].update(waiver=_waiver()), "CONTRIBUTION_WAIVER_CONFLICT"),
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

    def test_08_internal_id_case_separator_and_hidden_unicode_variants(self) -> None:
        zw = "\u200b"
        variants = [
            "tr" + "ack_s" + "1",
            "TRACK-S" + "3",
            "Tr" + zw + "ack S" + "4",
            "e" + "xp-q" + "1",
            "Ex" + "p_Q" + "1",
            "k" + "g_" + "1",
            "K" + "G-" + "22",
            "au" + "dit " + "99",
            "AUD" + "IT-" + "7",
            "board #" + "45" + "12",
            "\uff34\uff52\uff41\uff43\uff4b S" + "5",  # full-width, NFKC-folded
        ]
        for v in variants:
            with self.subTest(v=v):
                self.assertIn("INTERNAL_ID_LEAK", ur.scan_outbound_hygiene("see " + v + " here"))
        self.assertEqual(ur.scan_outbound_hygiene("Tr" + zw + "ack"), ["HIDDEN_UNICODE_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene("bidi \u202e x"), ["HIDDEN_UNICODE_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene("ctl \x07 x"), ["HIDDEN_UNICODE_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene("tab\tnew\nline\r"), [])
        for clean in ("soundtrack s", "expected 3 values", "issue #4", "issue #451", "issue #45123", "a&#4512;"):
            with self.subTest(clean=clean):
                self.assertEqual(ur.scan_outbound_hygiene(clean), [])

    def test_09_methodology_ids_blocked_for_third_party_payloads(self) -> None:
        for v in ("C" + "S-32", "s" + "op_23", "S" + "OP " + "1", "c" + "s32"):
            with self.subTest(v=v):
                self.assertEqual(ur.scan_outbound_hygiene("per " + v), ["METHODOLOGY_ID_LEAK"])
                self.assertEqual(ur.scan_outbound_hygiene("per " + v, allow_framework_ids=True), [])
        with self.assertRaises(ur.UpstreamReciprocityError) as ctx:
            ur.scan_outbound_hygiene("x", allow_framework_ids=1)
        self.assertEqual(ctx.exception.code, "INVALID_BOOL")
        self.assertEqual(ur.scan_outbound_hygiene("docs 32 and pcs-1"), [])
        rec = _valid_record()
        rec["findings"][0]["contribution"]["body"] += " per S" + "OP-23"
        self._assert_err("METHODOLOGY_ID_LEAK", rec)

    def test_10_secret_and_host_path_classes(self) -> None:
        secrets = [
            "gh" + "o_" + "B2" * 12,
            "github" + "_pat_" + "C3" * 12,
            "AK" + "IA" + "ABCDEFGHIJKLMNOP",
            "s" + "k-" + "proj" + "Z9" * 12,
            "h" + "f_" + "Q1" * 12,
            "AI" + "za" + "x" * 35,
            "xo" + "xb-" + "1234567890ab",
            "ey" + "Jabcdefghij.ey" + "Jabcdefghij.sig",
            "-----BEGIN RSA PRIV" + "ATE KEY-----",
            "Authorization: Bea" + "rer " + "abcdefghijklmnop1234",
            "api" + "_key = " + "abcd1234efgh",
            "pass" + "word: " + "hunter2hunter2",
        ]
        for v in secrets:
            with self.subTest(v=v):
                self.assertEqual(ur.scan_outbound_hygiene(v), ["SECRET_LEAK"])
        paths = [
            "/" + "Users/someone/x",
            "/" + "root/x",
            "C:" + "\\Users\\someone",
            "c:/" + "users/someone",
            "\\\\" + "fileserver\\share",
            "~" + "/notes.md",
            "fi" + "le:///etc/x",
            "/" + "var/folders/ab/x",
            "/" + "mnt/c/" + "Us" + "ers/someone",
        ]
        for v in paths:
            with self.subTest(v=v):
                self.assertEqual(ur.scan_outbound_hygiene("at " + v), ["HOST_PATH_LEAK"])
        for clean in ("https://github.com/" + "us" + "ers/x", "a-/" + "ho" + "me/x", "x.~/y", "token: short", "bearer token"):
            with self.subTest(clean=clean):
                self.assertEqual(ur.scan_outbound_hygiene(clean), [])

    def test_11_waiver_validated_on_private_and_non_pass_findings(self) -> None:
        bad_waivers = [
            ("archived", "INVALID_WAIVER"),
            ({"code": "TOO_BUSY", "evidence_url": _waiver()["evidence_url"], "reason": "r"}, "INVALID_WAIVER_CODE"),
            ({"code": "UPSTREAM_ARCHIVED", "evidence_url": "ftp://x", "reason": "r"}, "INVALID_WAIVER_EVIDENCE"),
            ({"code": "UPSTREAM_ARCHIVED", "evidence_url": _waiver()["evidence_url"]}, "INVALID_STR"),
            (dict(_waiver(), extra=1), "UNKNOWN_FIELD"),
            (dict(_waiver(), reason="see " + "/" + "home/someone"), "HOST_PATH_LEAK"),
        ]
        for private, verdict in ((True, "PASS"), (False, "PENDING"), (False, "PASS")):
            for waiver, code in bad_waivers:
                rec = _valid_record()
                rec["is_private"] = private
                for f in rec["findings"]:
                    f.pop("contribution", None)
                rec["findings"][3]["verification"] = verdict
                rec["findings"][3]["waiver"] = copy.deepcopy(waiver)
                with self.subTest(private=private, verdict=verdict, code=code):
                    self._assert_err(code, rec)
        rec = _valid_record()
        rec["findings"][2]["waiver"] = _waiver()
        res = ur.evaluate_upstream_reciprocity(rec)
        self.assertEqual((res["pending_verification"], res["waived"]), (1, 1))

    def test_12_urls_bound_to_origin_repository(self) -> None:
        base = "https://github.com/Example-Org/origin-repo"
        bad_contrib = [
            ("https://github.com/Someone-Else/origin-repo/pull/1", "CONTRIBUTION_URL_REPO_MISMATCH"),
            ("https://github.com/Example-Org/fork-repo/pull/1", "CONTRIBUTION_URL_REPO_MISMATCH"),
            (base + "/issues/1", "CONTRIBUTION_URL_TYPE_MISMATCH"),
            ("https://gitlab.com/Example-Org/origin-repo/pull/1", "INVALID_CONTRIBUTION_URL"),
            ("https://github.com.evil.example/Example-Org/origin-repo/pull/1", "INVALID_CONTRIBUTION_URL"),
            ("https://user@github.com/Example-Org/origin-repo/pull/1", "INVALID_CONTRIBUTION_URL"),
            (base + "/pull/1/../../../x/y/pull/1", "INVALID_CONTRIBUTION_URL"),
            (base + "/pull/0", "INVALID_CONTRIBUTION_URL"),
            (base + "/pull/1?x=1", "INVALID_CONTRIBUTION_URL"),
            (base + "/pull/%31", "INVALID_CONTRIBUTION_URL"),
            (base + "/pull/1\n", "INVALID_CONTRIBUTION_URL"),
            (base + "/pull/1#" + "45" + "12", "INTERNAL_ID_LEAK"),
        ]
        for url, code in bad_contrib:
            rec = _valid_record()
            rec["findings"][0]["contribution"]["url"] = url
            with self.subTest(url=url):
                self._assert_err(code, rec)
        rec = _valid_record()
        rec["findings"][0]["contribution"]["url"] = "https://github.com/example-org/ORIGIN-REPO/pull/7#discussion"
        self.assertTrue(ur.evaluate_upstream_reciprocity(rec)["passed"])
        bad_waiver = [
            ("https://github.com/Someone-Else/origin-repo/commit/abc", "WAIVER_EVIDENCE_REPO_MISMATCH"),
            ("https://github.com/Example-Org/other/issues/2", "WAIVER_EVIDENCE_REPO_MISMATCH"),
            (base + "/../../Someone-Else/x", "INVALID_WAIVER_EVIDENCE"),
            ("https://example.invalid/Example-Org/origin-repo", "INVALID_WAIVER_EVIDENCE"),
            ("http://github.com/Example-Org/origin-repo", "INVALID_WAIVER_EVIDENCE"),
        ]
        for url, code in bad_waiver:
            rec = _valid_record()
            rec["findings"][3]["waiver"]["evidence_url"] = url
            with self.subTest(waiver_url=url):
                self._assert_err(code, rec)
        for ok in (base, base + "/", base + "/blob/main/CONTRIBUTING.md", base + "/issues/3#top"):
            rec = _valid_record()
            rec["findings"][3]["waiver"]["evidence_url"] = ok
            with self.subTest(ok=ok):
                self.assertTrue(ur.evaluate_upstream_reciprocity(rec)["passed"])
        for origin in ("Example-Org/..", "Example-Org/.", "-bad/x", "a/b/c"):
            rec = _valid_record()
            rec["origin_repo"] = origin
            with self.subTest(origin=origin):
                self._assert_err("INVALID_ORIGIN_REPO", rec)

    def test_13_unknown_extra_fields_fail_closed(self) -> None:
        for mutate in (
            lambda r: r.update(note="x"),
            lambda r: r["findings"][0].update(note="x"),
            lambda r: r["findings"][0]["contribution"].update(labels=["x"]),
            lambda r: r["findings"][3]["waiver"].update(approved_by="x"),
        ):
            rec = _valid_record()
            mutate(rec)
            with self.subTest():
                self._assert_err("UNKNOWN_FIELD", rec)

    def test_14_bare_credential_assignments_are_secret_leaks(self) -> None:
        for key in ("token", "auth_token", "access_token", "api_key", "secret", "password"):
            for sep in ("=", ":", " = ", ": "):
                probe = key + sep + "abcd1234567890"
                with self.subTest(probe=probe):
                    self.assertEqual(ur.scan_outbound_hygiene(probe), ["SECRET_LEAK"])
        self.assertEqual(ur.scan_outbound_hygiene("token=abcd1234567890"), ["SECRET_LEAK"])
        for benign in ("token=short", "tokens are counted", "the token limit"):
            with self.subTest(benign=benign):
                self.assertEqual(ur.scan_outbound_hygiene(benign), [])

    def test_15_short_session_separatorless_exp_and_finding_id_hygiene(self) -> None:
        for variant in (
            "S" + "1",
            "S" + "12",
            "s" + "246",
            "S-" + "12",
            "s_" + "168",
            "E" + "XP1",
            "e" + "xpQ7",
            "EXP" + "123",
        ):
            with self.subTest(variant=variant):
                self.assertIn("INTERNAL_ID_LEAK", ur.scan_outbound_hygiene("see " + variant + " here"))
        for clean in ("S^3", "s = 1", "expected 3 values", "example1", "docs 32 and pcs-1"):
            with self.subTest(clean=clean):
                self.assertEqual(ur.scan_outbound_hygiene(clean), [])
        for bad_id, code in (
            (_INTERNAL_ID_PROBE, "INTERNAL_ID_LEAK"),
            ("S" + "246", "INTERNAL_ID_LEAK"),
            ("EXP" + "Q7", "INTERNAL_ID_LEAK"),
            (_HOST_PATH_PROBE, "HOST_PATH_LEAK"),
            (_SECRET_PROBE, "SECRET_LEAK"),
        ):
            rec = _valid_record()
            rec["findings"][2]["id"] = bad_id
            with self.subTest(bad_id=bad_id):
                self._assert_err(code, rec)


if __name__ == "__main__":
    unittest.main()
