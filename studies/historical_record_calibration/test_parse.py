#!/usr/bin/env python3
"""Known-answer and must-fail tests for parse.py, on small made-up files.

No assert statements. Prints one line and exits 0 on success.
"""
from __future__ import annotations

from fractions import Fraction
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parse  # noqa: E402


class TestFailure(Exception):
    pass


def check(condition: bool, label: str) -> None:
    if condition is not True:
        raise TestFailure(label)


def must_refuse(fn, label: str) -> None:
    try:
        fn()
    except parse.ParseError:
        return
    raise TestFailure(f"{label}: expected a refusal, but the input was accepted")


def kyoto_bytes(rows: list) -> bytes:
    head = ["# a comment line", "# another", "age_CE\tDOY\tMDD\tsource\tref"]
    return ("\r\n".join(head + rows) + "\r\n").encode("utf-8")


def kyoto_rows(special: dict) -> list:
    rows = []
    for year in range(801, 1900):
        rows.append(special.get(year, f"{year}\t\t\t\t-"))
    return rows


def test_kyoto() -> None:
    rows = kyoto_rows({812: "812\t92\t401\t1\tNIHON-KOKI", 1500: "1500\t105\t415\t2\tX"})
    values, scale = parse.parse_kyoto(kyoto_bytes(rows))
    check(scale == 1 and values == {812: 92, 1500: 105}, "Kyoto known answer")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "900\t9x\t401\t1\tA"}))), "Kyoto non-numeric day")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "900\t92.5\t401\t1\tA"}))), "Kyoto decimal day")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "900\t400\t401\t1\tA"}))), "Kyoto day out of range")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "900\t92\t401\t1"}))), "Kyoto four fields")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "899\t92\t401\t1\tA"}))), "Kyoto repeated year")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(rows[:50])), "Kyoto truncated file")
    must_refuse(lambda: parse.parse_kyoto(b"age_CE\tDOY\tMDD\tsrc\tref\r\n"), "Kyoto wrong header")
    must_refuse(lambda: parse.parse_kyoto(b"\xff\xfe\x00"), "Kyoto not UTF-8")
    # a complete, valid body under a wrong header is still refused
    wrong_head = ("\r\n".join(["# c", "year\tDOY\tMDD\tsource\tref"] + rows) + "\r\n").encode("utf-8")
    must_refuse(lambda: parse.parse_kyoto(wrong_head), "Kyoto wrong header over a valid body")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "90a\t92\t401\t1\tA"}))), "Kyoto non-numeric year")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(kyoto_rows({900: "12345\t92\t401\t1\tA"}))), "Kyoto five-digit year")
    # exactly 1,000 rows is the fewest accepted
    thousand = [f"{year}\t\t\t\t-" for year in range(801, 1801)]
    values, _ = parse.parse_kyoto(kyoto_bytes(thousand))
    check(values == {}, "Kyoto 1,000 rows accepted")
    must_refuse(lambda: parse.parse_kyoto(kyoto_bytes(thousand[:-1])), "Kyoto 999 rows refused")


def burgundy_bytes(rows: list) -> bytes:
    head = ["Some title", "", "Column 1: Year AD", "", "Year     Harvest date"]
    tail = ["", "", "2. Summer Temperature reconstruction", "Year    temperature anomaly", "1370        -0.17"]
    return ("\n".join(head + rows + tail) + "\n").encode("utf-8")


def burgundy_rows(special: dict) -> list:
    rows = []
    for year in range(1370, 1900):
        rows.append(special.get(year, f"{year}     27.0"))
    return rows


