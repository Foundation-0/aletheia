#!/usr/bin/env python3
"""Known-answer and must-fail tests for records.py, on made-up bytes. No assert statements."""
from __future__ import annotations

import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imprint as I  # noqa: E402
import records as R  # noqa: E402

FAILURES = []


def check(condition: bool, label: str) -> None:
    if not condition:
        FAILURES.append(label)


def must_refuse(thunk, label: str) -> None:
    try:
        thunk()
    except I.ImprintError:
        return
    FAILURES.append(label + " (was accepted)")


def doy(year: int, month: int, day: int) -> int:
    return I.jdn(year, month, day) - I.jdn(year, 1, 1) + 1


def kyoto_row(year: int, month: int = 4, day: int = 10, source: str = "3", ref: str = "DIARY") -> str:
    return f"{year}\t{doy(year, month, day)}\t{month * 100 + day}\t{source}\t{ref}"


def kyoto_bytes(rows: list) -> bytes:
    head = ["# made-up header", "age_CE\tDOY\tMDD\tsource\tref"]
    return ("\r\n".join(head + rows) + "\r\n").encode("latin-1")


def finland_row(year: int = 1800, offset: int = 45, phase: str = "sowing", site: str = "Turku", fields: int = 9) -> str:
    parts = ["1", "M1857", site, "60.45", "22.27", str(year), str(offset), phase, "Secale cereale"]
    return "\t".join(parts[:fields] + ["x"] * max(0, fields - 9))


def finland_bytes(rows: list, header: str = R.F_HEADER) -> bytes:
    return ("\r\n".join(["# made-up header", header] + rows) + "\r\n").encode("latin-1")


def test_kyoto() -> None:
    good = [kyoto_row(812), "813\t\t\t\t", kyoto_row(814, 4, 2, "11", "EST"), kyoto_row(900, 3, 30, ""), kyoto_row(1000, 4, 20), kyoto_row(2010, 4, 5)]
    rows = R.parse_kyoto(kyoto_bytes(good), 4)
    check(rows == [(812, doy(812, 4, 10)), (900, doy(900, 3, 30)), (1000, doy(1000, 4, 20)), (2010, doy(2010, 4, 5))], "Kyoto rows read; estimated row dropped; empty row skipped")
    check(doy(812, 4, 1) == 92 and doy(813, 4, 1) == 91 and doy(1000, 4, 1) == 91, "day of year follows the Gregorian leap rule")
    must_refuse(lambda: R.parse_kyoto(kyoto_bytes(good), 5), "Kyoto one row short of the minimum")
    base = [kyoto_row(y) for y in (1201, 1202, 1203)]

    def refuses(extra: str, label: str) -> None:
        must_refuse(lambda: R.parse_kyoto(kyoto_bytes(base + [extra]), 1), label)

    refuses(f"1204\t{doy(1204, 4, 10)}\t410\t3", "Kyoto four fields")
    refuses(f"1204\t{doy(1204, 4, 10)}\t410\t3\tREF\textra", "Kyoto six fields")
    refuses(kyoto_row(800), "Kyoto year below the file's range")
    refuses(kyoto_row(2016), "Kyoto year above the file's range")
    check(len(R.parse_kyoto(kyoto_bytes(base + [kyoto_row(801), kyoto_row(2015)]), 1)) == 5, "Kyoto range edges accepted")
    refuses(kyoto_row(1203), "Kyoto year twice")
    refuses("1204\t10x\t410\t3\tREF", "Kyoto day of year not a number")
    refuses("1204\t100\t4x0\t3\tREF", "Kyoto month-and-day not a number")
    refuses(f"1204\t{doy(1204, 4, 10)}\t410\t3x\tREF", "Kyoto source code not a number")
    refuses("1204\t100\t1310\t3\tREF", "Kyoto month 13")
    refuses("1204\t100\t400\t3\tREF", "Kyoto day 0")
    refuses(f"1204\t{doy(1204, 4, 10) + 1}\t410\t3\tREF", "Kyoto day of year one too large")
    refuses(f"1204\t{doy(1204, 4, 10) - 1}\t410\t3\tREF", "Kyoto day of year one too small")
    # 1100 is a leap year in the Julian calendar and not in the Gregorian one.
    refuses(f"1100\t{doy(1100, 4, 10) + 1}\t410\t3\tREF", "Kyoto Julian-style day of year in a century year")


