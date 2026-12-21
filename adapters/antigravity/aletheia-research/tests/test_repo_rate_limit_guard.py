#!/usr/bin/env python3
"""Unit tests for `scripts/repo_rate_limit_guard.py` (R4-clean, zero bare asserts)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
GUARD_SCRIPT = SCRIPTS_DIR / "repo_rate_limit_guard.py"
sys.path.insert(0, str(SCRIPTS_DIR))

import repo_rate_limit_guard as rlg  # noqa: E402


class TestRepoRateLimitGuard(unittest.TestCase):
    def _run_cli(self, *cli_args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", "-B", str(GUARD_SCRIPT), *cli_args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_under_limit_allows_and_reports_remaining_budget(self) -> None:
        fixture = {
            "Foundation-0": [
                {"name": "repo-a", "createdAt": "2026-12-12T00:01:00Z"},
                {"name": "repo-b", "createdAt": "2026-12-12T05:30:00Z"},
                {"name": "repo-old", "createdAt": "2026-12-11T23:59:59Z"},
            ],
            "Moissanite-Labs": [
                {"name": "ml-1", "createdAt": "2026-12-12T12:00:00Z"},
            ],
            "aska-physical": [
                {"name": "ap-1", "createdAt": "2026-12-12T18:15:00Z"},
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            mock_path = Path(td) / "under.json"
            mock_path.write_text(json.dumps(fixture), encoding="utf-8")
            proc = self._run_cli("--mock-json", str(mock_path), "--date", "2026-12-12", "--limit", "10")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["allowed"])
            self.assertEqual(out["created_today"], 4)
            self.assertEqual(out["remaining_budget"], 6)
            self.assertEqual(out["per_org_today"]["Foundation-0"], 2)
            self.assertEqual(out["per_org_today"]["Moissanite-Labs"], 1)
            self.assertEqual(out["per_org_today"]["aska-physical"], 1)

    def test_at_and_above_limit_fails_closed_rc2(self) -> None:
        fixture = {
            "Foundation-0": [
                {"name": f"f{i}", "createdAt": f"2026-12-12T0{i}:00:00Z"} for i in range(5)
            ],
            "Moissanite-Labs": [
                {"name": f"m{i}", "createdAt": f"2026-12-12T1{i}:00:00Z"} for i in range(3)
            ],
            "aska-physical": [
                {"name": f"a{i}", "createdAt": f"2026-12-12T2{i}:00:00Z"} for i in range(2)
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            mock_path = Path(td) / "at_limit.json"
            mock_path.write_text(json.dumps(fixture), encoding="utf-8")
            proc = self._run_cli("--mock-json", str(mock_path), "--date", "2026-12-12", "--limit", "10")
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            out = json.loads(proc.stdout)
            self.assertFalse(out["allowed"])
            self.assertEqual(out["created_today"], 10)
            self.assertEqual(out["remaining_budget"], 0)

            # Above limit (11 > 10) also exits 2 with remaining_budget 0
            fixture["aska-physical"].append({"name": "a2", "createdAt": "2026-12-12T23:59:59Z"})
            mock_path.write_text(json.dumps(fixture), encoding="utf-8")
            proc_over = self._run_cli("--mock-json", str(mock_path), "--date", "2026-12-12", "--limit", "10")
            self.assertEqual(proc_over.returncode, 2)
            out_over = json.loads(proc_over.stdout)
            self.assertFalse(out_over["allowed"])
            self.assertEqual(out_over["created_today"], 11)
            self.assertEqual(out_over["remaining_budget"], 0)

    def test_flat_list_mock_and_timezone_normalization(self) -> None:
        fixture = [
            # 2026-12-11T22:30:00-05:00 == 2026-12-12T03:30:00Z -> counts on 2026-12-12!
            {"org": "Foundation-0", "name": "tz-in", "createdAt": "2026-12-11T22:30:00-05:00"},
            # 2026-12-12T01:00:00+02:00 == 2026-12-11T23:00:00Z -> counts on 2026-12-11!
            {"org": "Foundation-0", "name": "tz-out", "createdAt": "2026-12-12T01:00:00+02:00"},
            # Duplicate name in same org should only count once
            {"org": "Foundation-0", "name": "tz-in", "createdAt": "2026-12-11T22:30:00-05:00"},
        ]
        with tempfile.TemporaryDirectory() as td:
            mock_path = Path(td) / "flat.json"
            mock_path.write_text(json.dumps(fixture), encoding="utf-8")
            proc = self._run_cli("--mock-json", str(mock_path), "--date", "2026-12-12", "--limit", "2")
            self.assertEqual(proc.returncode, 0)
            out = json.loads(proc.stdout)
            self.assertEqual(out["created_today"], 1)
            self.assertEqual(out["remaining_budget"], 1)

    def test_requested_batch_respects_budget(self) -> None:
        fixture = {
            "Foundation-0": [{"name": f"r{i}", "createdAt": f"2026-12-12T0{i}:00:00Z"} for i in range(8)],
            "Moissanite-Labs": [],
            "aska-physical": [],
        }
        with tempfile.TemporaryDirectory() as td:
            mock_path = Path(td) / "batch.json"
            mock_path.write_text(json.dumps(fixture), encoding="utf-8")
            proc_ok = self._run_cli(
                "--mock-json", str(mock_path), "--date", "2026-12-12", "--limit", "10", "--requested", "2"
            )
            self.assertEqual(proc_ok.returncode, 0)
            proc_block = self._run_cli(
                "--mock-json", str(mock_path), "--date", "2026-12-12", "--limit", "10", "--requested", "3"
            )
            self.assertEqual(proc_block.returncode, 2)

    def test_dry_run_skips_network_and_honors_limit(self) -> None:
        proc = self._run_cli("--dry-run", "--date", "2026-12-12", "--limit", "10")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["dry_run"])
        self.assertTrue(out["network_skipped"])
        self.assertTrue(out["allowed"])
        self.assertEqual(len(out["planned_commands"]), 3)

        proc_zero = self._run_cli("--dry-run", "--date", "2026-12-12", "--limit", "0")
        self.assertEqual(proc_zero.returncode, 2)
        out_zero = json.loads(proc_zero.stdout)
        self.assertFalse(out_zero["allowed"])

    def test_fail_closed_on_malformed_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_json = Path(td) / "bad.json"
            bad_json.write_text("{not-json", encoding="utf-8")
            proc = self._run_cli("--mock-json", str(bad_json), "--date", "2026-12-12")
            self.assertEqual(proc.returncode, 2)
            out = json.loads(proc.stdout)
            self.assertTrue(out["fail_closed"])
            self.assertFalse(out["allowed"])

            naive_ts = Path(td) / "naive.json"
            naive_ts.write_text(
                json.dumps({"Foundation-0": [{"name": "x", "createdAt": "2026-12-12T10:00:00"}]}),
                encoding="utf-8",
            )
            proc_naive = self._run_cli("--mock-json", str(naive_ts), "--date", "2026-12-12")
            self.assertEqual(proc_naive.returncode, 2)

        proc_bad_date = self._run_cli("--dry-run", "--date", "2026-02-30")
        self.assertEqual(proc_bad_date.returncode, 2)

    def test_selftest_and_no_bare_asserts(self) -> None:
        proc = self._run_cli("--self-test")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["selftest"], "PASS")
        # Verify AST has zero bare Assert nodes in the guard script
        import ast

        tree = ast.parse(GUARD_SCRIPT.read_text(encoding="utf-8"))
        assert_nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        self.assertEqual(assert_nodes, [], "Guard script must contain zero bare assert statements")

    def test_direct_module_helpers(self) -> None:
        self.assertEqual(rlg.parse_created_at_utc_date("2026-12-12T23:59:59Z"), "2026-12-12")
        cmd = rlg.build_gh_command("Foundation-0", gh_limit=100)
        self.assertEqual(cmd, ["gh", "repo", "list", "Foundation-0", "--limit", "100", "--json", "name,createdAt"])


if __name__ == "__main__":
    unittest.main()
