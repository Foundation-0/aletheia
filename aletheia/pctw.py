#!/usr/bin/env python3
"""
`aletheia.pctw`: Claim-to-Witness Tomography over on-disk bundles (`aletheia pctw-check`).

A bundle is a directory of witness files (Lean sources, Python verifiers, JSON
certificates, README prose, an optional `SHA256SUMS`). A manifest lists the
claims the bundle makes and names the witness that should back each one. This
module checks every claim against the bytes on disk and reports one finding per
broken binding. It never imports, executes or compiles a witness: Lean and
Python sources are read as text and parsed with `ast` or a comment/string-aware
lexer, and all quantitative comparisons use `fractions.Fraction`.

`aletheia.claim_witness` validates a self-describing claim-witness certificate;
this module instead audits an external manifest against the files of a bundle.

Python 3 stdlib only. No floats on comparison paths, no bare asserts, and the
same report under `python3 -I -B`, `python3 -I -O -B` and `python3 -I -B -W error`.

Usage:
  aletheia pctw-check <bundle_dir> --manifest <manifest.json> [--json]
"""
from __future__ import annotations

import ast
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
import warnings

SCHEMA_VERSION = "aletheia.pctw.v1"

FINDING_CODES = (
    "SHA_MISMATCH",
    "MISSING_WITNESS",
    "PATH_TRAVERSAL",
    "JSON_VALUE_MISMATCH",
    "THEOREM_COUNT_MISMATCH",
    "LEAN_FORBIDDEN_TOKEN",
    "LEAN_IMPORT_VIOLATION",
    "PY_BARE_ASSERT",
    "PY_STDLIB_VIOLATION",
    "PY_NONDETERMINISM",
    "PROSE_DRIFT",
    "RATIONAL_IDENTITY_FAIL",
)

# Structural codes: the manifest itself is unusable, or a witness cannot be parsed.
STRUCTURAL_CODES = (
    "MANIFEST_INVALID",
    "WITNESS_UNREADABLE",
)

CLAIM_TYPES = (
    "json_exact",
    "json_fraction",
    "lean_witness",
    "python_witness",
    "prose_binding",
    "rational_identity",
)

LEAN_FORBIDDEN_WORDS = (
    "sorry",
    "admit",
    "axiom",
    "opaque",
    "unsafe",
    "implemented_by",
    "extern",
    "native_decide",
)

# Exact module roots of the running interpreter's standard library (Python >= 3.10).
STDLIB_ROOTS = frozenset(sys.stdlib_module_names) | frozenset({"__future__"})

NONDET_CALLS = frozenset({
    "time.time",
    "time.time_ns",
    "datetime.now",
    "datetime.utcnow",
    "datetime.today",
    "date.today",
    "uuid.uuid1",
    "uuid.uuid4",
    "os.urandom",
    "os.getrandom",
})
NONDET_PREFIXES = ("random.", "secrets.")

MAX_WITNESS_BYTES = 16 * 1024 * 1024
MAX_RATIONAL_CHARS = 1024
_HEX64 = re.compile(r"[0-9a-f]{64}")
_RATIONAL_RE = re.compile(r"[+-]?[0-9]+(?:/[0-9]+|\.[0-9]+)?")
_IDENT_CHAR = re.compile(r"[A-Za-z0-9_'!?]")
_LEAN_CHAR_LIT = re.compile(r"'(?:\\(?:u\{[0-9A-Fa-f]+\}|x[0-9A-Fa-f]{2}|.)|[^\\'\n])'")
_LEAN_RAW_STR_OPEN = re.compile(r'r(#*)"')


class ManifestError(ValueError):
    """Raised for a manifest that cannot be audited at all."""


def _finding(code: str, claim_id: str, detail: str) -> dict[str, str]:
    return {"code": code, "severity": "error", "claim_id": claim_id, "detail": detail}


def _word_pattern(word: str) -> re.Pattern[str]:
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_])")


# ---------------------------------------------------------------------------
# Lean lexing
# ---------------------------------------------------------------------------

def _blank(text: str) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in text)


def _prev_is_ident(src: str, i: int) -> bool:
    return i > 0 and _IDENT_CHAR.match(src[i - 1]) is not None


