#!/usr/bin/env python3
"""Check that the two independently written programs agree, exactly.

Compares results.json (first program) with second_impl/second_results.json (second program,
written from PLAN.md alone) on every number that enters a decision: for each of the 21 tests
under the amended reference day, and each of the 12 Finnish tests under the reference day as
first frozen, the years and records per half, both class profiles, R, the count of re-datings
at or above the observed R, p, the Holm-adjusted p and whether the test fires; then the
outcome, and the March day the amended rule gives for each year from 1753 to 1875.

Also checks that no file in second_impl/ has the same bytes as a file beside this one and
that the second program imports none of the first program's modules.

    python3 -I -B compare_implementations.py                 # compare the committed outputs
    python3 -I -B compare_implementations.py --rerun DATA    # first rerun the second program on DATA

Exit 0 only if everything agrees. No assert statements.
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
COUNTS = HERE / "counts.json"
SECOND_DIR = HERE / "second_impl"
SECOND = SECOND_DIR / "second_results.json"
FIRST_MODULES = {"imprint", "records", "run", "calibrate", "alias_check", "precision_check", "run_tests", "compare_implementations"}


def compare() -> list:
    problems = []

    def same(label: str, left, right) -> None:
        if left != right:
            problems.append(f"{label}: first={left!r} second={right!r}")

    first = json.loads(FIRST.read_text(encoding="utf-8"))
    second = json.loads(SECOND.read_text(encoding="utf-8"))
    pairs = (("amended", first["tests"]), ("first_frozen", first["finnish_tests_under_first_frozen_rule"]))
    compared = 0
    for rule, first_tests in pairs:
        second_tests = second["rules"][rule]["tests"]
        if isinstance(second_tests, list):
            second_tests = {t["name"]: t for t in second_tests}
        expected = set(first_tests)
        got = {name for name in second_tests if rule == "amended" or second_tests[name]["group"].startswith("F_")}
        same(f"{rule} test names", sorted(expected), sorted(got))
        for name in sorted(expected & got):
            a, b = first_tests[name], second_tests[name]
            tag = f"{rule} {name}"
            same(f"{tag} group", a["group"], b["group"])
            same(f"{tag} cycle", a["cycle"], b["cycle"])
            same(f"{tag} ran", a["ran"], b["run"])
            same(f"{tag} years per half", a["years"], [b["years_per_half"]["odd"], b["years_per_half"]["even"]])
            same(f"{tag} records per half", a["records"], [b["records_per_half"]["odd"], b["records_per_half"]["even"]])
            same(f"{tag} profile, odd years", a["profile_odd_years"], b["profile_odd_years"])
            same(f"{tag} profile, even years", a["profile_even_years"], b["profile_even_years"])
            same(f"{tag} R", a["r_observed"], b["R"])
            same(f"{tag} re-datings at or above", a["permutations_at_least_observed"], b["count_at_least_observed"])
            same(f"{tag} p", Fraction(a["p"]), Fraction(b["p"]))
            same(f"{tag} Holm p", Fraction(a["p_holm"]), Fraction(b["holm"]))
            same(f"{tag} fires", a["fires"], b["fires"])
            compared += 1
    same("number of test results compared", compared, 33)
    same("re-datings per test", first["permutations"], second["rounds"])
    second_outcome = second["rules"]["amended"]["outcome"]
    same("outcome", first["outcome"], second_outcome["line"].split()[0])
    for name, t in first["tests"].items():
        if t["role"] == "open":
            same(f"reading of {name}", t["reading"], second_outcome["open_tests"].get(name))
    same("both rules agree on which tests fire", first["same_firing_under_both_rules"], second["rules_agree_on_which_tests_fire"])
    counts = json.loads(COUNTS.read_text(encoding="utf-8"))
    first_days = {str(year): int(day) for day, years in counts["finland_reference_day_of_march"].items() for year in years}
    second_days = {str(year): int(day) for year, day in second["equinox_rule_amendment_1"]["day_of_march_by_year"].items()}
    same("equinox day of March, 1753 to 1875", first_days, second_days)
    same("years with an equinox day", len(first_days), 123)
    return problems


def shared_code() -> list:
    problems = []
    first_hashes = {hashlib.sha256(p.read_bytes()).hexdigest(): p.name for p in HERE.iterdir() if p.is_file()}
    for path in sorted(SECOND_DIR.iterdir()):
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in first_hashes:
            problems.append(f"second_impl/{path.name} has the same bytes as {first_hashes[digest]}")
        if path.suffix == ".py":
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [(node.module or "").split(".")[0]]
                for module in names:
                    if module in FIRST_MODULES:
                        problems.append(f"second_impl/{path.name} imports the first program's module {module}")
    return problems


def rerun(data_dir: str) -> list:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "second_results.json"
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(SECOND_DIR / "second.py"), data_dir, str(out)],
            capture_output=True, text=True, timeout=1800, check=False,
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
    sys.stdout.write("IMPLEMENTATIONS_AGREE 33 test results, exact\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
