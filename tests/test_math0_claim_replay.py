"""Offline controls for the Math0 study. Mock tool output only tests the protocol."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studies.math0_claim_replay import replay


class TestMath0ClaimReplay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.claims = self.root / "claims.json"
        self.data = json.loads(replay.CLAIMS.read_bytes())
        self.rows = self.data["claims"]

    def refuse(self, reason, source=replay.SOURCE):
        self.claims.write_text(json.dumps(self.data), encoding="utf-8")
        with patch.object(subprocess, "run") as run:
            result = replay.check(self.claims, source, lean_bin=self.root)
            run.assert_not_called()
        self.assertEqual(result["static_binding"], "failed")
        self.assertEqual(result["kernel_replay"], "not_run")
        self.assertIn(reason, result["error"])

    def test_static_does_not_imply_replay_or_entailment(self):
        with patch.object(subprocess, "run") as run:
            result = replay.check()
            run.assert_not_called()
        self.assertEqual(result["static_binding"], "matched")
        self.assertEqual(result["kernel_replay"], "not_run")
        self.assertEqual(result["prose_entailment"], "not_assessed")
        self.assertEqual(len(result["claim_ids"]), 4)
        self.assertNotIn("axioms", result)

    def test_semantic_mismatch_with_real_statement_witness_and_hash(self):
        # Retain the parallel decrease claim, substitute the genuine series increase evidence.
        row = self.rows["parallel_left"]
        self.rows["parallel_left"] = dict(self.rows["series_left"], claim=row["claim"])
        self.refuse("parallel_left: statement mismatch")

    def test_matching_ledger_and_target_name_still_need_the_right_source_span(self):
        # Simulate a maintenance mistake when updating both the ledger and target map.
        self.rows["parallel_left"]["witness"] = self.rows["series_left"]["witness"]
        with patch.dict(replay.TARGETS, parallel_left=("series_gt_left", 142, 149)):
            self.refuse("parallel_left: unexpected source declaration")

    def test_real_weaker_bound_and_weakened_prose(self):
        lines = replay.SOURCE.read_bytes().splitlines(keepends=True)
        row = self.rows["parallel_left"]
        strong = row.copy()
        row.update(statement="theorem parallel_le_left (a b : PosRat) : PosRat.le (parallel a b) a",
                   witness="SeriesParallelResistance.parallel_le_left",
                   declaration_sha256=sha256(b"".join(lines[161:163])).hexdigest())
        self.assertEqual(lines[161], (row["statement"] + " :=\n").encode())
        self.refuse("parallel_left: statement mismatch")
        row.update(strong, claim="Adding an OR-branch NEVER increases effective resistance (left view).")
        self.refuse("parallel_left: claim mismatch")

    def test_every_field_is_bound(self):
        for key, row in self.rows.items():
            for field, value in row.items():
                with self.subTest(key=key, field=field):
                    row[field] = "unbound"
                    self.refuse(f"{key}: {field} mismatch")
                    row[field] = value

    def test_rehashing_a_changed_definition_cannot_repin_the_source(self):
        altered = replay.SOURCE.read_bytes().replace(b"a.num * b.den < b.num * a.den",
                                                     b"a.num * b.den <= b.num * a.den")
        source = self.root / "altered.lean"
        source.write_bytes(altered)
        self.data["source_sha256"] = sha256(altered).hexdigest()
        self.refuse("Math0 source digest mismatch", source)

    def test_closed_schema_and_claim_set(self):
        self.data["source_url"] += "/other"
        self.refuse("provenance")
        self.data["source_url"] = replay.PROVENANCE["source_url"]
        self.rows["series_left"]["kernel_replay"] = "passed"
        self.refuse("unexpected claim fields")
        self.rows.pop("series_left")
        self.refuse("four frozen claim IDs")
        self.data["claims"] = []
        self.refuse("four frozen claim IDs")

    def test_bad_files_and_duplicate_keys(self):
        self.claims.symlink_to(replay.CLAIMS)
        self.assertIn("SYMLINK", replay.check(self.claims)["error"])
        self.assertIn("FILE_NOT_FOUND", replay.check(source=self.root / "absent")["error"])
        invalid = self.root / "invalid"
        ledger = replay.CLAIMS.read_bytes()
        for data in (b"\xff", b" " * 16385, b'{"schema":"math0.resistance.v1",' + ledger[1:]):
            invalid.write_bytes(data)
            self.assertEqual(replay.check(invalid)["static_binding"], "failed")

    def test_requested_replay_never_falls_back_to_static(self):
        cmd = [sys.executable, "-I", "-B", replay.__file__, "--lean-bin", str(self.root)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["static_binding"], "matched")
        self.assertEqual(result["kernel_replay"], "failed")
        with patch.object(subprocess, "run") as run:
            self.assertIn("absolute", replay.check(lean_bin=Path(""))["error"])
            with patch.object(replay, "CHALLENGE", replay.CLAIMS):
                self.assertIn("challenge digest", replay.check(lean_bin=self.root)["error"])
            run.assert_not_called()

    def test_replay_requires_clean_build_complete_axioms_and_fresh_checker(self):
        def response(stdout="", rc=0):
            return subprocess.CompletedProcess([], rc, stdout, "")

        version = response("Lean (version 4.36.0, test)\n")
        axioms = "".join(f"'Math0Replay.{key}' depends on axioms: [propext]\n" for key in self.rows)
        receipt = "replaying Math0Replay with --fresh\n"
        build = [version, response()]
        compiled = [*build, response(axioms)]
        cases = [
            [response("Lean (version 4.36.01, test)")],
            [version, response(rc=1)],
            [version, response("warning: unexpected diagnostics")],
            [version, subprocess.CompletedProcess([], 0, "", "unexpected stderr")],
            [*build, response(axioms.replace("propext", "sorryAx"))],
            [*build, response(axioms + axioms)],
            [*build, response("")],
            [*compiled, response(receipt, rc=1)],
            [*compiled, response("")],
            [*compiled, subprocess.TimeoutExpired("leanchecker", 1)],
        ]
        for i, replies in enumerate(cases):
            with self.subTest(case=i), patch.object(subprocess, "run", side_effect=replies):
                result = replay.check(lean_bin=self.root)
                self.assertEqual(result["kernel_replay"], "failed")
                self.assertIn("error", result)
                self.assertNotIn("axioms", result)
        with patch.object(subprocess, "run", side_effect=[*compiled, response(receipt)]) as run:
            result = replay.check(lean_bin=self.root)
            self.assertEqual(result["kernel_replay"], "passed")
            self.assertEqual(result["prose_entailment"], "not_assessed")
            self.assertEqual(run.call_args.args[0], [str(self.root / "leanchecker"),
                                                    "--fresh", "--verbose", "Math0Replay"])


if __name__ == "__main__":
    unittest.main()
