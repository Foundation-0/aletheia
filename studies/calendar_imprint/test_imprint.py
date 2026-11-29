#!/usr/bin/env python3
"""Known-answer and must-fail tests for imprint.py. No assert statements."""
from __future__ import annotations

from fractions import Fraction
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imprint as I  # noqa: E402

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


def ref_new_year(year: int) -> int:
    return I.jdn(year, 1, 1) - 1


def test_day_numbers() -> None:
    check(I.jdn(2000, 1, 1) == 2451545, "JDN of 2000-01-01")
    check(I.jdn(1858, 11, 17) == 2400001, "JDN of 1858-11-17")
    check(I.jdn(1970, 1, 1) == 2440588, "JDN of 1970-01-01")
    check(I.jdn(1582, 10, 15) == 2299161, "JDN of 1582-10-15")
    check(I.jdn(1900, 3, 1) - I.jdn(1900, 2, 28) == 1, "1900 is not a leap year")
    check(I.jdn(2000, 3, 1) - I.jdn(2000, 2, 28) == 2, "2000 is a leap year")
    check(I.jdn(1000, 3, 1) - I.jdn(1000, 2, 28) == 1, "1000 is not a leap year in this calendar")
    check(I.jdn(813, 1, 1) - I.jdn(812, 1, 1) == 366, "812 is a leap year")
    check(I.jdn(1999, 12, 31) == 2451544, "JDN of 1999-12-31 (month 12 and day 31 accepted)")
    must_refuse(lambda: I.jdn(2000, 13, 1), "month 13")
    must_refuse(lambda: I.jdn(2000, 0, 1), "month 0")
    must_refuse(lambda: I.jdn(2000, 1, 0), "day 0")
    must_refuse(lambda: I.jdn(2000, 1, 32), "day 32")
    must_refuse(lambda: I.jdn(True, 1, 1), "boolean year")
    must_refuse(lambda: I.jdn(4001, 1, 1), "year above range")
    must_refuse(lambda: I.jdn(-4001, 1, 1), "year below range")
    check(I.jdn(4000, 1, 1) > I.jdn(-4000, 1, 1), "range edges accepted")


def test_cycles() -> None:
    # 2000-01-01 was a Saturday; 1969-07-20 a Sunday. Class 0 is Monday.
    check(I.cycle_class("W", I.jdn(2000, 1, 1)) == 5, "Saturday is class 5")
    check(I.cycle_class("W", I.jdn(1969, 7, 20)) == 6, "Sunday is class 6")
    check(I.cycle_class("S", 2451545) == 5 and I.cycle_class("B", 2451545) == 5, "stem and branch residues")
    check(I.cycle_class("X11", 22) == 0 and I.cycle_class("X13", 27) == 1, "control cycles")
    # Solar eclipses happen at new moon (first or last bin); lunar eclipses at full moon (bins 3 or 4).
    for date in ((1999, 8, 11), (2017, 8, 21), (1919, 5, 29), (1715, 5, 3), (1133, 8, 9)):
        check(I.cycle_class("L", I.jdn(*date)) in (7, 0), f"solar eclipse {date} is at new moon")
    for date in ((2000, 1, 21), (2018, 7, 27)):
        check(I.cycle_class("L", I.jdn(*date)) in (3, 4), f"lunar eclipse {date} is at full moon")
    check(I.cycle_class("L", 2451551) == 0 and I.cycle_class("L", 2451550) == 7, "bin edge at the epoch new moon")
    counts = [0] * 8
    for day in range(2451551, 2451551 + 29530):
        counts[I.cycle_class("L", day)] += 1
    check(sum(counts) == 29530 and all(3689 <= c <= 3693 for c in counts), "lunar bins are equal in width over 1000 months")
    must_refuse(lambda: I.cycle_class("Z", 1), "unknown cycle")
    must_refuse(lambda: I.cycle_class("W", True), "boolean day number")
    check(I.CYCLES == {"W": 7, "S": 10, "B": 12, "L": 8, "X11": 11, "X13": 13}, "cycle table")


