#!/usr/bin/env python3
"""The staged run of PLAN.md section 8.

    python3 -I -B run.py --count                  # step 1: sizes only, no cycle class computed
    python3 -I -B run.py --sensitivity            # step 2: planted imprints on re-dated records
    python3 -I -B run.py --verdict --commit SHA   # step 4: once; refuses to run twice
    python3 -I -B run.py --recheck                # recompute counts and verdict, compare byte for byte
"""
from __future__ import annotations

import datetime
from fractions import Fraction
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import imprint as I  # noqa: E402
import records as R  # noqa: E402

PLAN = HERE / "PLAN.md"
COUNTS = HERE / "counts.json"
SENSITIVITY = HERE / "sensitivity.json"
RESULTS = HERE / "results.json"
LEDGER = HERE / "ledger.jsonl"

N_PERM = 20000
SEED_BASE = 20261130000
TESTS = (
    (1, "P1", "F_act", "W", "positive"),
    (2, "Q1", "F_nat", "W", "open"),
    (3, "Q2", "F_sow", "L", "open"),
    (4, "Q3", "F_nat", "L", "open"),
    (5, "Q4", "K_old", "W", "open"),
    (6, "Q5", "K_old", "S", "open"),
    (7, "Q6", "K_old", "B", "open"),
    (8, "Q7", "K_old", "L", "open"),
    (9, "Q8", "K_new", "W", "open"),
    (10, "C1", "F_act", "S", "control"),
    (11, "C2", "F_act", "B", "control"),
    (12, "C3", "F_act", "X11", "control"),
    (13, "C4", "F_act", "X13", "control"),
    (14, "C5", "F_nat", "S", "control"),
    (15, "C6", "F_nat", "B", "control"),
    (16, "C7", "F_nat", "X11", "control"),
    (17, "C8", "F_nat", "X13", "control"),
    (18, "C9", "K_old", "X11", "control"),
    (19, "C10", "K_old", "X13", "control"),
    (20, "C11", "K_new", "X11", "control"),
    (21, "C12", "K_new", "X13", "control"),
)
SENS_RUNS = 100
SENS_PERM = 499
SENS_CHANCES = ((1, 10), (1, 5), (1, 2), (1, 1))
SENS_NEEDED = 80
SENS_SEED_BASE = 7000000000
STRICT_LEVEL = Fraction(1, 180)
LUNAR_STEP = 4   # Amendment 1, B5: a lunar bin is 3.7 days wide, so a move of 4 days always leaves it
ADEQUATE_CHANCE = Fraction(1, 2)   # Amendment 1, B3 (first frozen as 1/5)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def frac_str(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def canonical(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=1) + "\n").encode("utf-8")


def input_hashes() -> dict:
    return {key: R.SOURCES[key][1] for key in sorted(R.SOURCES)}


def compute_counts(groups: dict) -> dict:
    out = {}
    for name in R.GROUPS:
        clusters = groups[name]
        halves = {}
        for label, parity in (("odd_years", 1), ("even_years", 0)):
            years = [y for y in clusters if y % 2 == parity]
            halves[label] = {
                "years": len(years),
                "records": sum(sum(clusters[y].values()) for y in years),
                "site_days": sum(len(clusters[y]) for y in years),
            }
        out[name] = {
            "first_year": min(clusters),
            "last_year": max(clusters),
            "halves": halves,
        }
    march_day = {}
    for year in range(R.F_FIRST, R.F_LAST + 1):
        day = R.ref_finland(year) - I.jdn(year, 3, 1) + 1
        march_day.setdefault(str(day), []).append(year)
    return {
        "plan_sha256": sha256_bytes(PLAN.read_bytes()),
        "inputs": input_hashes(),
        "groups": out,
        "finland_reference_day_of_march": march_day,
    }


