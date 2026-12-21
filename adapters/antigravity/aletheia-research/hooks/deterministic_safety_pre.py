#!/usr/bin/env python3
"""Deterministic PreToolUse safety guardrail for `aletheia-research`.

Enforces zero-token deterministic hard-blocks (`decision: "deny"`) on:
  1. Modal `mlabs` profile usage (`--profile mlabs`, `--profile=mlabs`, `MODAL_PROFILE=mlabs`).
  2. Direct shell/file reads or exfiltration of `chabi/` secret files.
  3. Catastrophic `rm -rf` root/home wipes (`/`, `/*`, `~`, `$HOME`, `..`).
  4. Force pushes (`git push --force`, `-f`, `--force-with-lease`, `+main`/`+master`).

And safe, non-breaking `overwrite` on simple Python/pytest commands to prepend
`PYTHONDONTWRITEBYTECODE=1 ` when absent.

Stdlib-only, zero bare asserts, zero home-path literals, LF-only. Always emits an
explicit decision (`allow` or `deny`; never `{}` which AGY treats as deny) and
fails open on any internal error.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import sys
import time
from typing import Any


_MLABS_RE = re.compile(
    r"(?:--profile(?:\s+|=)|MODAL_PROFILE\s*=\s*)[\"']?mlabs(?:\b|[\"'])",
    re.IGNORECASE,
)

_CHABI_PATH_TOKEN_RE = re.compile(
    r"(?:^|[/:~]|^\$HOME/|^\$\{HOME\}/)chabi(?:/|$)",
    re.IGNORECASE,
)

_CHABI_REDIR_RE = re.compile(
    r"<\s*[\"']?(?:[^\s\"']*/)?chabi(?:/|\b)",
    re.IGNORECASE,
)

_SIMPLE_PYTHON_START_RE = re.compile(
    r"^(?:(?:/usr/bin/|/usr/local/bin/)?python3?|pytest)\s+"
)

_GIT_PROTECTED_PLUS_RE = re.compile(r"^\+(?:main|master|HEAD:main|HEAD:master|refs/heads/(?:main|master))$")

_DANGEROUS_RM_TARGETS = frozenset({
    "/",
    "/*",
    "/.",
    "~",
    "~/",
    "~/*",
    "$HOME",
    "$HOME/",
    "$HOME/*",
    "${HOME}",
    "${HOME}/",
    "${HOME}/*",
    "..",
    "../",
    "/*",
})

_NON_READ_SHELL_VERBS = frozenset({"echo", "printf", "true", "false"})


def _log_error(msg: str) -> None:
    try:
        d = os.environ.get("ALETHEIA_HYGIENE_STATE_DIR", "").strip() or os.path.expanduser("~/.cache/aletheia-hygiene")
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(os.path.join(d, "hook_errors.log"), "a", encoding="utf-8") as handle:
            handle.write(time.strftime("%Y-%m-%dT%H:%M:%S") + " deterministic_safety_pre: " + msg + "\n")
    except BaseException:
        pass


def _split_shell_segments(cmd: str) -> list[list[str]]:
    """Split a shell command string into token lists per `;`, `&&`, `||`, `|`, or newline segment."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";|&")
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        # Fallback for unclosed quotes: whitespace split so safety checks still inspect raw tokens
        tokens = cmd.split()

    segments: list[list[str]] = []
    cur: list[str] = []
    for tok in tokens:
        if tok in (";", "|", "||", "&&", "&", "\n") or all(c in ";|&" for c in tok):
            if cur:
                segments.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        segments.append(cur)
    return segments


def _strip_leading_env_and_wrappers(seg: list[str]) -> tuple[list[str], list[str]]:
    env_assigns: list[str] = []
    idx = 0
    while idx < len(seg):
        tok = seg[idx]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tok):
            env_assigns.append(tok)
            idx += 1
            continue
        if tok in ("env", "sudo", "command", "nohup", "time") and idx + 1 < len(seg):
            idx += 1
            continue
        break
    return env_assigns, seg[idx:]