def test_generator() -> None:
    rng = I.Lcg(1)
    first = (1 * I.LCG_A + I.LCG_C) & I.MASK64
    check(rng.next31() == first >> 33, "first output of the generator")
    second = (first * I.LCG_A + I.LCG_C) & I.MASK64
    check(rng.next31() == second >> 33, "second output of the generator")
    rng = I.Lcg(7)
    draws = [rng.below(3) for _ in range(3000)]
    check(set(draws) == {0, 1, 2}, "below(3) reaches every value")
    check(all(abs(draws.count(v) - 1000) < 120 for v in (0, 1, 2)), "below(3) is close to even")
    check(I.Lcg(5).below(1) == 0, "below(1) is 0")
    must_refuse(lambda: I.Lcg(5).below(0), "below(0)")
    must_refuse(lambda: I.Lcg(5).below((1 << 31) + 1), "bound above 2^31")
    check(0 <= I.Lcg(5).below(1 << 31) < (1 << 31), "bound of exactly 2^31 accepted")
    must_refuse(lambda: I.Lcg(-1), "negative seed")
    must_refuse(lambda: I.Lcg(True), "boolean seed")
    check(I.mix(0) == 0xE220A8397B1DCDAF, "SplitMix64 of seed 0")
    check(I.mix(1) != I.mix(2) and bin(I.mix(1) ^ I.mix(2)).count("1") > 16, "neighbouring seeds are scrambled apart")
    must_refuse(lambda: I.mix(-1), "negative seed to mix")
    must_refuse(lambda: I.mix(True), "boolean seed to mix")
    items = list(range(50))
    I.shuffle(items, I.Lcg(11))
    check(sorted(items) == list(range(50)) and items != list(range(50)), "shuffle permutes")
    again = list(range(50))
    I.shuffle(again, I.Lcg(11))
    check(items == again, "shuffle is repeatable from a seed")
    pair = [0, 1]
    seen = set()
    rng = I.Lcg(3)
    for _ in range(40):
        I.shuffle(pair, rng)
        seen.add(tuple(pair))
    check(seen == {(0, 1), (1, 0)}, "shuffle of two items reaches both orders")


def test_statistic() -> None:
    check(I.cross_statistic([3, 1], [3, 1]) == 8, "R for identical uneven profiles")
    check(I.cross_statistic([3, 1], [1, 3]) == -8, "R for opposite profiles")
    check(I.cross_statistic([2, 2], [3, 1]) == 0, "R is zero when one half is even")
    check(I.cross_statistic([5, 0, 1], [4, 1, 1]) == (15 - 6) * (12 - 6) + (0 - 6) * (3 - 6) + (3 - 6) * (3 - 6), "R by hand, three classes")
    must_refuse(lambda: I.cross_statistic([1, 2], [1, 2, 3]), "profiles of different size")
    must_refuse(lambda: I.cross_statistic([1], [1]), "single class")
    check(I.unpack(I.pack([5, 0, 7]), 3) == [5, 0, 7], "pack round trip")
    check(I.unpack(I.pack([1, 2]) + I.pack([3, 4]), 2) == [4, 6], "packed sums add field by field")
    check(I.unpack(I.pack([I.FIELD_MASK, 1]), 2) == [I.FIELD_MASK, 1], "largest count that fits")
    must_refuse(lambda: I.pack([I.FIELD_MASK + 1]), "count too large for its field")
    must_refuse(lambda: I.pack([-1]), "negative count")
    check(I.redated_profile({0: 2, 1: 1, 7: 3}, 14, "W") == [5, 1, 0, 0, 0, 0, 0], "profile of one bundle")


