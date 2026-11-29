#!/usr/bin/env python3
"""Exact event-alignment test for an annual record.

Everything here is integer or exact-rational arithmetic. There is no
randomness and no floating point: the same inputs always give the same
numbers. The rules implemented are the ones fixed in PLAN.md, section by
section. Nothing in this file reads a data file.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Dict, List, Optional, Sequence, Tuple


class PlanError(Exception):
    """Raised when an input breaks a rule the plan states."""


BASE_OFFSETS: Tuple[int, ...] = (-5, -4, -3, -2, -1)
MIN_BASE = 3
MIN_RESP = 1
MIN_EVENTS = 8
MIN_SHIFTS = 400
SHIFT_GUARD = 3
SCALE = 120  # lets a mean of 1 or 2 values minus a mean of 3, 4 or 5 values stay an integer
ISOLATION_YEARS = 5
PLACEBO_LAG = -10
PLACEBO_CLEAR_AFTER = 2
REFERENCE_YEAR = 1991
ALPHA = Fraction(1, 20)

# Mean elements for 3000 BC to 3000 AD, JPL "Approximate Positions of the
# Planets", Table 2a: mean longitude at J2000.0 (degrees) and its rate
# (degrees per Julian century).
JUPITER_L0 = Fraction("34.33479152")
JUPITER_RATE = Fraction("3034.90371757")
SATURN_L0 = Fraction("50.07571329")
SATURN_RATE = Fraction("1222.11494724")


def check_int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PlanError(f"{what} must be an integer, got {type(value).__name__}")
    return value


def check_window(start: int, end: int) -> int:
    check_int(start, "window start")
    check_int(end, "window end")
    if end - start + 1 < 2 * SHIFT_GUARD + MIN_SHIFTS:
        raise PlanError("window too short for the shift test")
    return end - start + 1


def d_table(
    series: Dict[int, int], start: int, end: int, resp_offsets: Sequence[int]
) -> List[Optional[int]]:
    """For every year in the window: SCALE * (mean of response years minus mean
    of the five years before), or None where the plan's validity rules fail.

    A year is valid only if every year it refers to lies inside the window, at
    least MIN_RESP response values exist, and at least MIN_BASE baseline values
    exist.
    """
    length = check_window(start, end)
    if not resp_offsets or len(set(resp_offsets)) != len(resp_offsets):
        raise PlanError("response offsets must be distinct and non-empty")
    if len(resp_offsets) > 2:
        raise PlanError("at most two response offsets are supported")
    for off in resp_offsets:
        check_int(off, "response offset")
        if off < 0:
            raise PlanError("response offsets must not precede the event year")
    for year, value in series.items():
        check_int(year, "series year")
        check_int(value, "series value")
    lo_off = min(BASE_OFFSETS)
    hi_off = max(resp_offsets)
    table: List[Optional[int]] = []
    for idx in range(length):
        year = start + idx
        if year + lo_off < start or year + hi_off > end:
            table.append(None)
            continue
        resp = [series[year + off] for off in resp_offsets if (year + off) in series]
        base = [series[year + off] for off in BASE_OFFSETS if (year + off) in series]
        if len(resp) < MIN_RESP or len(base) < MIN_BASE:
            table.append(None)
            continue
        table.append((SCALE // len(resp)) * sum(resp) - (SCALE // len(base)) * sum(base))
    return table


def statistic(table: Sequence[Optional[int]], idxs: Sequence[int]) -> Optional[Tuple[int, int]]:
    """Sum and count of the valid table entries at the given positions, or
    None if fewer than MIN_EVENTS are valid. The mean shift is sum/(SCALE*count)."""
    vals = [table[i] for i in idxs if table[i] is not None]
    if len(vals) < MIN_EVENTS:
        return None
    return (sum(vals), len(vals))


def mean_shift(stat: Tuple[int, int]) -> Fraction:
    return Fraction(stat[0], SCALE * stat[1])


def shift_test(table: Sequence[Optional[int]], idxs: Sequence[int]) -> Optional[dict]:
    """Compare the observed statistic with the statistic at every circular
    shift of the event positions (plan section 5). Returns None if the test
    cannot be run under the plan's minimum counts."""
    length = len(table)
    for i in idxs:
        check_int(i, "event index")
        if i < 0 or i >= length:
            raise PlanError("event index outside the window")
    if len(set(idxs)) != len(idxs):
        raise PlanError("duplicate event positions")
    obs = statistic(table, idxs)
    if obs is None:
        return None
    ge = 0
    le = 0
    counted = 0
    for shift in range(SHIFT_GUARD, length - SHIFT_GUARD + 1):
        stat = statistic(table, [(i + shift) % length for i in idxs])
        if stat is None:
            continue
        counted += 1
        lhs = stat[0] * obs[1]
        rhs = obs[0] * stat[1]
        if lhs >= rhs:
            ge += 1
        if lhs <= rhs:
            le += 1
    if counted < MIN_SHIFTS:
        return None
    p_hi = Fraction(1 + ge, 1 + counted)
    p_lo = Fraction(1 + le, 1 + counted)
    p_two = min(Fraction(1), 2 * min(p_hi, p_lo))
    return {
        "valid_events": obs[1],
        "sum_scaled": obs[0],
        "mean_shift": mean_shift(obs),
        "shifts_counted": counted,
        "shifts_at_least_observed": ge,
        "shifts_at_most_observed": le,
        "p_later": p_hi,
        "p_earlier": p_lo,
        "p_two_sided": p_two,
    }


