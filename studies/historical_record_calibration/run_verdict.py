#!/usr/bin/env python3
"""Run the plan on the fetched bytes and write results.json.

Usage:
  run_verdict.py --parse-check            read the files, print row counts only
  run_verdict.py --verdict --commit SHA   the verdict run (appends to ledger.jsonl)
  run_verdict.py --recheck                recompute and compare with results.json

The verdict path uses integers and exact fractions only. Random numbers are
used only in the after-the-verdict sensitivity estimate of plan section 8,
with the seeds the plan fixes.
"""
from __future__ import annotations

import datetime
from fractions import Fraction
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fetch  # noqa: E402
import parse  # noqa: E402
import sea  # noqa: E402

RESULTS = HERE / "results.json"
LEDGER = HERE / "ledger.jsonl"
PLAN = HERE / "PLAN.md"
WINDOW_START = 1250
WINDOW_END = 1900
RESP = {"B": (0, 1), "K": (1, 2)}
INJECT_SEEDS = {"B": 20261129, "K": 20261130}
INJECT_LISTS = 200
INJECT_DAYS = (1, 2, 3, 4, 5, 6, 8, 10)
INJECT_NEEDED = 160
FIRST_STEP_LEVEL = Fraction(1, 40)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def frac_str(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def dec_str(value: Fraction, places: int = 4) -> str:
    """Exact decimal rendering, rounded half away from zero, without floats."""
    scale = 10 ** places
    doubled = 2 * abs(value.numerator) * scale + value.denominator
    q = doubled // (2 * value.denominator)
    whole, part = divmod(q, scale)
    sign = "-" if value < 0 and q != 0 else ""
    return f"{sign}{whole}.{part:0{places}d}"


def load_inputs() -> dict:
    if fetch.verify() != 0:
        raise SystemExit("input bytes do not match manifest.json")
    raw = {key: (fetch.DATA / fetch.local_name(key)).read_bytes() for key in ("K", "B", "E")}
    kyoto, k_scale = parse.parse_kyoto(raw["K"])
    burgundy, b_scale = parse.parse_burgundy(raw["B"])
    nh = parse.parse_injection(raw["E"])
    return {
        "hashes": {key: sha256_bytes(raw[key]) for key in raw},
        "series": {"K": kyoto, "B": burgundy},
        "scale": {"K": k_scale, "B": b_scale},
        "nh": nh,
    }


def windows(inputs: dict) -> dict:
    first_b = min(inputs["series"]["B"])
    return {
        "K": (WINDOW_START, WINDOW_END),
        "B": (max(WINDOW_START, first_b), WINDOW_END),
    }


def run_one(series: dict, scale: int, window: tuple, resp: tuple, years: list) -> dict:
    start, end = window
    table = sea.d_table(series, start, end, resp)
    idxs = sea.to_indices(years, start, end)
    res = sea.shift_test(table, idxs)
    per_event = []
    for year in years:
        value = table[year - start]
        per_event.append(
            {
                "year": year,
                "valid": value is not None,
                "shift_days": None if value is None else dec_str(Fraction(value, sea.SCALE * scale), 2),
            }
        )
    out = {
        "window": [start, end],
        "window_years": end - start + 1,
        "values_in_window": sum(1 for y in series if start <= y <= end),
        "event_years": list(years),
        "per_event": per_event,
        "ran": res is not None,
    }
    if res is not None:
        mean_days = res["mean_shift"] / scale
        out.update(
            {
                "valid_events": res["valid_events"],
                "mean_shift_days": dec_str(mean_days, 3),
                "mean_shift_days_exact": frac_str(mean_days),
                "shifts_counted": res["shifts_counted"],
                "shifts_at_least_observed": res["shifts_at_least_observed"],
                "shifts_at_most_observed": res["shifts_at_most_observed"],
                "p_later": frac_str(res["p_later"]),
                "p_earlier": frac_str(res["p_earlier"]),
                "p_two_sided": frac_str(res["p_two_sided"]),
            }
        )
    return out


def sensitivity(inputs: dict, wins: dict, key: str, n_events: int, direction: str) -> dict:
    """Plan section 8: how large a planted shift the test would catch."""
    series = inputs["series"][key]
    scale = inputs["scale"][key]
    start, end = wins[key]
    resp = RESP[key]
    qual = set(sea.qualifying_years(inputs["nh"]))
    eligible = [
        year
        for year in range(start, end + 1)
        if not any((year + off) in qual for off in range(-sea.ISOLATION_YEARS, sea.PLACEBO_CLEAR_AFTER + 1))
    ]
    rng = random.Random(INJECT_SEEDS[key])
    lists = []
    for _ in range(INJECT_LISTS):
        pool = eligible[:]
        rng.shuffle(pool)
        chosen = []
        for year in pool:
            if all(abs(year - other) > sea.ISOLATION_YEARS for other in chosen):
                chosen.append(year)
                if len(chosen) == n_events:
                    break
        lists.append(sorted(chosen))
    counts = {}
    for days in INJECT_DAYS:
        hits = 0
        ran = 0
        for chosen in lists:
            planted = dict(series)
            touched = set()
            for year in chosen:
                for off in resp:
                    target = year + off
                    if target in planted and target not in touched:
                        planted[target] += days * scale
                        touched.add(target)
            res = sea.shift_test(sea.d_table(planted, start, end, resp), sea.to_indices(chosen, start, end))
            if res is None:
                continue
            ran += 1
            p_value = res["p_later"] if direction == "later" else res["p_two_sided"]
            if p_value <= FIRST_STEP_LEVEL:
                hits += 1
        counts[str(days)] = {"found": hits, "lists_run": ran}
    smallest = None
    for days in INJECT_DAYS:
        if counts[str(days)]["found"] >= INJECT_NEEDED:
            smallest = days
            break
    return {
        "events_per_list": n_events,
        "lists": INJECT_LISTS,
        "needed": INJECT_NEEDED,
        "found_by_planted_days": counts,
        "smallest_reliably_detectable_shift_days": smallest,
    }


def compute(inputs: dict) -> dict:
    wins = windows(inputs)
    nh = inputs["nh"]
    threshold = nh[sea.REFERENCE_YEAR]
    lists = {}
    for key in ("B", "K"):
        start, end = wins[key]
        lists[key] = {
            "V": sea.eruption_events(nh, start, end),
            "A": sea.conjunction_years(start, end),
            "S": sea.shifted_placebo(nh, start, end),
        }
    plan_tests = (
        ("C1", "B", "V", "later", "confirmatory"),
        ("C2", "K", "V", "either", "confirmatory"),
        ("N1", "B", "A", "either", "control"),
        ("N2", "K", "A", "either", "control"),
        ("N3", "B", "S", "either", "control"),
        ("N4", "K", "S", "either", "control"),
    )
    tests = {}
    for name, rec, ev, direction, family in plan_tests:
        res = run_one(inputs["series"][rec], inputs["scale"][rec], wins[rec], RESP[rec], lists[rec][ev])
        res.update({"record": rec, "events": ev, "direction": direction, "family": family})
        if res["ran"]:
            res["p_used"] = res["p_later"] if direction == "later" else res["p_two_sided"]
        tests[name] = res
    for family in ("confirmatory", "control"):
        ran = [
            (name, Fraction(tests[name]["p_used"]))
            for name in tests
            if tests[name]["family"] == family and tests[name]["ran"]
        ]
        adjusted = sea.holm(ran)
        for name, adj in adjusted.items():
            tests[name]["p_holm"] = frac_str(adj)
            tests[name]["p_holm_decimal"] = dec_str(adj, 4)
            tests[name]["meets_level"] = adj <= sea.ALPHA
    controls_fire = any(tests[n].get("meets_level", False) for n in ("N1", "N2", "N3", "N4"))
    if not tests["C1"]["ran"]:
        c1 = "not_run"
    else:
        c1 = "reject" if tests["C1"]["meets_level"] else "not_reject"
    if not tests["C2"]["ran"]:
        c2 = "not_run"
    elif not tests["C2"]["meets_level"]:
        c2 = "not_reject"
    else:
        later = Fraction(tests["C2"]["p_later"]) <= Fraction(tests["C2"]["p_earlier"])
        c2 = "reject_later" if later else "reject_earlier"
    sens = {}
    for name, rec, direction in (("C1", "B", "later"), ("C2", "K", "either")):
        if tests[name]["ran"]:
            sens[name] = sensitivity(inputs, wins, rec, tests[name]["valid_events"], direction)
    return {
        "plan_sha256": sha256_bytes(PLAN.read_bytes()),
        "input_sha256": inputs["hashes"],
        "reference_year": sea.REFERENCE_YEAR,
        "threshold_nh_injection_tg": frac_str(threshold),
        "threshold_nh_injection_tg_decimal": dec_str(threshold, 2),
        "qualifying_years_all": sea.qualifying_years(nh),
        "tests": tests,
        "controls_fire": controls_fire,
        "c1_state": c1,
        "c2_state": c2,
        "outcome": sea.outcome(controls_fire, c1, c2),
        "sensitivity": sens,
    }


def canonical(obj: dict) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")


def read_ledger() -> list:
    if not LEDGER.is_file():
        return []
    return [json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_ledger(kind: str, commit: str, plan_hash: str, inputs_hash: dict, output_hash: str) -> dict:
    entries = read_ledger()
    prev = entries[-1]["entry_sha256"] if entries else "0" * 64
    body = {
        "seq": len(entries) + 1,
        "kind": kind,
        "time_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "code_commit": commit,
        "plan_sha256": plan_hash,
        "input_sha256": inputs_hash,
        "output_sha256": output_hash,
        "previous_entry_sha256": prev,
    }
    body["entry_sha256"] = sha256_bytes(json.dumps(body, sort_keys=True).encode("utf-8"))
    with open(LEDGER, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(body, sort_keys=True) + "\n")
    return body


def check_ledger() -> bool:
    prev = "0" * 64
    for seq, entry in enumerate(read_ledger(), start=1):
        body = {k: v for k, v in entry.items() if k != "entry_sha256"}
        if entry.get("seq") != seq or entry.get("previous_entry_sha256") != prev:
            return False
        if sha256_bytes(json.dumps(body, sort_keys=True).encode("utf-8")) != entry.get("entry_sha256"):
            return False
        prev = entry["entry_sha256"]
    return True


def main(argv: list) -> int:
    if argv == ["--parse-check"]:
        inputs = load_inputs()
        wins = windows(inputs)
        summary = {
            key: {
                "rows_with_value": len(inputs["series"][key]),
                "first_year": min(inputs["series"][key]),
                "last_year": max(inputs["series"][key]),
                "window": list(wins[key]),
                "values_in_window": sum(1 for y in inputs["series"][key] if wins[key][0] <= y <= wins[key][1]),
            }
            for key in ("K", "B")
        }
        summary["E"] = {"rows": len(inputs["nh"])}
        out = canonical(summary)
        commit = "uncommitted-parse-check"
        append_ledger("parse_check", commit, sha256_bytes(PLAN.read_bytes()), inputs["hashes"], sha256_bytes(out))
        sys.stdout.write(out.decode("utf-8"))
        return 0
    if len(argv) == 3 and argv[0] == "--verdict" and argv[1] == "--commit":
        if any(entry.get("kind") == "verdict" for entry in read_ledger()):
            sys.stderr.write("a verdict run is already in the ledger; the plan allows one\n")
            return 2
        inputs = load_inputs()
        result = compute(inputs)
        out = canonical(result)
        RESULTS.write_bytes(out)
        append_ledger("verdict", argv[2], result["plan_sha256"], inputs["hashes"], sha256_bytes(out))
        sys.stdout.write(out.decode("utf-8"))
        return 0
    if argv == ["--recheck"]:
        if not RESULTS.is_file():
            sys.stderr.write("results.json is missing\n")
            return 2
        if not check_ledger():
            sys.stderr.write("ledger chain is broken\n")
            return 1
        out = canonical(compute(load_inputs()))
        if out != RESULTS.read_bytes():
            sys.stderr.write("recomputed results differ from results.json\n")
            return 1
        sys.stdout.write("RECHECK_OK results.json is regenerated byte for byte\n")
        return 0
    sys.stderr.write(__doc__ or "")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
