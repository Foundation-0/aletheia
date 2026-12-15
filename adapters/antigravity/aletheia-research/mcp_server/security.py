"""Fail-closed security primitives, H4/mlabs gates, strict JSON parsing, and Lean lexer.

Stdlib-only, zero bare asserts, LF-only, R4-parity safe under `-I -B`, `-I -O -B`,
and `-I -B -W error`.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any, Sequence


MAX_JSON_DEPTH = 32
MAX_JSON_BYTES = 2 * 1024 * 1024

_SECRET_DIR_SEGMENTS = frozenset({"chabi"})
_HOME_LITERAL_RE = re.compile(r"/" + "ho" + r"me/[A-Za-z0-9_.-]+")

# H4 (0-Claude on ML/RL/quant/inference/HALO/Meta/arch/WSP/MCP-infra)
_H4_TOPIC_CI = (
    r"quantiz",
    r"\bquant\b",
    r"dequant",
    r"machine[- ]learning",
    r"reinforcement[- ]learning",
    r"\b(?:rlhf|rlvr|grpo|ppo|dpo)\b",
    r"\binference\b",
    r"post[- ]?training",
    r"fine[- ]?tun",
    r"\bq?lora\b",
    r"evolution(?:ary)?[- ]strateg",
    r"model[- ]architecture",
    r"mixture[- ]of[- ]experts",
    r"\bgguf\b",
    r"safetensors",
    r"\.slq[a-z]\b",
    r"pre[- ]?train",
    r"distillation",
    r"\bkv[- ]?cache\b",
    r"\blogits?\b",
    r"\bhalo\b",
    r"\bmeta\b",
    r"\bwsp\b",
    r"weight[- ]space",
    r"\bmcp\b",
    r"\btransformer\b",
    r"\bneural\b",
    r"\bbackprop\b",
    r"\btokenizer\b",
    r"\badapter\b",
    r"\bwishart\b",
    r"\bcaelis\b",
    r"\bsiliquant\b",
    r"\bsiliqwen\b",
    r"\bpc[-_]?wsc\b",
    r"\barch(?:itecture)?\b",
)
_H4_TOPIC_CS = (
    r"\bML\b",
    r"\bRL\b",
    r"\bES\b",
    r"\bMoE\b",
    r"\bWSP\b",
    r"\bMCP\b",
    r"\bHALO\b",
)
_H4_TOPIC_CI_RE = re.compile("|".join(_H4_TOPIC_CI), re.IGNORECASE)
_H4_TOPIC_CS_RE = re.compile("|".join(_H4_TOPIC_CS))
_H4_CLAUDE_RE = re.compile(r"(?:claude|anthropic|sonnet|opus|haiku)", re.IGNORECASE)
_ALLOWED_CLAUDE_SCOPES = frozenset({"pure-lean", "lean", "ui", "systems"})

_CRYSTAL_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_THEOREM_RE = re.compile(r"(?:^|\n)\s*(?:private\s+|protected\s+)?(?:theorem|lemma)\s+[A-Za-z_«]")
_SORRY_RE = re.compile(r"\b(?:sorry|admit)\b")
_AXIOM_DECL_RE = re.compile(r"(?:^|\n)\s*(?:private\s+|protected\s+)?axiom\s+([A-Za-z_][A-Za-z0-9_'.]*)")
_FORBIDDEN_LEAN_RE = (
    ("FORBIDDEN_IMPLEMENTED_BY", re.compile(r"@\[[^\]]*\bimplemented_by\b")),
    ("FORBIDDEN_EXTERN", re.compile(r"@\[[^\]]*\bextern\b")),
    ("FORBIDDEN_INIT_ATTR", re.compile(r"(?:@\[|attribute\s+\[)[^\]]*\b(?:builtin_)?init\b")),
    ("FORBIDDEN_UNSAFE", re.compile(r"\bunsafe\b")),
    ("FORBIDDEN_DBG", re.compile(r"\bdbg_trace\b")),
    ("FORBIDDEN_PANIC", re.compile(r"\bpanic!")),
)


class McpToolError(RuntimeError):
    """Structured fail-closed domain error returned as MCP tool error."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(f"{code}: {message}")

    def to_payload(self, tool: str) -> dict[str, Any]:
        out: dict[str, Any] = {
            "ok": False,
            "code": self.code,
            "error": self.message,
            "tool": tool,
        }
        if self.details:
            out["details"] = self.details
        return out


