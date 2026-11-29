#!/usr/bin/env python3
"""Known-answer suite on made-up records (PLAN.md section 7). No real data is read.

Worlds:
  KEEPER   one date a year from one keeper for 650 years (gaps, drift, optional trend);
  NETWORK  30 sites for 40 years; each site-year has 8 outing days, several records per
           outing, and all sites share each year's weather shift.
Checks, each over WORLDS worlds at level 1/20 (bounds fixed in PLAN.md section 7):
  nothing planted            -> the test must fire in at most FALSE_ALARM_MAX worlds;
  an avoided day planted     -> the test must fire in at least POWER_MIN worlds;
  each site-year has its own private avoided weekday (no shared one)
                             -> the pooled test must fire in at most FALSE_ALARM_MAX worlds;
  a weak test (each record treated as an independent draw, chi-square table)
                             -> must fire in MORE than FALSE_ALARM_MAX worlds: the suite has
                                to be able to catch a test that ignores clustering.
Exit 0 only if every bound holds. Prints one line per check and a digest of all counts.

The plan's run uses seeds that differ by small whole numbers. A generator of this kind
gives related streams from related seeds, so `--scrambled` repeats the whole suite with
every seed passed through a mixing step first (added after the verdict run, as a check on
the suite itself; see README).
"""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imprint as I  # noqa: E402

SEED_BASE = 20261130
WORLDS = 200
N_PERM = 499
FALSE_ALARM_MAX = 18
POWER_MIN = 160
CHI2_95_DF6 = Fraction(12592, 1000)   # chi-square 0.95 point, 6 degrees of freedom


SCRAMBLE = False


def start(seed: int) -> int:
    """Starting state for a seed. With --scrambled, neighbouring seeds are mixed apart first."""
    return I.mix(seed) if SCRAMBLE else seed


def tri(rng: I.Lcg, half_width: int, terms: int) -> int:
    """Sum of `terms` uniform integers in [-half_width, half_width]."""
    return sum(rng.below(2 * half_width + 1) - half_width for _ in range(terms))


def ref_new_year(year: int) -> int:
    return I.jdn(year, 1, 1) - 1


def ref_march_21(year: int) -> int:
    return I.jdn(year, 3, 21)


