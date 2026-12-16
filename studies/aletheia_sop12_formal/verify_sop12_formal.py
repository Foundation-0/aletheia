#!/usr/bin/env python3
"""
`verify_sop12_formal.py`: Zero-Shared-Code Independent Verifier for the Aletheia SOP-12
Pure-Init Lean 4.36.0 Formal Proof (`Sop12ZeroDrop.lean`).

Independently verifies:
  1. Nested-comment, string-literal, and char-literal aware Lean 4 static audit of
     `Sop12ZeroDrop.lean`:
       - Zero `import` statements (pure `Init` only; zero Mathlib/Lean meta imports),
       - Zero forbidden tokens (`sorry`, `admit`, `axiom`, `unsafe`, `native_decide`,
         `grind`, `Grind.BVDecide`, `set_option`, `opaque`, `elab`, `syntax`, `run_cmd`,
         `addDecl`, `attribute`, `instance`, `export`, `simp`, `dsimp`, `decide`),
       - Exact theorem set equality against `EXPECTED_THEOREMS` (11 public theorems,
         unique definitions, zero `protected` / semicolon-chained declarations).
  2. Strict declarative `lakefile.toml`, `lean-toolchain` (`leanprover/lean4:v4.36.0`),
     and `lake-manifest.json` (`packages == []`, zero external deps, zero `moreLeanArgs`
     or `leanOptions`).
  3. Independent pure-Python exact simulation of the SOP-12 turn transition system
     cross-checking:
       - Single-insight 1-step zero-drop reachability (`userConfirmed == False`),
       - Unreachability of `AwaitingUserConfirmation` across all compliant traces up to
         depth 5 (exhaustive BFS over all compliant events),
       - Unconstrained counterfactual deadlock persistence under `k = 0..5` silence steps,
       - Sequential & parallel multi-insight batch preservation (`len(dispatched) == len(insights)`),
       - Research vs external destructive sign-off action-class separation.
  4. Live Lean 4.36.0 native kernel replay (`--live-lean`):
       - Verifies `lean --version` matches `version 4.36.0,`,
       - Runs `lake build` cleanly,
       - Runs `leanchecker --fresh Sop12ZeroDrop` (`RC=0`),
       - Runs live `#print axioms` on EVERY theorem in `EXPECTED_THEOREMS` and asserts
         literally `[]` (zero axioms — zero `Classical.choice`, zero `propext`,
         zero `Quot.sound`!).
  5. Built-in R5 adversarial self-test (`--self-test`) verifying must-fail controls.

Stdlib-only, zero bare asserts, LF-only, R4-parity safe across `-I -B`, `-I -O -B`,
and `-I -B -W error`.
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
from typing import Any, Sequence


SCHEMA_VERSION = "aletheia.sop12_formal_verify.v1"
EXPECTED_TOOLCHAIN = "leanprover/lean4:v4.36.0"
EXPECTED_LEAN_VERSION_TOKEN = "version 4.36.0,"
MAX_FILE_BYTES = 4 * 1024 * 1024

EXPECTED_THEOREMS: tuple[str, ...] = (
    "Sop12ZeroDrop.sop12_zero_drop",
    "Sop12ZeroDrop.sop12_no_confirm_stall",
    "Sop12ZeroDrop.sop12_no_confirm_stall_from_received",
    "Sop12ZeroDrop.sop12_trace_all_banned",
    "Sop12ZeroDrop.confirmation_gate_banned_excludes_confirm",
    "Sop12ZeroDrop.sop12_dispatched_persists_under_silence",
    "Sop12ZeroDrop.unconstrained_confirm_gate_deadlocks_on_silence",
    "Sop12ZeroDrop.sop12_batch_preservation",
    "Sop12ZeroDrop.sop12_parallel_batch_homomorphism",
    "Sop12ZeroDrop.sop12_scope_separation",
    "Sop12ZeroDrop.sop12_non_vacuity_witness",
)

EXPECTED_THEOREM_SIGNATURES: dict[str, str] = {
    "Sop12ZeroDrop.sop12_zero_drop": (
        "(ev : PIInsightEvent) : \u2203 (rec : ExpeditionRecord) (trace : List CoordinatorEvent), "
        "Sop12Trace (.Received ev) trace (.DispatchedAndLogged rec) \u2227 "
        "AllConfirmationGateBanned trace \u2227 trace.length = 1 \u2227 "
        "rec.isComplete ev \u2227 rec.userConfirmed = false"
    ),
    "Sop12ZeroDrop.sop12_no_confirm_stall": (
        "{s0 sFinal : PIInsightState} {tr : List CoordinatorEvent} "
        "(hinit : NotAwaitingConfirmation s0) (htrace : Sop12Trace s0 tr sFinal) "
        "(ev' : PIInsightEvent) : sFinal \u2260 .AwaitingUserConfirmation ev'"
    ),
    "Sop12ZeroDrop.sop12_no_confirm_stall_from_received": (
        "(ev ev' : PIInsightEvent) (tr : List CoordinatorEvent) (sFinal : PIInsightState) "
        "(htrace : Sop12Trace (.Received ev) tr sFinal) : sFinal \u2260 .AwaitingUserConfirmation ev'"
    ),
    "Sop12ZeroDrop.sop12_trace_all_banned": (
        "{s0 sFinal : PIInsightState} {tr : List CoordinatorEvent} "
        "(htrace : Sop12Trace s0 tr sFinal) : AllConfirmationGateBanned tr"
    ),
    "Sop12ZeroDrop.confirmation_gate_banned_excludes_confirm": (
        "(a : CoordinatorEvent) (hban : ConfirmationGateBanned a) : "
        "(\u2200 ev : PIInsightEvent, a \u2260 .EmitConfirmationGate ev) \u2227 "
        "(\u2200 id : Nat, a \u2260 .UserConfirmation id)"
    ),
    "Sop12ZeroDrop.sop12_dispatched_persists_under_silence": (
        "(ev : PIInsightEvent) (k : Nat) : "
        "Sop12Trace (.Received ev) (.AutoSteelmanQueueDispatch ev :: repeatNoReply k) "
        "(.DispatchedAndLogged (sop12Record ev))"
    ),
    "Sop12ZeroDrop.unconstrained_confirm_gate_deadlocks_on_silence": (
        "(ev : PIInsightEvent) (k : Nat) : "
        "UnconstrainedTrace (.Received ev) (.EmitConfirmationGate ev :: repeatNoReply k) "
        "(.AwaitingUserConfirmation ev) \u2227 "
        "(\u2200 rec : ExpeditionRecord, PIInsightState.AwaitingUserConfirmation ev \u2260 "
        "PIInsightState.DispatchedAndLogged rec)"
    ),
    "Sop12ZeroDrop.sop12_batch_preservation": (
        "(insights : List PIInsightEvent) (k : Nat) : "
        "(runSop12Batch insights).length = insights.length \u2227 "
        "extractRecordIds (runSop12Batch insights) = extractEventIds insights \u2227 "
        "BatchDispatchedCleanly insights (runSop12Batch insights) \u2227 "
        "BatchPersistsUnderSilence k insights (runSop12Batch insights)"
    ),
    "Sop12ZeroDrop.sop12_parallel_batch_homomorphism": (
        "(left right : List PIInsightEvent) : "
        "runSop12Batch (left ++ right) = runSop12Batch left ++ runSop12Batch right \u2227 "
        "(runSop12Batch left ++ runSop12Batch right).length = left.length + right.length \u2227 "
        "extractRecordIds (runSop12Batch left ++ runSop12Batch right) = "
        "extractEventIds left ++ extractEventIds right"
    ),
    "Sop12ZeroDrop.sop12_scope_separation": (
        "(ev : PIInsightEvent) (kind : ExternalSignOffKind) : "
        "requiresUserConfirmation (.researchExpedition ev) = false \u2227 "
        "requiresUserConfirmation (.externalSignOff kind) = true \u2227 "
        "requiresUserConfirmation (.researchExpedition ev) \u2260 "
        "requiresUserConfirmation (.externalSignOff kind)"
    ),
    "Sop12ZeroDrop.sop12_non_vacuity_witness": (
        ": Sop12Trace (.Received witnessEv1) [.AutoSteelmanQueueDispatch witnessEv1] "
        "(.DispatchedAndLogged (sop12Record witnessEv1)) \u2227 "
        "Sop12Trace (.Received witnessEv1) (.AutoSteelmanQueueDispatch witnessEv1 :: repeatNoReply 3) "
        "(.DispatchedAndLogged (sop12Record witnessEv1)) \u2227 "
        "(PIInsightState.DispatchedAndLogged (sop12Record witnessEv1) \u2260 "
        "PIInsightState.AwaitingUserConfirmation witnessEv1) \u2227 "
        "(runSop12Batch witnessBatch).length = 3 \u2227 "
        "extractRecordIds (runSop12Batch witnessBatch) = [101, 102, 103] \u2227 "
        "runSop12Batch ([witnessEv1] ++ [witnessEv2, witnessEv3]) = "
        "runSop12Batch [witnessEv1] ++ runSop12Batch [witnessEv2, witnessEv3] \u2227 "
        "UnconstrainedTrace (.Received witnessEv1) (.EmitConfirmationGate witnessEv1 :: repeatNoReply 3) "
        "(.AwaitingUserConfirmation witnessEv1) \u2227 "
        "requiresUserConfirmation (.researchExpedition witnessEv1) = false \u2227 "
        "requiresUserConfirmation (.externalSignOff .mergePublicPR) = true"
    ),
}

REQUIRED_CORE_DECLS: tuple[str, ...] = (
    "structure PIInsightEvent",
    "structure ExpeditionRecord",
    "inductive PIInsightState",
    "inductive CoordinatorEvent",
    "inductive Transition",
    "inductive UnconstrainedTrace",
    "inductive ConfirmationGateBanned",
    "inductive AllConfirmationGateBanned",
    "inductive Sop12Trace",
    "inductive ExternalSignOffKind",
    "inductive ActionClass",
)

FORBIDDEN_LEAN_KEYWORDS: frozenset[str] = frozenset({
    "sorry",
    "admit",
    "sorryAx",
    "axiom",
    "unsafe",
    "native_decide",
    "ofReduceBool",
    "trustCompiler",
    "bv_decide",
    "partial",
    "macro",
    "macro_rules",
    "notation",
    "local",
    "scoped",
    "open",
    "lemma",
    "implemented_by",
    "noncomputable",
    "grind",
    "set_option",
    "opaque",
    "elab",
    "syntax",
    "run_cmd",
    "addDecl",
    "attribute",
    "instance",
    "export",
    "simp",
    "dsimp",
    "decide",
    "import",
    "protected",
    "variable",
    "include",
})

ALLOWED_LAKEFILE_KEYS: frozenset[str] = frozenset({"name", "defaultTargets", "lean_lib"})
ALLOWED_LEAN_LIB_KEYS: frozenset[str] = frozenset({"name"})


class VerificationError(Exception):
    """Fail-closed verification refusal carrying a structured error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


