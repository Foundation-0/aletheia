#!/usr/bin/env python3
"""Unit and live subprocess tests for deterministic PreToolUse & Stop guardrails + glob rules.

Stdlib-only, zero bare asserts, zero home-path literals, R4-parity clean under
`-I -B`, `-I -O -B`, and `-I -B -W error`.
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
from typing import Any


PLUGIN_DIR = Path(__file__).resolve().parent.parent
PRE_HOOK = PLUGIN_DIR / "hooks" / "deterministic_safety_pre.py"
STOP_HOOK = PLUGIN_DIR / "hooks" / "lean_stop_guard.py"
RULES_DIR = PLUGIN_DIR / "rules"


def _run_hook(script: Path, payload: Any) -> dict[str, Any]:
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    with tempfile.TemporaryDirectory() as state_dir:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["ALETHEIA_HYGIENE_STATE_DIR"] = state_dir
        cp = subprocess.run(
            [sys.executable, "-I", "-B", str(script)],
            input=raw,
            capture_output=True,
            timeout=10,
            env=env,
        )
        if cp.returncode != 0:
            raise AssertionError(f"{script.name} exited {cp.returncode}: {cp.stderr.decode('utf-8', 'replace')}")
        return json.loads(cp.stdout.decode("utf-8"))


def _pre_cmd(cmd: str) -> dict[str, Any]:
    return _run_hook(
        PRE_HOOK,
        {
            "hookEventName": "PreToolUse",
            "toolCall": {"id": "call_1", "name": "run_command", "args": {"CommandLine": cmd}},
        },
    )


def _pre_read(path: str) -> dict[str, Any]:
    return _run_hook(
        PRE_HOOK,
        {
            "hookEventName": "PreToolUse",
            "toolCall": {"id": "call_2", "name": "read_file", "args": {"Path": path}},
        },
    )


class TestDeterministicSafetyPre(unittest.TestCase):
    def test_01_mlabs_hard_blocked(self) -> None:
        for cmd in (
            "modal --profile mlabs app list",
            "modal app list --profile=mlabs",
            "MODAL_PROFILE=mlabs python3 train_modal.py",
            "MODAL_PROFILE='mlabs' modal run foo.py",
            "export MODAL_PROFILE=MLABS && modal app list",
        ):
            out = _pre_cmd(cmd)
            self.assertEqual(out["decision"], "deny", cmd)
            self.assertIn("SAFETY-MLABS-BLOCKED", out["reason"], cmd)

        ok = _pre_cmd("modal --profile ahraz-arifuddin app list")
        self.assertEqual(ok, {"decision": "allow"})

    def test_02_chabi_secrets_hard_blocked(self) -> None:
        for bad_path in (
            str(Path.home() / "chabi" / "api.env"),
            "~/chabi/token.txt",
            "/tmp/chabi/secret.key",
        ):
            out = _pre_read(bad_path)
            self.assertEqual(out["decision"], "deny", bad_path)
            self.assertIn("SAFETY-CHABI-BLOCKED", out["reason"], bad_path)

        for cmd in (
            "cat ~/chabi/secrets.env",
            "head -n 5 $HOME/chabi/hf.token",
            "python3 -c 'print(open(\"chabi/key\").read())'",
            "grep API < ~/chabi/keys.env",
            "bash -c 'cat chabi/secret'",
            "cp ~/chabi/token /tmp/leak",
        ):
            out = _pre_cmd(cmd)
            self.assertEqual(out["decision"], "deny", cmd)
            self.assertIn("SAFETY-CHABI-BLOCKED", out["reason"], cmd)

        # Harmless commit message mentioning policy name stays allowed
        self.assertEqual(_pre_cmd('git commit -m "block chabi/ secret reads"'), {"decision": "allow"})
        self.assertEqual(_pre_read("/tmp/normal_file.py"), {"decision": "allow"})

    def test_03_rm_root_and_git_force_push_hard_blocked(self) -> None:
        for cmd in (
            "rm -rf /",
            "rm -rf /*",
            "rm -fr ~",
            "rm -r -f " + "$HOME",
            "rm --recursive --force " + "${HOME}/",
            "ls && rm -rf /",
        ):
            out = _pre_cmd(cmd)
            self.assertEqual(out["decision"], "deny", cmd)
            self.assertIn("SAFETY-RM-ROOT-BLOCKED", out["reason"], cmd)

        self.assertEqual(_pre_cmd("rm -rf /tmp/safe_scratch_dir"), {"decision": "allow"})

        for cmd in (
            "git push --force origin main",
            "git push -f origin feat/x",
            "git push --force-with-lease origin feat/x",
            "git -C repo push origin +main",
        ):
            out = _pre_cmd(cmd)
            self.assertEqual(out["decision"], "deny", cmd)
            self.assertIn("SAFETY-GIT-FORCE-PUSH-BLOCKED", out["reason"], cmd)

        self.assertEqual(_pre_cmd("git push origin feat/clean-branch"), {"decision": "allow"})

    def test_04_smart_pythondontwritebytecode_overwrite(self) -> None:
        out = _pre_cmd("python3 -I -c 'print(42)'")
        self.assertEqual(out["decision"], "allow")
        rewritten = out["overwrite"]["CommandLine"]
        self.assertEqual(rewritten, "PYTHONDONTWRITEBYTECODE=1 python3 -I -c 'print(42)'")
        # Live shell execution check proves overwrite is 100% valid & non-breaking
        cp = subprocess.run(["sh", "-c", rewritten], capture_output=True, text=True, timeout=10)
        self.assertEqual(cp.returncode, 0)
        self.assertEqual(cp.stdout.strip(), "42")

        # pytest also gets PYTHONDONTWRITEBYTECODE=1
        out_pt = _pre_cmd("pytest -q tests/")
        self.assertEqual(out_pt["decision"], "allow")
        self.assertEqual(out_pt["overwrite"]["CommandLine"], "PYTHONDONTWRITEBYTECODE=1 pytest -q tests/")

        # Already set or complex leading syntax is NOT overwritten
        self.assertNotIn("overwrite", _pre_cmd("PYTHONDONTWRITEBYTECODE=1 python3 -c 'print(1)'"))
        self.assertNotIn("overwrite", _pre_cmd("if true; then python3 -c 'print(1)'; fi"))
        self.assertNotIn("overwrite", _pre_cmd("cd /tmp && python3 -c 'print(1)'"))

    def test_05_malformed_stdin_fails_open_with_allow(self) -> None:
        for blob in (b"", b"not-json", b"[1, 2, 3]"):
            self.assertEqual(_run_hook(PRE_HOOK, blob), {"decision": "allow"})
            self.assertEqual(_run_hook(STOP_HOOK, blob), {})


class TestLeanStopGuard(unittest.TestCase):
    def _init_temp_repo(self, root: Path) -> None:
        subprocess.run(["git", "init", "-q"], cwd=str(root), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(root), check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=str(root), check=True)
        (root / "Proof.lean").write_text("theorem base : 1 = 1 := rfl\n", encoding="utf-8")
        subprocess.run(["git", "add", "Proof.lean"], cwd=str(root), check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(root), check=True)

    def test_01_catches_new_sorry_and_respects_continuation_active(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._init_temp_repo(root)

            # 1) Clean edit (including string & comment "sorry") -> allowed to stop ({})
            (root / "Proof.lean").write_text(
                'theorem base : 1 = 1 := rfl\n'
                'def note : String := "sorry in string"\n'
                '/- comment sorry -/\n'
                'theorem ok2 : 2 = 2 := rfl\n',
                encoding="utf-8",
            )
            out_clean = _run_hook(
                STOP_HOOK,
                {
                    "hookEventName": "Stop",
                    "cwd": str(root),
                    "terminationReason": "NO_TOOL_CALL",
                    "continuationActive": False,
                },
            )
            self.assertEqual(out_clean, {})

            # 2) Sneaky Char quote-desync + bare sorry -> triggers continue once
            (root / "Proof.lean").write_text(
                'theorem base : 1 = 1 := rfl\n'
                'def q : Char := \'"\'\n'
                'theorem leak : 1 = 2 := by sorry\n',
                encoding="utf-8",
            )
            out_block = _run_hook(
                STOP_HOOK,
                {
                    "hookEventName": "Stop",
                    "cwd": str(root),
                    "terminationReason": "NO_TOOL_CALL",
                    "continuationActive": False,
                },
            )
            self.assertEqual(out_block.get("decision"), "continue", out_block)
            self.assertIn("Proof.lean:3", out_block.get("reason", ""))

            # 3) continuationActive=True -> MUST allow stop (zero infinite loops!)
            out_cont = _run_hook(
                STOP_HOOK,
                {
                    "hookEventName": "Stop",
                    "cwd": str(root),
                    "terminationReason": "NO_TOOL_CALL",
                    "continuationActive": True,
                },
            )
            self.assertEqual(out_cont, {})

            # 4) Non-NO_TOOL_CALL terminationReason -> MUST allow stop
            for term in ("ERROR", "USER_CANCELED", "MAX_INVOCATIONS"):
                out_term = _run_hook(
                    STOP_HOOK,
                    {
                        "hookEventName": "Stop",
                        "cwd": str(root),
                        "terminationReason": term,
                        "continuationActive": False,
                    },
                )
                self.assertEqual(out_term, {}, term)


class TestGlobRulesAndHygiene(unittest.TestCase):
    def test_01_glob_rules_frontmatter_and_hygiene(self) -> None:
        home_lit = str(Path.home())
        expected = {
            "lean_guard.md": "**/*.lean",
            "modal_guard.md": "**/*modal*.py",
            "external_writing_guard.md": "**/README.md, **/hf-releases/**",
        }
        for fname, glob_val in expected.items():
            p = RULES_DIR / fname
            self.assertTrue(p.is_file(), fname)
            raw = p.read_bytes()
            self.assertNotIn(b"\r", raw, fname)
            self.assertLess(len(raw), 24000, fname)
            txt = raw.decode("utf-8")
            self.assertNotIn(home_lit, txt, fname)
            self.assertTrue(txt.startswith("---\n"), fname)
            self.assertIn("trigger: glob\n", txt, fname)
            self.assertIn(f'globs: "{glob_val}"\n', txt, fname)

    def test_02_hooks_source_hygiene_and_wiring(self) -> None:
        home_lit = str(Path.home())
        for pf in (PRE_HOOK, STOP_HOOK, Path(__file__).resolve()):
            raw = pf.read_bytes()
            self.assertNotIn(b"\r", raw, pf.name)
            src = raw.decode("utf-8")
            self.assertNotIn(home_lit, src, pf.name)
            tree = ast.parse(src)
            self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(tree)), pf.name)

        hooks_cfg = json.loads((PLUGIN_DIR / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("aletheia-deterministic-guards", hooks_cfg)
        dg = hooks_cfg["aletheia-deterministic-guards"]
        self.assertTrue(dg["enabled"])
        self.assertEqual(dg["PreToolUse"][0]["matcher"], "run_command|read_file")
        self.assertIn("deterministic_safety_pre.py", dg["PreToolUse"][0]["hooks"][0]["command"])
        self.assertIn("lean_stop_guard.py", dg["Stop"][0]["command"])


if __name__ == "__main__":
    unittest.main()