def weekly_bundles(avoid_sunday: bool) -> dict:
    """Sixty years, 40 records a year spread over 40 consecutive days; optionally none on class 6."""
    bundles = {}
    for year in range(1801, 1861):
        reference_day = ref_new_year(year)
        offsets = {}
        for offset in range(100, 140):
            target = offset
            if avoid_sunday and (reference_day + offset) % 7 == 6:
                target = offset + 1
            offsets[target] = offsets.get(target, 0) + 1
        bundles[year] = offsets
    return bundles


def test_split_half() -> None:
    planted = I.split_half_test(weekly_bundles(True), ref_new_year, "W", 400, 99)
    check(planted["ran"] and planted["p"] == Fraction(1, 401), "a fully avoided weekday is found")
    check(planted["profile_odd_years"][6] == 0 and planted["profile_even_years"][6] == 0, "avoided class is empty")
    check(planted["years"] == [30, 30] and planted["records"] == [1200, 1200], "halves are odd and even years")
    check(planted["permutations_at_least_observed"] == 0 and planted["permutations"] == 400, "permutation counts")
    control = I.split_half_test(weekly_bundles(True), ref_new_year, "X11", 400, 99)
    check(control["ran"] and control["p"] > Fraction(1, 20), "a weekly imprint is not seen in an 11-day cycle")
    plain = I.split_half_test(weekly_bundles(False), ref_new_year, "W", 400, 99)
    check(plain["ran"] and plain["p"] > Fraction(1, 20), "no imprint, no detection")
    same = I.split_half_test(weekly_bundles(True), ref_new_year, "W", 400, 99)
    check(same == planted, "same seed, same result")
    odd, even = I.split_years({1801: {1: 1}, 1802: {1: 1}, 1804: {1: 1}, 1803: {1: 1}})
    check(odd == [1801, 1803] and even == [1802, 1804], "parity split, ascending")
    few_years = {year: {offset: 1 for offset in range(100, 110)} for year in range(1801, 1801 + 2 * I.MIN_YEARS_PER_HALF - 1)}
    check(not I.split_half_test(few_years, ref_new_year, "W", 10, 1)["ran"], "one year short in a half: not run")
    enough_years = {year: {offset: 1 for offset in range(100, 110)} for year in range(1801, 1801 + 2 * I.MIN_YEARS_PER_HALF)}
    check(I.split_half_test(enough_years, ref_new_year, "W", 10, 1)["ran"], "exactly the minimum years: run")
    thin = {year: {100: 1} for year in range(1801, 1801 + 2 * (I.MIN_RECORDS_PER_HALF - 1))}
    check(not I.split_half_test(thin, ref_new_year, "W", 10, 1)["ran"], "one record short in a half: not run")
    just = {year: {100: 1} for year in range(1801, 1801 + 2 * I.MIN_RECORDS_PER_HALF)}
    check(I.split_half_test(just, ref_new_year, "W", 10, 1)["ran"], "exactly the minimum records: run")
    must_refuse(lambda: I.split_half_test({}, ref_new_year, "W", 10, 1), "empty bundles")
    must_refuse(lambda: I.split_half_test({1801: {}}, ref_new_year, "W", 10, 1), "year without records")
    must_refuse(lambda: I.split_half_test({1801: {1: 0}}, ref_new_year, "W", 10, 1), "zero count")
    must_refuse(lambda: I.split_half_test({1801: {1: True}}, ref_new_year, "W", 10, 1), "boolean count")
    must_refuse(lambda: I.split_half_test({1801: {"1": 1}}, ref_new_year, "W", 10, 1), "text offset")
    must_refuse(lambda: I.split_half_test({"1801": {1: 1}}, ref_new_year, "W", 10, 1), "text year")
    must_refuse(lambda: I.split_half_test(weekly_bundles(False), ref_new_year, "W", 0, 1), "zero permutations")
    # The table must equal direct re-dating.
    bundles = weekly_bundles(True)
    years = [1801, 1803, 1805]
    table = I.build_table(bundles, years, ref_new_year, "L")
    direct = I.redated_profile(bundles[1803], ref_new_year(1805), "L")
    check(I.unpack(table[1][2], 8) == direct, "table entry equals direct re-dating")
    for cycle in ("W", "S", "B", "X11", "X13"):
        table = I.build_table(bundles, years, ref_new_year, cycle)
        size = I.cycle_size(cycle)
        same = all(
            I.unpack(table[i][k], size) == I.redated_profile(bundles[years[i]], ref_new_year(years[k]), cycle)
            for i in range(3) for k in range(3)
        )
        check(same, f"rotated table equals direct re-dating for cycle {cycle}")


