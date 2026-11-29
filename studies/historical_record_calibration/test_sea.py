#!/usr/bin/env python3
"""Known-answer and must-fail tests for sea.py.

No assert statements are used, so the tests behave the same under
`python3 -O`. Prints one line and exits 0 on success; raises on failure.
"""
from __future__ import annotations

from fractions import Fraction
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sea  # noqa: E402


class TestFailure(Exception):
    pass


def check(condition: bool, label: str) -> None:
    if condition is not True:
        raise TestFailure(label)


def must_refuse(fn, label: str) -> None:
    try:
        fn()
    except sea.PlanError:
        return
    raise TestFailure(f"{label}: expected a refusal, but the call was accepted")


START, END = 1000, 1499  # 500 years


def flat_series(value: int = 100) -> dict:
    return {year: value for year in range(START, END + 1)}


def test_d_table_known_answers() -> None:
    series = flat_series()
    series[1200] = 110
    series[1201] = 120
    table = sea.d_table(series, START, END, (0, 1))
    # after = (110+120)/2 = 115, before = 100 -> 15 days -> 15*120
    check(table[1200 - START] == 15 * sea.SCALE, "d_table full window")
    # year 1201: after = (120+100)/2 = 110, before = (100*4+110)/5 = 102 -> 8
    check(table[1201 - START] == 8 * sea.SCALE, "d_table overlapping baseline")
    # edges: first five years have no room for a baseline, last year no room for t+1
    check(all(table[i] is None for i in range(5)), "d_table left edge")
    check(table[4] is None and table[5] is not None, "d_table first valid year")
    check(table[-1] is None and table[-2] is not None, "d_table right edge")
    # missing values: only two baseline years present -> invalid; three -> valid
    gappy = flat_series()
    for year in (1295, 1296, 1297):
        del gappy[year]
    check(sea.d_table(gappy, START, END, (0, 1))[1300 - START] is None, "two baseline values refused")
    gappy[1297] = 100
    tab = sea.d_table(gappy, START, END, (0, 1))
    check(tab[1300 - START] == 0, "three baseline values accepted")
    # one response value is enough; none is not
    lone = flat_series()
    del lone[1301]
    lone[1300] = 107
    check(sea.d_table(lone, START, END, (0, 1))[1300 - START] == 7 * sea.SCALE, "single response value")
    del lone[1300]
    check(sea.d_table(lone, START, END, (0, 1))[1300 - START] is None, "no response value refused")
    # Kyoto-style offsets
    k = flat_series()
    k[1301] = 104
    k[1302] = 108
    check(sea.d_table(k, START, END, (1, 2))[1300 - START] == 6 * sea.SCALE, "offsets (1, 2)")


def test_statistic_and_shift() -> None:
    series = flat_series()
    events = list(range(1100, 1100 + 20 * 12, 20))  # 12 events, 20 years apart
    for year in events:
        series[year] += 10
        series[year + 1] += 10
    table = sea.d_table(series, START, END, (0, 1))
    idxs = sea.to_indices(events, START, END)
    stat = sea.statistic(table, idxs)
    check(stat is not None and sea.mean_shift(stat) == Fraction(10), "planted mean shift recovered exactly")
    res = sea.shift_test(table, idxs)
    check(res is not None, "shift test ran")
    check(res["valid_events"] == 12, "valid event count")
    check(res["mean_shift"] == Fraction(10), "mean shift in result")
    # 500-year window: shifts 3..497 inclusive = 495; all computable here
    check(res["shifts_counted"] == 495, "shift count")
    check(res["shifts_at_least_observed"] == 0, "no shift reaches a perfectly aligned plant")
    check(res["p_later"] == Fraction(1, 496), "smallest reachable p")
    check(res["p_earlier"] == Fraction(1), "opposite tail is 1")
    check(res["p_two_sided"] == Fraction(2, 496), "two-sided p")
    # a flat record gives every shift a tie: p must be 1, never small
    flat = sea.d_table(flat_series(), START, END, (0, 1))
    tie = sea.shift_test(flat, idxs)
    check(tie["p_later"] == Fraction(1) and tie["p_two_sided"] == Fraction(1), "ties are counted against the claim")
    # too few valid events -> not run
    check(sea.shift_test(table, idxs[:7]) is None, "seven events is not run")
    check(sea.statistic(table, idxs[:8]) is not None, "eight events is run")
    # mirrored plant gives the same p on the other tail
    neg = flat_series()
    for year in events:
        neg[year] -= 10
        neg[year + 1] -= 10
    rneg = sea.shift_test(sea.d_table(neg, START, END, (0, 1)), idxs)
    check(rneg["p_earlier"] == Fraction(1, 496) and rneg["p_later"] == Fraction(1), "mirror symmetry")


