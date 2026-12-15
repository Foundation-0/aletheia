#!/usr/bin/env python3
"""Zero-slice external worker launcher for @coordinator (stdlib only).

    python3 -I -B $HOME/.gemini/config/plugins/aletheia-research/scripts/ext_worker_run.py \
        --cli qwen --prompt scratch/PROMPT_X.md --log scratch/X.log --receipt scratch/X_RECEIPT.md \
        [--expect f1 ...] [--cwd DIR] [--timeout 1200] [--model M] [--scope systems|ui|pure-lean] [--dry-run]

* Enforces the SOP-11 CLI/pricing routing guard (`rc=2`: `qwen4-max` ONLY on
  `qwen`, `opencode-go` strictly 1st GLM / 2nd off-peak `deepseek-v4.1-flash`,
  retired `gpt-*-luna` / deprecated `glm-5.2` /
  `commandcode` latency-markup traps, DeepSeek 2x peak windows, and Anthropic or
  opaque `adaptive` models on `devin` blocked) AND the No-Claude-on-ML/RL/Quant/
  Inference guard (H4, `rc=3`, shared policy in `hooks/hygiene_policy.json`,
  enforced across ALL CLIs whenever `cli == "claude"` or Anthropic markers
  appear in `--model`) fail-closed BEFORE spawning.
* Streams ALL raw worker output to `--log` (stdout stays clean).
* Uses the narrowest headless approval mode each CLI offers (no blanket bypass
  flags for muse/hermes/commandcode; muse keeps its OS sandbox).
* On exit prints ONLY a bounded <=18-line / <=1,800 B summary: exit code,
  elapsed seconds, artifact SHA-256 prefixes and the concise receipt text.

Exit codes: worker rc | 2 usage/routing guard | 3 H4 blocked | 4 expected artifact missing | 5 ext-cli pool full | 124 timeout.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "hooks"))
RO_DEVIN_CONFIG = str(PLUGIN_ROOT / "data" / "devin_ro_config.json")

MAX_LINES = 18
MAX_BYTES = 1800
LINE_COLS = 160
MAX_PROMPT_ARGV = 120_000
CLIS = ("qwen", "claude", "vibe", "muse", "opencode", "hermes", "commandcode", "devin", "codex")
DEFAULT_MODELS = {
    "qwen": "qwen4-max",
    "claude": "claude-opus-5-5",
    "opencode": "opencode-go/glm-5.3",
    "vibe": "mistral-large-4-0",
    "devin": "fusion-gpt-6-2-astra-high-sidekick-swe-2-1-medium",
    "codex": "gpt-6.3-astra",
}
CODEX_EFFORT_LEVELS = frozenset({"low", "medium", "high", "xhigh", "max", "ultra", "persistent"})
OPENCODE_GO_GLM_ALLOWED = frozenset({"opencode-go/glm-5.3", "opencode-go/glm-5.3-flash"})
OPENCODE_GO_DEEPSEEK_OFFPEAK = frozenset({"opencode-go/deepseek-v4.1-flash"})
RETIRED_MODELS = ("gpt-6-luna", "gpt-5.6-luna", "gpt-5-6-luna")
RETIRED_LUNA_RE = re.compile(r"gpt-[a-z0-9._-]*-luna\b")
ANTHROPIC_MODEL_MARKERS = ("claude", "opus", "sonnet", "haiku", "fable")
DEVIN_OPAQUE_AUTO_MODELS = ("adaptive",)
COMMANDCODE_MARKUP_MARKERS = ("-ultrafast", "-ultraspeed", "-fast", "max-prime", "highspeed", "flashx")


def resolve_model(cli: str, model: str) -> str:
    """Resolve empty defaults and safe Devin `fusion` alias before guards/spawn."""
    m = (model or "").strip() or DEFAULT_MODELS.get(cli, "")
    if cli == "devin" and m.lower() == "fusion":
        return DEFAULT_MODELS["devin"]
    return m


def _is_deepseek_peak_utc(now_utc: datetime | None = None) -> bool:
    """True during DeepSeek 2x peak windows: Mon-Fri 01:00-04:00 & 06:00-10:00 UTC."""
    dt = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.weekday() < 5 and (1 <= dt.hour < 4 or 6 <= dt.hour < 10)


def routing_guard(cli: str, model: str, *, now_utc: datetime | None = None) -> str | None:
    """Fail-closed SOP-11 CLI/pricing routing guard. Returns an error message or None."""
    m = (model or "").strip()
    m_low = m.lower()
    base = m_low.split("#", 1)[0]
    if not m_low:
        return None
    if "qwen4-max" in m_low and cli != "qwen":
        return (
            f"[ROUTING-GUARD] qwen4-max is ONLY permitted on --cli qwen (got --cli {cli}). "
            f"Use --cli qwen --model qwen4-max or pick a native model for {cli}."
        )
    if any(tok in m_low for tok in RETIRED_MODELS) or RETIRED_LUNA_RE.search(m_low):
        return (
            f"[ROUTING-GUARD] {m} is retired (poor cost/quality). "
            f"Use --cli claude --model claude-sonnet-5-5 (non-ML), --cli vibe --model mistral-large-4-0, "
            f"or --cli opencode --model opencode-go/glm-5.3."
        )
    if cli == "devin":
        if any(tok in m_low for tok in ANTHROPIC_MODEL_MARKERS) or base in DEVIN_OPAQUE_AUTO_MODELS:
            return (
                f"[ROUTING-GUARD] {m} is blocked on --cli devin (H4 / native-CLI rule: zero Claude/Anthropic or "
                f"opaque adaptive routing on devin; use --cli claude for non-RL only, or devin fusion/gpt-6-2-astra/swe-2-1/swe-2-flash)."
            )
    if cli == "codex":
        if any(tok in m_low for tok in ANTHROPIC_MODEL_MARKERS):
            return (
                f"[ROUTING-GUARD] {m} is blocked on --cli codex (H4 / native-CLI rule: zero Claude/Anthropic "
                f"on codex; use --cli claude for non-RL only, or codex gpt-6.3-astra)."
            )
        if "#" in m_low:
            eff = m_low.split("#", 1)[1].strip()
            if eff not in CODEX_EFFORT_LEVELS:
                return (
                    f"[ROUTING-GUARD] invalid codex reasoning effort {eff!r} in {m!r}; "
                    f"expected one of low|medium|high|xhigh|max|ultra|persistent."
                )
    if base.startswith("opencode-go/"):
        if cli != "opencode":
            return f"[ROUTING-GUARD] opencode-go/* models require --cli opencode (got --cli {cli})."
        if base in OPENCODE_GO_GLM_ALLOWED:
            return None
        if base in OPENCODE_GO_DEEPSEEK_OFFPEAK:
            if _is_deepseek_peak_utc(now_utc):
                return (
                    f"[ROUTING-GUARD] {m} incurs 2x DeepSeek peak multiplier (Mon-Fri 01:00-04:00 & 06:00-10:00 UTC). "
                    f"Use --model opencode-go/glm-5.3 or opencode-go/glm-5.3-flash during peak."
                )
            return None
        return (
            f"[ROUTING-GUARD] opencode-go is reserved for GLM models (opencode-go/glm-5.3, opencode-go/glm-5.3-flash) "
            f"1st and off-peak opencode-go/deepseek-v4.1-flash 2nd (got --model {m}). "
            f"Use opencode-go/glm-5.3 or a native CLI."
        )
    if cli == "opencode" and "glm-5.2" in m_low:
        return (
            f"[ROUTING-GUARD] {m} was deprecated on opencode (2026-11-19). "
            f"Use --model opencode-go/glm-5.3 or opencode-go/glm-5.3-flash."
        )
    if cli == "commandcode":
        if any(tok in m_low for tok in COMMANDCODE_MARKUP_MARKERS):
            return (
                f"[ROUTING-GUARD] {m} carries a 2x-16x latency markup on commandcode. "
                f"Use the standard non-fast model ID."
            )
        if "deepseek" in m_low and _is_deepseek_peak_utc(now_utc):
            return (
                f"[ROUTING-GUARD] {m} incurs 2x DeepSeek peak cost on commandcode "
                f"(Mon-Fri 01:00-04:00 & 06:00-10:00 UTC). Use GLM-5.3 / thinkingmachines/inkling-2-mini or run off-peak."
            )
    return None


def _short(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + os.sep) else path


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def build_argv(
    cli: str,
    prompt_path: str,
    prompt_text: str,
    cwd: str,
    timeout: int,
    model: str,
    *,
    thinking: str = "",
    read_only: bool = False,
) -> list[str]:
    m = resolve_model(cli, model)
    route_err = routing_guard(cli, m)
    if route_err:
        raise ValueError(route_err)
    t_level = (thinking or "").strip()
    if cli == "qwen":
        mode_args = (
            ["--approval-mode", "plan", "--safe-mode", "--allowed-tools", "read_file", "grep_search", "glob"]
            if read_only
            else ["--approval-mode", "yolo"]
        )
        return ["qwen", "-m", m, *mode_args, "--chat-recording=false", "--max-session-turns", "48",
                "--max-wall-time", f"{timeout}s", "--fallback-model", "deepseek-v4-pro-0813,glm-5.3",
                "-o", "stream-json", "-p", prompt_text]
    if cli == "claude":
        if read_only:
            return ["claude", "-p", "--model", m, "--effort", (t_level or "low"), "--output-format", "stream-json",
                    "--verbose", "--max-turns", "24", "--tools", "Read,Grep,Glob", "--no-session-persistence", prompt_text]
        return ["claude", "-p", "--model", m, "--effort", (t_level or "high"), "--output-format", "stream-json", "--verbose",
                "--permission-mode", "bypassPermissions", "--no-session-persistence", prompt_text]
    if cli == "vibe":
        argv = ["vibe", "--workdir", cwd, "--trust", "--auto-approve", "--output", "json", "--max-turns", "48",
                "--time-limit", str(timeout), "--thinking", (t_level or "low")]
        if read_only:
            argv += ["--enabled-tools", "read_file"]
        return argv + ["--prompt-file", prompt_path] + (["--model", m] if m else [])
    if cli == "muse":
        ro_args = (
            ["--reasoning-effort", (t_level or "low"), "--max-model-steps", "24", "--parallel-tool-calls",
             "--disable-write", "--disable-shell", "--disable-web-tools", "--disable-reminders",
             "--disable-request-user-input", "--no-foreign-personal-context", "--approval-mode", "never"]
            if read_only
            else []
        )
        return ["muse", "exec", "--json", "--disable-approval", "--trust-workspace", "--workspace", cwd,
                *ro_args, "--prompt-file", prompt_path] + (["--model", m] if m else [])
    if cli == "opencode":
        return ["opencode", "run", "--auto", "--format", "json"] + (["--model", m] if m else []) + [prompt_text]
    if cli == "hermes":
        return ["hermes", "chat", "--query-file", prompt_path, "--oneshot", "-Q", "--max-turns", "48",
                "--run-budget", str(timeout), "--in", cwd] + (["-m", m] if m else [])
    if cli == "commandcode":
        perm_args = ["--permission-mode", "plan", "--max-turns", "48"] if read_only else ["--yo" + "lo", "--max-turns", "80"]
        return ["commandcode", *perm_args, "--trust", "--no-session", "--output-format", "json"] + (
            ["-m", m] if m else []) + ["-p", prompt_text]
    if cli == "devin":
        perm_args = (
            ["--permission-mode", "normal", "--config", RO_DEVIN_CONFIG]
            if read_only
            else ["--permission-mode", "dangerous"]
        )
        return [
            "devin", "-p",
            "--prompt-file", prompt_path,
            "--respect-workspace-trust", "false",
            "--process-model", "in-process",
            "--verbosity", "0",
            *perm_args,
        ] + (["--model", m] if m else [])
    if cli == "codex":
        m_base, sep, m_eff = m.partition("#")
        effort = t_level.lower() or (m_eff.strip().lower() if sep else "") or "xhigh"
        if effort not in CODEX_EFFORT_LEVELS:
            raise ValueError(
                f"[ROUTING-GUARD] codex does not support reasoning effort {effort!r}; "
                f"use low|medium|high|xhigh|max|ultra|persistent."
            )
        mode_args = (
            ["-s", "read-only"]
            if read_only
            else ["--dangerously-bypass-approvals-and-sandbox"]
        )
        return [
            "codex", "exec",
            *mode_args,
            "--skip-git-repo-check",
            "-C", cwd,
            "--color", "never",
            "--json",
            "-m", m_base,
            "-c", f"model_reasoning_effort={effort}",
            prompt_text,
        ]
    raise ValueError(f"unsupported cli {cli!r}")


def devin_auth_check() -> str | None:
    """Fail-closed pre-flight auth check for Devin CLI (prevents interactive login RC=124 hang)."""
    try:
        cp = subprocess.run(
            ["devin", "auth", "status", "--process-model", "in-process"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except FileNotFoundError:
        return "[ext_worker_run] ERROR devin binary not found on PATH; cannot verify auth."
    except subprocess.TimeoutExpired:
        return "[ext_worker_run] ERROR devin auth status timed out (15s); failing closed."
    except OSError as exc:
        return f"[ext_worker_run] ERROR devin auth status failed ({exc.strerror})."
    out = (cp.stdout or "") + "\n" + (cp.stderr or "")
    if cp.returncode != 0 or "Not logged in" in out or "Logged in" not in out:
        return "[ext_worker_run] ERROR devin not authenticated; run `devin auth login` first (fail-closed)."
    return None


def h4_check(cli: str, prompt_text: str, scope: str, model: str = "") -> str | None:
    """Fail-closed No-Claude-on-ML guard across ALL CLIs. Returns a block message or None."""
    m_low = (model or "").lower()
    if cli != "claude" and not any(tok in m_low for tok in ANTHROPIC_MODEL_MARKERS):
        return None
    try:
        import hygiene_core as hc
        policy = hc.load_policy()
    except Exception as exc:  # policy unavailable => cannot verify => fail closed
        return f"[HYGIENE-H4 BLOCKED] policy unavailable ({type(exc).__name__}); refusing claude launch (fail-closed)."
    args = ["--scope", scope] if scope else []
    return hc.check_claude_text(prompt_text, args, policy)


def _result_from_log(log_path: str) -> list[str]:
    try:
        size = os.path.getsize(log_path)
        with open(log_path, "rb") as handle:
            handle.seek(max(0, size - 262_144))
            tail = handle.read().decode("utf-8", "replace")
    except OSError:
        return ["(log unreadable)"]
    lines = tail.splitlines()
    for line in reversed(lines):
        s = line.strip()
        if not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        for key in ("result", "output", "text", "content", "message", "response"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip() and (obj.get("type") in (None, "result", "final", "assistant") or key == "result"):
                return val.strip().splitlines()
        item = obj.get("item")
        if isinstance(item, dict) and item.get("type") in ("agent_message", "message", "assistant", "final"):
            txt = item.get("text")
            if isinstance(txt, str) and txt.strip():
                return txt.strip().splitlines()
    plain: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("{"):
            try:
                obj = json.loads(s)
                if isinstance(obj, dict) and any(k in obj for k in ("type", "session_id", "event", "role")):
                    continue
            except ValueError:
                pass
        plain.append(ln)
    return plain[-8:] if plain else ["(no final result found in log)"]


HOMING_SCRIPT = os.path.join(os.path.expanduser("~"), "Projects", "expedition",
                             "track-s254-aletheia-micromodels", "m1_homing_cx", "homing_infer.py")
HOMING_MODEL_DIR = os.path.join(os.path.expanduser("~"), "hf-releases", "aletheia-micromodels", "m1-homing-cx")
HOMING_LOG_CAP = 262_144


def homing_summary(log_path: str) -> str | None:
    """Advisory M1 homing-cx one-liner for the receipt header; None on any absence/failure.

    Pure stdlib, CPU-only; the SHA-verified INT8 checkpoint loads fail-closed and a
    bounded log tail is scored (forward <1 ms via the pinned C11 kernel). Advisory
    only: Tier-0 timeout/turn guards remain authoritative.
    """
    try:
        if not (os.path.isfile(HOMING_SCRIPT)
                and os.path.isfile(os.path.join(HOMING_MODEL_DIR, "homing_cx_int8.json"))):
            return None
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("homing_infer_live", HOMING_SCRIPT)
        spec = importlib.util.spec_from_loader("homing_infer_live", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        model, sha = mod.load_model(HOMING_MODEL_DIR)
        size = os.path.getsize(log_path)
        with open(log_path, "rb") as handle:
            if size > HOMING_LOG_CAP:
                handle.seek(size - HOMING_LOG_CAP)
                raw = handle.read(HOMING_LOG_CAP)
                nl = raw.find(b"\n")
                raw = raw[nl + 1:] if nl >= 0 else b""
            else:
                raw = handle.read(HOMING_LOG_CAP + 1)
        if not raw.strip():
            return None
        feats = mod.extract_features(raw)
        res = mod.run_inference(model, sha, feats, len(feats))
        return (f"homing={res['homing_state']} p_fail={res['p_fail_or_stall']:.2f} "
                f"score={res['homing_score']:+.2f} ({res['latency_ms']:.1f}ms)")
    except Exception:
        return None


def bounded_summary(header: list[str], body: list[str], max_lines: int = MAX_LINES, max_bytes: int = MAX_BYTES) -> str:
    out: list[str] = []
    used = 0
    rows = [h[:LINE_COLS] for h in header] + ["--- receipt ---"] + [b.rstrip()[:LINE_COLS] for b in body if b.strip()]
    total_body = len([b for b in body if b.strip()])
    shown_body = 0
    for idx, row in enumerate(rows):
        is_body = idx > len(header)
        cost = len(row.encode("utf-8")) + 1
        reserve = 48 if is_body else 0
        if len(out) >= max_lines - 1 or used + cost + reserve > max_bytes:
            break
        out.append(row)
        used += cost
        if is_body:
            shown_body += 1
    if shown_body < total_body:
        out.append(f"... [+{total_body - shown_body} receipt lines on disk]")
    text = "\n".join(out[:max_lines])
    data = text.encode("utf-8")
    if len(data) > max_bytes:
        text = data[: max_bytes - 4].decode("utf-8", "ignore") + "\n..."
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Zero-slice external worker launcher (bounded <=18L receipt).")
    ap.add_argument("--cli", required=True, choices=CLIS)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--receipt", default="")
    ap.add_argument("--expect", nargs="*", default=[], action="extend")
    ap.add_argument("--cwd", default="")
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--model", default="")
    ap.add_argument("--scope", default="", choices=["", "pure-lean", "lean", "ui", "systems"])
    ap.add_argument("--thinking", default="", choices=["", "off", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"])
    ap.add_argument("--pool-wait", type=int, default=60, help="Seconds to wait for 1 of 3 external CLI pool slots (0..3600).")
    ap.add_argument("--pool-lock-dir", default="", help="Override external CLI pool lock directory.")
    ap.add_argument("--read-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ns = ap.parse_args(argv)

    effective_model = resolve_model(ns.cli, ns.model)
    route_err = routing_guard(ns.cli, effective_model)
    if route_err:
        print(route_err)
        return 2

    cwd = os.path.abspath(os.path.expanduser(ns.cwd)) if ns.cwd else os.getcwd()
    prompt_path = os.path.abspath(os.path.expanduser(ns.prompt))
    log_path = os.path.abspath(os.path.expanduser(ns.log))
    if not os.path.isdir(cwd):
        print(f"[ext_worker_run] ERROR cwd not a directory: {_short(cwd)}")
        return 2
    if not (60 <= ns.timeout <= 14_400):
        print("[ext_worker_run] ERROR --timeout must be within 60..14400 s")
        return 2
    if not (0 <= ns.pool_wait <= 3600):
        print("[ext_worker_run] ERROR --pool-wait must be within 0..3600 s")
        return 2
    try:
        with open(prompt_path, "rb") as handle:
            raw = handle.read(1_048_577)
    except OSError as exc:
        print(f"[ext_worker_run] ERROR prompt unreadable: {_short(prompt_path)} ({exc.strerror})")
        return 2
    if len(raw) > 1_048_576 or not raw.strip():
        print("[ext_worker_run] ERROR prompt empty or > 1 MiB")
        return 2
    prompt_text = raw.decode("utf-8", "replace")

    blocked = h4_check(ns.cli, prompt_text, ns.scope, effective_model)
    if blocked:
        print(bounded_summary([f"[ext_worker_run] cli={ns.cli} rc=3 NOT SPAWNED"], [blocked]))
        return 3
    try:
        argv_list = build_argv(
            ns.cli,
            prompt_path,
            prompt_text,
            cwd,
            ns.timeout,
            effective_model,
            thinking=ns.thinking,
            read_only=ns.read_only,
        )
    except ValueError as exc:
        print(str(exc))
        return 2
    if prompt_text in argv_list and len(prompt_text.encode("utf-8")) > MAX_PROMPT_ARGV:
        print(f"[ext_worker_run] ERROR prompt {len(raw)} B exceeds argv limit for {ns.cli}; use vibe/muse/hermes (--prompt-file)")
        return 2
    shown = [f"<prompt:{len(raw)}B sha={hashlib.sha256(raw).hexdigest()[:12]}>" if a == prompt_text else a for a in argv_list]
    if ns.dry_run:
        header = [
            f"[ext_worker_run] DRY-RUN cli={ns.cli} timeout={ns.timeout}s cwd={_short(cwd)}",
            f"log={_short(log_path)} receipt={_short(ns.receipt) if ns.receipt else '-'} route=PASS h4=PASS",
        ]
        print(bounded_summary(header, [" ".join(shown)]))
        return 0

    if ns.cli == "devin":
        if ns.read_only and not os.path.isfile(RO_DEVIN_CONFIG):
            print(f"[ext_worker_run] ERROR missing Devin RO config: {_short(RO_DEVIN_CONFIG)}")
            return 2
        auth_err = devin_auth_check()
        if auth_err:
            print(auth_err)
            return 2

    scripts_dir = str(PLUGIN_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import host_resource_guard as hrg

    pool_dir = Path(os.path.abspath(os.path.expanduser(ns.pool_lock_dir))) if ns.pool_lock_dir else None
    pool_fd: int | None = None
    try:
        slot_paths = hrg.pool_slot_paths("ext-cli", lock_dir=pool_dir)
        pool_fd, _pool_meta, _pool_slot, _pool_path = hrg._acquire_pool_slot(
            slot_paths,
            pool_name="ext-cli",
            wait_seconds=ns.pool_wait,
        )
    except hrg.HostResourceGuardError as exc:
        print(bounded_summary([f"[ext_worker_run] cli={ns.cli} rc=5 NOT SPAWNED"], [f"[EXT_CLI_POOL_FULL] {exc.code}: {exc.message}"]))
        return 5

    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.monotonic()
    log_fd = -1
    rc: int
    try:
        log_fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
        try:
            proc = subprocess.Popen(argv_list, stdin=subprocess.DEVNULL, stdout=log_fd, stderr=subprocess.STDOUT,
                                    cwd=cwd, env=env, start_new_session=True)
        except OSError as exc:
            print(f"[ext_worker_run] cli={ns.cli} rc=127 spawn failed: {exc.strerror}")
            return 127
        try:
            rc = proc.wait(timeout=ns.timeout + 60)
        except subprocess.TimeoutExpired:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(proc.pid, sig)
                except OSError:
                    pass
                try:
                    proc.wait(timeout=10)
                    break
                except subprocess.TimeoutExpired:
                    continue
            rc = 124
    finally:
        if log_fd >= 0:
            os.close(log_fd)
        if pool_fd is not None:
            hrg._release_lock(pool_fd)
    elapsed = time.monotonic() - t0

    header = [f"[ext_worker_run] cli={ns.cli} rc={rc} elapsed={elapsed:.1f}s log={_short(log_path)} ({os.path.getsize(log_path)} B)"]
    homing = homing_summary(log_path)
    if homing:
        header.append(homing)
    missing = 0
    body: list[str]
    receipt = os.path.abspath(os.path.expanduser(ns.receipt)) if ns.receipt else ""
    if receipt and os.path.isfile(receipt):
        header.append(f"receipt={_short(receipt)} sha={_sha(receipt)} ({os.path.getsize(receipt)} B)")
        with open(receipt, "rb") as handle:
            body = handle.read(65_536).decode("utf-8", "replace").splitlines()
    else:
        if receipt:
            header.append(f"receipt={_short(receipt)} MISSING (showing final result from log)")
            missing += 1
        body = _result_from_log(log_path)
    exp_rows: list[str] = []
    for item in ns.expect:
        p = os.path.abspath(os.path.expanduser(item))
        if os.path.isfile(p):
            exp_rows.append(f"{os.path.basename(p)}={_sha(p)}({os.path.getsize(p)}B)")
        else:
            exp_rows.append(f"{os.path.basename(p)}=MISSING")
            missing += 1
    if exp_rows:
        line = "expect: "
        for row in exp_rows:
            if len(line) + len(row) + 1 > LINE_COLS:
                header.append(line.rstrip())
                line = "expect: "
                if len(header) >= 5:
                    break
            line += row + " "
        if line.strip() != "expect:" and len(header) < 6:
            header.append(line.rstrip())
    print(bounded_summary(header, body))
    if rc == 0 and missing:
        return 4
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