def test_holm_and_outcome() -> None:
    adjusted = I.holm({"a": Fraction(1, 100), "b": Fraction(1, 30), "c": Fraction(1, 2)})
    check(adjusted == {"a": Fraction(3, 100), "b": Fraction(1, 15), "c": Fraction(1, 2)}, "Holm by hand")
    check(I.holm({"a": Fraction(1, 2), "b": Fraction(1, 2)}) == {"a": Fraction(1), "b": Fraction(1)}, "Holm caps at one")
    check(I.holm({"a": Fraction(1, 10), "b": Fraction(3, 50)}) == {"b": Fraction(3, 25), "a": Fraction(3, 25)}, "Holm keeps order (step-down maximum)")
    must_refuse(lambda: I.holm({"a": Fraction(0)}), "p of zero")
    must_refuse(lambda: I.holm({"a": Fraction(3, 2)}), "p above one")
    must_refuse(lambda: I.holm({"a": 1}), "p not a fraction")
    must_refuse(lambda: I.holm([Fraction(1, 2)]), "p-values not a dict")
    check(I.holm({"a": Fraction(1)}) == {"a": Fraction(1)}, "p of exactly one accepted")
    check(I.outcome(True, True) == "CONTROL_FIRED" and I.outcome(True, False) == "CONTROL_FIRED", "a control that fires outranks everything")
    check(I.outcome(False, False) == "POSITIVE_CONTROL_MISSED", "missed positive control")
    check(I.outcome(False, True) == "PROCEDURE_VALID", "valid procedure")
    must_refuse(lambda: I.outcome(1, True), "non-boolean flag")
    check(I.ALPHA == Fraction(1, 20), "level")


def test_planting() -> None:
    clusters = {1801: {("a", 100): 2, ("b", 100): 1, ("a", 101): 4}}
    reference_day = ref_new_year(1801)
    target = (reference_day + 100) % 7
    moved = I.plant_avoidance(clusters, ref_new_year, "W", target, 1, 1, I.Lcg(1))
    check(moved == {1801: {101: 7}}, "certain avoidance moves every cluster on the class")
    far = I.plant_avoidance(clusters, ref_new_year, "W", target, 1, 1, I.Lcg(1), 4)
    check(far == {1801: {101: 4, 104: 3}}, "a four-day step moves clusters four days")
    must_refuse(lambda: I.plant_avoidance(clusters, ref_new_year, "W", target, 1, 1, I.Lcg(1), 0), "step of zero")
    must_refuse(lambda: I.plant_avoidance(clusters, ref_new_year, "W", target, 1, 1, I.Lcg(1), 8), "step above seven")
    check(I.plant_avoidance(clusters, ref_new_year, "W", target, 1, 1, I.Lcg(1), 7) == {1801: {101: 4, 107: 3}}, "step of seven accepted")
    lunar_start = {1801: {("a", offset): 1 for offset in range(0, 30)}}
    moved_l = I.plant_avoidance(lunar_start, ref_new_year, "L", 2, 1, 1, I.Lcg(1), 4)
    left = sum(count for offset, count in moved_l[1801].items() if I.cycle_class("L", ref_new_year(1801) + offset) == 2)
    check(left == 0 and sum(moved_l[1801].values()) == 30, "a four-day step always leaves a lunar bin")
    zero_class = {1801: {("a", offset): 1 for offset in range(0, 7)}}
    moved_zero = I.plant_avoidance(zero_class, ref_new_year, "W", 0, 1, 1, I.Lcg(1))
    check(sum(moved_zero[1801].values()) == 7 and max(moved_zero[1801].values()) == 2, "class 0 can be the avoided class")
    kept = I.plant_avoidance(clusters, ref_new_year, "W", target, 0, 1, I.Lcg(1))
    check(kept == {1801: {100: 3, 101: 4}}, "zero chance moves nothing")
    check(I.clusters_to_bundles(clusters) == {1801: {100: 3, 101: 4}}, "clusters to bundles")
    must_refuse(lambda: I.plant_avoidance(clusters, ref_new_year, "W", 7, 1, 2, I.Lcg(1)), "class out of range")
    must_refuse(lambda: I.plant_avoidance(clusters, ref_new_year, "W", 0, 3, 2, I.Lcg(1)), "chance above one")
    must_refuse(lambda: I.plant_avoidance(clusters, ref_new_year, "W", 0, 1, 0, I.Lcg(1)), "zero denominator")
    many = {year: {("s", 100 + year % 3): 1} for year in range(1801, 1841)}
    redated = I.redate_clusters(many, I.Lcg(4))
    check(sorted(redated) == sorted(many), "re-dating keeps the set of years")
    odd_sources = sorted(id(many[y]) for y in many if y % 2 == 1)
    odd_targets = sorted(id(redated[y]) for y in redated if y % 2 == 1)
    check(odd_sources == odd_targets, "re-dating stays within parity")
    check(any(redated[y] is not many[y] for y in many), "re-dating moves something")