def _check_rm_catastrophic(rest: list[str]) -> str | None:
    if not rest:
        return None
    verb = os.path.basename(rest[0])
    if verb != "rm":
        return None
    recursive = False
    force = False
    targets: list[str] = []
    end_opts = False
    for tok in rest[1:]:
        if not end_opts and tok == "--":
            end_opts = True
            continue
        if not end_opts and tok.startswith("--"):
            if tok == "--recursive":
                recursive = True
            elif tok == "--force":
                force = True
            continue
        if not end_opts and tok.startswith("-") and len(tok) > 1:
            flags = tok[1:]
            if "r" in flags or "R" in flags:
                recursive = True
            if "f" in flags:
                force = True
            continue
        targets.append(tok)
    if not recursive:
        return None
    home_str = str(Path.home())
    for tgt in targets:
        norm = tgt.rstrip("/") if tgt not in ("/", "/*") else tgt
        if tgt in _DANGEROUS_RM_TARGETS or norm in ("", "/", "~", "$HOME", "${HOME}", home_str):
            mode = "rm -rf" if force else "rm -r"
            return (
                f"[SAFETY-RM-ROOT-BLOCKED] Deterministic PreToolUse block: catastrophic `{mode}` "
                f"targeting `{tgt}` is forbidden."
            )
    return None


def _check_git_force_push(rest: list[str]) -> str | None:
    if not rest:
        return None
    verb = os.path.basename(rest[0])
    if verb != "git":
        return None
    # Walk past global git flags like -C <dir>, -c k=v, --git-dir <d>
    idx = 1
    subcmd = None
    while idx < len(rest):
        tok = rest[idx]
        if tok in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            idx += 2
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        subcmd = tok
        idx += 1
        break
    if subcmd != "push":
        return None
    for tok in rest[idx:]:
        if tok in ("-f", "--force", "--force-with-lease", "--force-if-includes") or tok.startswith("--force-with-lease="):
            return (
                f"[SAFETY-GIT-FORCE-PUSH-BLOCKED] Deterministic PreToolUse block: `git push {tok}` "
                "is forbidden. Use non-force push or open a new branch/commit."
            )
        if _GIT_PROTECTED_PLUS_RE.fullmatch(tok):
            return (
                f"[SAFETY-GIT-FORCE-PUSH-BLOCKED] Deterministic PreToolUse block: force refspec "
                f"`git push ... {tok}` is forbidden."
            )
    return None


def _check_chabi_command(cmd: str, segments: list[list[str]]) -> str | None:
    if _CHABI_REDIR_RE.search(cmd):
        return (
            "[SAFETY-CHABI-BLOCKED] Deterministic PreToolUse block: redirecting from `chabi/` "
            "secret files is strictly forbidden."
        )
    for seg in segments:
        env_assigns, rest = _strip_leading_env_and_wrappers(seg)
        for assign in env_assigns:
            _, _, val = assign.partition("=")
            if _CHABI_PATH_TOKEN_RE.search(val):
                return (
                    "[SAFETY-CHABI-BLOCKED] Deterministic PreToolUse block: referencing `chabi/` "
                    "secret path in environment assignment is strictly forbidden."
                )
        if not rest:
            continue
        verb = os.path.basename(rest[0])
        if verb in _NON_READ_SHELL_VERBS:
            continue
        # Allow commit messages / grep regex patterns that only mention the word, block path operands
        if verb == "git" and len(rest) >= 2 and rest[1] in ("commit", "tag", "notes"):
            continue
        # Check sub-commands inside `sh -c` / `bash -c` / `python -c`
        if verb in ("sh", "bash", "zsh", "python", "python3") and any(
            re.search(r"(?:^|[\s\"'(=:/~])chabi/", tok, re.IGNORECASE) for tok in rest[1:]
        ):
            return (
                "[SAFETY-CHABI-BLOCKED] Deterministic PreToolUse block: referencing `chabi/` "
                f"inside `{verb}` command is strictly forbidden."
            )
        for tok in rest[1:]:
            if tok.startswith("-") and "=" not in tok:
                continue
            val = tok.split("=", 1)[1] if (tok.startswith("-") and "=" in tok) else tok
            if _CHABI_PATH_TOKEN_RE.search(val):
                return (
                    "[SAFETY-CHABI-BLOCKED] Deterministic PreToolUse block: direct access to "
                    "`chabi/` secret files is strictly forbidden."
                )
    return None


