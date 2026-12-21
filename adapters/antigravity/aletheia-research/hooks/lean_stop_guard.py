#!/usr/bin/env python3
"""100% loop-safe Stop hook guarding newly modified Lean 4 files against bare `sorry`/`admit`.

Contract (verified against `agy-customizations/docs/hooks.md`):
  - Checks `continuationActive` FIRST: if True, immediately allows stop (`{}`), making
    infinite loops mathematically impossible.
  - Only inspects on normal turn completion (`terminationReason == "NO_TOOL_CALL"`).
  - Scans ONLY newly added `+` diff lines in modified `.lean` files using `mcproof` PR #19
    comment/string/raw-string/guillemet/Char stripping (zero false alarms on comments/strings,
    zero bypass via `def c : Char := '"'`).
  - Fail-open: any non-git workspace, timeout, or internal error emits `{}` and exits 0.

Stdlib-only, zero bare asserts, zero home-path literals, LF-only.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


# Import Lean lexer from sibling mcp_server/security.py safely under `-I -B`
_PLUGIN_DIR = Path(__file__).resolve().parent.parent
_MCP_DIR = str(_PLUGIN_DIR / "mcp_server")
if _MCP_DIR not in sys.path:
    sys.path.insert(0, _MCP_DIR)

try:
    from security import strip_lean_comments_and_strings  # noqa: E402
except BaseException:
    def strip_lean_comments_and_strings(src: str) -> str:  # type: ignore[misc]
        return src


_SORRY_RE = re.compile(r"\b(?:sorry|admit)\b")
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def _parse_added_lines_by_file(diff_text: str) -> dict[str, set[int]]:
    """Parse `git diff --unified=0` output into {rel_path: {1-based added line numbers}}."""
    added: dict[str, set[int]] = {}
    cur_file: str | None = None
    cur_line = 0
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[6:].strip()
            continue
        if line.startswith("+++ /dev/null"):
            cur_file = None
            continue
        m_hunk = _HUNK_RE.match(line)
        if m_hunk and cur_file is not None:
            cur_line = int(m_hunk.group(1))
            continue
        if cur_file is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added.setdefault(cur_file, set()).add(cur_line)
            cur_line += 1
        elif line.startswith(" "):
            cur_line += 1
    return added


def _collect_git_roots(payload: dict[str, Any]) -> list[Path]:
    candidates: list[str] = []
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        candidates.append(cwd.strip())
    wpaths = payload.get("workspacePaths")
    if isinstance(wpaths, list):
        for p in wpaths[:4]:
            if isinstance(p, str) and p.strip():
                candidates.append(p.strip())
    roots: list[Path] = []
    seen: set[Path] = set()
    for cand in candidates:
        p = Path(cand).expanduser()
        if not p.is_dir():
            continue
        try:
            cp = subprocess.run(
                ["git", "-C", str(p), "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            if cp.returncode == 0 and cp.stdout.strip():
                r = Path(cp.stdout.strip()).resolve()
                if r not in seen:
                    seen.add(r)
                    roots.append(r)
        except (OSError, subprocess.TimeoutExpired):
            continue
    return roots


def _scan_repo_for_added_sorries(repo_root: Path) -> list[str]:
    added_map: dict[str, set[int]] = {}
    diff_flags = [
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--unified=0",
    ]
    for extra_args in (
        ["diff", *diff_flags, "--", "*.lean"],
        ["diff", "--cached", *diff_flags, "--", "*.lean"],
    ):
        try:
            cp = subprocess.run(
                ["git", "-C", str(repo_root), *extra_args],
                capture_output=True,
                text=True,
                timeout=2.0,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if cp.returncode != 0 or not cp.stdout:
            continue
        for rel, lnos in _parse_added_lines_by_file(cp.stdout).items():
            added_map.setdefault(rel, set()).update(lnos)

    # Also check newly created untracked `.lean` files (capped to keep latency < 50ms)
    try:
        cp_u = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--others", "--exclude-standard", "--", "*.lean"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if cp_u.returncode == 0 and cp_u.stdout:
            for rel in cp_u.stdout.splitlines()[:16]:
                rel = rel.strip()
                if rel:
                    added_map.setdefault(rel, set())  # empty set sentinel = scan all lines
    except (OSError, subprocess.TimeoutExpired):
        pass

    findings: list[str] = []
    for rel, lnos in sorted(added_map.items()):
        fpath = (repo_root / rel).resolve()
        try:
            fpath.relative_to(repo_root.resolve())
        except ValueError:
            continue
        if not fpath.is_file() or fpath.is_symlink():
            continue
        try:
            raw = fpath.read_bytes()
            if len(raw) > 2 * 1024 * 1024:
                continue
            src = raw.decode("utf-8", errors="replace")
        except OSError:
            continue
        stripped_lines = strip_lean_comments_and_strings(src).splitlines()
        line_iter = sorted(lnos) if lnos else list(range(1, len(stripped_lines) + 1))
        for ln in line_iter:
            if 1 <= ln <= len(stripped_lines):
                m = _SORRY_RE.search(stripped_lines[ln - 1])
                if m:
                    findings.append(f"{rel}:{ln} ({m.group(0)})")
                    if len(findings) >= 10:
                        return findings
    return findings


def decide(payload: dict[str, Any]) -> dict[str, Any]:
    # 1) Loop-safety invariant: NEVER continue twice in one turn!
    if payload.get("continuationActive") is True:
        return {}
    # 2) Only gate normal NO_TOOL_CALL completions (never block ERROR/USER_CANCELED/MAX_INVOCATIONS)
    reason_code = str(payload.get("terminationReason", "NO_TOOL_CALL"))
    if reason_code != "NO_TOOL_CALL":
        return {}

    all_findings: list[str] = []
    for root in _collect_git_roots(payload):
        all_findings.extend(_scan_repo_for_added_sorries(root))
        if len(all_findings) >= 10:
            break

    if all_findings:
        joined = ", ".join(all_findings[:10])
        return {
            "decision": "continue",
            "reason": (
                f"[LEAN-STOP-GUARD] Newly modified `.lean` lines contain bare `sorry`/`admit`: "
                f"{joined}. Close or remove every `sorry`/`admit` and re-verify (`leanchecker --fresh RC=0`) "
                "before finishing."
            ),
        }
    return {}


def main() -> int:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            out: dict[str, Any] = {}
        else:
            payload = json.loads(raw)
            out = decide(payload) if isinstance(payload, dict) else {}
    except BaseException:  # noqa: BLE001 - fail open
        out = {}
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