def holm(pvalues: Sequence[Tuple[str, Fraction]]) -> Dict[str, Fraction]:
    """Holm step-down adjusted p-values, exact."""
    names = [name for name, _ in pvalues]
    if len(set(names)) != len(names):
        raise PlanError("duplicate test names")
    for _, p in pvalues:
        if not isinstance(p, Fraction) or p <= 0 or p > 1:
            raise PlanError("p-values must be exact rationals in (0, 1]")
    ordered = sorted(pvalues, key=lambda item: (item[1], item[0]))
    m = len(ordered)
    out: Dict[str, Fraction] = {}
    running = Fraction(0)
    for rank, (name, p) in enumerate(ordered):
        adj = min(Fraction(1), (m - rank) * p)
        running = max(running, adj)
        out[name] = running
    return out


def qualifying_years(nh: Dict[int, Fraction]) -> List[int]:
    """Years whose Northern Hemisphere injection is at least that of the
    reference year in the same table (plan section 3)."""
    if REFERENCE_YEAR not in nh:
        raise PlanError("reference year missing from the eruption table")
    threshold = nh[REFERENCE_YEAR]
    if not isinstance(threshold, Fraction) or threshold <= 0:
        raise PlanError("reference-year injection must be a positive exact number")
    for year, value in nh.items():
        check_int(year, "eruption year")
        if not isinstance(value, Fraction):
            raise PlanError("injection values must be exact rationals")
    return sorted(year for year, value in nh.items() if value >= threshold)


def eruption_events(nh: Dict[int, Fraction], start: int, end: int) -> List[int]:
    """Qualifying years inside the window that have no other qualifying year
    in the five years before them."""
    check_window(start, end)
    qual = qualifying_years(nh)
    qual_set = set(qual)
    kept = []
    for year in qual:
        if year < start or year > end:
            continue
        if any((year - back) in qual_set for back in range(1, ISOLATION_YEARS + 1)):
            continue
        kept.append(year)
    return kept


def shifted_placebo(nh: Dict[int, Fraction], start: int, end: int) -> List[int]:
    """Kept eruption years moved ten years earlier, dropping any that would
    sit within five years after or two years before a qualifying eruption."""
    qual_set = set(qualifying_years(nh))
    out = []
    for year in eruption_events(nh, start, end):
        placebo = year + PLACEBO_LAG
        if placebo < start or placebo > end:
            continue
        if any(
            (placebo + off) in qual_set
            for off in range(-ISOLATION_YEARS, PLACEBO_CLEAR_AFTER + 1)
        ):
            continue
        out.append(placebo)
    return sorted(set(out))


def conjunction_years(start: int, end: int) -> List[int]:
    """Calendar years holding a mean Jupiter-Saturn conjunction: the instants
    at which the two mean longitudes are equal (plan section 3)."""
    check_window(start, end)
    gap0 = SATURN_L0 - JUPITER_L0
    rate = JUPITER_RATE - SATURN_RATE
    if rate <= 0:
        raise PlanError("Jupiter must gain on Saturn")
    years = []
    k_lo = ((Fraction(start - 2000, 100) * rate - gap0) / 360).__floor__() - 1
    k_hi = ((Fraction(end + 1 - 2000, 100) * rate - gap0) / 360).__ceil__() + 1
    for k in range(k_lo, k_hi + 1):
        centuries = (gap0 + 360 * k) / rate
        year = (2000 + 100 * centuries).__floor__()
        if start <= year <= end:
            years.append(year)
    return sorted(set(years))


def to_indices(years: Sequence[int], start: int, end: int) -> List[int]:
    out = []
    for year in years:
        check_int(year, "event year")
        if year < start or year > end:
            raise PlanError("event year outside the window")
        out.append(year - start)
    if len(set(out)) != len(out):
        raise PlanError("duplicate event years")
    return out


C1_STATES = ("reject", "not_reject", "not_run")
C2_STATES = ("reject_later", "reject_earlier", "not_reject", "not_run")


def outcome(controls_fire: bool, c1: str, c2: str) -> str:
    """The plan's outcome table (section 7). Every reachable combination maps
    to exactly one outcome."""
    if not isinstance(controls_fire, bool):
        raise PlanError("controls_fire must be a boolean")
    if c1 not in C1_STATES or c2 not in C2_STATES:
        raise PlanError("unknown test state")
    if controls_fire:
        return "INSTRUMENT_UNSAFE"
    if c1 == "not_run":
        return "POSITIVE_CONTROL_NOT_RUN"
    if c1 == "not_reject":
        return "POSITIVE_CONTROL_MISSED"
    if c2 == "reject_later":
        return "CALIBRATED__KYOTO_LATER_AFTER_ERUPTIONS"
    if c2 == "reject_earlier":
        return "CALIBRATED__KYOTO_EARLIER_AFTER_ERUPTIONS"
    if c2 == "not_reject":
        return "CALIBRATED__KYOTO_NO_DETECTED_SHIFT"
    return "CALIBRATED__KYOTO_NOT_RUN"
