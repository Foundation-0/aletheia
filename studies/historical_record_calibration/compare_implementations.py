#!/usr/bin/env python3
"""Check that the two independently written programs agree.

Reads results.json (first implementation) and second_impl/second_results.json
(second implementation) and compares, exactly, every number that enters a
decision: the eruption threshold, the qualifying years, and for each of the
six tests the event years, the count of valid events, the mean shift as an
exact fraction in days, the count of shifts and of shifts at or beyond the
observed value on each side, the three p-values, the Holm-adjusted p-value,
the decision, and the final outcome line.

Also checks that the second program shares no code with the first: it does
not import any of the first implementation's modules and no file in
second_impl/ has the same bytes as a file beside this one.

With --rerun DATA_DIR it first reruns second_impl/second.py on the fetched
files and requires its output to equal the committed second_results.json.

Exit 0 only if everything agrees. No assert statements are used.
"""
from __future__ import annotations

import ast
from fractions import Fraction
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRST = HERE / "results.json"
SECOND_DIR = HERE / "second_impl"
SECOND = SECOND_DIR / "second_results.json"
FIRST_MODULES = {"sea", "parse", "fetch", "run_verdict", "calibrate", "compare_implementations"}
TESTS = ("C1", "C2", "N1", "N2", "N3", "N4")
STATE_WORDS = {"reject": "reject", "not reject": "not_reject", "not run": "not_run",
               "reject-later": "reject_later", "reject-earlier": "reject_earlier"}


def frac(text: str) -> Fraction:
    return Fraction(text)


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare() -> list:
    problems = []

    def same(label: str, left, right) -> None:
        if left != right:
            problems.append(f"{label}: first={left!r} second={right!r}")

    first = json.loads(FIRST.read_text(encoding="utf-8"))
    second = json.loads(SECOND.read_text(encoding="utf-8"))
    same("reference year", first["reference_year"], second["reference_year"])
    same("threshold", frac(first["threshold_nh_injection_tg"]), frac(second["NH_injection_reference_year"]))
    same("qualifying years", first["qualifying_years_all"], second["qualifying_years"])
    for name in TESTS:
        a = first["tests"][name]
        b = second["tests"][name]
        same(f"{name} window", a["window"], [b["window"]["first_year"], b["window"]["last_year"]])
        same(f"{name} window length", a["window_years"], b["window"]["n_years"])
        same(f"{name} event years", a["event_years"], b["event_years_in_list"])
        same(f"{name} ran", a["ran"], b["run"])
        if not (a["ran"] and b["run"]):
            continue
        same(f"{name} valid events", a["valid_events"], b["n_valid_events"])
        same(f"{name} mean shift (days)", frac(a["mean_shift_days_exact"]), frac(b["T_days"]))
        same(f"{name} shifts counted", a["shifts_counted"], b["n_shifts_counted"])
        same(f"{name} shifts at least observed", a["shifts_at_least_observed"], b["n_shifts_T_ge_observed"])
        same(f"{name} shifts at most observed", a["shifts_at_most_observed"], b["n_shifts_T_le_observed"])
        for key in ("p_later", "p_earlier", "p_two_sided"):
            same(f"{name} {key}", frac(a[key]), frac(b[key]))
        same(f"{name} p used", frac(a["p_used"]), frac(b["p_used"]))
        same(f"{name} Holm", frac(a["p_holm"]), frac(b["p_holm_adjusted"]))
        same(f"{name} meets level", a["meets_level"], b["meets_level_1_over_20"])
        valid_first = {str(e["year"]) for e in a["per_event"] if e["valid"]}
        same(f"{name} which events are valid", sorted(valid_first), sorted(str(y) for y in b["valid_event_years"]))
    same("controls fire", first["controls_fire"], second["controls_fire"])
    same("C1 state", first["c1_state"], STATE_WORDS.get(second["C1_state"], second["C1_state"]))
    same("C2 state", first["c2_state"], STATE_WORDS.get(second["C2_state"], second["C2_state"]))
    same("outcome", first["outcome"], second["outcome"])
    return problems


def shared_code() -> list:
    problems = []
    first_hashes = {sha256_path(p): p.name for p in HERE.iterdir() if p.is_file()}
    for path in sorted(SECOND_DIR.iterdir()):
        if not path.is_file():
            continue
        digest = sha256_path(path)
        if digest in first_hashes:
            problems.append(f"second_impl/{path.name} has the same bytes as {first_hashes[digest]}")
        if path.suffix == ".py":
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [(node.module or "").split(".")[0]]
                for mod in names:
                    if mod in FIRST_MODULES:
                        problems.append(f"second_impl/{path.name} imports the first implementation's module {mod}")
    return problems


def rerun(data_dir: str) -> list:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "second_results.json"
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(SECOND_DIR / "second.py"), data_dir, str(out)],
            capture_output=True, text=True, timeout=600, check=False,
        )
        if proc.returncode != 0 or not out.is_file():
            return [f"second.py did not run cleanly (exit {proc.returncode})"]
        if out.read_bytes() != SECOND.read_bytes():
            return ["second.py rerun differs from the committed second_results.json"]
    return []


def main(argv: list) -> int:
    problems = []
    if len(argv) == 2 and argv[0] == "--rerun":
        problems += rerun(argv[1])
    elif argv:
        sys.stderr.write("usage: compare_implementations.py [--rerun DATA_DIR]\n")
        return 2
    problems += shared_code()
    problems += compare()
    if problems:
        for line in problems:
            sys.stderr.write("DISAGREE " + line + "\n")
        return 1
    sys.stdout.write("IMPLEMENTATIONS_AGREE all six tests, exact\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
