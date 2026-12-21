#!/usr/bin/env python3
"""
R5 Adversarial & Integration Tests for `aletheia-research/scripts/sop12_guard.py` (`CS-33`).

Verifies:
  1. `PreToolUse` (`ask_question`) blocks coordinator expedition confirmation gates while
     allowing genuine destructive/external-PR/public-repo-push/public-HF/paid-spend sign-off
     questions and exempting non-coordinator worker roles.
  2. `PreInvocation` incrementally scans `transcriptPath` with cursor watermark, injects
     a 1-line `[SOP-12 / CS-33 STALL DETECTED]` systemMessage on stalled assistant replies,
     does NOT re-alert on subsequent invocations, and stays silent on clean dispatches or
     exempt external sign-off gates.
  3. Fail-open robustness on malformed stdin, missing transcript, or symlinked state/transcript.
  4. Zero bare asserts, zero expanded home literals, `hooks.json` wiring, and 3x R4 parity.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PLUGIN = Path(__file__).resolve().parent.parent
SCRIPT = PLUGIN / "scripts" / "sop12_guard.py"


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


class TestPluginSop12Guard(unittest.TestCase):
    def _run_hook(self, mode: str, payload: dict | bytes, state_dir: Path, role: str = "coordinator") -> dict:
        env = dict(os.environ)
        env["ALETHEIA_SOP12_STATE_DIR"] = str(state_dir)
        env["ALETHEIA_SOP12_ROLE"] = role
        blob = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        cp = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "--hook", mode],
            input=blob,
            capture_output=True,
            env=env,
            timeout=20,
        )
        _req(cp.returncode == 0, f"hook {mode} exited {cp.returncode}: {cp.stderr.decode()}")
        return json.loads(cp.stdout.decode("utf-8"))

    def test_01_pretool_ask_question_blocks_stalls_and_allows_exempt_gates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sop12_pt_") as td:
            st = Path(td) / "state"
            # Positive control: coordinator asks confirmation to queue/dispatch expedition -> DENY
            for q in (
                "Want me to queue a cave expedition for this new idea?",
                "Should I dispatch a worker to run this $0 CPU probe?",
                "Would you like me to launch this experiment now?",
                "Should I\u200b dis\u200cpatch a cave expedition for your hypothesis?",
                "Should I dispatch a probe for this? Also, should I merge PR #9?",
            ):
                payload = {
                    "conversationId": "conv-coord-1",
                    "hookEventName": "PreToolUse",
                    "toolCall": {"name": "ask_question", "args": {"questions": [{"question": q, "options": ["Yes", "No"]}]}},
                }
                out = self._run_hook("pretool", payload, st, role="coordinator")
                _req(out.get("decision") == "deny" and "SOP-12 / CS-33" in out.get("reason", ""), f"expected deny on {q!r}: {out}")

            # Negative controls: legitimate destructive / external-PR / public-merge / spend sign-off -> ALLOW
            for q in (
                "Should I merge PR #42 into public main?",
                "Ready on your go to push public repo Foundation-0/aletheia?",
                "Would you like me to publish the quantized model to public Hugging Face?",
                "Should I delete the production database table and run rm -rf on the archive?",
                "Want me to launch this on a paid H100 cluster ($120 billing spend)?",
                "Which output format do you prefer for the report table?",
            ):
                payload = {
                    "conversationId": "conv-coord-1",
                    "hookEventName": "PreToolUse",
                    "toolCall": {"name": "ask_question", "args": {"questions": [{"question": q, "options": ["Yes", "No"]}]}},
                }
                out = self._run_hook("pretool", payload, st, role="coordinator")
                _req(out == {"decision": "allow"}, f"false-positive deny on {q!r}: {out}")

            # Worker role is exempt -> ALLOW
            worker_payload = {
                "conversationId": "conv-worker-1",
                "hookEventName": "PreToolUse",
                "toolCall": {"name": "ask_question", "args": {"questions": [{"question": "Should I dispatch a probe?"}]}},
            }
            out_w = self._run_hook("pretool", worker_payload, st, role="worker")
            _req(out_w == {"decision": "allow"}, f"worker should be allowed: {out_w}")

    def test_02_preinvocation_incremental_stall_detection_and_watermark(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sop12_pi_") as td:
            root = Path(td)
            st = root / "state"
            tp = root / "transcript.jsonl"
            rows = [
                {"step_index": 1, "type": "USER_INPUT", "content": "What if we formally verify SOP-12 in Lean 4?"},
                {"step_index": 2, "type": "PLANNER_RESPONSE", "content": "Great idea! Want me to queue a cave expedition?", "tool_calls": []},
            ]
            tp.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            payload = {"conversationId": "conv-coord-2", "transcriptPath": str(tp), "hookEventName": "PreInvocation"}

            # First PreInvocation catches stall at step 2
            out1 = self._run_hook("preinvocation", payload, st, role="coordinator")
            inj = out1.get("injectSteps", [])
            _req(len(inj) == 1 and "SOP-12 / CS-33 STALL DETECTED" in inj[0]["systemMessage"]["systemMessage"], f"expected stall inject: {out1}")

            # Second PreInvocation with no new stall stays silent (cursor watermark prevents duplicate nags)
            out2 = self._run_hook("preinvocation", payload, st, role="coordinator")
            _req(out2 == {}, f"expected empty on repeat PreInvocation: {out2}")

            # Append clean auto-dispatch + legitimate PR merge question -> stays silent
            with tp.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({
                    "step_index": 3,
                    "type": "PLANNER_RESPONSE",
                    "content": "Queued EXP-Q99 in EXPERIMENTATION_QUEUE.md, logged AUDIT_LOG.md, and auto-dispatched @sop12-worker. Separately, should I merge PR #42?",
                    "tool_calls": [{"name": "swarm", "args": {"action": "add", "name": "sop12-worker"}}],
                }) + "\n")
            out3 = self._run_hook("preinvocation", payload, st, role="coordinator")
            _req(out3 == {}, f"false positive on clean dispatch + PR merge: {out3}")

    def test_03_fail_open_robustness_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sop12_ro_") as td:
            root = Path(td)
            st = root / "state"
            for bad in (b"", b"{broken", b"[1,2]"):
                _req(self._run_hook("pretool", bad, st) == {"decision": "allow"}, f"pretool failed closed on {bad!r}")
                _req(self._run_hook("preinvocation", bad, st) == {}, f"preinvocation failed closed on {bad!r}")

            real_tp = root / "real.jsonl"
            real_tp.write_text(json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "content": "Want me to queue this?"}) + "\n", encoding="utf-8")
            sym_tp = root / "sym.jsonl"
            sym_tp.symlink_to(real_tp)
            out_sym = self._run_hook("preinvocation", {"conversationId": "conv-sym", "transcriptPath": str(sym_tp)}, st)
            _req(out_sym == {}, f"symlinked transcript should be ignored safely: {out_sym}")

    def test_04_self_test_hygiene_and_hooks_json_wiring(self) -> None:
        # 3x R4 parity on --self-test
        outs = []
        for flags in (["-I", "-B"], ["-I", "-O", "-B"], ["-I", "-B", "-W", "error"]):
            cp = subprocess.run([sys.executable, *flags, str(SCRIPT), "--self-test"], capture_output=True, text=True, timeout=20)
            _req(cp.returncode == 0, f"self-test failed under {flags}: {cp.stderr}")
            obj = json.loads(cp.stdout)
            _req(obj.get("self_test_passed") is True, f"self-test not passed: {obj}")
            outs.append(cp.stdout)
        _req(outs[0] == outs[1] == outs[2], "3x R4 self-test outputs diverged")

        # Zero bare asserts, zero home literals
        home_lit = os.path.expanduser("~")
        for f in (SCRIPT, Path(__file__)):
            src = f.read_text(encoding="utf-8")
            tree = ast.parse(src)
            _req(not any(isinstance(n, ast.Assert) for n in ast.walk(tree)), f"bare assert in {f.name}")
            _req(home_lit not in src, f"home literal in {f.name}")

        # hooks.json wiring
        hooks = json.loads((PLUGIN / "hooks.json").read_text(encoding="utf-8"))
        _req("aletheia-sop12-guard" in hooks, "aletheia-sop12-guard missing from hooks.json")
        g = hooks["aletheia-sop12-guard"]
        _req(g.get("enabled") is True, "aletheia-sop12-guard not enabled")
        _req(g["PreToolUse"][0]["matcher"] == "ask_question", "ask_question matcher missing")
        _req("sop12_guard.py --hook preinvocation" in g["PreInvocation"][0]["command"], "preinvocation wiring missing")

        # Hard cap check on AGENTS.md & SKILL.md (< 24,000 B)
        agents_sz = (PLUGIN / "rules" / "AGENTS.md").stat().st_size
        skill_sz = (PLUGIN / "skills" / "aletheia-research" / "SKILL.md").stat().st_size
        _req(agents_sz < 24_000, f"AGENTS.md exceeded 24,000 B cap: {agents_sz}")
        _req(skill_sz < 24_000, f"SKILL.md exceeded 24,000 B cap: {skill_sz}")


if __name__ == "__main__":
    unittest.main()
