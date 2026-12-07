"""Unit tests for the fail-closed MIT/Apache-2.0 license gate and Pure-Init Lean 4
AST non-vacuity classifier (zero external deps, zero bare asserts, 3x -I safe).
"""
from __future__ import annotations

import unittest

from aletheia.lean_nonvacuous_filter import (
    NonVacuousFilterError,
    audit_repo_manifest,
    classify_lean_source,
    evaluate_labeled_benchmark,
    evaluate_repo_license,
    verify_license_file_text,
    verify_source_spdx_header,
)


class TestFailClosedLicenseGate(unittest.TestCase):
    def test_allows_only_explicit_mit_and_apache2(self) -> None:
        mit = evaluate_repo_license(
            {"full_name": "org/clean-mit", "private": False, "visibility": "public", "license": {"spdx_id": "MIT", "key": "mit"}}
        )
        apache = evaluate_repo_license(
            {"full_name": "org/clean-apache", "private": False, "visibility": "public", "license": {"spdx_id": "Apache-2.0", "key": "apache-2.0"}}
        )
        self.assertEqual(mit["decision"], "ALLOW")
        self.assertEqual(apache["decision"], "ALLOW")

    def test_hard_rejects_null_noassertion_copyleft_private_mismatch_and_quarantine(self) -> None:
        cases = [
            ({"full_name": "a/null", "private": False, "visibility": "public", "license": None}, "LICENSE_NULL_QUARANTINED"),
            ({"full_name": "a/noassert", "private": False, "visibility": "public", "license": {"spdx_id": "NOASSERTION", "key": "other"}}, "LICENSE_NOASSERTION_REJECTED"),
            ({"full_name": "a/agpl", "private": False, "visibility": "public", "license": {"spdx_id": "AGPL-3.0", "key": "agpl-3.0"}}, "LICENSE_COPYLEFT_REJECTED"),
            ({"full_name": "a/gpl", "private": False, "visibility": "public", "license": {"spdx_id": "GPL-3.0", "key": "gpl-3.0"}}, "LICENSE_COPYLEFT_REJECTED"),
            ({"full_name": "a/ccbysa", "private": False, "visibility": "public", "license": {"spdx_id": "CC-BY-SA-4.0", "key": "cc-by-sa-4.0"}}, "LICENSE_COPYLEFT_REJECTED"),
            ({"full_name": "a/ccby", "private": False, "visibility": "public", "license": {"spdx_id": "CC-BY-4.0", "key": "cc-by-4.0"}}, "LICENSE_DISALLOWED_SPDX"),
            ({"full_name": "a/priv", "private": True, "visibility": "private", "license": {"spdx_id": "MIT", "key": "mit"}}, "LICENSE_PRIVATE_REPO"),
            ({"full_name": "a/mismatch", "private": False, "visibility": "public", "license": {"spdx_id": "MIT", "key": "agpl-3.0"}}, "LICENSE_KEY_SPDX_MISMATCH"),
        ]
        for meta, expected_code in cases:
            res = evaluate_repo_license(meta)
            self.assertEqual(res["decision"], "REJECT")
            self.assertEqual(res["reason_code"], expected_code)

        q = evaluate_repo_license(
            {"full_name": "x/quarantined", "private": False, "visibility": "public", "license": {"spdx_id": "MIT", "key": "mit"}},
            quarantined_repos=frozenset({"x/quarantined"}),
        )
        self.assertEqual(q["decision"], "REJECT")
        self.assertEqual(q["reason_code"], "LICENSE_QUARANTINED_REPO")

        na_cp = evaluate_repo_license(
            {"full_name": "x/wrapped-agpl", "private": False, "visibility": "public", "license": {"spdx_id": "NOASSERTION", "key": "other"}},
            known_noassertion_copyleft_repos=frozenset({"x/wrapped-agpl"}),
        )
        self.assertEqual(na_cp["decision"], "REJECT")
        self.assertEqual(na_cp["reason_code"], "LICENSE_NOASSERTION_COPYLEFT_REJECTED")
        self.assertTrue(na_cp["is_known_copyleft"])

    def test_license_file_text_and_spdx_header_checks(self) -> None:
        mit_txt = "MIT License\nPermission is hereby granted, free of charge, to any person, without restriction, including without limitation..."
        ap_txt = "Apache License\nVersion 2.0, January 2004"
        self.assertTrue(verify_license_file_text(mit_txt, "MIT")["verified"])
        self.assertTrue(verify_license_file_text(ap_txt, "Apache-2.0")["verified"])

        with self.assertRaises(NonVacuousFilterError) as ctx:
            verify_license_file_text("GNU AFFERO GENERAL PUBLIC LICENSE Version 3", "MIT")
        self.assertEqual(ctx.exception.code, "LICENSE_FILE_COPYLEFT_CONTAMINATED")

        with self.assertRaises(NonVacuousFilterError) as ctx2:
            verify_license_file_text("All rights reserved", "MIT")
        self.assertEqual(ctx2.exception.code, "LICENSE_FILE_TEXT_MISMATCH")

        self.assertEqual(verify_source_spdx_header("-- SPDX-License-Identifier: Apache-2.0\n", "MIT"), "Apache-2.0")
        with self.assertRaises(NonVacuousFilterError) as ctx3:
            verify_source_spdx_header("-- SPDX-License-Identifier: AGPL-3.0-only\n", "MIT")
        self.assertEqual(ctx3.exception.code, "LICENSE_FILE_SPDX_MISMATCH")

    def test_manifest_audit_exact_fractions(self) -> None:
        repos = [
            {"full_name": "o/r1", "private": False, "visibility": "public", "license": {"spdx_id": "MIT", "key": "mit"}},
            {"full_name": "o/r2", "private": False, "visibility": "public", "license": {"spdx_id": "Apache-2.0", "key": "apache-2.0"}},
            {"full_name": "o/r3", "private": False, "visibility": "public", "license": None},
            {"full_name": "o/r4", "private": False, "visibility": "public", "license": {"spdx_id": "AGPL-3.0", "key": "agpl-3.0"}},
        ]
        aud = audit_repo_manifest(repos)
        self.assertEqual(aud["allowed_count"], 2)
        self.assertEqual(aud["rejected_count"], 2)
        self.assertEqual(aud["allow_rate_exact"], "1/2")
        self.assertEqual(aud["reject_rate_exact"], "1/2")
        self.assertEqual(aud["null_blocked_count"], 1)
        self.assertEqual(aud["total_copyleft_blocked"], 1)


