#!/usr/bin/env python3
"""Description only, written after the verdict run. Changes no result.

Test Q8 (Kyoto 1873-2010 against the week) fired with a Holm-adjusted p of 1000/20001,
against a line of 1/20 = 1000.05/20001: one more permutation at or above the observed
value would have reversed it. This script (a) repeats that one test with 2,000,000
permutations from an unrelated starting state, to show where the permutation probability
sits relative to the line of 1/160 that the second-smallest of nine p-values has to meet,
and (b) gives the exact chance, if every weekday were equally likely and years were
independent, of at least as many Saturday and Sunday dates as were recorded. The weekend
was picked out after seeing the profile, so (b) is a description and not a test.
"""
from __future__ import annotations

from fractions import Fraction
from math import comb
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import imprint as I  # noqa: E402
import records as R  # noqa: E402

LONG_RUN = 2000000
SEED = 20261202


def main() -> int:
    groups = R.load_groups()
    bundles = I.clusters_to_bundles(groups["K_new"])
    result = I.split_half_test(bundles, R.reference("K_new"), "W", LONG_RUN, I.mix(SEED))
    counts = [a + b for a, b in zip(result["profile_odd_years"], result["profile_even_years"])]
    total = sum(counts)
    weekend = counts[5] + counts[6]
    tail = sum(Fraction(comb(total, k) * 2 ** k * 5 ** (total - k), 7 ** total) for k in range(weekend, total + 1))
    kinds = {"newspaper or broadcaster": 0, "railway advertisement": 0, "other": 0}
    for line in R.read_input("K").decode("latin-1").split("\n"):
        fields = line.rstrip("\r").split("\t")
        if len(fields) == 5 and fields[0].strip().isdigit() and fields[1].strip() and R.K_SPLIT < int(fields[0]) <= R.K_LAST:
            name = fields[4].upper()
            kind = "railway advertisement" if "ADV" in name or "AVD" in name else ("newspaper or broadcaster" if "NEWS" in name or "NHK" in name else "other")
            kinds[kind] += 1
    out = {
        "long_run_permutations": LONG_RUN,
        "long_run_at_least_observed": result["permutations_at_least_observed"],
        "long_run_p": f"{result['p'].numerator}/{result['p'].denominator}",
        "line_for_second_smallest_of_nine": "1/160",
        "long_run_p_is_below_the_line": result["p"] <= Fraction(1, 160),
        "weekday_counts_monday_to_sunday": counts,
        "records": total,
        "saturday_and_sunday": weekend,
        "exact_chance_of_at_least_that_many_if_even": f"{tail.numerator}/{tail.denominator}",
        "exact_chance_rounded_per_million": (tail * 1000000).numerator // (tail * 1000000).denominator,
        "record_kinds_1873_to_2010": kinds,
    }
    (HERE / "precision_check.json").write_text(json.dumps(out, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    sys.stdout.write(json.dumps({k: v for k, v in out.items() if k != "exact_chance_of_at_least_that_many_if_even"}, sort_keys=True, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