def _check_read_file_chabi(args: dict[str, Any]) -> str | None:
    for key in ("Path", "path", "AbsolutePath", "file_path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            parts = Path(os.path.expandvars(val.strip())).expanduser().parts
            if any(p.lower() == "chabi" for p in parts):
                return (
                    "[SAFETY-CHABI-BLOCKED] Deterministic PreToolUse block: `read_file` on "
                    "`chabi/` secret files is strictly forbidden."
                )
    return None


def _maybe_overwrite_python_bytecode(cmd: str, cmd_key: str) -> dict[str, Any] | None:
    """Safely prepend `PYTHONDONTWRITEBYTECODE=1 ` to simple leading python/pytest commands."""
    if not cmd or "PYTHONDONTWRITEBYTECODE" in cmd:
        return None
    stripped = cmd.lstrip()
    if not _SIMPLE_PYTHON_START_RE.match(stripped):
        return None
    # Avoid rewriting multi-line commands where leading line could be part of compound script
    if "\n" in stripped:
        return None
    leading_ws = cmd[: len(cmd) - len(stripped)]
    rewritten = f"{leading_ws}PYTHONDONTWRITEBYTECODE=1 {stripped}"
    return {cmd_key: rewritten}


def decide(payload: dict[str, Any]) -> dict[str, Any]:
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "allow"}
    name = str(tool_call.get("name", "")).strip().lower()
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "allow"}

    if name == "read_file":
        reason = _check_read_file_chabi(args)
        if reason:
            return {"decision": "deny", "reason": reason}
        return {"decision": "allow"}

    if name == "run_command":
        cmd_key = "CommandLine" if "CommandLine" in args else ("commandLine" if "commandLine" in args else "CommandLine")
        cmd = args.get(cmd_key)
        if not isinstance(cmd, str) or not cmd.strip():
            return {"decision": "allow"}

        # 1) Zero-tolerance Modal mlabs block
        if _MLABS_RE.search(cmd):
            return {
                "decision": "deny",
                "reason": (
                    "[SAFETY-MLABS-BLOCKED] Deterministic PreToolUse block: Modal profile `mlabs` "
                    "is STRICTLY FORBIDDEN (Zero-Tolerance). Use `--profile ahraz-arifuddin` ONLY."
                ),
            }

        segments = _split_shell_segments(cmd)

        # 2) Direct chabi/ secret read/exfil block
        chabi_reason = _check_chabi_command(cmd, segments)
        if chabi_reason:
            return {"decision": "deny", "reason": chabi_reason}

        # 3) Catastrophic rm -rf root/home & git force-push blocks
        for seg in segments:
            _, rest = _strip_leading_env_and_wrappers(seg)
            rm_reason = _check_rm_catastrophic(rest)
            if rm_reason:
                return {"decision": "deny", "reason": rm_reason}
            gp_reason = _check_git_force_push(rest)
            if gp_reason:
                return {"decision": "deny", "reason": gp_reason}

        # 4) Safe non-breaking PYTHONDONTWRITEBYTECODE=1 overwrite on simple python/pytest invocations
        overwrite = _maybe_overwrite_python_bytecode(cmd, cmd_key)
        if overwrite:
            return {"decision": "allow", "overwrite": overwrite}

    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.read().strip()
        if not raw:
            out: dict[str, Any] = {"decision": "allow"}
        else:
            try:
                payload = json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                payload = None
            out = decide(payload) if isinstance(payload, dict) else {"decision": "allow"}
    except BaseException as exc:  # noqa: BLE001 - fail open with explicit allow
        _log_error(f"{type(exc).__name__}: {str(exc)[:200]} (fail-open)")
        out = {"decision": "allow"}
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