def test_finland() -> None:
    good = [finland_row(1750, -60), finland_row(1875, 300, "blooming"), finland_row(1800, 45, "new crop")]
    rows = R.parse_finland(finland_bytes(good), 3)
    check(rows == [("Turku", 1750, -60, "sowing"), ("Turku", 1875, 300, "blooming"), ("Turku", 1800, 45, "new crop")], "Finland rows read, range edges accepted")
    must_refuse(lambda: R.parse_finland(finland_bytes(good), 4), "Finland one row short of the minimum")

    def refuses(extra: str, label: str) -> None:
        must_refuse(lambda: R.parse_finland(finland_bytes(good + [extra]), 1), label)

    must_refuse(lambda: R.parse_finland(finland_bytes(good, R.F_HEADER + "\tExtra"), 1), "Finland wrong header")
    must_refuse(lambda: R.parse_finland(("# only comments\r\n" + R.F_HEADER + "\r\n").encode("latin-1"), 0), "Finland header with no rows")
    refuses(finland_row(fields=8), "Finland eight fields")
    refuses(finland_row(fields=10), "Finland ten fields")
    refuses(finland_row().replace("\t1800\t", "\t18x0\t"), "Finland year not a number")
    refuses(finland_row().replace("\t45\t", "\t4.5\t"), "Finland day count not whole")
    refuses(finland_row(1749), "Finland year below the file's range")
    refuses(finland_row(1876), "Finland year above the file's range")
    refuses(finland_row(1800, -61), "Finland day count below range")
    refuses(finland_row(1800, 301), "Finland day count above range")
    refuses(finland_row(1800, 45, "threshing"), "Finland unknown phase")


def test_groups() -> None:
    kyoto = [(812, 100), (1872, 101), (1873, 102), (2010, 103), (811, 99), (2011, 104)]
    finland = [
        ("A", 1752, 40, "sowing"), ("A", 1753, 40, "sowing"), ("A", 1753, 40, "planting"), ("B", 1753, 40, "harvest"),
        ("A", 1875, 90, "beginning of hay making"), ("A", 1800, 50, "blooming"), ("A", 1800, 50, "leafing"),
        ("A", 1800, 51, "new crop"), ("A", 1876, 50, "blooming"),
    ]
    g = R.groups(kyoto, finland)
    check(g["K_old"] == {812: {("kyoto", 100): 1}, 1872: {("kyoto", 101): 1}}, "K_old window")
    check(g["K_new"] == {1873: {("kyoto", 102): 1}, 2010: {("kyoto", 103): 1}}, "K_new window")
    check(g["F_act"] == {1753: {("A", 40): 2, ("B", 40): 1}, 1875: {("A", 90): 1}}, "F_act phases, window and clustering by site and day")
    check(g["F_sow"] == {1753: {("A", 40): 1}}, "F_sow is sowing only")
    check(g["F_nat"] == {1800: {("A", 50): 2}}, "F_nat phases; new crop left out")
    check(set(R.PHASES_ACT) & set(R.PHASES_NAT) == set() and len(R.PHASES_ACT) + len(R.PHASES_NAT) + len(R.PHASES_LEFT_OUT) == 15, "fifteen phases, no overlap")


def test_reading_and_fetching() -> None:
    saved = (R.DATA, R.SOURCES, R.MAX_BYTES)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            R.DATA = Path(tmp)
            payload = b"twelve bytes"
            R.SOURCES = {"K": ("sub/k.txt", hashlib.sha256(payload).hexdigest())}
            must_refuse(lambda: R.read_input("K"), "missing file")
            (Path(tmp) / "k.txt").write_bytes(payload)
            check(R.read_input("K") == payload, "file with the right digest is read")
            R.MAX_BYTES = len(payload)
            check(R.read_input("K") == payload, "file of exactly the size limit is read")
            R.MAX_BYTES = len(payload) - 1
            must_refuse(lambda: R.read_input("K"), "file over the size limit")
            R.MAX_BYTES = 100
            (Path(tmp) / "k.txt").write_bytes(b"twelve bytez")
            must_refuse(lambda: R.read_input("K"), "file with the wrong digest")
            (Path(tmp) / "k.txt").unlink()

            class FakeResponse:
                def __init__(self, data: bytes) -> None:
                    self.data = data

                def __enter__(self):
                    return self

                def __exit__(self, *args) -> bool:
                    return False

                def read(self, limit: int) -> bytes:
                    return self.data[:limit]

            real_open = R.urllib.request.urlopen
            try:
                R.MAX_BYTES = len(payload) - 1
                R.urllib.request.urlopen = lambda request, timeout=0: FakeResponse(payload)
                must_refuse(R.fetch, "download over the size limit")
                check(not (Path(tmp) / "k.txt").exists(), "an oversize download is not saved")
                R.MAX_BYTES = len(payload)
                check(R.fetch() == 0 and (Path(tmp) / "k.txt").read_bytes() == payload, "download of exactly the size limit is saved and verified")
            finally:
                R.urllib.request.urlopen = real_open
    finally:
        R.DATA, R.SOURCES, R.MAX_BYTES = saved


def main() -> int:
    import io
    quiet = io.StringIO()
    real_stdout = sys.stdout
    sys.stdout = quiet
    try:
        for test in (test_kyoto, test_finland, test_groups, test_reading_and_fetching):
            test()
    finally:
        sys.stdout = real_stdout
    if FAILURES:
        for label in FAILURES:
            sys.stderr.write("FAIL " + label + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
