"""Regression checks for both command lines and the native fingerprint engine."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from aletheia import alg_sieve as sieve

FIXTURE = Path(__file__).parent / "fixtures" / "alg_sieve.json"


class SieveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        env = patch.dict(os.environ, XDG_CACHE_HOME=tmp.name)
        env.start()
        cls.addClassCleanup(env.stop)
        cls.binary = sieve.compile_binary()
        cls.data = json.loads(FIXTURE.read_bytes())
        cls.packet = sieve.run_sieve(FIXTURE, perms=200)

    def test_builds(self):
        self.assertNotEqual(self.binary, sieve.compile_binary(asan=True))
        self.assertEqual(self.binary, sieve.compile_binary())
        for asan in (True, False):
            summary = sieve.self_test(asan).splitlines()[-1]
            self.assertRegex(summary, r"self-test: (\d+)/\1 PASS")
            self.assertGreaterEqual(int(summary.split()[1].split("/")[0]), 36)

    def test_parity(self):
        runs = []
        for asan in (True, False):
            dst = self.root / "parity.json"
            proc = subprocess.run([sieve.compile_binary(asan=asan), FIXTURE, dst],
                                  check=True, capture_output=True)
            self.assertEqual(proc.stderr, b"")
            runs.append((proc.stdout, hashlib.sha256(dst.read_bytes()).digest()))
        self.assertEqual(*runs)

    def test_fingerprints(self):
        objects = {o["id"]: o for o in self.packet["source_objects"]}
        c7, other = objects["c7"], objects["biruni_nonagon"]
        self.assertEqual((c7["discriminant"], c7["ramified_primes"]), (49, [7]))
        self.assertEqual((other["discriminant"], other["ramified_primes"]), (81, [3]))
        self.assertTrue(c7["disc_is_square"])
        self.assertFalse(objects["s3"]["disc_is_square"])
        self.assertTrue(objects["zero"]["double_root_zero"])
        self.assertIsNone(objects["zero"]["root_ratio"])
        self.assertEqual(objects["other"]["root_ratio"], {"numerator": 3, "denominator": 2})
        self.assertTrue(objects["cusp"]["disc_is_zero"])
        walsh = objects["walsh_h4"]
        self.assertEqual(walsh["polynomial"], [16, 0, -8, 0, 1])
        self.assertTrue(walsh["gcd_splits_linearly"])
        self.assertEqual(walsh["deg_gcd"], 2)
        self.assertEqual(objects["shen_kuo"]["fp_period"]["3"], 9)
        self.assertEqual(objects["cube"]["fp_period"]["3"], 3)
        self.assertEqual(objects["shen_kuo"]["fp_diff_order"]["2"], 4)
        self.assertEqual(len(objects["cube"]["bm_deg"]), 6)

    def test_score(self):
        pairs = {(q["source_id"], q["target_id"]): q for q in self.packet["pairs_by_score"]}
        for source, target in [("biruni_nonagon", "c7"), ("shen_kuo", "cube"), ("other", "cusp")]:
            self.assertLess(pairs[source, target]["score"], pairs[target, target]["score"])
        self.assertTrue(pairs["other", "cusp"]["affine_collapsed_cusp"])
        self.assertEqual(pairs["other", "cusp"]["class"], "none")

    def test_legacy(self):
        legacy = dict(historical_objects=self.data["source_objects"],
                      modern_objects=self.data["target_objects"])
        self.assertEqual(sieve.run_sieve(legacy, perms=200), self.packet)

    def test_cli(self):
        dst = self.root / "output.json"
        cmd = [sys.executable, "-B", "-m", "aletheia", "alg-sieve"]
        subprocess.run([*cmd, "--input", FIXTURE, "--json-out", dst, "--seed", "90",
                        "--perms", "57", "--alpha", "0.1", "--asan"], check=True, capture_output=True)
        data = json.loads(dst.read_bytes())
        self.assertEqual(data["schema"], "aletheia.alg_sieve_result.v1")
        self.assertEqual(data["null"]["B"], 57)
        self.assertEqual(data["null"]["seed"], "0x5A")
        self.assertEqual(data["holm_significant"]["alpha"], "1/10")
        self.assertIn(b"PASS", subprocess.check_output([*cmd, "--self-test"]))
        self.assertEqual(Path(subprocess.check_output([*cmd, "--compile-only"], text=True).strip()),
                         self.binary)

    def test_invalid(self):
        bad = [dict(kind="poly", coeffs=c) for c in ([1], [1, 0], [1]*14, [True, 1], [1, 2**63])]
        bad += [dict(kind="sym_matrix", dim=d, entries=[1, 2, 3, 1]) for d in (0, 9, 2, True)]
        bad += [dict(kind="sequence", terms=t) for t in ([1, 2, 3], "1234", [0, 1, None, 2])]
        src, dst = self.root / "bad", self.root / "no-result"
        cases = [json.dumps(dict(self.data, source_objects=[dict(id="x", **obj)])).encode()
                 for obj in bad]
        cases += [b"{", b'{"a":1,"a":2}', FIXTURE.read_bytes() + b"junk",
                  FIXTURE.read_bytes().replace(b'"c7"', b'"\xff"')]
        for raw in cases:
            with self.subTest(raw=raw[:80]):
                src.write_bytes(raw)
                with self.assertRaises(ValueError):
                    sieve.run_sieve(src)
                proc = subprocess.run([self.binary, src, dst], capture_output=True)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(b"fatal", proc.stderr)
                self.assertFalse(dst.exists())
