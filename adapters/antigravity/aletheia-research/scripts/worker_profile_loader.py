#!/usr/bin/env python3
"""Deterministic worker profile & bounded state-card compiler for `aletheia-research`.

Implements the 2-tier persistent memory + stateless flush/reset model (`EXP-Q50`):
  1. Immutable base role profile (`profiles/<role>.md`) pinned at byte 0 for
     prompt-cache prefix stability.
  2. Optional workspace-local bounded rolling state card enforced fail-closed at
     <= 40 lines and <= 4096 UTF-8 bytes so reset state cannot silently re-bloat.
  3. Optional task-specific delta appended strictly after Tiers 1-2.

Stdlib-only, zero bare asserts, LF-only, and R4-parity safe across `-I -B`,
`-I -O -B`, and `-I -B -W error`. Never blocks on stdin unless `--hook-stdin`
is explicitly passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from typing import Any


SCHEMA_BRIEF = "aletheia.worker_profile_brief.v1"
SCHEMA_HOOK = "aletheia.worker_profile_hook.v1"

MAX_PROFILE_BYTES = 16384
MAX_STATE_CARD_LINES = 40
MAX_STATE_CARD_BYTES = 4096
MAX_TASK_BYTES = 8192
MAX_STDIN_BYTES = 65536
_READ_CHUNK_BYTES = 8192

ROLE_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
HOOK_ROLE_TAG_RE = re.compile(r"\[aletheia-role:\s*([a-z][a-z0-9-]{0,63})\s*\]")

_DISALLOWED_CONTROL_CHARS = frozenset(
    list(range(0x00, 0x09))
    + [0x0B, 0x0C]
    + list(range(0x0E, 0x20))
    + [0x7F]
)
_HIDDEN_UNICODE_CODEPOINTS = frozenset(
    {
        0x00AD,
        0x061C,
        0x200B,
        0x200C,
        0x200D,
        0x200E,
        0x200F,
        0x202A,
        0x202B,
        0x202C,
        0x202D,
        0x202E,
        0x2060,
        0x2061,
        0x2062,
        0x2063,
        0x2064,
        0x2066,
        0x2067,
        0x2068,
        0x2069,
        0xFEFF,
    }
)


class ProfileLoaderError(Exception):
    """Fail-closed domain error with stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def default_profiles_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "profiles"


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _validate_text_safety(text: str, label: str) -> None:
    if "\r" in text:
        raise ProfileLoaderError("INVALID_LINE_ENDINGS", f"{label} contains CR characters (LF-only required)")
    for idx, ch in enumerate(text):
        cp = ord(ch)
        if cp in _DISALLOWED_CONTROL_CHARS:
            raise ProfileLoaderError(
                "DISALLOWED_CONTROL_CHAR",
                f"{label} contains disallowed control character U+{cp:04X} at offset {idx}",
            )
        if cp in _HIDDEN_UNICODE_CODEPOINTS or (0xFE00 <= cp <= 0xFE0F) or (0xE0100 <= cp <= 0xE01EF) or (0xE0000 <= cp <= 0xE007F):
            raise ProfileLoaderError(
                "HIDDEN_UNICODE_REFUSED",
                f"{label} contains hidden or BiDi Unicode codepoint U+{cp:04X} at offset {idx}",
            )
        if 0xD800 <= cp <= 0xDFFF:
            raise ProfileLoaderError("LONE_SURROGATE", f"{label} contains lone surrogate U+{cp:04X}")


