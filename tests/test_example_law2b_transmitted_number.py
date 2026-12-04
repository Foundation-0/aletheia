"""
Known answers and must-fail controls for `examples/law2b_transmitted_number/run_demo.py`.

The demo computes every count of a Law 2b record from transmitted figures and feeds the
record to `aletheia.gates_v2.certify_transformational_steelman`. These tests pin the
measured counts, the gate's verdict and refusal codes, and check that broken inputs fail.

Zero external dependencies. Zero bare assert statements (R4 parity across
`-I -B`, `-I -O -B`, and `-I -B -W error`).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia.gates_v2 import STEELMAN_KEYS, certify_transformational_steelman

DEMO = ROOT / "examples" / "law2b_transmitted_number" / "run_demo.py"
_spec = importlib.util.spec_from_file_location("law2b_transmitted_number_demo", DEMO)
demo = importlib.util.module_from_spec(_spec)
sys.modules["law2b_transmitted_number_demo"] = demo
_spec.loader.exec_module(demo)

R4_MODES = (["-I", "-B"], ["-I", "-O", "-B"], ["-I", "-B", "-W", "error"])


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _has_float(obj: object) -> bool:
    if isinstance(obj, float):
        return True
    if isinstance(obj, dict):
        return any(_has_float(k) or _has_float(v) for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return any(_has_float(v) for v in obj)
    return False


class _Patched:
    """Temporarily replace a module-level constant of the demo."""

    def __init__(self, name: str, value: object) -> None:
        self.name, self.value = name, value

    def __enter__(self) -> None:
        self.old = getattr(demo, self.name)
        setattr(demo, self.name, self.value)

    def __exit__(self, *exc: object) -> None:
        setattr(demo, self.name, self.old)


class TestKnownAnswers(unittest.TestCase):
    def test_true_squared_sides(self) -> None:
        true = demo.true_squared_sides()
        # (2 - sqrt 3) * 10^12 = 267949192431.12...
        _req(true[12] == (267949192431, 267949192431), f"true 12-gon squared side: {true[12]}")
        _req(sorted(true) == [12, 24, 48, 96], "four doublings")
        _req(all(0 <= near - floor <= 1 for floor, near in true.values()), "rounded value is the floor or one more")

    def test_first_replay_step_by_hand(self) -> None:
        # Long leg sqrt(750000000000) = 866025.40..., kept as 866025.4; short leg 133974.6;
        # its square 17949193445.16, cut off; plus the quarter square 250000000000.
        _req(demo.replay(1, "floor")["side_12"] == 250000000000 + 17949193445, "first step, one decimal place, cut off")
        _req(demo.replay(1, "floor")["quarter_24"] == 267949193445 // 4, "quarter of the first squared side")
        _req(demo.round_sqrt(15, "floor") == 3 and demo.round_sqrt(15, "nearest") == 4, "sqrt 15 = 3.87...")
        _req(demo.round_sqrt(12, "nearest") == 3 and demo.round_sqrt(13, "nearest") == 4, "3.5 squared is 12.25")

    def test_myriads_needed(self) -> None:
        _req(len(str(3 ** 361)) == 173, "3^361 has 173 digits")
        _req(demo.myriads_needed(19) == 43 and demo.myriads_needed(21) == 52, "19 lines need 43, 21 lines need 52")

    def test_search_on_the_transmitted_table(self) -> None:
        found = demo.search(demo.transmitted_table())
        _req(found["calibrated"] == [(1, "floor"), (1, "nearest"), (2, "floor"), (2, "nearest")],
             f"conventions fitting the first figure: {found['calibrated']}")
        _req(found["passing"] == [(1, "floor")], f"passing conventions: {found['passing']}")
        _req(found["best_wrong_held_out_matches"] == 0, "no other convention matches a held-out figure")

    def test_search_recovers_a_planted_convention(self) -> None:
        for conv in ((2, "nearest"), (4, "floor"), (0, "nearest")):
            planted = demo.replay(*conv)
            _req(conv in demo.search(planted)["passing"], f"planted convention {conv} is recovered")

    def test_null_panel(self) -> None:
        table = demo.transmitted_table()
        nulls = demo.null_tables(table, demo.true_squared_sides())
        _req(len(nulls) == 12, f"null tables: {len(nulls)}")
        _req(len({label for label, _ in nulls}) == 12, "null labels are distinct")
        _req(all(null != table for _, null in nulls), "no null table is the transmitted one")
        _req(all(null["side_12"] == table["side_12"] for _, null in nulls), "the calibration figure is left alone")
        _req(all(demo.search(null)["passing"] == [] for _, null in nulls), "no null table is fitted")


class TestRecordAndGate(unittest.TestCase):
    def test_run_summary(self) -> None:
        result = demo.run()
        liu = result["liu_hui_working_figures"]
        _req(liu["literal_failed"] is True and liu["literal_first_figure"] == 267949192431, "stage 1")
        _req(liu["conventions_declared"] == 12 and liu["held_out_figures"] == 5, "stage 2 and 3 sizes")
        _req(liu["passing_held_out"] == [[1, "floor"]] and len(liu["calibrated_on_first_figure"]) == 4, "stage 3")
        _req(liu["null_tables"] == 12 and liu["null_false_passes"] == [], "stage 4")
        record = liu["record"]
        _req(frozenset(record) == STEELMAN_KEYS, "the record has exactly the gate's keys")
        _req((record["transform_dof"], record["held_out_constraints"]) == (2, 3), "two free choices, three constraints")
        _req((record["target_pass_count"], record["target_total_count"]) == (5, 5), "five held-out figures reproduced")
        _req((record["null_false_passes"], record["null_total"]) == (0, 12), "measured null counts")
        verdict = result["gate_verdict"]
        _req(verdict == certify_transformational_steelman(record), "the verdict shown is the gate's")
        _req(verdict["status"] == "CERTIFIED_TRANSFORMED_EXACT" and verdict["dof_margin"] == 1, f"verdict: {verdict}")
        _req(not _has_float(result), "no float anywhere in the result")

    def test_one_number_one_knob_is_refused(self) -> None:
        shen = demo.shen_kuo_case()
        _req(shen["literal_count"] == 43 and shen["transmitted_count"] == 52 and shen["fitting_board_lines"] == 21, "the fit")
        _req(shen["null_counts_tested"] == 50, "fifty nearest other counts")
        _req(shen["null_counts_reached_by_some_board"] == [30, 34, 38, 43, 47, 57, 63, 68, 74], "counts a free board reaches")
        _req(shen["refusal_as_measured"] == "G1_NULL_FALSE_PASS_EXCEEDED", shen["refusal_as_measured"])
        _req(shen["refusal_if_the_nulls_had_been_clean"] == "G2_DOF_EXCEEDS_CONSTRAINTS", "G2 refuses on its own")

    def test_must_fail_controls(self) -> None:
        result = demo.run()
        _req(result["must_fail_controls"] == {
            "as_many_free_choices_as_held_out_figures": "G2_DOF_EXCEEDS_CONSTRAINTS",
            "closing_as_an_error_without_a_search": "G4_RAW_FALSIFIED_FORBIDDEN",
            "convention_chosen_per_figure": "G2_NOT_FIXED_GLOBALLY",
            "literal_reading_did_not_fail": "G0_LITERAL_CLAIM_NOT_FAILED",
            "null_panel_too_small_to_resolve_the_ceiling": "G1_INSUFFICIENT_NULL_RESOLUTION",
            "one_held_out_figure_altered": "G1_TRANSFORMED_TARGET_FAILED",
            "transformed_claim_presented_as_the_literal_one": "G3_SILENT_GOALPOST_MOVING",
        }, f"controls: {result['must_fail_controls']}")

    def test_refusal_helper_fails_on_an_admitted_record(self) -> None:
        record = demo.run()["liu_hui_working_figures"]["record"]
        with self.assertRaises(demo.DemoError):
            demo.refusal(record)


class TestBrokenInputsFail(unittest.TestCase):
    def _run_must_fail(self, name: str, value: object, why: str) -> None:
        with _Patched(name, value):
            with self.assertRaises(demo.DemoError, msg=why):
                demo.run()

    def test_altered_held_out_figure(self) -> None:
        for n, figure in demo.LIU_HUI_SQUARED_SIDES.items():
            if n == 12:
                continue
            self._run_must_fail("LIU_HUI_SQUARED_SIDES", {**demo.LIU_HUI_SQUARED_SIDES, n: figure + 1},
                                f"squared side of the {n}-gon off by one")

    def test_quarter_rounded_instead_of_cut_off(self) -> None:
        self._run_must_fail("LIU_HUI_QUARTER_SQUARES", {**demo.LIU_HUI_QUARTER_SQUARES, 48: 17037087367},
                            "68148349466 / 4 = 17037087366.5 rounded up")

    def test_literal_value_as_transmitted(self) -> None:
        self._run_must_fail("LIU_HUI_SQUARED_SIDES", {**demo.LIU_HUI_SQUARED_SIDES, 12: 267949192431},
                            "with the true value in the text there is nothing to explain")

    def test_count_that_fits(self) -> None:
        self._run_must_fail("SHEN_KUO_NOTE_COUNT", 43, "43 is the literal count")

    def test_count_no_board_reaches(self) -> None:
        self._run_must_fail("SHEN_KUO_NOTE_COUNT", 50, "no board size gives 50")

    def test_precision_too_low_is_refused_not_guessed(self) -> None:
        with _Patched("PRECISION", 10 ** 6):
            with self.assertRaises(demo.DemoError):
                demo.true_squared_sides()


class TestCommandLine(unittest.TestCase):
    def _run(self, mode: list[str], *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *mode, str(DEMO), *args], capture_output=True, text=True,
                              timeout=120, check=False)

    def test_identical_output_in_all_modes(self) -> None:
        outputs = []
        for mode in R4_MODES:
            proc = self._run(mode)
            _req(proc.returncode == 0 and proc.stderr == "", f"{mode}: rc={proc.returncode} stderr={proc.stderr!r}")
            outputs.append(proc.stdout)
        _req(len(set(outputs)) == 1, "output differs between interpreter modes")
        last = outputs[0].strip().splitlines()[-1]
        _req(last == "PASS LAW2B_TRANSMITTED_NUMBER rescued=1 refused=1 controls=7", last)

    def test_json_output(self) -> None:
        outputs = []
        for mode in R4_MODES:
            proc = self._run(mode, "--json")
            _req(proc.returncode == 0, f"{mode}: rc={proc.returncode}")
            outputs.append(proc.stdout)
        _req(len(set(outputs)) == 1, "JSON output differs between interpreter modes")
        data = json.loads(outputs[0])
        _req(data["gate_verdict"]["status"] == "CERTIFIED_TRANSFORMED_EXACT", "status in JSON")
        _req(not _has_float(data) and outputs[0].isascii(), "JSON is float-free ASCII")

    def test_unknown_flag(self) -> None:
        proc = self._run(["-I", "-B"], "--nope")
        _req(proc.returncode == 2 and proc.stdout == "", f"rc={proc.returncode}")


if __name__ == "__main__":
    unittest.main()