def strip_lean_comments(src: str) -> str:
    """Blank Lean comments, string literals and char literals.

    Line comments (`--`), nested block comments (`/- ... -/`, including doc
    comments), ordinary strings with escapes, raw strings (`r"..."`,
    `r#"..."#`) and char literals (`'"'`) are replaced by spaces, keeping
    newlines and quote delimiters, so keyword scans only see code. An
    unterminated block comment or string blanks the rest of the file.
    """
    out: list[str] = []
    i = 0
    n = len(src)
    depth = 0
    while i < n:
        if depth > 0:
            if src.startswith("/-", i):
                depth += 1
                out.append("  ")
                i += 2
            elif src.startswith("-/", i):
                depth -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            continue
        if src.startswith("--", i):
            j = src.find("\n", i)
            if j == -1:
                j = n
            out.append(" " * (j - i))
            i = j
            continue
        if src.startswith("/-", i):
            depth = 1
            out.append("  ")
            i += 2
            continue
        if src[i] == "r" and not _prev_is_ident(src, i):
            m = _LEAN_RAW_STR_OPEN.match(src, i)
            if m is not None:
                closer = '"' + m.group(1)
                end = src.find(closer, m.end())
                body_end = n if end == -1 else end
                out.append(" " * (m.end() - i - 1) + '"' + _blank(src[m.end():body_end]))
                if end != -1:
                    out.append('"' + " " * (len(closer) - 1))
                i = body_end if end == -1 else end + len(closer)
                continue
        if src[i] == "'" and not _prev_is_ident(src, i):
            m = _LEAN_CHAR_LIT.match(src, i)
            if m is not None:
                out.append("'" + " " * (m.end() - i - 2) + "'")
                i = m.end()
                continue
        if src[i] == '"':
            j = i + 1
            closed = False
            while j < n:
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == '"':
                    closed = True
                    break
                j += 1
            j = min(j, n)
            out.append('"' + _blank(src[i + 1:j]))
            if closed:
                out.append('"')
                j += 1
            i = j
            continue
        out.append(src[i])
        i += 1
    return "".join(out)


def lean_theorem_names(stripped: str) -> list[str]:
    """Declared `theorem` / `lemma` names in comment-stripped Lean source."""
    pat = r"(?<![A-Za-z0-9_.])(?:theorem|lemma)(?![A-Za-z0-9_'])\s+([A-Za-z_][A-Za-z0-9_.']*)"
    return [m.group(1) for m in re.finditer(pat, stripped)]


def lean_imports(stripped: str) -> list[str]:
    """Module names named by `import` commands (also `public import`, `import all`)."""
    mods: list[str] = []
    for m in re.finditer(r"(?<![A-Za-z0-9_.])import(?![A-Za-z0-9_'])([^\n]*)", stripped):
        for tok in m.group(1).split():
            if tok != "all":
                mods.append(tok)
    return mods


# ---------------------------------------------------------------------------
# Exact values
# ---------------------------------------------------------------------------

def resolve_json_path(doc: Any, path: str) -> Any:
    """Resolve a dotted/bracketed path such as `a.b[0].c` against parsed JSON."""
    if not isinstance(path, str) or not path:
        raise KeyError(path)
    current = doc
    for token in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        if token.startswith("["):
            idx = int(token[1:-1])
            if not isinstance(current, list) or idx >= len(current):
                raise KeyError(path)
            current = current[idx]
        else:
            if not isinstance(current, dict) or token not in current:
                raise KeyError(path)
            current = current[token]
    return current


def to_fraction(value: Any) -> Fraction:
    """Exact conversion of an int or a `p`, `p/q` or finite-decimal string.

    Floats, bools, exponents, whitespace and strings over `MAX_RATIONAL_CHARS`
    are rejected, so a witness cannot smuggle rounding or force a huge integer.
    """
    if isinstance(value, bool):
        raise ValueError("bool is not a quantitative value")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        if len(value) > MAX_RATIONAL_CHARS or _RATIONAL_RE.fullmatch(value) is None:
            raise ValueError("not an exact rational literal: %r" % (value[:64],))
        return Fraction(value)
    raise ValueError("unsupported quantitative value of type %s" % type(value).__name__)


def json_exact_equal(actual: Any, expected: Any) -> bool:
    """Type-strict JSON equality: bool is not int, floats never match."""
    if isinstance(actual, float) or isinstance(expected, float):
        return False
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(json_exact_equal(a, e) for a, e in zip(actual, expected))
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(json_exact_equal(actual[k], expected[k]) for k in actual)
    return actual == expected


# ---------------------------------------------------------------------------
# File access
# ---------------------------------------------------------------------------

