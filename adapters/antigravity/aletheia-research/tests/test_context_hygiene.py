#!/usr/bin/env python3
"""Tests for the aletheia-hygiene bounded-behavior system (stdlib unittest only).

Run (R4 parity, from the plugin root):
    python3 -I -B -m unittest discover -s tests -p 'test_context_hygiene.py'
    python3 -I -O -B -m unittest discover -s tests -p 'test_context_hygiene.py'
    python3 -I -B -W error -m unittest discover -s tests -p 'test_context_hygiene.py'
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
HOOKS = PLUGIN / "hooks"
SCRIPTS = PLUGIN / "scripts"
sys.path.insert(0, str(HOOKS))
import hygiene_core as hc  # noqa: E402

COORD = "c0000000-0000-4000-8000-000000000001"
WORKER = "w0000000-0000-4000-8000-000000000002"
ROOT = "r0000000-0000-4000-8000-000000000003"
H3_RE = re.compile(
    r"^\[HYGIENE-H3 BLOCKED\] Coordinator (?:per-turn (?:code|symbolic/metadata) incoming context budget|single-step (?:code|symbolic/metadata) incoming burst) "
    r"(?:exhausted|would be exceeded) "
    r"\((?:(?:code_bytes|sym_bytes|turn_bytes|bytes)=\d+/(?:24576|6144)|inflight=~\d+ B)(?:, next=~\d+ B)?\)\. "
    r"(?:Synthesize from existing receipts|Fetch smaller slices).*$"
)


class Fixture:
    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="hygiene_test_")
        self.root = Path(self.tmp.name)
        self.brain = self.root / "brain"
        self.state = self.root / "state"
        self.ws = self.root / "ws"
        (self.ws / "scratch").mkdir(parents=True)
        self.sg = {}
        for conv in (COORD, WORKER, ROOT):
            sg = self.brain / conv / ".system_generated"
            (sg / "logs").mkdir(parents=True)
            (sg / "steps").mkdir()
            (sg / "logs" / "transcript.jsonl").write_text(
                json.dumps({"step_index": 1, "type": "USER_INPUT", "content": "hi"}) + "\n", encoding="utf-8")
            self.sg[conv] = sg
        swarm = self.sg[COORD] / "swarm"
        swarm.mkdir()
        (swarm / "swarm.json").write_text(json.dumps({"version": 1, "swarm_id": COORD}), encoding="utf-8")
        (swarm / "members.json").write_text(json.dumps({"title": "t", "members": {
            "coordinator": {"conversation_id": COORD, "role": "coordinator"},
            "w1": {"conversation_id": WORKER, "role": "worker"}}}), encoding="utf-8")
        (self.sg[COORD] / "subagents").mkdir()
        (self.sg[COORD] / "subagents" / f"{WORKER}.json").write_text(
            json.dumps({"conversationId": WORKER, "subagentDescriptor": {"typeName": "worker"}}), encoding="utf-8")
        w = self.ws
        (w / "scratch" / "WAVE9_BIG_REPORT.md").write_text("".join(f"report line {i:03d} " + "x" * 64 + "\n" for i in range(300)), encoding="utf-8")
        (w / "AUDIT_LOG.md").write_text("".join(f"audit row {i:04d} status=PASS\n" for i in range(1000)), encoding="utf-8")
        (w / "big.py").write_text("".join(f"x_{i:03d} = {i}  # padding padding padding\n" for i in range(500)), encoding="utf-8")
        (w / "small_code.py").write_text("".join(f"y_{i:02d} = {i}\n" for i in range(40)), encoding="utf-8")
        (w / "kernel.cu").write_text("".join(f"__device__ int f_{i:03d}(int x) {{ return x + {i}; }} // pad pad pad\n" for i in range(300)), encoding="utf-8")
        (w / "Proof.lean").write_text("".join(f"theorem t_{i:03d} : True := trivial -- padding padding\n" for i in range(300)), encoding="utf-8")
        (w / "small.txt").write_text("".join(f"s{i}\n" for i in range(60)), encoding="utf-8")
        (w / "big_summary.txt").write_text("".join(f"Summary paragraph {i:03d}: verified module behavior on clean inputs.\n" for i in range(400)), encoding="utf-8")
        (w / "AGENTS.md").write_text("".join(f"rule {i:03d} " + "r" * 300 + "\n" for i in range(60)), encoding="utf-8")
        (w / "data.json").write_text(json.dumps({f"k{i:03d}": "v" * 44 for i in range(360)}, indent=1), encoding="utf-8")
        (w / "wide_one_line.json").write_text(json.dumps({"blob": "z" * 20_000}) + "\n", encoding="utf-8")
        (w / "tiny.json").write_text(json.dumps({f"k{i}": i for i in range(30)}, indent=1), encoding="utf-8")
        (w / "run.log").write_text("".join(f"2026-12-05T12:00:{i%60:02d}Z INFO step={i} status=ok payload=abcd1234\n" for i in range(120)), encoding="utf-8")
        (w / "metrics.csv").write_text("a,b,c,d,e\n" + "".join(f"{i},{i+1},{i+2},{i+3},{i+4}\n" for i in range(400)), encoding="utf-8")
        (w / "SHA256SUMS").write_text("".join(f"{'a'*64}  file_{i:03d}.bin\n" for i in range(80)), encoding="utf-8")
        (w / "transcript.jsonl").write_text("".join(json.dumps({"step_index": i, "type": "GENERIC", "content": "x" * 120}) + "\n" for i in range(60)), encoding="utf-8")
        (w / "sass_dump.txt").write_text("".join(f"/*{i:04x}*/ IMAD R0, R1, R2, R3 ; raw sass trace line\n" for i in range(120)), encoding="utf-8")
        (w / "plain_hashes.txt").write_text("".join(f"{'f'*64}  item_{i:03d}\n" for i in range(80)), encoding="utf-8")
        (w / "scratch" / "X_RECEIPT.md").write_text("".join(f"r{i}\n" for i in range(60)), encoding="utf-8")
        (w / "scratch" / "BRIEF_SAMPLE.md").write_text("".join(f"brief line {i:02d} " + "b" * 60 + "\n" for i in range(32)), encoding="utf-8")
        (w / "shot.png").write_bytes(b"\x89PNG" + b"\0" * 9000)
        (w / "scratch" / "PROMPT_QUANT.md").write_text("Implement 4-bit quantization kernels and an RL reward loop for LoRA post-training.\n", encoding="utf-8")
        (w / "scratch" / "PROMPT_UI.md").write_text("Polish the Qt Quick settings panel layout and keyboard focus order.\n", encoding="utf-8")
        (w / "scratch" / "PROMPT_SCOPED.md").write_text("ALETHEIA-SCOPE: systems\nHook harness that forbids quantization code paths.\n", encoding="utf-8")
        (w / "scratch" / "PROMPT_LEAN.md").write_text("Prove the lemma in pure Lean 4 (Mathlib), no sorry.\n", encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("ALETHEIA_HYGIENE")}
        self.env["ALETHEIA_HYGIENE_STATE_DIR"] = str(self.state)
        self.step = 100
        self.call = 0
        self.last_call_id = ""

    def write_board(self, messages: list[dict]) -> None:
        bp = self.sg[COORD] / "swarm" / "board.jsonl"
        bp.write_text("".join(json.dumps(m) + "\n" for m in messages), encoding="utf-8")

    def close(self) -> None:
        self.tmp.cleanup()

    def payload(self, conv: str, event: str, tool: str = "", args: dict | None = None, user: str = "do the thing", **extra) -> dict:
        call_id = extra.pop("call_id", "")
        if not call_id:
            self.call += 1
            call_id = f"call-{self.call}"
        p = {
            "conversationId": conv,
            "transcriptPath": str(self.sg[conv] / "logs" / "transcript.jsonl"),
            "cwd": str(self.ws),
            "workspacePaths": [str(self.ws)],
            "lastUserInput": user,
            "hookEventName": event,
        }
        if tool:
            p["toolCall"] = {"id": call_id, "name": tool, "args": args or {}}
            p["stepIdx"] = extra.pop("step", self.step)
        p.update(extra)
        return p

    def run_hook(self, script: str, payload: dict, hooks_dir: Path = HOOKS) -> dict:
        cp = subprocess.run([sys.executable, "-I", "-B", str(hooks_dir / script)], input=json.dumps(payload).encode(),
                            capture_output=True, env=self.env, timeout=30)
        if cp.returncode != 0:
            raise RuntimeError(f"hook rc={cp.returncode}: {cp.stderr.decode()[:400]}")
        return json.loads(cp.stdout.decode())

    def pre(self, conv: str, tool: str, args: dict, **kw) -> dict:
        p = self.payload(conv, "PreToolUse", tool, args, **kw)
        self.last_call_id = p["toolCall"]["id"]
        return self.run_hook("context_hygiene_pre.py", p)

    def post(self, conv: str, tool: str, args: dict, out_bytes: int, **kw) -> dict:
        self.step += 2
        d = self.sg[conv] / "steps" / str(self.step)
        d.mkdir(parents=True, exist_ok=True)
        (d / "output.txt").write_bytes(b"y" * (out_bytes - 1) + b"\n")
        cid = kw.pop("call_id", self.last_call_id)
        self.last_call_id = ""
        return self.run_hook("context_hygiene_post.py", self.payload(conv, "PostToolUse", tool, args, step=self.step, call_id=cid, **kw))

    def reset(self, conv: str, **kw) -> dict:
        p = self.payload(conv, "PreInvocation", **kw)
        p.update({"invocationNum": 1, "initialNumSteps": 1})
        return self.run_hook("context_hygiene_reset.py", p)

    def append_transcript(self, conv: str, entry: dict) -> None:
        with open(self.sg[conv] / "logs" / "transcript.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def state_of(self, conv: str) -> dict:
        return json.loads((self.state / f"{conv}.json").read_text(encoding="utf-8"))

    def cmd(self, conv: str, command: str, **kw) -> dict:
        return self.pre(conv, "run_command", {"CommandLine": command}, **kw)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = Fixture()
        self.fx.reset(COORD)

    def tearDown(self) -> None:
        self.fx.close()

    def denied(self, out: dict, tag: str) -> None:
        self.assertEqual(out.get("decision"), "deny", out)
        self.assertIn(tag, out.get("reason", ""))
        self.assertTrue(out.get("reason", "").strip(), out)

    def passed(self, out: dict) -> None:
        # PostToolUse/PreInvocation pass-through is {}; PreToolUse must emit the
        # explicit policy passthrough decision (agy blank-denies on {} / unknown).
        self.assertTrue(out == {} or out == hc.passthrough(hc.load_policy()), out)


class TestScope(Base):
    def test_role_detection(self) -> None:
        pol = hc.load_policy()
        os.environ.pop("ALETHEIA_HYGIENE_ROLE", None)
        for conv, role in ((COORD, "coordinator"), (WORKER, "worker"), (ROOT, "root")):
            self.assertEqual(hc.detect_role(self.fx.payload(conv, "PreToolUse"), pol), role)
        self.assertEqual(hc.detect_role({"conversationId": COORD}, pol), "root")

    def test_worker_exempt_from_h1_h2_h3(self) -> None:
        fx = self.fx
        self.passed(fx.pre(WORKER, "search_web", {"query": "x"}))
        self.passed(fx.pre(WORKER, "read_file", {"Path": str(fx.ws / "big.py")}))
        self.passed(fx.cmd(WORKER, "curl -s https://example.org | head"))
        self.passed(fx.cmd(WORKER, f"sed -n '1,200p' {fx.ws}/scratch/WAVE9_BIG_REPORT.md"))
        self.passed(fx.pre(WORKER, "read_board", {"limit": 50}))
        for _ in range(5):
            self.passed(fx.cmd(WORKER, "cat small.txt"))
        self.assertEqual(fx.state_of(WORKER)["role"], "worker")

    def test_unswarmed_root_not_enforced_by_default(self) -> None:
        self.passed(self.fx.pre(ROOT, "search_web", {"query": "x"}))
        self.passed(self.fx.pre(ROOT, "read_file", {"Path": "big.py"}))

    def test_env_override_forces_role(self) -> None:
        self.fx.env["ALETHEIA_HYGIENE_ROLE"] = "coordinator"
        self.denied(self.fx.pre(ROOT, "search_web", {"query": "x"}), "HYGIENE-H2")


class TestH1(Base):
    def test_unbounded_large_blocked(self) -> None:
        self.denied(self.fx.pre(COORD, "read_file", {"Path": str(self.fx.ws / "big.py")}), "HYGIENE-H1")
        self.denied(self.fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 5}), "HYGIENE-H1")

    def test_large_bounded_slice_and_huge_single_line_blocked(self) -> None:
        self.denied(self.fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 1, "EndLine": 450}), "HYGIENE-H1")
        self.denied(self.fx.pre(COORD, "read_file", {"Path": "kernel.cu"}), "HYGIENE-H1")
        self.denied(self.fx.pre(COORD, "read_file", {"Path": "Proof.lean"}), "HYGIENE-H1")
        self.denied(self.fx.pre(COORD, "read_file", {"Path": "wide_one_line.json", "StartLine": 1, "EndLine": 1}), "HYGIENE-H1")
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "wide_one_line.json", "StartLine": 1, "EndLine": 1, "ByteOffset": 18000}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 1, "EndLine": 80}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 485}))

    def test_json_encoded_args(self) -> None:
        self.denied(self.fx.pre(COORD, "read_file", {"Path": json.dumps(str(self.fx.ws / "big.py")), "StartLine": "1", "EndLine": "450"}), "HYGIENE-H1")
        self.passed(self.fx.pre(COORD, "read_file", {"Path": json.dumps(str(self.fx.ws / "big.py")), "StartLine": "1", "EndLine": "60"}))

    def test_prose_unlimited_tier1(self) -> None:
        # Tier 1: .md reports/receipts/briefs/AGENTS.md and plain .txt summaries are unlimited.
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "small.txt", "StartLine": 1, "EndLine": 60}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "big_summary.txt"}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "scratch/BRIEF_SAMPLE.md"}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "scratch/WAVE9_BIG_REPORT.md"}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "scratch/WAVE9_BIG_REPORT.md", "StartLine": 1, "EndLine": 250}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "AGENTS.md"}))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "AUDIT_LOG.md"}))

    def test_symbolic_tier3_strict_caps(self) -> None:
        self.fx.reset(COORD, user="turn sym")
        # Symbolic files (> 3 KiB single-call limit) blocked unbounded or over 3 KiB slice
        for p in ("data.json", "run.log", "metrics.csv", "SHA256SUMS", "transcript.jsonl", "sass_dump.txt", "plain_hashes.txt"):
            self.denied(self.fx.pre(COORD, "read_file", {"Path": p}, user="turn sym"), "HYGIENE-H1")
        # members.json > 3 KiB blocked; small <= 3 KiB symbolic slices/files allowed
        big_members = self.fx.sg[COORD] / "swarm" / "members.json"
        big_members.write_text(json.dumps({"members": {f"w{i:03d}": {"status": "waiting", "note": "x" * 60} for i in range(60)}}), encoding="utf-8")
        self.denied(self.fx.pre(COORD, "read_file", {"Path": str(big_members)}, user="turn sym"), "HYGIENE-H1")
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "data.json", "StartLine": 1, "EndLine": 50}, user="turn sym"))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "tiny.json"}, user="turn sym"))
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "run.log", "StartLine": 1, "EndLine": 20}, user="turn sym"))

    def test_small_receipt_and_images_allowed(self) -> None:
        self.passed(self.fx.pre(COORD, "read_file", {"Path": "scratch/X_RECEIPT.md"}))
        for _ in range(4):
            self.passed(self.fx.pre(COORD, "read_file", {"Path": "shot.png"}))
        self.assertEqual(self.fx.state_of(COORD)["turn_inspections"], 1)


class TestH2(Base):
    def test_search_web_blocked(self) -> None:
        self.denied(self.fx.pre(COORD, "search_web", {"query": "dolphin clicks"}), "HYGIENE-H2")

    def test_network_and_gh_blocked(self) -> None:
        for c in ("curl -s https://x.org/a.json", "wget -q https://x.org", "hf datasets ls foo", "huggingface-cli download a/b",
                  "gh api repos/a/b/pulls", "gh pr view 12 --json body", "gh repo view a/b", "gh issue view 3", "gh search repos lean",
                  "X=$(curl -s https://x.org) && echo ok", "timeout 30 env A=1 curl https://x.org"):
            self.denied(self.fx.cmd(COORD, c), "HYGIENE-H2")

    def test_large_code_and_symbolic_dumps_blocked_while_prose_unlimited(self) -> None:
        r = "scratch/WAVE9_BIG_REPORT.md"
        # Prose (.md, plain .txt) commands are unlimited
        for c in (
            f"cat {r}",
            f"sed -n '1,260p' {r}",
            "tail -n 900 AUDIT_LOG.md",
            "rg audit AUDIT_LOG.md",
            "cat big_summary.txt",
        ):
            self.passed(self.fx.cmd(COORD, c, user=c))
        # Code (>12 KiB) & symbolic (>3 KiB) & unbounded dumps are blocked
        for c in (
            "awk '{print}' big.py",
            "sed -n '1,350p' big.py",
            "cat big.py",
            "cat kernel.cu",
            "cat Proof.lean",
            "head -c 15000 big.py",
            "jq . data.json",
            "cat data.json",
            "cat run.log",
            "cat SHA256SUMS",
            "cat transcript.jsonl",
            "cat sass_dump.txt",
            "cat wide_one_line.json | head -n 25",
            "tail -n 1 wide_one_line.json",
            "grep -m 5 blob wide_one_line.json",
            "cuobjdump -sass kernel.cubin",
            "grep -rn x_001 .",
            "git diff",
            "git show HEAD",
            "git log",
            "git diff big.py",
        ):
            self.denied(self.fx.cmd(COORD, c, user=c), "HYGIENE-H2")

    def test_small_files_and_bounded_slices_allowed(self) -> None:
        r = "scratch/WAVE9_BIG_REPORT.md"
        for c in (
            "cat scratch/BRIEF_SAMPLE.md",
            f"sed -n '1,25p' {r}",
            "cat small_code.py",
            "sed -n '1,80p' big.py",
            "head -c 4096 big.py",
            "tail -n 20 AUDIT_LOG.md",
            "tail -n 1 wide_one_line.json | cut -c1-160",
            "tail -n 15 run.log",
            "head -n 20 metrics.csv | cut -c1-120",
            "grep -n audit AUDIT_LOG.md | head -n 40 | cut -c1-160",
            "grep -rn x_001 . | head -n 20 | cut -c1-160",
            "grep -c audit AUDIT_LOG.md",
            "grep -m 5 audit AUDIT_LOG.md",
            "jq . tiny.json",
            "git diff --stat",
            "git diff --name-only",
            "git diff small_code.py",
            "git log --oneline -n 10",
            "git diff | head -n 25",
            "cuobjdump -sass kernel.cubin | head -n 20 | cut -c1-120",
            "sed -i 's/a/b/' small.txt",
        ):
            self.passed(self.fx.cmd(COORD, c, user=c))

    def test_inline_python(self) -> None:
        self.denied(self.fx.cmd(COORD, "python3 -c 'import json\nprint(1)'"), "multi-line `python3 -c`")
        self.passed(self.fx.cmd(COORD, "python3 -c 'print(1)'"))

    def test_allowlist_never_blocked_nor_counted(self) -> None:
        fx = self.fx
        fx.cmd(COORD, "cat small.txt")
        fx.cmd(COORD, "ls scratch")
        allowed = (
            f"python3 -I -B $HOME/.gemini/config/plugins/aletheia-research/scripts/ext_worker_run.py --cli qwen --prompt scratch/PROMPT_QUANT.md --log scratch/q.log --receipt scratch/Q_RECEIPT.md",
            "python3 -I -B scripts/reanchor_receipt.py",
            "python3 -I -B scripts/host_resource_guard.py --status",
            'EXP="$HOME/x"\nPROMPT="scratch/PROMPT_QUANT.md"\nLOG="scratch/q.log"\nPYTHONDONTWRITEBYTECODE=1 qwen -m qwen4-max --approval-mode yolo -o stream-json -p "$(cat "$PROMPT")" > "$LOG" 2>&1',
            'nohup vibe --prompt-file scratch/PROMPT_UI.md --trust &> scratch/v.log &',
            "hyprctl monitors -j", "grim -o DP-3 /tmp/s.png", "aletheion-brightness-sync --apply", "aletheion-display status",
            "pkill -x qwen", "systemctl --user status foo", "nvidia-smi --query-gpu=memory.used --format=csv", "pgrep -af qwen",
            'ps -eo pid,etime,comm | grep -E "qwen|node" | head -n 5', "sha256sum AUDIT_LOG.md scratch/WAVE9_BIG_REPORT.md", "wc -c AUDIT_LOG.md",
            "stat small.txt", "file big.py",
        )
        for c in allowed:
            self.passed(fx.cmd(COORD, c))
        self.assertEqual(fx.state_of(COORD)["turn_inspections"], 2)

    def test_shell_wrappers_and_continuations_analyzed(self) -> None:
        self.denied(self.fx.cmd(COORD, "bash -c 'sed -n \"1,350p\" big.py'"), "HYGIENE-H2")
        self.denied(self.fx.cmd(COORD, "bash -c 'cat data.json'"), "HYGIENE-H2")
        self.denied(self.fx.cmd(COORD, "eval 'curl -s https://x.org'"), "HYGIENE-H2")
        self.denied(self.fx.cmd(COORD, "cd scratch && \\\n  qwen -m qwen4-max \\\n  -p \"$(cat PROMPT_UI.md)\""), "stdout streaming")
        self.passed(self.fx.cmd(COORD, "bash -lc 'hyprctl monitors -j | jq -r .[].name'"))
        self.passed(self.fx.cmd(COORD, "bash -c 'sed -n \"1,40p\" big.py | cut -c1-160'"))

    def test_pipeline_bounded_code_and_symbolic_allowed_and_unbounded_blocked(self) -> None:
        self.passed(self.fx.cmd(COORD, "grep -n x_0 big.py | tail -n 20 | cut -c1-160"))
        self.denied(self.fx.cmd(COORD, "grep -n x_0 big.py | tail -n 60", user="x"), "HYGIENE-H2")
        self.denied(self.fx.cmd(COORD, "grep -n step run.log | tail -n 20", user="y"), "HYGIENE-H2")
        self.passed(self.fx.cmd(COORD, "grep -n step run.log | tail -n 20 | cut -c1-120", user="z"))
        self.assertEqual(self.fx.state_of(COORD)["turn_inspections"], 1)

    def test_inline_python_heredoc_counts_as_inspection(self) -> None:
        self.passed(self.fx.cmd(COORD, "python3 - <<'PY'\nprint(open('small.txt').read())\nPY"))
        self.assertEqual(self.fx.state_of(COORD)["turn_inspections"], 1)

    def test_worker_cli_help_is_not_a_launch(self) -> None:
        self.passed(self.fx.cmd(COORD, "muse exec --help 2>&1 | head -n 20"))

    def test_worker_cli_without_redirect_blocked(self) -> None:
        self.denied(self.fx.cmd(COORD, 'qwen -m qwen4-max -p "$(cat scratch/PROMPT_UI.md)"'), "stdout streaming")
        self.denied(self.fx.cmd(COORD, 'devin -p --prompt-file scratch/PROMPT_UI.md'), "stdout streaming")
        self.passed(self.fx.cmd(COORD, 'devin -p --prompt-file scratch/PROMPT_UI.md > scratch/d.log 2>&1'))
        self.denied(self.fx.cmd(COORD, 'codex exec -s read-only "check syntax"'), "stdout streaming")
        self.passed(self.fx.cmd(COORD, 'codex exec -s read-only "check syntax" > scratch/cx.log 2>&1'))

    def test_orchestration_tools_never_blocked_even_when_turn_budget_exhausted(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 10}
        fx.pre(COORD, "read_file", args)
        fx.post(COORD, "read_file", args, 25_000)
        self.passed(fx.pre(COORD, "write_file", {"Path": "scratch/PROMPT_NEW.md", "Content": "x" * 9000}))
        self.passed(fx.pre(COORD, "write_file", {"Path": "scratch/BRIEF_NEW.md", "Content": "y" * 2000}))
        self.passed(fx.pre(COORD, "edit_file", {"Path": "scratch/PROMPT_NEW.md", "OldString": "a", "NewString": "b"}))
        self.passed(fx.pre(COORD, "swarm", {"action": "add", "name": "worker-1", "brief": "do work"}))
        self.passed(fx.pre(COORD, "swarm", {"action": "kill", "name": "worker-1"}))
        self.passed(fx.pre(COORD, "update_steps", {"steps": [{"title": "Run checks", "status": "in_progress"}]}))
        self.passed(fx.pre(COORD, "send_message", {"recipient": WORKER, "message": "go"}))
        self.passed(fx.pre(COORD, "post_message", {"text": "status"}))
        self.passed(fx.pre(COORD, "swarm_wait", {"since": 1}))
        self.passed(fx.pre(COORD, "manage_task", {"Action": "list"}))
        self.passed(fx.pre(COORD, "schedule", {"DurationSeconds": 10, "Prompt": "ping"}))
        self.passed(fx.pre(COORD, "read_board", {"status": True}))
        self.passed(fx.pre(COORD, "read_board", {"limit": 50}))
        self.passed(fx.cmd(COORD, "python3 -I -B scripts/reanchor_receipt.py"))
        self.passed(fx.cmd(COORD, "stat small.txt"))
        self.passed(fx.cmd(COORD, "file big.py"))

    def test_worker_launches_do_not_consume_budget(self) -> None:
        fx = self.fx
        launch = ("python3 -I -B scripts/ext_worker_run.py --cli qwen --prompt scratch/PROMPT_QUANT.md "
                  "--log scratch/q.log --receipt scratch/Q_RECEIPT.md")
        redirected = 'qwen -m qwen4-max -p "$(cat scratch/PROMPT_UI.md)" > scratch/q.log 2>&1'
        for _ in range(4):
            self.passed(fx.cmd(COORD, launch))
            self.passed(fx.cmd(COORD, redirected))
        self.assertEqual(fx.state_of(COORD)["turn_inspections"], 0)
        self.assertEqual(fx.state_of(COORD)["turn_bytes"], 0)


class TestH3(Base):
    def test_many_small_calls_never_blocked_no_call_cap(self) -> None:
        fx = self.fx
        fx.write_board([{"seq": i, "agent": f"w{i}", "text": "done " * 80} for i in range(1, 7)])
        for _ in range(6):
            self.passed(fx.pre(COORD, "read_file", {"Path": "small_code.py", "StartLine": 1, "EndLine": 15}))
            fx.post(COORD, "read_file", {"Path": "small_code.py", "StartLine": 1, "EndLine": 15}, 150)
        self.passed(fx.pre(COORD, "read_board", {"limit": 3}))
        fx.post(COORD, "read_board", {"limit": 3}, 1400)
        self.passed(fx.pre(COORD, "read_board", {"since": 3}))
        fx.post(COORD, "read_board", {"since": 3}, 1400)
        for c in ("ls scratch", "git status -s", "cat small.txt", "stat small.txt"):
            self.passed(fx.cmd(COORD, c))
        st = fx.state_of(COORD)
        self.assertGreaterEqual(st["turn_inspections"], 9)
        self.assertEqual(st["blocks"], 0)

    def test_code_and_symbolic_budgets_independent_and_predictive(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 40}
        self.passed(fx.pre(COORD, "read_file", args))
        fx.post(COORD, "read_file", args, 25_000)
        out = fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 41, "EndLine": 60})
        self.denied(out, "code_bytes=25000/24576")
        self.assertNotIn("calls=", out["reason"])
        self.assertRegex(out["reason"], H3_RE)
        self.denied(fx.cmd(COORD, "ls -la"), "HYGIENE-H3")
        # Prose & symbolic remain unblocked when only code_bytes is exhausted
        self.passed(fx.pre(COORD, "read_file", {"Path": "AGENTS.md"}))
        self.passed(fx.pre(COORD, "read_board", {"limit": 100}))
        self.passed(fx.pre(COORD, "read_file", {"Path": "tiny.json"}))

        # Predictive code check: code_bytes=20000 -> ~6000 B read exceeds 24576 while ~400 B read fits
        fx.reset(COORD, user="predictive code")
        fx.pre(COORD, "read_file", args, user="predictive code")
        fx.post(COORD, "read_file", args, 20_000, user="predictive code")
        self.passed(fx.pre(COORD, "read_file", {"Path": "small_code.py", "StartLine": 1, "EndLine": 20}, user="predictive code"))
        pred_out = fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 1, "EndLine": 160}, user="predictive code")
        self.denied(pred_out, "HYGIENE-H3")
        self.assertRegex(pred_out["reason"], H3_RE)

        # Single-step parallel code burst > 24 KiB blocked before PostToolUse
        fx.reset(COORD, user="parallel burst")
        self.passed(fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 1, "EndLine": 240}, user="parallel burst"))
        self.passed(fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 241, "EndLine": 480}, user="parallel burst"))
        self.denied(fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 1, "EndLine": 240}, user="parallel burst"), "HYGIENE-H3")

        # Strict symbolic tier (<= 3 KiB single / <= 6 KiB per invocation)
        fx.reset(COORD, user="symbolic budget")
        s_args = {"Path": "data.json", "StartLine": 1, "EndLine": 40}
        self.passed(fx.pre(COORD, "read_file", s_args, user="symbolic budget"))
        fx.post(COORD, "read_file", s_args, 2_500, user="symbolic budget")
        self.passed(fx.pre(COORD, "read_file", s_args, user="symbolic budget"))
        fx.post(COORD, "read_file", s_args, 2_500, user="symbolic budget")
        # Now sym_bytes=5000/6144: another ~2.7 KiB read exceeds 6144, while tiny.json (~360 B) fits, and big.py code fits
        sym_over = fx.pre(COORD, "read_file", {"Path": "data.json", "StartLine": 1, "EndLine": 50}, user="symbolic budget")
        self.denied(sym_over, "sym_bytes=5000/6144")
        self.assertRegex(sym_over["reason"], H3_RE)
        self.passed(fx.pre(COORD, "read_file", {"Path": "tiny.json"}, user="symbolic budget"))
        self.passed(fx.pre(COORD, "read_file", {"Path": "big.py", "StartLine": 1, "EndLine": 80}, user="symbolic budget"))

    def test_user_turn_resets_budget(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 30}
        fx.pre(COORD, "read_file", args)
        fx.post(COORD, "read_file", args, 25_000)
        self.denied(fx.cmd(COORD, "cat small_code.py"), "HYGIENE-H3")
        fx.append_transcript(COORD, {"step_index": 500, "type": "USER_INPUT", "content": "do the thing"})
        self.passed(fx.reset(COORD))
        self.assertEqual(fx.state_of(COORD)["turn_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["sym_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["turn_inspections"], 0)
        self.passed(fx.cmd(COORD, "cat small_code.py"))

    def test_autonomous_swarm_wakeup_resets_budget(self) -> None:
        fx = self.fx
        c_args = {"Path": "big.py", "StartLine": 1, "EndLine": 30}
        s_args = {"Path": "tiny.json"}
        fx.pre(COORD, "read_file", c_args)
        fx.post(COORD, "read_file", c_args, 25_000)
        fx.pre(COORD, "read_file", s_args)
        fx.post(COORD, "read_file", s_args, 6_500)
        self.denied(fx.cmd(COORD, "cat small_code.py"), "HYGIENE-H3")
        self.denied(fx.pre(COORD, "read_file", s_args), "HYGIENE-H3")

        # Hook-injected SYSTEM_SDK message must NOT falsely wipe budgets mid-turn (still delivers watermark)
        fx.append_transcript(COORD, {
            "step_index": 501,
            "type": "SYSTEM_MESSAGE",
            "source": "SYSTEM_SDK",
            "content": "The following system message was injected by a PreInvocation hook:\n[HYGIENE-WATERMARK] turn code incoming",
        })
        sdk_out = fx.reset(COORD)
        self.assertIn("HYGIENE-WATERMARK", json.dumps(sdk_out))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 25_000)
        self.assertEqual(fx.state_of(COORD)["sym_bytes"], 6_500)

        # Real autonomous swarm wakeup (SYSTEM_MESSAGE source=SYSTEM) resets both code & sym budgets immediately
        fx.append_transcript(COORD, {
            "step_index": 502,
            "type": "SYSTEM_MESSAGE",
            "source": "SYSTEM",
            "content": "<SYSTEM_MESSAGE>\n[Message] content=[swarm] new board message #6891\n</SYSTEM_MESSAGE>",
        })
        self.passed(fx.reset(COORD))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["sym_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["turn_bytes"], 0)
        self.passed(fx.cmd(COORD, "cat small_code.py"))
        self.passed(fx.pre(COORD, "read_file", s_args))

    def test_swarm_wait_planner_reply_invocation_meta_and_ttl_reset(self) -> None:
        fx = self.fx
        c_args = {"Path": "big.py", "StartLine": 1, "EndLine": 30}

        # 1) Intermediate tool-calling PLANNER_RESPONSE keeps budgets; swarm_wait resets on next PreInvocation
        fx.pre(COORD, "read_file", c_args)
        fx.post(COORD, "read_file", c_args, 25_000)
        fx.append_transcript(COORD, {
            "step_index": 510,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [{"name": "read_file"}],
        })
        mid_out = fx.reset(COORD)
        self.assertIn("HYGIENE-WATERMARK", json.dumps(mid_out))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 25_000)
        fx.append_transcript(COORD, {
            "step_index": 511,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [{"name": "swarm_wait"}],
        })
        self.passed(fx.reset(COORD))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)

        # 2) Final model reply (PLANNER_RESPONSE with no tool_calls) resets on next PreInvocation
        fx.pre(COORD, "read_file", c_args)
        fx.post(COORD, "read_file", c_args, 25_000)
        fx.append_transcript(COORD, {
            "step_index": 512,
            "type": "PLANNER_RESPONSE",
            "content": "Dispatched all workers.",
        })
        self.passed(fx.reset(COORD))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)

        # 3) New executor run detected via initialNumSteps increase / invocationNum drop
        fx.run_hook("context_hygiene_reset.py", fx.payload(COORD, "PreInvocation", invocationNum=2, initialNumSteps=20))
        fx.pre(COORD, "read_file", c_args)
        fx.post(COORD, "read_file", c_args, 25_000)
        fx.run_hook("context_hygiene_reset.py", fx.payload(COORD, "PreInvocation", invocationNum=3, initialNumSteps=20))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 25_000)  # same run keeps budget
        fx.run_hook("context_hygiene_reset.py", fx.payload(COORD, "PreInvocation", invocationNum=1, initialNumSteps=24))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)  # new invocation loop resets

        # 4) Stale turn TTL >= 30s resets automatically (on both PreInvocation and PreToolUse)
        fx.pre(COORD, "read_file", c_args)
        fx.post(COORD, "read_file", c_args, 25_000)
        st_path = fx.state / f"{COORD}.json"
        st_obj = json.loads(st_path.read_text(encoding="utf-8"))
        st_obj["updated"] = time.time() - 35.0
        st_path.write_text(json.dumps(st_obj), encoding="utf-8")
        ttl_out = fx.reset(COORD)
        # Turn reset strips turn watermark while preserving >=100 KB session watermark
        self.assertIn("100000 B", json.dumps(ttl_out))
        self.assertNotIn("turn code incoming", json.dumps(ttl_out))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)

        fx.pre(COORD, "read_file", c_args)
        fx.post(COORD, "read_file", c_args, 25_000)
        st_obj = json.loads(st_path.read_text(encoding="utf-8"))
        st_obj["updated"] = time.time() - 35.0
        st_path.write_text(json.dumps(st_obj), encoding="utf-8")
        self.passed(fx.cmd(COORD, "cat small_code.py"))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)

    def test_last_user_input_change_resets_in_pre(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 30}
        fx.pre(COORD, "read_file", args)
        fx.post(COORD, "read_file", args, 25_000)
        self.denied(fx.cmd(COORD, "cat small_code.py"), "HYGIENE-H3")
        self.passed(fx.cmd(COORD, "cat small_code.py", user="a brand new prompt"))

    def test_user_prompt_submit_event_resets(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 30}
        fx.pre(COORD, "read_file", args)
        fx.post(COORD, "read_file", args, 25_000)
        p = fx.payload(COORD, "UserPromptSubmit")
        fx.run_hook("context_hygiene_reset.py", p)
        self.assertEqual(fx.state_of(COORD)["turn_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 0)
        self.assertEqual(fx.state_of(COORD)["turn_inspections"], 0)

    def test_compaction_resets_session(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 5}
        fx.pre(COORD, "read_file", args)
        fx.post(COORD, "read_file", args, 900)
        self.assertEqual(fx.state_of(COORD)["session_bytes"], 900)
        fx.append_transcript(COORD, {"step_index": 600, "type": "CHECKPOINT", "content": "<CONTEXT_SUMMARY>..."})
        fx.reset(COORD)
        st = fx.state_of(COORD)
        self.assertEqual(st["session_bytes"], 0)
        self.assertEqual(st["turn_bytes"], 900)

    def test_read_board_unlimited_never_deadlocks(self) -> None:
        fx = self.fx
        # Without board.jsonl: unlimited board fetches always pass
        self.passed(fx.pre(COORD, "read_board", {"limit": 5, "since": "10"}))
        self.passed(fx.pre(COORD, "read_board", {"seqs": [1, 2, 3, 4]}))
        self.passed(fx.pre(COORD, "read_board", {"status": True}))
        self.passed(fx.pre(COORD, "read_board", {"limit": 20}))
        self.passed(fx.pre(COORD, "read_board", {"since": 10}))

        # With > 40 KiB board.jsonl: read_board remains completely unblocked and consumes 0 code/sym turn budget
        msgs = [{"seq": i, "agent": "w", "text": "k" * 1100} for i in range(1, 45)]
        fx.write_board(msgs)
        self.passed(fx.pre(COORD, "read_board", {"since": 1}))
        self.passed(fx.pre(COORD, "read_board", {"limit": 40}))
        self.passed(fx.pre(COORD, "read_board", {"seqs": list(range(1, 40))}))

        # Exhaust BOTH code and symbolic turn budgets: read_board STILL never deadlocks!
        fx.reset(COORD, user="rb never deadlocks")
        c_args = {"Path": "big.py", "StartLine": 1, "EndLine": 10}
        s_args = {"Path": "tiny.json"}
        fx.pre(COORD, "read_file", c_args, user="rb never deadlocks")
        fx.post(COORD, "read_file", c_args, 25_000, user="rb never deadlocks")
        fx.pre(COORD, "read_file", s_args, user="rb never deadlocks")
        fx.post(COORD, "read_file", s_args, 7_000, user="rb never deadlocks")
        self.passed(fx.pre(COORD, "read_board", {"limit": 2}, user="rb never deadlocks"))
        self.passed(fx.pre(COORD, "read_board", {"limit": 20}, user="rb never deadlocks"))
        self.passed(fx.pre(COORD, "read_board", {"since": 1}, user="rb never deadlocks"))
        self.passed(fx.pre(COORD, "read_board", {"status": True}, user="rb never deadlocks"))
        fx.post(COORD, "read_board", {"limit": 20}, 25_000, user="rb never deadlocks")
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 25_000)
        self.assertEqual(fx.state_of(COORD)["sym_bytes"], 7_000)


class TestPostWatermarks(Base):
    def test_quiet_on_small_calls_and_large_prose(self) -> None:
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 5}
        self.fx.pre(COORD, "read_file", args)
        self.passed(self.fx.post(COORD, "read_file", args, 300))
        self.passed(self.fx.reset(COORD))
        # Large prose (.md / read_board) triggers zero turn-budget watermark and leaves turn_bytes at 300
        md_args = {"Path": "scratch/WAVE9_BIG_REPORT.md"}
        self.fx.pre(COORD, "read_file", md_args)
        self.passed(self.fx.post(COORD, "read_file", md_args, 50_000))
        self.passed(self.fx.reset(COORD))
        self.assertEqual(self.fx.state_of(COORD)["turn_bytes"], 300)
        self.assertGreaterEqual(self.fx.state_of(COORD)["prose_bytes"], 50_000)

    def test_turn_and_session_pings_once(self) -> None:
        fx = self.fx
        args = {"Path": "big.py", "StartLine": 1, "EndLine": 5}
        fx.pre(COORD, "read_file", args)
        fx.post(COORD, "read_file", args, 19_000)
        out = fx.reset(COORD)
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertTrue(msg.startswith("[HYGIENE-WATERMARK] turn code incoming 19000/24576 B (77%)"), msg)
        self.assertNotIn("calls=", msg)
        self.assertEqual(msg.count("\n"), 0)
        self.passed(fx.reset(COORD))
        s_args = {"Path": "tiny.json"}
        fx.pre(COORD, "read_file", s_args)
        fx.post(COORD, "read_file", s_args, 5_000)
        s_msg = fx.reset(COORD)["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("turn symbolic incoming 5000/6144 B (81%)", s_msg)
        self.passed(fx.reset(COORD))
        fx.post(COORD, "run_command", {"CommandLine": "python3 -I -B scripts/reanchor_receipt.py"}, 100_000)
        msg = fx.reset(COORD)["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn(">= 100000 B", msg)
        fx.post(COORD, "run_command", {"CommandLine": "python3 -I -B scripts/reanchor_receipt.py"}, 60_000)
        # Zero /compact nag policy: native AGY auto-compaction re-anchors via coordinator_crystal.md
        self.passed(fx.reset(COORD))
        self.assertEqual(fx.state_of(COORD)["code_bytes"], 19_000)
        self.assertEqual(fx.state_of(COORD)["sym_bytes"], 5_000)
        self.assertEqual(fx.state_of(COORD)["turn_bytes"], 24_000)


class TestH4(Base):
    def launch(self, prompt: str, cli: str = "claude") -> str:
        return (f'PROMPT="{self.fx.ws}/scratch/{prompt}"\nLOG="{self.fx.ws}/scratch/c.log"\n'
                f'PYTHONDONTWRITEBYTECODE=1 {cli} -p --model claude-opus-5-5 --effort high "$(cat "$PROMPT")" > "$LOG" 2>&1')

    def test_claude_on_quant_blocked(self) -> None:
        self.denied(self.fx.cmd(COORD, self.launch("PROMPT_QUANT.md")), "HYGIENE-H4")
        self.denied(self.fx.cmd(WORKER, self.launch("PROMPT_QUANT.md")), "HYGIENE-H4")
        self.denied(self.fx.cmd(COORD, 'claude -p "tune the GRPO reward for the policy" > x.log 2>&1'), "HYGIENE-H4")

    def test_claude_on_ui_systems_lean_allowed(self) -> None:
        for p in ("PROMPT_UI.md", "PROMPT_SCOPED.md", "PROMPT_LEAN.md"):
            self.passed(self.fx.cmd(COORD, self.launch(p)))

    def test_qwen_on_quant_allowed(self) -> None:
        self.passed(self.fx.cmd(COORD, self.launch("PROMPT_QUANT.md", cli="qwen").replace("--model claude-opus-5-5 --effort high ", "")))

    def test_ext_worker_run_claude_quant_blocked_by_hook(self) -> None:
        c = f"python3 -I -B scripts/ext_worker_run.py --cli claude --prompt {self.fx.ws}/scratch/PROMPT_QUANT.md --log x.log"
        self.denied(self.fx.cmd(COORD, c), "HYGIENE-H4")

    def test_unverifiable_prompt_fails_closed(self) -> None:
        self.denied(self.fx.cmd(COORD, 'claude -p "$(cat "$UNKNOWN_PROMPT")" > x.log 2>&1'), "unverifiable")

    def test_claude_inside_bash_c_and_stdin_prompt(self) -> None:
        self.denied(self.fx.cmd(WORKER, f"bash -c 'claude -p < {self.fx.ws}/scratch/PROMPT_QUANT.md > o.log 2>&1'"), "HYGIENE-H4")
        self.passed(self.fx.cmd(WORKER, f"claude -p --max-turns 9 < {self.fx.ws}/scratch/PROMPT_UI.md > o.log 2>&1"))


class TestPythonPreflight(Base):
    def test_inline_syntax_error_blocked_all_roles(self) -> None:
        bad_c = "python3 -B -c '\nimport json\nprint(f\"{d[\\\"row_id\\\"]}\")\n'"
        self.denied(self.fx.cmd(WORKER, bad_c), "HYGIENE-PY")
        self.denied(self.fx.cmd(COORD, bad_c), "HYGIENE-PY")
        bad_heredoc = (
            "bash -c '\nPY=\"$HOME/.venvs/aletheia-gpu/bin/python3\"\n"
            "\"$PY\" -I -B - << \\PY\nsq = f\"{v[\\x27sqnr_db_mean\\x27]:.3f}\"\nPY\n'"
        )
        self.denied(self.fx.cmd(WORKER, bad_heredoc), "HYGIENE-PY")

    def test_valid_inline_and_non_python_heredoc_allowed(self) -> None:
        self.passed(self.fx.cmd(WORKER, "python3 -B -c 'import re; print(bool(re.search(r\"\\\"\", \"a\\\"b\")))'"))
        self.passed(self.fx.cmd(WORKER, "python3 -B -c \"x = $COUNT; print(x)\""))
        self.passed(self.fx.cmd(WORKER, "bash -c 'cat << EOF\nnot python {broken\nEOF'"))

    def test_pythonpath_with_isolated_mode_blocked_and_scoped_allowed(self) -> None:
        self.denied(self.fx.cmd(WORKER, "PYTHONPATH=\"$HOME/src\" python3 -I -B -m aletheia audit-check x"), "HYGIENE-PY")
        self.denied(self.fx.cmd(WORKER, "python3 -B -m aletheia diagnose x"), "HYGIENE-PY")
        self.denied(self.fx.cmd(WORKER, "\"$HOME/.local/libexec/aletheia\" diagnose x"), "HYGIENE-PY")
        self.denied(self.fx.cmd(WORKER, "env PYTHONPATH=/tmp/pkg python3 -IB -c 'import pkg'"), "HYGIENE-PY")
        self.denied(self.fx.cmd(WORKER, "export PYTHONPATH=/tmp/pkg; python3 -I -B run.py"), "HYGIENE-PY")
        self.passed(self.fx.cmd(WORKER, "PYTHONPATH=/tmp/pkg python3 -B -m aletheia audit-check x && python3 -I -B verify.py"))
        self.passed(self.fx.cmd(WORKER, "PYTHONPATH=\"\" python3 -I -B verify.py"))
        self.passed(self.fx.cmd(WORKER, "export PYTHONPATH=/tmp/pkg; env -u PYTHONPATH python3 -I -B verify.py"))

    def test_system_python_venv_import_blocked(self) -> None:
        venv_py = os.path.expanduser("~/.venvs/aletheia-gpu/bin/python3")
        if os.path.isfile(venv_py):
            self.denied(self.fx.cmd(WORKER, "/usr/bin/python3 -I -B -c 'import numpy; print(numpy.__version__)'"), "HYGIENE-PY")
            self.denied(self.fx.cmd(WORKER, "CUDA_VISIBLE_DEVICES=\"\" python3 -B -c '\nimport torch\nprint(1)\n'"), "HYGIENE-PY")
            self.passed(self.fx.cmd(WORKER, "\"$HOME/.venvs/aletheia-gpu/bin/python3\" -I -B -c 'import numpy; print(1)'"))
        self.passed(self.fx.cmd(WORKER, "/usr/bin/python3 -I -B -c 'import json; print(json.dumps({\"a\": 1}))'"))

    def test_var_before_time_blocked_all_roles(self) -> None:
        if not os.path.isfile("/usr/bin/time"):
            self.denied(self.fx.cmd(WORKER, "CUDA_VISIBLE_DEVICES=\"\" time python3 -V"), "HYGIENE-PY")
            self.denied(self.fx.cmd(COORD, "PYTHONDONTWRITEBYTECODE=1 time lake build"), "HYGIENE-PY")
        self.passed(self.fx.cmd(WORKER, "time CUDA_VISIBLE_DEVICES=\"\" python3 -V"))
        self.passed(self.fx.cmd(WORKER, "time env CUDA_VISIBLE_DEVICES=\"\" python3 -V"))


class TestExtWorkerRun(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="ewr_test_")
        self.d = Path(self.tmp.name)
        self.bin = self.d / "bin"
        self.bin.mkdir()
        fake = self.bin / "qwen"
        fake.write_text(
            "#!/bin/sh\n"
            "i=0; while [ $i -lt 400 ]; do echo '{\"type\":\"assistant\",\"message\":\"noise noise noise noise\"}'; i=$((i+1)); done\n"
            "echo '{\"type\":\"result\",\"result\":\"FINAL: all good\\\\nline two\"}'\n"
            "printf 'artifact' > \"$PWD/out.txt\"\n", encoding="utf-8")
        fake.chmod(0o755)
        (self.d / "PROMPT_UI.md").write_text("Fix the panel layout.\n", encoding="utf-8")
        (self.d / "PROMPT_QUANT.md").write_text("Run int4 quantization sweeps on the inference kernels.\n", encoding="utf-8")
        self.pool_dir = self.d / "pool_locks"
        self.pool_dir.mkdir()
        self.env = dict(os.environ)
        self.env["PATH"] = f"{self.bin}{os.pathsep}{self.env.get('PATH', '')}"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def ewr(self, *args: str) -> subprocess.CompletedProcess:
        extra = [] if "--pool-lock-dir" in args else ["--pool-lock-dir", str(self.pool_dir)]
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "ext_worker_run.py"), *args, *extra],
                              capture_output=True, env=self.env, timeout=120, cwd=str(self.d))

    def bounded(self, text: str) -> None:
        self.assertLessEqual(len(text.splitlines()), 18, text)
        self.assertLessEqual(len(text.encode()), 1800, text)

    def test_dry_run(self) -> None:
        cp = self.ewr("--cli", "qwen", "--prompt", "PROMPT_QUANT.md", "--log", "q.log", "--dry-run")
        self.assertEqual(cp.returncode, 0, cp.stdout)
        out = cp.stdout.decode()
        self.assertIn("DRY-RUN cli=qwen", out)
        self.assertIn("--approval-mode yolo", out)
        self.bounded(out)
        self.assertFalse((self.d / "q.log").exists())

    def test_no_claude_on_ml(self) -> None:
        cp = self.ewr("--cli", "claude", "--prompt", "PROMPT_QUANT.md", "--log", "c.log")
        self.assertEqual(cp.returncode, 3)
        self.assertIn("HYGIENE-H4", cp.stdout.decode())
        self.assertFalse((self.d / "c.log").exists())
        ok = self.ewr("--cli", "claude", "--prompt", "PROMPT_UI.md", "--log", "c.log", "--dry-run")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        scoped = self.ewr("--cli", "claude", "--prompt", "PROMPT_QUANT.md", "--log", "c.log", "--scope", "systems", "--dry-run")
        self.assertEqual(scoped.returncode, 0, scoped.stdout)

    def test_real_run_bounded_receipt(self) -> None:
        receipt = self.d / "Q_RECEIPT.md"
        receipt.write_text("".join(f"receipt row {i} " + "z" * 200 + "\n" for i in range(300)), encoding="utf-8")
        cp = self.ewr("--cli", "qwen", "--prompt", "PROMPT_QUANT.md", "--log", "q.log", "--receipt", str(receipt),
                      "--expect", "out.txt", "--cwd", str(self.d), "--timeout", "60")
        out = cp.stdout.decode()
        self.assertEqual(cp.returncode, 0, out + cp.stderr.decode())
        self.bounded(out)
        self.assertIn("rc=0", out)
        self.assertIn("out.txt=", out)
        self.assertIn("receipt lines on disk", out)
        self.assertGreater((self.d / "q.log").stat().st_size, 10_000)

    def test_result_from_log_and_missing_expect(self) -> None:
        cp = self.ewr("--cli", "qwen", "--prompt", "PROMPT_UI.md", "--log", "q.log", "--expect", "nope.bin", "--cwd", str(self.d), "--timeout", "60")
        out = cp.stdout.decode()
        self.assertEqual(cp.returncode, 4, out)
        self.assertIn("FINAL: all good", out)
        self.assertIn("nope.bin=MISSING", out)
        self.bounded(out)

    def test_bounded_summary_unit(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import ext_worker_run as ewr
        text = ewr.bounded_summary(["h" * 500, "second"], ["b" * 300] * 500)
        self.bounded(text)

    def test_routing_guards_cli_and_unit(self) -> None:
        from datetime import datetime, timezone
        # Blocked via CLI --dry-run (rc=2)
        bad_cases = [
            ("opencode", "opencode-go/qwen4-max", "ONLY permitted on --cli qwen"),
            ("opencode", "opencode/qwen4-max", "ONLY permitted on --cli qwen"),
            ("vibe", "QWEN4-MAX", "ONLY permitted on --cli qwen"),
            ("opencode", "opencode-go/deepseek-v4-pro", "opencode-go is reserved"),
            ("opencode", "opencode-go/kimi-k3.1-pro", "opencode-go is reserved"),
            ("opencode", "opencode-go/grok-4.7", "opencode-go is reserved"),
            ("opencode", "opencode-go/glm-5.2", "opencode-go is reserved"),
            ("opencode", "opencode/glm-5.2", "deprecated"),
            ("opencode", "opencode-go/gpt-6-luna", "retired"),
            ("commandcode", "gpt-6-luna", "retired"),
            ("opencode", "opencode-go/muse-spark-1.3-contributor", "opencode-go is reserved"),
            ("commandcode", "deepseek/deepseek-v4.1-flash-ultrafast", "latency markup"),
            ("commandcode", "glm-5.3-flashx", "latency markup"),
            ("qwen", "opencode-go/glm-5.3", "require --cli opencode"),
        ]
        for cli, model, needle in bad_cases:
            cp = self.ewr("--cli", cli, "--model", model, "--prompt", "PROMPT_UI.md", "--log", "x.log", "--dry-run")
            out = cp.stdout.decode()
            self.assertEqual(cp.returncode, 2, (cli, model, out))
            self.assertIn("[ROUTING-GUARD]", out)
            self.assertIn(needle, out)

        # Allowed via CLI --dry-run (rc=0)
        good_cases = [
            ("qwen", "qwen4-max"),
            ("opencode", "opencode-go/glm-5.3"),
            ("opencode", "opencode-go/glm-5.3-flash"),
            ("opencode", "opencode/deepseek-v4.1-flash-free"),
            ("opencode", "opencode/subq-savant-1.4-free"),
            ("opencode", "opencode/iceman-free"),
            ("opencode", ""),  # defaults to opencode-go/glm-5.3
            ("muse", "muse-spark-1.3-contributor"),
            ("vibe", "mistral-large-4-0"),
            ("commandcode", "thinkingmachines/inkling-2-mini"),
            ("hermes", "tencent/hy4-flash:free"),
        ]
        for cli, model in good_cases:
            args = ["--cli", cli, "--prompt", "PROMPT_QUANT.md", "--log", "x.log", "--dry-run"]
            if model:
                args += ["--model", model]
            cp = self.ewr(*args)
            self.assertEqual(cp.returncode, 0, (cli, model, cp.stdout.decode()))
            self.assertIn("route=PASS", cp.stdout.decode())

        # Cross-CLI H4 No-Claude-on-ML guard (rc=3 even via hermes/commandcode/opencode)
        for cli, model in (("hermes", "anthropic/claude-opus-5-5"), ("commandcode", "claude-sonnet-5-5"),
                           ("opencode", "opencode/claude-fable-5-2")):
            cp = self.ewr("--cli", cli, "--model", model, "--prompt", "PROMPT_QUANT.md", "--log", "x.log", "--dry-run")
            self.assertEqual(cp.returncode, 3, (cli, model, cp.stdout.decode()))
            self.assertIn("HYGIENE-H4", cp.stdout.decode())

        # Deterministic UTC peak/off-peak DeepSeek guard tests
        sys.path.insert(0, str(SCRIPTS))
        import ext_worker_run as ewr
        peak_mon = datetime(2026, 12, 7, 2, 30, tzinfo=timezone.utc)      # Mon 02:30 UTC (peak)
        peak_fri = datetime(2026, 12, 11, 7, 0, tzinfo=timezone.utc)      # Fri 07:00 UTC (peak)
        off_wed = datetime(2026, 12, 2, 0, 15, tzinfo=timezone.utc)       # Wed 00:15 UTC (off-peak)
        off_sat = datetime(2026, 12, 5, 2, 30, tzinfo=timezone.utc)       # Sat 02:30 UTC (weekend off-peak)
        self.assertIsNotNone(ewr.routing_guard("opencode", "opencode-go/deepseek-v4.1-flash", now_utc=peak_mon))
        self.assertIsNotNone(ewr.routing_guard("opencode", "opencode-go/deepseek-v4.1-flash", now_utc=peak_fri))
        self.assertIsNone(ewr.routing_guard("opencode", "opencode-go/deepseek-v4.1-flash", now_utc=off_wed))
        self.assertIsNone(ewr.routing_guard("opencode", "opencode-go/deepseek-v4.1-flash", now_utc=off_sat))
        self.assertIsNotNone(ewr.routing_guard("commandcode", "deepseek/deepseek-v4.1-flash", now_utc=peak_mon))
        self.assertIsNone(ewr.routing_guard("commandcode", "deepseek/deepseek-v4.1-flash", now_utc=off_wed))
        self.assertIsNone(ewr.routing_guard("opencode", "opencode-go/glm-5.3#high", now_utc=peak_mon))

    def test_vibe_thinking_and_read_only_argv(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import ext_worker_run as ewr
        v_def = ewr.build_argv("vibe", "p.md", "hi", ".", 360, "mistral-large-4-0")
        self.assertIn("--thinking", v_def)
        self.assertEqual(v_def[v_def.index("--thinking") + 1], "low")
        self.assertNotIn("--enabled-tools", v_def)
        v_ro = ewr.build_argv("vibe", "p.md", "hi", ".", 360, "mistral-large-4-0", thinking="medium", read_only=True)
        self.assertEqual(v_ro[v_ro.index("--thinking") + 1], "medium")
        self.assertIn("--enabled-tools", v_ro)
        self.assertEqual(v_ro[v_ro.index("--enabled-tools") + 1], "read_file")
        m_ro = ewr.build_argv("muse", "p.md", "hi", ".", 360, "muse-wonder-full-1.0", read_only=True)
        self.assertIn("--disable-write", m_ro)
        self.assertIn("--disable-shell", m_ro)
        q_ro = ewr.build_argv("qwen", "p.md", "hi", ".", 360, "qwen4-max", read_only=True)
        self.assertEqual(q_ro[q_ro.index("--approval-mode") + 1], "plan")
        self.assertIn("--safe-mode", q_ro)
        c_ro = ewr.build_argv("claude", "p.md", "hi", ".", 360, "claude-opus-5-5", read_only=True)
        self.assertEqual(c_ro[c_ro.index("--effort") + 1], "low")
        self.assertEqual(c_ro[c_ro.index("--tools") + 1], "Read,Grep,Glob")
        cp = self.ewr("--cli", "vibe", "--prompt", "PROMPT_UI.md", "--log", "v.log", "--read-only", "--dry-run")
        self.assertEqual(cp.returncode, 0, cp.stdout.decode())
        self.assertIn("--thinking low", cp.stdout.decode())
        self.assertIn("--enabled-tools read_file", cp.stdout.decode())

    def test_devin_argv_ro_config_and_write_mode(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import ext_worker_run as ewr
        ro_path = PLUGIN / "data" / "devin_ro_config.json"
        self.assertTrue(ro_path.is_file())
        ro_cfg = json.loads(ro_path.read_text(encoding="utf-8"), object_pairs_hook=hc._reject_dup_keys)
        self.assertEqual(ro_cfg["permission_mode"], "normal")
        self.assertFalse(ro_cfg["subagents_enabled"])
        self.assertFalse(ro_cfg["read_config_from"]["claude"])
        self.assertEqual(ro_cfg["agent"]["model"], "fusion-gpt-6-2-astra-high-sidekick-swe-2-1-medium")
        for tool in ("read", "grep", "glob", "find_file_by_name"):
            self.assertIn(tool, ro_cfg["permissions"]["allow"])
        for denied in ("edit", "write", "exec", "webfetch", "web_search", "Fetch(http://*)", "Fetch(https://*)"):
            self.assertIn(denied, ro_cfg["permissions"]["deny"])

        d_def = ewr.build_argv("devin", "p.md", "hi", ".", 360, "", read_only=True)
        self.assertIn("--respect-workspace-trust", d_def)
        self.assertEqual(d_def[d_def.index("--respect-workspace-trust") + 1], "false")
        self.assertEqual(d_def[d_def.index("--process-model") + 1], "in-process")
        self.assertEqual(d_def[d_def.index("--verbosity") + 1], "0")
        self.assertEqual(d_def[d_def.index("--permission-mode") + 1], "normal")
        self.assertEqual(d_def[d_def.index("--config") + 1], str(ro_path))
        self.assertEqual(d_def[d_def.index("--model") + 1], "fusion-gpt-6-2-astra-high-sidekick-swe-2-1-medium")

        d_alias = ewr.build_argv("devin", "p.md", "hi", ".", 360, "fusion", read_only=True)
        self.assertEqual(d_alias[d_alias.index("--model") + 1], "fusion-gpt-6-2-astra-high-sidekick-swe-2-1-medium")

        d_swe = ewr.build_argv("devin", "p.md", "hi", ".", 360, "swe-2-1-high", read_only=True)
        self.assertEqual(d_swe[d_swe.index("--model") + 1], "swe-2-1-high")

        d_flash = ewr.build_argv("devin", "p.md", "hi", ".", 360, "swe-2-flash-medium", read_only=True)
        self.assertEqual(d_flash[d_flash.index("--model") + 1], "swe-2-flash-medium")

        d_rw = ewr.build_argv("devin", "p.md", "hi", ".", 360, "swe-2-1-high", read_only=False)
        self.assertEqual(d_rw[d_rw.index("--permission-mode") + 1], "dangerous")
        self.assertNotIn("--config", d_rw)

        for extra in ([], ["--model", "swe-2-1-high"], ["--model", "swe-2-flash-medium"]):
            cp = self.ewr("--cli", "devin", *extra, "--prompt", "PROMPT_QUANT.md", "--log", "d.log", "--read-only", "--dry-run")
            self.assertEqual(cp.returncode, 0, cp.stdout.decode())
            self.assertIn("route=PASS h4=PASS", cp.stdout.decode())

    def test_devin_h4_luna_guards_and_auth_preflight(self) -> None:
        blocked_h4_or_auto = (
            "claude-opus-5-5",
            "claude-fable-5-2-high",
            "claude-sonnet-5-5",
            "claude-haiku-5-5",
            "opus",
            "sonnet",
            "haiku",
            "fable",
            "fusion-claude-opus-5-5-high-sidekick-swe-2-1-medium",
            "adaptive",
        )
        for model in blocked_h4_or_auto:
            for pf in ("PROMPT_QUANT.md", "PROMPT_UI.md"):
                cp = self.ewr("--cli", "devin", "--model", model, "--prompt", pf, "--log", "d.log", "--dry-run")
                out = cp.stdout.decode()
                self.assertEqual(cp.returncode, 2, (model, pf, out))
                self.assertIn("[ROUTING-GUARD]", out)

        for luna in ("gpt-6-luna-high", "gpt-5-6-luna-medium", "gpt-5.6-luna",
                     "fusion-gpt-6-2-astra-high-sidekick-gpt-6-luna-high"):
            cp = self.ewr("--cli", "devin", "--model", luna, "--prompt", "PROMPT_UI.md", "--log", "d.log", "--dry-run")
            out = cp.stdout.decode()
            self.assertEqual(cp.returncode, 2, (luna, out))
            self.assertIn("retired", out)

        # Cross-CLI H4 blocks Anthropic aliases (not just literal "claude") on ML prompts
        for alias in ("opus", "sonnet", "haiku", "fable"):
            cp = self.ewr("--cli", "hermes", "--model", alias, "--prompt", "PROMPT_QUANT.md", "--log", "h.log", "--dry-run")
            self.assertEqual(cp.returncode, 3, (alias, cp.stdout.decode()))
            self.assertIn("HYGIENE-H4", cp.stdout.decode())

        # Fail-closed auth pre-flight prevents hang when unauthed
        fake_devin = self.bin / "devin"
        fake_devin.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"auth\" ]; then echo 'Not logged in.'; exit 1; fi\n"
            "touch SPAWNED_BAD\n"
            "exit 0\n",
            encoding="utf-8",
        )
        fake_devin.chmod(0o755)
        cp_unauth = self.ewr("--cli", "devin", "--prompt", "PROMPT_UI.md", "--log", "unauth.log", "--read-only", "--timeout", "60")
        self.assertEqual(cp_unauth.returncode, 2, cp_unauth.stdout.decode())
        self.assertIn("not authenticated", cp_unauth.stdout.decode())
        self.assertFalse((self.d / "SPAWNED_BAD").exists())
        self.assertFalse((self.d / "unauth.log").exists())

        # Authed fake devin preserves single-line raw JSON verdict in bounded summary
        fake_devin.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"auth\" ]; then echo 'Logged in (via Devin).'; exit 0; fi\n"
            "echo ' ✓ Logged in as test' >&2\n"
            "echo '{\"lines\":5,\"sum\":28,\"product\":2310,\"ro_ok\":true}'\n"
            "exit 0\n",
            encoding="utf-8",
        )
        fake_devin.chmod(0o755)
        cp_ok = self.ewr("--cli", "devin", "--prompt", "PROMPT_UI.md", "--log", "ok.log", "--read-only", "--timeout", "60")
        out_ok = cp_ok.stdout.decode()
        self.assertEqual(cp_ok.returncode, 0, out_ok + cp_ok.stderr.decode())
        self.assertIn('{"lines":5,"sum":28,"product":2310,"ro_ok":true}', out_ok)
        self.bounded(out_ok)

    def test_codex_argv_ro_rw_effort_guards_and_jsonl(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import ext_worker_run as ewr

        cx_ro = ewr.build_argv("codex", "p.md", "hi", "/tmp/cx", 360, "", read_only=True)
        self.assertEqual(cx_ro[:2], ["codex", "exec"])
        self.assertEqual(cx_ro[cx_ro.index("-s") + 1], "read-only")
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cx_ro)
        self.assertIn("--skip-git-repo-check", cx_ro)
        self.assertEqual(cx_ro[cx_ro.index("-C") + 1], "/tmp/cx")
        self.assertIn("--json", cx_ro)
        self.assertEqual(cx_ro[cx_ro.index("-m") + 1], "gpt-6.3-astra")
        self.assertEqual(cx_ro[cx_ro.index("-c") + 1], "model_reasoning_effort=xhigh")

        cx_rw = ewr.build_argv("codex", "p.md", "hi", "/tmp/cx", 360, "gpt-6.3-astra", thinking="ultra", read_only=False)
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", cx_rw)
        self.assertNotIn("-s", cx_rw)
        self.assertEqual(cx_rw[cx_rw.index("-m") + 1], "gpt-6.3-astra")
        self.assertEqual(cx_rw[cx_rw.index("-c") + 1], "model_reasoning_effort=ultra")

        cx_hash = ewr.build_argv("codex", "p.md", "hi", "/tmp/cx", 360, "gpt-6.3-astra#ultra", read_only=True)
        self.assertEqual(cx_hash[cx_hash.index("-m") + 1], "gpt-6.3-astra")
        self.assertEqual(cx_hash[cx_hash.index("-c") + 1], "model_reasoning_effort=ultra")

        for bad_mod in ("claude-opus-5-5", "opus", "gpt-6-luna", "qwen4-max", "opencode-go/glm-5.3", "gpt-6.3-astra#bogus"):
            cp_bad = self.ewr("--cli", "codex", "--model", bad_mod, "--prompt", "PROMPT_QUANT.md", "--log", "cx.log", "--dry-run")
            self.assertEqual(cp_bad.returncode, 2, (bad_mod, cp_bad.stdout.decode()))
            self.assertIn("[ROUTING-GUARD]", cp_bad.stdout.decode())

        cp_off = self.ewr("--cli", "codex", "--thinking", "off", "--prompt", "PROMPT_UI.md", "--log", "cx.log", "--dry-run")
        self.assertEqual(cp_off.returncode, 2, cp_off.stdout.decode())
        self.assertIn("[ROUTING-GUARD]", cp_off.stdout.decode())

        for extra in (["--read-only"], ["--model", "gpt-6.3-astra#ultra"], ["--thinking", "ultra"]):
            cp_ok = self.ewr("--cli", "codex", *extra, "--prompt", "PROMPT_QUANT.md", "--log", "cx.log", "--dry-run")
            self.assertEqual(cp_ok.returncode, 0, cp_ok.stdout.decode())
            self.assertIn("route=PASS h4=PASS", cp_ok.stdout.decode())

        fake_codex = self.bin / "codex"
        fake_codex.write_text(
            "#!/bin/sh\n"
            "echo '{\"type\":\"thread.started\",\"thread_id\":\"t1\"}'\n"
            "echo '{\"type\":\"turn.started\"}'\n"
            "echo '{\"type\":\"item.completed\",\"item\":{\"id\":\"i1\",\"type\":\"agent_message\",\"text\":\"FINAL: codex astra ok\"}}'\n"
            "echo '{\"type\":\"turn.completed\"}'\n"
            "exit 0\n",
            encoding="utf-8",
        )
        fake_codex.chmod(0o755)
        cp_run = self.ewr("--cli", "codex", "--thinking", "ultra", "--prompt", "PROMPT_QUANT.md", "--log", "cx_run.log", "--read-only", "--timeout", "60")
        out_run = cp_run.stdout.decode()
        self.assertEqual(cp_run.returncode, 0, out_run + cp_run.stderr.decode())
        self.assertIn("FINAL: codex astra ok", out_run)
        self.bounded(out_run)

    def test_ext_cli_poolboy_three_slot_cap(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import host_resource_guard as hrg

        pool_dir = self.d / "cap_locks"
        slot_paths = hrg.pool_slot_paths("ext-cli", lock_dir=pool_dir)
        fds: list[int] = []
        try:
            for sp in slot_paths:
                fd, _meta = hrg._try_open_and_lock(sp, meta_extra={"pool": "ext-cli"})
                self.assertIsNotNone(fd)
                if fd is not None:
                    fds.append(fd)
            # 4th concurrent live call fails closed with rc=5 when --pool-wait 0
            cp_full = self.ewr(
                "--cli", "qwen", "--prompt", "PROMPT_UI.md", "--log", "full.log",
                "--timeout", "60", "--pool-wait", "0", "--pool-lock-dir", str(pool_dir),
            )
            self.assertEqual(cp_full.returncode, 5, cp_full.stdout.decode() + cp_full.stderr.decode())
            self.assertIn("EXT_CLI_POOL_FULL", cp_full.stdout.decode())
            # --dry-run never contends on live pool slots
            cp_dry = self.ewr(
                "--cli", "qwen", "--prompt", "PROMPT_UI.md", "--log", "dry.log",
                "--pool-wait", "0", "--pool-lock-dir", str(pool_dir), "--dry-run",
            )
            self.assertEqual(cp_dry.returncode, 0, cp_dry.stdout.decode())
        finally:
            if fds:
                hrg._release_lock(fds.pop())
        # Once 1 slot frees, execution succeeds cleanly
        cp_after = self.ewr(
            "--cli", "qwen", "--prompt", "PROMPT_UI.md", "--log", "after.log",
            "--timeout", "60", "--pool-wait", "0", "--pool-lock-dir", str(pool_dir),
        )
        try:
            self.assertEqual(cp_after.returncode, 0, cp_after.stdout.decode())
        finally:
            for fd in fds:
                hrg._release_lock(fd)


class TestReanchor(unittest.TestCase):
    def test_bounded_output(self) -> None:
        with tempfile.TemporaryDirectory(prefix="reanchor_t_") as tmp:
            cp = subprocess.run(
                [sys.executable, "-I", "-B", str(SCRIPTS / "reanchor_receipt.py"), "--expedition", tmp, "--no-net"],
                capture_output=True,
                timeout=30,
            )
        out = cp.stdout.decode("utf-8")
        lines = out.splitlines()
        self.assertEqual(cp.returncode, 0)
        self.assertLessEqual(len(lines), 22, out)
        self.assertLess(len(out.encode("utf-8")), 3200, out)
        self.assertTrue(all(len(line) <= 160 for line in lines), lines)
        for key in ("ledgers:", "AGENTS.md:", "host:", "MemAvailable=", "lock=", "diagnose:", "swarm:", "repos:", "prs(open):", "credits:", "display:", "gh:", "hygiene:"):
            self.assertIn(key, out)

    def test_swarm_lock_credits_repos_and_cs_snippets(self) -> None:
        import datetime as _dt
        import importlib.util

        spec = importlib.util.spec_from_file_location("reanchor_receipt", str(SCRIPTS / "reanchor_receipt.py"))
        self.assertIsNotNone(spec)
        rr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rr)

        with tempfile.TemporaryDirectory(prefix="reanchor_unit_") as tmp_s:
            tmp = Path(tmp_s)
            brain = tmp / "brain"
            coord_id = "c1111111-0000-4000-8000-000000000001"
            worker_id = "w2222222-0000-4000-8000-000000000002"
            sw = brain / coord_id / ".system_generated" / "swarm"
            sub = brain / coord_id / ".system_generated" / "subagents"
            sw.mkdir(parents=True)
            sub.mkdir(parents=True)
            (sub / f"{worker_id}.json").write_text("{}", encoding="utf-8")
            (sw / "board.jsonl").write_text('{"seq": 100}\n{"seq": 6024}\n', encoding="utf-8")
            members = {"coordinator": {"killed": False}, "dead-worker": {"killed": True}}
            for i in range(25):
                members[f"long-worker-name-{i:02d}-suffix"] = {"killed": False}
            (sw / "members.json").write_text(json.dumps({"members": members}), encoding="utf-8")

            s_coord = rr.swarm_status(brain_dir=brain, conv_id=coord_id)
            s_worker = rr.swarm_status(brain_dir=brain, conv_id=worker_id)
            s_auto = rr.swarm_status(brain_dir=brain)
            self.assertEqual(s_coord, s_worker)
            self.assertEqual(s_coord, s_auto)
            self.assertIn("head=#6024", s_coord)
            self.assertIn("active=26", s_coord)
            self.assertNotIn("dead-worker", s_coord)
            self.assertLessEqual(len(s_coord.encode("utf-8")), 200)

            exp = tmp / "exp"
            (exp / "cartography").mkdir(parents=True)
            (exp / "cartography" / "COMPUTE_CREDITS.md").write_text(
                "| Provider | Active Balance / Quota | Status | Expiry / Hard Deadline | Credential Path | Use |\n"
                "|---|---|---|---|---|---|\n"
                "| **Tier 0 (`$0` Free)** | **Free ZDR** | `ACTIVE` | `ongoing` | CLI | free |\n"
                "| **Meta** | **`$10.00` remaining** *(of `$10.00`)* | `ACTIVE` | **`2026-12-09`** | env | meta |\n"
                "| **Modal (`ahraz-arifuddin`)** | **`~$20.18` remaining** *(of `$22.00`)* | `ACTIVE` | `none` | toml | modal |\n"
                "| **OpenRouter** | **`$5.00`** | `ACTIVE` | **`2027-01-02`** | file | or |\n",
                encoding="utf-8",
            )
            c_alarm = rr.credits_line(exp, today=_dt.date(2026, 12, 3))
            self.assertIn("EXP<=7d: Meta $10 exp 2026-12-09 (6d)", c_alarm)
            self.assertNotIn("Tier 0", c_alarm)
            self.assertNotIn("**", c_alarm)
            self.assertNotIn("2027-01-02", c_alarm)
            c_far = rr.credits_line(exp, today=_dt.date(2026, 11, 20))
            self.assertIn("exp<=7d: none", c_far)

            # Newer numbered spend sections override stale §1 table balances (ignoring pre-refill lines)
            (exp / "cartography" / "COMPUTE_CREDITS.md").write_text(
                "| Provider | Active Balance / Quota | Status | Expiry / Hard Deadline | Credential Path | Use |\n"
                "|---|---|---|---|---|---|\n"
                "| **Meta** | **`~$9.37` remaining** *(of `$10.00`)* | `ACTIVE` | **`2026-12-09`** | env | meta |\n"
                "| **Modal (`ahraz-arifuddin`)** | **`~$20.18` remaining** | `ACTIVE` | `none` | toml | modal |\n\n"
                "## 6. Wave-2\n"
                "- Wave-2 Modal -> remaining Modal runway **`~$4.34`** *(pre-refill)*.\n"
                "## 15. Modal Stage-0\n"
                "- **Updated Remaining Modal Balance:** **`~$20.61`** actual est.\n"
                "## 16. Meta Wave-2 P2b\n"
                "- **Updated Remaining Meta Balance:** **`~$1.67`** actual est.\n",
                encoding="utf-8",
            )
            c_upd = rr.credits_line(exp, today=_dt.date(2026, 12, 6))
            self.assertIn("Meta=~$1.67", c_upd)
            self.assertIn("Modal=~$20.61", c_upd)
            self.assertIn("EXP<=7d: Meta ~$1.67 exp 2026-12-09 (3d)", c_upd)
            self.assertNotIn("9.37", c_upd)
            self.assertNotIn("4.34", c_upd)

            snip = rr._compact_cs_snippet({
                "id": "CS-12",
                "status": "ALERT",
                "evidence": ["verification/checks/check_057_audit067_aletheia_v140.py: hex-digest regex uses `$` instead of `\\Z` (allows trailing-newline smuggling)"],
            })
            self.assertLessEqual(len(snip), 160)
            self.assertIn("CS-12 ALERT (1 checks): check_057_audit067_aletheia_v140.py", snip)

            from unittest.mock import patch

            captured: dict[str, object] = {}

            def _fake_run(argv, timeout, env=None, cwd=None):
                captured["argv"] = argv
                captured["timeout"] = timeout
                return json.dumps({
                    "overall_status": "RELAPSE_DETECTED",
                    "health_score": 94.3,
                    "alert_count": 1,
                    "warning_count": 0,
                    "patterns": [{"id": "CS-04", "status": "ALERT", "evidence": ["verification/AUDIT_LOG.md:1: proxy disclosure"]}],
                })

            with patch.object(rr, "_run", side_effect=_fake_run):
                d_lines = rr.diagnose_lines(exp)
            self.assertIn("--check-sop12", captured["argv"])
            self.assertIn("--check-law2b", captured["argv"])
            self.assertGreaterEqual(captured["timeout"], 20.0)
            self.assertEqual(d_lines[0], "diagnose: RELAPSE_DETECTED health=94.3 alerts=1 warn=0 flagged=CS-04")
            self.assertIn("CS-04 ALERT", d_lines[1])

            lock_path = tmp / "heavy_model_loader.lock"
            lock_path.write_text("", encoding="utf-8")
            self.assertEqual(rr.loader_lock(lock_path), "lock=idle")
            holder = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    "import fcntl,sys,time; f=open(sys.argv[1],'r+'); fcntl.flock(f, fcntl.LOCK_EX); print('OK', flush=True); time.sleep(10)",
                    str(lock_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                self.assertEqual(holder.stdout.readline().decode().strip(), "OK")
                held = rr.loader_lock(lock_path)
                self.assertTrue(held.startswith(f"lock=HELD(pid={holder.pid}"), held)
            finally:
                holder.terminate()
                holder.wait(timeout=5)
                holder.stdout.close()
                holder.stderr.close()

            proj = tmp / "Projects"
            repo = proj / "wc-opti"
            repo.mkdir(parents=True)
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.com"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"], check=True)
            (repo / "f.txt").write_text("a\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "f.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)
            clean_lines = rr.repo_pulse_lines(proj, no_net=True)
            self.assertIn("wc-opti=", clean_lines[0])
            self.assertNotIn("*", clean_lines[0])
            (repo / "f.txt").write_text("b\n", encoding="utf-8")
            dirty_lines = rr.repo_pulse_lines(proj, no_net=True)
            self.assertIn("* ", dirty_lines[0])
            self.assertEqual(dirty_lines[1], "prs(open): skipped(--no-net)")

    def test_post_compaction_hook_compact(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("post_compaction_reanchor", str(SCRIPTS / "post_compaction_reanchor.py"))
        self.assertIsNotNone(spec)
        pcr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pcr)
        self.assertLess(len(pcr.REMINDER_TEXT.encode("utf-8")), 750)
        self.assertLessEqual(len(pcr._CONTEXT_GUARD_TEXT.encode("utf-8")), 600)
        self.assertLessEqual(len(pcr._CONTEXT_GUARD_TEXT.splitlines()), 3)
        cp = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "post_compaction_reanchor.py"), "--self-test"], capture_output=True, timeout=30)
        self.assertEqual(cp.returncode, 0, cp.stderr.decode())
        self.assertTrue(json.loads(cp.stdout.decode()).get("passed"))


class TestRobustness(Base):
    def test_malformed_stdin_fails_open(self) -> None:
        for blob in (b"", b"not json", b"[1,2]"):
            cp = subprocess.run([sys.executable, "-I", "-B", str(HOOKS / "context_hygiene_pre.py")], input=blob,
                                capture_output=True, env=self.fx.env, timeout=30)
            self.assertEqual(cp.returncode, 0)
            self.assertEqual(json.loads(cp.stdout.decode()), {"decision": "allow"})

    def test_internal_crash_fails_open_and_logs(self) -> None:
        broken = self.fx.root / "hooks_copy"
        shutil.copytree(HOOKS, broken)
        (broken / "hygiene_policy.json").write_text("{broken", encoding="utf-8")
        out = self.fx.run_hook("context_hygiene_pre.py", self.fx.payload(COORD, "PreToolUse", "search_web", {"query": "x"}), hooks_dir=broken)
        self.assertEqual(out, {"decision": "allow"})
        log = (self.fx.state / "hook_errors.log").read_text(encoding="utf-8")
        self.assertIn("internal error", log)
        warn = self.fx.reset(COORD)
        self.assertIn("HYGIENE-WARN", json.dumps(warn))

    def test_bootstrap_crash_fails_open_explicit(self) -> None:
        # Regression: a half-written hygiene_core.py mid-edit must NOT produce a
        # blank `tool call denied by pre-tool hook: ` (the live 2026-12-01 incident).
        broken = self.fx.root / "hooks_broken_core"
        shutil.copytree(HOOKS, broken)
        (broken / "hygiene_core.py").write_text("def broken(:\n", encoding="utf-8")
        payload = self.fx.payload(COORD, "PreToolUse", "read_file", {"Path": "big.py"})
        out = self.fx.run_hook("context_hygiene_pre.py", payload, hooks_dir=broken)
        self.assertEqual(out, {"decision": "allow"})
        log = (self.fx.state / "hook_errors.log").read_text(encoding="utf-8")
        self.assertIn("bootstrap error", log)
        for script in ("context_hygiene_post.py", "context_hygiene_reset.py"):
            self.assertEqual(self.fx.run_hook(script, payload, hooks_dir=broken), {})

    def test_loader_import_crash_fails_open(self) -> None:
        broken = self.fx.root / "hooks_broken_loader"
        shutil.copytree(HOOKS, broken)
        (broken / "_core_loader.py").write_text("def broken(:\n", encoding="utf-8")
        out = self.fx.run_hook("context_hygiene_pre.py", self.fx.payload(COORD, "PreToolUse", "search_web", {"query": "x"}), hooks_dir=broken)
        self.assertEqual(out, {"decision": "allow"})
        self.assertIn("bootstrap error", (self.fx.state / "hook_errors.log").read_text(encoding="utf-8"))

    def test_passthrough_decision_knob(self) -> None:
        copy = self.fx.root / "hooks_ask"
        shutil.copytree(HOOKS, copy)
        pol = json.loads((copy / "hygiene_policy.json").read_text(encoding="utf-8"))
        pol["pretool_passthrough_decision"] = "ask"
        (copy / "hygiene_policy.json").write_text(json.dumps(pol), encoding="utf-8")
        out = self.fx.run_hook("context_hygiene_pre.py", self.fx.payload(COORD, "PreToolUse", "run_command", {"CommandLine": "hyprctl monitors -j"}), hooks_dir=copy)
        self.assertEqual(out, {"decision": "ask"})

    def test_symlinked_state_not_followed(self) -> None:
        target = self.fx.root / "victim.json"
        target.write_text('{"keep": true}', encoding="utf-8")
        st = self.fx.state / f"{COORD}.json"
        st.unlink()
        st.symlink_to(target)
        self.denied(self.fx.pre(COORD, "search_web", {"query": "x"}), "HYGIENE-H2")
        self.assertEqual(target.read_text(encoding="utf-8"), '{"keep": true}')
        self.assertFalse(st.is_symlink())

    def test_policy_valid(self) -> None:
        pol = hc.load_policy()
        self.assertNotIn("max_turn_inspections", pol["h3_budget"])
        self.assertEqual(pol["h3_budget"]["max_turn_bytes"], 24576)
        self.assertEqual(pol["h3_budget"]["max_symbolic_turn_bytes"], 6144)
        self.assertEqual(pol["h3_budget"]["turn_ttl_seconds"], 30)
        self.assertEqual(pol["content_tiers"]["code"]["max_single_bytes"], 12288)
        self.assertEqual(pol["content_tiers"]["code"]["max_turn_bytes"], 24576)
        self.assertEqual(pol["content_tiers"]["symbolic"]["max_single_bytes"], 3072)
        self.assertEqual(pol["content_tiers"]["symbolic"]["max_turn_bytes"], 6144)
        self.assertTrue(pol["read_board"]["unlimited"])
        with self.assertRaises(hc.HygieneError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=hc._reject_dup_keys)

    def test_hooks_json_wiring(self) -> None:
        hooks = json.loads((PLUGIN / "hooks.json").read_text(encoding="utf-8"))
        hy = hooks["aletheia-context-hygiene"]
        self.assertIn("aletheia-post-compaction-reanchor", hooks)
        self.assertEqual({g["matcher"] for g in hy["PreToolUse"]}, {"read_file", "run_command", "search_web", "read_board"})
        self.assertEqual({g["matcher"] for g in hy["PostToolUse"]}, {"read_file", "run_command", "read_board"})
        self.assertIn("context_hygiene_reset.py", hy["PreInvocation"][0]["command"])

    def test_no_bare_asserts_and_no_home_literals(self) -> None:
        home_literal = os.path.expanduser("~")
        files = [HOOKS / "hygiene_core.py", HOOKS / "_core_loader.py", HOOKS / "context_hygiene_pre.py", HOOKS / "context_hygiene_post.py",
                 HOOKS / "context_hygiene_reset.py", SCRIPTS / "ext_worker_run.py", SCRIPTS / "reanchor_receipt.py", SCRIPTS / "post_compaction_reanchor.py"]
        for f in files:
            src = f.read_text(encoding="utf-8")
            tree = ast.parse(src)
            self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(tree)), f.name)
            self.assertNotIn(home_literal, src, f.name)
        for f in (HOOKS / "hygiene_policy.json", PLUGIN / "hooks.json", HOOKS / "HYGIENE.md", PLUGIN / "data" / "devin_ro_config.json", Path(__file__)):
            if f.exists():
                self.assertNotIn(home_literal, f.read_text(encoding="utf-8"), f.name)

    def test_latency_budget(self) -> None:
        p = json.dumps(self.fx.payload(COORD, "PreToolUse", "run_command", {"CommandLine": "hyprctl monitors -j"})).encode()
        hook_argv = [sys.executable, "-I", "-B", str(HOOKS / "context_hygiene_pre.py")]
        subprocess.run(hook_argv, input=p, capture_output=True, env=self.fx.env, timeout=30)  # warm the marshal code cache
        cache = [n for n in os.listdir(self.fx.state) if n.startswith(".core-") and n.endswith(".marshal")]
        self.assertEqual(len(cache), 1, cache)
        self.assertFalse(any((HOOKS / d).exists() for d in ("__pycache__",)))

        def median_s(argv: list, feed: bytes | None) -> float:
            times = []
            for _ in range(11):
                t0 = time.perf_counter()
                subprocess.run(argv, input=feed, capture_output=True, env=self.fx.env, timeout=30)
                times.append(time.perf_counter() - t0)
            return statistics.median(times)

        hook = median_s(hook_argv, p)
        # Absolute wall-clock inflates under the suite's own subprocess churn and laptop
        # thermal load, so bound the hook's OVERHEAD above a same-run bare-interpreter
        # baseline (both scale together with host speed). The gate must stay fast no
        # matter how busy the host is; the absolute cap still catches a genuinely slow hook.
        bare = median_s([sys.executable, "-I", "-B", "-c", "pass"], None)
        self.assertLess(hook - bare, 0.025, (hook, bare))
        self.assertLess(hook, 0.060, hook)


if __name__ == "__main__":
    unittest.main()
