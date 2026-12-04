#!/usr/bin/env python3
"""
The Aletheia Method -- Law 2b on a transmitted number (1-second exact demo).

A number handed down in an old text disagrees with the number computed today.
Law 2b says: before closing the mismatch as an error, search a declared family of
transformations for the question the old number answers exactly, and let the
anti-epicycle guards decide whether the fit counts.

Pure Python 3 standard library, exact integers and fractions only, zero floats,
zero bare `assert` statements. Identical output under -I -B, -I -O -B and
-I -B -W error.

  Stage 1 -- Portal: seven working figures from Liu Hui's circle computation
      (263 CE) and the literal reading that fails on the first of them.
  Stage 2 -- Declared search family: his own doubling step under 12 conventions
      for keeping remainders (2 free choices), fixed before any figure is tested.
  Stage 3 -- Calibrate on the first figure only; test on the five held-out figures.
  Stage 4 -- Null panel: the same search on 12 tables that should not fit.
  Stage 5 -- The measured record goes to
      aletheia.gates_v2.certify_transformational_steelman.
  Stage 6 -- A fit that must be refused: one transmitted count, one free choice.
  Stage 7 -- Must-fail controls on the record and on the data.

Every count in the record is computed here. The gate itself checks only that a
record is well formed and that its counts satisfy the guards.

The transmitted figures are typed in from the sources named in README.md. The
demo checks arithmetic; it does not check the transcription.

Run:
  python3 -I -O -B -W error examples/law2b_transmitted_number/run_demo.py
  python3 -I -O -B -W error examples/law2b_transmitted_number/run_demo.py --json
"""
from __future__ import annotations

from fractions import Fraction
import json
from math import isqrt
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia.gates_v2 import certify_transformational_steelman  # noqa: E402


class DemoError(Exception):
    """A check in the demo did not hold."""


def req(cond: bool, msg: str) -> None:
    if not cond:
        raise DemoError(msg)


# ---------------------------------------------------------------------------
# Transmitted data (typed in; see README.md for the sources)
# ---------------------------------------------------------------------------

# Liu Hui, commentary on the Nine Chapters, circle-field rule. Radius 10 cun = 1,000,000 hu.
# Squared side of the inscribed 12-, 24-, 48- and 96-gon, in square hu, as he states them,
# and the quarter of the previous squared side, as he states it at each step.
RADIUS_HU = 10 ** 6
LIU_HUI_SQUARED_SIDES = {12: 267949193445, 24: 68148349466, 48: 17110278813, 96: 4282154012}
LIU_HUI_QUARTER_SQUARES = {24: 66987298361, 48: 17037087366, 96: 4277569703}

# Shen Kuo, Dream Pool Essays, chapter 18: the note to the Go-board count says the word
# "ten thousand" is written 52 times. The board has 19 lines.
SHEN_KUO_NOTE_COUNT = 52
GO_BOARD_LINES = 19

PLACES = (0, 1, 2, 3, 4, 5)          # decimal places of a hu kept in the long leg
MODES = ("floor", "nearest")         # remainders cut off, or rounded
CONVENTIONS = tuple((p, m) for p in PLACES for m in MODES)
CALIBRATION_KEYS = ("side_12",)
HELD_OUT_KEYS = ("side_24", "quarter_48", "side_48", "quarter_96", "side_96")
HELD_OUT_INDEPENDENT = ("side_24", "side_48", "side_96")   # each quarter follows from a side
MAX_NULL_RATE = Fraction(1, 10)
PRECISION = 10 ** 40


def transmitted_table() -> dict[str, int]:
    return {
        "side_12": LIU_HUI_SQUARED_SIDES[12],
        "quarter_24": LIU_HUI_QUARTER_SQUARES[24],
        "side_24": LIU_HUI_SQUARED_SIDES[24],
        "quarter_48": LIU_HUI_QUARTER_SQUARES[48],
        "side_48": LIU_HUI_SQUARED_SIDES[48],
        "quarter_96": LIU_HUI_QUARTER_SQUARES[96],
        "side_96": LIU_HUI_SQUARED_SIDES[96],
    }


# ---------------------------------------------------------------------------
# The literal reading: true squared sides, bracketed exactly
# ---------------------------------------------------------------------------

