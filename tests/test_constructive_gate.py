"""Unit tests and adversarial must-fail controls for aletheia.constructive_gate."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import constructive_gate as gate  # noqa: E402


def _with_sentinel(inp: str, body: str) -> str:
    """Echo the harness nonce sentinel from `inp` before `body` (mock Lean)."""
    m = re.search(r"ALETHEIA_AXIOM_SENTINEL_[0-9a-f]+", inp)
    return (m.group(0) + "\n" if m else "") + body


def _find_lean_bin() -> str | None:
    found = shutil.which("lean")
    if found is not None:
        return found
    home = os.environ.get("HOME")
    if home:
        for rel in ((".elan", "bin", "lean"), (".local", "bin", "lean")):
            cand = os.path.join(home, *rel)
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand
    return None


class TestConstructiveGatePositive(unittest.TestCase):
    def test_gates_pass_on_synthetic_constructive_package(self) -> None:
        lean_src = (
            "namespace Pkg.Demo\n"
            "theorem add_zero_nat (n : Nat) : n + 0 = n := Nat.add_zero n\n"
            "theorem pos_add_one (n : Nat) (h : n > 0) : n + 1 > 1 := Nat.succ_lt_succ h\n"
            "theorem nonvacuity_pos_add_one : 1 > 0 := Nat.zero_lt_one\n"
            "end Pkg.Demo\n"
        )
        root_src = "import Pkg.Demo\nnamespace Pkg\ndef label : String := \"demo\"\nend Pkg\n"
        chl_src = "namespace Pkg.Challenge\ndef spec (n : Nat) : Prop := n + 0 = n\nend Pkg.Challenge\n"
        with tempfile.TemporaryDirectory() as td:
            pkg_dir = os.path.join(td, "Pkg")
            os.makedirs(pkg_dir)
            demo_path = os.path.join(pkg_dir, "Demo.lean")
            root_path = os.path.join(td, "Pkg.lean")
            chl_path = os.path.join(pkg_dir, "Challenge.lean")
            with open(demo_path, "w", encoding="utf-8") as f:
                f.write(lean_src)
            with open(root_path, "w", encoding="utf-8") as f:
                f.write(root_src)
            with open(chl_path, "w", encoding="utf-8") as f:
                f.write(chl_src)

            thms = gate.extract_theorems(lean_src)
            self.assertEqual(len(thms), 3)
            m2 = gate.check_self_assumption(lean_src)
            self.assertEqual(m2["status"], "PASS")
            self.assertEqual(m2["m2_scope"], "static_token_screener")
            report = {
                "Pkg.Demo.add_zero_nat": (),
                "Pkg.Demo.pos_add_one": ("propext",),
                "Pkg.Demo.nonvacuity_pos_add_one": ("Quot.sound",),
            }
            m1 = gate.check_axiom_profile(report, thms, "pure_constructive")
            self.assertEqual(m1["status"], "PASS")
            self.assertNotIn("Classical.choice", m1["axiom_union"])

            manifest = json.dumps(
                {
                    "challenge_module": "Pkg.Challenge",
                    "solution_module": "Pkg",
                    "enable_nanoda": True,
                    "unpermitted_axiom_hard_error": True,
                    "permitted_axioms": ["propext", "Quot.sound"],
                    "theorem_names": [t["name"] for t in thms],
                }
            )
            m3 = gate.check_comparator_manifest(
                manifest,
                require_nanoda=True,
                profile="pure_constructive",
                declared_theorems={t["name"] for t in thms},
                lean_dir=td,
            )
            self.assertEqual(m3["status"], "PASS")
            self.assertTrue(m3["enable_nanoda"])
            self.assertEqual(m3["theorem_names"], 3)

            # Mocked live Lean elaboration for environments without Lean installed
            fake_demo = (
                "'Pkg.Demo.add_zero_nat' does not depend on any axioms\n"
                "'Pkg.Demo.pos_add_one' depends on axioms: [propext]\n"
                "'Pkg.Demo.nonvacuity_pos_add_one' depends on axioms: [Quot.sound]\n"
            )
            fake_root = "'Pkg.label' does not depend on any axioms\n"
            def fake_run1(*args, **kwargs):
                inp = str(kwargs.get("input", ""))
                body = fake_root if "Pkg.label" in inp else fake_demo if "#print axioms" in inp else ""
                return subprocess.CompletedProcess(["lean"], 0, _with_sentinel(inp, body), "")
            with mock.patch("aletheia.constructive_gate.subprocess.run", side_effect=fake_run1):
                live = gate.gate_m1_live(demo_path, "pure_constructive", "/mock/lean")
                self.assertEqual(live["status"], "PASS")
                self.assertEqual(live["axiom_union"], ["Quot.sound", "propext"])
                self.assertEqual(
                    gate.audit_lean_spec_module(root_path, "pure_constructive", "/mock/lean")["status"],
                    "PASS",
                )

    def test_live_lean_smoke_if_available(self) -> None:
        lean_bin = _find_lean_bin()
        if lean_bin is None:
            self.skipTest("lean binary not available")
        src = (
            "theorem ok_nat (n : Nat) : n + 0 = n := Nat.add_zero n\n"
            "#print axioms ok_nat\n"
        )
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "Ok.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write(src)
            res = gate.gate_m1_live(p, "pure_constructive", lean_bin)
            self.assertEqual(res["status"], "PASS")
            self.assertEqual(res["axiom_union"], [])
            spec_res = gate.audit_lean_spec_module(p, "pure_constructive", lean_bin)
            self.assertEqual(spec_res["status"], "PASS")


class TestConstructiveGateMustFailControls(unittest.TestCase):
    def _expect_gate_fail(self, code: str, fn, *args, **kwargs) -> None:
        with self.assertRaises(gate.GateError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_ctrl_01_m1_rejects_classical_choice(self) -> None:
        src = "theorem bad : 1 = 1 := rfl\n"
        thms = gate.extract_theorems(src)
        rep = {"bad": ("propext", "Classical.choice", "Quot.sound")}
        self._expect_gate_fail("FAIL_CLASSICAL_CHOICE", gate.check_axiom_profile, rep, thms, "pure_constructive")

    def test_ctrl_02_m1_live_lean_rejects_classical_choice(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "BadClassical.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("theorem bad (P : Prop) : P ∨ ¬ P := Classical.em P\n#print axioms bad\n")
            fake_out = "'bad' depends on axioms: [propext, Classical.choice]\n"
            with mock.patch(
                "aletheia.constructive_gate.subprocess.run",
                side_effect=lambda *a, **k: subprocess.CompletedProcess(["lean"], 0, _with_sentinel(str(k.get("input", "")), fake_out), ""),
            ):
                self._expect_gate_fail("FAIL_CLASSICAL_CHOICE", gate.gate_m1_live, p, "pure_constructive", "/mock/lean")
            lean_bin = _find_lean_bin()
            if lean_bin is not None:
                self._expect_gate_fail("FAIL_CLASSICAL_CHOICE", gate.gate_m1_live, p, "pure_constructive", lean_bin)

    def test_ctrl_03_m1_rejects_sorry_and_native_decide(self) -> None:
        thms = gate.extract_theorems("theorem bad : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_FORBIDDEN_AXIOM", gate.check_axiom_profile, {"bad": ("sorryAx",)}, thms, "pure_constructive")
        self._expect_gate_fail("FAIL_FORBIDDEN_AXIOM", gate.check_axiom_profile, {"bad": ("Lean.ofReduceBool",)}, thms, "pure_constructive")

    def test_ctrl_04_m1_rejects_missing_nonvacuity(self) -> None:
        thms = gate.extract_theorems("theorem foo (x : Nat) (h : x = 0) : x + 0 = 0 := by omega\n")
        self._expect_gate_fail("FAIL_NONVACUITY_MISSING", gate.check_axiom_profile, {"foo": ("propext",)}, thms, "pure_constructive")

    def test_ctrl_05_m1_rejects_missing_and_extra_axiom_reports(self) -> None:
        thms = gate.extract_theorems("theorem foo : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_MISSING_AXIOM_REPORT", gate.check_axiom_profile, {}, thms, "pure_constructive")
        self._expect_gate_fail("FAIL_UNDECLARED_AXIOM_REPORT", gate.check_axiom_profile, {"foo": (), "ghost": ()}, thms, "pure_constructive")

    def test_ctrl_06_m1_rejects_unknown_profile(self) -> None:
        thms = gate.extract_theorems("theorem foo : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_UNKNOWN_PROFILE", gate.check_axiom_profile, {"foo": ()}, thms, "classical_free_typo")

    def test_ctrl_07_m2_rejects_self_assumption(self) -> None:
        self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, "theorem bad (h : P) : P := h\n")

    def test_ctrl_08_m2_rejects_ex_falso(self) -> None:
        self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, "theorem bad (h : False) : 1 = 2 := False.elim h\n")

    def test_ctrl_09_m2_rejects_tautological_hypothesis(self) -> None:
        self._expect_gate_fail("FAIL_TAUTOLOGICAL_HYPOTHESIS", gate.check_self_assumption, "theorem bad (h : P → P) : 1 = 1 := rfl\n")

    def test_ctrl_10_m2_rejects_no_theorems(self) -> None:
        self._expect_gate_fail("FAIL_NO_THEOREMS", gate.check_self_assumption, "def x : Nat := 1\n")

    def _base_manifest(self) -> dict:
        return {
            "theorem_names": ["T1"],
            "permitted_axioms": ["propext", "Quot.sound"],
            "enable_nanoda": True,
            "unpermitted_axiom_hard_error": True,
        }

    def test_ctrl_11_m3_rejects_nanoda_false(self) -> None:
        d = self._base_manifest()
        d["enable_nanoda"] = False
        self._expect_gate_fail("FAIL_NANODA_DISABLED", gate.check_comparator_manifest, json.dumps(d), True, "pure_constructive")

    def test_ctrl_12_m3_rejects_nanoda_missing(self) -> None:
        d = self._base_manifest()
        del d["enable_nanoda"]
        self._expect_gate_fail("FAIL_NANODA_MISSING", gate.check_comparator_manifest, json.dumps(d), True, "pure_constructive")

    def test_ctrl_13_m3_rejects_nanoda_int_bool_confusion(self) -> None:
        d = self._base_manifest()
        d["enable_nanoda"] = 1
        self._expect_gate_fail("FAIL_NANODA_TYPE", gate.check_comparator_manifest, json.dumps(d), True, "pure_constructive")

    def test_ctrl_14_m3_rejects_hard_error_false(self) -> None:
        d = self._base_manifest()
        d["unpermitted_axiom_hard_error"] = False
        self._expect_gate_fail("FAIL_HARD_ERROR_POLICY", gate.check_comparator_manifest, json.dumps(d), True, "pure_constructive")

    def test_ctrl_15_m3_rejects_sorry_in_permitted(self) -> None:
        d = self._base_manifest()
        d["permitted_axioms"] = ["propext", "sorryAx"]
        self._expect_gate_fail("FAIL_FORBIDDEN_PERMITTED_AXIOM", gate.check_comparator_manifest, json.dumps(d), True, "pure_constructive")

    def test_ctrl_16_m3_rejects_classical_outside_profile(self) -> None:
        d = self._base_manifest()
        d["permitted_axioms"] = ["propext", "Classical.choice"]
        self._expect_gate_fail("FAIL_PERMITTED_OUTSIDE_PROFILE", gate.check_comparator_manifest, json.dumps(d), True, "pure_constructive")

    def test_ctrl_17_m3_rejects_duplicate_json_keys(self) -> None:
        raw = '{"enable_nanoda": true, "enable_nanoda": false, "unpermitted_axiom_hard_error": true, "permitted_axioms": ["propext"], "theorem_names": ["T1"]}'
        self._expect_gate_fail("FAIL_JSON_STRICT", gate.check_comparator_manifest, raw, True, "pure_constructive")

    def test_ctrl_18_gate_lexer_and_signature_errors(self) -> None:
        self._expect_gate_fail("FAIL_LEXER", gate.tokenize_lean, 'theorem a : String := "unclosed')
        self.assertTrue(gate._balanced(("(", ")")))
        self.assertFalse(gate._balanced((")", "(")))
        with self.assertRaises(gate.GateError) as c1:
            gate.extract_theorems("theorem ")
        self.assertEqual(c1.exception.code, "FAIL_SIGNATURE_PARSE")
        self.assertIn("without a name", c1.exception.detail)
        with self.assertRaises(gate.GateError) as c2:
            gate.extract_theorems("theorem foo (x : Nat")
        self.assertEqual(c2.exception.code, "FAIL_SIGNATURE_PARSE")
        self.assertIn("unclosed binder", c2.exception.detail)
        with self.assertRaises(gate.GateError) as c3:
            gate.extract_theorems("theorem foo x")
        self.assertEqual(c3.exception.code, "FAIL_SIGNATURE_PARSE")
        self.assertIn("missing type colon", c3.exception.detail)
        self._expect_gate_fail("FAIL_SIGNATURE_PARSE", gate.extract_theorems, "theorem foo : True")
        self._expect_gate_fail(
            "FAIL_TAUTOLOGICAL_HYPOTHESIS",
            gate.check_self_assumption,
            "theorem foo (h : (A B) → (A B)) : 1 = 1 := rfl\n",
        )

    def test_ctrl_19_gate_m1_report_and_runner_errors(self) -> None:
        self._expect_gate_fail("FAIL_LEAN_ERROR", gate.parse_axiom_report, "foo.lean:1:0: error: bad")
        self._expect_gate_fail("FAIL_AXIOM_REPORT_PARSE", gate.parse_axiom_report, "'foo' bad format")
        self._expect_gate_fail(
            "FAIL_AXIOM_REPORT_PARSE",
            gate.parse_axiom_report,
            "'foo' does not depend on any axioms\n'foo' does not depend on any axioms",
        )
        self._expect_gate_fail("FAIL_NO_THEOREMS", gate.check_axiom_profile, {}, [], "pure_constructive")
        thms = gate.extract_theorems("theorem foo : 1 = 1 := rfl\n")
        self._expect_gate_fail(
            "FAIL_AXIOM_PROFILE",
            gate.check_axiom_profile,
            {"foo": ("CustomAxiom",)},
            thms,
            "pure_constructive",
        )
        self._expect_gate_fail("FAIL_LEAN_RUN", gate.run_lean, "x.lean", "/nonexistent/lean_bin_xyz", 5)
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "BadSyntax.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("theorem bad : 1 = 2 := rfl\n")
            self._expect_gate_fail("FAIL_LEAN_ERROR", gate.run_lean, p, "/bin/false", 5)
            with mock.patch(
                "aletheia.constructive_gate.subprocess.run",
                return_value=subprocess.CompletedProcess(["lean"], 1, "", "error: type mismatch"),
            ):
                self._expect_gate_fail("FAIL_LEAN_ERROR", gate.gate_m1_live, p, "pure_constructive", "/mock/lean")

    def test_ctrl_20_gate_strict_io_and_m3_shape_errors(self) -> None:
        self._expect_gate_fail("FAIL_IO", gate.read_text_strict, "/nonexistent/path_constructive_gate_xyz.txt")
        self._expect_gate_fail("FAIL_IO", gate.read_text_strict, str(ROOT))
        with tempfile.TemporaryDirectory() as td:
            p_crlf = os.path.join(td, "crlf.txt")
            with open(p_crlf, "wb") as f:
                f.write(b"hello\r\n")
            self._expect_gate_fail("FAIL_CRLF", gate.read_text_strict, p_crlf)
            p_utf8 = os.path.join(td, "bad.txt")
            with open(p_utf8, "wb") as f:
                f.write(b"\xff\xfe")
            self._expect_gate_fail("FAIL_UTF8", gate.read_text_strict, p_utf8)
            p_eq = os.path.join(td, "exact.txt")
            with open(p_eq, "wb") as f:
                f.truncate(gate.MAX_MANIFEST_BYTES * 8)
            self.assertEqual(len(gate.read_text_strict(p_eq)), gate.MAX_MANIFEST_BYTES * 8)
            p_big = os.path.join(td, "big.txt")
            with open(p_big, "wb") as f:
                f.truncate(gate.MAX_MANIFEST_BYTES * 8 + 1)
            self._expect_gate_fail("FAIL_IO", gate.read_text_strict, p_big)
        self._expect_gate_fail("FAIL_JSON_STRICT", gate.loads_strict, "{bad json")
        d = self._base_manifest()
        self._expect_gate_fail("FAIL_UNKNOWN_PROFILE", gate.check_comparator_manifest, json.dumps(d), True, "bad_prof")
        self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, "[]", True, "pure_constructive")
        d_empty = self._base_manifest()
        d_empty["permitted_axioms"] = []
        self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_empty), True, "pure_constructive")
        d_dup = self._base_manifest()
        d_dup["permitted_axioms"] = ["propext", "propext"]
        self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_dup), True, "pure_constructive")
        d_names = self._base_manifest()
        d_names["theorem_names"] = []
        self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_names), True, "pure_constructive")

    def test_ctrl_21_wrapper_and_multi_forall_bypasses_rejected(self) -> None:
        local_bypasses = [
            "theorem bad (P : Prop) (h : P) : let z := 0; P := h\n",
            "theorem bad (P : Prop) (h : P) :\n  let z := 0\n  P := h\n",
            "theorem bad (P : Prop) (h : P) : let z :=\n  0; P := h\n",
            "theorem bad (P : Prop) (h : P) : let z :=\n  0\n  P := h\n",
            "theorem bad (P : Prop) (h : P) : let z := 1 +\n  2\n  P := h\n",
            "theorem bad (P : Prop) (h : P) : (let z := 0\n  P) := h\n",
            "theorem bad (P : Prop) (h : P) : id (let z := 0\n  P) := h\n",
            "theorem bad (P : Prop) (h : P) : let x := let y := 0\n  y\n  P := h\n",
            "theorem bad (P : Prop) (x : let z := 0; Nat) (h : P) : P := h\n",
            "theorem bad (P : Prop) (h : P) : have x : Nat := 1; P := h\n",
            "theorem bad (P : Prop) (h : P) : have x : Nat :=\n  1; P := h\n",
            "theorem bad (P : Prop) (h : P) : suffices x : Nat from 0; P := h\n",
            "theorem bad (P : Prop) (h : P) : open Nat in P := h\n",
        ]
        for src in local_bypasses:
            self._expect_gate_fail("FAIL_TYPE_SIG_LOCAL_BINDING", gate.check_self_assumption, src)
        bypasses = [
            "theorem bad (P : Prop) (h : P) : show Prop from P := h\n",
            "theorem bad (P : Prop) (h : P) : (P : Prop) := h\n",
            "theorem bad (P : Prop) (h : P) : (P : (Prop : Type 0)) := h\n",
            "theorem bad (P : Prop) (h : P) : _root_.P := h\n",
            "theorem bad (P : Prop) (h : P) : id P := h\n",
            "theorem bad (P : Prop) (h : P) : @id Prop P := h\n",
            "theorem bad (P : Prop) (h : P) : ∀ x : Nat, ∀ y : Nat, P := fun _ _ => h\n",
            "theorem bad (P : Prop) : ∀ (h : P), P := fun h => h\n",
            "theorem bad (P : Prop) : (h : P) -> P := fun h => h\n",
            "theorem bad (P : Prop) (h : P) : P ∧ (1 = 1) := ⟨h, rfl⟩\n",
        ]
        for src in bypasses:
            self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, src)
        self._expect_gate_fail(
            "FAIL_TAUTOLOGICAL_HYPOTHESIS",
            gate.check_self_assumption,
            "theorem bad (P Q : Prop) (h : P -> Q -> P) : 1 = 1 := rfl\n",
        )

    def test_ctrl_22_nonvacuity_catches_non_marker_prop_hypotheses(self) -> None:
        for src in (
            "theorem bad (P : Prop) (h : P) : P ∧ P := ⟨h, h⟩\n",
            "theorem bad (n : Nat) (h : Even n) : 0 ≤ n := Nat.zero_le n\n",
            "theorem bad (P : Prop) : P → P ∧ P := fun h => ⟨h, h⟩\n",
        ):
            thms = gate.extract_theorems(src)
            self._expect_gate_fail("FAIL_NONVACUITY_MISSING", gate.check_axiom_profile, {"bad": ()}, thms, "pure_constructive")
        ok_src = "structure MyBox where x : Nat\ntheorem ok (α : Type) (a : α) (b : MyBox) : b = b := rfl\n"
        thms_ok = gate.extract_theorems(ok_src)
        res = gate.check_axiom_profile({"ok": ()}, thms_ok, "pure_constructive", data_types=gate._extract_declarations(ok_src)["data_types"])
        self.assertEqual(res["hypothesis_bundles_with_nonvacuity"], 0)
        type_arrow = "theorem ok (A B : Type) (h : (A → B) → (A → B)) : 1 = 1 := rfl\n"
        self.assertEqual(gate.check_self_assumption(type_arrow)["status"], "PASS")
        for bad_nv in (
            "theorem foo (n : Nat) (h : n > 0) : 0 ≤ n := Nat.zero_le n\ntheorem nonvacuity_foo : True := trivial\n",
            "theorem foo (n : Nat) (h : n > 0) : 0 ≤ n := Nat.zero_le n\ntheorem nonvacuity_foo : 0 = 0 := rfl\n",
            "theorem foo (n : Nat) (h : n > 0) : 0 ≤ n := Nat.zero_le n\ntheorem nonvacuity_foo : 1 = 1 := rfl\n",
            "theorem foo (n : Nat) (h : n > 0) : 0 ≤ n := Nat.zero_le n\ntheorem nonvacuity_foo : 2 ≠ 3 := by decide\n",
        ):
            thms_bad = gate.extract_theorems(bad_nv)
            self._expect_gate_fail(
                "FAIL_NONVACUITY_WITNESS",
                gate.check_axiom_profile,
                {"foo": (), "nonvacuity_foo": ()},
                thms_bad,
                "pure_constructive",
            )

    def test_ctrl_23_self_contained_lean4_lexer_coverage(self) -> None:
        src = (
            "/-- doc /- nested comment -/ -/\n"
            'def s1 : String := "ok \\"quoted\\""\n'
            'def s2 : String := r#"raw "with" {braces}"#\n'
            'def s3 (x : Nat) : String := s!"val={x + 1}"\n'
            "def c1 : Char := '\\''\n"
            "def c2 : Char := '\\x41'\n"
            "def c3 : Char := '\\u{0041}'\n"
            "theorem «h'» (x' : Nat) : x' = x' := rfl\n"
        )
        thms = gate.extract_theorems(src)
        self.assertEqual(len(thms), 1)
        self.assertEqual(thms[0]["name"], "h'")
        for bad_lex in (
            "/- unclosed /- nested -/",
            'def s : String := r#"unclosed"',
            'def s : String := s!"unclosed {1 + 2',
            "def «unclosed : Nat := 1",
            'def s : String := "bad\\',
        ):
            self._expect_gate_fail("FAIL_LEXER", gate.tokenize_lean, bad_lex)

    def test_ctrl_24_example_def_variable_instance_and_forbidden_tokens(self) -> None:
        self._expect_gate_fail("FAIL_FORBIDDEN_TOKEN", gate.check_self_assumption, "example : False := by sorry\n")
        self._expect_gate_fail("FAIL_FORBIDDEN_TOKEN", gate.check_self_assumption, "set_option linter.unusedSimpArgs false\ntheorem t : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_FORBIDDEN_TOKEN", gate.check_self_assumption, "theorem t : 1 = 1 := by decide +native\n")
        self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, "example (P : Prop) (h : P) : P := h\n")
        self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, "def bad (P : Prop) (h : P) : P := h\n")
        self._expect_gate_fail(
            "FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN",
            gate.check_self_assumption,
            "section S\nvariable (P : Prop) (h : P)\ntheorem bad : P := h\nend S\n",
        )
        var_assump = "variable (P : Prop) (h : P)\ntheorem bad2 : P := by assumption\n"
        self._expect_gate_fail("FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN", gate.check_self_assumption, var_assump)
        self._expect_gate_fail(
            "FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN",
            gate.extract_theorems,
            var_assump,
        )
        self._expect_gate_fail(
            "FAIL_SELF_ASSUMPTION",
            gate.check_self_assumption,
            "def x : Nat := 1; protected theorem bad (P : Prop) (h : P) : P := h\n",
        )
        omit_ok = "section S\nvariable (P : Prop) (h : P)\ninclude P\nomit h\ntheorem ok : 1 = 1 := rfl\nend S\n"
        self._expect_gate_fail("FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN", gate.check_self_assumption, omit_ok)
        with tempfile.TemporaryDirectory() as td:
            p_ex = os.path.join(td, "Ex.lean")
            with open(p_ex, "w", encoding="utf-8") as f:
                f.write("theorem ok : 1 = 1 := rfl\nexample : 1 = 1 := rfl\n#print axioms ok\n")
            self._expect_gate_fail("FAIL_UNAUDITABLE_DECL", gate.gate_m1_live, p_ex, "pure_constructive", "/mock/lean")
            p_def = os.path.join(td, "SneakyDef.lean")
            with open(p_def, "w", encoding="utf-8") as f:
                f.write("def sneaky (P : Prop) : P ∨ ¬ P := Classical.em P\ntheorem ok : 1 = 1 := rfl\n#print axioms ok\n")
            fake_ok = "'ok' does not depend on any axioms\n"
            fake_bad = "'sneaky' depends on axioms: [Classical.choice]\n"
            def fake_run_sneaky(*args, **kwargs):
                inp = str(kwargs.get("input", ""))
                body = fake_bad if "#print axioms sneaky" in inp else fake_ok
                return subprocess.CompletedProcess(["lean"], 0, _with_sentinel(inp, body), "")
            with mock.patch("aletheia.constructive_gate.subprocess.run", side_effect=fake_run_sneaky):
                self._expect_gate_fail("FAIL_CLASSICAL_CHOICE", gate.gate_m1_live, p_def, "pure_constructive", "/mock/lean")

    def test_ctrl_25_comparator_semantic_validation(self) -> None:
        d_dup = self._base_manifest()
        d_dup["theorem_names"] = ["T1", "T1"]
        self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_dup), True, "pure_constructive")
        d = self._base_manifest()
        self._expect_gate_fail(
            "FAIL_UNDECLARED_THEOREM",
            gate.check_comparator_manifest,
            json.dumps(d),
            True,
            "pure_constructive",
            declared_theorems={"Other"},
        )
        d["theorem_names"] = ["T1"]
        self._expect_gate_fail(
            "FAIL_MANIFEST_COVERAGE",
            gate.check_comparator_manifest,
            json.dumps(d),
            True,
            "pure_constructive",
            declared_theorems={"T1", "T2"},
        )
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "Pkg.lean"), "w", encoding="utf-8") as f:
                f.write("import Pkg.Challenge\n")
            os.makedirs(os.path.join(td, "Pkg"), exist_ok=True)
            with open(os.path.join(td, "Pkg", "Challenge.lean"), "w", encoding="utf-8") as f:
                f.write("def x : Nat := 1\n")
            d_mod = self._base_manifest()
            d_mod["challenge_module"] = "Pkg.Challenge"
            d_mod["solution_module"] = "Pkg"
            self._expect_gate_fail(
                "FAIL_CHALLENGE_IMPORTED",
                gate.check_comparator_manifest,
                json.dumps(d_mod),
                True,
                "pure_constructive",
                declared_theorems={"T1"},
                lean_dir=td,
            )
            with open(os.path.join(td, "Pkg.lean"), "w", encoding="utf-8") as f:
                f.write("import Pkg.Mid\n")
            with open(os.path.join(td, "Pkg", "Mid.lean"), "w", encoding="utf-8") as f:
                f.write("import Pkg.Challenge\n")
            self._expect_gate_fail(
                "FAIL_CHALLENGE_IMPORTED",
                gate.check_comparator_manifest,
                json.dumps(d_mod),
                True,
                "pure_constructive",
                declared_theorems={"T1"},
                lean_dir=td,
            )
            os.unlink(os.path.join(td, "Pkg", "Challenge.lean"))
            self._expect_gate_fail(
                "FAIL_MISSING_MODULE",
                gate.check_comparator_manifest,
                json.dumps(d_mod),
                True,
                "pure_constructive",
                declared_theorems={"T1"},
                lean_dir=td,
            )
            d_bad_mod = self._base_manifest()
            d_bad_mod["challenge_module"] = "../bad"
            d_bad_mod["solution_module"] = "Pkg"
            self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_bad_mod), True, "pure_constructive", lean_dir=td)
            d_empty_mod = self._base_manifest()
            d_empty_mod["challenge_module"] = 123
            d_empty_mod["solution_module"] = "Pkg"
            self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_empty_mod), True, "pure_constructive", lean_dir=td)
            d_eq_mod = self._base_manifest()
            d_eq_mod["challenge_module"] = "Pkg"
            d_eq_mod["solution_module"] = "Pkg"
            self._expect_gate_fail("FAIL_MANIFEST_SHAPE", gate.check_comparator_manifest, json.dumps(d_eq_mod), True, "pure_constructive", lean_dir=td)

    def test_ctrl_26_gate_internal_edge_and_spec_guards(self) -> None:
        self._expect_gate_fail("FAIL_SIGNATURE_PARSE", gate.check_self_assumption, "theorem foo : ∀ (x : Nat, x = x := rfl\n")
        self._expect_gate_fail("FAIL_SIGNATURE_PARSE", gate._parse_binder_group, ("(", "x"))
        self.assertFalse(gate._is_propositional((), set(), set(), set()))
        thms_nv = gate.extract_theorems("theorem nonvacuity_foo (h : 1 = 1) : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_NONVACUITY_MISSING", gate.check_axiom_profile, {"nonvacuity_foo": ()}, thms_nv, "pure_constructive")
        self._expect_gate_fail("FAIL_LEAN_RUN", gate._run_lean_stdin, "def x := 1", ".", "/nonexistent/lean_xyz", 5)
        self._expect_gate_fail("FAIL_LEAN_ERROR", gate._run_lean_stdin, "def x := 1", ".", "/bin/false", 5)
        self._expect_gate_fail("FAIL_AXIOM_REPORT_PARSE", gate._audit_defs_live, "def x : Nat := 1\n", __file__, ["missing_def"], frozenset(), "/bin/true", 5)  # /bin/true emits no nonce sentinel
        with tempfile.TemporaryDirectory() as td:
            p_ok = os.path.join(td, "SpecOk.lean")
            with open(p_ok, "w", encoding="utf-8") as f:
                f.write("def ok : Nat := 1\n")
            self._expect_gate_fail("FAIL_UNKNOWN_PROFILE", gate.audit_lean_spec_module, p_ok, "bad_profile")
            p_ex = os.path.join(td, "SpecEx.lean")
            with open(p_ex, "w", encoding="utf-8") as f:
                f.write("example : 1 = 1 := rfl\n")
            self._expect_gate_fail("FAIL_UNAUDITABLE_DECL", gate.audit_lean_spec_module, p_ex, "pure_constructive")
            p_thm = os.path.join(td, "SpecBadThm.lean")
            with open(p_thm, "w", encoding="utf-8") as f:
                f.write("theorem bad (P : Prop) (h : P) : P := h\n")
            self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.audit_lean_spec_module, p_thm, "pure_constructive")

    def test_ctrl_27_nonvacuity_disjunct_impl_neg_and_loose_overlap(self) -> None:
        for bad_src in (
            "theorem foo (n : Nat) (h : n > 0) : 0 <= n := Nat.zero_le n\ntheorem nonvacuity_foo : 0 <= 1 := by decide\n",
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\ntheorem nonvacuity_foo : MyPred 1 ∨ True := Or.inr trivial\n",
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\ntheorem nonvacuity_foo : MyPred 1 → MyPred 1 := fun x => x\n",
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\ntheorem nonvacuity_foo : ¬ MyPred 1 := by decide\n",
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\ntheorem nonvacuity_foo : MyPred 1 ↔ MyPred 1 := Iff.rfl\n",
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\ntheorem nonvacuity_foo : ∃ x := rfl\n",
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\ntheorem nonvacuity_foo : ∀ x : Nat, ¬ MyPred x := by decide\n",
        ):
            self._expect_gate_fail(
                "FAIL_NONVACUITY_WITNESS",
                gate.check_axiom_profile,
                {"foo": (), "nonvacuity_foo": ()},
                gate.extract_theorems(bad_src),
                "pure_constructive",
            )
        self._expect_gate_fail(
            "FAIL_NONVACUITY_WITNESS",
            gate.check_axiom_profile,
            {"nonvacuity_only": ()},
            gate.extract_theorems("theorem nonvacuity_only : True := trivial\n"),
            "pure_constructive",
        )
        good_src = "theorem foo (n : Nat) (h : n > 0) : 0 <= n := Nat.zero_le n\ntheorem nonvacuity_foo : 1 > 0 := by decide\n"
        self.assertEqual(
            gate.check_axiom_profile(
                {"foo": (), "nonvacuity_foo": ()},
                gate.extract_theorems(good_src),
                "pure_constructive",
            )["status"],
            "PASS",
        )

    def test_ctrl_28_variable_include_prop_alias_and_omit_guards(self) -> None:
        self._expect_gate_fail("FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN", gate.check_self_assumption, "variable (n : Nat)\ntheorem t : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_TYPE_SIG_LOCAL_BINDING", gate.check_self_assumption, "variable (P : Prop) (h : let z := 0; P)\ntheorem t : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN", gate.check_self_assumption, "include h\ntheorem t : 1 = 1 := rfl\n")
        prop_alias_src = "def P1 : Type := Prop\ntheorem t (h : P1) : h -> h := fun x => x\n"
        self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, prop_alias_src)
        self._expect_gate_fail(
            "FAIL_NONVACUITY_MISSING",
            gate.check_axiom_profile,
            {"t": ()},
            gate.extract_theorems(prop_alias_src),
            "pure_constructive",
        )
        omit_end_src = "section S\nomit h end S\ntheorem t : 1 = 1 := rfl\n"
        self.assertEqual(gate.check_self_assumption(omit_end_src)["status"], "PASS")
        self._expect_gate_fail("FAIL_TYPE_SIG_LOCAL_BINDING", gate.check_self_assumption, "structure Bad where\n  x : let z := 0; Nat\ntheorem t : 1 = 1 := rfl\n")
        self._expect_gate_fail("FAIL_TYPE_SIG_LOCAL_BINDING", gate.check_self_assumption, "structure Bad (x : let z := 0; Nat) where\n  y : Nat\ntheorem t : 1 = 1 := rfl\n")

    def test_ctrl_29_prop_struct_ind_allowlist_and_prefix_nonvacuity(self) -> None:
        for decl in (
            "structure BadProp : Prop where\n  h : False\n",
            "inductive BadInd : Prop where\n  | mk : False -> BadInd\n",
            "structure BadSort0 : Sort 0 where\n  h : False\n",
            "structure BadSortU : Sort u where\n  h : False\n",
            "structure BadEmpty : where\n  h : False\n",
        ):
            name = decl.split()[1]
            src_nv = decl + f"theorem vacuous (x : {name}) : 1 = 2 := False.elim x.h\n"
            decl_nv = gate._extract_declarations(src_nv)
            self._expect_gate_fail(
                "FAIL_NONVACUITY_MISSING",
                gate.check_axiom_profile,
                {"vacuous": ()},
                decl_nv["theorems"],
                "pure_constructive",
                decl_nv["data_types"],
            )
            src_sa = decl + f"theorem sa (x : {name}) : {name} := x\n"
            self._expect_gate_fail("FAIL_SELF_ASSUMPTION", gate.check_self_assumption, src_sa)
        for good_decl in (
            "structure GoodType : Type where\n  x : Nat\n",
            "structure GoodTypeU : Type u where\n  x : Nat\n",
        ):
            name = good_decl.split()[1]
            src_ok = good_decl + f"theorem ok (x : {name}) : x = x := rfl\n"
            self.assertEqual(gate.check_self_assumption(src_ok)["status"], "PASS")
            decl_ok = gate._extract_declarations(src_ok)
            self.assertEqual(
                gate.check_axiom_profile(
                    {"ok": ()},
                    decl_ok["theorems"],
                    "pure_constructive",
                    decl_ok["data_types"],
                )["status"],
                "PASS",
            )

        for bad_concl in (
            "Or P True",
            "Not P",
            "Iff P P",
            "And P (Or Q True)",
            "Or (MyPred 1) True",
            "Not (MyPred 1)",
            "Iff (MyPred 1) (MyPred 1)",
            "And (MyPred 1) (Or Q True)",
            "And (MyPred 1) (True ∨ False)",
            "Exists (fun _ => Not (MyPred 1))",
            "Exists (fun _ => And (MyPred 1) (Or Q True))",
            "Exists (fun x)",
            "Exists",
            "∀ x : Nat, ¬ MyPred 1",
            "∀ x : Nat, Or (MyPred 1) True",
            "∀ x : Nat, Iff (MyPred 1) (MyPred 1)",
        ):
            src = (
                "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\n"
                f"theorem nonvacuity_foo : {bad_concl} := trivial\n"
            )
            self._expect_gate_fail(
                "FAIL_NONVACUITY_WITNESS",
                gate.check_axiom_profile,
                {"foo": (), "nonvacuity_foo": ()},
                gate.extract_theorems(src),
                "pure_constructive",
            )
        good_forall = (
            "theorem foo (h : ∀ x : Nat, MyPred x) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\n"
            "theorem nonvacuity_foo : ∀ x : Nat, MyPred x := trivial\n"
        )
        self.assertEqual(
            gate.check_axiom_profile(
                {"foo": (), "nonvacuity_foo": ()},
                gate.extract_theorems(good_forall),
                "pure_constructive",
            )["status"],
            "PASS",
        )
        self._expect_gate_fail("FAIL_NONVACUITY_WITNESS", gate._peel_exists, ("Exists", "fun", "x"))
        self._expect_gate_fail("FAIL_NONVACUITY_WITNESS", gate._peel_exists, ("Exists",))
        self.assertFalse(gate._conj_instantiates_hyp(("0", "<", "1"), ("True",), set()))
        for bad_src in (
            "theorem foo (a b : Nat) (h : a + b > 0) : 0 = 0 := rfl\ntheorem nonvacuity_foo : 1 > 0 := by decide\n",
        ):
            self._expect_gate_fail(
                "FAIL_NONVACUITY_WITNESS",
                gate.check_axiom_profile,
                {"foo": (), "nonvacuity_foo": ()},
                gate.extract_theorems(bad_src),
                "pure_constructive",
            )
        good_prefix = (
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\n"
            "theorem nonvacuity_foo : Exists (fun x => And (MyPred 1) (x > 0)) := ⟨1, trivial, by decide⟩\n"
        )
        self.assertEqual(
            gate.check_axiom_profile(
                {"foo": (), "nonvacuity_foo": ()},
                gate.extract_theorems(good_prefix),
                "pure_constructive",
            )["status"],
            "PASS",
        )

    def test_ctrl_30_low_guards(self) -> None:
        src_l1 = (
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\n"
            "theorem nonvacuity_foo : MyPred 2 := trivial\n"
        )
        self._expect_gate_fail(
            "FAIL_NONVACUITY_WITNESS",
            gate.check_axiom_profile,
            {"foo": (), "nonvacuity_foo": ()},
            gate.extract_theorems(src_l1),
            "pure_constructive",
        )
        with tempfile.TemporaryDirectory() as td:
            pkg = os.path.join(td, "Pkg")
            os.makedirs(pkg)
            with open(os.path.join(td, "Pkg.lean"), "w", encoding="utf-8") as f:
                f.write("def rootId : Nat := 1\n")
            with open(os.path.join(pkg, "Challenge.lean"), "w", encoding="utf-8") as f:
                f.write("def c : Nat := 2\n")
            with open(os.path.join(pkg, "Sub.lean"), "w", encoding="utf-8") as f:
                f.write("import Pkg.Challenge\ndef s : Nat := 3\n")
            manifest = json.dumps({
                "enable_nanoda": True,
                "unpermitted_axiom_hard_error": True,
                "permitted_axioms": ["propext", "Quot.sound"],
                "theorem_names": ["Pkg.t"],
                "challenge_module": "Pkg.Challenge",
                "solution_module": "Pkg",
            })
            self._expect_gate_fail(
                "FAIL_CHALLENGE_IMPORTED",
                gate.check_comparator_manifest,
                manifest,
                True,
                "pure_constructive",
                lean_dir=td,
            )
        src_l3 = (
            "theorem foo (h : 0 < 1) : 0 <= 1 := Nat.zero_le 1\n"
            "theorem nonvacuity_foo : ∀ x : Nat, x > 0 → 0 < 1 := fun _ _ => Nat.zero_lt_one\n"
        )
        self._expect_gate_fail(
            "FAIL_NONVACUITY_WITNESS",
            gate.check_axiom_profile,
            {"foo": (), "nonvacuity_foo": ()},
            gate.extract_theorems(src_l3),
            "pure_constructive",
        )


class TestCrossModelReview140(unittest.TestCase):
    def _expect_gate_fail(self, code: str, fn, *args, **kwargs) -> None:
        with self.assertRaises(gate.GateError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_r5_qualified_forbidden_tokens_rejected(self) -> None:
        for src in (
            "theorem bad : False := _root_.sorryAx _ true\n",
            "theorem bad : False := _root_.Lean.ofReduceBool true rfl\n",
            "theorem bad : False := _root_.Lean.trustCompiler _ true\n",
            "theorem bad : False := Foo.sorryAx _ true\n",
            "theorem bad : False := Lean.ofReduceBool true rfl\n",
            "open Lean\ntheorem bad : False := ofReduceBool true rfl\n",
        ):
            self._expect_gate_fail("FAIL_FORBIDDEN_TOKEN", gate.check_self_assumption, src)

    def test_r5_m2_conjunct_split_hypothesis_rejected(self) -> None:
        self._expect_gate_fail(
            "FAIL_SELF_ASSUMPTION",
            gate.check_self_assumption,
            "theorem t (P Q : Prop) (h : P ∧ Q) : Q ∧ P := And.intro h.2 h.1\n",
        )
        self._expect_gate_fail(
            "FAIL_SELF_ASSUMPTION",
            gate.check_self_assumption,
            "theorem t (P Q R : Prop) (h : P ∧ (Q ∧ R)) : R := h.2.2\n",
        )

    def test_r5_gate_m1_live_harness_generated_not_file_printed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "NoPrint.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("theorem ok : 1 = 1 := rfl\n")  # deliberately no `#print axioms`
            captured: list[str] = []

            def fake_run(*args, **kwargs):
                captured.append(str(kwargs.get("input", "")))
                return subprocess.CompletedProcess(
                    ["lean"], 0, _with_sentinel(captured[-1], "'ok' does not depend on any axioms\n"), ""
                )

            with mock.patch("aletheia.constructive_gate.subprocess.run", side_effect=fake_run):
                res = gate.gate_m1_live(p, "pure_constructive", "/mock/lean")
            self.assertEqual(res["status"], "PASS")
            self.assertTrue(captured)
            self.assertIn("#print axioms ok", captured[0])
            # Harness output missing a declared theorem fails closed.
            with mock.patch(
                "aletheia.constructive_gate.subprocess.run",
                side_effect=lambda *a, **k: subprocess.CompletedProcess(["lean"], 0, _with_sentinel(str(k.get("input", "")), ""), ""),
            ):
                self._expect_gate_fail(
                    "FAIL_MISSING_AXIOM_REPORT", gate.gate_m1_live, p, "pure_constructive", "/mock/lean"
                )

    def test_r5_gate_m1_live_forged_eval_axiom_line_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "Forged.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write(
                    "theorem bad : False := _root_.sorryAx _ true\n"
                    "#eval IO.println \"'bad' does not depend on any axioms\"\n"
                )
            self._expect_gate_fail(
                "FAIL_FORBIDDEN_TOKEN", gate.gate_m1_live, p, "pure_constructive", "/mock/lean"
            )

    def test_live_harness_catches_hidden_classical_choice_if_lean(self) -> None:
        lean_bin = _find_lean_bin()
        if lean_bin is None:
            self.skipTest("lean binary not available")
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "HiddenClassical.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("theorem bad (P : Prop) : P ∨ ¬ P := Classical.em P\n")  # no `#print axioms`
            self._expect_gate_fail(
                "FAIL_CLASSICAL_CHOICE", gate.gate_m1_live, p, "pure_constructive", lean_bin
            )
            p_ok = os.path.join(td, "NoPrintOk.lean")
            with open(p_ok, "w", encoding="utf-8") as f:
                f.write("theorem ok_nat (n : Nat) : n + 0 = n := Nat.add_zero n\n")
            self.assertEqual(gate.gate_m1_live(p_ok, "pure_constructive", lean_bin)["status"], "PASS")

    def test_r5_comparator_cross_root_local_import_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "Pkg"))
            os.makedirs(os.path.join(td, "Other"))
            with open(os.path.join(td, "Pkg.lean"), "w", encoding="utf-8") as f:
                f.write("import Other.Mid\ndef rootId : Nat := 1\n")
            with open(os.path.join(td, "Pkg", "Challenge.lean"), "w", encoding="utf-8") as f:
                f.write("def c : Nat := 2\n")
            with open(os.path.join(td, "Other", "Mid.lean"), "w", encoding="utf-8") as f:
                f.write("import Pkg.Challenge\ndef m : Nat := 3\n")
            manifest = json.dumps({
                "enable_nanoda": True,
                "unpermitted_axiom_hard_error": True,
                "permitted_axioms": ["propext", "Quot.sound"],
                "theorem_names": ["Pkg.t"],
                "challenge_module": "Pkg.Challenge",
                "solution_module": "Pkg",
            })
            self._expect_gate_fail(
                "FAIL_CHALLENGE_IMPORTED",
                gate.check_comparator_manifest,
                manifest, True, "pure_constructive", lean_dir=td,
            )
            # Cross-root local chain without the challenge import (plus an
            # external import with no file under lean_dir) passes.
            with open(os.path.join(td, "Other", "Mid.lean"), "w", encoding="utf-8") as f:
                f.write("import Init.Data.Nat.Basic\ndef m : Nat := 3\n")
            res = gate.check_comparator_manifest(manifest, True, "pure_constructive", lean_dir=td)
            self.assertEqual(res["status"], "PASS")
            self.assertTrue(res["semantic_checks"]["lean_modules_checked"])
            self.assertFalse(res["semantic_checks"]["theorem_coverage_checked"])


class TestR5Review140R2(unittest.TestCase):
    def _expect_gate_fail(self, code: str, fn, *args, **kwargs) -> None:
        with self.assertRaises(gate.GateError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_r5_empty_and_empty_inductive_nonvacuity_bypass_rejected(self) -> None:
        for ty in ("Empty", "PEmpty", "Fin 0", "Unit", "PUnit"):
            src = f"theorem vacuous (x : {ty}) : 1 = 2 := x.elim\n"
            info = gate._extract_declarations(src)
            self._expect_gate_fail(
                "FAIL_NONVACUITY_MISSING",
                gate.check_axiom_profile,
                {"vacuous": ()},
                info["theorems"],
                "pure_constructive",
                info["data_types"],
            )
        for decl, ty in (
            ("structure S : Type where\n  h : False\n", "S"),
            ("structure S2 where\n  h : Empty\n", "S2"),
            ("inductive E1 : Type where\n", "E1"),
            ("inductive E2 : Type where\n  | mk : Empty -> E2\n", "E2"),
            ("def MyEmpty : Type := Empty\n", "MyEmpty"),
        ):
            src = decl + f"theorem vacuous (x : {ty}) : 1 = 2 := False.elim x.h\n"
            info = gate._extract_declarations(src)
            self.assertNotIn(ty, info["data_types"])
            self._expect_gate_fail(
                "FAIL_NONVACUITY_MISSING",
                gate.check_axiom_profile,
                {"vacuous": ()},
                info["theorems"],
                "pure_constructive",
                info["data_types"],
            )
        # Manifestly inhabited structure / inductive still count as data.
        for decl, ty in (
            ("structure GoodS : Type where\n  x : Nat\n", "GoodS"),
            ("inductive GoodI : Type where\n  | mk : Nat -> GoodI\n", "GoodI"),
        ):
            src = decl + f"theorem ok (x : {ty}) : x = x := rfl\n"
            info = gate._extract_declarations(src)
            self.assertIn(ty, info["data_types"])
            self.assertEqual(gate.check_self_assumption(src)["status"], "PASS")
            self.assertEqual(
                gate.check_axiom_profile(
                    {"ok": ()}, info["theorems"], "pure_constructive", info["data_types"]
                )["status"],
                "PASS",
            )

    def test_r5_untyped_def_audited_not_silently_skipped(self) -> None:
        self._expect_gate_fail(
            "FAIL_FORBIDDEN_TOKEN",
            gate.check_self_assumption,
            "def bad := sorryAx\ntheorem t : 1 = 1 := rfl\n",
        )
        src = "def foo (x : Nat) := x + 1\ndef bar := 1\ntheorem t : 1 = 1 := rfl\n"
        info = gate._extract_declarations(src)
        self.assertIn("foo", info["audit_defs"])
        self.assertIn("bar", info["audit_defs"])
        self.assertEqual(gate.check_self_assumption(src)["status"], "PASS")
        self._expect_gate_fail(
            "FAIL_SIGNATURE_PARSE", gate._extract_declarations, "def nope\ntheorem t : 1 = 1 := rfl\n"
        )
        self._expect_gate_fail("FAIL_SIGNATURE_PARSE", gate._extract_declarations, "def f : Nat\n")
        self._expect_gate_fail("FAIL_SIGNATURE_PARSE", gate._extract_declarations, "instance instX\n")

    def test_r5_audit_lean_spec_static_vs_live_distinction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "Spec.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("def d1 : Nat := 1\ntheorem ok : 1 = 1 := rfl\n")
            static_res = gate.audit_lean_spec_module(p, "pure_constructive", None)
            self.assertEqual(static_res["status"], "STATIC_PASS")
            self.assertEqual(static_res["m2_scope"], "static_token_screener")
            self.assertEqual(static_res["axiom_verification_mode"], "static_only")
            self.assertEqual(static_res["live_lean_verified"], False)
            self.assertEqual(static_res["defs_audited"], 0)
            self.assertEqual(static_res["defs_declared"], 1)

            def fake_run(*args, **kwargs):
                inp = str(kwargs.get("input", ""))
                if "#print axioms d1" in inp:
                    out = "'d1' does not depend on any axioms\n"
                else:
                    out = "'ok' does not depend on any axioms\n"
                return subprocess.CompletedProcess(["lean"], 0, _with_sentinel(inp, out), "")

            with mock.patch("aletheia.constructive_gate.subprocess.run", side_effect=fake_run):
                live_res = gate.audit_lean_spec_module(p, "pure_constructive", "/mock/lean")
            self.assertEqual(live_res["status"], "PASS")
            self.assertEqual(live_res["m2_scope"], "static_token_screener")
            self.assertEqual(live_res["axiom_verification_mode"], "live_lean")
            self.assertEqual(live_res["live_lean_verified"], True)
            self.assertEqual(live_res["defs_audited"], 1)

    def test_r5_manifest_size_and_read_io_fail_closed(self) -> None:
        big = " " * (gate.MAX_MANIFEST_BYTES + 1)
        self._expect_gate_fail("FAIL_MANIFEST_TOO_LARGE", gate.loads_strict, big)
        self._expect_gate_fail(
            "FAIL_MANIFEST_TOO_LARGE",
            gate.check_comparator_manifest,
            big, True, "pure_constructive",
        )
        with mock.patch.object(gate.json, "loads", side_effect=RecursionError("deep")):
            self._expect_gate_fail("FAIL_JSON_STRICT", gate.loads_strict, "[]")
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "x.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("theorem t : 1 = 1 := rfl\n")
            with mock.patch.object(gate.os, "fstat", side_effect=OSError("boom")):
                self._expect_gate_fail("FAIL_IO", gate.read_text_strict, p)
            with mock.patch.object(gate.os, "read", side_effect=OSError("boom")):
                self._expect_gate_fail("FAIL_IO", gate.read_text_strict, p)

    def test_r5_bare_false_trivial_nonvacuity_rejected(self) -> None:
        self.assertEqual(gate._is_trivial_nonvacuity_concl(("False",)), True)
        src = (
            "theorem foo (h : MyPred 1) (n : Nat) : n + 1 = 1 + n := Nat.add_comm n 1\n"
            "theorem nonvacuity_foo : False := trivial\n"
        )
        self._expect_gate_fail(
            "FAIL_NONVACUITY_WITNESS",
            gate.check_axiom_profile,
            {"foo": (), "nonvacuity_foo": ()},
            gate.extract_theorems(src),
            "pure_constructive",
        )

    def test_r5_notation_and_macro_tokens_rejected(self) -> None:
        self._expect_gate_fail(
            "FAIL_FORBIDDEN_TOKEN",
            gate.check_self_assumption,
            'notation:50 "⊕" => Nat.add\ntheorem t : 1 = 1 := rfl\n',
        )
        self._expect_gate_fail(
            "FAIL_FORBIDDEN_TOKEN",
            gate.check_self_assumption,
            'macro "sneaky" : term => `(1)\ntheorem t : 1 = 1 := rfl\n',
        )

    def test_strip_own_axiom_prints_preserves_same_line_code(self) -> None:
        src = (
            "def keepBefore : Nat := 1 #print axioms someThm def keepAfter : Nat := 2\n"
            "theorem t : 1 = 1 := rfl\n"
            "#print axioms t\n"
        )
        stripped = gate._strip_own_axiom_prints(src)
        self.assertIn("def keepBefore : Nat := 1", stripped)
        self.assertIn("def keepAfter : Nat := 2", stripped)
        self.assertIn("theorem t : 1 = 1 := rfl", stripped)
        self.assertNotIn("#print", stripped)
        self.assertNotIn("someThm", stripped)

    def test_r5_spoofed_print_cannot_forge_axiom_output(self) -> None:
        # Arbitrary `#print "..."` / `#print <ident>` in audited source is banned.
        for src in (
            "theorem ok : 1 = 1 := rfl\n#print \"'ok' does not depend on any axioms\"\n",
            "theorem ok : 1 = 1 := rfl\n#print ok\n",
        ):
            self._expect_gate_fail("FAIL_FORBIDDEN_TOKEN", gate.check_self_assumption, src)
        # `#print axioms <ident>` remains allowed (and is stripped by harness).
        self.assertEqual(gate.check_self_assumption("theorem ok : 1 = 1 := rfl\n#print axioms ok\n")["m2_scope"], "static_token_screener")
        # Even if stdout contains a forged axiom line before the nonce
        # sentinel, only post-sentinel lines are parsed: forged "no axioms"
        # is ignored and the real post-sentinel Classical.choice fails.
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "Spoof.lean")
            with open(p, "w", encoding="utf-8") as f:
                f.write("theorem bad (P : Prop) : P \u2228 \u00ac P := Classical.em P\n")
            def fake_spoof(*args, **kwargs):
                inp = str(kwargs.get("input", ""))
                forged = "'bad' does not depend on any axioms\n"
                real = "'bad' depends on axioms: [Classical.choice]\n"
                return subprocess.CompletedProcess(["lean"], 0, forged + _with_sentinel(inp, real), "")
            with mock.patch("aletheia.constructive_gate.subprocess.run", side_effect=fake_spoof):
                self._expect_gate_fail("FAIL_CLASSICAL_CHOICE", gate.gate_m1_live, p, "pure_constructive", "/mock/lean")
            # Output with no sentinel at all fails closed.
            with mock.patch("aletheia.constructive_gate.subprocess.run", return_value=subprocess.CompletedProcess(["lean"], 0, "'bad' does not depend on any axioms\n", "")):
                self._expect_gate_fail("FAIL_AXIOM_REPORT_PARSE", gate.gate_m1_live, p, "pure_constructive", "/mock/lean")


if __name__ == "__main__":
    unittest.main(verbosity=2)
