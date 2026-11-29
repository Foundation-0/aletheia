#!/usr/bin/env python3
"""
second.py -- independent second implementation of PLAN.md sections 2 to 7.

Written from PLAN.md and PARSING.md alone.  Python 3 standard library only.
Exact arithmetic only: every number that can influence a decision is an int
or a fractions.Fraction.  The only non-exact things in this file are the
decimal *strings* written next to each fraction for the reader's convenience;
they are produced by integer division and are never read back.

Usage:  python3 -I second.py <data_dir> <output_json>
"""

import hashlib
import json
import os
import re
import sys
from fractions import Fraction

# --------------------------------------------------------------------------
# Constants taken from the plan
# --------------------------------------------------------------------------

WINDOW_START_FLOOR = 1250          # section 3
WINDOW_END = 1900                  # section 3
REFERENCE_YEAR = 1991              # section 3 (Pinatubo)
BEFORE_SPAN = 5                    # section 4: t-5 .. t-1
MIN_BEFORE = 3                     # section 4
MIN_AFTER = 1                      # section 4
MIN_VALID_EVENTS = 8               # section 4
SHIFT_FROM = 3                     # section 5: s from 3 ...
SHIFT_TO_BACKOFF = 3               # section 5: ... to L-3
MIN_SHIFTS = 400                   # section 5
LEVEL = Fraction(1, 20)            # section 6
RESPONSE = {"burgundy": (0, 1),    # section 4: t and t+1
            "kyoto": (1, 2)}       # section 4: t+1 and t+2

# Mean-longitude constants, section 3 (as decimal strings -> exact Fractions)
JUP_L0 = Fraction("34.33479152")
JUP_RATE = Fraction("3034.90371757")
SAT_L0 = Fraction("50.07571329")
SAT_RATE = Fraction("1222.11494724")
CONJ_OFFSET = Fraction("15.74092177")       # as printed in the plan
CONJ_RATE = Fraction("1812.78877033")       # as printed in the plan


class ParseError(Exception):
    pass


class StopAndAmend(Exception):
    pass


# --------------------------------------------------------------------------
# Reading the three files (PARSING.md)
# --------------------------------------------------------------------------

