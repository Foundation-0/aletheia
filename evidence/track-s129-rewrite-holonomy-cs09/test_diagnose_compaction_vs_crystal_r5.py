#!/usr/bin/env python3
"""Assertion-free R5 negative-control & tamper-refusal test suite for
`diagnose_compaction_vs_crystal.py` (Track S129 Coordinator vs Mind Crystal Diagnostic).
"""

from __future__ import annotations

import copy
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diagnose_compaction_vs_crystal as diag

RECEIPT_PATH = HERE / "s129_coordinator_vs_crystal_results.json"


def _resign(obj: dict) -> dict:
    out = copy.deepcopy(obj)
    canon = json.dumps(out["payload"], sort_keys=True, separators=(",", ":")).encode("utf-8")
    out["result_sha256"] = hashlib.sha256(canon).hexdigest()
    return out


class TestDiagnoseCompactionVsCrystalR5(unittest.TestCase):
    def test_01_sealed_receipt_passes_offline(self) -> None:
        res = diag.verify_sealed_receipt(RECEIPT_PATH)
        self.assertEqual(res["status"], "PASS")
        self.assertTrue(res["selftest_ok"])
        self.assertGreaterEqual(res["n_checkpoints"], 90)
        self.assertEqual(res["regime_label"], "SURFACE_STABLE_SYMBOLIC_EVAPORATION")

    def test_02_exact_q_primitives_and_boundaries(self) -> None:
        self.assertEqual(diag.exact_jaccard_distance_q(frozenset(), frozenset()), Fraction(0))
        self.assertEqual(
            diag.exact_jaccard_distance_q(frozenset({"abc", "bcd"}), frozenset({"bcd", "cde"})),
            Fraction(2, 3),
        )
        curve = diag.compute_survival_curve_q(
            [frozenset({"S129", "AUDIT-001"}), frozenset({"S129"}), frozenset({"S129", "S20d"})],
            lags=(1, 2),
        )
        self.assertEqual(curve["lag_1"]["fraction_q"], "2/3")
        self.assertEqual(curve["lag_2"]["fraction_q"], "1/2")
        # Boundary exact lengths: 2 steps for survival, 4 points for trend, perm_b=100, 1 diff
        c2 = diag.compute_survival_curve_q([frozenset({"S1"}), frozenset({"S1"})], lags=(1,))
        self.assertEqual(c2["lag_1"]["fraction_q"], "1/1")
        tr = diag.temporal_trend_permutation_p([0.0, 0.1, 0.2, 0.3], perm_b=100, seed=1)
        self.assertEqual(tr["perm_b"], 100)
        sf = diag.paired_sign_flip_p_value([1.0], perm_b=100, seed=1)
        self.assertEqual(sf["n_pairs"], 1)

    def test_03_tampered_receipts_refused(self) -> None:
        orig = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="s129_diag_r5_") as td:
            tdir = Path(td)

            # Missing & symlink refusal
            with self.assertRaises(diag.DiagnosticError):
                diag.verify_sealed_receipt(tdir / "missing.json")
            sym = tdir / "sym.json"
            sym.symlink_to(RECEIPT_PATH)
            with self.assertRaises(diag.DiagnosticError):
                diag.verify_sealed_receipt(sym)

            # CRLF refusal
            p_crlf = tdir / "crlf.json"
            p_crlf.write_bytes(RECEIPT_PATH.read_bytes().replace(b"\n", b"\r\n"))
            with self.assertRaises(diag.DiagnosticError) as ctx:
                diag.verify_sealed_receipt(p_crlf)
            self.assertEqual(ctx.exception.code, "CRLF_FORBIDDEN")

            # Non-dict root & extra keys & bad sha format & bad sha mismatch
            cases: list[tuple[object, str]] = [
                ([], "BAD_RECEIPT_ROOT"),
                ({"payload": orig["payload"], "result_sha256": orig["result_sha256"], "extra": 1}, "BAD_RECEIPT_KEYS"),
                ({"payload": orig["payload"], "result_sha256": "XYZ"}, "BAD_SHA_FMT"),
                ({"payload": [], "result_sha256": "0" * 64}, "BAD_PAYLOAD"),
                ({"payload": orig["payload"], "result_sha256": "0" * 64}, "SHA_MISMATCH"),
            ]
            for idx, (doc, exp_code) in enumerate(cases):
                fp = tdir / f"bad_{idx}.json"
                fp.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaises(diag.DiagnosticError) as ctx:
                    diag.verify_sealed_receipt(fp)
                self.assertEqual(ctx.exception.code, exp_code)

            # Re-signed semantic tampers
            def _check_tamper(mutator, exp_code: str, tag: str) -> None:
                m = copy.deepcopy(orig)
                mutator(m["payload"])
                fp = tdir / f"t_{tag}.json"
                fp.write_text(json.dumps(_resign(m)), encoding="utf-8")
                with self.assertRaises(diag.DiagnosticError) as ctx:
                    diag.verify_sealed_receipt(fp)
                self.assertEqual(ctx.exception.code, exp_code)

            _check_tamper(lambda p: p.__setitem__("schema_version", "wrong"), "BAD_SCHEMA", "schema")
            _check_tamper(lambda p: p["provenance"].__setitem__("privacy_sanitized", False), "NOT_SANITIZED", "priv")
            _check_tamper(lambda p: p["provenance"].__setitem__("perm_b", 999), "BAD_PERM_B", "permb")
            _check_tamper(lambda p: p["symbolic_evaporation"].__setitem__("lag1_id_over_latex_ratio_q", "999/1"), "RATIO_IDENTITY_MISMATCH", "ratio")
            _check_tamper(lambda p: p["crystal_comparison"].__setitem__("latex_density_gain_q", "999/1"), "DENSITY_GAIN_MISMATCH", "gain")
            _check_tamper(lambda p: p["crystal_comparison"].__setitem__("crystal_bytes", 100), "CRYSTAL_DENSITY_MISMATCH", "cbytes")
            _check_tamper(
                lambda p: p["symbolic_evaporation"]["paired_id_gt_latex_sign_flip"].__setitem__("p_value_q", "1/999999"),
                "PVAL_BELOW_FLOOR",
                "pfloor",
            )
            _check_tamper(
                lambda p: p["symbolic_evaporation"]["paired_id_gt_latex_sign_flip"].__setitem__("p_value_q", "5/4001"),
                "PVAL_FORMULA_MISMATCH",
                "pform",
            )
            _check_tamper(
                lambda p: p["symbolic_evaporation"]["survival_curves"]["identifiers"]["lag_1"].__setitem__("fraction_q", "1/0"),
                "BAD_ID_L1",
                "zero_den",
            )
            _check_tamper(
                lambda p: p["symbolic_evaporation"]["survival_curves"]["identifiers"]["lag_1"].__setitem__("fraction_q", "1/2/3"),
                "BAD_ID_L1",
                "three_parts",
            )
            _check_tamper(
                lambda p: p["symbolic_evaporation"]["survival_curves"]["identifiers"]["lag_1"].__setitem__("fraction_q", "not_a_frac"),
                "BAD_ID_L1",
                "bad_frac",
            )

    def test_04_bad_inputs_and_loader_fail_closed(self) -> None:
        crystal = "X" * 32
        with self.assertRaises(diag.DiagnosticError):
            diag.analyze_compaction_vs_crystal(["a"] * 5, crystal)
        with self.assertRaises(diag.DiagnosticError):
            diag.analyze_compaction_vs_crystal(["a"] * 6, "short")
        with self.assertRaises(diag.DiagnosticError):
            diag.analyze_compaction_vs_crystal(["a"] * 6, crystal, perm_b=99)
        with self.assertRaises(diag.DiagnosticError):
            diag.compute_survival_curve_q([frozenset()], lags=(1,))
        with self.assertRaises(diag.DiagnosticError):
            diag.paired_sign_flip_p_value([], perm_b=100, seed=1)
        with self.assertRaises(diag.DiagnosticError):
            diag.paired_sign_flip_p_value([1.0], perm_b=True, seed=1)  # type: ignore[arg-type]
        with self.assertRaises(diag.DiagnosticError):
            diag.temporal_trend_permutation_p([0.1, 0.2, 0.3], perm_b=100, seed=1)
        with self.assertRaises(diag.DiagnosticError):
            diag.temporal_trend_permutation_p([0.1, 0.2, 0.3, 0.4], perm_b=99, seed=1)
        with self.assertRaises(diag.DiagnosticError):
            diag.exact_jaccard_distance_q(["not_a_set"], frozenset())  # type: ignore[arg-type]
        for fn in (diag.tokenize_words, diag.extract_identifiers, diag.extract_latex_equations, diag.extract_code_relations):
            with self.assertRaises(diag.DiagnosticError):
                fn(123)  # type: ignore[arg-type]

        with tempfile.TemporaryDirectory(prefix="s129_load_") as td:
            tdir = Path(td)
            with self.assertRaises(diag.DiagnosticError):
                diag.load_checkpoints_from_transcript(tdir / "absent.jsonl")
            # Too few checkpoints (5 < 6)
            j5 = tdir / "five.jsonl"
            j5.write_text(
                "\n".join(json.dumps({"type": "CHECKPOINT", "step_index": i, "created_at": "2026-12-06T00:00:00Z", "content": "S129 " + "x" * 120}) for i in range(5)) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(diag.DiagnosticError):
                diag.load_checkpoints_from_transcript(j5)
            # Exactly 6 checkpoints succeeds
            j6 = tdir / "six.jsonl"
            j6.write_text(
                "\n".join(
                    json.dumps(
                        {
                            "type": "CHECKPOINT",
                            "step_index": i,
                            "created_at": "2026-12-06T00:00:00Z",
                            "content": f"Checkpoint {i} S129 AUDIT-001 log alpha_{i} beta_{i} gamma_{i} delta_{i} $x_{i} = {i+1}/{i+2}$ " + "w" * 80,
                        }
                    )
                    for i in range(6)
                )
                + "\n",
                encoding="utf-8",
            )
            texts, metas = diag.load_checkpoints_from_transcript(j6)
            self.assertEqual(len(texts), 6)
            self.assertEqual(len(metas), 6)
            # Exact boundary crystal length 32 + CLI --selftest / --check / missing args
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(diag.main(["--selftest"]), 0)
            self.assertTrue(json.loads(buf.getvalue())["selftest_ok"])
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                self.assertEqual(diag.main(["--check", str(RECEIPT_PATH)]), 0)
            self.assertEqual(json.loads(buf2.getvalue())["status"], "PASS")
            with self.assertRaises(diag.DiagnosticError):
                diag.main([])

    def test_05_synthetic_two_regime_selftest(self) -> None:
        st = diag.run_synthetic_two_regime_selftest()
        self.assertTrue(st["selftest_ok"])
        self.assertEqual(st["rolling_control_regime"], "SURFACE_STABLE_SYMBOLIC_EVAPORATION")
        self.assertEqual(st["p2_trap_exact_cycles"], 6)

        # Direct refusal checks on _parse_frac & _check_selftest_outcomes
        with self.assertRaises(diag.DiagnosticError):
            diag._parse_frac(123, "BAD")
        with self.assertRaises(diag.DiagnosticError):
            diag._parse_frac("a/b", "BAD")

        good_evap = {
            "symbolic_evaporation": {
                "survival_curves": {
                    "identifiers": {"lag_1": {"fraction_q": "1/1"}},
                    "latex_equations": {"lag_1": {"fraction_q": "0/1"}},
                }
            },
            "two_regime_verdict": {"regime_label": "SURFACE_STABLE_SYMBOLIC_EVAPORATION"},
        }
        good_trap = {
            "s129_trajectory": {"lag_markov_stats": {"p_2": {"exact_cycles": 6}}},
            "two_regime_verdict": {"naive_zlib_or_p2_trap_triggered": True},
        }
        diag._check_selftest_outcomes(good_evap, good_trap)

        b1 = copy.deepcopy(good_evap)
        b1["symbolic_evaporation"]["survival_curves"]["identifiers"]["lag_1"]["fraction_q"] = "1/2"
        with self.assertRaises(diag.DiagnosticError):
            diag._check_selftest_outcomes(b1, good_trap)

        b2 = copy.deepcopy(good_evap)
        b2["symbolic_evaporation"]["survival_curves"]["latex_equations"]["lag_1"]["fraction_q"] = "1/2"
        with self.assertRaises(diag.DiagnosticError):
            diag._check_selftest_outcomes(b2, good_trap)

        b3 = copy.deepcopy(good_evap)
        b3["two_regime_verdict"]["regime_label"] = "OTHER"
        with self.assertRaises(diag.DiagnosticError):
            diag._check_selftest_outcomes(b3, good_trap)

        b4 = copy.deepcopy(good_trap)
        b4["s129_trajectory"]["lag_markov_stats"]["p_2"]["exact_cycles"] = 5
        with self.assertRaises(diag.DiagnosticError):
            diag._check_selftest_outcomes(good_evap, b4)

        b5 = copy.deepcopy(good_trap)
        b5["two_regime_verdict"]["naive_zlib_or_p2_trap_triggered"] = False
        with self.assertRaises(diag.DiagnosticError):
            diag._check_selftest_outcomes(good_evap, b5)


if __name__ == "__main__":
    unittest.main()