def test_reference_days() -> None:
    import records as R
    # Known March equinoxes (Greenwich): 2000-03-20 07:35, 2010-03-20 17:32, 2020-03-20 03:50, 1900-03-21 01:39.
    for year, day in ((2000, 20), (2010, 20), (2020, 20), (1900, 21)):
        check(R.ref_finland(year) == I.jdn(year, 3, day), f"equinox day of {year}")
    instant = R.equinox_instant(2000) - (I.jdn(2000, 3, 20) - Fraction(1, 2))
    check(Fraction(7, 24) < instant < Fraction(8, 24), "mean equinox of 2000 falls between 07:00 and 08:00")
    by_day = {}
    for year in range(1750, 1876):
        by_day.setdefault(R.ref_finland(year) - I.jdn(year, 3, 1) + 1, []).append(year)
    check(by_day.get(19) == [1788, 1792, 1796] and len(by_day.get(21, [])) == 39 and len(by_day.get(20, [])) == 84, "equinox days 1750 to 1875")
    check(R.ref_finland_first_frozen(1800) == I.jdn(1800, 3, 21), "first frozen rule is 21 March")
    check(R.reference("F_act") is R.ref_finland and R.reference("F_act", True) is R.ref_finland_first_frozen, "reference rule selection")
    check(R.reference("K_old") is R.ref_kyoto and R.reference("K_old", True) is R.ref_kyoto, "Kyoto rule is the same in both")
    check(R.ref_kyoto(2000) + 1 == I.jdn(2000, 1, 1), "Kyoto offset is day of year")
    must_refuse(lambda: R.reference("F_xyz"), "unknown group")
    must_refuse(lambda: R.equinox_instant(999), "equinox year below range")
    must_refuse(lambda: R.equinox_instant(3001), "equinox year above range")
    check(R.equinox_instant(1000) < R.equinox_instant(3000), "equinox range edges accepted")
    check(R.is_leap(2000) and not R.is_leap(1900) and R.is_leap(1904) and not R.is_leap(1903), "leap years")


def main() -> int:
    for test in (test_day_numbers, test_cycles, test_generator, test_statistic, test_split_half, test_holm_and_outcome, test_planting, test_reference_days):
        test()
    if FAILURES:
        for label in FAILURES:
            sys.stderr.write("FAIL " + label + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