def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_witness_path(bundle_dir: Path, rel: Any) -> Path | None:
    """Resolve `rel` inside `bundle_dir`; None for absolute, escaping or non-string paths."""
    if not isinstance(rel, str) or not rel or "\x00" in rel or Path(rel).is_absolute():
        return None
    base = bundle_dir.resolve()
    candidate = (base / rel).resolve()
    if candidate != base and base not in candidate.parents:
        return None
    return candidate


class _Witness:
    """Locate and read one witness, recording PATH/MISSING/UNREADABLE findings."""

    def __init__(self, bundle_dir: Path, findings: list[dict[str, str]]):
        self.bundle_dir = bundle_dir
        self.findings = findings

    def path(self, rel: Any, claim_id: str) -> Path | None:
        p = _safe_witness_path(self.bundle_dir, rel)
        if p is None:
            self.findings.append(_finding("PATH_TRAVERSAL", claim_id, str(rel)))
            return None
        if not p.is_file():
            self.findings.append(_finding("MISSING_WITNESS", claim_id, rel))
            return None
        return p

    def text(self, rel: Any, claim_id: str) -> str | None:
        p = self.path(rel, claim_id)
        if p is None:
            return None
        try:
            if p.stat().st_size > MAX_WITNESS_BYTES:
                raise ValueError("larger than %d bytes" % MAX_WITNESS_BYTES)
            return p.read_text(encoding="utf-8")
        except (OSError, UnicodeError, ValueError) as exc:
            self.findings.append(_finding("WITNESS_UNREADABLE", claim_id, "%s: %s" % (rel, type(exc).__name__)))
            return None

    def json(self, rel: Any, claim_id: str) -> tuple[bool, Any]:
        text = self.text(rel, claim_id)
        if text is None:
            return False, None
        try:
            return True, json.loads(text)
        except ValueError as exc:
            self.findings.append(_finding("WITNESS_UNREADABLE", claim_id, "%s: invalid JSON (%s)" % (rel, type(exc).__name__)))
            return False, None


# ---------------------------------------------------------------------------
# Manifest validation
# ---------------------------------------------------------------------------

_REQUIRED_KEYS = {
    "json_exact": ("witness", "json_path", "expected"),
    "json_fraction": ("witness", "json_path", "expected"),
    "lean_witness": ("witness", "theorem_count"),
    "python_witness": ("witness",),
    "prose_binding": ("checks",),
    "rational_identity": ("witness", "lhs", "rhs"),
}


def validate_manifest(manifest: Any) -> list[dict[str, str]]:
    """Structural checks that must hold before any claim is evaluated."""
    out: list[dict[str, str]] = []
    if not isinstance(manifest, dict):
        return [_finding("MANIFEST_INVALID", "manifest", "manifest must be a JSON object")]
    witnesses = manifest.get("witnesses", [])
    claims = manifest.get("claims", [])
    if not isinstance(witnesses, list) or not isinstance(claims, list):
        return [_finding("MANIFEST_INVALID", "manifest", "'witnesses' and 'claims' must be lists")]
    if not witnesses and not claims:
        out.append(_finding("MANIFEST_INVALID", "manifest", "manifest declares no witnesses and no claims"))
    for idx, w in enumerate(witnesses):
        if not isinstance(w, dict) or not isinstance(w.get("path"), str):
            out.append(_finding("MANIFEST_INVALID", "witnesses[%d]" % idx, "witness needs a string 'path'"))
        elif "sha256" in w and (not isinstance(w["sha256"], str) or _HEX64.fullmatch(w["sha256"]) is None):
            out.append(_finding("MANIFEST_INVALID", "witnesses[%d]" % idx, "sha256 must be 64 lowercase hex digits"))
    seen: set[str] = set()
    for idx, c in enumerate(claims):
        label = "claims[%d]" % idx
        if not isinstance(c, dict):
            out.append(_finding("MANIFEST_INVALID", label, "claim must be an object"))
            continue
        cid = c.get("claim_id")
        if not isinstance(cid, str) or not cid:
            out.append(_finding("MANIFEST_INVALID", label, "claim needs a non-empty string 'claim_id'"))
            continue
        if cid in seen:
            out.append(_finding("MANIFEST_INVALID", cid, "duplicate claim_id"))
        seen.add(cid)
        ctype = c.get("claim_type")
        if ctype not in _REQUIRED_KEYS:
            out.append(_finding("MANIFEST_INVALID", cid, "unknown claim_type %r" % (ctype,)))
            continue
        missing = [k for k in _REQUIRED_KEYS[ctype] if k not in c]
        if missing:
            out.append(_finding("MANIFEST_INVALID", cid, "missing keys: " + ", ".join(missing)))
            continue
        if ctype == "lean_witness":
            tc = c["theorem_count"]
            if isinstance(tc, bool) or not isinstance(tc, int) or tc < 0:
                out.append(_finding("MANIFEST_INVALID", cid, "theorem_count must be a non-negative integer"))
            if not isinstance(c.get("theorems", []), list) or not isinstance(c.get("allowed_imports", []), list):
                out.append(_finding("MANIFEST_INVALID", cid, "'theorems' and 'allowed_imports' must be lists"))
        if ctype == "prose_binding":
            checks = c["checks"]
            if not isinstance(checks, list) or not checks or not all(isinstance(s, dict) and isinstance(s.get("tag"), str) for s in checks):
                out.append(_finding("MANIFEST_INVALID", cid, "'checks' must be a non-empty list of objects with a string 'tag'"))
        if ctype == "rational_identity":
            for side in ("lhs", "rhs"):
                terms = c[side]
                if not isinstance(terms, list) or not terms or not all(isinstance(t, dict) and "path" in t and "coeff" in t for t in terms):
                    out.append(_finding("MANIFEST_INVALID", cid, "'%s' must be a non-empty list of {path, coeff}" % side))
    return out