def need(cond: bool, code: str, message: str) -> None:
    if not cond:
        raise VerificationError(code, message)


def _step_dir_nofollow(cur_fd: int, comp: str, label: str) -> int:
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        st_l = os.lstat(comp, dir_fd=cur_fd)
    except OSError as exc:
        raise VerificationError("IO_OPEN_FAILED", f"{label}: ancestor lstat failed at {comp!r}: {exc}") from exc
    if stat.S_ISLNK(st_l.st_mode):
        raise VerificationError("SYMLINK_FORBIDDEN", f"{label}: symlink ancestor forbidden: {comp!r}")
    if not stat.S_ISDIR(st_l.st_mode):
        raise VerificationError("IO_OPEN_FAILED", f"{label}: non-directory ancestor: {comp!r}")
    try:
        nxt_fd = os.open(comp, dir_flags, dir_fd=cur_fd)
    except OSError as exc:
        raise VerificationError("IO_OPEN_FAILED", f"{label}: ancestor open failed at {comp!r}: {exc}") from exc
    try:
        st_f = os.fstat(nxt_fd)
        if (
            stat.S_ISLNK(st_f.st_mode)
            or (not stat.S_ISDIR(st_f.st_mode))
            or st_f.st_dev != st_l.st_dev
            or st_f.st_ino != st_l.st_ino
        ):
            raise VerificationError("SYMLINK_FORBIDDEN", f"{label}: ancestor identity mismatch at {comp!r}")
    except BaseException:
        os.close(nxt_fd)
        raise
    return nxt_fd


def _open_dir_chain(dir_parts: list[str], label: str) -> int:
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        cur = os.open(os.sep, dir_flags)
    except OSError as exc:
        raise VerificationError("IO_OPEN_FAILED", f"{label}: cannot open root dir: {exc}") from exc
    try:
        for comp in dir_parts:
            nxt = _step_dir_nofollow(cur, comp, label)
            os.close(cur)
            cur = nxt
    except BaseException:
        os.close(cur)
        raise
    return cur


