#!/usr/bin/env python3
"""
Unit tests for `aletheia.pctw` (Claim-to-Witness Tomography) and the
`aletheia pctw-check` CLI subcommand.

Python 3 stdlib only. No bare asserts. Same results under
  python3 -I -B tests/test_pctw_tomography.py
  python3 -I -O -B tests/test_pctw_tomography.py
  python3 -I -B -W error tests/test_pctw_tomography.py
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import pctw  # noqa: E402
from aletheia.cli import main as cli_main  # noqa: E402

LEAN = (
    "-- comment with sorry and axiom\n"
    "/- outer /- nested sorry -/ still comment -/\n"
    "theorem one_plus_one : 1 + 1 = 2 := by rfl\n"
    "lemma str_trap : String := \"sorry inside a string\"\n"
)
PY = "import json\nfrom fractions import Fraction\n\ndef main():\n    return 0\n"
DATA = json.dumps({"count": 2, "half": "1/2", "q1": "1/4", "q2": "1/4"}, indent=2, sort_keys=True) + "\n"
README = "# Bundle\n\nHeadline `half: 1/2`.\n"


def _write_bundle(root: Path) -> dict:
    files = {"Proof.lean": LEAN, "verify.py": PY, "data.json": DATA, "README.md": README}
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8")
    witnesses = [
        {"path": rel, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
        for rel, text in sorted(files.items())
    ]
    return {
        "bundle": "unit",
        "witnesses": witnesses,
        "claims": [
            {"claim_id": "c:count", "claim_type": "json_exact", "witness": "data.json", "json_path": "count", "expected": 2},
            {"claim_id": "c:half", "claim_type": "json_fraction", "witness": "data.json", "json_path": "half", "expected": "1/2"},
            {"claim_id": "c:lean", "claim_type": "lean_witness", "witness": "Proof.lean", "theorem_count": 2,
             "theorems": ["one_plus_one", "str_trap"], "pure_init": True},
            {"claim_id": "c:py", "claim_type": "python_witness", "witness": "verify.py", "stdlib_only": True, "deterministic": True},
            {"claim_id": "c:prose", "claim_type": "prose_binding", "witness": "README.md",
             "checks": [{"tag": "half:", "witness": "data.json", "json_path": "half"}]},
            {"claim_id": "c:ident", "claim_type": "rational_identity", "witness": "data.json",
             "lhs": [{"path": "half", "coeff": "1"}],
             "rhs": [{"path": "q1", "coeff": "1"}, {"path": "q2", "coeff": "1"}]},
        ],
    }


def _run_cli(argv: list[str]) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli_main(argv)
    return rc, out.getvalue()


class PctwEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name) / "bundle"
        self.root.mkdir()
        self.manifest = _write_bundle(self.root)

    def tearDown(self) -> None:
        self._td.cleanup()

    def _codes(self) -> set[str]:
        return set(pctw.audit_claim_bundle(self.root, self.manifest)["findings_by_code"])

    def test_clean_bundle_passes(self) -> None:
        rep = pctw.audit_claim_bundle(self.root, self.manifest)
        self.assertTrue(rep["passed"], rep["findings"])
        self.assertEqual(rep["status"], "PASS")
        self.assertEqual(rep["schema"], pctw.SCHEMA_VERSION)
        self.assertEqual(rep["claims_total"], 6)
        self.assertGreater(rep["checks_total"], 0)

    def test_report_is_location_independent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            other = Path(td) / "elsewhere"
            other.mkdir()
            _write_bundle(other)
            a = pctw.audit_claim_bundle(self.root, self.manifest)
            b = pctw.audit_claim_bundle(other, self.manifest)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_sha_mismatch(self) -> None:
        self.manifest["witnesses"][0]["sha256"] = "0" * 64
        self.assertIn("SHA_MISMATCH", self._codes())

    def test_missing_witness(self) -> None:
        (self.root / "verify.py").unlink()
        self.assertIn("MISSING_WITNESS", self._codes())

    def test_path_traversal(self) -> None:
        self.manifest["witnesses"].append({"path": "../escape.txt"})
        self.assertIn("PATH_TRAVERSAL", self._codes())
        self.assertIsNone(pctw._safe_witness_path(self.root, "/etc/passwd"))

    def test_json_value_mismatch(self) -> None:
        self.manifest["claims"][0]["expected"] = 3
        self.assertIn("JSON_VALUE_MISMATCH", self._codes())

    def test_theorem_count_mismatch(self) -> None:
        self.manifest["claims"][2]["theorem_count"] = 3
        self.assertIn("THEOREM_COUNT_MISMATCH", self._codes())

    def test_lean_forbidden_token_in_code(self) -> None:
        with (self.root / "Proof.lean").open("a", encoding="utf-8") as fh:
            fh.write("axiom cheat : False\n")
        self.assertIn("LEAN_FORBIDDEN_TOKEN", self._codes())

    def test_lean_import_violation(self) -> None:
        (self.root / "Proof.lean").write_text("import Mathlib\n" + LEAN, encoding="utf-8")
        self.assertIn("LEAN_IMPORT_VIOLATION", self._codes())

    def test_python_bare_assert(self) -> None:
        (self.root / "verify.py").write_text(PY + "assert True\n", encoding="utf-8")
        self.assertIn("PY_BARE_ASSERT", self._codes())

    def test_python_stdlib_violation(self) -> None:
        (self.root / "verify.py").write_text("import numpy\n" + PY, encoding="utf-8")
        self.assertIn("PY_STDLIB_VIOLATION", self._codes())

    def test_python_nondeterminism(self) -> None:
        (self.root / "verify.py").write_text(PY + "import time\n_ = time.time()\n", encoding="utf-8")
        self.assertIn("PY_NONDETERMINISM", self._codes())

    def test_prose_drift_and_identity_fail(self) -> None:
        (self.root / "README.md").write_text(README.replace("1/2", "2/3"), encoding="utf-8")
        self.assertIn("PROSE_DRIFT", self._codes())
        (self.root / "README.md").write_text(README, encoding="utf-8")
        (self.root / "data.json").write_text(DATA.replace('"q2": "1/4"', '"q2": "1/5"'), encoding="utf-8")
        self.assertIn("RATIONAL_IDENTITY_FAIL", self._codes())

    def test_manifest_invalid_fails_closed(self) -> None:
        for bad in ([], {}, {"claims": "x"}, {"claims": [{"claim_id": "a", "claim_type": "nope"}]},
                    {"claims": [{"claim_id": "a", "claim_type": "lean_witness", "witness": "Proof.lean", "theorem_count": True}]}):
            rep = pctw.audit_claim_bundle(self.root, bad)
            self.assertFalse(rep["passed"], bad)
            self.assertIn("MANIFEST_INVALID", rep["findings_by_code"], bad)

    def test_unreadable_witness_fails_closed(self) -> None:
        (self.root / "data.json").write_bytes(b"\xff\xfe not utf-8")
        self.manifest["witnesses"] = []
        self.assertIn("WITNESS_UNREADABLE", self._codes())

    def test_lean_lexer_ignores_comments_and_strings(self) -> None:
        stripped = pctw.strip_lean_comments(LEAN)
        self.assertNotIn("sorry", stripped)
        self.assertEqual(pctw.lean_theorem_names(stripped), ["one_plus_one", "str_trap"])
        self.assertEqual(pctw.lean_imports(pctw.strip_lean_comments("import Init.Data\n-- import Mathlib\n")), ["Init.Data"])

    def test_fraction_and_json_helpers(self) -> None:
        self.assertEqual(pctw.to_fraction("1/3"), Fraction(1, 3))
        self.assertEqual(pctw.to_fraction(4), Fraction(4))
        self.assertEqual(pctw.resolve_json_path({"a": [{"b": 5}]}, "a[0].b"), 5)
        self.assertTrue(pctw.json_exact_equal(1, 1))
        self.assertFalse(pctw.json_exact_equal(True, 1))


class PctwCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        base = Path(self._td.name)
        self.root = base / "bundle"
        self.root.mkdir()
        self.manifest = _write_bundle(self.root)
        self.mpath = base / "manifest.json"
        self.mpath.write_text(json.dumps(self.manifest), encoding="utf-8")

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_cli_pass_json_exit_zero(self) -> None:
        rc, out = _run_cli(["pctw-check", str(self.root), "--manifest", str(self.mpath), "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["findings"], [])

    def test_cli_fail_json_exit_one(self) -> None:
        (self.root / "README.md").write_text(README.replace("1/2", "9/10"), encoding="utf-8")
        rc, out = _run_cli(["pctw-check", str(self.root), "--manifest", str(self.mpath), "--json"])
        self.assertEqual(rc, 1)
        payload = json.loads(out)
        self.assertEqual(payload["status"], "FAIL")
        self.assertIn("PROSE_DRIFT", payload["findings_by_code"])

    def test_cli_text_mode_lists_findings(self) -> None:
        (self.root / "verify.py").unlink()
        rc, out = _run_cli(["pctw-check", str(self.root), "--manifest", str(self.mpath)])
        self.assertEqual(rc, 1)
        self.assertIn("status=FAIL", out)
        self.assertIn("MISSING_WITNESS", out)

    def test_cli_missing_bundle_dir_exit_two(self) -> None:
        rc, out = _run_cli(["pctw-check", str(self.root / "nope"), "--manifest", str(self.mpath), "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(out)["code"], "PCTW_BUNDLE_NOT_DIR")

    def test_cli_float_manifest_rejected(self) -> None:
        self.mpath.write_text('{"claims": [], "witnesses": [], "x": 0.5}', encoding="utf-8")
        rc, out = _run_cli(["pctw-check", str(self.root), "--manifest", str(self.mpath), "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(out)["status"], "ERROR")


if __name__ == "__main__":
    unittest.main()
