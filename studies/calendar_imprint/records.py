#!/usr/bin/env python3
"""Fetch the two input files and read them strictly (PLAN.md sections 2 and 3).

The files are kept outside the repository tree (they have Windows line endings,
which the repository's hygiene check refuses). Their digests are fixed in PLAN.md.

    python3 -I -B records.py            # download if absent, then verify digests
    python3 -I -B records.py --verify   # verify only
"""
from __future__ import annotations

from fractions import Fraction
import hashlib
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imprint as I  # noqa: E402

DATA = Path(os.environ.get("CAL_DATA_DIR") or (Path(tempfile.gettempdir()) / "aletheia_calendar_imprint"))
BASE = "https://www.ncei.noaa.gov/pub/data/paleo/historical/phenology/"
SOURCES = {
    "K": ("japan/kyoto2010flower.txt", "dfb6a8f8ccc06af77fccaf80a07efd3265ac542daaa5e8c1f5c72c7d8f8516ae"),
    "F": ("finland2018historical.txt", "7cfe1dcc8d589c2c30283ee946a34c776c062c1dbdd8173bcc80f6a1ab06c662"),
}
MAX_BYTES = 8 * 1024 * 1024
K_FIRST, K_SPLIT, K_LAST = 812, 1872, 2010
F_FIRST, F_LAST = 1753, 1875
F_FILE_FIRST = 1750
F_HEADER = "Count\tBook\tSite Name\tLatitude\tLongitude\tYear\tDay_eq\tPhase\tSpecies"
PHASES_ACT = ("sowing", "planting", "harvest", "beginning of hay making")
PHASES_NAT = (
    "blooming", "leaf outbreak", "leafing", "berry ripening", "fruit ripening", "branch growth",
    "grain maturation", "beginning of grain maturation", "outbreak", "initial growth",
)
PHASES_LEFT_OUT = ("new crop",)
DAYS_BEFORE_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
GROUPS = ("F_act", "F_sow", "F_nat", "K_old", "K_new")
EQUINOX_COEFFICIENTS = (
    Fraction("2451623.80984"), Fraction("365242.37404"), Fraction("0.05169"),
    Fraction("-0.00411"), Fraction("-0.00057"),
)
HELSINKI_AHEAD_OF_GREENWICH = Fraction(100, 1440)   # 1 h 40 min, as a fraction of a day


def local_path(key: str) -> Path:
    return DATA / SOURCES[key][0].split("/")[-1]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_input(key: str) -> bytes:
    path = local_path(key)
    I.require(path.is_file(), f"{path} is missing; run records.py first")
    data = path.read_bytes()
    I.require(len(data) <= MAX_BYTES, f"{path} is larger than expected")
    I.require(sha256_bytes(data) == SOURCES[key][1], f"{path} does not match the digest fixed in PLAN.md")
    return data


def is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def ref_kyoto(year: int) -> int:
    """The day before 1 January, so that offset = day of year."""
    return I.jdn(year, 1, 1) - 1


def equinox_instant(year: int) -> Fraction:
    """Julian Ephemeris Date of the mean March equinox (Meeus, Astronomical Algorithms, table 27.B)."""
    I.require(I.is_int(year) and 1000 <= year <= 3000, "equinox formula is for years 1000 to 3000")
    y = Fraction(year - 2000, 1000)
    return EQUINOX_COEFFICIENTS[0] + EQUINOX_COEFFICIENTS[1] * y + EQUINOX_COEFFICIENTS[2] * y * y \
        + EQUINOX_COEFFICIENTS[3] * y * y * y + EQUINOX_COEFFICIENTS[4] * y * y * y * y


def ref_finland(year: int) -> int:
    """Day number of the civil day, in Helsinki mean time, that holds the mean March equinox (Amendment 1)."""
    local = equinox_instant(year) + HELSINKI_AHEAD_OF_GREENWICH + Fraction(1, 2)
    return local.numerator // local.denominator


def ref_finland_first_frozen(year: int) -> int:
    """The rule in the plan as first frozen: 21 March every year."""
    return I.jdn(year, 3, 21)