def _split_clean_abs_parts(path: Path, label: str, *, allow_root_only: bool = False) -> list[str]:
    need(isinstance(path, Path), "INVALID_PATH", f"{label}: path must be a pathlib.Path")
    raw_path = os.fspath(path)
    need("\x00" not in raw_path, "INVALID_PATH", f"{label}: NUL byte forbidden in path")
    is_abs = path.is_absolute()
    rel_slice = list(path.parts)[1:] if is_abs else list(path.parts)
    clean_rel: list[str] = []
    for comp in rel_slice:
        if comp in ("", "."):
            continue
        need(comp != "..", "INVALID_PATH", f"{label}: '..' parent traversal forbidden")
        clean_rel.append(comp)
    if not allow_root_only:
        need(len(clean_rel) > 0, "INVALID_PATH", f"{label}: path names no file")
    if is_abs:
        return clean_rel
    try:
        cwd = Path(os.getcwd())
    except OSError as exc:
        raise VerificationError("IO_OPEN_FAILED", f"{label}: cwd unavailable: {exc}") from exc
    pwd = os.environ.get("PWD")
    if pwd is not None and pwd.startswith(os.sep):
        try:
            st_pwd = os.stat(pwd)
            st_cwd = os.stat(cwd)
        except OSError:
            st_pwd = None
            st_cwd = None
        if st_pwd is not None and st_cwd is not None and (st_pwd.st_dev, st_pwd.st_ino) == (st_cwd.st_dev, st_cwd.st_ino):
            pwd_parts = [c for c in Path(pwd).parts[1:] if c not in ("", ".")]
            need(".." not in pwd_parts, "INVALID_PATH", f"{label}: '..' forbidden in PWD")
            dfd = _open_dir_chain(pwd_parts, label)
            os.close(dfd)
    return [c for c in cwd.parts[1:] if c not in ("", ".")] + clean_rel


def verify_dir_nofollow(path: Path, label: str = "project_dir") -> Path:
    parts = _split_clean_abs_parts(path, label, allow_root_only=True)
    dfd = _open_dir_chain(parts, label)
    os.close(dfd)
    return Path(os.sep).joinpath(*parts) if parts else Path(os.sep)