def _read_regular_utf8_no_symlinks(path: Path, *, max_bytes: int, label: str) -> tuple[bytes, str]:
    """Read a regular file fail-closed, refusing symlinks at leaf or any ancestor component."""
    if type(max_bytes) is not int or max_bytes < 1:
        raise ProfileLoaderError("INVALID_BYTE_CAP", f"{label} byte cap must be a positive int")
    parts = path.parts
    if not parts:
        raise ProfileLoaderError("INVALID_PATH", f"{label} path is empty")

    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    anchor = os.sep if path.is_absolute() else "."
    start_idx = 1 if path.is_absolute() else 0
    if len(parts) <= start_idx:
        raise ProfileLoaderError("INVALID_PATH", f"{label} path does not name a file: {path}")

    open_fds: list[int] = []
    try:
        try:
            cur_fd = os.open(anchor, dir_flags)
            open_fds.append(cur_fd)
            idx = start_idx
            while idx < len(parts) - 1:
                comp = parts[idx]
                if comp in ("", "."):
                    idx += 1
                    continue
                if comp == "..":
                    raise ProfileLoaderError("PATH_TRAVERSAL_REFUSED", f"{label} parent traversal '..' refused: {path}")
                cur_fd = os.open(comp, dir_flags, dir_fd=cur_fd)
                open_fds.append(cur_fd)
                idx += 1

            leaf = parts[idx]
            if leaf in ("", ".", ".."):
                raise ProfileLoaderError("INVALID_PATH", f"{label} invalid leaf component: {path}")
            leaf_fd = os.open(leaf, file_flags, dir_fd=cur_fd)
            open_fds.append(leaf_fd)
        except FileNotFoundError:
            raise ProfileLoaderError("FILE_NOT_FOUND", f"{label} does not exist: {path}") from None
        except OSError as exc:
            # Linux returns ELOOP on O_NOFOLLOW when leaf or dir is a symlink.
            import errno as _errno

            if exc.errno == _errno.ELOOP:
                raise ProfileLoaderError("SYMLINK_REFUSED", f"{label} symlink refused: {path}") from None
            raise ProfileLoaderError("IO_ERROR", f"{label} unreadable ({exc.strerror or exc}): {path}") from None

        st = os.fstat(leaf_fd)
        if not stat.S_ISREG(st.st_mode):
            raise ProfileLoaderError("NOT_REGULAR_FILE", f"{label} must be a regular file: {path}")

        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(leaf_fd, _READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ProfileLoaderError(
                    "BYTE_CAP_EXCEEDED",
                    f"{label} exceeds max {max_bytes} bytes: {path}",
                )
            chunks.append(chunk)
        raw = b"".join(chunks)
    finally:
        for fd in reversed(open_fds):
            try:
                os.close(fd)
            except OSError:
                pass

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProfileLoaderError("INVALID_UTF8", f"{label} is not valid UTF-8: {exc}") from None

    _validate_text_safety(text, label)
    return raw, text


def validate_role_name(role: Any) -> str:
    if type(role) is not str:
        raise ProfileLoaderError("INVALID_ROLE_NAME", "role must be a string")
    if not ROLE_NAME_RE.fullmatch(role) or role == "readme":
        raise ProfileLoaderError("INVALID_ROLE_NAME", f"invalid role name: {role!r}")
    return role


def list_roles(profiles_dir: Path | None = None) -> list[str]:
    pdir = default_profiles_dir() if profiles_dir is None else profiles_dir
    if not pdir.is_dir() or pdir.is_symlink():
        raise ProfileLoaderError("PROFILES_DIR_INVALID", f"profiles directory missing or symlinked: {pdir}")
    roles: list[str] = []
    for entry in sorted(pdir.iterdir(), key=lambda p: p.name):
        if entry.name == "README.md" or entry.suffix != ".md":
            continue
        stem = entry.stem
        if ROLE_NAME_RE.fullmatch(stem) and not entry.is_symlink() and entry.is_file():
            roles.append(stem)
    return roles


def resolve_state_card_path(
    *,
    role: str,
    state_card: Path | None = None,
    workspace: Path | None = None,
) -> tuple[Path | None, bool]:
    """Return `(resolved_path_or_none, explicit_required)`."""
    if state_card is not None:
        return state_card, True
    if workspace is not None:
        if workspace.is_symlink() or not workspace.is_dir():
            raise ProfileLoaderError("WORKSPACE_INVALID", f"workspace missing or symlinked: {workspace}")
        candidate = workspace / ".aletheia" / "state_cards" / f"{role}.md"
        try:
            st = os.lstat(candidate)
        except FileNotFoundError:
            return None, False
        except OSError as exc:
            raise ProfileLoaderError("IO_ERROR", f"cannot stat workspace state card {candidate}: {exc}") from None
        if stat.S_ISLNK(st.st_mode):
            raise ProfileLoaderError("SYMLINK_REFUSED", f"state card symlink refused: {candidate}")
        return candidate, True
    return None, False


def load_role_profile(role: str, *, profiles_dir: Path | None = None) -> dict[str, Any]:
    clean_role = validate_role_name(role)
    pdir = default_profiles_dir() if profiles_dir is None else profiles_dir
    if pdir.is_symlink() or not pdir.is_dir():
        raise ProfileLoaderError("PROFILES_DIR_INVALID", f"profiles directory invalid: {pdir}")

    available = list_roles(pdir)
    if clean_role not in available:
        raise ProfileLoaderError(
            "UNKNOWN_ROLE",
            f"unknown role {clean_role!r}; available: {', '.join(available)}",
        )
    profile_path = pdir / f"{clean_role}.md"
    raw, text = _read_regular_utf8_no_symlinks(
        profile_path,
        max_bytes=MAX_PROFILE_BYTES,
        label=f"role profile ({clean_role})",
    )
    stripped = text.strip()
    if not stripped:
        raise ProfileLoaderError("EMPTY_PROFILE", f"role profile {clean_role!r} is empty")
    lines = text.splitlines()
    return {
        "role": clean_role,
        "text": stripped,
        "bytes": len(raw),
        "lines": len(lines),
        "sha256": _sha256_bytes(raw),
    }


def load_state_card(path: Path) -> dict[str, Any]:
    try:
        raw, text = _read_regular_utf8_no_symlinks(
            path,
            max_bytes=MAX_STATE_CARD_BYTES,
            label="rolling state card",
        )
    except ProfileLoaderError as exc:
        if exc.code == "BYTE_CAP_EXCEEDED":
            raise ProfileLoaderError(
                "STATE_CARD_BYTE_CAP_EXCEEDED",
                f"rolling state card exceeds max {MAX_STATE_CARD_BYTES} bytes: {path}",
            ) from None
        raise

    lines = text.splitlines()
    if len(lines) > MAX_STATE_CARD_LINES:
        raise ProfileLoaderError(
            "STATE_CARD_LINE_CAP_EXCEEDED",
            f"rolling state card has {len(lines)} lines (max {MAX_STATE_CARD_LINES}): {path}",
        )
    return {
        "text": text.strip(),
        "bytes": len(raw),
        "lines": len(lines),
        "sha256": _sha256_bytes(raw),
    }


def compile_worker_brief(
    *,
    role: str,
    task: str | None = None,
    state_card: Path | None = None,
    workspace: Path | None = None,
    profiles_dir: Path | None = None,
) -> dict[str, Any]:
    """Compile a deterministic prefix-cache-stable spawn brief for `<role>`."""
    profile = load_role_profile(role, profiles_dir=profiles_dir)

    card_path, _explicit = resolve_state_card_path(
        role=profile["role"],
        state_card=state_card,
        workspace=workspace,
    )
    card_info: dict[str, Any] | None = None
    if card_path is not None:
        card_info = load_state_card(card_path)

    clean_task: str | None = None
    if task is not None:
        if type(task) is not str:
            raise ProfileLoaderError("INVALID_TASK", "task must be a string")
        task_bytes = task.encode("utf-8")
        if len(task_bytes) > MAX_TASK_BYTES:
            raise ProfileLoaderError("TASK_BYTE_CAP_EXCEEDED", f"task exceeds {MAX_TASK_BYTES} bytes")
        _validate_text_safety(task, "task")
        stripped_task = task.strip()
        if stripped_task:
            clean_task = stripped_task

    # Strict prefix-cache ordering:
    # 1. Immutable role profile header + body at byte 0 (constant across turns & respawns)
    # 2. Bounded workspace state card (<= 40 lines, <= 4096 B)
    # 3. Ephemeral task delta
    sections: list[str] = [
        f"[ALETHEIA-PROFILE role={profile['role']} sha256={profile['sha256'][:16]}]\n{profile['text']}"
    ]
    if card_info is not None and card_info["text"]:
        sections.append(
            f"[ROLLING-STATE-CARD lines={card_info['lines']}/{MAX_STATE_CARD_LINES} "
            f"bytes={card_info['bytes']}/{MAX_STATE_CARD_BYTES} sha256={card_info['sha256'][:16]}]\n"
            f"{card_info['text']}"
        )
    if clean_task is not None:
        sections.append(f"[TASK-DELTA]\n{clean_task}")

    brief = "\n\n".join(sections) + "\n"
    brief_sha = _sha256_bytes(brief.encode("utf-8"))

    return {
        "schema": SCHEMA_BRIEF,
        "role": profile["role"],
        "profile_sha256": profile["sha256"],
        "profile_bytes": profile["bytes"],
        "profile_lines": profile["lines"],
        "state_card_sha256": None if card_info is None else card_info["sha256"],
        "state_card_bytes": 0 if card_info is None else card_info["bytes"],
        "state_card_lines": 0 if card_info is None else card_info["lines"],
        "has_task_delta": clean_task is not None,
        "brief_sha256": brief_sha,
        "brief": brief,
    }


def to_hook_payload(compiled: dict[str, Any]) -> dict[str, Any]:
    """Wrap a compiled brief in Antigravity's PreInvocation `injectSteps` contract."""
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": compiled["brief"].rstrip("\n"),
                    "metadata": {
                        "schema": SCHEMA_HOOK,
                        "role": compiled["role"],
                        "profileSha256": compiled["profile_sha256"],
                        "stateCardSha256": compiled["state_card_sha256"],
                        "briefSha256": compiled["brief_sha256"],
                    },
                }
            }
        ]
    }