def parse_kyoto(data: bytes, min_rows: int = 700) -> list:
    """Rows (year, day_of_year) with a recorded date; source 11 (estimated) dropped."""
    rows = []
    seen = set()
    for line in data.decode("latin-1").split("\n"):
        fields = line.rstrip("\r").split("\t")
        if not re.fullmatch(r"\d{3,4}", fields[0].strip()):
            continue
        I.require(len(fields) == 5, "Kyoto: a year row does not have five fields")
        year = int(fields[0])
        I.require(K_FIRST - 11 <= year <= K_LAST + 5, "Kyoto: year outside the file's range")
        I.require(year not in seen, "Kyoto: a year appears twice")
        seen.add(year)
        doy_text, md_text, source = fields[1].strip(), fields[2].strip(), fields[3].strip()
        if doy_text == "" and md_text == "":
            continue
        I.require(re.fullmatch(r"\d{1,3}", doy_text) is not None, "Kyoto: day of year is not a whole number")
        I.require(re.fullmatch(r"\d{3,4}", md_text) is not None, "Kyoto: month-and-day is not a whole number")
        I.require(source == "" or re.fullmatch(r"\d{1,2}", source) is not None, "Kyoto: source code is not a whole number")
        doy = int(doy_text)
        month, day = divmod(int(md_text), 100)
        I.require(1 <= month <= 12 and 1 <= day <= 31, "Kyoto: month-and-day out of range")
        expected = DAYS_BEFORE_MONTH[month - 1] + day + (1 if is_leap(year) and month > 2 else 0)
        I.require(doy == expected, f"Kyoto: day of year disagrees with month-and-day in {year}")
        if source == "11":
            continue
        rows.append((year, doy))
    I.require(len(rows) >= min_rows, "Kyoto: too few rows read")
    return rows


def parse_finland(data: bytes, min_rows: int = 40000) -> list:
    """Rows (site, year, days_since_reference, phase) for every data line."""
    lines = [ln.rstrip("\r") for ln in data.decode("latin-1").split("\n")]
    body = [ln for ln in lines if ln.strip() != "" and not ln.startswith("#")]
    I.require(len(body) >= 2 and body[0] == F_HEADER, "Finland: column header is not the expected one")
    known = set(PHASES_ACT) | set(PHASES_NAT) | set(PHASES_LEFT_OUT)
    rows = []
    for line in body[1:]:
        fields = line.split("\t")
        I.require(len(fields) == 9, "Finland: a data row does not have nine fields")
        I.require(re.fullmatch(r"\d{4}", fields[5].strip()) is not None, "Finland: year is not four digits")
        I.require(re.fullmatch(r"-?\d{1,3}", fields[6].strip()) is not None, "Finland: day count is not a whole number")
        year = int(fields[5])
        offset = int(fields[6])
        phase = fields[7].strip()
        I.require(F_FILE_FIRST <= year <= F_LAST, "Finland: year outside the file's range")
        I.require(-60 <= offset <= 300, "Finland: day count outside the plausible range")
        I.require(phase in known, f"Finland: unknown phase {phase!r}")
        rows.append((fields[2].strip(), year, offset, phase))
    I.require(len(rows) >= min_rows, "Finland: too few rows read")
    return rows


def groups(kyoto_rows: list, finland_rows: list) -> dict:
    """Clusters per group: year -> {(site, offset): count}. Records of one site and day move together."""
    out = {name: {} for name in GROUPS}

    def add(name: str, year: int, key: tuple) -> None:
        items = out[name].setdefault(year, {})
        items[key] = items.get(key, 0) + 1

    for year, doy in kyoto_rows:
        if K_FIRST <= year <= K_SPLIT:
            add("K_old", year, ("kyoto", doy))
        elif K_SPLIT < year <= K_LAST:
            add("K_new", year, ("kyoto", doy))
    for site, year, offset, phase in finland_rows:
        if not F_FIRST <= year <= F_LAST:
            continue
        if phase in PHASES_ACT:
            add("F_act", year, (site, offset))
        if phase == "sowing":
            add("F_sow", year, (site, offset))
        if phase in PHASES_NAT:
            add("F_nat", year, (site, offset))
    return out


def reference(group: str, first_frozen: bool = False):
    I.require(group in GROUPS, f"unknown group {group!r}")
    if group.startswith("K_"):
        return ref_kyoto
    return ref_finland_first_frozen if first_frozen else ref_finland


def load_groups() -> dict:
    return groups(parse_kyoto(read_input("K")), parse_finland(read_input("F")))


def fetch() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    for key, (name, _) in sorted(SOURCES.items()):
        path = local_path(key)
        if path.is_file():
            continue
        request = urllib.request.Request(BASE + name, headers={"User-Agent": "calendar-imprint-fetch/1"})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read(MAX_BYTES + 1)
        I.require(len(data) <= MAX_BYTES, f"{name} is larger than expected")
        path.write_bytes(data)
    return verify()


def verify() -> int:
    for key in sorted(SOURCES):
        read_input(key)
        sys.stdout.write(f"OK {key} {local_path(key).name} {SOURCES[key][1]}\n")
    return 0


def main(argv: list) -> int:
    try:
        if argv == ["--verify"]:
            return verify()
        if argv:
            sys.stderr.write("usage: records.py [--verify]\n")
            return 2
        return fetch()
    except (I.ImprintError, OSError) as error:
        sys.stderr.write(f"FAIL {error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
