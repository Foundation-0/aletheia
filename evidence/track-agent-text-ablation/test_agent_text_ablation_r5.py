#!/usr/bin/env python3
"""R5 tests for the agent-text ablation track (CI `evidence-tracks` target).

Zero dependencies, zero bare asserts, identical results under
  python3 -I -B test_agent_text_ablation_r5.py
  python3 -I -O -B test_agent_text_ablation_r5.py
  python3 -I -B -W error test_agent_text_ablation_r5.py
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
CERT = "agent_text_ablation_certificate.json"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


audit = _load("_ablation_audit", HERE / "agent_text_ablation_audit.py")
score = _load("_ablation_score_t", HERE / "harness" / "score.py")


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = audit.main(argv)
    return rc, out.getvalue(), err.getvalue()


class TestCertificate(unittest.TestCase):
    def test_certificate_reproduces(self) -> None:
        rc, out, err = _run(["--check", CERT])
        _req(rc == 0, f"audit --check failed: {err}")
        _req("AUDIT PASS" in out, out)

    def _tampered(self, mutate) -> int:
        with tempfile.TemporaryDirectory(prefix="ablation_") as td:
            root = Path(td) / "track"
            shutil.copytree(HERE, root, ignore=shutil.ignore_patterns("__pycache__"))
            mutate(root)
            rc, _out, _err = _run(["--check", CERT, "--root", str(root)])
            return rc

    def test_must_fail_edited_judge_score(self) -> None:
        def m(root: Path) -> None:
            p = root / "results" / "results.json"
            d = json.loads(p.read_text(encoding="utf-8"))
            j = d["runs"][0]["judge"][0]
            j["J3"] = 1 - j["J3"]
            p.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        _req(self._tampered(m) == 1, "edited judge score must fail the audit")

    def test_must_fail_edited_harness(self) -> None:
        def m(root: Path) -> None:
            p = root / "harness" / "score.py"
            p.write_text(p.read_text(encoding="utf-8").replace("MARGIN = Fraction(2)", "MARGIN = Fraction(1)"), encoding="utf-8")
        _req(self._tampered(m) == 1, "edited prune margin must fail the audit")

    def test_must_fail_dropped_run(self) -> None:
        def m(root: Path) -> None:
            p = root / "results" / "results.json"
            d = json.loads(p.read_text(encoding="utf-8"))
            d["runs"] = d["runs"][1:]
            p.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        _req(self._tampered(m) == 1, "a dropped run must fail the audit")

    def test_must_fail_edited_certificate_winner(self) -> None:
        def m(root: Path) -> None:
            p = root / CERT
            d = json.loads(p.read_text(encoding="utf-8"))
            d["winner"] = "A" if d["winner"] != "A" else "C"
            p.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        _req(self._tampered(m) == 1, "an edited winner must fail the audit")


class TestPruneRule(unittest.TestCase):
    """The pre-registered rule: smallest set wins unless a larger one beats it by >= 2 points."""

    def _w(self, a, b, c) -> str:
        return score.decide({"A": Fraction(a), "B": Fraction(b), "C": Fraction(c)})[0]

    def test_ties_keep_minimal(self) -> None:
        _req(self._w(10, 10, 10) == "C", "ties must keep C")

    def test_margin_is_inclusive(self) -> None:
        _req(self._w(10, 12, 10) == "B", "B at exactly +2 must win")
        _req(self._w(10, Fraction(23, 2) + Fraction(49, 100), 10) == "C", "B below +2 must not win")

    def test_full_must_beat_the_current_winner(self) -> None:
        _req(self._w(13, 12, 10) == "B", "A must beat B (the winner) by 2, not C")
        _req(self._w(14, 12, 10) == "A", "A at +2 over B must win")
        _req(self._w(12, 11, 10) == "A", "A at +2 over C wins when B does not")

    def test_median_even_count(self) -> None:
        _req(score.median([Fraction(1), Fraction(4), Fraction(2), Fraction(3)]) == Fraction(5, 2), "even median")


if __name__ == "__main__":
    unittest.main(verbosity=1)