def canonical_sha256(obj: Any) -> str:
    """Deterministic SHA-256 over sorted canonical JSON (NaN-disallowed)."""
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise McpToolError("ERR_DUPLICATE_JSON_KEY", f"Duplicate JSON object key: {k!r}")
        out[k] = v
    return out


def _reject_nonfinite(tok: str) -> Any:
    raise McpToolError("ERR_NONFINITE_JSON", f"Non-finite JSON constant rejected: {tok!r}")


def _check_json_depth(value: Any, max_depth: int) -> None:
    stack: list[tuple[Any, int]] = [(value, 1)]
    while stack:
        cur, depth = stack.pop()
        if depth > max_depth:
            raise McpToolError("ERR_JSON_DEPTH_EXCEEDED", f"JSON nesting exceeds max depth {max_depth}")
        if isinstance(cur, dict):
            for v in cur.values():
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
        elif isinstance(cur, list):
            for v in cur:
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))


def loads_strict_json(raw: bytes | str, *, max_depth: int = MAX_JSON_DEPTH, max_bytes: int = MAX_JSON_BYTES) -> Any:
    """Parse JSON fail-closed: rejects duplicate keys, NaN/Inf, oversize payloads, and excessive depth."""
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise McpToolError("ERR_PAYLOAD_TOO_LARGE", f"JSON payload exceeds {max_bytes} bytes")
        text = raw.decode("utf-8")
    else:
        if len(raw.encode("utf-8")) > max_bytes:
            raise McpToolError("ERR_PAYLOAD_TOO_LARGE", f"JSON payload exceeds {max_bytes} bytes")
        text = raw
    val = json.loads(
        text,
        object_pairs_hook=_reject_dup_keys,
        parse_constant=_reject_nonfinite,
    )
    _check_json_depth(val, max_depth)
    return val


def contains_home_literal(text: str) -> bool:
    return bool(_HOME_LITERAL_RE.search(text))


def sanitize_error_path(path_str: str) -> str:
    home = str(Path.home())
    if path_str.startswith(home):
        return "$HOME" + path_str[len(home):]
    return path_str


def has_secret_segment(path: Path) -> bool:
    return any(part.lower() in _SECRET_DIR_SEGMENTS for part in path.parts)


def _check_no_symlink_components(path: Path, root: Path) -> None:
    """Verify neither root-to-path components nor target itself traverse symlinks."""
    rel = path.relative_to(root)
    cur = root
    for part in rel.parts:
        cur = cur / part
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode):
            raise McpToolError(
                "ERR_SYMLINK_FORBIDDEN",
                f"Symlink component rejected under confined root: {part}",
            )


def resolve_confined_path(
    raw_path: str,
    allowed_roots: Sequence[Path],
    *,
    allow_missing_leaf: bool = False,
) -> Path:
    """Confine a path strictly within `allowed_roots`, rejecting symlinks and secret dirs."""
    if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
        raise McpToolError("ERR_INVALID_PATH", "Path must be a non-empty string without NUL bytes")
    expanded = os.path.expandvars(raw_path.strip())
    candidate = Path(expanded).expanduser()
    if not candidate.is_absolute():
        candidate = (allowed_roots[0] / candidate) if allowed_roots else candidate.resolve()

    if has_secret_segment(candidate):
        raise McpToolError("ERR_SECRET_PATH_FORBIDDEN", "Access to secret path (`chabi/`) is hard-blocked")

    # Normalize lexical `..` without following symlinks first.
    norm = Path(os.path.normpath(str(candidate)))
    if has_secret_segment(norm):
        raise McpToolError("ERR_SECRET_PATH_FORBIDDEN", "Access to secret path (`chabi/`) is hard-blocked")

    matched_root: Path | None = None
    for root in allowed_roots:
        resolved_root = root.resolve()
        try:
            norm.relative_to(resolved_root)
            matched_root = resolved_root
            break
        except ValueError:
            continue

    if matched_root is None:
        raise McpToolError(
            "ERR_PATH_OUTSIDE_ROOT",
            f"Path escapes allowed roots: {sanitize_error_path(str(norm))}",
        )

    _check_no_symlink_components(norm, matched_root)
    if not allow_missing_leaf and not norm.exists():
        raise McpToolError("ERR_NOT_FOUND", f"Path does not exist: {sanitize_error_path(str(norm))}")
    return norm


