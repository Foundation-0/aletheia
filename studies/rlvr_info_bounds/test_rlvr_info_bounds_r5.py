#!/usr/bin/env python3
"""Standalone adversarial R5 and unit test runner for studies/rlvr_info_bounds."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

STUDY_DIR = Path(__file__).resolve().parent
if str(STUDY_DIR) not in sys.path:
    sys.path.insert(0, str(STUDY_DIR))

import verify_rlvr_info_bounds as vmod  # noqa: E402


class TestRLVRInfoBoundsCertificate(unittest.TestCase):
    def test_verifier_unit_and_r5_suite(self) -> None:
        inner = unittest.defaultTestLoader.loadTestsFromTestCase(vmod.TestRLVRInfoBoundsExact)
        res = unittest.TextTestRunner(verbosity=0, stream=sys.stdout).run(inner)
        self.assertTrue(res.wasSuccessful())

    def test_certificate_and_static_lean_parity(self) -> None:
        cert = vmod.loads_strict_json(STUDY_DIR.joinpath("rlvr_info_bounds_certificate.json").read_text(encoding="utf-8"))
        self.assertTrue(cert["overall_pass"])
        self.assertEqual(cert["part_a_lean_436"]["public_theorems"], 20)
        self.assertEqual(cert["part_a_lean_436"]["axiom_audit"]["zero_axiom_theorems"], 20)
        self.assertEqual(cert["r5_adversarial_suite"]["killed"], 20)
        static_payload = vmod.build_verdict_payload(STUDY_DIR, run_live_lean=False)
        self.assertTrue(static_payload["overall_pass"])
        self.assertEqual(static_payload["r5_adversarial_suite"]["killed"], 20)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRLVRInfoBoundsCertificate)
    result = unittest.TextTestRunner(verbosity=1, stream=sys.stdout).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