def test_burgundy() -> None:
    rows = burgundy_rows({1371: "1371     28.1", 1372: "1372    -13.0", 1373: "1373", 1374: "1374      0.5"})
    values, scale = parse.parse_burgundy(burgundy_bytes(rows))
    check(scale == 10, "Burgundy scale")
    check(values[1370] == 270 and values[1371] == 281, "Burgundy tenths")
    check(values[1372] == -130 and values[1374] == 5, "Burgundy sign and small value")
    check(1373 not in values, "Burgundy year-only row is missing")
    check(len(values) == 529, "Burgundy row count")
    check(all(abs(v) < 1000 for v in values.values()), "second table never read as dates")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(burgundy_rows({1400: "1400     27"}))), "Burgundy no decimal")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(burgundy_rows({1400: "1400     27.05"}))), "Burgundy two decimals")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(burgundy_rows({1400: "1400     NA"}))), "Burgundy text value")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(burgundy_rows({1400: "1399     27.0"}))), "Burgundy repeated year")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(burgundy_rows({1400: "1399"}))), "Burgundy repeated year, one missing")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(rows[:20])), "Burgundy truncated table")
    must_refuse(lambda: parse.parse_burgundy(b"Year     Harvest date\n1370 27.0\n"), "Burgundy end marker absent")
    # end marker before the start marker: nothing is read, so the file is refused
    swapped = ("\n".join(["2. Summer Temperature reconstruction", "Year     Harvest date"] + burgundy_rows({})) + "\n").encode("utf-8")
    must_refuse(lambda: parse.parse_burgundy(swapped), "Burgundy markers out of order")
    # exactly 500 dated rows is the fewest accepted
    five_hundred = [f"{year}     27.0" for year in range(1370, 1870)]
    values, _ = parse.parse_burgundy(burgundy_bytes(five_hundred))
    check(len(values) == 500, "Burgundy 500 rows accepted")
    must_refuse(lambda: parse.parse_burgundy(burgundy_bytes(five_hundred[:-1])), "Burgundy 499 rows refused")


def injection_bytes(special: dict, years=range(501, 2001)) -> bytes:
    head = ["Version 2 ...", "", "  1       2        3       4       5", "Year     NH       SH     Global  Revised?", ""]
    rows = [special.get(year, f" {year}    0.00     0.00     0.00         ") for year in years]
    return ("\n".join(head + rows) + "\n").encode("utf-8")


def test_injection() -> None:
    table = parse.parse_injection(
        injection_bytes({1991: "1991   15.05    15.05    30.10", 1815: "1815   58.69    51.01   109.70   ***"})
    )
    check(table[1991] == Fraction(301, 20), "injection exact decimal")
    check(table[1815] == Fraction(5869, 100), "injection row with revision mark")
    check(table[600] == 0 and isinstance(table[600], Fraction), "injection zero is exact")
    check(len(table) == 1500, "injection row count")
    must_refuse(lambda: parse.parse_injection(injection_bytes({1500: "1500   1e1    0.00     0.00"})), "injection exponent form")
    must_refuse(lambda: parse.parse_injection(injection_bytes({1500: "1500   -1.00    0.00     0.00"})), "injection negative value")
    must_refuse(lambda: parse.parse_injection(injection_bytes({1500: "1500   1.00    0.00"})), "injection three fields")
    must_refuse(lambda: parse.parse_injection(injection_bytes({1500: "1500   1.00    0.00    1.00   yes"})), "injection unknown mark")
    must_refuse(lambda: parse.parse_injection(injection_bytes({}, years=range(501, 2000))), "injection missing last year")
    must_refuse(lambda: parse.parse_injection(injection_bytes({1500: "1499   1.00    0.00     1.00"})), "injection repeated year")
    must_refuse(lambda: parse.parse_injection(b"no header here\n"), "injection header absent")
    must_refuse(lambda: parse.parse_injection(injection_bytes({1500: "15x0   1.00    0.00     1.00"})), "injection non-numeric year")
    # every year present once, plus one year listed a second time
    doubled = injection_bytes({}) + b" 1499    2.00     0.00     2.00\n"
    must_refuse(lambda: parse.parse_injection(doubled), "injection year listed twice with full coverage")


def main() -> int:
    test_kyoto()
    test_burgundy()
    test_injection()
    sys.stdout.write("TEST_PARSE_OK\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