def keeper_world(rng: I.Lcg, persistent: bool, trend: bool) -> dict:
    clusters = {}
    drift = 0
    first, last = 1223, 1872
    for year in range(first, last + 1):
        drift = ((9 * drift) // 10 if persistent else 0) + tri(rng, 2, 2)
        offset = 100 + drift + tri(rng, 3, 3)
        if trend:
            offset += ((year - first) * 10) // (last - first)
        if rng.below(5) < 4:
            clusters[year] = {(0, offset): 1}
    return clusters


def network_world(rng: I.Lcg, private_rhythm: bool) -> dict:
    clusters = {}
    site_shift = [tri(rng, 5, 2) for _ in range(30)]
    for year in range(1836, 1876):
        reference_day = ref_march_21(year)
        year_shift = tri(rng, 4, 3)
        items = {}
        for site in range(30):
            avoided = rng.below(7)
            for _ in range(8):
                offset = 60 + year_shift + site_shift[site] + tri(rng, 10, 3)
                if private_rhythm and (reference_day + offset) % 7 == avoided:
                    offset += 1
                key = (site, offset)
                items[key] = items.get(key, 0) + 1 + rng.below(6)
        clusters[year] = items
    return clusters


def fires(bundles: dict, ref, cycle: str, seed: int) -> bool:
    result = I.split_half_test(bundles, ref, cycle, N_PERM, seed)
    I.require(result["ran"], "a calibration world was too small to test")
    return result["p"] <= I.ALPHA


def weak_test_fires(bundles: dict, ref) -> bool:
    """Chi-square on weekday counts with every record treated as independent."""
    counts = [0] * 7
    for year, offsets in bundles.items():
        reference_day = ref(year)
        for offset, count in offsets.items():
            counts[(reference_day + offset) % 7] += count
    total = sum(counts)
    chi2 = Fraction(7 * sum(c * c for c in counts), total) - total
    return chi2 >= CHI2_95_DF6


def main() -> int:
    lines = []
    ok = True

    def record(label: str, count: int, good: bool) -> None:
        nonlocal ok
        ok = ok and good
        lines.append((label, count, good))
        sys.stdout.write(f"{'ok  ' if good else 'FAIL'} {label}: {count}/{WORLDS}\n")
        sys.stdout.flush()

    setting = 0
    for persistent, trend in ((False, False), (True, True)):
        for cycle in ("W", "B", "L"):
            setting += 1
            count = 0
            for world in range(WORLDS):
                seed = SEED_BASE * 10000 + setting * 1000 + world
                clusters = keeper_world(I.Lcg(start(seed)), persistent, trend)
                count += fires(I.clusters_to_bundles(clusters), ref_new_year, cycle, start(seed + 500000))
            record(f"keeper persistent={int(persistent)} trend={int(trend)} cycle={cycle} nothing planted", count, count <= FALSE_ALARM_MAX)

    setting += 1
    count = 0
    for world in range(WORLDS):
        seed = SEED_BASE * 10000 + setting * 1000 + world
        rng = I.Lcg(start(seed))
        clusters = keeper_world(rng, True, True)
        bundles = I.plant_avoidance(clusters, ref_new_year, "B", 3, 1, 2, rng)
        count += fires(bundles, ref_new_year, "B", start(seed + 500000))
    record("keeper cycle=B one class avoided with chance 1/2", count, count >= POWER_MIN)

    for cycle in ("W", "S", "L", "X11"):
        setting += 1
        count = 0
        for world in range(WORLDS):
            seed = SEED_BASE * 10000 + setting * 1000 + world
            clusters = network_world(I.Lcg(start(seed)), False)
            count += fires(I.clusters_to_bundles(clusters), ref_march_21, cycle, start(seed + 500000))
        record(f"network cycle={cycle} nothing planted", count, count <= FALSE_ALARM_MAX)

    setting += 1
    count = 0
    weak = 0
    for world in range(WORLDS):
        seed = SEED_BASE * 10000 + setting * 1000 + world
        clusters = network_world(I.Lcg(start(seed)), False)
        weak += weak_test_fires(I.clusters_to_bundles(clusters), ref_march_21)
    record("network weak test (records treated as independent) nothing planted, MUST exceed bound", weak, weak > FALSE_ALARM_MAX)

    setting += 1
    count = 0
    for world in range(WORLDS):
        seed = SEED_BASE * 10000 + setting * 1000 + world
        rng = I.Lcg(start(seed))
        clusters = network_world(rng, False)
        bundles = I.plant_avoidance(clusters, ref_march_21, "W", 6, 1, 5, rng)
        count += fires(bundles, ref_march_21, "W", start(seed + 500000))
    record("network cycle=W one weekday avoided with chance 1/5", count, count >= POWER_MIN)

    setting += 1
    count = 0
    for world in range(WORLDS):
        seed = SEED_BASE * 10000 + setting * 1000 + world
        clusters = network_world(I.Lcg(start(seed)), True)
        count += fires(I.clusters_to_bundles(clusters), ref_march_21, "W", start(seed + 500000))
    record("network cycle=W private avoided weekday per site-year, no shared one", count, count <= FALSE_ALARM_MAX)

    digest = hashlib.sha256(json.dumps(lines, sort_keys=True).encode("utf-8")).hexdigest()
    sys.stdout.write(f"digest {digest}\n")
    sys.stdout.write("CALIBRATION_OK\n" if ok else "CALIBRATION_FAILED\n")
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--scrambled"]:
        SCRAMBLE = True
    elif sys.argv[1:]:
        sys.stderr.write("usage: calibrate.py [--scrambled]\n")
        raise SystemExit(2)
    raise SystemExit(main())