class TestLeanNonVacuityClassifier(unittest.TestCase):
    def test_all_eight_rejection_classes_and_positive_controls(self) -> None:
        cases = [
            # Genuine positive controls
            {
                "case_id": "pos_induction",
                "expected": "ACCEPT",
                "source": (
                    "theorem add_comm_custom (a b : Nat) : a + b = b + a := by\n"
                    "  induction a with\n"
                    "  | zero => simp\n"
                    "  | succ n ih => rw [Nat.succ_add, ih, Nat.add_succ]\n"
                ),
            },
            {
                "case_id": "pos_comment_immunity",
                "expected": "ACCEPT",
                "source": (
                    "/- Rejects sorry, native_decide, 0 = 1 in prose only. -/\n"
                    "theorem sq_nonneg (x : Int) : 0 ≤ x * x := by\n"
                    "  cases Int.le_total 0 x with\n"
                    "  | inl h => exact Int.mul_nonneg h h\n"
                    "  | inr h => exact Int.mul_nonneg_of_nonpos_of_nonpos h h\n"
                ),
            },
            {
                "case_id": "pos_ordered_field_open_rational_interval",
                "expected": "ACCEPT",
                "source": (
                    "def besselQ (n : Nat) (x : F) : F := x\n"
                    "theorem zone_ok {F : Type} [LT F] [LE F] [OfNat F 0] [OfNat F 1] [OfNat F 4] [OfNat F 64] [Div F]\n"
                    "    (n : Nat) {x : F} (hx : 0 < x) (hz : x ≤ 1 / 4) : besselQ n x ≤ 1 / 64 := by\n"
                    "  unfold besselQ; exact hz\n"
                ),
            },
            {
                "case_id": "pos_computational_fold_rfl",
                "expected": "ACCEPT",
                "source": (
                    "def roots : List Int := [1, -1, 2, -2]\n"
                    "def sqSum : Int := roots.foldl (fun acc r => acc + r * r) 0\n"
                    "theorem sq_sum_val : sqSum = 10 := rfl\n"
                ),
            },
            # Rule 1: Non-Pure-Init import
            {
                "case_id": "rej_mathlib_import",
                "expected": "REJECT",
                "expected_reason": "NON_PURE_INIT_IMPORT",
                "source": "import Mathlib.Data.Nat.Basic\ntheorem t (n : Nat) : n + 1 > n := by omega",
            },
            # Rule 2: Forbidden escapes
            {
                "case_id": "rej_sorry",
                "expected": "REJECT",
                "expected_reason": "FORBIDDEN_ESCAPE",
                "source": "theorem t (n : Nat) : n + 1 > n := by sorry",
            },
            {
                "case_id": "rej_native_decide",
                "expected": "REJECT",
                "expected_reason": "FORBIDDEN_ESCAPE",
                "source": "def f (n : Nat) := n + 1\ntheorem t : f 3 = 4 := by native_decide",
            },
            {
                "case_id": "rej_bad_set_option",
                "expected": "REJECT",
                "expected_reason": "FORBIDDEN_ESCAPE",
                "source": "set_option debug.skipKernelTC true in\ntheorem t (n : Nat) : n + 1 > n := by omega",
            },
            # Rule 3: Contradictory hypotheses
            {
                "case_id": "rej_false_hyp",
                "expected": "REJECT",
                "expected_reason": "CONTRADICTORY_HYPOTHESIS",
                "source": "theorem t (h : False) : 0 = 1 := False.elim h",
            },
            {
                "case_id": "rej_nat_succ_zero",
                "expected": "REJECT",
                "expected_reason": "CONTRADICTORY_HYPOTHESIS",
                "source": "theorem t (n : Nat) (h : n + 1 = 0) : n = 5 := by omega",
            },
            {
                "case_id": "rej_int_interval_empty",
                "expected": "REJECT",
                "expected_reason": "CONTRADICTORY_HYPOTHESIS",
                "source": "theorem t (x : Int) (h1 : x < 5) (h2 : x ≥ 5) : x = 0 := by omega",
            },
            {
                "case_id": "rej_ordered_field_open_zero",
                "expected": "REJECT",
                "expected_reason": "CONTRADICTORY_HYPOTHESIS",
                "source": "theorem t {F : Type} [LT F] [LE F] [OfNat F 0] (x : F) (h1 : 0 < x) (h2 : x ≤ 0) : 0 = 1 := by omega",
            },
            # Rule 4: Trivial tautologies
            {
                "case_id": "rej_true_intro",
                "expected": "REJECT",
                "expected_reason": "TRIVIAL_TAUTOLOGY",
                "source": "theorem t : True := True.intro",
            },
            {
                "case_id": "rej_identity_law_add_sub_zero",
                "expected": "REJECT",
                "expected_reason": "TRIVIAL_TAUTOLOGY",
                "source": "theorem t (D : Nat) : D + 0 - 0 = D := rfl",
            },
            {
                "case_id": "rej_identity_law_mul_one",
                "expected": "REJECT",
                "expected_reason": "TRIVIAL_TAUTOLOGY",
                "source": "theorem t (t : Int) : 2 * t + 1 = (2 * t + 1) * 1 := by rw [Int.mul_one]",
            },
            # Rule 5: Ground numeric tautologies (including scalar-const wrapper)
            {
                "case_id": "rej_ground_numeric_sum",
                "expected": "REJECT",
                "expected_reason": "GROUND_NUMERIC_TAUTOLOGY",
                "source": "theorem seal : 1960 + 28 + 174 = 2162 := by decide",
            },
            {
                "case_id": "rej_ground_numeric_const_wrapper",
                "expected": "REJECT",
                "expected_reason": "GROUND_NUMERIC_TAUTOLOGY",
                "source": "def a : Nat := 1960\ndef b : Nat := 2162\ntheorem seal : a + 28 + 174 = b := by decide",
            },
            # Rule 6: Definitional-only wrappers
            {
                "case_id": "rej_flat_match_rfl",
                "expected": "REJECT",
                "expected_reason": "DEFINITIONAL_ONLY_WRAPPER",
                "source": "def tbl (k : Nat) : Nat := match k with | 1 => 0 | _ => 1\ntheorem chk : tbl 1 = 0 ∧ tbl 2 = 1 := ⟨rfl, rfl⟩",
            },
            {
                "case_id": "rej_alias_wrapper",
                "expected": "REJECT",
                "expected_reason": "DEFINITIONAL_ONLY_WRAPPER",
                "source": "theorem base (n : Nat) : n + 1 > n := by omega\ntheorem dup (n : Nat) : n + 1 > n := base",
            },
            # Rule 7: Unreferenced / trivial existential shells
            {
                "case_id": "rej_unused_existential",
                "expected": "REJECT",
                "expected_reason": "UNREFERENCED_EXISTENTIAL_SHELL",
                "source": "theorem t : ∃ x : Nat, 1 + 1 = 2 := ⟨0, rfl⟩",
            },
            {
                "case_id": "rej_const_witness_existential",
                "expected": "REJECT",
                "expected_reason": "UNREFERENCED_EXISTENTIAL_SHELL",
                "source": "theorem t : ∃ x : Nat, x = 0 := ⟨0, rfl⟩",
            },
            # Rule 8: Uninstantiated abstract predicate shell
            {
                "case_id": "rej_uninst_pred",
                "expected": "REJECT",
                "expected_reason": "UNINSTANTIATED_PREDICATE_SHELL",
                "source": "theorem t (P : Nat → Prop) (h : P 0) : 2 + 2 = 4 := rfl",
            },
        ]
        res = evaluate_labeled_benchmark(cases)
        self.assertTrue(res["all_cases_matched"], f"Mismatches: {res['mismatches']}")
        self.assertEqual(res["vacuity_precision_exact"], "1/1")
        self.assertEqual(res["vacuity_recall_exact"], "1/1")
        self.assertEqual(res["vacuity_f1_exact"], "1/1")
        self.assertEqual(res["fn_vacuous_leaked"], 0)
        self.assertEqual(res["fp_genuine_rejected"], 0)

    def test_safe_set_option_allowed_in_pure_init(self) -> None:
        src = (
            "def items : List Nat := [1, 2, 3]\n"
            "def total : Nat := items.foldl (fun a b => a + b) 0\n"
            "set_option maxRecDepth 200000 in\n"
            "theorem total_ok : total = 6 := by decide\n"
        )
        rep = classify_lean_source(src)
        self.assertEqual(rep["accepted_count"], 1)
        self.assertEqual(rep["rejected_count"], 0)


if __name__ == "__main__":
    unittest.main()