def test_holm() -> None:
    adj = sea.holm([("a", Fraction(1, 100)), ("b", Fraction(1, 30))])
    check(adj["a"] == Fraction(1, 50) and adj["b"] == Fraction(1, 30), "Holm two tests")
    adj = sea.holm([("a", Fraction(1, 30)), ("b", Fraction(1, 30)), ("c", Fraction(1, 2)), ("d", Fraction(1))])
    check(adj["a"] == Fraction(4, 30) and adj["b"] == Fraction(4, 30), "Holm ties stay monotone")
    check(adj["c"] == Fraction(1) and adj["d"] == Fraction(1), "Holm caps at 1")
    check(sea.holm([]) == {}, "Holm of nothing")
    must_refuse(lambda: sea.holm([("a", Fraction(0))]), "p of zero")
    must_refuse(lambda: sea.holm([("a", Fraction(3, 2))]), "p above one")
    must_refuse(lambda: sea.holm([("a", 0.01)]), "float p")
    must_refuse(lambda: sea.holm([("a", Fraction(1, 2)), ("a", Fraction(1, 3))]), "duplicate names")


def test_event_lists() -> None:
    nh = {
        1991: Fraction(15),
        1258: Fraction(100),
        1260: Fraction(20),  # within five years after 1258 -> dropped
        1300: Fraction(14),  # below threshold
        1400: Fraction(15),  # exactly at threshold -> qualifies
        1247: Fraction(30),  # outside the window, but blocks 1250
        1250: Fraction(40),
        1600: Fraction(50),
        1606: Fraction(50),  # six years after -> kept
        1895: Fraction(60),
    }
    kept = sea.eruption_events(nh, 1250, 1900)
    check(kept == [1258, 1400, 1600, 1606, 1895], "eruption list with isolation rule")
    plc = sea.shifted_placebo(nh, 1250, 1900)
    # 1258-10 outside window; 1400-10=1390 ok; 1600-10=1590 ok;
    # 1606-10=1596: qualifying 1600 lies outside [1591, 1598] -> ok; 1895-10=1885 ok
    check(plc == [1390, 1590, 1596, 1885], "shifted placebo list")
    nh2 = dict(nh)
    nh2[1598] = Fraction(99)
    check(1596 not in sea.shifted_placebo(nh2, 1250, 1900), "placebo next to an eruption is dropped")
    missing_ref = {y: v for y, v in nh.items() if y != 1991}
    must_refuse(lambda: sea.eruption_events(missing_ref, 1250, 1900), "missing reference year")
    zero_ref = dict(nh)
    zero_ref[1991] = Fraction(0)
    must_refuse(lambda: sea.eruption_events(zero_ref, 1250, 1900), "zero reference value")
    float_tab = dict(nh)
    float_tab[1500] = 20.0
    must_refuse(lambda: sea.eruption_events(float_tab, 1250, 1900), "float injection value")

    conj = sea.conjunction_years(1250, 1900)
    check(all(y in conj for y in (1583, 1603, 1623)), "known conjunction years")
    gaps = [b - a for a, b in zip(conj, conj[1:])]
    check(set(gaps) <= {19, 20}, "conjunction spacing is 19 or 20 years")
    check(len(conj) == 32, "conjunction count in the Kyoto window")


def test_refusals() -> None:
    good = flat_series()
    must_refuse(lambda: sea.d_table({1000: 1.5}, START, END, (0, 1)), "float series value")
    must_refuse(lambda: sea.d_table({1000: True}, START, END, (0, 1)), "boolean series value")
    must_refuse(lambda: sea.d_table({"1000": 1}, START, END, (0, 1)), "string year")
    must_refuse(lambda: sea.d_table(good, START, END, ()), "empty response offsets")
    must_refuse(lambda: sea.d_table(good, START, END, (0, 0)), "repeated response offsets")
    must_refuse(lambda: sea.d_table(good, START, END, (-1, 0)), "response before the event")
    must_refuse(lambda: sea.d_table(good, START, END, (0, 1, 2)), "three response offsets")
    must_refuse(lambda: sea.d_table(good, 1000, 1100, (0, 1)), "window too short")
    table = sea.d_table(good, START, END, (0, 1))
    must_refuse(lambda: sea.shift_test(table, [10, 10, 30, 40, 50, 60, 70, 80]), "duplicate events")
    must_refuse(lambda: sea.shift_test(table, [10, 20, 30, 40, 50, 60, 70, 500]), "event outside window")
    must_refuse(lambda: sea.to_indices([999], START, END), "event year before window")
    must_refuse(lambda: sea.to_indices([1200, 1200], START, END), "duplicate event years")


