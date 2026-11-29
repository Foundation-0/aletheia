#!/usr/bin/env python3
"""Made-up records only. Does a strong weekly imprint leak into the other cycles?

Written after the verdict run, to explain why control C4 (a 13-day cycle on Finnish farm
work) came close to firing. 364 days is 52 weeks and also 28 times 13, so the Sundays of
one year fall on the same classes of a 13-day cycle as the Sundays of the next. A weekly
hole therefore repeats in the 13-day cycle from year to year, and the test reads that
as a 13-day imprint. This script measures the leak on network worlds (calibrate.py) with
a weekday avoided with chance 4/5, which is about the size seen in the real record.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calibrate as C  # noqa: E402
import imprint as I  # noqa: E402

WORLDS = 200
SEED = 20261201


def main() -> int:
    for cycle in ("W", "X13", "X11", "S", "B", "L"):
        planted = 0
        plain = 0
        for world in range(WORLDS):
            seed = SEED * 10000 + world
            rng = I.Lcg(I.mix(seed))
            clusters = C.network_world(rng, False)
            bundles = I.plant_avoidance(clusters, C.ref_march_21, "W", 6, 4, 5, rng)
            planted += C.fires(bundles, C.ref_march_21, cycle, I.mix(seed + 500000))
            plain += C.fires(I.clusters_to_bundles(clusters), C.ref_march_21, cycle, I.mix(seed + 500000))
        sys.stdout.write(f"cycle {cycle}: fires in {planted}/{WORLDS} with a weekday avoided at 4/5; {plain}/{WORLDS} with nothing planted\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
