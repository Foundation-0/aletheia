#!/usr/bin/env python3
"""Known-answer tests on made-up records, run before any real data is opened.

Each made-up record has a known truth: either no link between events and the
record, or a planted shift of known size. The suite checks three things.

1. On records with no link, the test in sea.py raises a false alarm about as
   rarely as it claims to (plan section 9, pinned bound).
2. On records with a planted shift, it finds the shift often enough.
3. A deliberately weak test (compare event years with all other years and
   judge against independent draws) is caught by the same suite, because it
   raises false alarms far too often when events cluster in time and the
   record drifts slowly. A suite that cannot catch a weak test proves nothing
   about a good one.

Random numbers and floating point are used here only to make the made-up
records. The values handed to the test are integers.

Exit status 0 means every pinned bound held. Anything else means the plan
must be amended before data is fetched.
"""
from __future__ import annotations

from fractions import Fraction
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sea  # noqa: E402

LENGTH = 651
START = 1250
END = START + LENGTH - 1
WORLDS = 300
BASE_SEED = 20261129
FALSE_ALARM_MAX = 26  # of 300, at nominal 1/20
POWER_MIN = 240  # of 300
PLANTED_SHIFT = 4
N_EVENTS = 25
NAIVE_DRAWS = 500
RESP = (0, 1)

PHIS = (Fraction(0), Fraction(3, 5), Fraction(9, 10))
MISSING = ("none", "heavy")
EVENT_KINDS = ("random", "periodic", "clustered")


def make_series(rng: random.Random, phi: Fraction, missing: str) -> dict:
    phi_f = float(phi)
    innov_sd = 7.0 * math.sqrt(1.0 - phi_f * phi_f)
    phase = rng.uniform(0.0, 2.0 * math.pi)
    state = rng.gauss(0.0, 7.0)
    values = {}
    for idx in range(LENGTH):
        state = phi_f * state + rng.gauss(0.0, innov_sd)
        slow = 5.0 * math.sin(2.0 * math.pi * idx / 240.0 + phase)
        trend = -5.0 * idx / (LENGTH - 1)
        values[START + idx] = int(round(100.0 + state + slow + trend))
    if missing == "heavy":
        block_start = START + rng.randrange(0, LENGTH - 60)
        for year in list(values):
            if block_start <= year < block_start + 60 or rng.random() < 0.3:
                del values[year]
    return values


def spaced_sample(rng: random.Random, pool: list, count: int) -> list:
    """Draw years one at a time, keeping a year only if it is more than
    ISOLATION_YEARS from every year already kept."""
    chosen = []
    candidates = pool[:]
    rng.shuffle(candidates)
    for year in candidates:
        if all(abs(year - other) > sea.ISOLATION_YEARS for other in chosen):
            chosen.append(year)
            if len(chosen) == count:
                break
    return sorted(chosen)


def make_events(rng: random.Random, kind: str) -> list:
    years = list(range(START, END + 1))
    if kind == "random":
        return spaced_sample(rng, years, N_EVENTS)
    if kind == "periodic":
        first = START + rng.randrange(0, 20)
        return list(range(first, END + 1, 20))
    if kind == "clustered":
        span_start = START + rng.randrange(0, LENGTH - 100)
        inside = [y for y in years if span_start <= y < span_start + 100]
        dense = spaced_sample(rng, inside, 15)
        outside = [y for y in years if all(abs(y - d) > sea.ISOLATION_YEARS for d in dense)]
        rest = spaced_sample(rng, outside, N_EVENTS)
        merged = dense[:]
        for year in rest:
            if len(merged) == N_EVENTS:
                break
            if all(abs(year - other) > sea.ISOLATION_YEARS for other in merged):
                merged.append(year)
        return sorted(merged)
    raise sea.PlanError("unknown event kind")


def good_test_p(series: dict, events: list) -> dict:
    table = sea.d_table(series, START, END, RESP)
    return sea.shift_test(table, sea.to_indices(events, START, END))