def test_minimum_counts_at_their_edges() -> None:
    # Smallest window the plan allows: 2*3 + 400 = 406 years. One less is refused.
    lo, hi = 1000, 1405
    small = {year: 100 for year in range(lo, hi + 1)}
    table = sea.d_table(small, lo, hi, (0, 1))
    check(len(table) == 406, "406-year window accepted")
    must_refuse(lambda: sea.d_table(small, lo, hi - 1, (0, 1)), "405-year window refused")
    # In a 406-year window there are 401 shifts (3..403). Positions 0..4 and 405
    # cannot hold an event. Nine events, one pair five apart: exactly one shift
    # puts both of that pair on invalid positions, leaving seven valid events,
    # so exactly 400 shifts are counted. That is the minimum and must be run.
    nine = [50, 55, 80, 100, 120, 140, 160, 180, 200]
    res = sea.shift_test(table, nine)
    check(res is not None and res["shifts_counted"] == 400, "exactly 400 counted shifts is run")
    # A second pair five apart removes one more shift: 399 counted, not run.
    nine_b = [50, 55, 80, 85, 120, 140, 160, 180, 200]
    check(sea.shift_test(table, nine_b) is None, "399 counted shifts is not run")
    # Observed list has only seven valid events (one sits where no baseline
    # fits), though shifted copies have eight. The test must say "not run",
    # not fail part-way.
    eight = [2, 60, 80, 100, 120, 140, 160, 180]
    check(sea.statistic(table, eight) is None, "seven valid of eight is below the minimum")
    check(sea.shift_test(table, eight) is None, "too few observed events is not run even if shifts have enough")


def test_conjunction_rate_guard() -> None:
    saved = sea.JUPITER_RATE
    try:
        sea.JUPITER_RATE = sea.SATURN_RATE
        must_refuse(lambda: sea.conjunction_years(1250, 1900), "equal mean motions refused")
        sea.JUPITER_RATE = sea.SATURN_RATE - 1
        must_refuse(lambda: sea.conjunction_years(1250, 1900), "Jupiter slower than Saturn refused")
    finally:
        sea.JUPITER_RATE = saved
    check(1623 in sea.conjunction_years(1250, 1900), "constants restored")


def test_outcome_table() -> None:
    seen = {}
    for fire in (True, False):
        for c1 in sea.C1_STATES:
            for c2 in sea.C2_STATES:
                seen[(fire, c1, c2)] = sea.outcome(fire, c1, c2)
    check(len(seen) == 24, "24 reachable combinations")
    check(all(isinstance(v, str) and v for v in seen.values()), "every combination has one outcome")
    check(all(seen[(True, a, b)] == "INSTRUMENT_UNSAFE" for a in sea.C1_STATES for b in sea.C2_STATES), "controls dominate")
    check(all(seen[(False, "not_reject", b)] == "POSITIVE_CONTROL_MISSED" for b in sea.C2_STATES), "missed positive control dominates Kyoto")
    check(all(seen[(False, "not_run", b)] == "POSITIVE_CONTROL_NOT_RUN" for b in sea.C2_STATES), "unrun positive control dominates Kyoto")
    calibrated = {seen[(False, "reject", b)] for b in sea.C2_STATES}
    check(len(calibrated) == 4 and all(v.startswith("CALIBRATED__") for v in calibrated), "four distinct calibrated outcomes")
    check(len(set(seen.values())) == 7, "seven outcomes in all")
    must_refuse(lambda: sea.outcome(False, "maybe", "not_run"), "unknown C1 state")
    must_refuse(lambda: sea.outcome(False, "reject", "later"), "unknown C2 state")
    must_refuse(lambda: sea.outcome(0, "reject", "not_run"), "non-boolean controls flag")


def main() -> int:
    test_d_table_known_answers()
    test_statistic_and_shift()
    test_holm()
    test_event_lists()
    test_refusals()
    test_minimum_counts_at_their_edges()
    test_conjunction_rate_guard()
    test_outcome_table()
    sys.stdout.write("TEST_SEA_OK\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
