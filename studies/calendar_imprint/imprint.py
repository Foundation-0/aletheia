#!/usr/bin/env python3
"""Calendar-imprint test. Integers and exact fractions only; no floats.

Question: do the dates in a hand-kept record sit unevenly in a calendar cycle
(the seven-day week, the ten stems, the twelve branches, the lunar month)?

Method (PLAN.md sections 3 to 5):
  * every record is (year, offset): the offset counts days from a reference
    day of its year, so a record can be re-dated into another year;
  * a record's class in a cycle comes from its Julian Day Number;
  * years are split by parity into two halves; each half gives a profile of
    counts per class; the statistic R is the cross-product of the two centred
    profiles, so R is large only when both halves show the same unevenness;
  * chance is judged by moving each year's whole bundle of records into another
    year of the same half, at random, and recomputing R.

No assert statements: every guard raises ImprintError.
"""
from __future__ import annotations

from fractions import Fraction

MASK64 = (1 << 64) - 1
LCG_A = 6364136223846793005
LCG_C = 1442695040888963407
NANO = 10 ** 9
SYNODIC_N = 29530588861            # mean synodic month in units of 1e-9 day
NEW_MOON_EPOCH_N = 2451550097660000  # a mean new moon, JD 2451550.09766, same units
LUNAR_BINS = 8
CYCLES = {"W": 7, "S": 10, "B": 12, "L": LUNAR_BINS, "X11": 11, "X13": 13}
ALPHA = Fraction(1, 20)
MIN_YEARS_PER_HALF = 12
MIN_RECORDS_PER_HALF = 40
FIELD_BITS = 32
FIELD_MASK = (1 << FIELD_BITS) - 1


