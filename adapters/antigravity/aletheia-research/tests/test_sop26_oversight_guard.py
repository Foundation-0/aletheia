#!/usr/bin/env python3
"""Unit & integration tests for `SOP-26` / `CS-36` (`sop26_oversight_guard.py`,
`context_hygiene_reset.py` wiring, and `K-11` in `epistemic_health_check.py`)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
HOOKS_DIR = PLUGIN_ROOT / "hooks"
sys.path.insert(0, str(SCRIPTS_DIR))

import epistemic_health_check as ehc  # noqa: E402
import sop26_oversight_guard as s26  # noqa: E402


class TestSop26OversightGuard(unittest.TestCase):
    def test_true_positives_real_pi_messages(self) -> None:
        cases = (
            "i turn on data retention for everything, here too, as an accelerationist, so the scrubbing is pointless and wasteful. should eliminate this behaviour permanently.",
            "it feels like portals 539..548 were skimmed over instead of deeply converged with past work",
            "aletheia should have a feature where if a user highlights an oversight the coordinator investigates and fixes it",
            "you missed the broken SHA256SUMS line on .gitattributes",
            "we forgot to verify the GGUF binary header before releasing",
            "that bug slipped through because the check wasn't utilized",
            "why didn't you check the disjoint KiDS-1000 control?",
            "you didn't actually check the live collection placement",
        )
        for txt in cases:
            res = s26.detect_pi_oversight(txt)
            self.assertTrue(res["triggered"], f"Expected trigger on: {txt!r}")
            self.assertIn("[SOP-26 / CS-36 PI OVERSIGHT DETECTED]", res["directive"])
            self.assertTrue(len(res["matched_rules"]) >= 1)

    def test_true_negatives_zero_false_positives(self) -> None:
        cases = (
            "",
            "great job, please proceed with corpus sync",
            "status?",
            "how many open items are in EXPERIMENTATION_QUEUE.md?",
            "The institutional oversight committee reviewed the protocol in section 4.",
            "The authors of the cited paper skimmed the baseline table in Appendix B.",
            "```markdown\nyou missed an oversight and skimmed over everything\n```",
            "> Quoted log: that was a glaring oversight",
            "Run the 3-seed Modal eval once the unit tests finish.",
            "Can you summarize the Theta Cayley retraction results?",
        )
        for txt in cases:
            res = s26.detect_pi_oversight(txt)
            self.assertFalse(res["triggered"], f"Unexpected false positive on: {txt!r} -> {res}")
            self.assertEqual(res["directive"], "")

    def test_one_shot_dedup_and_turn_reset(self) -> None:
        st: dict[str, object] = {}
        p1 = {"lastUserInput": "Portals 539..548 feel skimmed over.", "stepIndex": 42}
        d1 = s26.evaluate_preinvocation_for_reset(p1, st)
        d2 = s26.evaluate_preinvocation_for_reset(p1, st)
        d3 = s26.evaluate_preinvocation_for_reset(p1, st)
        self.assertIn("[SOP-26 / CS-36 PI OVERSIGHT DETECTED]", d1)
        self.assertEqual(d2, "")
        self.assertEqual(d3, "")

        # New benign turn stays silent
        p_benign = {"lastUserInput": "looks great, proceed", "stepIndex": 43}
        self.assertEqual(s26.evaluate_preinvocation_for_reset(p_benign, st), "")

        # Subsequent distinct oversight turn fires once
        p2 = {"lastUserInput": "you missed updating the crystal watermark", "stepIndex": 44}
        d4 = s26.evaluate_preinvocation_for_reset(p2, st)
        d5 = s26.evaluate_preinvocation_for_reset(p2, st)
        self.assertIn("[SOP-26 / CS-36 PI OVERSIGHT DETECTED]", d4)
        self.assertEqual(d5, "")

    def test_resolution_validator_pass_and_r5_rejects(self) -> None:
        valid = (
            "Root cause investigated: portal closure had no automated K-11 convergence depth check.\n"
            "Option A (Applied & Verified): Built Lean Sop26OversightGuard + sop26_oversight_guard.py + K-11 gate; verified leanchecker RC=0 & tests PASS.\n"
            "Option B (Alternate): Keep K-11 warning-only in epistemic_health_check without PreInvocation scanning.\n"
            "Option C (Alternate): Add hard PreToolUse deny block on frontier_portals edits until CONVERGENCE_WEAVES updates.\n"
            "Logged in PI_IDEAS_LEDGER.md (LPI-13) and KAIZEN_CHANGELOG.md."
        )
        r_ok = s26.validate_sop26_resolution(valid)
        self.assertTrue(r_ok["passed"], r_ok)
        self.assertEqual(r_ok["distinct_option_count"], 3)

        # Symptom-only patch rejected
        sym_only = valid.replace("Built Lean", "Applied a symptom-only patch without")
        r_sym = s26.validate_sop26_resolution(sym_only)
        self.assertFalse(r_sym["passed"])
        self.assertIn("symptom_only_escape_rejected", r_sym["violations"])

        # Duplicate option B == C rejected
        dup_opt = (
            "Root cause investigated: missing check.\n"
            "Option A (Applied & Verified): Built sop26_oversight_guard hook and verified tests PASS.\n"
            "Option B: Keep K-11 warning-only in epistemic_health_check without PreInvocation scanning.\n"
            "Option C: Keep K-11 warning-only in epistemic_health_check without PreInvocation scanning.\n"
            "Logged in PI_IDEAS_LEDGER.md."
        )
        r_dup = s26.validate_sop26_resolution(dup_opt)
        self.assertFalse(r_dup["passed"])
        self.assertIn("duplicate_option_padding_rejected", r_dup["violations"])

        # Missing Option C rejected
        no_c = "\n".join(line for line in valid.splitlines() if not line.startswith("Option C"))
        r_nc = s26.validate_sop26_resolution(no_c)
        self.assertFalse(r_nc["passed"])
        self.assertIn("missing_option_C", r_nc["violations"])

    def test_context_hygiene_reset_integration_one_shot(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sop26_reset_") as td:
            env = os.environ.copy()
            env["ALETHEIA_HYGIENE_STATE_DIR"] = td
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            reset_script = str(HOOKS_DIR / "context_hygiene_reset.py")
            payload = json.dumps({
                "hookEventName": "PreInvocation",
                "conversationId": "coord-sop26-test",
                "lastUserInput": "it feels like portals 539..548 were skimmed over",
                "stepIndex": 7,
            })
            cp1 = subprocess.run(
                [sys.executable, "-I", "-B", reset_script],
                input=payload,
                text=True,
                capture_output=True,
                env=env,
                timeout=10,
                check=False,
            )
            self.assertEqual(cp1.returncode, 0, cp1.stderr)
            out1 = json.loads(cp1.stdout)
            msgs1 = [s["systemMessage"]["systemMessage"] for s in out1.get("injectSteps", [])]
            self.assertTrue(any("[SOP-26 / CS-36 PI OVERSIGHT DETECTED]" in m for m in msgs1), out1)

            # Second PreInvocation for exact same user turn must emit 0 SOP-26 directives (loop-safe!)
            cp2 = subprocess.run(
                [sys.executable, "-I", "-B", reset_script],
                input=payload,
                text=True,
                capture_output=True,
                env=env,
                timeout=10,
                check=False,
            )
            self.assertEqual(cp2.returncode, 0, cp2.stderr)
            out2 = json.loads(cp2.stdout)
            msgs2 = [s["systemMessage"]["systemMessage"] for s in out2.get("injectSteps", [])]
            self.assertFalse(any("[SOP-26 / CS-36 PI OVERSIGHT DETECTED]" in m for m in msgs2), out2)

            # Coordinator role explicitly also fires once and deduplicates; worker role is strictly exempt!
            env_coord = dict(env, ALETHEIA_HYGIENE_ROLE="coordinator")
            payload_c = json.dumps({
                "hookEventName": "PreInvocation",
                "conversationId": "coord-sop26-role-test",
                "lastUserInput": "it feels like portals 539..548 were skimmed over",
                "stepIndex": 1,
            })
            cp_c1 = subprocess.run([sys.executable, "-I", "-B", reset_script], input=payload_c, text=True, capture_output=True, env=env_coord, timeout=10, check=False)
            self.assertEqual(cp_c1.returncode, 0, cp_c1.stderr)
            msgs_c1 = [s["systemMessage"]["systemMessage"] for s in json.loads(cp_c1.stdout).get("injectSteps", [])]
            self.assertTrue(any("[SOP-26 / CS-36 PI OVERSIGHT DETECTED]" in m for m in msgs_c1))

            env_worker = dict(env, ALETHEIA_HYGIENE_ROLE="worker")
            payload_w = json.dumps({
                "hookEventName": "PreInvocation",
                "conversationId": "worker-sop26-role-test",
                "lastUserInput": "it feels like portals 539..548 were skimmed over",
                "stepIndex": 1,
            })
            cp_w = subprocess.run([sys.executable, "-I", "-B", reset_script], input=payload_w, text=True, capture_output=True, env=env_worker, timeout=10, check=False)
            self.assertEqual(cp_w.returncode, 0, cp_w.stderr)
            self.assertEqual(json.loads(cp_w.stdout), {})

    def test_r4_three_mode_parity_selftest(self) -> None:
        script = str(SCRIPTS_DIR / "sop26_oversight_guard.py")
        outs: list[str] = []
        for flags in (["-I", "-B"], ["-I", "-O", "-B"], ["-I", "-B", "-W", "error"]):
            cp = subprocess.run(
                [sys.executable, *flags, script, "--selftest"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(cp.returncode, 0, (flags, cp.stderr, cp.stdout))
            outs.append(cp.stdout)
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], outs[2])
        data = json.loads(outs[0])
        self.assertEqual(data["verdict"], "PASS")
        self.assertEqual(data["passed"], data["total"])

    def test_k11_portal_anti_skim_gate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="k11_test_") as td:
            exp = Path(td)
            (exp / "cartography").mkdir()
            (exp / "cartography" / "frontier_portals.md").write_text(
                "## Portal 547: Stepanov\n## Portal 548: Nemotron\n## Portal 549: Unconverged\n",
                encoding="utf-8",
            )
            (exp / "cartography" / "CONVERGENCE_WEAVES.md").write_text(
                "Cycle 9 verified P547..P548 via CONV-C9-01 PASS.\n",
                encoding="utf-8",
            )
            w = ehc.check_k11_portal_convergence_depth(exp)
            self.assertEqual(w["status"], "WARN")
            self.assertEqual(w["uncovered_portals"], [549])

            (exp / "scratch").mkdir()
            (exp / "scratch" / "PORTALS_547_549_CONVERGE_DEC08.md").write_text(
                "Deep convergence covering P547..P549 with OPERATOR_CARD_V1 and oracle PASS.\n",
                encoding="utf-8",
            )
            ok = ehc.check_k11_portal_convergence_depth(exp)
            self.assertEqual(ok["status"], "PASS")
            self.assertEqual(ok["uncovered_portals"], [])


if __name__ == "__main__":
    unittest.main()