def true_squared_sides() -> dict[int, tuple[int, int]]:
    """Squared side of the regular n-gon in a circle of radius RADIUS_HU, in square hu, as a
    pair (floor, nearest). The recurrence is s' = 2 - sqrt(4 - s) for squared sides in the unit
    circle, carried as an integer interval at PRECISION; a result is returned only when both ends
    of the interval agree on the floor and on the rounding."""
    scale = PRECISION
    lo = hi = scale                                   # squared side of the hexagon is 1
    out: dict[int, tuple[int, int]] = {}
    n = 6
    unit = RADIUS_HU * RADIUS_HU
    for _ in range(4):
        root_lo = isqrt((4 * scale - hi) * scale)
        root_hi = isqrt((4 * scale - lo) * scale) + 1
        lo, hi = 2 * scale - root_hi, 2 * scale - root_lo
        req(0 < lo <= hi, "true side bracket stays positive")
        n *= 2
        floor_lo, floor_hi = lo * unit // scale, hi * unit // scale
        near_lo, near_hi = (2 * lo * unit + scale) // (2 * scale), (2 * hi * unit + scale) // (2 * scale)
        req(floor_lo == floor_hi and near_lo == near_hi, f"true {n}-gon side is not resolved at this precision")
        out[n] = (floor_lo, near_lo)
    return out


# ---------------------------------------------------------------------------
# The declared family: his doubling step under a remainder convention
# ---------------------------------------------------------------------------

def round_sqrt(value: int, mode: str) -> int:
    root = isqrt(value)
    if mode == "floor":
        return root
    return root + 1 if value - root * root > root else root   # nearest: (root + 1/2)^2 < value


def replay(places: int, mode: str) -> dict[str, int]:
    """Liu Hui's step, in hu: quarter the squared side; take the long leg by square root, kept to
    `places` decimal places of a hu; subtract it from the radius; square that; add the quarter
    back. Every remainder is cut off (mode 'floor') or rounded (mode 'nearest')."""
    req(mode in MODES and places in PLACES, "replay arguments")
    unit = 10 ** places

    def cut(num: int, den: int) -> int:
        return num // den if mode == "floor" else (2 * num + den) // (2 * den)

    square = RADIUS_HU * RADIUS_HU
    out: dict[str, int] = {}
    n = 6
    for _ in range(4):
        quarter = cut(square, 4)
        leg = round_sqrt((RADIUS_HU * RADIUS_HU - quarter) * unit * unit, mode)
        short = RADIUS_HU * unit - leg
        square = cut(short * short, unit * unit) + quarter
        n *= 2
        out[f"quarter_{n}"] = quarter
        out[f"side_{n}"] = square
    return out


def search(table: dict[str, int]) -> dict[str, Any]:
    """Calibrate on the first figure, then test the survivors on the held-out figures."""
    replays = {conv: replay(*conv) for conv in CONVENTIONS}
    calibrated = [c for c in CONVENTIONS if all(replays[c][k] == table[k] for k in CALIBRATION_KEYS)]
    passing = [c for c in calibrated if all(replays[c][k] == table[k] for k in HELD_OUT_KEYS)]
    best_wrong = max(
        (sum(replays[c][k] == table[k] for k in HELD_OUT_KEYS) for c in CONVENTIONS if c not in passing),
        default=0,
    )
    return {"calibrated": calibrated, "passing": passing, "best_wrong_held_out_matches": best_wrong}


def null_tables(table: dict[str, int], true_sides: dict[int, tuple[int, int]]) -> list[tuple[str, dict[str, int]]]:
    """Tables that should not fit: each held-out figure moved by one unit in its last place, and the
    two literal tables (true values cut off, true values rounded)."""
    out: list[tuple[str, dict[str, int]]] = []
    for key in HELD_OUT_KEYS:
        for step in (-1, 1):
            altered = dict(table)
            altered[key] += step
            out.append((f"{key}{step:+d}", altered))
    for idx, label in ((0, "true_cut_off"), (1, "true_rounded")):
        literal = dict(table)
        for n in (24, 48, 96):
            literal[f"side_{n}"] = true_sides[n][idx]
        literal["quarter_48"] = true_sides[24][idx] // 4
        literal["quarter_96"] = true_sides[48][idx] // 4
        out.append((label, literal))
    return out


# ---------------------------------------------------------------------------
# The record
# ---------------------------------------------------------------------------

def fmt(q: Fraction) -> str:
    return str(q.numerator) if q.denominator == 1 else f"{q.numerator}/{q.denominator}"