# ---------------------------------------------------------------------------
# Claim checks (each returns the number of checks it performed)
# ---------------------------------------------------------------------------

def _verify_sha256sums(bundle_dir: Path, wit: _Witness, findings: list[dict[str, str]]) -> int:
    sums = bundle_dir / "SHA256SUMS"
    if not sums.is_file():
        return 0
    text = wit.text("SHA256SUMS", "sha256sums")
    if text is None:
        return 1
    count = 0
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        count += 1
        parts = line.split(None, 1)
        if len(parts) != 2 or _HEX64.fullmatch(parts[0]) is None:
            findings.append(_finding("SHA_MISMATCH", "sha256sums", "malformed SHA256SUMS line %d" % lineno))
            continue
        digest, rel = parts[0], parts[1].strip()
        if rel.startswith("*"):
            rel = rel[1:]
        p = _safe_witness_path(bundle_dir, rel)
        if p is None:
            findings.append(_finding("PATH_TRAVERSAL", "sha256sums", rel))
        elif not p.is_file():
            findings.append(_finding("MISSING_WITNESS", "sha256sums", "SHA256SUMS entry missing: " + rel))
        elif _sha256_file(p) != digest:
            findings.append(_finding("SHA_MISMATCH", "sha256sums", "SHA256SUMS digest mismatch: " + rel))
    return count


def _check_json_claim(wit: _Witness, claim: dict[str, Any], findings: list[dict[str, str]]) -> int:
    cid = claim["claim_id"]
    ok_doc, doc = wit.json(claim["witness"], cid)
    if not ok_doc:
        return 1
    try:
        actual = resolve_json_path(doc, claim["json_path"])
    except KeyError:
        findings.append(_finding("JSON_VALUE_MISMATCH", cid, "unresolvable path %s" % (claim["json_path"],)))
        return 1
    expected = claim["expected"]
    if claim["claim_type"] == "json_fraction":
        try:
            ok = to_fraction(actual) == to_fraction(expected)
        except (ValueError, ZeroDivisionError):
            ok = False
    else:
        ok = json_exact_equal(actual, expected)
    if not ok:
        findings.append(_finding("JSON_VALUE_MISMATCH", cid, "%s expected %r got %r" % (claim["json_path"], expected, actual)))
    return 1


def _check_lean_claim(wit: _Witness, claim: dict[str, Any], findings: list[dict[str, str]]) -> int:
    cid = claim["claim_id"]
    rel = claim["witness"]
    text = wit.text(rel, cid)
    if text is None:
        return 1
    stripped = strip_lean_comments(text)
    names = lean_theorem_names(stripped)
    claimed = claim["theorem_count"]
    checks = 1
    if len(names) != claimed:
        findings.append(_finding("THEOREM_COUNT_MISMATCH", cid, "claimed %d theorems, found %d" % (claimed, len(names))))
    checks += 1
    for word in LEAN_FORBIDDEN_WORDS:
        if _word_pattern(word).search(stripped):
            findings.append(_finding("LEAN_FORBIDDEN_TOKEN", cid, "forbidden token '%s' in %s" % (word, rel)))
    if claim.get("pure_init"):
        checks += 1
        allowed = set(claim.get("allowed_imports", []))
        for mod in lean_imports(stripped):
            if mod == "Init" or mod.startswith("Init.") or mod in allowed:
                continue
            findings.append(_finding("LEAN_IMPORT_VIOLATION", cid, "import %s in pure_init module %s" % (mod, rel)))
    for name in claim.get("theorems", []):
        checks += 1
        if name not in names:
            findings.append(_finding("THEOREM_COUNT_MISMATCH", cid, "claimed theorem missing: %s" % (name,)))
    return checks


