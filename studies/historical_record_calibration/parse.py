#!/usr/bin/env python3
"""Strict readers for the three input files. See PARSING.md.

Each reader refuses anything it does not expect instead of guessing. Values
are returned as exact integers (records) or exact fractions (injections).
"""
from __future__ import annotations

from fractions import Fraction
import re
from typing import Dict, Tuple


class ParseError(Exception):
    pass


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError("file is not UTF-8") from exc


def parse_kyoto(raw: bytes) -> Tuple[Dict[int, int], int]:
    """Year -> full-flowering day of year. Returns (values, unit scale = 1).

    Lines starting with '#' are documentation. The first other line must be the
    header. Each data line is tab-separated: year, day of year, month-day,
    source code, reference name. An empty day-of-year field means no
    observation that year.
    """
    lines = [ln.rstrip("\r") for ln in _text(raw).split("\n")]
    body = [ln for ln in lines if ln.strip() != "" and not ln.startswith("#")]
    if not body or body[0].split("\t") != ["age_CE", "DOY", "MDD", "source", "ref"]:
        raise ParseError("Kyoto header line not as expected")
    values: Dict[int, int] = {}
    seen = set()
    for ln in body[1:]:
        fields = ln.split("\t")
        if len(fields) != 5:
            raise ParseError(f"Kyoto row does not have five fields: {ln!r}")
        if not re.fullmatch(r"[0-9]{3,4}", fields[0]):
            raise ParseError(f"Kyoto year not understood: {ln!r}")
        year = int(fields[0])
        if year in seen:
            raise ParseError(f"Kyoto year repeated: {year}")
        seen.add(year)
        doy = fields[1].strip()
        if doy == "":
            continue
        if not re.fullmatch(r"[0-9]{2,3}", doy):
            raise ParseError(f"Kyoto day of year not understood: {ln!r}")
        day = int(doy)
        if day < 1 or day > 366:
            raise ParseError(f"Kyoto day of year out of range: {ln!r}")
        values[year] = day
    if len(seen) < 1000:
        raise ParseError("Kyoto file has fewer rows than expected")
    return values, 1


def parse_burgundy(raw: bytes) -> Tuple[Dict[int, int], int]:
    """Year -> harvest date in tenths of a day after 1 September.
    Returns (values, unit scale = 10).

    Only the first table is read: it starts after the line 'Year     Harvest
    date' and ends at the line that begins '2. Summer Temperature'. Every
    non-blank line in between must be a year and a number with one decimal,
    or a year alone, which means no harvest date was recorded that year.
    """
    lines = [ln.rstrip("\r").rstrip() for ln in _text(raw).split("\n")]
    try:
        first = next(i for i, ln in enumerate(lines) if re.fullmatch(r"Year\s+Harvest date", ln))
        last = next(i for i, ln in enumerate(lines) if ln.startswith("2. Summer Temperature"))
    except StopIteration as exc:
        raise ParseError("Burgundy table markers not found") from exc
    # If the end marker comes before the start marker the slice below is empty
    # and the row-count rule at the end refuses the file.
    values: Dict[int, int] = {}
    missing = set()
    for ln in lines[first + 1 : last]:
        if ln == "":
            continue
        if re.fullmatch(r"[0-9]{4}", ln):
            # a year with no number after it: no harvest date that year
            if int(ln) in values or int(ln) in missing:
                raise ParseError(f"Burgundy year repeated: {ln}")
            missing.add(int(ln))
            continue
        match = re.fullmatch(r"([0-9]{4})\s+(-?)([0-9]{1,3})\.([0-9])", ln)
        if not match:
            raise ParseError(f"Burgundy row not understood: {ln!r}")
        year = int(match.group(1))
        if year in values or year in missing:
            raise ParseError(f"Burgundy year repeated: {year}")
        tenths = int(match.group(3)) * 10 + int(match.group(4))
        values[year] = -tenths if match.group(2) == "-" else tenths
    if len(values) < 500:
        raise ParseError("Burgundy table has fewer rows than expected")
    return values, 10


def parse_injection(raw: bytes) -> Dict[int, Fraction]:
    """Year -> Northern Hemisphere stratospheric sulfate injection (Tg), exact.

    Data rows follow the line that begins 'Year     NH'. Each row is: year,
    NH, SH, global, and optionally a '***' revision mark.
    """
    lines = [ln.rstrip("\r").rstrip() for ln in _text(raw).split("\n")]
    try:
        first = next(i for i, ln in enumerate(lines) if re.match(r"Year\s+NH\s+SH\s+Global", ln))
    except StopIteration as exc:
        raise ParseError("injection table header not found") from exc
    out: Dict[int, Fraction] = {}
    for ln in lines[first + 1 :]:
        if ln.strip() == "":
            continue
        fields = ln.split()
        if len(fields) not in (4, 5) or (len(fields) == 5 and fields[4] != "***"):
            raise ParseError(f"injection row not understood: {ln!r}")
        if not re.fullmatch(r"[0-9]{3,4}", fields[0]):
            raise ParseError(f"injection year not understood: {ln!r}")
        for field in fields[1:4]:
            if not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}", field):
                raise ParseError(f"injection value not understood: {ln!r}")
        year = int(fields[0])
        if year in out:
            raise ParseError(f"injection year repeated: {year}")
        out[year] = Fraction(fields[1])
    if sorted(out) != list(range(501, 2001)):
        raise ParseError("injection table does not cover 501 to 2000 exactly once each")
    return out