def file_lines(path):
    """Return (raw bytes, list of lines without the trailing newline).

    Bytes are mapped one-to-one to characters (latin-1), so nothing in the
    documentation part of a file can make the read fail; every data field is
    then matched against an ASCII-only pattern.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    lines = raw.decode("latin-1").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return raw, lines


_INT = re.compile(r"[0-9]+\Z")
_ONE_DECIMAL = re.compile(r"(-?)([0-9]+)\.([0-9])\Z")
_DECIMAL = re.compile(r"[0-9]+\.[0-9]+\Z")


def parse_kyoto(lines):
    """-> (listed_years, {year: day-of-year as int})."""
    header_seen = False
    listed = []
    values = {}
    for n, line in enumerate(lines, 1):
        if line.endswith("\r"):
            line = line[:-1]
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if not header_seen:
            if fields != ["age_CE", "DOY", "MDD", "source", "ref"]:
                raise ParseError("kyoto line %d: expected header, got %r" % (n, line))
            header_seen = True
            continue
        if len(fields) != 5:
            raise ParseError("kyoto line %d: %d fields, expected 5" % (n, len(fields)))
        if not _INT.match(fields[0]):
            raise ParseError("kyoto line %d: bad year %r" % (n, fields[0]))
        year = int(fields[0])
        if year in listed:
            raise ParseError("kyoto line %d: year %d repeated" % (n, year))
        if listed and year != listed[-1] + 1:
            raise ParseError("kyoto line %d: year %d does not follow %d" % (n, year, listed[-1]))
        listed.append(year)
        if fields[1] == "":
            continue
        if not _INT.match(fields[1]):
            raise ParseError("kyoto line %d: bad day-of-year %r" % (n, fields[1]))
        values[year] = int(fields[1])
    if not header_seen:
        raise ParseError("kyoto: header line not found")
    return listed, values


def parse_burgundy(lines):
    """-> (listed_years, {year: harvest date in whole tenths of a day})."""
    state = "before"
    listed = []
    values = {}
    for n, line in enumerate(lines, 1):
        line = line.rstrip("\r")
        if state == "before":
            if line.rstrip(" ") == "Year     Harvest date":
                state = "table"
            continue
        if line.startswith("2. Summer Temperature"):
            state = "done"
            break
        if line.strip(" ") == "":
            continue
        parts = line.split()
        if len(parts) not in (1, 2) or not _INT.match(parts[0]):
            raise ParseError("burgundy line %d: unexpected row %r" % (n, line))
        year = int(parts[0])
        if year in listed:
            raise ParseError("burgundy line %d: year %d repeated" % (n, year))
        if listed and year != listed[-1] + 1:
            raise ParseError("burgundy line %d: year %d does not follow %d" % (n, year, listed[-1]))
        listed.append(year)
        if len(parts) == 1:
            continue                         # a year and nothing else: no date
        m = _ONE_DECIMAL.match(parts[1])
        if not m:
            raise ParseError("burgundy line %d: bad value %r" % (n, parts[1]))
        tenths = int(m.group(2)) * 10 + int(m.group(3))
        values[year] = -tenths if m.group(1) == "-" else tenths
    if state != "done":
        raise ParseError("burgundy: first table not found or not terminated")
    return listed, values


def parse_eruptions(lines):
    """-> {year: Northern Hemisphere injection as an exact Fraction (Tg)}."""
    started = False
    nh = {}
    order = []
    for n, line in enumerate(lines, 1):
        line = line.rstrip("\r")
        if not started:
            if line.startswith("Year     NH"):
                started = True
            continue
        if line.strip(" ") == "":
            continue
        parts = line.split()
        if len(parts) == 5 and parts[4] == "***":
            parts = parts[:4]
        if len(parts) != 4:
            raise ParseError("eruptions line %d: unexpected row %r" % (n, line))
        if not _INT.match(parts[0]) or not all(_DECIMAL.match(p) for p in parts[1:]):
            raise ParseError("eruptions line %d: unexpected row %r" % (n, line))
        year = int(parts[0])
        if year in nh:
            raise ParseError("eruptions line %d: year %d repeated" % (n, year))
        nh[year] = Fraction(parts[1])        # Fraction('15.05') is exact
        order.append(year)
    if not started:
        raise ParseError("eruptions: header line not found")
    if sorted(order) != list(range(501, 2001)):
        raise ParseError("eruptions: table does not list every year 501..2000 exactly once")
    return nh


# --------------------------------------------------------------------------
# Section 3: windows and event lists
# --------------------------------------------------------------------------

def qualifying_years(nh, reference_year=REFERENCE_YEAR):
    if reference_year not in nh or nh[reference_year] <= 0:
        raise StopAndAmend("no positive Northern Hemisphere value for %d" % reference_year)
    ref = nh[reference_year]
    return ref, sorted(y for y, v in nh.items() if v >= ref)


def kept_eruptions(qualifying, first, last, require_window=True):
    """Qualifying years in the window with no other qualifying year in t-5..t-1.
    Qualifying years anywhere in the table count for the exclusion."""
    q = set(qualifying)
    out = []
    for y in sorted(q):
        if require_window and not (first <= y <= last):
            continue
        if any((y - k) in q for k in range(1, BEFORE_SPAN + 1)):
            continue
        out.append(y)
    return out


def shifted_eruptions(kept, qualifying, first, last):
    """Kept year minus 10, if in the window and no qualifying year in [s-5, s+2]."""
    q = set(qualifying)
    out = []
    for v in kept:
        s = v - 10
        if not (first <= s <= last):
            continue
        if any((s + j) in q for j in range(-5, 3)):      # s-5 .. s+2 inclusive
            continue
        out.append(s)
    return sorted(out)


def conjunction_year(k):
    """floor(2000 + 100 * T_k),  T_k = (15.74092177 + 360 k) / 1812.78877033."""
    value = 2000 + 100 * (CONJ_OFFSET + 360 * k) / CONJ_RATE     # exact Fraction
    return value.numerator // value.denominator                   # floor, also for negatives


def conjunction_years(first, last):
    # k bounds from 2000 + 100 T_k in [first, last+1), widened by one each side
    lo = ((Fraction(first - 2000, 100) * CONJ_RATE) - CONJ_OFFSET) / 360
    hi = ((Fraction(last + 1 - 2000, 100) * CONJ_RATE) - CONJ_OFFSET) / 360
    k_lo = lo.numerator // lo.denominator - 1
    k_hi = hi.numerator // hi.denominator + 2
    years = []
    for k in range(k_lo, k_hi + 1):
        y = conjunction_year(k)
        if first <= y <= last:
            years.append(y)
    return years


# --------------------------------------------------------------------------
# Section 4: the measured quantity
# --------------------------------------------------------------------------

def d_table(values, first, last, response, window_rule="strict"):
    """{t: D(t)} for every valid t of the window, in the record's own integer
    unit (Fraction).

    window_rule="strict" (plan wording, the verdict): if any year referred to
        (t-5..t-1 and the response years) lies outside the window, t is not
        valid.  Only values of years inside the window are ever used.
    window_rule="outside_missing" (alternative reading, reported separately):
        a year outside the window is treated as having no value.
    window_rule="outside_used" (diagnostic only, contradicts the plan): the
        window restricts the event year only; file values outside it are used.
    """
    if window_rule not in ("strict", "outside_missing", "outside_used"):
        raise ValueError(window_rule)
    table = {}
    for t in range(first, last + 1):
        before_years = list(range(t - BEFORE_SPAN, t))
        after_years = [t + o for o in response]
        outside = [y for y in before_years + after_years if y < first or y > last]
        if window_rule == "strict" and outside:
            continue
        usable = (lambda y: y in values) if window_rule == "outside_used" else \
                 (lambda y: first <= y <= last and y in values)
        b = [values[y] for y in before_years if usable(y)]
        a = [values[y] for y in after_years if usable(y)]
        if len(a) < MIN_AFTER or len(b) < MIN_BEFORE:
            continue
        table[t] = Fraction(sum(a), len(a)) - Fraction(sum(b), len(b))
    return table


def mean_shift(table, years, min_valid):
    """(T or None, number of valid years)."""
    ds = [table[y] for y in years if y in table]
    if len(ds) < min_valid or not ds:
        return None, len(ds)
    return sum(ds, Fraction(0)) / len(ds), len(ds)


# --------------------------------------------------------------------------
# Section 5: sliding the event list
# --------------------------------------------------------------------------

def slide(events, first, last, s):
    """Move every event year by s positions, wrapping around the window end."""
    L = last - first + 1
    return [first + ((y - first + s) % L) for y in events]


def sliding_test(table, events, first, last,
                 min_valid=MIN_VALID_EVENTS, min_shifts=MIN_SHIFTS,
                 shift_min_valid=None, slide_only_valid=False,
                 shift_last_backoff=SHIFT_TO_BACKOFF):
    """Sections 4 and 5 for one record and one event list.

    shift_min_valid: number of valid years a shifted list needs for its T to
        count as computable (default: same as min_valid, "the same validity
        rules").
    slide_only_valid: slide only the events valid at shift 0 (alternative).
    """
    if shift_min_valid is None:
        shift_min_valid = min_valid
    L = last - first + 1
    for y in events:
        if not (first <= y <= last):
            raise ValueError("event year %d outside window" % y)
    res = {"n_events_in_list": len(events)}
    valid = [y for y in events if y in table]
    res["valid_events"] = valid
    res["n_valid"] = len(valid)
    T_obs, _ = mean_shift(table, events, min_valid)
    if T_obs is None:
        res["run"] = False
        res["not_run_reason"] = "fewer than %d valid event years (%d)" % (min_valid, len(valid))
        return res
    res["T"] = T_obs
    to_slide = valid if slide_only_valid else list(events)
    counted = n_ge = n_le = 0
    shifts = range(SHIFT_FROM, L - shift_last_backoff + 1)
    for s in shifts:
        T_s, _ = mean_shift(table, slide(to_slide, first, last, s), shift_min_valid)
        if T_s is None:
            continue
        counted += 1
        if T_s >= T_obs:
            n_ge += 1
        if T_s <= T_obs:
            n_le += 1
    res["shifts_tried"] = len(shifts)
    res["shift_first"] = SHIFT_FROM
    res["shift_last"] = L - shift_last_backoff
    res["shifts_counted"] = counted
    res["n_ge"] = n_ge
    res["n_le"] = n_le
    if counted < min_shifts:
        res["run"] = False
        res["not_run_reason"] = "fewer than %d shifts counted (%d)" % (min_shifts, counted)
        return res
    res["run"] = True
    res["p_later"] = Fraction(1 + n_ge, 1 + counted)
    res["p_earlier"] = Fraction(1 + n_le, 1 + counted)
    res["p_two_sided"] = min(Fraction(1), 2 * min(res["p_later"], res["p_earlier"]))
    return res


# --------------------------------------------------------------------------
# Section 6: Holm step-down adjustment
# --------------------------------------------------------------------------

def holm(pvalues):
    """{name: p} -> {name: Holm-adjusted p}.  Sorted ascending, the i-th
    smallest (i = 1..m) is multiplied by (m - i + 1), capped at 1, and made
    non-decreasing by a running maximum.  Equal p-values therefore always get
    equal adjusted values, whatever order they are taken in."""
    m = len(pvalues)
    order = sorted(pvalues, key=lambda name: (pvalues[name], name))
    out = {}
    running = Fraction(0)
    for i, name in enumerate(order):
        candidate = min(Fraction(1), (m - i) * pvalues[name])
        running = max(running, candidate)
        out[name] = running
    return out


# --------------------------------------------------------------------------
# Section 7: outcome table
# --------------------------------------------------------------------------

def outcome_line(controls_fire, c1_state, c2_state):
    if controls_fire:
        return "INSTRUMENT_UNSAFE"
    if c1_state == "not run":
        return "POSITIVE_CONTROL_NOT_RUN"
    if c1_state == "not reject":
        return "POSITIVE_CONTROL_MISSED"
    if c1_state != "reject":
        raise ValueError(c1_state)
    return {"reject-later": "CALIBRATED__KYOTO_LATER_AFTER_ERUPTIONS",
            "reject-earlier": "CALIBRATED__KYOTO_EARLIER_AFTER_ERUPTIONS",
            "not reject": "CALIBRATED__KYOTO_NO_DETECTED_SHIFT",
            "not run": "CALIBRATED__KYOTO_NOT_RUN"}[c2_state]


# --------------------------------------------------------------------------
# Putting it together
# --------------------------------------------------------------------------

TESTS = [  # name, record, event list, p-value used, family
    ("C1", "burgundy", "V", "p_later", "confirmatory"),
    ("C2", "kyoto", "V", "p_two_sided", "confirmatory"),
    ("N1", "burgundy", "A", "p_two_sided", "control"),
    ("N2", "kyoto", "A", "p_two_sided", "control"),
    ("N3", "burgundy", "S", "p_two_sided", "control"),
    ("N4", "kyoto", "S", "p_two_sided", "control"),
]


def analyse(records, nh, window_rule="strict", shift_min_valid=None,
            slide_only_valid=False, shift_last_backoff=SHIFT_TO_BACKOFF,
            kept_for_S_requires_window=True):
    """records: {"burgundy": {"values": {year: int}, "scale": 10, ...}, "kyoto": {...}}.
    Returns a dict of exact results (Fractions, ints, strings)."""
    ref, qual = qualifying_years(nh)
    out = {"reference_value": ref, "qualifying_years": qual, "records": {}, "tests": {}}

    lists = {}
    for name, rec in records.items():
        first, last = rec["first"], rec["last"]
        V = kept_eruptions(qual, first, last)
        kept_for_S = V if kept_for_S_requires_window else kept_eruptions(qual, first, last, require_window=False)
        lists[name] = {"V": V,
                       "A": conjunction_years(first, last),
                       "S": shifted_eruptions(kept_for_S, qual, first, last)}
        rec["table"] = d_table(rec["values"], first, last, RESPONSE[name], window_rule)
        out["records"][name] = {"first": first, "last": last, "n_years": last - first + 1,
                                "event_lists": lists[name]}

    for test, recname, listname, p_name, family in TESTS:
        rec = records[recname]
        first, last = rec["first"], rec["last"]
        events = lists[recname][listname]
        r = sliding_test(rec["table"], events, first, last,
                         shift_min_valid=shift_min_valid,
                         slide_only_valid=slide_only_valid,
                         shift_last_backoff=shift_last_backoff)
        r.update({"record": recname, "event_list": listname, "events": events,
                  "family": family, "p_used_name": p_name,
                  "window_first": first, "window_last": last,
                  "window_years": last - first + 1, "scale": rec["scale"]})
        r["D_by_valid_event_days"] = {y: rec["table"][y] / rec["scale"] for y in r["valid_events"]}
        if "T" in r:
            r["T_days"] = r["T"] / rec["scale"]
        if r["run"]:
            r["p_used"] = r[p_name]
        out["tests"][test] = r

    for family in ("confirmatory", "control"):
        ps = {t: r["p_used"] for t, r in out["tests"].items() if r["family"] == family and r["run"]}
        adj = holm(ps)
        for t, a in adj.items():
            out["tests"][t]["holm_family_size"] = len(ps)
            out["tests"][t]["p_holm"] = a
            out["tests"][t]["meets_level"] = (a <= LEVEL)

    for r in out["tests"].values():          # nothing but int / Fraction reaches a decision
        for key in ("T", "T_days", "p_later", "p_earlier", "p_two_sided", "p_used", "p_holm"):
            if key in r and type(r[key]) is not Fraction:
                raise TypeError("%s is %r, not a Fraction" % (key, type(r[key])))
        for key in ("n_valid", "shifts_counted", "n_ge", "n_le"):
            if key in r and type(r[key]) is not int:
                raise TypeError("%s is %r, not an int" % (key, type(r[key])))

    tests = out["tests"]
    fired = [t for t in ("N1", "N2", "N3", "N4") if tests[t]["run"] and tests[t]["meets_level"]]
    out["controls_fire"] = bool(fired)
    out["controls_that_fire"] = fired

    c1 = tests["C1"]
    out["C1_state"] = "not run" if not c1["run"] else ("reject" if c1["meets_level"] else "not reject")

    c2 = tests["C2"]
    if not c2["run"]:
        out["C2_state"] = "not run"
    elif not c2["meets_level"]:
        out["C2_state"] = "not reject"
    else:
        # Direction: the plan says "T > 0 means later".  Cross-checked against
        # which one-sided p-value is the smaller.
        by_sign = "later" if c2["T"] > 0 else ("earlier" if c2["T"] < 0 else "undetermined")
        by_p = ("later" if c2["p_later"] < c2["p_earlier"]
                else ("earlier" if c2["p_earlier"] < c2["p_later"] else "undetermined"))
        out["C2_direction_by_sign_of_T"] = by_sign
        out["C2_direction_by_smaller_one_sided_p"] = by_p
        if by_sign == "undetermined":
            raise StopAndAmend("C2 rejects with T == 0; the plan gives no direction")
        out["C2_state"] = "reject-" + by_sign
    out["outcome"] = outcome_line(out["controls_fire"], out["C1_state"], out["C2_state"])
    return out


# --------------------------------------------------------------------------
# Output helpers (display only)
# --------------------------------------------------------------------------

def frac_str(fr):
    fr = Fraction(fr)
    return "%d/%d" % (fr.numerator, fr.denominator)


def dec_str(fr, places=6):
    """Decimal string rounded half away from zero, by integer arithmetic only."""
    fr = Fraction(fr)
    sign = "-" if fr < 0 else ""
    n, d = abs(fr.numerator), fr.denominator
    scaled = (2 * n * 10 ** places + d) // (2 * d)
    ip, fp = divmod(scaled, 10 ** places)
    return "%s%d.%0*d" % (sign, ip, places, fp)


def test_to_json(r):
    j = {
        "record": r["record"],
        "event_list": r["event_list"],
        "family": r["family"],
        "window": {"first_year": r["window_first"], "last_year": r["window_last"],
                   "n_years": r["window_years"]},
        "event_years_in_list": r["events"],
        "n_event_years_in_list": len(r["events"]),
        "valid_event_years": r["valid_events"],
        "n_valid_events": r["n_valid"],
        "D_days_by_valid_event_year": {str(y): frac_str(v) for y, v in r["D_by_valid_event_days"].items()},
        "run": r["run"],
    }
    if "T_days" in r:
        j["T_unit"] = ("days, exact fraction (computed in whole tenths of a day, then divided by 10)"
                       if r["scale"] == 10 else "days, exact fraction (file values are whole days)")
        j["T_days"] = frac_str(r["T_days"])
        j["T_days_decimal_display_only"] = dec_str(r["T_days"])
    if "shifts_counted" in r:
        j["shift_range"] = {"first": r["shift_first"], "last": r["shift_last"], "n_tried": r["shifts_tried"]}
        j["n_shifts_counted"] = r["shifts_counted"]
        j["n_shifts_T_ge_observed"] = r["n_ge"]
        j["n_shifts_T_le_observed"] = r["n_le"]
    if not r["run"]:
        j["not_run_reason"] = r["not_run_reason"]
        return j
    for key in ("p_later", "p_earlier", "p_two_sided"):
        j[key] = frac_str(r[key])
        j[key + "_decimal_display_only"] = dec_str(r[key])
    j["p_used_name"] = r["p_used_name"]
    j["p_used"] = frac_str(r["p_used"])
    j["holm_family_size"] = r["holm_family_size"]
    j["p_holm_adjusted"] = frac_str(r["p_holm"])
    j["p_holm_adjusted_decimal_display_only"] = dec_str(r["p_holm"])
    j["meets_level_1_over_20"] = r["meets_level"]
    return j


def summary_to_json(res):
    return {
        "controls_fire": res["controls_fire"],
        "controls_that_fire": res["controls_that_fire"],
        "C1_state": res["C1_state"],
        "C2_state": res["C2_state"],
        "outcome": res["outcome"],
    }


def variant_to_json(res, label):
    j = {"reading": label}
    j.update(summary_to_json(res))
    j["event_lists"] = {name: info["event_lists"] for name, info in res["records"].items()}
    j["tests"] = {}
    for t, r in res["tests"].items():
        e = {"n_event_years_in_list": len(r["events"]), "n_valid_events": r["n_valid"], "run": r["run"]}
        if "T_days" in r:
            e["T_days"] = frac_str(r["T_days"])
        if "shifts_counted" in r:
            e["n_shifts_counted"] = r["shifts_counted"]
            e["n_ge"] = r["n_ge"]
            e["n_le"] = r["n_le"]
        if r["run"]:
            e["p_later"] = frac_str(r["p_later"])
            e["p_earlier"] = frac_str(r["p_earlier"])
            e["p_two_sided"] = frac_str(r["p_two_sided"])
            e["p_used"] = frac_str(r["p_used"])
            e["p_holm_adjusted"] = frac_str(r["p_holm"])
            e["meets_level_1_over_20"] = r["meets_level"]
        else:
            e["not_run_reason"] = r["not_run_reason"]
        j["tests"][t] = e
    return j


def load_records(data_dir):
    """Read the three files; return (records, nh, parse_report)."""
    report = {"files": {}}
    paths = {"K": os.path.join(data_dir, "kyoto2010flower.txt"),
             "B": os.path.join(data_dir, "burgundy2004.txt"),
             "E": os.path.join(data_dir, "IVI2TotalInjection_501-2000Version2.txt")}
    raw_k, lines_k = file_lines(paths["K"])
    raw_b, lines_b = file_lines(paths["B"])
    raw_e, lines_e = file_lines(paths["E"])
    for key, raw in (("K", raw_k), ("B", raw_b), ("E", raw_e)):
        report["files"][key] = {"name": os.path.basename(paths[key]), "bytes": len(raw),
                                "sha256": hashlib.sha256(raw).hexdigest()}

    k_listed, k_values = parse_kyoto(lines_k)
    b_listed, b_values = parse_burgundy(lines_b)
    nh = parse_eruptions(lines_e)

    k_first, k_last = WINDOW_START_FLOOR, WINDOW_END
    b_first, b_last = max(WINDOW_START_FLOOR, min(b_values)), WINDOW_END

    report["kyoto"] = {
        "rows_listed": len(k_listed), "first_listed": k_listed[0], "last_listed": k_listed[-1],
        "years_with_value": len(k_values), "first_with_value": min(k_values), "last_with_value": max(k_values),
        "window": [k_first, k_last], "window_years": k_last - k_first + 1,
        "window_years_with_value": sum(1 for y in k_values if k_first <= y <= k_last),
        "unit": "whole days (day of year)",
    }
    report["burgundy"] = {
        "rows_listed": len(b_listed), "first_listed": b_listed[0], "last_listed": b_listed[-1],
        "years_with_value": len(b_values), "first_with_value": min(b_values), "last_with_value": max(b_values),
        "years_listed_without_value": [y for y in b_listed if y not in b_values],
        "window": [b_first, b_last], "window_years": b_last - b_first + 1,
        "window_years_with_value": sum(1 for y in b_values if b_first <= y <= b_last),
        "unit": "held as whole tenths of a day (days after 1 September x 10)",
    }
    report["eruptions"] = {"rows": len(nh), "first_year": min(nh), "last_year": max(nh)}

    records = {
        "burgundy": {"values": b_values, "scale": 10, "first": b_first, "last": b_last},
        "kyoto": {"values": k_values, "scale": 1, "first": k_first, "last": k_last},
    }
    return records, nh, report


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    data_dir, out_path = argv[1], argv[2]
    records, nh, parse_report = load_records(data_dir)

    main_res = analyse(records, nh)

    out = {
        "what": "Independent second implementation of PLAN.md sections 2-7 (sections 8 and 9 not implemented).",
        "arithmetic": "ints and fractions.Fraction only; '*_decimal_display_only' strings are made by integer division for reading and are never used in a decision",
        "units": "T and D are in days. Kyoto values are whole days of the year. Burgundy values are read as whole tenths of a day and T is divided by 10, so the T reported here is in days.",
        "parse_report": parse_report,
        "reference_year": REFERENCE_YEAR,
        "NH_injection_reference_year": frac_str(main_res["reference_value"]),
        "NH_injection_reference_year_as_listed_Tg": dec_str(main_res["reference_value"], 2),
        "qualifying_years": main_res["qualifying_years"],
        "qualifying_years_NH_Tg": {str(y): dec_str(nh[y], 2) for y in main_res["qualifying_years"]},
        "n_qualifying_years": len(main_res["qualifying_years"]),
        "event_lists": {name: info["event_lists"] for name, info in main_res["records"].items()},
        "tests": {t: test_to_json(main_res["tests"][t]) for t, *_ in TESTS},
    }
    out.update(summary_to_json(main_res))
    out["readings_used_for_the_verdict"] = [
        "V, A and S are built per record, from that record's own window.",
        "Kept eruption year t: qualifying, in the window, and no other qualifying year in t-5..t-1 (any year of the 501-2000 table counts).",
        "S: each kept year minus 10 (= s), if s is in the window and no qualifying year lies in s-5..s+2 inclusive (any year of the table counts).",
        "D(t) needs every one of t-5..t-1 and the response years to lie inside the window; otherwise t is not valid. Values of years outside the window are never used.",
        "Window positions are year minus first window year; a slid event sits at (position + s) mod L; the record is not moved or wrapped.",
        "Shifts s = 3, 4, ..., L-3, both ends included (L-5 shifts tried).",
        "The whole event list in the window is slid, including event years that are not valid at shift 0.",
        "A shifted list is counted only if it has at least 8 valid years (same rule as the observed list).",
        "T_s >= T_observed and T_s <= T_observed are compared as exact fractions; a shift with T_s == T_observed is counted on both sides.",
        "Holm: sort ascending, multiply the i-th smallest of m by (m-i+1), cap at 1, take the running maximum; equal p-values get equal adjusted values.",
        "A test meets its level when the Holm-adjusted p-value is <= 1/20.",
    ]
    if "C2_direction_by_sign_of_T" in main_res:
        out["C2_direction_by_sign_of_T"] = main_res["C2_direction_by_sign_of_T"]
        out["C2_direction_by_smaller_one_sided_p"] = main_res["C2_direction_by_smaller_one_sided_p"]

    # Alternative readings of ambiguous sentences; none of these is the verdict.
    variants = [
        ("shift_counted_with_1_valid",
         "A shifted list counts if at least 1 event year is valid (instead of at least 8)",
         dict(shift_min_valid=1)),
        ("slide_only_valid_events",
         "Only the event years valid at shift 0 are slid (instead of the whole list in the window)",
         dict(slide_only_valid=True)),
        ("outside_window_as_missing",
         "A before/after year outside the window is treated as a missing value instead of making t invalid",
         dict(window_rule="outside_missing")),
        ("outside_window_values_used",
         "Diagnostic only, contradicts the plan sentence: the window restricts event years only, and file values of years outside it are used as before/after values",
         dict(window_rule="outside_used")),
        ("shift_range_3_to_L_minus_4",
         "Diagnostic only, not a reading of the plan: shifts 3..L-4 (upper end exclusive)",
         dict(shift_last_backoff=4)),
        ("S_from_kept_years_ignoring_window",
         "S built from isolated qualifying years whether or not they lie in the window (so years 1901-1910 could contribute)",
         dict(kept_for_S_requires_window=False)),
    ]
    out["alternative_readings"] = {}
    for key, label, kwargs in variants:
        res = analyse(records, nh, **kwargs)
        out["alternative_readings"][key] = variant_to_json(res, label)

    with open(out_path, "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
