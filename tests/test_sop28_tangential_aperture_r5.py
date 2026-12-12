#!/usr/bin/env python3
"""
R1-R5 unit test suite for `aletheia.tangential_aperture` (`SOP-28` / `K-12`).

Zero external dependencies (Python 3 stdlib only). Zero bare asserts.
Bit-identical across all three isolated R4 modes:
  python3 -I -B tests/test_sop28_tangential_aperture_r5.py
  python3 -I -O -B tests/test_sop28_tangential_aperture_r5.py
  python3 -I -B -W error tests/test_sop28_tangential_aperture_r5.py
"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import tangential_aperture as ta  # noqa: E402


def _valid_strike(target: str = "Physics/Materials/Metrology") -> dict[str, object]:
    return {
        "bare_operator": {
            "id": "riesz_split_gauge",
            "label_stripped": True,
            "has_exact_invariant": True,
        },
        "source_domain": "Pure Math/Geometry/Lean",
        "target_domain": target,
        "kill_gate": {
            "id": "exact_q_sos_or_obstruction",
            "falsifiable": True,
            "has_exact_q_or_matched_null": True,
        },
    }


class TestTangentialApertureK12(unittest.TestCase):
    def test_balanced_portfolios_pass_across_three_to_six_pillars(self) -> None:
        for d in range(3, 7):
            counts = {f"Pillar-{i}": 2 for i in range(d)}
            res = ta.evaluate_concentration(counts)
            self.assertEqual(res["status"], "PASS")
            self.assertFalse(res["needs_tangential_aperture"])
            self.assertIsNone(res["alert_code"])
            self.assertEqual(res["norm_herfindahl_q"], "0/1")
            self.assertGreaterEqual(res["orthogonal_count"], 2)

    def test_monopoly_triggers_all_concentration_gates(self) -> None:
        res = ta.evaluate_concentration(
            {
                "ML/Quant/Kernels": 10,
                "Pure Math/Geometry/Lean": 0,
                "Physics/Materials/Metrology": 0,
                "Biology/Connectomics/History": 0,
                "Commercial/Systems/Tooling": 0,
            }
        )
        self.assertEqual(res["status"], "WARN")
        self.assertTrue(res["needs_tangential_aperture"])
        self.assertEqual(res["alert_code"], "TUNNEL_VISION_ALERT")
        self.assertEqual(res["top2_share_q"], "1/1")
        self.assertEqual(res["herfindahl_q"], "1/1")
        self.assertEqual(res["norm_herfindahl_q"], "1/1")
        self.assertTrue(res["triggers"]["top2_exceeds_3_4"])
        self.assertTrue(res["triggers"]["norm_herfindahl_exceeds_1_2"])
        self.assertTrue(res["triggers"]["raw_herfindahl_exceeds_1_2"])
        self.assertTrue(res["triggers"]["zero_orthogonal_strikes"])

    def test_duopoly_and_exact_three_quarter_boundary(self) -> None:
        # Exactly 3/4 top-2 share with H = (9+9+4+4)/64 = 26/64 = 13/32 <= 1/2 -> PASS
        at_boundary = ta.evaluate_concentration(
            {"A": 3, "B": 3, "C": 1, "D": 1}
        )
        self.assertEqual(at_boundary["top2_share_q"], "3/4")
        self.assertEqual(at_boundary["status"], "PASS")
        self.assertFalse(at_boundary["triggers"]["top2_exceeds_3_4"])

        # 7/9 > 3/4 -> WARN
        above_boundary = ta.evaluate_concentration(
            {"A": 4, "B": 3, "C": 1, "D": 1}
        )
        self.assertEqual(above_boundary["top2_share_q"], "7/9")
        self.assertEqual(above_boundary["status"], "WARN")
        self.assertTrue(above_boundary["triggers"]["top2_exceeds_3_4"])

        # Two-domain duopoly across 5 pillars -> WARN
        duopoly = ta.evaluate_concentration(
            {"A": 5, "B": 5, "C": 0, "D": 0, "E": 0}
        )
        self.assertEqual(duopoly["status"], "WARN")
        self.assertTrue(duopoly["triggers"]["top2_exceeds_3_4"])
        self.assertTrue(duopoly["triggers"]["zero_orthogonal_strikes"])

    def test_empty_portfolio_triggers_warn(self) -> None:
        res = ta.evaluate_concentration({"A": 0, "B": 0, "C": 0})
        self.assertEqual(res["status"], "WARN")
        self.assertEqual(res["total_items"], 0)
        self.assertEqual(res["alert_code"], "TUNNEL_VISION_ALERT")

    def test_concentration_refusal_controls(self) -> None:
        with self.assertRaises(ta.TangentialApertureError) as ctx1:
            ta.evaluate_concentration({"A": 1, "B": 1})
        self.assertEqual(ctx1.exception.code, "INSUFFICIENT_PILLARS")

        with self.assertRaises(ta.TangentialApertureError) as ctx2:
            ta.evaluate_concentration({"A": -1, "B": 1, "C": 1})
        self.assertEqual(ctx2.exception.code, "INVALID_COUNT")

        with self.assertRaises(ta.TangentialApertureError) as ctx3:
            ta.evaluate_concentration({"A": True, "B": 1, "C": 1})  # type: ignore[dict-item]
        self.assertEqual(ctx3.exception.code, "INVALID_COUNT")

        with self.assertRaises(ta.TangentialApertureError) as ctx4:
            ta.evaluate_concentration({"": 1, "B": 1, "C": 1})
        self.assertEqual(ctx4.exception.code, "INVALID_STRING")

        with self.assertRaises(ta.TangentialApertureError) as ctx5:
            ta.evaluate_concentration({"A": 1, " A ": 1, "C": 1})
        self.assertEqual(ctx5.exception.code, "DUPLICATE_PILLAR")


class TestThreeStepLaw5Gate(unittest.TestCase):
    def test_valid_orthogonal_strike_accepted(self) -> None:
        cluster = ("ML/Quant/Kernels", "Pure Math/Geometry/Lean")
        res = ta.validate_tangential_strike(_valid_strike(), cluster)
        self.assertTrue(res["accepted"])
        self.assertEqual(res["rejection_reasons"], [])

    def test_rejects_every_single_missing_gate_and_smuggling(self) -> None:
        cluster = ("ML/Quant/Kernels", "Pure Math/Geometry/Lean")

        # 1. Vocabulary smuggling (label_stripped=False)
        s1 = _valid_strike()
        s1["bare_operator"] = {"id": "v", "label_stripped": False, "has_exact_invariant": True}
        r1 = ta.validate_tangential_strike(s1, cluster)
        self.assertFalse(r1["accepted"])
        self.assertIn("LAW5_VOCABULARY_SMUGGLING_UNSTRIPPED", r1["rejection_reasons"])

        # 2. Missing bare invariant
        s2 = _valid_strike()
        s2["bare_operator"] = {"id": "v", "label_stripped": True, "has_exact_invariant": False}
        r2 = ta.validate_tangential_strike(s2, cluster)
        self.assertFalse(r2["accepted"])
        self.assertIn("LAW5_MISSING_BARE_INVARIANT", r2["rejection_reasons"])

        # 3. Target inside active top-2 cluster (top1 and top2)
        r3a = ta.validate_tangential_strike(_valid_strike("ML/Quant/Kernels"), cluster)
        r3b = ta.validate_tangential_strike(_valid_strike("Pure Math/Geometry/Lean"), cluster)
        self.assertFalse(r3a["accepted"])
        self.assertFalse(r3b["accepted"])
        self.assertIn("TARGET_IN_ACTIVE_TOP_TWO_CLUSTER", r3a["rejection_reasons"])
        self.assertIn("TARGET_IN_ACTIVE_TOP_TWO_CLUSTER", r3b["rejection_reasons"])

        # 4. Unfalsifiable kill gate
        s4 = _valid_strike()
        s4["kill_gate"] = {"id": "k", "falsifiable": False, "has_exact_q_or_matched_null": True}
        r4 = ta.validate_tangential_strike(s4, cluster)
        self.assertFalse(r4["accepted"])
        self.assertIn("KILL_GATE_NOT_FALSIFIABLE", r4["rejection_reasons"])

        # 5. Missing exact-Q or matched null
        s5 = _valid_strike()
        s5["kill_gate"] = {"id": "k", "falsifiable": True, "has_exact_q_or_matched_null": False}
        r5 = ta.validate_tangential_strike(s5, cluster)
        self.assertFalse(r5["accepted"])
        self.assertIn("KILL_GATE_MISSING_EXACT_Q_OR_NULL", r5["rejection_reasons"])

    def test_strike_validation_refusal_controls(self) -> None:
        cluster = ("ML/Quant/Kernels", "Pure Math/Geometry/Lean")
        with self.assertRaises(ta.TangentialApertureError) as c1:
            ta.validate_tangential_strike("not_a_map", cluster)  # type: ignore[arg-type]
        self.assertEqual(c1.exception.code, "INVALID_STRIKE")

        with self.assertRaises(ta.TangentialApertureError) as c2:
            ta.validate_tangential_strike(_valid_strike(), ("A",))
        self.assertEqual(c2.exception.code, "INVALID_CLUSTER")

        with self.assertRaises(ta.TangentialApertureError) as c3:
            ta.validate_tangential_strike(_valid_strike(), ("A", "A"))
        self.assertEqual(c3.exception.code, "DUPLICATE_CLUSTER")

        bad_bare = _valid_strike()
        bad_bare["bare_operator"] = None
        with self.assertRaises(ta.TangentialApertureError) as c4:
            ta.validate_tangential_strike(bad_bare, cluster)
        self.assertEqual(c4.exception.code, "MISSING_BARE_OPERATOR")

        bad_kg = _valid_strike()
        bad_kg["kill_gate"] = None
        with self.assertRaises(ta.TangentialApertureError) as c5:
            ta.validate_tangential_strike(bad_kg, cluster)
        self.assertEqual(c5.exception.code, "MISSING_KILL_GATE")

        bad_bool = _valid_strike()
        bad_bool["bare_operator"] = {"id": "x", "label_stripped": "yes", "has_exact_invariant": True}
        with self.assertRaises(ta.TangentialApertureError) as c6:
            ta.validate_tangential_strike(bad_bool, cluster)
        self.assertEqual(c6.exception.code, "INVALID_BOOL")


class TestWaveScheduleAndQueueAudit(unittest.TestCase):
    def test_valid_five_slot_wave_passes_with_positive_orthogonal_diversity(self) -> None:
        cluster = ("ML/Quant/Kernels", "Pure Math/Geometry/Lean")
        steps = [
            {"k12_alert": False, "kind": "core"},
            {"k12_alert": False, "kind": "core"},
            {"k12_alert": True, "kind": "orthogonal", "strike": _valid_strike("Physics/Materials/Metrology")},
            {"k12_alert": False, "kind": "core"},
            {"k12_alert": False, "kind": "orthogonal", "strike": _valid_strike("Biology/Connectomics/History")},
        ]
        res = ta.verify_wave_schedule(steps, cluster, initial_streak=0)
        self.assertTrue(res["valid"])
        self.assertEqual(res["core_count"], 3)
        self.assertEqual(res["orthogonal_count"], 2)
        self.assertEqual(res["max_streak"], 2)
        self.assertEqual(res["final_streak"], 0)
        self.assertEqual(res["orthogonal_diversity_q"], "12/25")

    def test_five_consecutive_core_slots_violates_bounded_streak(self) -> None:
        cluster = ("ML/Quant/Kernels", "Pure Math/Geometry/Lean")
        four_core = [{"k12_alert": False, "kind": "core"} for _ in range(4)]
        res4 = ta.verify_wave_schedule(four_core, cluster, initial_streak=0)
        self.assertTrue(res4["valid"])
        self.assertEqual(res4["max_streak"], 4)
        self.assertEqual(res4["final_streak"], 4)

        at_cap_escape = ta.verify_wave_schedule(
            [{"k12_alert": False, "kind": "orthogonal", "strike": _valid_strike("Physics/Materials/Metrology")}],
            cluster,
            initial_streak=4,
        )
        self.assertTrue(at_cap_escape["valid"])
        self.assertEqual(at_cap_escape["final_streak"], 0)

        steps = [{"k12_alert": False, "kind": "core"} for _ in range(5)]
        res = ta.verify_wave_schedule(steps, cluster, initial_streak=0)
        self.assertFalse(res["valid"])
        self.assertEqual(res["max_streak"], 5)
        self.assertTrue(any("streak 5 > 4" in v for v in res["violations"]))

    def test_k12_alert_with_core_or_smuggled_strike_fails(self) -> None:
        cluster = ("ML/Quant/Kernels", "Pure Math/Geometry/Lean")
        r_core = ta.verify_wave_schedule([{"k12_alert": True, "kind": "core"}], cluster)
        self.assertFalse(r_core["valid"])
        self.assertTrue(any("K-12 alert active" in v for v in r_core["violations"]))

        smuggled = _valid_strike("Physics/Materials/Metrology")
        smuggled["bare_operator"] = {"id": "s", "label_stripped": False, "has_exact_invariant": False}
        r_smug = ta.verify_wave_schedule(
            [{"k12_alert": True, "kind": "orthogonal", "strike": smuggled}],
            cluster,
        )
        self.assertFalse(r_smug["valid"])
        self.assertEqual(r_smug["orthogonal_count"], 0)

        r_smug_quiet = ta.verify_wave_schedule(
            [{"k12_alert": False, "kind": "orthogonal", "strike": smuggled}],
            cluster,
        )
        self.assertFalse(r_smug_quiet["valid"])
        self.assertTrue(any("rejected tangential strike" in v for v in r_smug_quiet["violations"]))

    def test_schedule_refusal_controls(self) -> None:
        cluster = ("A", "B")
        with self.assertRaises(ta.TangentialApertureError) as c1:
            ta.verify_wave_schedule([], cluster, initial_streak=5)
        self.assertEqual(c1.exception.code, "STREAK_EXCEEDS_BOUND")

        with self.assertRaises(ta.TangentialApertureError) as c2:
            ta.verify_wave_schedule("bad", cluster)  # type: ignore[arg-type]
        self.assertEqual(c2.exception.code, "INVALID_SCHEDULE")

        with self.assertRaises(ta.TangentialApertureError) as c3:
            ta.verify_wave_schedule(["bad"], cluster)  # type: ignore[list-item]
        self.assertEqual(c3.exception.code, "INVALID_STEP")

        with self.assertRaises(ta.TangentialApertureError) as c4:
            ta.verify_wave_schedule([{"k12_alert": False, "kind": "unknown"}], cluster)
        self.assertEqual(c4.exception.code, "INVALID_STEP_KIND")

    def test_audit_queue_aperture_markdown_and_file(self) -> None:
        tunnel_md = (
            "| 1 | `ITEM-1` | 2026-12-12 | 10/1 | SiliQuant SmolLM2 GGUF quant | W1 | `QUEUED` |\n"
            "| 2 | `ITEM-2` | 2026-12-12 | 10/1 | WGMMA CUDA kernel LoRA | W2 | `IN_PROGRESS` |\n"
            "| 3 | `ITEM-3` | 2026-12-12 | 10/1 | Gemma neural tokenizer quant | W3 | `READY` |\n"
            "| 4 | `ITEM-4` | 2026-12-12 | 10/1 | Qwen4 quantization sweep | W4 | `QUEUED` |\n"
        )
        r_tv = ta.audit_queue_aperture(tunnel_md)
        self.assertEqual(r_tv["status"], "WARN")
        self.assertEqual(r_tv["alert_code"], "TUNNEL_VISION_ALERT")

        balanced_md = (
            "| 1 | `ITEM-1` | 2026-12-12 | 10/1 | SiliQuant SmolLM2 GGUF quant | W1 | `QUEUED` |\n"
            "| 2 | `ITEM-2` | 2026-12-12 | 10/1 | Lean Borsuk sphere proof | W2 | `QUEUED` |\n"
            "| 3 | `ITEM-3` | 2026-12-12 | 10/1 | Optical interferometry phase unwrap | W3 | `IN_PROGRESS` |\n"
            "| 4 | `ITEM-4` | 2026-12-12 | 10/1 | Drosophila connectome biology endocrine | W4 | `READY` |\n"
            "| 5 | `ITEM-5` | 2026-12-12 | 10/1 | Blueprint CAD quote commercial | W5 | `QUEUED` |\n"
        )
        with tempfile.TemporaryDirectory(prefix="sop28_q_") as td:
            qpath = Path(td) / "queue.md"
            qpath.write_text(balanced_md, encoding="utf-8")
            r_bal = ta.audit_queue_aperture(qpath)
            self.assertEqual(r_bal["status"], "PASS")
            self.assertEqual(r_bal["top2_share_q"], "2/5")
            self.assertEqual(r_bal["herfindahl_q"], "1/5")
            self.assertEqual(r_bal["norm_herfindahl_q"], "0/1")
            self.assertEqual(r_bal["orthogonal_count"], 3)

            with self.assertRaises(ta.TangentialApertureError) as cm:
                ta.audit_queue_aperture(Path(td) / "missing.md")
            self.assertEqual(cm.exception.code, "QUEUE_FILE_INVALID")

        with self.assertRaises(ta.TangentialApertureError) as ci:
            ta.audit_queue_aperture(123)  # type: ignore[arg-type]
        self.assertEqual(ci.exception.code, "INVALID_QUEUE_INPUT")


if __name__ == "__main__":
    unittest.main()