def read_regular_file_nofollow(path: Path, *, max_bytes: int = 2 * 1024 * 1024) -> bytes:
    """Read a regular file safely with O_NOFOLLOW + fstat(S_ISREG) + size cap."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(path), flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise McpToolError("ERR_SYMLINK_FORBIDDEN", f"Refusing symlink target: {path.name}") from exc
        if exc.errno == errno.ENOENT:
            raise McpToolError("ERR_NOT_FOUND", f"File not found: {path.name}") from exc
        raise McpToolError("ERR_IO", f"Cannot open {path.name}: {exc.strerror or exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise McpToolError("ERR_NON_REGULAR_FILE", f"Target is not a regular file: {path.name}")
        if st.st_size > max_bytes:
            raise McpToolError("ERR_FILE_TOO_LARGE", f"File {path.name} exceeds {max_bytes} byte cap")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise McpToolError("ERR_FILE_TOO_LARGE", f"File {path.name} exceeded {max_bytes} byte cap while reading")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def validate_crystal_name(name: str) -> str:
    if not isinstance(name, str) or not _CRYSTAL_NAME_RE.fullmatch(name.strip()):
        raise McpToolError(
            "ERR_INVALID_CRYSTAL_NAME",
            "Crystal name must match ^[A-Za-z0-9_-]{1,64}$ (no path separators)",
        )
    return name.strip()


def check_h4_forbidden(family: str, prompt: str, model: str | None = None, scope: str | None = None) -> str | None:
    """Hard-coded H4 (0-Claude on ML/RL/quant/inference/HALO/Meta/arch/WSP/MCP-infra) check.

    Returns a denial reason string if blocked, or None if allowed.
    """
    fam_s = (family or "").strip()
    mod_s = (model or "").strip()
    is_claude = bool(_H4_CLAUDE_RE.search(fam_s) or _H4_CLAUDE_RE.search(mod_s))
    if not is_claude:
        return None
    topic_hit = _H4_TOPIC_CI_RE.search(prompt or "") or _H4_TOPIC_CS_RE.search(prompt or "")
    if topic_hit:
        return (
            f"[H4-BLOCKED] Claude (`family={fam_s!r}`, `model={mod_s!r}`) is strictly forbidden on "
            f"ML/RL/quant/inference/HALO/Meta/arch/WSP/MCP work (matched `{topic_hit.group(0)}`). "
            "Reroute to `qwen` (`qwen4-max`), `devin`, `vibe`, `muse`, or `hermes`."
        )
    norm_scope = (scope or "").strip().lower()
    if norm_scope not in _ALLOWED_CLAUDE_SCOPES:
        return (
            f"[H4-BLOCKED] Claude requires an explicit non-ML `--scope` in "
            f"{sorted(_ALLOWED_CLAUDE_SCOPES)} (got {scope!r}). "
            "Reroute to `qwen`, `devin`, `vibe`, or `hermes`."
        )
    return None


def check_modal_profile_allowed(profile: str) -> str | None:
    """Hard-block `mlabs` unconditionally; allow ONLY `ahraz-arifuddin`."""
    prof = (profile or "").strip()
    if "mlabs" in prof.lower():
        return (
            "[MODAL-MLABS-BLOCKED] Modal profile `mlabs` is STRICTLY FORBIDDEN "
            "(Zero-Tolerance). Use `--profile ahraz-arifuddin` ONLY."
        )
    if prof != "ahraz-arifuddin":
        return (
            f"[MODAL-PROFILE-BLOCKED] Only `--profile ahraz-arifuddin` is permitted "
            f"(got {prof!r})."
        )
    return None


def strip_lean_comments_and_strings(src: str) -> str:
    """Strip Lean 4 comments, strings, raw strings, guillemets, and Char literals while preserving newlines.

    Closes live quote-desync bypasses (`def c : Char := '"'`, `r#"\\""#`, `«"»`, nested `/- -/`)
    ported from Proven-Commons/mcproof PR #19, while preserving identifier primes (`x'`).
    """
    out: list[str] = []
    n = len(src)
    i = 0
    block_depth = 0
    while i < n:
        ch = src[i]
        if block_depth > 0:
            if ch == "/" and i + 1 < n and src[i + 1] == "-":
                block_depth += 1
                out.append("  ")
                i += 2
            elif ch == "-" and i + 1 < n and src[i + 1] == "/":
                block_depth -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        # Block comment start
        if ch == "/" and i + 1 < n and src[i + 1] == "-":
            block_depth = 1
            out.append("  ")
            i += 2
            continue

        # Line comment start
        if ch == "-" and i + 1 < n and src[i + 1] == "-":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Raw string r#"..."# (with k >= 0 hashes)
        if ch == "r" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            j = i + 1
            while j < n and src[j] == "#":
                j += 1
            if j > i + 1 and j < n and src[j] == '"':
                hashes = j - (i + 1)
                closing = '"' + ("#" * hashes)
                out.append(" " * (j - i + 1))
                i = j + 1
                while i < n:
                    if src.startswith(closing, i):
                        out.append(" " * len(closing))
                        i += len(closing)
                        break
                    out.append("\n" if src[i] == "\n" else " ")
                    i += 1
                continue

        # Guillemet identifier «...»
        if ch == "«":
            out.append(" ")
            i += 1
            while i < n and src[i] != "»":
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append(" ")
                i += 1
            continue

        # Double-quoted string literal "..."
        if ch == '"':
            out.append(" ")
            i += 1
            while i < n:
                c = src[i]
                if c == "\\" and i + 1 < n:
                    out.append(" ")
                    out.append("\n" if src[i + 1] == "\n" else " ")
                    i += 2
                    continue
                if c == '"':
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue

        # Lean Char literal ('a', '"', '\'', '\n', '\x41', '\u0041') — skip identifier primes like x'
        if ch == "'" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            if i + 2 < n and src[i + 1] != "\\" and src[i + 1] != "\n" and src[i + 2] == "'":
                out.append("   ")
                i += 3
                continue
            if i + 3 < n and src[i + 1] == "\\":
                # Escaped char literal up to next unescaped single quote on same line (max 10 chars)
                end_q = src.find("'", i + 3, min(n, i + 12))
                if end_q != -1 and "\n" not in src[i:end_q]:
                    out.append(" " * (end_q - i + 1))
                    i = end_q + 1
                    continue

        out.append(ch)
        i += 1

    return "".join(out)


def scan_lean_source(src: str) -> dict[str, Any]:
    """Static proof-carrying Lean 4 source scan (zero sorry, axiom decls, forbidden constructs)."""
    stripped = strip_lean_comments_and_strings(src)
    theorem_count = len(_THEOREM_RE.findall(stripped))
    sorry_lines: list[int] = []
    for lineno, line in enumerate(stripped.splitlines(), start=1):
        if _SORRY_RE.search(line):
            sorry_lines.append(lineno)
    axioms = sorted(set(_AXIOM_DECL_RE.findall(stripped)))
    forbidden: list[str] = []
    for rule_id, rx in _FORBIDDEN_LEAN_RE:
        if rx.search(stripped):
            forbidden.append(rule_id)
    return {
        "theorem_count": theorem_count,
        "sorry_count": len(sorry_lines),
        "sorry_lines": sorry_lines[:20],
        "axioms": axioms,
        "forbidden_constructs": forbidden,
    }