def rescue_record(*, witness: str, family: str, searched: list[str], core: str, modified: str,
                  dof: int, constraints: int, passed: int, total: int, null_hits: int, null_total: int) -> dict[str, Any]:
    return {
        "proposed_verdict": "TRANSFORMED_EXACT",
        "literal_failed": True,
        "literal_failure_witness": witness,
        "families_searched": searched,
        "transform_family": family,
        "preserved_invariant_core": core,
        "modified_hypotheses": modified,
        "transform_rank": 1,
        "transform_dof": dof,
        "held_out_constraints": constraints,
        "fixed_globally": True,
        "target_pass_count": passed,
        "target_total_count": total,
        "null_false_passes": null_hits,
        "null_total": null_total,
        "max_null_rate": fmt(MAX_NULL_RATE),
        "residual_gap": "0",
        "max_residual_gap": "0",
        "relabelled_as_literal": False,
        "surviving_obstruction": None,
        "obstruction_survives_all_searched": False,
    }


def refusal(record: dict[str, Any]) -> str:
    """The gate's refusal code for `record`; fails if the gate admits it."""
    try:
        certify_transformational_steelman(record)
    except ValueError as exc:
        return str(exc)
    raise DemoError("the gate admitted a record it must refuse")


def liu_hui_case(table: dict[str, int]) -> dict[str, Any]:
    true_sides = true_squared_sides()
    literal_first = true_sides[12][0]
    literal_failed = literal_first != table["side_12"]
    found = search(table)
    nulls = null_tables(table, true_sides)
    null_hits = [label for label, null in nulls if search(null)["passing"]]
    passing = found["passing"]
    replayed = replay(*passing[0]) if passing else {}
    passed = sum(replayed.get(k) == table[k] for k in HELD_OUT_KEYS)
    record = rescue_record(
        witness=(f"true 12-gon squared side cut off is {literal_first} square hu "
                 f"but the text states {table['side_12']}"),
        family="T7_ORDER_DOMAIN_RESIDUAL",
        searched=["T7_ORDER_DOMAIN_RESIDUAL"],
        core="polygon doubling by the half-chord step from the hexagon in a circle of radius 1000000 hu",
        modified=("figures are the output of the step with the long leg kept to a fixed number of decimal places "
                  "of a hu and remainders cut off or rounded; they are not the true squared sides"),
        dof=2,
        constraints=len(HELD_OUT_INDEPENDENT),
        passed=passed,
        total=len(HELD_OUT_KEYS),
        null_hits=len(null_hits),
        null_total=len(nulls),
    )
    return {
        "literal_first_figure": literal_first,
        "literal_failed": literal_failed,
        "conventions_declared": len(CONVENTIONS),
        "calibrated_on_first_figure": [list(c) for c in found["calibrated"]],
        "passing_held_out": [list(c) for c in passing],
        "best_wrong_held_out_matches": found["best_wrong_held_out_matches"],
        "held_out_figures": len(HELD_OUT_KEYS),
        "null_tables": len(nulls),
        "null_false_passes": null_hits,
        "record": record,
    }


def myriads_needed(lines: int) -> int:
    """How many times 'ten thousand' must be written to reach 3^(lines*lines): the largest k with
    10^(4k) <= 3^(lines^2)."""
    return (len(str(3 ** (lines * lines))) - 1) // 4


def shen_kuo_case() -> dict[str, Any]:
    literal = myriads_needed(GO_BOARD_LINES)
    reach = {myriads_needed(n): n for n in range(2, 41)}
    fitting_board = reach.get(SHEN_KUO_NOTE_COUNT)
    null_counts = [c for c in range(SHEN_KUO_NOTE_COUNT - 25, SHEN_KUO_NOTE_COUNT + 26) if c != SHEN_KUO_NOTE_COUNT]
    null_hits = [c for c in null_counts if c in reach]
    record = rescue_record(
        witness=f"a board of {GO_BOARD_LINES} lines needs the word written {literal} times but the note says {SHEN_KUO_NOTE_COUNT}",
        family="T1_GAUGE_SIMILARITY",
        searched=["T1_GAUGE_SIMILARITY"],
        core="the count of the word ten thousand needed to write 3 to the number of points",
        modified=f"the board has {fitting_board} lines instead of {GO_BOARD_LINES}",
        dof=1,
        constraints=1,
        passed=1,
        total=1,
        null_hits=len(null_hits),
        null_total=len(null_counts),
    )
    clean_nulls = dict(record, null_false_passes=0)
    return {
        "literal_count": literal,
        "transmitted_count": SHEN_KUO_NOTE_COUNT,
        "fitting_board_lines": fitting_board,
        "null_counts_tested": len(null_counts),
        "null_counts_reached_by_some_board": null_hits,
        "refusal_as_measured": refusal(record),
        "refusal_if_the_nulls_had_been_clean": refusal(clean_nulls),
    }


