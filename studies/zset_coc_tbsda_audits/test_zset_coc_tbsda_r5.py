#!/usr/bin/env python3
"""Adversarial R5 and boundary unit tests for studies/zset_coc_tbsda_audits."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

STUDY_DIR = Path(__file__).resolve().parent
if str(STUDY_DIR) not in sys.path:
    sys.path.insert(0, str(STUDY_DIR))

import verify_zset_coc_tbsda as vz  # noqa: E402


class TestZSetCoCTBSDAAuditsR5(unittest.TestCase):
    def assertFailsCode(self, code: str, fn) -> None:
        with self.assertRaises(vz.AuditVerificationError) as ctx:
            fn()
        self.assertEqual(ctx.exception.code, code)

    def test_ast_hygiene_self_and_verifier(self) -> None:
        for fname in ("verify_zset_coc_tbsda.py", "test_zset_coc_tbsda_r5.py"):
            counts = vz.scan_python_ast_hygiene(STUDY_DIR.joinpath(fname))
            self.assertEqual(counts, {
                "float_nodes": 0,
                "div_nodes": 0,
                "pow_nodes": 0,
                "assert_nodes": 0,
                "banned_imports": 0,
                "host_path_leaks": 0,
            })

    def test_all_four_pillars_and_20_r5_controls(self) -> None:
        cert = vz.build_certificate_payload()
        self.assertTrue(cert["overall_pass"])
        self.assertEqual(cert["pillar1_zset_and_fk"]["transactions_verified"], 120)
        self.assertEqual(cert["pillar2_coc_and_welford"]["coc_total_cases"], 220)
        self.assertEqual(cert["pillar2_coc_and_welford"]["coc_proved"], 56)
        self.assertEqual(cert["pillar2_coc_and_welford"]["coc_not_proved"], 114)
        self.assertEqual(cert["pillar2_coc_and_welford"]["coc_inconclusive"], 50)
        self.assertEqual(cert["pillar3_tbsda_counterterm"]["final_residual_q"], "-4/51")
        self.assertEqual(cert["pillar4_ldlt_bf16_freivalds"]["h_exact_det_q"], "1795/65536")
        self.assertEqual(cert["pillar4_ldlt_bf16_freivalds"]["h_bf16_det_q"], "-1/4096")
        self.assertEqual(cert["r5_adversarial_suite"]["killed"], 20)
        self.assertTrue(all(c["killed"] for c in cert["r5_adversarial_suite"]["controls"]))

    def test_negative_boundaries(self) -> None:
        self.assertFailsCode("ZERO_DIVISOR", lambda: vz.q_div(vz.ONE, vz.ZERO))
        self.assertFailsCode("JSON_FLOAT_FORBIDDEN", lambda: vz.loads_strict_json('{"x": 1.25}'))
        self.assertFailsCode("JSON_DUP_KEY", lambda: vz.loads_strict_json('{"a": 1, "a": 2}'))
        self.assertFailsCode("CR_FORBIDDEN", lambda: vz.loads_strict_json('{"a": 1}' + chr(13)))
        self.assertFailsCode("TBSDA_RESIDUAL", lambda: vz.verify_tbsda_cutoff_counterterm(counterterm_q=vz.ZERO))
        self.assertFailsCode("TBSDA_RESIDUAL", lambda: vz.verify_tbsda_cutoff_counterterm(counterterm_q=Fraction(-1, 3)))
        self.assertFalse(vz.ldlt_spd_guard([[vz.ONE, vz.TWO], [vz.TWO, Fraction(4, 1)]]))
        self.assertTrue(vz.fk_is_ambiguous("label_id", [100, 200]))
        self.assertTrue(vz.fk_is_ambiguous("code", [1, 2, 3]))
        self.assertFalse(vz.fk_is_ambiguous("account_id", [100, 200]))

    def test_disk_certificate_and_tamper_detection(self) -> None:
        cert = vz.check_outputs(STUDY_DIR)
        self.assertTrue(cert["overall_pass"])
        with tempfile.TemporaryDirectory(prefix="zset_coc_tbsda_r5_") as td:
            tp = Path(td)
            self.assertFailsCode("MISSING_CERT", lambda: vz.check_outputs(tp))
            vz.write_outputs(tp)
            vz.check_outputs(tp)
            tp.joinpath(vz.CERT_FILENAME).write_text('{"overall_pass": false}\n', encoding="utf-8")
            self.assertFailsCode("CERTIFICATE_PARITY", lambda: vz.check_outputs(tp))
            shutil.copy2(STUDY_DIR.joinpath(vz.CERT_FILENAME), tp.joinpath(vz.CERT_FILENAME))
            tp.joinpath(vz.REPORT_FILENAME).write_text("tampered\n", encoding="utf-8")
            self.assertFailsCode("REPORT_PARITY", lambda: vz.check_outputs(tp))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestZSetCoCTBSDAAuditsR5)
    result = unittest.TextTestRunner(verbosity=1, stream=sys.stdout).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