def process_hook_stdin(raw_stdin: str, *, profiles_dir: Path | None = None) -> dict[str, Any]:
    """Fail-open PreInvocation hook helper: injects role profile only when explicitly tagged."""
    if not raw_stdin or not raw_stdin.strip() or len(raw_stdin.encode("utf-8")) > MAX_STDIN_BYTES:
        return {}
    try:
        payload = json.loads(raw_stdin)
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}

    role: str | None = None
    last_user_input = payload.get("lastUserInput")
    if isinstance(last_user_input, str):
        match = HOOK_ROLE_TAG_RE.search(last_user_input)
        if match is not None:
            role = match.group(1)
    if role is None:
        env_role = os.environ.get("ALETHEIA_WORKER_ROLE", "").strip()
        if env_role:
            role = env_role
    if role is None:
        return {}

    cwd_raw = payload.get("cwd")
    workspace: Path | None = None
    if isinstance(cwd_raw, str) and cwd_raw.strip():
        cand = Path(cwd_raw)
        if cand.is_dir() and not cand.is_symlink():
            workspace = cand

    try:
        compiled = compile_worker_brief(
            role=role,
            workspace=workspace,
            profiles_dir=profiles_dir,
        )
        return to_hook_payload(compiled)
    except ProfileLoaderError:
        return {}