def compute_sensitivity(groups: dict, scrambled: bool = False) -> dict:
    out = {}
    for number, name, group, cycle, role in TESTS:
        if role == "control":
            continue
        clusters = groups[group]
        ref = R.reference(group)
        size = I.cycle_size(cycle)
        rows = []
        smallest = None
        for index, (num, den) in enumerate(SENS_CHANCES):
            caught_loose = 0
            caught_strict = 0
            for run in range(SENS_RUNS):
                seed = SENS_SEED_BASE + number * 1000000 + index * 1000 + run
                rng = I.Lcg(I.mix(seed) if scrambled else seed)
                redated = I.redate_clusters(clusters, rng)
                bundles = I.plant_avoidance(redated, ref, cycle, run % size, num, den, rng, LUNAR_STEP if cycle == "L" else 1)
                result = I.split_half_test(bundles, ref, cycle, SENS_PERM, I.mix(seed + 500) if scrambled else seed + 500)
                I.require(result["ran"], f"{name}: sensitivity run too small to test")
                caught_loose += result["p"] <= I.ALPHA
                caught_strict += result["p"] <= STRICT_LEVEL
            rows.append({
                "chance_moved": f"{num}/{den}",
                "caught_at_1_in_20": caught_loose,
                "caught_at_1_in_180": caught_strict,
                "runs": SENS_RUNS,
            })
            if smallest is None and caught_strict >= SENS_NEEDED:
                smallest = Fraction(num, den)
            sys.stderr.write(f"{name} chance {num}/{den}: {caught_strict}/{SENS_RUNS} at 1/180, {caught_loose}/{SENS_RUNS} at 1/20\n")
            sys.stderr.flush()
        out[name] = {
            "group": group,
            "cycle": cycle,
            "rows": rows,
            "smallest_catchable": frac_str(smallest) if smallest is not None else "none of those tried",
        }
    p1 = out["P1"]["smallest_catchable"]
    adequate = p1 != "none of those tried" and Fraction(p1) <= ADEQUATE_CHANCE
    return {
        "plan_sha256": sha256_bytes(PLAN.read_bytes()),
        "inputs": input_hashes(),
        "tests": out,
        "positive_control_adequate": adequate,
    }


def compute_verdict(groups: dict) -> dict:
    tests = {}
    for number, name, group, cycle, role in TESTS:
        bundles = I.clusters_to_bundles(groups[group])
        result = I.split_half_test(bundles, R.reference(group), cycle, N_PERM, SEED_BASE + number)
        entry = {"number": number, "group": group, "cycle": cycle, "role": role}
        for key, value in result.items():
            entry[key] = frac_str(value) if isinstance(value, Fraction) else value
        tests[name] = entry
        sys.stderr.write(f"{name} done\n")
        sys.stderr.flush()
    families = {"main": ("positive", "open"), "control": ("control",)}
    for family, roles in families.items():
        p_values = {name: Fraction(t["p"]) for name, t in tests.items() if t["role"] in roles and t["ran"]}
        adjusted = I.holm(p_values)
        for name, value in adjusted.items():
            tests[name]["p_holm"] = frac_str(value)
            tests[name]["fires"] = value <= I.ALPHA
    for t in tests.values():
        t.setdefault("fires", False)
    # Amendment 1, B2: the Finnish tests again under the reference day as first frozen (21 March).
    first_frozen = {}
    for number, name, group, cycle, role in TESTS:
        if not group.startswith("F_"):
            continue
        bundles = I.clusters_to_bundles(groups[group])
        result = I.split_half_test(bundles, R.reference(group, True), cycle, N_PERM, SEED_BASE + number)
        entry = {"number": number, "group": group, "cycle": cycle, "role": role}
        for key, value in result.items():
            entry[key] = frac_str(value) if isinstance(value, Fraction) else value
        first_frozen[name] = entry
        sys.stderr.write(f"{name} (first frozen rule) done\n")
        sys.stderr.flush()
    combined = {name: dict(t) for name, t in tests.items()}
    for name, entry in first_frozen.items():
        combined[name] = entry
    for family, roles in families.items():
        p_values = {name: Fraction(t["p"]) for name, t in combined.items() if t["role"] in roles and t["ran"]}
        adjusted = I.holm(p_values)
        for name in first_frozen:
            if name in adjusted:
                first_frozen[name]["p_holm"] = frac_str(adjusted[name])
                first_frozen[name]["fires"] = adjusted[name] <= I.ALPHA
    for entry in first_frozen.values():
        entry.setdefault("fires", False)
    control_fired = any(t["fires"] for t in tests.values() if t["role"] == "control")
    positive_fired = tests["P1"]["fires"]
    overall = I.outcome(control_fired, positive_fired)
    for t in tests.values():
        if t["role"] == "open":
            if overall != "PROCEDURE_VALID":
                t["reading"] = "UNREADABLE"
            elif not t["ran"]:
                t["reading"] = "NOT_RUN"
            else:
                t["reading"] = "DETECTED" if t["fires"] else "NOT_DETECTED"
    return {
        "plan_sha256": sha256_bytes(PLAN.read_bytes()),
        "inputs": input_hashes(),
        "permutations": N_PERM,
        "level": frac_str(I.ALPHA),
        "tests": tests,
        "finnish_tests_under_first_frozen_rule": first_frozen,
        "same_firing_under_both_rules": all(first_frozen[name]["fires"] == tests[name]["fires"] for name in first_frozen),
        "control_fired": control_fired,
        "positive_control_fired": positive_fired,
        "outcome": overall,
    }