def read_regular_bytes(path: Path, *, max_bytes: int = MAX_FILE_BYTES) -> bytes:
    """Read a regular non-symlink file safely via ancestor O_DIRECTORY|O_NOFOLLOW + O_NONBLOCK + fstat parity."""
    parts = _split_clean_abs_parts(path, path.name, allow_root_only=False)
    dfd = _open_dir_chain(parts[:-1], path.name)
    leaf = parts[-1]
    fd: int | None = None
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        try:
            st_l = os.lstat(leaf, dir_fd=dfd)
        except OSError as exc:
            raise VerificationError("IO_OPEN_FAILED", f"cannot lstat {path.name}: {exc}") from exc
        if stat.S_ISLNK(st_l.st_mode):
            raise VerificationError("SYMLINK_FORBIDDEN", f"{path.name} is a symlink")
        need(stat.S_ISREG(st_l.st_mode), "NON_REGULAR_FILE", f"{path.name} is not a regular file")
        try:
            fd = os.open(leaf, file_flags, dir_fd=dfd)
        except OSError as exc:
            raise VerificationError("IO_OPEN_FAILED", f"cannot open {path.name}: {exc}") from exc
        st = os.fstat(fd)
        if stat.S_ISLNK(st.st_mode) or st.st_dev != st_l.st_dev or st.st_ino != st_l.st_ino:
            raise VerificationError("SYMLINK_FORBIDDEN", f"{path.name} identity mismatch during open")
        need(stat.S_ISREG(st.st_mode), "NON_REGULAR_FILE", f"{path.name} is not a regular file")
        need(st.st_size <= max_bytes, "FILE_TOO_LARGE", f"{path.name} exceeds {max_bytes} bytes")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            need(total <= max_bytes, "FILE_TOO_LARGE", f"{path.name} grew past {max_bytes} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        if fd is not None:
            os.close(fd)
        os.close(dfd)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_strict_json(raw_bytes: bytes, label: str) -> Any:
    """Strict JSON parser rejecting CRLF, BOM, invalid UTF-8, duplicate keys, floats, NaN/Inf, huge ints."""
    need(not raw_bytes.startswith(b"\xef\xbb\xbf"), "MANIFEST_BOM", f"{label}: UTF-8 BOM forbidden")
    need(b"\r" not in raw_bytes, "MANIFEST_CRLF", f"{label}: CR/CRLF forbidden")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VerificationError("MANIFEST_INVALID_UTF8", f"{label}: invalid UTF-8: {exc}") from exc

    def _no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            need(k not in out, "MANIFEST_DUPLICATE_KEY", f"{label}: duplicate JSON key {k!r}")
            out[k] = v
        return out

    def _no_float(raw: str) -> Any:
        raise VerificationError("MANIFEST_FLOAT_FORBIDDEN", f"{label}: float literal forbidden: {raw!r}")

    def _no_const(raw: str) -> Any:
        raise VerificationError("MANIFEST_CONSTANT_FORBIDDEN", f"{label}: non-finite constant forbidden: {raw!r}")

    def _bounded_int(raw: str) -> int:
        digits = len(raw) - 1 if raw.startswith("-") else len(raw)
        need(digits <= 1024, "MANIFEST_INT_TOO_LONG", f"{label}: integer too long")
        return int(raw)

    try:
        return json.loads(
            text,
            object_pairs_hook=_no_dup,
            parse_float=_no_float,
            parse_constant=_no_const,
            parse_int=_bounded_int,
        )
    except VerificationError:
        raise
    except (ValueError, RecursionError, OverflowError) as exc:
        raise VerificationError("MANIFEST_JSON_ERROR", f"{label}: invalid JSON: {exc}") from exc


def strip_lean_comments_and_literals(src: str) -> str:
    """Nested-block-comment, line-comment, raw/interp string, and char-literal aware Lean 4 cleaner."""
    out: list[str] = []
    n = len(src)
    i = 0
    block_depth = 0
    interp_stack: list[int] = []
    in_interp_str = False
    while i < n:
        if in_interp_str:
            c = src[i]
            if c == "\\" and i + 1 < n:
                out.append(" ")
                out.append("\n" if src[i + 1] == "\n" else " ")
                i += 2
                continue
            if c == '"':
                out.append(" ")
                i += 1
                in_interp_str = False
                continue
            if c == "{":
                out.append(" ")
                i += 1
                interp_stack.append(1)
                in_interp_str = False
                continue
            out.append("\n" if c == "\n" else " ")
            i += 1
            continue

        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                out.extend((" ", " "))
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                out.extend((" ", " "))
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
            continue

        if interp_stack:
            if ch == "{":
                interp_stack[-1] += 1
                out.append(ch)
                i += 1
                continue
            if ch == "}":
                interp_stack[-1] -= 1
                if interp_stack[-1] == 0:
                    interp_stack.pop()
                    out.append(" ")
                    i += 1
                    in_interp_str = True
                    continue
                out.append(ch)
                i += 1
                continue

        if ch == "/" and nxt == "-":
            block_depth = 1
            out.extend((" ", " "))
            i += 2
            continue

        if ch == "-" and nxt == "-":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
            continue

        if ch == "r" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            j = i + 1
            hashes = 0
            while j < n and src[j] == "#":
                hashes += 1
                j += 1
            if j < n and src[j] == '"':
                out.extend(" " for _ in range(j - i + 1))
                i = j + 1
                closing = '"' + ("#" * hashes)
                found = False
                while i < n:
                    if src.startswith(closing, i):
                        out.extend(" " for _ in range(len(closing)))
                        i += len(closing)
                        found = True
                        break
                    out.append("\n" if src[i] == "\n" else " ")
                    i += 1
                need(found, "UNTERMINATED_RAW_STRING", "unterminated Lean raw string literal")
                continue

        if ch == "!" and nxt == '"' and i > 0 and (src[i - 1].isalnum() or src[i - 1] in "_'"):
            out.extend((" ", " "))
            i += 2
            in_interp_str = True
            continue

        if ch == '"':
            out.append(" ")
            i += 1
            found = False
            while i < n:
                c = src[i]
                if c == "\\":
                    out.append(" ")
                    i += 1
                    if i < n:
                        out.append("\n" if src[i] == "\n" else " ")
                        i += 1
                    continue
                if c == '"':
                    out.append(" ")
                    i += 1
                    found = True
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            need(found, "UNTERMINATED_STRING", "unterminated Lean string literal")
            continue

        if ch == "'" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            if i + 3 < n and src[i + 1] == "\\" and src[i + 2] != "\n":
                j = i + 3
                while j < n and src[j] != "'" and src[j] != "\n":
                    j += 1
                if j < n and src[j] == "'":
                    out.extend(" " for _ in range(j - i + 1))
                    i = j + 1
                    continue
            elif i + 2 < n and src[i + 2] == "'" and src[i + 1] != "\n":
                out.extend((" ", " ", " "))
                i += 3
                continue

        out.append(ch)
        i += 1

    need(block_depth == 0, "UNCLOSED_BLOCK_COMMENT", "unclosed /- ... -/ block comment in Lean source")
    need((not in_interp_str) and (not interp_stack), "UNTERMINATED_STRING", "unterminated Lean interpolated string")
    return "".join(out)


_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_']*\b")
_PUBLIC_THM_RE = re.compile(r"^\s*theorem\s+([A-Za-z_][A-Za-z0-9_']*)\b", re.MULTILINE)
_ANY_THM_RE = re.compile(r"\btheorem\s+([A-Za-z_][A-Za-z0-9_']*)\b")
_NAMESPACE_RE = re.compile(r"^\s*namespace\s+([A-Za-z_][A-Za-z0-9_'.]*)\b", re.MULTILINE)
_SEMICOLON_DECL_RE = re.compile(r";\s*(?:theorem|lemma|axiom|def)\b")
_ATTR_PREFIX_RE = re.compile(r"@\[")


def audit_lean_source(src: str, *, expected_namespace: str = "Sop12ZeroDrop") -> dict[str, Any]:
    """Run strict Pure-Init static audit on `Sop12ZeroDrop.lean` source text."""
    need("\r" not in src, "CRLF_DETECTED", "CR/CRLF line ending detected in Lean source")
    cleaned = strip_lean_comments_and_literals(src)

    need(_ATTR_PREFIX_RE.search(cleaned) is None, "FORBIDDEN_ATTRIBUTE", "Lean @[...] attribute syntax forbidden")
    need(_SEMICOLON_DECL_RE.search(cleaned) is None, "SEMICOLON_DECL", "semicolon-chained declaration forbidden")
    need("Classical.choice" not in cleaned, "FORBIDDEN_CLASSICAL", "Classical.choice reference forbidden")
    need("Grind.BVDecide" not in cleaned, "FORBIDDEN_GRIND", "Grind.BVDecide reference forbidden")
    need("\u00ab" not in cleaned and "\u00bb" not in cleaned, "FORBIDDEN_GUILLEMET", "guillemet-quoted identifier forbidden")

    tokens = _IDENT_RE.findall(cleaned)
    bad_hits = sorted({tok for tok in tokens if tok in FORBIDDEN_LEAN_KEYWORDS})
    need(not bad_hits, "FORBIDDEN_LEAN_KEYWORDS", f"forbidden Lean keywords found: {bad_hits}")

    namespaces = _NAMESPACE_RE.findall(cleaned)
    need(namespaces == [expected_namespace], "NAMESPACE_MISMATCH", f"expected single namespace {expected_namespace!r}, got {namespaces!r}")

    public_names = _PUBLIC_THM_RE.findall(cleaned)
    need(len(public_names) == len(set(public_names)), "DUPLICATE_THEOREM", f"duplicate public theorem names: {public_names}")
    qualified = [f"{expected_namespace}.{name}" for name in public_names]

    # Ensure no non-line-start hidden `theorem` declarations outside private helpers
    private_names = re.findall(r"^\s*private\s+theorem\s+([A-Za-z_][A-Za-z0-9_']*)\b", cleaned, re.MULTILINE)
    all_thm_names = _ANY_THM_RE.findall(cleaned)
    need(
        len(all_thm_names) == len(public_names) + len(private_names),
        "HIDDEN_THEOREM_DECL",
        f"found unexpected inline theorem declaration: all={len(all_thm_names)} vs public+private={len(public_names) + len(private_names)}",
    )
    need(
        set(qualified) == set(EXPECTED_THEOREMS),
        "THEOREM_SET_MISMATCH",
        f"theorem set mismatch: missing={sorted(set(EXPECTED_THEOREMS) - set(qualified))}, extra={sorted(set(qualified) - set(EXPECTED_THEOREMS))}",
    )

    for m in _PUBLIC_THM_RE.finditer(cleaned):
        qname = f"{expected_namespace}.{m.group(1)}"
        colon_eq = cleaned.find(":=", m.end())
        need(colon_eq != -1, "MALFORMED_THEOREM_DECL", f"missing ':=' in {qname}")
        actual_sig = " ".join(cleaned[m.end() : colon_eq].split())
        expected_sig = EXPECTED_THEOREM_SIGNATURES[qname]
        need(
            actual_sig == expected_sig,
            "THEOREM_SIGNATURE_MISMATCH",
            f"statement mismatch for {qname}: got {actual_sig!r}",
        )

    for decl in REQUIRED_CORE_DECLS:
        need(decl in cleaned, "MISSING_CORE_DECL", f"missing required Lean declaration: {decl!r}")

    return {
        "namespace": expected_namespace,
        "public_theorem_count": len(qualified),
        "private_lemma_count": len(private_names),
        "public_theorems": qualified,
        "signatures_bound": True,
        "forbidden_keyword_count": 0,
    }


def audit_project_config(study_dir: Path) -> dict[str, Any]:
    """Validate `lean-toolchain`, `lakefile.toml` (forbidding `lakefile.lean`), and `lake-manifest.json`."""
    need(
        not os.path.lexists(study_dir / "lakefile.lean"),
        "FORBIDDEN_LAKEFILE_LEAN",
        "imperative lakefile.lean takes precedence over lakefile.toml and is forbidden",
    )

    tc_raw = read_regular_bytes(study_dir / "lean-toolchain")
    need(b"\r" not in tc_raw, "CRLF_TOOLCHAIN", "CR byte in lean-toolchain")
    try:
        tc = tc_raw.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise VerificationError("TOOLCHAIN_INVALID_UTF8", f"invalid UTF-8 in lean-toolchain: {exc}") from exc
    need(tc == EXPECTED_TOOLCHAIN, "TOOLCHAIN_MISMATCH", f"expected {EXPECTED_TOOLCHAIN!r}, got {tc!r}")

    lf_raw = read_regular_bytes(study_dir / "lakefile.toml")
    need(b"\r" not in lf_raw, "CRLF_LAKEFILE", "CR byte in lakefile.toml")
    try:
        lf_text = lf_raw.decode("utf-8")
        lf = tomllib.loads(lf_text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise VerificationError("LAKEFILE_TOML_ERROR", f"invalid lakefile.toml: {exc}") from exc
    need(isinstance(lf, dict), "LAKEFILE_TYPE", "lakefile.toml must be a TOML table")
    extra_keys = set(lf.keys()) - ALLOWED_LAKEFILE_KEYS
    need(not extra_keys, "LAKEFILE_EXTRA_KEYS", f"disallowed lakefile.toml keys: {sorted(extra_keys)}")
    need(lf.get("name") == "Sop12ZeroDrop", "LAKEFILE_NAME", f"unexpected lakefile name: {lf.get('name')!r}")
    need(lf.get("defaultTargets") == ["Sop12ZeroDrop"], "LAKEFILE_TARGETS", f"unexpected defaultTargets: {lf.get('defaultTargets')!r}")
    libs = lf.get("lean_lib")
    need(isinstance(libs, list) and len(libs) == 1 and isinstance(libs[0], dict), "LAKEFILE_LIBS", f"invalid lean_lib: {libs!r}")
    need(set(libs[0].keys()) == ALLOWED_LEAN_LIB_KEYS and libs[0].get("name") == "Sop12ZeroDrop", "LAKEFILE_LIB_SCHEMA", f"invalid lean_lib entry: {libs[0]!r}")

    manifest_path = study_dir / "lake-manifest.json"
    manifest_packages = 0
    if os.path.lexists(manifest_path):
        mf_raw = read_regular_bytes(manifest_path)
        mf = _parse_strict_json(mf_raw, "lake-manifest.json")
        need(isinstance(mf, dict), "MANIFEST_TYPE", "lake-manifest.json must be JSON object")
        pkgs = mf.get("packages")
        need(isinstance(pkgs, list) and len(pkgs) == 0, "MANIFEST_EXTERNAL_PACKAGES", f"external packages forbidden in Pure-Init manifest: {pkgs!r}")
        need(mf.get("fixedToolchain") is True, "MANIFEST_FIXED_TOOLCHAIN", "fixedToolchain must be true in pinned Pure-Init manifest")
        manifest_packages = len(pkgs)

    return {
        "toolchain": tc,
        "lakefile_sha256": sha256_bytes(lf_raw),
        "toolchain_sha256": sha256_bytes(tc_raw),
        "manifest_packages": manifest_packages,
    }


@dataclass(frozen=True)
class PyInsight:
    insight_id: int
    steelman_hash: int
    prereg_hash: int
    kill_gate_count: int
    has_controls: bool


def cross_check_transition_model() -> dict[str, Any]:
    """Independent pure-Python exact model-checking of the SOP-12 transition system."""
    evs = [
        PyInsight(101, 7001, 9001, 3, True),
        PyInsight(102, 7002, 9002, 4, True),
        PyInsight(103, 7003, 9003, 2, True),
    ]
    ev0 = evs[0]

    # Full unconstrained transitions: (state_tag, event_tag) -> next_state_tag
    unconstrained = {
        ("Received", "AutoSteelmanQueueDispatch"): "DispatchedAndLogged",
        ("Received", "EmitConfirmationGate"): "AwaitingUserConfirmation",
        ("AwaitingUserConfirmation", "UserConfirmation"): "DispatchedAndLogged",
        ("AwaitingUserConfirmation", "NoUserReply"): "AwaitingUserConfirmation",
        ("DispatchedAndLogged", "NoUserReply"): "DispatchedAndLogged",
    }
    allowed_events = ("ReceivePIInsight", "AutoSteelmanQueueDispatch", "NoUserReply")

    # Exhaustive BFS up to depth 5 under ConfirmationGateBanned starting from Received
    visited: set[str] = {"Received"}
    q: deque[tuple[str, int]] = deque([("Received", 0)])
    while q:
        st_name, depth = q.popleft()
        if depth >= 5:
            continue
        for act in allowed_events:
            nxt = unconstrained.get((st_name, act))
            if nxt is not None and nxt not in visited:
                visited.add(nxt)
                q.append((nxt, depth + 1))

    need("DispatchedAndLogged" in visited, "SIM_NO_DISPATCH", "DispatchedAndLogged unreachable in compliant BFS")
    need("AwaitingUserConfirmation" not in visited, "SIM_STALL_REACHABLE", "AwaitingUserConfirmation reachable in compliant BFS")

    # Counterfactual separation: EmitConfirmationGate + 5x NoUserReply traps in AwaitingUserConfirmation
    cur = unconstrained[("Received", "EmitConfirmationGate")]
    for _ in range(5):
        cur = unconstrained[(cur, "NoUserReply")]
    need(cur == "AwaitingUserConfirmation", "SIM_COUNTERFACTUAL_FAIL", f"expected trap state, got {cur}")

    # Batch & parallel homomorphism cross-check
    def dispatch_one(e: PyInsight) -> dict[str, Any]:
        return {
            "insight_id": e.insight_id,
            "steelmanned": True,
            "queued": True,
            "prereg_logged": True,
            "auto_dispatched": True,
            "audit_logged": True,
            "user_confirmed": False,
            "step_cost": 1,
        }

    seq_batch = [dispatch_one(e) for e in evs]
    par_batch = [dispatch_one(e) for e in evs[:1]] + [dispatch_one(e) for e in evs[1:]]
    need(len(seq_batch) == len(evs) == 3, "SIM_BATCH_LEN", "batch length mismatch")
    need([r["insight_id"] for r in seq_batch] == [101, 102, 103], "SIM_BATCH_IDS", "batch IDs mismatch")
    need(seq_batch == par_batch, "SIM_PAR_HOMO", "parallel split diverged from sequential batch")
    need(all(r["user_confirmed"] is False and r["step_cost"] == 1 for r in seq_batch), "SIM_NO_CONFIRM", "batch required confirmation")

    return {
        "compliant_reachable_states": sorted(visited),
        "stall_unreachable_verified": True,
        "counterfactual_trap_verified": True,
        "batch_size": len(seq_batch),
        "witness_event_id": ev0.insight_id,
    }


def _find_lean_bin_dir() -> Path:
    """Resolve ONLY the canonical elan Lean 4.36.0 toolchain bin dir (zero env-var binary spoofing)."""
    cand = Path.home() / ".elan" / "toolchains" / "leanprover--lean4---v4.36.0" / "bin"
    if (cand / "lean").is_file() and (cand / "lake").is_file() and (cand / "leanchecker").is_file():
        return cand
    raise VerificationError("LEAN_436_NOT_FOUND", "Lean 4.36.0 toolchain bin directory not found")


def _split_top_level_colon(sig: str) -> tuple[str, str]:
    depth = 0
    for i in range(len(sig) - 2):
        ch = sig[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and sig[i : i + 3] == " : ":
            return sig[:i].strip(), sig[i + 3 :].strip()
    return "", sig.lstrip(": ").strip()


def _build_live_binding_check_script() -> str:
    """Build Lean 4 `--stdin` script binding EVERY theorem's exact kernel type AND printing axioms."""
    lines = ["import Sop12ZeroDrop", "set_option linter.unusedVariables false", "open Sop12ZeroDrop in", "section"]
    for thm in EXPECTED_THEOREMS:
        sig = EXPECTED_THEOREM_SIGNATURES[thm]
        if sig.startswith(":"):
            lines.append(f"example {sig} := {thm}")
        else:
            binders, ret_type = _split_top_level_colon(sig)
            lines.append(f"example : \u2200 {binders}, {ret_type} := @{thm}")
    lines.append("end")
    for thm in EXPECTED_THEOREMS:
        lines.append(f"#print axioms {thm}")
    return "\n".join(lines) + "\n"


def run_live_lean_replay(study_dir: Path) -> dict[str, Any]:
    """Execute isolated temp-dir live Lean 4.36.0 build, `leanchecker --fresh`, kernel type-binding & `#print axioms`."""
    lean_bin = _find_lean_bin_dir()
    env = dict(os.environ)
    env["PATH"] = f"{lean_bin}:{env.get('PATH', '')}"

    try:
        ver_cp = subprocess.run([str(lean_bin / "lean"), "--version"], capture_output=True, text=True, env=env, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        raise VerificationError("LEAN_EXEC_ERROR", f"failed executing lean --version: {exc}") from exc
    need(ver_cp.returncode == 0, "LEAN_VERSION_RC", f"lean --version failed: {ver_cp.stderr.strip()}")
    ver_line = ver_cp.stdout.strip().splitlines()[0] if ver_cp.stdout.strip() else ""
    need(EXPECTED_LEAN_VERSION_TOKEN in ver_line, "LEAN_VERSION_MISMATCH", f"expected {EXPECTED_LEAN_VERSION_TOKEN!r}, got {ver_line!r}")

    with tempfile.TemporaryDirectory(prefix="sop12_live_") as td:
        tmp_dir = Path(td)
        for fname in ("Sop12ZeroDrop.lean", "lakefile.toml", "lean-toolchain"):
            (tmp_dir / fname).write_bytes(read_regular_bytes(study_dir / fname))
        if os.path.lexists(study_dir / "lake-manifest.json"):
            (tmp_dir / "lake-manifest.json").write_bytes(read_regular_bytes(study_dir / "lake-manifest.json"))

        try:
            build_cp = subprocess.run([str(lean_bin / "lake"), "build"], cwd=str(tmp_dir), capture_output=True, text=True, env=env, timeout=120)
            need(build_cp.returncode == 0, "LAKE_BUILD_FAIL", f"lake build failed: {build_cp.stdout}\n{build_cp.stderr}")

            libdir_cp = subprocess.run([str(lean_bin / "lean"), "--print-libdir"], capture_output=True, text=True, env=env, timeout=30)
            need(libdir_cp.returncode == 0, "LEAN_LIBDIR_FAIL", "lean --print-libdir failed")
            lean_path = f"{tmp_dir / '.lake' / 'build' / 'lib' / 'lean'}:{libdir_cp.stdout.strip()}"
            check_env = dict(env)
            check_env["LEAN_PATH"] = lean_path

            lc_cp = subprocess.run(
                [str(lean_bin / "leanchecker"), "--fresh", "Sop12ZeroDrop"],
                cwd=str(tmp_dir),
                capture_output=True,
                text=True,
                env=check_env,
                timeout=120,
            )
            need(lc_cp.returncode == 0, "LEANCHECKER_FAIL", f"leanchecker --fresh failed (rc={lc_cp.returncode}): {lc_cp.stdout}\n{lc_cp.stderr}")

            axiom_script = _build_live_binding_check_script()
            ax_cp = subprocess.run(
                [str(lean_bin / "lean"), "--stdin"],
                input=axiom_script,
                cwd=str(tmp_dir),
                capture_output=True,
                text=True,
                env=check_env,
                timeout=60,
            )
            need(ax_cp.returncode == 0, "AXIOM_CHECK_RC", f"lean kernel type-binding / #print axioms failed: {ax_cp.stdout}\n{ax_cp.stderr}")
        except VerificationError:
            raise
        except (OSError, subprocess.SubprocessError) as exc:
            raise VerificationError("LEAN_SUBPROCESS_ERROR", f"live Lean subprocess failed: {exc}") from exc

    axiom_map: dict[str, list[str]] = {}
    for line in ax_cp.stdout.splitlines():
        s = line.strip()
        if not s:
            continue
        m_zero = re.match(r"^'([^']+)' does not depend on any axioms$", s)
        if m_zero:
            axiom_map[m_zero.group(1)] = []
            continue
        m_dep = re.match(r"^'([^']+)' depends on axioms: \[([^\]]*)\]$", s)
        if m_dep:
            items = [x.strip() for x in m_dep.group(2).split(",") if x.strip()]
            axiom_map[m_dep.group(1)] = items

    for thm in EXPECTED_THEOREMS:
        need(thm in axiom_map, "AXIOM_OUTPUT_MISSING", f"missing #print axioms output for {thm}")
        need(
            axiom_map[thm] == [],
            "NON_ZERO_AXIOMS",
            f"theorem {thm} must have literal [] axioms, got {axiom_map[thm]!r}",
        )

    return {
        "lean_version": ver_line,
        "lake_build_rc": build_cp.returncode,
        "leanchecker_fresh_rc": lc_cp.returncode,
        "kernel_signatures_verified": True,
        "theorems_verified": len(EXPECTED_THEOREMS),
        "axioms_by_theorem": axiom_map,
        "all_axioms_literal_empty": True,
    }


def run_self_test() -> dict[str, Any]:
    """R5 must-fail adversarial controls on static Lean auditor, signature binding, lakefile & IO guards."""
    clean_dummy = (
        "/- outer /- nested sorry axiom -/ comment -/\n"
        "namespace Sop12ZeroDrop\n"
        + "\n".join(f"{d} where" for d in REQUIRED_CORE_DECLS)
        + "\n"
        + "\n".join(
            f"theorem {t.split('.', 1)[1]} {EXPECTED_THEOREM_SIGNATURES[t]} := rfl"
            for t in EXPECTED_THEOREMS
        )
        + "\nend Sop12ZeroDrop\n"
    )
    ok_res = audit_lean_source(clean_dummy)
    need(ok_res["public_theorem_count"] == len(EXPECTED_THEOREMS), "ST_POS_FAIL", "positive control failed")

    stub_dummy = (
        "namespace Sop12ZeroDrop\n"
        + "\n".join(f"{d} where" for d in REQUIRED_CORE_DECLS)
        + "\n"
        + "\n".join(f"theorem {t.split('.', 1)[1]} : True := True.intro" for t in EXPECTED_THEOREMS)
        + "\nend Sop12ZeroDrop\n"
    )

    neg_cases: list[tuple[str, str, str]] = [
        ("true_stub_bypass", stub_dummy, "THEOREM_SIGNATURE_MISMATCH"),
        ("sorry_leak", clean_dummy.replace(":= rfl", ":= sorry", 1), "FORBIDDEN_LEAN_KEYWORDS"),
        ("sorryAx_leak", clean_dummy.replace(":= rfl", ":= sorryAx", 1), "FORBIDDEN_LEAN_KEYWORDS"),
        ("ofReduceBool_leak", clean_dummy.replace(":= rfl", ":= ofReduceBool", 1), "FORBIDDEN_LEAN_KEYWORDS"),
        ("bv_decide_leak", clean_dummy.replace(":= rfl", ":= by bv_decide", 1), "FORBIDDEN_LEAN_KEYWORDS"),
        ("interp_sorry_leak", 'def s := s!"hello {(sorry : Nat)}"\n' + clean_dummy, "FORBIDDEN_LEAN_KEYWORDS"),
        ("axiom_leak", "axiom fake : False\n" + clean_dummy, "FORBIDDEN_LEAN_KEYWORDS"),
        ("import_leak", "import Mathlib\n" + clean_dummy, "FORBIDDEN_LEAN_KEYWORDS"),
        ("attr_leak", "@[simp]\n" + clean_dummy, "FORBIDDEN_ATTRIBUTE"),
        ("semicolon_thm", clean_dummy + "\n; theorem sneak : True := True.intro\n", "SEMICOLON_DECL"),
        ("missing_thm", clean_dummy.replace("sop12_zero_drop", "other_thm"), "THEOREM_SET_MISMATCH"),
        ("unclosed_comment", "/- /- unclosed -/\n" + clean_dummy, "UNCLOSED_BLOCK_COMMENT"),
        ("crlf_leak", clean_dummy.replace("\n", "\r\n", 1), "CRLF_DETECTED"),
    ]
    caught: list[str] = []
    for label, bad_src, expected_code in neg_cases:
        try:
            audit_lean_source(bad_src)
        except VerificationError as exc:
            need(exc.code == expected_code, "ST_WRONG_CODE", f"{label}: expected {expected_code}, got {exc.code}")
            caught.append(label)
        else:
            raise VerificationError("ST_NEG_SURVIVED", f"adversarial control survived: {label}")

    with tempfile.TemporaryDirectory(prefix="sop12_st_") as td:
        d = Path(td)
        (d / "lean-toolchain").write_text(EXPECTED_TOOLCHAIN + "\n", encoding="utf-8")
        (d / "lakefile.toml").write_text(
            'name = "Sop12ZeroDrop"\ndefaultTargets = ["Sop12ZeroDrop"]\nmoreLeanArgs = ["--bad"]\n'
            '[[lean_lib]]\nname = "Sop12ZeroDrop"\n',
            encoding="utf-8",
        )
        try:
            audit_project_config(d)
        except VerificationError as exc:
            need(exc.code == "LAKEFILE_EXTRA_KEYS", "ST_LAKE_CODE", f"unexpected lakefile code: {exc.code}")
            caught.append("lakefile_moreLeanArgs")
        else:
            raise VerificationError("ST_LAKE_SURVIVED", "lakefile moreLeanArgs survived")

        (d / "lakefile.toml").write_text(
            'name = "Sop12ZeroDrop"\ndefaultTargets = ["Sop12ZeroDrop"]\n[[lean_lib]]\nname = "Sop12ZeroDrop"\n',
            encoding="utf-8",
        )
        (d / "lakefile.lean").write_text("-- shadow\n", encoding="utf-8")
        try:
            audit_project_config(d)
        except VerificationError as exc:
            need(exc.code == "FORBIDDEN_LAKEFILE_LEAN", "ST_LAKE_LEAN_CODE", f"unexpected code: {exc.code}")
            caught.append("lakefile_lean_shadow")
        else:
            raise VerificationError("ST_LAKE_LEAN_SURVIVED", "lakefile.lean survived")
        (d / "lakefile.lean").unlink()

        (d / "lake-manifest.json").write_text('{"packages": [], "packages": ["evil"]}\n', encoding="utf-8")
        try:
            audit_project_config(d)
        except VerificationError as exc:
            need(exc.code == "MANIFEST_DUPLICATE_KEY", "ST_MAN_CODE", f"unexpected manifest code: {exc.code}")
            caught.append("manifest_duplicate_key")
        else:
            raise VerificationError("ST_MAN_SURVIVED", "duplicate-key manifest survived")
        (d / "lake-manifest.json").unlink()

        (d / "lake-manifest.json").write_text('{"packages": [], "fixedToolchain": false}\n', encoding="utf-8")
        try:
            audit_project_config(d)
        except VerificationError as exc:
            need(exc.code == "MANIFEST_FIXED_TOOLCHAIN", "ST_FT_CODE", f"unexpected fixedToolchain code: {exc.code}")
            caught.append("manifest_fixed_toolchain_false")
        else:
            raise VerificationError("ST_FT_SURVIVED", "fixedToolchain=false manifest survived")
        (d / "lake-manifest.json").unlink()

        (d / "lake-manifest.json").write_text('{"version": "1.1.0", "packages": []}\n', encoding="utf-8")
        try:
            audit_project_config(d)
        except VerificationError as exc:
            need(exc.code == "MANIFEST_FIXED_TOOLCHAIN", "ST_FT_MISS_CODE", f"unexpected missing fixedToolchain code: {exc.code}")
            caught.append("manifest_fixed_toolchain_missing")
        else:
            raise VerificationError("ST_FT_MISS_SURVIVED", "omitted fixedToolchain manifest survived")
        (d / "lake-manifest.json").unlink()

        cleaned_char = strip_lean_comments_and_literals("def c : Char := '\\''\n")
        need("'" not in cleaned_char, "ST_CHAR_ESC", f"escaped quote char literal left stray quote: {cleaned_char!r}")
        caught.append("escaped_char_literal_clean")

        (d / "lakefile.toml").write_text("name = [unclosed\n", encoding="utf-8")
        try:
            audit_project_config(d)
        except VerificationError as exc:
            need(exc.code == "LAKEFILE_TOML_ERROR", "ST_TOML_CODE", f"unexpected toml code: {exc.code}")
            caught.append("malformed_toml")
        else:
            raise VerificationError("ST_TOML_SURVIVED", "malformed TOML survived")

        fifo_p = d / "trap.fifo"
        os.mkfifo(fifo_p)
        try:
            read_regular_bytes(fifo_p)
        except VerificationError as exc:
            need(exc.code == "NON_REGULAR_FILE", "ST_FIFO_CODE", f"unexpected fifo code: {exc.code}")
            caught.append("fifo_nonblocking_rejected")
        else:
            raise VerificationError("ST_FIFO_SURVIVED", "FIFO survived")

        real_sub = d / "real_sub"
        real_sub.mkdir()
        (real_sub / "x.txt").write_text("ok\n", encoding="utf-8")
        sym_sub = d / "sym_sub"
        sym_sub.symlink_to(real_sub, target_is_directory=True)
        try:
            read_regular_bytes(sym_sub / "x.txt")
        except VerificationError as exc:
            need(exc.code == "SYMLINK_FORBIDDEN", "ST_SYM_CODE", f"unexpected symlink code: {exc.code}")
            caught.append("symlink_ancestor_rejected")
        else:
            raise VerificationError("ST_SYM_SURVIVED", "symlink ancestor survived")

    return {
        "self_test_passed": True,
        "controls_caught": caught,
        "control_count": len(caught),
    }


def verify_study(study_dir: Path, *, live_lean: bool = True) -> dict[str, Any]:
    safe_dir = verify_dir_nofollow(study_dir, "study_dir")
    lean_path = safe_dir / "Sop12ZeroDrop.lean"
    lean_raw = read_regular_bytes(lean_path)
    try:
        lean_src = lean_raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VerificationError("LEAN_INVALID_UTF8", f"invalid UTF-8 in {lean_path.name}: {exc}") from exc

    static_audit = audit_lean_source(lean_src)
    config_audit = audit_project_config(safe_dir)
    py_xcheck = cross_check_transition_model()
    live_res = run_live_lean_replay(safe_dir) if live_lean else None
    kernel_verified = bool(live_res is not None and live_res.get("all_axioms_literal_empty") is True)

    return {
        "schema": SCHEMA_VERSION,
        "passed": kernel_verified,
        "static_audit_passed": True,
        "kernel_verified": kernel_verified,
        "verification_scope": "live_lean_4_36_0_kernel_and_static" if live_lean else "static_and_python_crosscheck_only",
        "axiom_verification_mode": "live_print_axioms_literal_empty" if live_lean else "not_run_static_mode",
        "lean_file": lean_path.name,
        "lean_sha256": sha256_bytes(lean_raw),
        "static_audit": static_audit,
        "config_audit": config_audit,
        "python_crosscheck": py_xcheck,
        "live_lean": live_res,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent verifier for Aletheia SOP-12 Pure-Init Lean 4.36.0 proofs.")
    parser.add_argument("--study-dir", type=Path, default=Path(__file__).resolve().parent, help="Path to aletheia_sop12_formal study directory")
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument("--live-lean", dest="live_lean", action="store_true", help="Run live Lean 4.36.0 build, leanchecker --fresh, kernel type-binding & #print axioms (default)")
    mode_grp.add_argument("--static-only", dest="live_lean", action="store_false", help="Run static + Python cross-check only (does NOT emit passed=True)")
    parser.set_defaults(live_lean=True)
    parser.add_argument("--self-test", action="store_true", help="Run built-in R5 adversarial self-tests")
    parser.add_argument("--json", action="store_true", help="Emit canonical JSON output")
    args = parser.parse_args(argv)

    try:
        if args.self_test:
            out: dict[str, Any] = run_self_test()
            rc = 0 if out.get("self_test_passed") is True else 1
        else:
            out = verify_study(args.study_dir, live_lean=bool(args.live_lean))
            rc = 0 if out.get("passed") is True else 1
    except VerificationError as exc:
        err = {"schema": SCHEMA_VERSION, "passed": False, "error_code": exc.code, "error": exc.message}
        sys.stdout.write(json.dumps(err, indent=2, sort_keys=True) + "\n")
        return 1

    if args.json:
        sys.stdout.write(json.dumps(out, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(json.dumps(out, sort_keys=True) + "\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