def must_fail_controls(table: dict[str, int], record: dict[str, Any]) -> dict[str, str]:
    """Each control must be refused, with the code shown."""
    out: dict[str, str] = {}
    out["closing_as_an_error_without_a_search"] = refusal(dict(record, proposed_verdict="FALSIFIED_RAW"))
    out["literal_reading_did_not_fail"] = refusal(dict(record, literal_failed=False))
    out["transformed_claim_presented_as_the_literal_one"] = refusal(dict(record, relabelled_as_literal=True))
    out["as_many_free_choices_as_held_out_figures"] = refusal(dict(record, held_out_constraints=record["transform_dof"]))
    out["null_panel_too_small_to_resolve_the_ceiling"] = refusal(dict(record, null_total=5))
    out["convention_chosen_per_figure"] = refusal(dict(record, fixed_globally=False))
    corrupted = dict(table)
    corrupted["side_48"] += 1
    case = liu_hui_case(corrupted)
    req(case["passing_held_out"] == [], "a corrupted held-out figure must leave no passing convention")
    out["one_held_out_figure_altered"] = refusal(case["record"])
    return out


def run() -> dict[str, Any]:
    table = transmitted_table()
    liu = liu_hui_case(table)
    req(liu["literal_failed"], "stage 1: the literal reading must fail")
    req(len(liu["passing_held_out"]) == 1, "stage 3: exactly one convention must pass the held-out figures")
    req(len(liu["calibrated_on_first_figure"]) > 1, "stage 3: the first figure alone must not settle the convention")
    verdict = certify_transformational_steelman(liu["record"])
    req(verdict["status"] == "CERTIFIED_TRANSFORMED_EXACT", "stage 5: gate status")
    shen = shen_kuo_case()
    req(shen["literal_count"] != shen["transmitted_count"], "stage 6: the literal count must differ")
    req(shen["fitting_board_lines"] is not None, "stage 6: the free board size must reach the transmitted count")
    controls = must_fail_controls(table, liu["record"])
    return {
        "demo": "law2b_transmitted_number",
        "liu_hui_working_figures": liu,
        "gate_verdict": verdict,
        "shen_kuo_note_count": shen,
        "must_fail_controls": controls,
    }


def main(argv: list[str]) -> int:
    if argv not in ([], ["--json"]):
        sys.stderr.write("usage: run_demo.py [--json]\n")
        return 2
    try:
        result = run()
    except DemoError as exc:
        sys.stdout.write(f"FAIL LAW2B_TRANSMITTED_NUMBER error={exc}\n")
        return 1
    if argv == ["--json"]:
        sys.stdout.write(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n")
        return 0
    liu, shen = result["liu_hui_working_figures"], result["shen_kuo_note_count"]
    places, mode = liu["passing_held_out"][0]
    lines = [
        "Stage 1  literal reading fails: true 12-gon squared side cut off = "
        f"{liu['literal_first_figure']}, text states {LIU_HUI_SQUARED_SIDES[12]}",
        f"Stage 2  declared family: {liu['conventions_declared']} remainder conventions, 2 free choices",
        f"Stage 3  calibrated on the first figure: {len(liu['calibrated_on_first_figure'])} conventions survive; "
        f"held-out figures: 1 passes all {liu['held_out_figures']} (places={places}, mode={mode}); "
        f"best wrong convention matches {liu['best_wrong_held_out_matches']}",
        f"Stage 4  null panel: {len(liu['null_false_passes'])} of {liu['null_tables']} tables that should not fit were fitted",
        f"Stage 5  gate: {result['gate_verdict']['status']} dof_margin={result['gate_verdict']['dof_margin']} "
        f"null_false_pass_rate={result['gate_verdict']['null_false_pass_rate']}",
        f"Stage 6  one count, one free choice: a board of {shen['fitting_board_lines']} lines fits "
        f"{shen['transmitted_count']}; the same freedom reaches {len(shen['null_counts_reached_by_some_board'])} of "
        f"{shen['null_counts_tested']} other counts; gate refuses: {shen['refusal_as_measured']}; "
        f"with clean nulls it would still refuse: {shen['refusal_if_the_nulls_had_been_clean']}",
    ]
    lines += [f"Stage 7  control {name}: {code}" for name, code in sorted(result["must_fail_controls"].items())]
    lines.append("PASS LAW2B_TRANSMITTED_NUMBER rescued=1 refused=1 controls=" + str(len(result["must_fail_controls"])))
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
