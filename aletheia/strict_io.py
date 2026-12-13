"""
R1/R2/R3-clean strict JSON, validation, hashing, and hygiene pattern primitives.

Zero bare asserts (100% python3 -O parity). Leak patterns are assembled programmatically
so this module never contains literal personal path or secret tokens.
"""
from __future__ import annotations

import errno
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
from typing import Any

from ._strict_zone_b import open_or_create_dir_chain_nofollow, open_regular_file

_EXACT_ZERO_LITERAL_RE = re.compile(r"\A[+-]?0+(?:\.0*)?(?:[eE][+-]?\d+)?\Z")


class AletheiaError(ValueError):
    """Explicit structured validation error (never stripped by python3 -O)."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def require_ok(cond: bool, code: str, message: str) -> None:
    """Explicit non-assert guard for all TCB / verification paths."""
    if not cond:
        raise AletheiaError(code, message)


def _literal_denotes_exact_zero(literal: str) -> bool:
    """True when a decimal float literal denotes exactly zero, without unbounded Decimal exponent overflow."""
    return _EXACT_ZERO_LITERAL_RE.match(literal) is not None


def canonical_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _require_no_lone_surrogates(value: Any) -> None:
    """Reject lone surrogates in any parsed string (they crash later UTF-8 encodes).

    Iterative stack walk with an explicit depth cap: the C JSON parser accepts
    arbitrarily deep nesting, and a recursive walk would crash with an uncaught
    RecursionError instead of failing closed.
    """
    stack: list[tuple[Any, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 10_000:
            raise AletheiaError("JSON_DEPTH_EXCEEDED", "JSON nesting exceeds depth cap")
        if isinstance(item, str):
            if any(0xD800 <= ord(ch) <= 0xDFFF for ch in item):
                raise AletheiaError("JSON_LONE_SURROGATE", "lone surrogate in JSON string")
        elif isinstance(item, dict):
            for key, sub in item.items():
                stack.append((key, depth + 1))
                stack.append((sub, depth + 1))
        elif isinstance(item, list):
            for sub in item:
                stack.append((sub, depth + 1))


def parse_strict_json_text(
    raw_text: str,
    *,
    allow_float: bool = True,
    require_object: bool = True,
) -> Any:
    """
    R1/R3 strict JSON parser:
      - Rejects empty/blank strings
      - Rejects duplicate keys anywhere in the JSON tree
      - Rejects NaN, Infinity, -Infinity, including respelled overflow such as 1e999
      - Rejects a literal that silently underflows to zero, such as 1e-999
      - Rejects lone surrogates in strings
      - Optionally rejects floats (allow_float=False)
      - Optionally requires top-level JSON object (dict).
    """
    if not isinstance(raw_text, str) or len(raw_text.strip()) == 0:
        raise AletheiaError("EMPTY_JSON_INPUT", "JSON text must be non-empty")

    def reject_constant(s: str) -> Any:
        raise AletheiaError("JSON_CONSTANT_FORBIDDEN", f"non-standard JSON constant forbidden: {s!r}")

    def reject_float(s: str) -> Any:
        raise AletheiaError("JSON_FLOAT_FORBIDDEN", f"float literal forbidden in exact JSON: {s!r}")

    def finite_float(s: str) -> float:
        value = float(s)
        if not math.isfinite(value):
            raise AletheiaError("JSON_FLOAT_NOT_FINITE", f"non-finite float literal forbidden: {s!r}")
        if value == 0.0 and not _literal_denotes_exact_zero(s):
            raise AletheiaError("JSON_FLOAT_UNDERFLOW", f"float literal underflows to zero: {s!r}")
        return value

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise AletheiaError("JSON_DUPLICATE_KEY", f"duplicate JSON key: {k!r}")
            out[k] = v
        return out

    kwargs: dict[str, Any] = {
        "parse_constant": reject_constant,
        "object_pairs_hook": reject_duplicate_keys,
    }
    if not allow_float:
        kwargs["parse_float"] = reject_float
    else:
        kwargs["parse_float"] = finite_float

    try:
        obj = json.loads(raw_text, **kwargs)
    except AletheiaError:
        raise
    except Exception as exc:
        raise AletheiaError("JSON_SYNTAX_ERROR", str(exc)) from exc

    _require_no_lone_surrogates(obj)

    if require_object and not isinstance(obj, dict):
        raise AletheiaError("JSON_ROOT_NOT_OBJECT", "top-level JSON payload must be an object")
    return obj


def loads_strict_json(
    raw_text: str,
    *,
    allow_float: bool = True,
    require_object: bool = False,
) -> Any:
    """
    Drop-in strict JSON loader (v1.4, reverse-extracted from warp-drive `server.py` & `WD-LEDGER-01`):
      - Rejects duplicate keys at EVERY nesting depth via `object_pairs_hook`
      - Rejects non-RFC-8259 `NaN`, `Infinity`, `-Infinity` via `parse_constant`
      - Optionally rejects floats (`allow_float=False`) and non-object roots (`require_object=True`).
    """
    return parse_strict_json_text(raw_text, allow_float=allow_float, require_object=require_object)


def load_strict_json_file(
    path: Path,
    *,
    allow_float: bool = True,
    require_object: bool = True,
    max_bytes: int = 32 * 1024 * 1024,
) -> Any:
    raw = open_regular_file(
        path,
        str(path),
        err_cls=AletheiaError,
        max_bytes=max_bytes,
        path_code="INVALID_PATH",
        not_reg_code="FILE_NOT_FOUND",
        io_code="FILE_NOT_FOUND",
        too_large_code="FILE_TOO_LARGE",
    )
    require_ok(b"\r\n" not in raw, "CRLF_LINE_ENDINGS", f"CRLF line endings detected in {path}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AletheiaError("INVALID_UTF8", f"file {path} is not valid UTF-8: {exc}") from exc
    return parse_strict_json_text(text, allow_float=allow_float, require_object=require_object)


def load_strict_jsonl_file(
    path: Path,
    *,
    allow_float: bool = True,
    require_object: bool = True,
    max_bytes: int = 32 * 1024 * 1024,
) -> list[Any]:
    """
    Strict line-delimited JSONL loader (v1.4, closes `WD-LEDGER-01`):
      - Symlink-refusing, non-blocking `O_NOFOLLOW` + `fstat` regular-file bounded read
      - Rejects CRLF line endings and invalid UTF-8
      - Rejects whitespace-only non-empty tampered files (empty 0-byte file returns `[]`)
      - Rejects blank interior lines, duplicate keys at any depth, and `NaN`/`Infinity`.
    """
    raw = open_regular_file(
        path,
        str(path),
        err_cls=AletheiaError,
        max_bytes=max_bytes,
        path_code="INVALID_PATH",
        not_reg_code="FILE_NOT_FOUND",
        io_code="FILE_NOT_FOUND",
        too_large_code="FILE_TOO_LARGE",
    )
    require_ok(b"\r\n" not in raw, "CRLF_LINE_ENDINGS", f"CRLF line endings detected in {path}")
    if len(raw) == 0:
        return []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AletheiaError("INVALID_UTF8", f"file {path} is not valid UTF-8: {exc}") from exc
    if len(text.strip()) == 0:
        raise AletheiaError("JSONL_WHITESPACE_ONLY", f"whitespace-only non-empty JSONL file: {path}")
    records: list[Any] = []
    lines = text[:-1].split("\n") if text.endswith("\n") else text.split("\n")
    for lineno, line in enumerate(lines, start=1):
        if len(line.strip()) == 0:
            raise AletheiaError("JSONL_BLANK_LINE", f"blank line at {path}:{lineno}")
        try:
            records.append(loads_strict_json(line, allow_float=allow_float, require_object=require_object))
        except AletheiaError as exc:
            raise AletheiaError(exc.code, f"{path}:{lineno}: {exc.message}") from exc
    return records


def personal_path_regexes() -> list[tuple[str, re.Pattern[str]]]:
    """
    Build personal filesystem path regexes programmatically so static scanners never
    self-trigger on this module's own source code.
    """
    slash = chr(47)
    bslash = chr(92)
    unix_home = slash + "ho" + "me" + slash + r"[A-Za-z0-9._-]+"
    mac_users = slash + "Us" + "ers" + slash + r"[A-Za-z0-9._-]+"
    win_users = r"[A-Za-z]:" + bslash + bslash + "Us" + "ers" + bslash + bslash + r"[A-Za-z0-9._-]+"
    return [
        ("unix_home_path", re.compile(unix_home)),
        ("macos_users_path", re.compile(mac_users)),
        ("windows_users_path", re.compile(win_users)),
    ]


def credential_regexes() -> list[tuple[str, re.Pattern[str]]]:
    """Build secret/credential detection regexes programmatically (no literal tokens in source)."""
    gh_p = "gh" + "p_" + r"[A-Za-z0-9]{20,}"
    gh_o = "gh" + "o_" + r"[A-Za-z0-9]{20,}"
    gh_pat = "github_" + "pat_" + r"[A-Za-z0-9_]{20,}"
    aws_k = "AK" + "IA" + r"[0-9A-Z]{16}"
    openai_k = "sk" + "-proj-" + r"[A-Za-z0-9_-]{20,}"
    priv_key = "-----BEGIN " + r"(?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
    return [
        ("github_classic_pat", re.compile(gh_p)),
        ("github_oauth_token", re.compile(gh_o)),
        ("github_fine_grained_pat", re.compile(gh_pat)),
        ("aws_access_key", re.compile(aws_k)),
        ("openai_project_key", re.compile(openai_k)),
        ("private_key_block", re.compile(priv_key)),
    ]


def scan_text_for_leaks(text: str) -> list[dict[str, Any]]:
    """Return list of personal-path or credential leak matches in text."""
    findings: list[dict[str, Any]] = []
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = norm[:-1].split("\n") if norm.endswith("\n") else norm.split("\n")
    for lineno, line in enumerate(lines, start=1):
        for label, rx in personal_path_regexes():
            if rx.search(line) is not None:
                findings.append({"kind": "personal_path", "rule": label, "line": lineno})
        for label, rx in credential_regexes():
            if rx.search(line) is not None:
                findings.append({"kind": "credential", "rule": label, "line": lineno})
    return findings


def write_lf_text(path: Path, text: str) -> None:
    """Write UTF-8 text with strict LF line endings using ancestor `O_DIRECTORY|O_NOFOLLOW` + leaf `O_NOFOLLOW` + `fstat`."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    payload = normalized.encode("utf-8")
    parent_fd, leaf = open_or_create_dir_chain_nofollow(
        path,
        "write_lf_text",
        err_cls=AletheiaError,
        path_code="INVALID_PATH",
        io_code="WRITE_FAILED",
        symlink_code="SYMLINK_FORBIDDEN",
    )
    base_flags = os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd: int | None = None
    try:
        try:
            st_l = os.lstat(leaf, dir_fd=parent_fd)
        except FileNotFoundError:
            st_l = None
        except OSError as exc:
            raise AletheiaError("WRITE_FAILED", f"cannot lstat {path}: {exc}") from exc
        if st_l is not None:
            if stat.S_ISLNK(st_l.st_mode):
                raise AletheiaError("SYMLINK_FORBIDDEN", f"refusing to write symlink leaf: {path}")
            require_ok(stat.S_ISREG(st_l.st_mode), "NOT_REGULAR_FILE", f"refusing to write non-regular file: {path}")
            open_flags = base_flags
        else:
            open_flags = base_flags | os.O_CREAT | os.O_EXCL
        try:
            fd = os.open(leaf, open_flags, 0o644, dir_fd=parent_fd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise AletheiaError("SYMLINK_FORBIDDEN", f"refusing to write symlink leaf: {path}") from exc
            raise AletheiaError("WRITE_FAILED", f"cannot safely open {path} with O_NOFOLLOW: {exc}") from exc
        try:
            st = os.fstat(fd)
        except OSError as exc:
            raise AletheiaError("WRITE_FAILED", f"cannot fstat {path}: {exc}") from exc
        require_ok(stat.S_ISREG(st.st_mode), "NOT_REGULAR_FILE", f"refusing to write non-regular file: {path}")
        if st_l is not None and (st.st_dev != st_l.st_dev or st.st_ino != st_l.st_ino):
            raise AletheiaError("SYMLINK_FORBIDDEN", f"leaf identity changed during open: {path}")
        try:
            os.ftruncate(fd, 0)
            view = memoryview(payload)
            written = 0
            while written < len(view):
                n = os.write(fd, view[written:])
                require_ok(n > 0, "WRITE_FAILED", f"short write to {path}")
                written += n
        except OSError as exc:
            raise AletheiaError("WRITE_FAILED", f"write failed for {path}: {exc}") from exc
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.close(parent_fd)
        except OSError:
            pass