def naive_test_p(rng: random.Random, series: dict, events: list) -> Fraction:
    """The deliberately weak test: mean of event years minus mean of all other
    years, judged against random draws of the same number of years."""
    present = sorted(series)
    ev = [y for y in events if y in series]
    n = len(ev)
    total = sum(series[y] for y in present)
    m = len(present)

    def scaled_gap(ev_sum: int) -> int:
        # (ev_sum/n - (total-ev_sum)/(m-n)) * n*(m-n), an integer with the same sign
        return ev_sum * (m - n) - (total - ev_sum) * n

    obs = scaled_gap(sum(series[y] for y in ev))
    ge = 0
    le = 0
    for _ in range(NAIVE_DRAWS):
        draw = rng.sample(present, n)
        gap = scaled_gap(sum(series[y] for y in draw))
        if gap >= obs:
            ge += 1
        if gap <= obs:
            le += 1
    p_hi = Fraction(1 + ge, 1 + NAIVE_DRAWS)
    p_lo = Fraction(1 + le, 1 + NAIVE_DRAWS)
    return min(Fraction(1), 2 * min(p_hi, p_lo))


def run() -> dict:
    report = {"false_alarm": [], "power": [], "weak_test": []}
    ok = True
    config = 0
    for phi in PHIS:
        for missing in MISSING:
            for kind in EVENT_KINDS:
                config += 1
                rng = random.Random(BASE_SEED + config)
                alarms = 0
                ran = 0
                for _ in range(WORLDS):
                    series = make_series(rng, phi, missing)
                    events = make_events(rng, kind)
                    res = good_test_p(series, events)
                    if res is None:
                        continue
                    ran += 1
                    if res["p_two_sided"] <= sea.ALPHA:
                        alarms += 1
                passed = ran == WORLDS and alarms <= FALSE_ALARM_MAX
                ok = ok and passed
                report["false_alarm"].append(
                    {
                        "phi": str(phi),
                        "missing": missing,
                        "events": kind,
                        "worlds_run": ran,
                        "false_alarms": alarms,
                        "max_allowed": FALSE_ALARM_MAX,
                        "passed": passed,
                    }
                )

    # Power: a planted shift of PLANTED_SHIFT in each response year.
    for label, phi, missing, pinned in (
        ("pinned", Fraction(3, 5), "none", True),
        ("reported_only_persistent", Fraction(9, 10), "none", False),
        ("reported_only_heavy_gaps", Fraction(3, 5), "heavy", False),
    ):
        config += 1
        rng = random.Random(BASE_SEED + config)
        found = 0
        ran = 0
        for _ in range(WORLDS):
            series = make_series(rng, phi, missing)
            events = make_events(rng, "random")
            for year in events:
                for off in RESP:
                    if (year + off) in series:
                        series[year + off] += PLANTED_SHIFT
            res = good_test_p(series, events)
            if res is None:
                continue
            ran += 1
            if res["p_later"] <= Fraction(1, 40):
                found += 1
        passed = (not pinned) or (ran == WORLDS and found >= POWER_MIN)
        ok = ok and passed
        report["power"].append(
            {
                "case": label,
                "phi": str(phi),
                "missing": missing,
                "planted_shift": PLANTED_SHIFT,
                "worlds_run": ran,
                "found": found,
                "min_required": POWER_MIN if pinned else None,
                "passed": passed,
            }
        )

    # The weak test must be caught: on slowly drifting records with clustered
    # events it must exceed the false-alarm bound that the good test meets.
    config += 1
    rng = random.Random(BASE_SEED + config)
    weak_alarms = 0
    good_alarms = 0
    for _ in range(WORLDS):
        series = make_series(rng, Fraction(9, 10), "none")
        events = make_events(rng, "clustered")
        if naive_test_p(rng, series, events) <= sea.ALPHA:
            weak_alarms += 1
        res = good_test_p(series, events)
        if res is not None and res["p_two_sided"] <= sea.ALPHA:
            good_alarms += 1
    caught = weak_alarms > FALSE_ALARM_MAX
    good_ok = good_alarms <= FALSE_ALARM_MAX
    ok = ok and caught and good_ok
    report["weak_test"].append(
        {
            "phi": "9/10",
            "events": "clustered",
            "weak_test_false_alarms": weak_alarms,
            "good_test_false_alarms_same_worlds": good_alarms,
            "bound": FALSE_ALARM_MAX,
            "weak_test_caught": caught,
            "good_test_within_bound": good_ok,
        }
    )
    report["all_pinned_bounds_held"] = ok
    return report


def main() -> int:
    report = run()
    sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 0 if report["all_pinned_bounds_held"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