class ImprintError(ValueError):
    """Raised when an input or a precondition of the plan is not met."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ImprintError(message)


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def jdn(year: int, month: int, day: int) -> int:
    """Julian Day Number of a date in the Gregorian calendar (proleptic)."""
    require(is_int(year) and is_int(month) and is_int(day), "date parts must be integers")
    require(1 <= month <= 12, "month out of range")
    require(1 <= day <= 31, "day out of range")
    require(-4000 <= year <= 4000, "year out of range")
    a = (14 - month) // 12
    yy = year + 4800 - a
    mm = month + 12 * a - 3
    return day + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045


def cycle_size(cycle: str) -> int:
    require(cycle in CYCLES, f"unknown cycle {cycle!r}")
    return CYCLES[cycle]


def cycle_class(cycle: str, day_number: int) -> int:
    """Class of a Julian Day Number in a cycle (0 .. size-1)."""
    require(is_int(day_number), "day number must be an integer")
    size = cycle_size(cycle)
    if cycle == "L":
        age = (day_number * NANO - NEW_MOON_EPOCH_N) % SYNODIC_N
        return (LUNAR_BINS * age) // SYNODIC_N
    return day_number % size


class Lcg:
    """The plan's generator: 64-bit linear congruential, top 31 bits used."""

    def __init__(self, seed: int) -> None:
        require(is_int(seed) and seed >= 0, "seed must be a non-negative integer")
        self.state = seed & MASK64

    def next31(self) -> int:
        self.state = (self.state * LCG_A + LCG_C) & MASK64
        return self.state >> 33

    def below(self, bound: int) -> int:
        require(is_int(bound) and 1 <= bound <= (1 << 31), "bound out of range")
        limit = ((1 << 31) // bound) * bound
        while True:
            value = self.next31()
            if value < limit:
                return value % bound


def mix(seed: int) -> int:
    """SplitMix64 finalizer. Turns neighbouring seeds into unrelated starting states."""
    require(is_int(seed) and seed >= 0, "seed must be a non-negative integer")
    z = (seed + 0x9E3779B97F4A7C15) & MASK64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    return z ^ (z >> 31)


def shuffle(items: list, rng: Lcg) -> None:
    """Fisher-Yates, from the last position down to the second."""
    for i in range(len(items) - 1, 0, -1):
        j = rng.below(i + 1)
        items[i], items[j] = items[j], items[i]


def check_bundles(bundles: dict) -> None:
    require(isinstance(bundles, dict) and len(bundles) > 0, "bundles must be a non-empty dict")
    for year, offsets in bundles.items():
        require(is_int(year), "year must be an integer")
        require(isinstance(offsets, dict) and len(offsets) > 0, f"year {year} has no records")
        for offset, count in offsets.items():
            require(is_int(offset), "offset must be an integer")
            require(is_int(count) and count >= 1, "count must be a positive integer")


def split_years(bundles: dict) -> tuple:
    """Half A is the odd years, half B the even years, each ascending."""
    odd = sorted(y for y in bundles if y % 2 == 1)
    even = sorted(y for y in bundles if y % 2 == 0)
    return odd, even


def pack(counts: list) -> int:
    total = 0
    for position, value in enumerate(counts):
        require(0 <= value <= FIELD_MASK, "count does not fit its field")
        total |= value << (FIELD_BITS * position)
    return total


def unpack(packed: int, size: int) -> list:
    return [(packed >> (FIELD_BITS * position)) & FIELD_MASK for position in range(size)]


def redated_profile(offsets: dict, reference_day: int, cycle: str) -> list:
    """Counts per class of one year's records dated from a given reference day."""
    counts = [0] * cycle_size(cycle)
    for offset, count in offsets.items():
        counts[cycle_class(cycle, reference_day + offset)] += count
    return counts


def build_table(bundles: dict, years: list, ref, cycle: str) -> list:
    """table[i][k]: packed profile of the bundle of years[i] re-dated into years[k]."""
    refs = [ref(year) for year in years]
    size = cycle_size(cycle)
    table = []
    if cycle == "L":
        for year in years:
            offsets = bundles[year]
            table.append([pack(redated_profile(offsets, reference_day, cycle)) for reference_day in refs])
        return table
    # For a cycle of whole days, moving a bundle to another year only rotates its profile.
    shifts = [reference_day % size for reference_day in refs]
    for year in years:
        base = redated_profile(bundles[year], 0, cycle)
        rotated = [pack([base[(c - shift) % size] for c in range(size)]) for shift in range(size)]
        table.append([rotated[shift] for shift in shifts])
    return table


def cross_statistic(profile_a: list, profile_b: list) -> int:
    """R = sum over classes of (m*a - nA) * (m*b - nB)."""
    require(len(profile_a) == len(profile_b) and len(profile_a) >= 2, "profiles must have equal size")
    size = len(profile_a)
    n_a = sum(profile_a)
    n_b = sum(profile_b)
    return sum((size * a - n_a) * (size * b - n_b) for a, b in zip(profile_a, profile_b))


def split_half_test(bundles: dict, ref, cycle: str, n_perm: int, seed: int) -> dict:
    """The plan's test for one group of records and one cycle."""
    check_bundles(bundles)
    require(is_int(n_perm) and n_perm >= 1, "n_perm must be a positive integer")
    size = cycle_size(cycle)
    halves = split_years(bundles)
    record_counts = [sum(sum(bundles[y].values()) for y in half) for half in halves]
    result = {
        "cycle": cycle,
        "classes": size,
        "years": [len(halves[0]), len(halves[1])],
        "records": record_counts,
        "ran": False,
    }
    if min(len(halves[0]), len(halves[1])) < MIN_YEARS_PER_HALF or min(record_counts) < MIN_RECORDS_PER_HALF:
        result["reason_not_run"] = "too few years or records in a half"
        return result
    tables = [build_table(bundles, half, ref, cycle) for half in halves]
    observed = [unpack(sum(tables[h][i][i] for i in range(len(halves[h]))), size) for h in (0, 1)]
    r_observed = cross_statistic(observed[0], observed[1])
    rng = Lcg(seed)
    orders = [list(range(len(halves[0]))), list(range(len(halves[1])))]
    at_least = 0
    for _ in range(n_perm):
        profiles = []
        for h in (0, 1):
            order = orders[h]
            shuffle(order, rng)
            table = tables[h]
            total = 0
            for i, k in enumerate(order):
                total += table[i][k]
            profiles.append(unpack(total, size))
        if cross_statistic(profiles[0], profiles[1]) >= r_observed:
            at_least += 1
    result.update({
        "ran": True,
        "profile_odd_years": observed[0],
        "profile_even_years": observed[1],
        "r_observed": r_observed,
        "permutations": n_perm,
        "permutations_at_least_observed": at_least,
        "p": Fraction(1 + at_least, 1 + n_perm),
    })
    return result


def holm(p_values: dict) -> dict:
    """Holm step-down adjusted p-values. Keys are test names; ties keep name order."""
    require(isinstance(p_values, dict), "p_values must be a dict")
    for name, p in p_values.items():
        require(isinstance(p, Fraction) and Fraction(0) < p <= Fraction(1), f"bad p-value for {name}")
    ordered = sorted(p_values, key=lambda name: (p_values[name], name))
    count = len(ordered)
    adjusted = {}
    running = Fraction(0)
    for rank, name in enumerate(ordered):
        value = min(Fraction(1), (count - rank) * p_values[name])
        running = max(running, value)
        adjusted[name] = running
    return adjusted


def outcome(control_fired: bool, positive_fired: bool) -> str:
    """PLAN.md section 6."""
    require(isinstance(control_fired, bool) and isinstance(positive_fired, bool), "flags must be booleans")
    if control_fired:
        return "CONTROL_FIRED"
    if not positive_fired:
        return "POSITIVE_CONTROL_MISSED"
    return "PROCEDURE_VALID"


def plant_avoidance(clusters: dict, ref, cycle: str, avoided_class: int, numerator: int, denominator: int, rng: Lcg, step: int = 1) -> dict:
    """Move clusters that fall on one class `step` days later, each with chance numerator/denominator.

    clusters: year -> {(cluster_key, offset): count}. Records sharing a cluster key and
    offset move together. Returns bundles: year -> {offset: count}.
    """
    require(is_int(numerator) and is_int(denominator) and 0 <= numerator <= denominator and denominator >= 1, "bad chance")
    require(0 <= avoided_class < cycle_size(cycle), "avoided class out of range")
    require(is_int(step) and 1 <= step <= 7, "step must be 1 to 7 days")
    bundles = {}
    for year in sorted(clusters):
        reference_day = ref(year)
        out = {}
        for key in sorted(clusters[year]):
            offset = key[1]
            count = clusters[year][key]
            if cycle_class(cycle, reference_day + offset) == avoided_class and rng.below(denominator) < numerator:
                offset += step
            out[offset] = out.get(offset, 0) + count
        bundles[year] = out
    return bundles


def clusters_to_bundles(clusters: dict) -> dict:
    bundles = {}
    for year, items in clusters.items():
        out = {}
        for key, count in items.items():
            out[key[1]] = out.get(key[1], 0) + count
        bundles[year] = out
    return bundles


def redate_clusters(clusters: dict, rng: Lcg) -> dict:
    """Move every year's clusters into a random other year of the same parity (one permutation per half)."""
    out = {}
    for parity in (1, 0):
        years = sorted(y for y in clusters if y % 2 == parity)
        targets = list(years)
        shuffle(targets, rng)
        for source, target in zip(years, targets):
            out[target] = clusters[source]
    return out