def _expect_error(code: str, fn: Any) -> None:
    try:
        fn()
    except ProfileLoaderError as exc:
        if exc.code != code:
            raise ProfileLoaderError(
                "SELF_TEST_FAILED",
                f"expected error code {code!r}, got {exc.code!r}: {exc.message}",
            ) from None
        return
    raise ProfileLoaderError("SELF_TEST_FAILED", f"expected failure {code!r} succeeded unexpectedly")


def run_self_test() -> dict[str, Any]:
    """Verify role discovery, prefix stability, fail-closed limits, and 3x -I parity."""
    pdir = default_profiles_dir()
    roles = list_roles(pdir)
    expected_roles = [
        "cartographer",
        "corpus-compiler",
        "council-router",
        "engineer",
        "kaizen-core",
        "kaizen-optimizer",
        "kaizen-weaver",
        "probe",
        "scout",
        "shipper",
        "thin-worker",
        "verifier",
    ]
    if roles != expected_roles:
        raise ProfileLoaderError("SELF_TEST_FAILED", f"roles mismatch: {roles!r} != {expected_roles!r}")

    # Verify ALL live role profiles compile cleanly under MAX_PROFILE_BYTES with zero leaks/control errors.
    for expected_role in expected_roles:
        compiled_role = compile_worker_brief(role=expected_role, profiles_dir=pdir)
        if compiled_role["role"] != expected_role or not compiled_role["brief"].startswith(
            f"[ALETHEIA-PROFILE role={expected_role}"
        ):
            raise ProfileLoaderError("SELF_TEST_FAILED", f"{expected_role} role failed profile compilation")

    # 1. Immutable prefix stability across distinct task deltas.
    b_no_task = compile_worker_brief(role="thin-worker", profiles_dir=pdir)
    b_task_a = compile_worker_brief(role="thin-worker", task="Task alpha", profiles_dir=pdir)
    b_task_b = compile_worker_brief(role="thin-worker", task="Task beta", profiles_dir=pdir)
    prefix = b_no_task["brief"]
    if not (b_task_a["brief"].startswith(prefix) and b_task_b["brief"].startswith(prefix)):
        raise ProfileLoaderError("SELF_TEST_FAILED", "immutable base profile prefix drifted with task delta")

    # 2. Hook JSON contract check.
    hook_obj = to_hook_payload(b_no_task)
    steps = hook_obj.get("injectSteps", [])
    if (
        len(steps) != 1
        or not isinstance(steps[0], dict)
        or not isinstance(steps[0].get("systemMessage"), dict)
        or not steps[0]["systemMessage"].get("systemMessage")
    ):
        raise ProfileLoaderError("SELF_TEST_FAILED", "hook JSON failed injectSteps.systemMessage contract")

    # 3. Fail-closed boundary & negative-control suite inside isolated tempdir.
    with tempfile.TemporaryDirectory(prefix="aletheia_profile_test_") as tmp_str:
        tmp = Path(tmp_str)

        # Boundary PASS: exactly 40 lines, <= 4096 bytes.
        card_ok = tmp / "ok.md"
        card_ok.write_text("\n".join(f"line {i:02d}" for i in range(1, MAX_STATE_CARD_LINES + 1)) + "\n", encoding="utf-8")
        compiled_ok = compile_worker_brief(role="verifier", state_card=card_ok, task="Audit PR", profiles_dir=pdir)
        if compiled_ok["state_card_lines"] != MAX_STATE_CARD_LINES:
            raise ProfileLoaderError("SELF_TEST_FAILED", "exact 40-line boundary card did not record 40 lines")

        # Prefix order invariant: profile appears strictly before card, card strictly before task.
        idx_prof = compiled_ok["brief"].find("[ALETHEIA-PROFILE ")
        idx_card = compiled_ok["brief"].find("[ROLLING-STATE-CARD ")
        idx_task = compiled_ok["brief"].find("[TASK-DELTA]")
        if not (idx_prof == 0 and idx_prof < idx_card < idx_task):
            raise ProfileLoaderError("SELF_TEST_FAILED", "brief section ordering violated prefix-cache layout")

        # Fail-closed: 41 lines.
        card_41 = tmp / "too_many_lines.md"
        card_41.write_text("\n".join(f"line {i:02d}" for i in range(1, MAX_STATE_CARD_LINES + 2)) + "\n", encoding="utf-8")
        _expect_error(
            "STATE_CARD_LINE_CAP_EXCEEDED",
            lambda: compile_worker_brief(role="verifier", state_card=card_41, profiles_dir=pdir),
        )

        # Fail-closed: 4097 bytes.
        card_big = tmp / "too_many_bytes.md"
        card_big.write_bytes(b"a" * (MAX_STATE_CARD_BYTES + 1))
        _expect_error(
            "STATE_CARD_BYTE_CAP_EXCEEDED",
            lambda: compile_worker_brief(role="verifier", state_card=card_big, profiles_dir=pdir),
        )

        # Fail-closed: CRLF line endings.
        card_crlf = tmp / "crlf.md"
        card_crlf.write_bytes(b"goal: test\r\nnext: verify\r\n")
        _expect_error(
            "INVALID_LINE_ENDINGS",
            lambda: compile_worker_brief(role="verifier", state_card=card_crlf, profiles_dir=pdir),
        )

        # Fail-closed: hidden BiDi override codepoint.
        card_bidi = tmp / "bidi.md"
        card_bidi.write_text("goal: safe\u202etest\n", encoding="utf-8")
        _expect_error(
            "HIDDEN_UNICODE_REFUSED",
            lambda: compile_worker_brief(role="verifier", state_card=card_bidi, profiles_dir=pdir),
        )

        # Fail-closed: symlink refusal.
        card_link = tmp / "link.md"
        card_link.symlink_to(card_ok)
        _expect_error(
            "SYMLINK_REFUSED",
            lambda: compile_worker_brief(role="verifier", state_card=card_link, profiles_dir=pdir),
        )

        # Fail-closed: missing explicit state card & invalid/traversal roles.
        _expect_error(
            "FILE_NOT_FOUND",
            lambda: compile_worker_brief(role="verifier", state_card=tmp / "missing.md", profiles_dir=pdir),
        )
        _expect_error(
            "INVALID_ROLE_NAME",
            lambda: compile_worker_brief(role="../README", profiles_dir=pdir),
        )
        _expect_error(
            "INVALID_ROLE_NAME",
            lambda: compile_worker_brief(role="readme", profiles_dir=pdir),
        )
        _expect_error(
            "UNKNOWN_ROLE",
            lambda: compile_worker_brief(role="nonexistent-role", profiles_dir=pdir),
        )

        # Workspace auto-discovery when optional card is absent -> succeeds cleanly without card.
        ws = tmp / "ws"
        ws.mkdir()
        compiled_ws = compile_worker_brief(role="probe", workspace=ws, profiles_dir=pdir)
        if compiled_ws["state_card_sha256"] is not None:
            raise ProfileLoaderError("SELF_TEST_FAILED", "missing optional workspace card should yield None")

        # Hook stdin routing: untagged fails open to {}; tagged resolves role + optional workspace card.
        hook_untagged = process_hook_stdin(
            json.dumps({"conversationId": "c1", "lastUserInput": "plain prompt", "cwd": str(ws)}),
            profiles_dir=pdir,
        )
        if hook_untagged != {}:
            raise ProfileLoaderError("SELF_TEST_FAILED", "untagged hook stdin must fail open to {}")

        hook_tagged = process_hook_stdin(
            json.dumps({"conversationId": "c2", "lastUserInput": "[aletheia-role:thin-worker] run check", "cwd": str(ws)}),
            profiles_dir=pdir,
        )
        hook_steps = hook_tagged.get("injectSteps", [])
        if len(hook_steps) != 1 or hook_steps[0]["systemMessage"]["metadata"]["role"] != "thin-worker":
            raise ProfileLoaderError("SELF_TEST_FAILED", "tagged hook stdin failed to attach thin-worker profile")

    # 4. Live 3-mode isolated Python parity check (-I -B, -I -O -B, -I -B -W error).
    script_path = Path(__file__).resolve()
    r4_modes = (
        ("B", [sys.executable, "-I", "-B", str(script_path), "--role", "thin-worker", "--format", "json"]),
        ("O_B", [sys.executable, "-I", "-O", "-B", str(script_path), "--role", "thin-worker", "--format", "json"]),
        ("B_Werror", [sys.executable, "-I", "-B", "-W", "error", str(script_path), "--role", "thin-worker", "--format", "json"]),
    )
    mode_hashes: dict[str, str] = {}
    for label, cmd in r4_modes:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            raise ProfileLoaderError(
                "R4_MODE_FAILED",
                f"mode {label} exited with {proc.returncode}: {proc.stderr.decode('utf-8', errors='replace')}",
            )
        mode_hashes[label] = _sha256_bytes(proc.stdout)

    unique_hashes = set(mode_hashes.values())
    if len(unique_hashes) != 1:
        raise ProfileLoaderError("R4_PARITY_MISMATCH", f"stdout differed across R4 modes: {mode_hashes!r}")

    return {
        "schema": "aletheia.worker_profile_loader.self_test.v1",
        "passed": True,
        "roles_verified": roles,
        "max_state_card_lines": MAX_STATE_CARD_LINES,
        "max_state_card_bytes": MAX_STATE_CARD_BYTES,
        "negative_controls_passed": 9,
        "r4_parity": True,
        "r4_stdout_sha256": next(iter(unique_hashes)),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compile deterministic, prefix-cache-stable Aletheia worker profiles + bounded state cards."
    )
    parser.add_argument("--list", action="store_true", help="List available immutable worker roles.")
    parser.add_argument("--role", help="Worker role name (e.g. thin-worker, verifier, cartographer).")
    parser.add_argument("--task", help="Optional ephemeral task delta appended after base profile & state card.")
    parser.add_argument("--state-card", type=Path, help="Explicit bounded rolling state card path (fail-closed).")
    parser.add_argument("--workspace", type=Path, help="Workspace path to check optional .aletheia/state_cards/<role>.md.")
    parser.add_argument("--profiles-dir", type=Path, help="Override profiles/ directory.")
    parser.add_argument(
        "--format",
        choices=("brief", "json", "hook-json"),
        default="brief",
        help="Output format (default: brief).",
    )
    parser.add_argument(
        "--hook-stdin",
        action="store_true",
        help="Read Antigravity PreInvocation JSON from stdin and fail open to {} if untagged.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run fail-closed negative controls and 3x -I parity checks.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    if not raw_argv:
        # Zero-arg default runs deterministic self-test without blocking on stdin
        # so `aletheia audit-check --scripts` completes cleanly in all 3 R4 modes.
        try:
            report = run_self_test()
        except ProfileLoaderError as exc:
            sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
            return 2
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0

    parser = _build_parser()
    args = parser.parse_args(raw_argv)

    if args.self_test:
        try:
            report = run_self_test()
        except ProfileLoaderError as exc:
            sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
            return 2
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0

    if args.hook_stdin:
        try:
            raw_in = sys.stdin.read(MAX_STDIN_BYTES + 1)
            if len(raw_in.encode("utf-8")) > MAX_STDIN_BYTES:
                sys.stdout.write("{}\n")
                return 0
            hook_out = process_hook_stdin(raw_in, profiles_dir=args.profiles_dir)
            sys.stdout.write(json.dumps(hook_out, separators=(",", ":"), sort_keys=True) + "\n")
        except Exception:
            sys.stdout.write("{}\n")
        return 0

    if args.list:
        try:
            roles = list_roles(args.profiles_dir)
        except ProfileLoaderError as exc:
            sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
            return 2
        if args.format == "json":
            sys.stdout.write(json.dumps({"roles": roles}, sort_keys=True) + "\n")
        else:
            sys.stdout.write("\n".join(roles) + ("\n" if roles else ""))
        return 0

    if not args.role:
        sys.stderr.write("ERROR[MISSING_ROLE]: specify --role <name>, --list, or --self-test\n")
        return 2

    try:
        compiled = compile_worker_brief(
            role=args.role,
            task=args.task,
            state_card=args.state_card,
            workspace=args.workspace,
            profiles_dir=args.profiles_dir,
        )
    except ProfileLoaderError as exc:
        sys.stderr.write(f"ERROR[{exc.code}]: {exc.message}\n")
        return 2

    if args.format == "brief":
        sys.stdout.write(compiled["brief"])
    elif args.format == "json":
        sys.stdout.write(json.dumps(compiled, sort_keys=True) + "\n")
    elif args.format == "hook-json":
        sys.stdout.write(json.dumps(to_hook_payload(compiled), separators=(",", ":"), sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