def read_ledger() -> list:
    if not LEDGER.is_file():
        return []
    return [json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_ledger(kind: str, commit: str, output_hash: str) -> None:
    entries = read_ledger()
    body = {
        "seq": len(entries) + 1,
        "kind": kind,
        "time_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "code_commit": commit,
        "plan_sha256": sha256_bytes(PLAN.read_bytes()),
        "input_sha256": input_hashes(),
        "output_sha256": output_hash,
        "previous_entry_sha256": entries[-1]["entry_sha256"] if entries else "0" * 64,
    }
    body["entry_sha256"] = sha256_bytes(json.dumps(body, sort_keys=True).encode("utf-8"))
    with open(LEDGER, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(body, sort_keys=True) + "\n")


def check_ledger() -> bool:
    previous = "0" * 64
    for seq, entry in enumerate(read_ledger(), start=1):
        body = {k: v for k, v in entry.items() if k != "entry_sha256"}
        if entry.get("seq") != seq or entry.get("previous_entry_sha256") != previous:
            return False
        if sha256_bytes(json.dumps(body, sort_keys=True).encode("utf-8")) != entry.get("entry_sha256"):
            return False
        previous = entry["entry_sha256"]
    return True


def main(argv: list) -> int:
    try:
        if argv == ["--count"]:
            data = canonical(compute_counts(R.load_groups()))
            COUNTS.write_bytes(data)
            append_ledger("count", "before-verdict", sha256_bytes(data))
            sys.stdout.write(data.decode("utf-8"))
            return 0
        if argv == ["--sensitivity"]:
            I.require(COUNTS.is_file(), "run --count first")
            I.require(not RESULTS.is_file(), "the verdict has already been run")
            data = canonical(compute_sensitivity(R.load_groups()))
            SENSITIVITY.write_bytes(data)
            append_ledger("sensitivity", "before-verdict", sha256_bytes(data))
            return 0
        if argv == ["--sensitivity-scrambled"]:
            # A check on step 2 itself, added after the verdict run: the same procedure with mixed seeds.
            data = canonical(compute_sensitivity(R.load_groups(), True))
            (HERE / "sensitivity_scrambled_seeds.json").write_bytes(data)
            append_ledger("sensitivity_scrambled_seeds", "after-verdict", sha256_bytes(data))
            return 0
        if len(argv) == 3 and argv[0] == "--verdict" and argv[1] == "--commit":
            I.require(len(argv[2]) == 40 and all(c in "0123456789abcdef" for c in argv[2]), "commit must be a full hash")
            I.require(not RESULTS.is_file(), "the verdict has already been run")
            I.require(all(entry.get("kind") != "verdict" for entry in read_ledger()), "the ledger already holds a verdict")
            I.require(SENSITIVITY.is_file(), "run --sensitivity first")
            sens = json.loads(SENSITIVITY.read_text(encoding="utf-8"))
            I.require(sens.get("plan_sha256") == sha256_bytes(PLAN.read_bytes()), "sensitivity was computed under a different plan text")
            I.require(sens.get("positive_control_adequate") is True, "the positive control is not adequate; amend the plan first")
            data = canonical(compute_verdict(R.load_groups()))
            RESULTS.write_bytes(data)
            append_ledger("verdict", argv[2], sha256_bytes(data))
            sys.stdout.write(json.loads(data)["outcome"] + "\n")
            return 0
        if argv == ["--recheck"]:
            groups = R.load_groups()
            good = check_ledger()
            good = good and COUNTS.is_file() and RESULTS.is_file()
            if good:
                counts_now = compute_counts(groups)
                verdict_now = compute_verdict(groups)
                stored_counts = json.loads(COUNTS.read_text(encoding="utf-8"))
                stored_verdict = json.loads(RESULTS.read_text(encoding="utf-8"))
                # The plan digest stored with each output is the plan as it stood then; amendments may follow.
                counts_now["plan_sha256"] = stored_counts.get("plan_sha256")
                verdict_now["plan_sha256"] = stored_verdict.get("plan_sha256")
                good = canonical(counts_now) == COUNTS.read_bytes() and canonical(verdict_now) == RESULTS.read_bytes()
            sys.stdout.write("RECHECK_OK\n" if good else "RECHECK_FAILED\n")
            return 0 if good else 1
        sys.stderr.write("usage: run.py --count | --sensitivity | --verdict --commit SHA | --recheck\n")
        return 2
    except (I.ImprintError, OSError, ValueError, KeyError) as error:
        sys.stderr.write(f"FAIL {error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