def _dotted_name(node: ast.AST) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    else:
        return ""
    return ".".join(reversed(parts))


def _import_aliases(tree: ast.AST) -> dict[str, str]:
    """Map local names bound by imports to their fully qualified module paths."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.asname:
                    aliases[a.asname] = a.name
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for a in node.names:
                aliases[a.asname or a.name] = node.module + "." + a.name
    return aliases


def _canonical_call(dotted: str, aliases: dict[str, str]) -> str:
    head, sep, rest = dotted.partition(".")
    if head in aliases:
        dotted = aliases[head] + sep + rest
    return dotted.replace("datetime.datetime.", "datetime.").replace("datetime.date.", "date.")


def _is_local_module(witness_path: Path, bundle_dir: Path, root: str) -> bool:
    """A sibling module shipped inside the bundle is not a third-party import."""
    for cand in (witness_path.parent / (root + ".py"), witness_path.parent / root / "__init__.py"):
        p = _safe_witness_path(bundle_dir, str(cand.relative_to(bundle_dir.resolve())))
        if p is not None and p.is_file():
            return True
    return False


def _check_python_claim(wit: _Witness, claim: dict[str, Any], findings: list[dict[str, str]]) -> int:
    cid = claim["claim_id"]
    rel = claim["witness"]
    text = wit.text(rel, cid)
    if text is None:
        return 1
    try:
        with warnings.catch_warnings():
            # Invalid escapes in the witness must not turn into errors under -W error.
            warnings.simplefilter("ignore")
            tree = ast.parse(text, filename=rel)
    except (SyntaxError, ValueError) as exc:
        findings.append(_finding("WITNESS_UNREADABLE", cid, "%s: Python syntax error (%s)" % (rel, type(exc).__name__)))
        return 1
    checks = 1
    if any(isinstance(node, ast.Assert) for node in ast.walk(tree)):
        findings.append(_finding("PY_BARE_ASSERT", cid, "bare assert in " + rel))
    if claim.get("stdlib_only"):
        checks += 1
        wpath = _safe_witness_path(wit.bundle_dir, rel)
        for node in ast.walk(tree):
            roots: list[str] = []
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                roots = [node.module.split(".")[0]]
            for root in roots:
                if root in STDLIB_ROOTS or (wpath is not None and _is_local_module(wpath, wit.bundle_dir, root)):
                    continue
                findings.append(_finding("PY_STDLIB_VIOLATION", cid, "third-party import '%s' in %s" % (root, rel)))
    if claim.get("deterministic"):
        checks += 1
        aliases = _import_aliases(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            dotted = _canonical_call(_dotted_name(node.func), aliases)
            if dotted == "random.Random" and node.args:
                continue  # explicitly seeded generator
            if dotted in NONDET_CALLS or dotted.startswith(NONDET_PREFIXES):
                findings.append(_finding("PY_NONDETERMINISM", cid, "non-deterministic call '%s' in %s" % (dotted, rel)))
    return checks


def _check_prose_claim(wit: _Witness, claim: dict[str, Any], findings: list[dict[str, str]], lean_counts: dict[str, int]) -> int:
    cid = claim["claim_id"]
    text = wit.text(claim.get("witness", "README.md"), cid)
    if text is None:
        return 1
    checks = 0
    for spec in claim["checks"]:
        checks += 1
        tag = spec["tag"]
        m = re.search("`" + re.escape(tag) + r"\s*[:=]?\s*([^`]*)`", text)
        if m is None:
            findings.append(_finding("PROSE_DRIFT", cid, "tag missing in prose: " + tag))
            continue
        value = m.group(1)
        if "json_path" in spec:
            ok_doc, doc = wit.json(spec.get("witness"), cid)
            if not ok_doc:
                continue
            try:
                actual = resolve_json_path(doc, spec["json_path"])
            except KeyError:
                findings.append(_finding("PROSE_DRIFT", cid, "%s: unresolvable witness path %s" % (tag, spec["json_path"])))
                continue
            if isinstance(actual, (float, bool, list, dict)) or actual is None:
                findings.append(_finding("PROSE_DRIFT", cid, "%s: witness value is not an exact scalar" % tag))
            elif str(actual) != value:
                findings.append(_finding("PROSE_DRIFT", cid, "%s prose '%s' != witness '%s'" % (tag, value, actual)))
        if "lean_count_claim" in spec:
            expected = lean_counts.get(spec["lean_count_claim"])
            if expected is None or str(expected) != value:
                findings.append(_finding("PROSE_DRIFT", cid, "%s prose count drift" % tag))
    return checks


def _check_rational_identity(wit: _Witness, claim: dict[str, Any], findings: list[dict[str, str]]) -> int:
    cid = claim["claim_id"]
    ok_doc, doc = wit.json(claim["witness"], cid)
    if not ok_doc:
        return 1

    def side(entries: list[dict[str, Any]]) -> Fraction:
        total = Fraction(0)
        for e in entries:
            total += to_fraction(e["coeff"]) * to_fraction(resolve_json_path(doc, e["path"]))
        return total

    try:
        lhs = side(claim["lhs"])
        rhs = side(claim["rhs"])
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        findings.append(_finding("RATIONAL_IDENTITY_FAIL", cid, "cannot evaluate identity (%s)" % type(exc).__name__))
        return 1
    if lhs != rhs:
        findings.append(_finding("RATIONAL_IDENTITY_FAIL", cid, "lhs=%s rhs=%s" % (lhs, rhs)))
    return 1


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------

def audit_claim_bundle(bundle_dir: Path | str, manifest: Any) -> dict[str, Any]:
    """Audit `manifest` against the files under `bundle_dir`.

    The report holds only bundle-relative paths, so it is byte-identical for
    the same bundle content wherever the bundle lives.
    """
    bundle_dir = Path(bundle_dir)
    findings = validate_manifest(manifest)
    if findings or not bundle_dir.is_dir():
        if not bundle_dir.is_dir():
            findings.append(_finding("MISSING_WITNESS", "bundle", "bundle directory not found"))
        return _report(manifest, findings, 0)
    wit = _Witness(bundle_dir, findings)
    checks = 0
    for w in manifest.get("witnesses", []):
        checks += 1
        cid = w.get("claim_id", w["path"])
        p = wit.path(w["path"], cid)
        if p is not None and "sha256" in w and _sha256_file(p) != w["sha256"]:
            findings.append(_finding("SHA_MISMATCH", cid, w["path"]))
    checks += _verify_sha256sums(bundle_dir, wit, findings)
    claims = manifest.get("claims", [])
    lean_counts = {c["claim_id"]: c["theorem_count"] for c in claims if c["claim_type"] == "lean_witness"}
    for claim in claims:
        ctype = claim["claim_type"]
        if ctype in ("json_exact", "json_fraction"):
            checks += _check_json_claim(wit, claim, findings)
        elif ctype == "lean_witness":
            checks += _check_lean_claim(wit, claim, findings)
        elif ctype == "python_witness":
            checks += _check_python_claim(wit, claim, findings)
        elif ctype == "prose_binding":
            checks += _check_prose_claim(wit, claim, findings, lean_counts)
        else:
            checks += _check_rational_identity(wit, claim, findings)
    return _report(manifest, findings, checks)


def _report(manifest: Any, findings: list[dict[str, str]], checks: int) -> dict[str, Any]:
    findings.sort(key=lambda f: (f["code"], f["claim_id"], f["detail"]))
    by_code: dict[str, int] = {}
    for f in findings:
        by_code[f["code"]] = by_code.get(f["code"], 0) + 1
    bundle = manifest.get("bundle") if isinstance(manifest, dict) else None
    claims = manifest.get("claims") if isinstance(manifest, dict) else None
    return {
        "schema": SCHEMA_VERSION,
        "status": "PASS" if not findings else "FAIL",
        "passed": not findings,
        "bundle": bundle if isinstance(bundle, str) else None,
        "claims_total": len(claims) if isinstance(claims, list) else 0,
        "checks_total": checks,
        "checks_failed": len(findings),
        "findings_by_code": dict(sorted(by_code.items())),
        "findings": findings,
    }


def run_pctw_check(bundle_dir: Path | str, manifest_path: Path | str) -> dict[str, Any]:
    """Load a manifest file (strict JSON, no floats) and audit `bundle_dir` against it."""
    from .strict_io import load_strict_json_file

    manifest = load_strict_json_file(Path(manifest_path), allow_float=False, require_object=True)
    return audit_claim_bundle(bundle_dir, manifest)
