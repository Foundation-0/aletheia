"""Fail-closed MIT/Apache-2.0 license gate and Pure-Init Lean 4 AST non-vacuity classifier.

Zero external dependencies (Python 3 stdlib only), zero bare ``assert`` statements
(safe under ``python3 -I -O -B``), zero float rounding drift in audit ratios
(exact ``fractions.Fraction`` numerators/denominators).

Two composable stages:
  1. **Fail-Closed License Gate** (``evaluate_repo_license``, ``audit_repo_manifest``,
     ``verify_license_file_text``, ``verify_source_spdx_header``):
     Admits ONLY explicitly ``MIT`` or ``Apache-2.0`` public repositories. Hard-rejects
     ``license: null``, ``NOASSERTION``, ``AGPL-*``/``GPL-*``/``LGPL-*``/``CC-BY-SA-*``,
     private repos, key/SPDX mismatches, caller-specified quarantined repos, copyleft
     ``LICENSE`` text contamination, and disallowed per-file ``SPDX-License-Identifier``
     headers.
  2. **Filename-Agnostic Pure-Init Lean 4 AST Non-Vacuity Classifier**
     (``classify_lean_source``, ``evaluate_labeled_benchmark``):
     Lexes Lean 4 with nested-comment, raw/quoted-string, char-literal, and guillemet
     awareness and classifies every ``theorem``/``lemma`` strictly from syntax and AST:
       - ``NON_PURE_INIT_IMPORT``           — external imports outside ``Init`` / local modules
       - ``FORBIDDEN_ESCAPE``               — ``sorry``, ``admit``, ``native_decide``, ``axiom``,
                                              ``opaque``, ``unsafe``, ``implemented_by``, ``extern``,
                                              ``Lean.ofReduceBool``, ``Lean.trustCompiler``, etc.
       - ``CONTRADICTORY_HYPOTHESIS``       — ``False``/``Empty``/``Fin 0``, false ground
                                              comparisons, ``x ≠ x``, ``n < 0`` / ``n + k = 0`` on
                                              ``Nat``, ``P ∧ ¬P``, order cycles, or empty exact
                                              discrete (``Nat``/``Int``) / rational (ordered field)
                                              bound intervals
       - ``TRIVIAL_TAUTOLOGY``              — ``True``/``True.intro``, ``e = e``/``e ↔ e``,
                                              hypothesis copy (``P → P``, ``A ∧ B → A``), or
                                              1-step algebraic identity laws (``D + 0 - 0 = D``,
                                              ``e = e * 1``)
       - ``GROUND_NUMERIC_TAUTOLOGY``       — zero-quantifier pure literal (or scalar-const)
                                              arithmetic/boolean evaluations with zero domain defs
       - ``DEFINITIONAL_ONLY_WRAPPER``      — bare ``rfl``/``⟨rfl,...⟩`` closed flat-table lookups,
                                              non-computational ``def`` unfoldings, or theorem aliases
       - ``UNREFERENCED_EXISTENTIAL_SHELL`` — ``∃ _ : T, P``, unused bound variable, trivial body,
                                              or bare constant-witness ``∃ x, x = c``
       - ``UNINSTANTIATED_PREDICATE_SHELL`` — abstract ``Prop`` predicate hypothesis unreferenced
                                              by the conclusion (masks vacuity)

The classification is syntactic and heuristic. It reads declarations, not their
proofs, so its accept/reject rates are sampled measurements over a benchmark and
a held-out panel, not exact guarantees about every Lean theorem.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import re
from typing import Any


# ---------------------------------------------------------------------------
# Stage 1: Fail-Closed MIT / Apache-2.0 License Gate
# ---------------------------------------------------------------------------

ALLOWED_SPDX: frozenset[str] = frozenset({"MIT", "Apache-2.0"})
ALLOWED_GH_KEYS: dict[str, str] = {
    "MIT": "mit",
    "Apache-2.0": "apache-2.0",
}

_COPYLEFT_PREFIXES: tuple[str, ...] = (
    "AGPL",
    "GPL",
    "LGPL",
    "EUPL",
    "OSL",
    "SSPL",
    "CC-BY-SA",
    "CC-BY-NC",
)

_FORBIDDEN_LICENSE_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AGPL_TEXT", re.compile(r"GNU\s+AFFERO\s+GENERAL\s+PUBLIC\s+LICENSE", re.IGNORECASE)),
    ("GPL_TEXT", re.compile(r"GNU\s+GENERAL\s+PUBLIC\s+LICENSE", re.IGNORECASE)),
    ("LGPL_TEXT", re.compile(r"GNU\s+LESSER\s+GENERAL\s+PUBLIC\s+LICENSE", re.IGNORECASE)),
    ("CC_BY_SA_TEXT", re.compile(r"Attribution-ShareAlike|CC\s+BY-SA", re.IGNORECASE)),
    ("CC_BY_NC_TEXT", re.compile(r"NonCommercial|CC\s+BY-NC", re.IGNORECASE)),
)

_MIT_TEXT_MARKERS: tuple[re.Pattern[str], ...] = (
    re.compile(r"Permission\s+is\s+hereby\s+granted,\s+free\s+of\s+charge", re.IGNORECASE),
    re.compile(r"without\s+restriction,\s+including\s+without\s+limitation", re.IGNORECASE),
)

_APACHE2_TEXT_MARKERS: tuple[re.Pattern[str], ...] = (
    re.compile(r"Apache\s+License", re.IGNORECASE),
    re.compile(r"Version\s+2\.0,\s+January\s+2004", re.IGNORECASE),
)

_SPDX_HEADER_RE = re.compile(r"SPDX-License-Identifier:\s*([A-Za-z0-9.+-]+)")


class NonVacuousFilterError(Exception):
    """Fail-closed license or classifier error with a stable machine code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _require_ok(cond: bool, code: str, detail: str) -> None:
    if not cond:
        raise NonVacuousFilterError(code, detail)


def format_exact_fraction(num: int, den: int) -> str:
    """Return canonical reduced rational string ``p/q`` (or ``0/1`` when ``den <= 0``)."""
    _require_ok(type(num) is int and type(den) is int, "ERR_TYPE", "num/den must be exact int")
    if den <= 0:
        return "0/1"
    f = Fraction(num, den)
    return f"{f.numerator}/{f.denominator}"


def sha256_text(text: str) -> str:
    """Return lowercase hex SHA-256 of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _extract_full_name(repo: dict[str, Any]) -> str:
    full_name = repo.get("full_name")
    if isinstance(full_name, str) and full_name.strip():
        return full_name.strip()
    owner = repo.get("owner")
    owner_login = owner.get("login", "") if isinstance(owner, dict) else ""
    name = repo.get("name", "")
    if owner_login and name:
        return f"{owner_login}/{name}"
    return str(name).strip()


def evaluate_repo_license(
    repo: dict[str, Any],
    *,
    quarantined_repos: frozenset[str] = frozenset(),
    known_noassertion_copyleft_repos: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Fail-closed evaluation of a single repository metadata record.

    Admits ONLY public repos with explicit ``MIT`` or ``Apache-2.0`` SPDX IDs
    (and consistent GitHub license key). Hard-rejects ``null``, ``NOASSERTION``,
    copyleft SPDX IDs, private repos, and explicitly quarantined repos.
    """
    _require_ok(isinstance(repo, dict), "ERR_REPO_TYPE", "repo metadata must be dict")
    full_name = _extract_full_name(repo)
    name = str(repo.get("name", "") or full_name.split("/")[-1])
    full_lower = full_name.lower()

    is_private = bool(repo.get("private", False))
    visibility = str(repo.get("visibility", "public") or "public").lower()
    lic_obj = repo.get("license")
    spdx_raw: str | None = None
    key_raw: str | None = None
    if isinstance(lic_obj, dict):
        s_val = lic_obj.get("spdx_id")
        k_val = lic_obj.get("key")
        spdx_raw = s_val.strip() if isinstance(s_val, str) and s_val.strip() else None
        key_raw = k_val.strip().lower() if isinstance(k_val, str) and k_val.strip() else None
    elif isinstance(lic_obj, str) and lic_obj.strip():
        spdx_raw = lic_obj.strip()

    q_lower = {q.lower() for q in quarantined_repos}
    noassert_copyleft_lower = {q.lower() for q in known_noassertion_copyleft_repos}
    spdx_upper = (spdx_raw or "").upper()
    is_copyleft_spdx = any(spdx_upper.startswith(pref) for pref in _COPYLEFT_PREFIXES)
    is_known_copyleft = is_copyleft_spdx or (full_lower in noassert_copyleft_lower)

    base = {
        "full_name": full_name,
        "name": name,
        "spdx_id": spdx_raw,
        "license_key": key_raw,
        "private": is_private,
        "visibility": visibility,
        "is_known_copyleft": is_known_copyleft,
    }

    if is_private or visibility != "public":
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_PRIVATE_REPO"}
    if spdx_raw is None:
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_NULL_QUARANTINED"}
    if is_copyleft_spdx:
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_COPYLEFT_REJECTED"}
    if full_lower in noassert_copyleft_lower:
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_NOASSERTION_COPYLEFT_REJECTED"}
    if spdx_upper == "NOASSERTION" or key_raw == "other":
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_NOASSERTION_REJECTED"}
    if full_lower in q_lower:
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_QUARANTINED_REPO"}
    if spdx_raw not in ALLOWED_SPDX:
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_DISALLOWED_SPDX"}

    expected_key = ALLOWED_GH_KEYS[spdx_raw]
    if key_raw is not None and key_raw != expected_key:
        return {**base, "decision": "REJECT", "reason_code": "LICENSE_KEY_SPDX_MISMATCH"}
    return {**base, "decision": "ALLOW", "reason_code": "ALLOW_PERMISSIVE_SPDX"}


def verify_license_file_text(license_text: str, declared_spdx: str) -> dict[str, Any]:
    """Belt-and-suspenders check on a repository's actual ``LICENSE`` file text."""
    _require_ok(type(license_text) is str, "ERR_TYPE", "license_text must be str")
    _require_ok(
        declared_spdx in ALLOWED_SPDX,
        "LICENSE_DISALLOWED_SPDX",
        f"declared_spdx={declared_spdx!r} outside {sorted(ALLOWED_SPDX)}",
    )
    stripped = license_text.strip()
    if not stripped:
        raise NonVacuousFilterError("LICENSE_FILE_EMPTY", "LICENSE file is empty")
    for tag, pat in _FORBIDDEN_LICENSE_TEXT_PATTERNS:
        if pat.search(stripped) is not None:
            raise NonVacuousFilterError(
                "LICENSE_FILE_COPYLEFT_CONTAMINATED",
                f"Forbidden copyleft/NC text ({tag}) found in LICENSE file",
            )
    if declared_spdx == "MIT":
        ok = all(p.search(stripped) is not None for p in _MIT_TEXT_MARKERS)
        _require_ok(ok, "LICENSE_FILE_TEXT_MISMATCH", "MIT LICENSE missing standard grant clause")
    elif declared_spdx == "Apache-2.0":
        ok = all(p.search(stripped) is not None for p in _APACHE2_TEXT_MARKERS)
        _require_ok(ok, "LICENSE_FILE_TEXT_MISMATCH", "Apache-2.0 LICENSE missing standard header")
    return {
        "verified": True,
        "declared_spdx": declared_spdx,
        "license_sha256": sha256_text(license_text),
    }


def verify_source_spdx_header(source_text: str, declared_spdx: str) -> str:
    """Validate optional per-file ``SPDX-License-Identifier`` headers inside Lean source."""
    _require_ok(type(source_text) is str, "ERR_TYPE", "source_text must be str")
    _require_ok(declared_spdx in ALLOWED_SPDX, "LICENSE_DISALLOWED_SPDX", f"declared_spdx={declared_spdx!r} not allowed")
    found = [m.group(1).strip() for m in _SPDX_HEADER_RE.finditer(source_text)]
    if not found:
        return declared_spdx
    for spdx in found:
        if spdx not in ALLOWED_SPDX:
            raise NonVacuousFilterError(
                "LICENSE_FILE_SPDX_MISMATCH",
                f"Per-file SPDX header {spdx!r} outside {sorted(ALLOWED_SPDX)}",
            )
    uniq = sorted(set(found))
    return uniq[0] if len(uniq) == 1 else declared_spdx


def audit_repo_manifest(
    repos: list[dict[str, Any]],
    *,
    quarantined_repos: frozenset[str] = frozenset(),
    known_noassertion_copyleft_repos: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Audit a repository manifest list under the fail-closed MIT/Apache-2.0 license gate."""
    _require_ok(isinstance(repos, list), "ERR_MANIFEST_TYPE", "repos must be a list")
    records: list[dict[str, Any]] = []
    decision_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()
    allowed_spdx_counts: Counter[str] = Counter()
    copyleft_blocked: list[str] = []
    null_blocked: list[str] = []
    noassertion_blocked: list[str] = []
    allowed_repos: list[str] = []
    seen: set[str] = set()

    for repo in repos:
        res = evaluate_repo_license(
            repo,
            quarantined_repos=quarantined_repos,
            known_noassertion_copyleft_repos=known_noassertion_copyleft_repos,
        )
        fn = res["full_name"]
        _require_ok(fn not in seen, "ERR_DUPLICATE_REPO", f"Duplicate repo {fn!r}")
        seen.add(fn)
        records.append(res)
        decision_counts[res["decision"]] += 1
        reason_counts[res["reason_code"]] += 1
        if res["decision"] == "ALLOW":
            allowed_spdx_counts[str(res["spdx_id"])] += 1
            allowed_repos.append(fn)
        else:
            if res["is_known_copyleft"]:
                copyleft_blocked.append(fn)
            if res["reason_code"] == "LICENSE_NULL_QUARANTINED":
                null_blocked.append(fn)
            if res["reason_code"] in ("LICENSE_NOASSERTION_REJECTED", "LICENSE_NOASSERTION_COPYLEFT_REJECTED"):
                noassertion_blocked.append(fn)

    total = len(records)
    allowed_n = decision_counts["ALLOW"]
    rejected_n = decision_counts["REJECT"]
    return {
        "policy": "FAIL_CLOSED_MIT_APACHE_2_0_ONLY",
        "allowed_spdx_allowlist": sorted(ALLOWED_SPDX),
        "total_repos": total,
        "allowed_count": allowed_n,
        "rejected_count": rejected_n,
        "allow_rate_exact": format_exact_fraction(allowed_n, total),
        "reject_rate_exact": format_exact_fraction(rejected_n, total),
        "allowed_by_spdx": dict(sorted(allowed_spdx_counts.items())),
        "rejected_by_reason": {
            k: {"count": v, "fraction_of_total": format_exact_fraction(v, total)}
            for k, v in sorted(reason_counts.items())
            if k != "ALLOW_PERMISSIVE_SPDX"
        },
        "total_copyleft_blocked": len(copyleft_blocked),
        "null_blocked_count": len(null_blocked),
        "noassertion_blocked_count": len(noassertion_blocked),
        "allowed_repos": sorted(allowed_repos),
        "records": sorted(records, key=lambda r: r["full_name"].lower()),
    }


# ---------------------------------------------------------------------------
# Stage 2: Filename-Agnostic Pure-Init Lean 4 AST Non-Vacuity Classifier
# ---------------------------------------------------------------------------

ALLOWED_SET_OPTIONS: frozenset[str] = frozenset(
    {
        "maxRecDepth",
        "maxHeartbeats",
        "pp.all",
        "pp.explicit",
        "pp.universes",
        "pp.notation",
        "pp.raw",
        "pp.unicode.fun",
    }
)

FORBIDDEN_ESCAPE_TOKENS: frozenset[str] = frozenset(
    {
        "sorry",
        "admit",
        "axiom",
        "opaque",
        "unsafe",
        "native_decide",
        "bv_decide",
        "bv_check",
        "sorryAx",
        "Lean.ofReduceBool",
        "Lean.ofReduceNat",
        "Lean.trustCompiler",
        "ofReduceBool",
        "ofReduceNat",
        "trustCompiler",
        "implemented_by",
        "extern",
        "run_cmd",
        "elab",
        "addDecl",
        "macro",
        "macro_rules",
        "declare_syntax_cat",
        "#eval",
        "IO.println",
        "IO.eprintln",
    }
)

BUILTIN_GROUND_SYMBOLS: frozenset[str] = frozenset(
    {
        "Nat", "Int", "Bool", "Prop", "True", "False", "true", "false",
        "Nat.zero", "Nat.succ", "Nat.add", "Nat.sub", "Nat.mul", "Nat.div", "Nat.mod", "Nat.pow",
        "Int.ofNat", "Int.negSucc", "Int.add", "Int.sub", "Int.mul", "Int.ediv", "Int.emod",
        "Int.tdiv", "Int.tmod", "Int.neg", "Int.natAbs",
        "Bool.and", "Bool.or", "Bool.not", "Bool.xor",
        "And", "Or", "Not", "Eq", "Ne", "Iff", "LT", "LE", "GT", "GE",
        "decide", "Decidable.decide", "if", "then", "else", "let", "in", "by", "rfl", "trivial", "True.intro",
    }
)

EMPTY_OR_FALSE_HEADS: frozenset[str] = frozenset({"False", "Empty", "PEmpty"})
PROP_RELATION_OPS: frozenset[str] = frozenset({"=", "≠", "!=", "<", "≤", "<=", ">", "≥", ">=", "↔", "<->", "∧", "/\\", "∨", "\\/", "¬", "∣", "∈"})
OPEN_TO_CLOSE: dict[str, str] = {"(": ")", "[": "]", "{": "}", "⟨": "⟩", "⦃": "⦄"}
CLOSE_BRACKETS: frozenset[str] = frozenset(OPEN_TO_CLOSE.values())

_MULTI_CHAR_OPS: tuple[str, ...] = ("<->", "<;>", ":=", "->", "=>", "/\\", "\\/", "!=", "<=", ">=", "&&", "||", "++", "==")
_SINGLE_CHAR_SYMS: frozenset[str] = frozenset("()[]{}⟨⟩⦃⦄:;,=<>+-*/%^!|&·∀∃→←↔∧∨¬≠≤≥∣∈×@#")
_DECL_STARTERS: frozenset[str] = frozenset(
    {
        "theorem", "lemma", "def", "abbrev", "structure", "inductive", "class", "instance",
        "example", "axiom", "opaque", "constant", "namespace", "section", "end", "mutual",
        "import", "open", "variable", "universe", "set_option", "attribute",
        "notation", "infix", "infixl", "infixr", "prefix", "postfix", "macro", "macro_rules", "syntax", "elab",
    }
)
_MODIFIERS: frozenset[str] = frozenset(
    {"private", "protected", "noncomputable", "partial", "unsafe", "scoped", "local", "nonrec"}
)
_QUANT_KEYWORDS: frozenset[str] = frozenset({"∀", "forall", "Π"})
_SGQ4_MULTI_OPS: tuple[str, ...] = tuple(
    sorted(
        ["...", ":=", "::", "->", "=>", "<-", "==", "!=", "&&", "||", "<=", ">=", "<<", ">>", ".."],
        key=len,
        reverse=True,
    )
)

_CHAR_LIT_RE = re.compile(
    r"'(?:[^'\\\n]|\\(?:[\\'\"nrt]|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|u\{[0-9a-fA-F]+\}))'"
)
_IMPORT_RE = re.compile(r"^\s*import\s+([A-Za-z0-9_.'«»]+)")
_SET_OPT_RE = re.compile(r"^\s*set_option\s+([A-Za-z0-9_.]+)\s+([^\n]+?)(?:\s+in\b|$)")
_THEOREM_LINE_RE = re.compile(
    r"^(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|noncomputable|partial|unsafe|scoped|local)\s+)*(theorem|lemma)\s+([^\s:({\[⦃]+)"
)
_DEF_DECL_RE = re.compile(
    r"^(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|noncomputable|partial|unsafe|scoped|local)\s+)*(def|abbrev|structure|inductive|class|opaque|axiom|constant)\s+([^\s:({\[⦃]+)"
)
_NS_RE = re.compile(r"^\s*namespace\s+([A-Za-z0-9_.]+)")
_SEC_RE = re.compile(r"^\s*section(?:\s+([A-Za-z0-9_.]+))?")
_END_RE = re.compile(r"^\s*end(?:\s+([A-Za-z0-9_.]+))?")


def _is_id_start(ch: str) -> bool:
    return ch.isalpha() or ch == "_"


def _is_id_cont(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "'", "!", "?")


def strip_lean_comments_and_strings(source: str, *, strict_unclosed: bool = False) -> str:
    """Replace Lean 4 comments, string literals, and char literals with spaces, preserving newlines."""
    _require_ok(type(source) is str, "ERR_TYPE", "source must be str")
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and i + 1 < n and source[i + 1] == "-":
            depth = 1
            out.extend((" ", " "))
            i += 2
            while i < n and depth > 0:
                if source[i] == "/" and i + 1 < n and source[i + 1] == "-":
                    depth += 1
                    out.extend((" ", " "))
                    i += 2
                elif source[i] == "-" and i + 1 < n and source[i + 1] == "/":
                    depth -= 1
                    out.extend((" ", " "))
                    i += 2
                else:
                    out.append("\n" if source[i] == "\n" else " ")
                    i += 1
            if strict_unclosed and depth > 0:
                raise NonVacuousFilterError("ERR_UNCLOSED_COMMENT", "Unclosed /- block comment")
            continue
        if ch == "r" and i + 1 < n and source[i + 1] == "#":
            j = i + 1
            hashes = 0
            while j < n and source[j] == "#":
                hashes += 1
                j += 1
            if j < n and source[j] == '"':
                closing = '"' + ("#" * hashes)
                end_pos = source.find(closing, j + 1)
                if end_pos < 0:
                    if strict_unclosed:
                        raise NonVacuousFilterError("ERR_UNCLOSED_RAW_STR", "Unclosed raw string")
                    end_pos = n - len(closing)
                span_end = min(n, end_pos + len(closing))
                for k in range(i, span_end):
                    out.append("\n" if source[k] == "\n" else " ")
                i = span_end
                continue
        if ch == '"':
            out.append(" ")
            i += 1
            closed = False
            while i < n:
                if source[i] == "\\" and i + 1 < n:
                    out.append("\n" if source[i] == "\n" else " ")
                    out.append("\n" if source[i + 1] == "\n" else " ")
                    i += 2
                elif source[i] == '"':
                    out.append(" ")
                    i += 1
                    closed = True
                    break
                else:
                    out.append("\n" if source[i] == "\n" else " ")
                    i += 1
            if strict_unclosed and not closed:
                raise NonVacuousFilterError("ERR_UNCLOSED_STR", "Unclosed string literal")
            continue
        if ch == "'":
            m = _CHAR_LIT_RE.match(source, i)
            if m is not None:
                out.extend(" " for _ in range(i, m.end()))
                i = m.end()
                continue
        out.append(ch)
        i += 1
    return "".join(out)


@dataclass(frozen=True)
class LeanToken:
    kind: str
    text: str
    start: int
    end: int


def tokenize_clean_lean(cleaned: str) -> list[LeanToken]:
    toks: list[LeanToken] = []
    i = 0
    n = len(cleaned)
    while i < n:
        ch = cleaned[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "«":
            end = cleaned.find("»", i + 1)
            if end < 0:
                end = n - 1
            toks.append(LeanToken("ident", cleaned[i : end + 1], i, end + 1))
            i = end + 1
            continue
        if ch == "#" and i + 1 < n and _is_id_start(cleaned[i + 1]):
            j = i + 2
            while j < n and _is_id_cont(cleaned[j]):
                j += 1
            toks.append(LeanToken("ident", cleaned[i:j], i, j))
            i = j
            continue
        if ch.isdigit():
            j = i + 1
            if ch == "0" and j < n and cleaned[j] in ("x", "X", "b", "B", "o", "O"):
                j += 1
                while j < n and (cleaned[j].isalnum() or cleaned[j] == "_"):
                    j += 1
            else:
                while j < n and (cleaned[j].isdigit() or cleaned[j] == "_"):
                    j += 1
            toks.append(LeanToken("num", cleaned[i:j], i, j))
            i = j
            continue
        matched = False
        for op in _MULTI_CHAR_OPS:
            if cleaned.startswith(op, i):
                toks.append(LeanToken("sym", op, i, i + len(op)))
                i += len(op)
                matched = True
                break
        if matched:
            continue
        if _is_id_start(ch):
            j = i + 1
            while j < n and _is_id_cont(cleaned[j]):
                j += 1
            while j + 1 < n and cleaned[j] == "." and (_is_id_start(cleaned[j + 1]) or cleaned[j + 1].isdigit()):
                k = j + 1
                if cleaned[k].isdigit():
                    while k < n and cleaned[k].isdigit():
                        k += 1
                else:
                    k += 1
                    while k < n and _is_id_cont(cleaned[k]):
                        k += 1
                j = k
            toks.append(LeanToken("ident", cleaned[i:j], i, j))
            i = j
            continue
        toks.append(LeanToken("sym", ch, i, i + 1))
        i += 1
    return toks


def _sig_match_close(toks: list[str], i: int) -> int:
    opener = toks[i]
    closer = OPEN_TO_CLOSE.get(opener)
    if closer is None:
        return i
    depth = 0
    for j in range(i, len(toks)):
        if toks[j] == opener:
            depth += 1
        elif toks[j] == closer:
            depth -= 1
            if depth == 0:
                return j
    return len(toks) - 1


def _sig_split_top(toks: list[str], sep: str) -> tuple[list[str], list[str]] | None:
    depth = 0
    for i, t in enumerate(toks):
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t == sep:
            return toks[:i], toks[i + 1 :]
    return None


def _sig_find_boundary(toks: list[str], start: int, seps: tuple[str, ...]) -> int:
    depth = 0
    for i in range(start, len(toks)):
        t = toks[i]
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t in seps:
            return i
    return len(toks)


def _strip_outer_parens(toks: list[str]) -> list[str]:
    res = list(toks)
    while len(res) >= 2 and res[0] == "(" and res[-1] == ")":
        depth = 0
        wraps_all = True
        for i, t in enumerate(res):
            if t == "(":
                depth += 1
            elif t == ")":
                depth -= 1
                if depth == 0 and i < len(res) - 1:
                    wraps_all = False
                    break
        if wraps_all and depth == 0:
            res = res[1:-1]
        else:
            break
    return res


def _split_top_by_any(toks: list[str], seps: frozenset[str]) -> list[tuple[list[str], str | None]]:
    parts: list[tuple[list[str], str | None]] = []
    cur: list[str] = []
    depth = 0
    for t in toks:
        if t in OPEN_TO_CLOSE:
            depth += 1
            cur.append(t)
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
            cur.append(t)
        elif depth == 0 and t in seps:
            parts.append((cur, t))
            cur = []
        else:
            cur.append(t)
    parts.append((cur, None))
    return parts


def _split_top_binary(toks: list[str], ops: tuple[str, ...]) -> tuple[list[str], str, list[str]] | None:
    toks = _strip_outer_parens(toks)
    depth = 0
    for i, t in enumerate(toks):
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ops:
            return toks[:i], t, toks[i + 1 :]
    return None


def _eval_ground_int_expr(toks: list[str]) -> int | None:
    toks = _strip_outer_parens(toks)
    if not toks:
        return None
    depth = 0
    for i, t in enumerate(toks):
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t == ":":
            rhs = _strip_outer_parens(toks[i + 1 :])
            if rhs in (["Nat"], ["Int"]):
                return _eval_ground_int_expr(toks[:i])
            return None
    depth = 0
    for i in range(len(toks) - 1, -1, -1):
        t = toks[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("+", "-") and i > 0 and toks[i - 1] not in ("+", "-", "*", "/", "%", "^", "("):
            lv = _eval_ground_int_expr(toks[:i])
            rv = _eval_ground_int_expr(toks[i + 1 :])
            if lv is None or rv is None:
                return None
            return lv + rv if t == "+" else lv - rv
    depth = 0
    for i in range(len(toks) - 1, -1, -1):
        t = toks[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("*", "/", "%") and i > 0:
            lv = _eval_ground_int_expr(toks[:i])
            rv = _eval_ground_int_expr(toks[i + 1 :])
            if lv is None or rv is None:
                return None
            if t == "*":
                return lv * rv
            if rv == 0:
                return 0
            if t == "/":
                return lv // rv if (lv >= 0 and rv > 0) else int(lv / rv)
            return lv % rv if (lv >= 0 and rv > 0) else lv - int(lv / rv) * rv
    if toks[0] == "-" and len(toks) >= 2:
        rv = _eval_ground_int_expr(toks[1:])
        return None if rv is None else -rv
    depth = 0
    for i, t in enumerate(toks):
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t == "^" and i > 0:
            lv = _eval_ground_int_expr(toks[:i])
            rv = _eval_ground_int_expr(toks[i + 1 :])
            if lv is None or rv is None or rv < 0 or rv > 256:
                return None
            return int(lv**rv)
    if len(toks) == 1:
        raw = toks[0].replace("_", "")
        if raw.isdigit():
            return int(raw)
        if raw.startswith(("0x", "0X", "0b", "0B", "0o", "0O")):
            try:
                return int(raw, 0)
            except ValueError:
                return None
    if len(toks) == 2 and toks[0] == "Int.ofNat":
        return _eval_ground_int_expr([toks[1]])
    return None


def _eval_ground_rational_expr(toks: list[str]) -> Fraction | None:
    toks = _strip_outer_parens(toks)
    if not toks:
        return None
    depth = 0
    for i, t in enumerate(toks):
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t == ":":
            return _eval_ground_rational_expr(toks[:i])
    depth = 0
    for i in range(len(toks) - 1, -1, -1):
        t = toks[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("+", "-") and i > 0 and toks[i - 1] not in ("+", "-", "*", "/", "%", "^", "("):
            lv = _eval_ground_rational_expr(toks[:i])
            rv = _eval_ground_rational_expr(toks[i + 1 :])
            if lv is None or rv is None:
                return None
            return lv + rv if t == "+" else lv - rv
    depth = 0
    for i in range(len(toks) - 1, -1, -1):
        t = toks[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("*", "/") and i > 0:
            lv = _eval_ground_rational_expr(toks[:i])
            rv = _eval_ground_rational_expr(toks[i + 1 :])
            if lv is None or rv is None:
                return None
            if t == "*":
                return lv * rv
            return Fraction(0, 1) if rv == 0 else lv / rv
    if toks[0] == "-" and len(toks) >= 2:
        rv = _eval_ground_rational_expr(toks[1:])
        return None if rv is None else -rv
    if len(toks) == 1:
        raw = toks[0].replace("_", "")
        if raw.isdigit():
            return Fraction(int(raw), 1)
    return None


def _eval_ground_comparison(toks: list[str]) -> bool | None:
    toks = _strip_outer_parens(toks)
    if not toks:
        return None
    if toks in (["True"], ["true"]):
        return True
    if toks in (["False"], ["false"]):
        return False
    if toks[0] in ("¬", "Not") and len(toks) >= 2:
        sub = _eval_ground_comparison(toks[1:])
        return None if sub is None else (not sub)
    rel = _split_top_binary(toks, ("=", "≠", "!=", "<", "≤", "<=", ">", "≥", ">="))
    if rel is None:
        return None
    lhs, op, rhs = _strip_outer_parens(rel[0]), rel[1], _strip_outer_parens(rel[2])
    if lhs in (["true"], ["false"]) and rhs in (["true"], ["false"]):
        lb, rb = lhs == ["true"], rhs == ["true"]
        if op == "=":
            return lb == rb
        if op in ("≠", "!="):
            return lb != rb
        return None
    lv = _eval_ground_int_expr(lhs)
    rv = _eval_ground_int_expr(rhs)
    if lv is None or rv is None:
        return None
    if op == "=":
        return lv == rv
    if op in ("≠", "!="):
        return lv != rv
    if op == "<":
        return lv < rv
    if op in ("≤", "<="):
        return lv <= rv
    if op == ">":
        return lv > rv
    if op in ("≥", ">="):
        return lv >= rv
    return None


def _normalize_identity_expr(toks: list[str]) -> tuple[str, ...]:
    cur = _strip_outer_parens(toks)
    if not cur:
        return ()
    depth = 0
    for i, t in enumerate(cur):
        if t in OPEN_TO_CLOSE:
            depth += 1
        elif t in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
        elif depth == 0 and t == ":":
            rhs = _strip_outer_parens(cur[i + 1 :])
            if rhs in (["Nat"], ["Int"], ["Bool"]):
                return _normalize_identity_expr(cur[:i])
    rebuilt: list[str] = []
    i = 0
    while i < len(cur):
        if cur[i] == "(":
            m = _sig_match_close(cur, i)
            sub_norm = list(_normalize_identity_expr(cur[i + 1 : m]))
            if len(sub_norm) == 1:
                rebuilt.extend(sub_norm)
            else:
                rebuilt.append("(")
                rebuilt.extend(sub_norm)
                rebuilt.append(")")
            i = m + 1
        else:
            rebuilt.append(cur[i])
            i += 1
    cur = _strip_outer_parens(rebuilt)
    depth = 0
    for i in range(len(cur) - 1, -1, -1):
        t = cur[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("+", "-") and i > 0 and cur[i - 1] not in ("+", "-", "*", "/", "%", "^", "("):
            l_norm = _normalize_identity_expr(cur[:i])
            r_norm = _normalize_identity_expr(cur[i + 1 :])
            if t == "+" and r_norm == ("0",):
                return l_norm
            if t == "+" and l_norm == ("0",):
                return r_norm
            if t == "-" and r_norm == ("0",):
                return l_norm
            return (*l_norm, t, *r_norm)
    depth = 0
    for i in range(len(cur) - 1, -1, -1):
        t = cur[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("*", "/", "^") and i > 0:
            l_norm = _normalize_identity_expr(cur[:i])
            r_norm = _normalize_identity_expr(cur[i + 1 :])
            if t == "*" and r_norm == ("1",):
                return l_norm
            if t == "*" and l_norm == ("1",):
                return r_norm
            if t in ("/", "^") and r_norm == ("1",):
                return l_norm
            return (*l_norm, t, *r_norm)
    depth = 0
    for i in range(len(cur) - 1, -1, -1):
        t = cur[i]
        if t in CLOSE_BRACKETS:
            depth += 1
        elif t in OPEN_TO_CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and t in ("++", "&&", "||") and i > 0:
            l_norm = _normalize_identity_expr(cur[:i])
            r_norm = _normalize_identity_expr(cur[i + 1 :])
            if t == "++" and r_norm == ("[", "]"):
                return l_norm
            if t == "++" and l_norm == ("[", "]"):
                return r_norm
            if t == "&&" and r_norm == ("true",):
                return l_norm
            if t == "&&" and l_norm == ("true",):
                return r_norm
            if t == "||" and r_norm == ("false",):
                return l_norm
            if t == "||" and l_norm == ("false",):
                return r_norm
            return (*l_norm, t, *r_norm)
    return tuple(cur)


def _find_proof_split_offset(clean_block: str) -> int | None:
    i = 0
    n = len(clean_block)
    depth = 0
    seen_colon = False
    while i < n:
        ch = clean_block[i]
        if ch in OPEN_TO_CLOSE:
            depth += 1
            i += 1
            continue
        if ch in CLOSE_BRACKETS:
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0:
            if clean_block.startswith(":=", i):
                line_start = clean_block.rfind("\n", 0, i) + 1
                prefix_line = clean_block[line_start:i].lstrip()
                if prefix_line.startswith(("let ", "let\t")):
                    i += 2
                    continue
                return i
            if ch == ":" and not clean_block.startswith(":=", i):
                seen_colon = True
            if seen_colon and ch == "|" and (i == 0 or clean_block[i - 1] in (" ", "\t", "\n")):
                if i + 1 < n and clean_block[i + 1] == "|":
                    i += 2
                    continue
                line_start = clean_block.rfind("\n", 0, i) + 1
                if clean_block[line_start:i].strip() == "":
                    return i
        i += 1
    return None


def _is_top_level_decl_line(stripped_line: str, indent: int) -> bool:
    if not stripped_line or indent > 0:
        return False
    if stripped_line.startswith(("@[", "#")):
        return True
    first = stripped_line.split(None, 1)[0]
    return first in _DECL_STARTERS or first in _MODIFIERS


def audit_module_preamble(
    source: str,
    *,
    allowed_local_prefixes: tuple[str, ...] = (),
) -> dict[str, Any]:
    cleaned = strip_lean_comments_and_strings(source, strict_unclosed=False)
    lines = cleaned.splitlines()
    imports: list[str] = []
    disallowed_imports: list[str] = []
    forbidden_options: list[str] = []
    module_escapes: list[str] = []
    user_defs: dict[str, dict[str, Any]] = {}
    custom_prop_defs: set[str] = set()
    has_concrete_witness = False
    scope_stack: list[tuple[str, str]] = []

    for idx, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            continue
        indent = len(ln) - len(ln.lstrip(" \t"))
        if indent == 0:
            im = _IMPORT_RE.match(ln)
            if im is not None:
                mod = im.group(1)
                imports.append(mod)
                root = mod.split(".", 1)[0]
                if not (mod == "Init" or mod.startswith("Init.") or root in allowed_local_prefixes or mod in allowed_local_prefixes):
                    disallowed_imports.append(mod)
                continue
            om = _SET_OPT_RE.match(ln)
            if om is not None:
                opt_name = om.group(1)
                if opt_name not in ALLOWED_SET_OPTIONS:
                    forbidden_options.append(opt_name)
                continue
            nsm = _NS_RE.match(ln)
            if nsm is not None:
                scope_stack.append(("namespace", nsm.group(1)))
                continue
            secm = _SEC_RE.match(ln)
            if secm is not None:
                scope_stack.append(("section", secm.group(1) or ""))
                continue
            endm = _END_RE.match(ln)
            if endm is not None:
                if scope_stack:
                    scope_stack.pop()
                continue
            if s.startswith(("example ", "example:", "instance ", "instance:")):
                has_concrete_witness = True
            dm = _DEF_DECL_RE.match(s)
            if dm is not None:
                kind, nm = dm.group(1), dm.group(2)
                if kind in ("axiom", "opaque", "constant"):
                    module_escapes.append(f"{kind}:{nm}")
                active_ns = [n for k, n in scope_stack if k == "namespace" and n]
                qual = ".".join(active_ns + [nm]) if active_ns else nm
                end_i = idx + 1
                while end_i < len(lines):
                    nxt = lines[end_i]
                    nxt_s = nxt.strip()
                    nxt_ind = len(nxt) - len(nxt.lstrip(" \t"))
                    if nxt_s and _is_top_level_decl_line(nxt_s, nxt_ind):
                        break
                    end_i += 1
                block_text = "\n".join(lines[idx:end_i])
                block_toks = [t.text for t in tokenize_clean_lean(block_text)]
                is_recursive = sum(1 for t in block_toks[2:] if t in (nm, qual)) > 0
                is_computational = is_recursive or any(
                    t in ("flatMap", "filterMap", "foldl", "foldr", "List.range", "List.finRange")
                    or t.endswith((".flatMap", ".filterMap", ".foldl", ".foldr"))
                    for t in block_toks
                )
                is_scalar_literal_const = False
                if kind in ("def", "abbrev") and not is_recursive:
                    eq_sp = _sig_split_top(block_toks, ":=")
                    if eq_sp is not None:
                        hdr_t, rhs_t = eq_sp
                        if not any(t in ("(", "{", "[") for t in hdr_t):
                            rhs_clean = _strip_outer_parens(rhs_t)
                            if _eval_ground_int_expr(rhs_clean) is not None or rhs_clean in (["true"], ["false"]):
                                is_scalar_literal_const = True
                is_prop_def = (": Prop" in block_text) or ("-> Prop" in block_text) or ("→ Prop" in block_text)
                if is_prop_def:
                    custom_prop_defs.add(nm)
                    custom_prop_defs.add(qual)
                info = {
                    "kind": kind,
                    "name": nm,
                    "qualified_name": qual,
                    "is_recursive": is_recursive,
                    "is_computational": is_computational,
                    "is_scalar_literal_const": is_scalar_literal_const,
                    "is_prop_def": is_prop_def,
                    "block_toks": set(block_toks[2:]),
                }
                user_defs[nm] = info
                user_defs[qual] = info

    changed = True
    while changed:
        changed = False
        for info in list(user_defs.values()):
            if info["is_computational"]:
                continue
            for tok_ref in info["block_toks"]:
                ref_info = user_defs.get(tok_ref) or user_defs.get(tok_ref.split(".", 1)[0])
                if ref_info is not None and ref_info["is_computational"]:
                    info["is_computational"] = True
                    changed = True
                    break

    for tok in tokenize_clean_lean(cleaned):
        if tok.text in ("implemented_by", "extern", "run_cmd", "elab", "addDecl", "Lean.ofReduceBool", "Lean.trustCompiler", "sorryAx"):
            if tok.text not in module_escapes:
                module_escapes.append(tok.text)

    return {
        "imports": imports,
        "disallowed_imports": sorted(set(disallowed_imports)),
        "forbidden_options": sorted(set(forbidden_options)),
        "module_escapes": sorted(set(module_escapes)),
        "user_defs": user_defs,
        "custom_prop_defs": sorted(custom_prop_defs),
        "has_concrete_witness": has_concrete_witness,
    }


def extract_theorem_blocks(source: str) -> list[dict[str, Any]]:
    cleaned = strip_lean_comments_and_strings(source, strict_unclosed=False)
    raw_lines = source.splitlines(keepends=True)
    clean_lines = cleaned.splitlines(keepends=True)
    line_offsets: list[int] = []
    pos = 0
    for ln in raw_lines:
        line_offsets.append(pos)
        pos += len(ln)
    line_offsets.append(len(source))

    decl_starts = [
        idx
        for idx, cln in enumerate(clean_lines)
        if _is_top_level_decl_line(cln.strip(), len(cln) - len(cln.lstrip(" \t")))
    ]
    scope_stack: list[tuple[str, str]] = []
    mutual_depth = 0
    extracted: list[dict[str, Any]] = []

    for pos_idx, line_idx in enumerate(decl_starts):
        cln = clean_lines[line_idx].strip()
        if cln.startswith("namespace "):
            nsm = _NS_RE.match(cln)
            if nsm is not None:
                scope_stack.append(("namespace", nsm.group(1)))
            continue
        if cln == "section" or cln.startswith("section "):
            secm = _SEC_RE.match(cln)
            scope_stack.append(("section", (secm.group(1) or "") if secm else ""))
            continue
        if cln == "mutual":
            scope_stack.append(("mutual", ""))
            mutual_depth += 1
            continue
        if cln == "end" or cln.startswith("end "):
            em = _END_RE.match(cln)
            end_name = (em.group(1) or "") if em else ""
            if scope_stack:
                kind, nm = scope_stack.pop()
                if kind == "mutual":
                    mutual_depth = max(0, mutual_depth - 1)
                elif end_name and nm and end_name != nm:
                    while scope_stack and scope_stack[-1][1] != end_name:
                        pk, _ = scope_stack.pop()
                        if pk == "mutual":
                            mutual_depth = max(0, mutual_depth - 1)
                    if scope_stack and scope_stack[-1][1] == end_name:
                        scope_stack.pop()
            continue

        tm = _THEOREM_LINE_RE.match(cln)
        if tm is None or mutual_depth > 0:
            continue

        decl_kind, local_name = tm.group(1), tm.group(2)
        is_private = bool(re.match(r"^(?:@\[[^\]]*\]\s*)*private\b", cln))
        next_line_idx = decl_starts[pos_idx + 1] if pos_idx + 1 < len(decl_starts) else len(clean_lines)
        end_line_idx = next_line_idx
        while end_line_idx > line_idx + 1 and clean_lines[end_line_idx - 1].strip() == "":
            end_line_idx -= 1

        preceding_options: list[str] = []
        scan_back = line_idx - 1
        while scan_back >= 0:
            prev_s = clean_lines[scan_back].strip()
            if not prev_s:
                scan_back -= 1
                continue
            om = _SET_OPT_RE.match(prev_s)
            if om is not None and prev_s.endswith(" in"):
                preceding_options.append(om.group(1))
                scan_back -= 1
                continue
            break

        decl_start, decl_end = line_offsets[line_idx], line_offsets[end_line_idx]
        raw_block, clean_block = source[decl_start:decl_end], cleaned[decl_start:decl_end]
        split_off = _find_proof_split_offset(clean_block)
        if split_off is None:
            statement_sig, proof_body, clean_sig, clean_proof = raw_block.rstrip(), "", clean_block.rstrip(), ""
        else:
            statement_sig, clean_sig = raw_block[:split_off].rstrip(), clean_block[:split_off].rstrip()
            if raw_block[split_off : split_off + 1] == "|":
                bar_start = raw_block.rfind("\n", 0, split_off) + 1
                proof_body, clean_proof = raw_block[bar_start:].rstrip(), clean_block[bar_start:].rstrip()
            else:
                proof_body, clean_proof = raw_block[split_off:].strip(), clean_block[split_off:].strip()

        active_ns = [nm for kind, nm in scope_stack if kind == "namespace" and nm]
        qualified_name = ".".join(active_ns + [local_name]) if active_ns else local_name
        extracted.append(
            {
                "decl_kind": decl_kind,
                "theorem_name": local_name,
                "qualified_name": qualified_name,
                "is_private": is_private,
                "line_number": line_idx + 1,
                "decl_start_char": decl_start,
                "statement_signature": statement_sig,
                "proof_body": proof_body,
                "clean_sig": clean_sig,
                "clean_proof": clean_proof,
                "preceding_options": preceding_options,
            }
        )
    return extracted


def _is_predicate_param_type(ty: list[str]) -> bool:
    ty = _strip_outer_parens(ty)
    if ty == ["Prop"]:
        return True
    arrow = _split_top_binary(ty, ("→", "->"))
    return _is_predicate_param_type(arrow[2]) if arrow is not None else False


def _is_prop_type_tokens(ty: list[str], prop_vars: set[str], prop_pred_vars: set[str], custom_prop_defs: set[str]) -> bool:
    ty = _strip_outer_parens(ty)
    if not ty:
        return False
    if ty[0] in ("∀", "forall", "∃", "exists", "¬", "Not", "False", "True"):
        return True
    if any(t in PROP_RELATION_OPS for t in ty):
        return True
    if ty[0] in prop_vars or ty[0] in prop_pred_vars or ty[0] in custom_prop_defs or ty[0] in EMPTY_OR_FALSE_HEADS:
        return True
    if ty == ["Fin", "0"]:
        return True
    arrow = _split_top_binary(ty, ("→", "->"))
    if arrow is not None:
        if _strip_outer_parens(arrow[2]) == ["Prop"]:
            return False
        return _is_prop_type_tokens(arrow[2], prop_vars, prop_pred_vars, custom_prop_defs)
    return False


def _split_conjuncts(expr: list[str]) -> list[list[str]]:
    return [_strip_outer_parens(seg) for seg, _ in _split_top_by_any(_strip_outer_parens(expr), frozenset({"∧", "/\\"})) if _strip_outer_parens(seg)]


def _decompose_signature(clean_sig: str, custom_prop_defs: set[str]) -> dict[str, Any]:
    toks = [t.text for t in tokenize_clean_lean(clean_sig)]
    i = 0
    while i + 1 < len(toks) and toks[i] == "@" and toks[i + 1] == "[":
        i = _sig_match_close(toks, i + 1) + 1
    while i < len(toks) and toks[i] in _MODIFIERS:
        i += 1
    if i < len(toks) and toks[i] in ("theorem", "lemma"):
        i += 2
        if i + 1 < len(toks) and toks[i] == "." and toks[i + 1] == "{":
            i = _sig_match_close(toks, i + 1) + 1

    data_binders: list[tuple[str, list[str]]] = []
    prop_vars: set[str] = set()
    prop_pred_vars: set[str] = set()
    prop_hyps: list[tuple[str | None, list[str]]] = []
    empty_type_binders: list[tuple[str, list[str]]] = []

    def _record(names: list[str], ty: list[str]) -> None:
        ty_s = _strip_outer_parens(ty)
        if _is_predicate_param_type(ty_s):
            for nm in names:
                (prop_vars if ty_s == ["Prop"] else prop_pred_vars).add(nm)
            return
        if ty_s and (ty_s[0] in EMPTY_OR_FALSE_HEADS or ty_s == ["Fin", "0"]):
            for nm in names:
                empty_type_binders.append((nm, ty_s))
                prop_hyps.append((nm, ty_s))
            return
        if _is_prop_type_tokens(ty_s, prop_vars, prop_pred_vars, custom_prop_defs):
            for nm in names:
                prop_hyps.append((nm, ty_s))
            return
        for nm in names:
            data_binders.append((nm, ty_s))

    while i < len(toks) and toks[i] in ("(", "{", "⦃", "["):
        m = _sig_match_close(toks, i)
        sp = _sig_split_top(toks[i + 1 : m], ":")
        if sp is not None:
            _record([t for t in sp[0] if _is_id_start(t[0])] or ["_"], sp[1])
        i = m + 1

    peeled = _strip_outer_parens(toks[i + 1 :] if (i < len(toks) and toks[i] == ":") else toks[i:])
    for _ in range(64):
        if not peeled:
            break
        if peeled[0] in _QUANT_KEYWORDS:
            c_idx = _sig_find_boundary(peeled, 1, (",",))
            if c_idx < len(peeled) and peeled[c_idx] == ",":
                spec = peeled[1:c_idx]
                p = 0
                while p < len(spec):
                    if spec[p] in ("(", "{", "⦃", "["):
                        m = _sig_match_close(spec, p)
                        sp = _sig_split_top(spec[p + 1 : m], ":")
                        if sp is not None:
                            _record([t for t in sp[0] if _is_id_start(t[0])] or ["_"], sp[1])
                        p = m + 1
                    else:
                        sp = _sig_split_top(spec[p:], ":")
                        if sp is not None:
                            _record([t for t in sp[0] if _is_id_start(t[0])] or ["_"], sp[1])
                        else:
                            for nm in spec[p:]:
                                if _is_id_start(nm[0]):
                                    data_binders.append((nm, ["_"]))
                        break
                peeled = _strip_outer_parens(peeled[c_idx + 1 :])
                continue
        arrow = _split_top_binary(peeled, ("→", "->"))
        if arrow is not None:
            lhs, _, rhs = arrow
            lhs_s = _strip_outer_parens(lhs)
            if lhs and lhs[0] in ("(", "{", "⦃", "[") and _sig_match_close(lhs, 0) == len(lhs) - 1:
                sp = _sig_split_top(lhs[1:-1], ":")
                if sp is not None:
                    _record([t for t in sp[0] if _is_id_start(t[0])] or ["_"], sp[1])
                    peeled = _strip_outer_parens(rhs)
                    continue
            if _is_prop_type_tokens(lhs_s, prop_vars, prop_pred_vars, custom_prop_defs):
                prop_hyps.append((None, lhs_s))
            else:
                data_binders.append(("_", lhs_s))
            peeled = _strip_outer_parens(rhs)
            continue
        break

    return {
        "data_binders": data_binders,
        "prop_vars": prop_vars,
        "prop_pred_vars": prop_pred_vars,
        "prop_hyps": prop_hyps,
        "empty_type_binders": empty_type_binders,
        "conclusion": peeled,
    }


def _check_contradictory_hypotheses(
    data_binders: list[tuple[str, list[str]]],
    prop_hyps: list[tuple[str | None, list[str]]],
    empty_type_binders: list[tuple[str, list[str]]],
) -> str | None:
    if empty_type_binders:
        nm, ty = empty_type_binders[0]
        return f"empty_type_binder:{nm}:{' '.join(ty)}"
    nat_vars = {nm for nm, ty in data_binders if ty == ["Nat"]}
    int_vars = {nm for nm, ty in data_binders if ty in (["Nat"], ["Int"])}
    all_conjuncts: list[list[str]] = []
    for _, h_toks in prop_hyps:
        all_conjuncts.extend(_split_conjuncts(h_toks))

    pos_atoms: set[tuple[Any, ...]] = set()
    neg_atoms: set[tuple[Any, ...]] = set()
    bounds: dict[tuple[str, ...], list[Any]] = {}
    strict_lt_edges: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    le_edges: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()

    def _is_disc(ekey: tuple[str, ...]) -> bool:
        return len(ekey) == 1 and ekey[0] in int_vars

    def _get_b(ekey: tuple[str, ...]) -> list[Any]:
        if ekey not in bounds:
            lo = Fraction(0, 1) if (len(ekey) == 1 and ekey[0] in nat_vars) else None
            bounds[ekey] = [lo, False, None, False, set(), _is_disc(ekey)]
        return bounds[ekey]

    def _tighten_lo(ekey: tuple[str, ...], val: Fraction, strict: bool) -> None:
        b = _get_b(ekey)
        if b[5] and strict and val.denominator == 1:
            val, strict = val + 1, False
        if b[0] is None or val > b[0]:
            b[0], b[1] = val, strict
        elif val == b[0] and strict:
            b[1] = True

    def _tighten_hi(ekey: tuple[str, ...], val: Fraction, strict: bool) -> None:
        b = _get_b(ekey)
        if b[5] and strict and val.denominator == 1:
            val, strict = val - 1, False
        if b[2] is None or val < b[2]:
            b[2], b[3] = val, strict
        elif val == b[2] and strict:
            b[3] = True

    for conj in all_conjuncts:
        c = _strip_outer_parens(conj)
        if not c:
            continue
        if c[0] in EMPTY_OR_FALSE_HEADS or c == ["Fin", "0"]:
            return f"direct_false_hyp:{' '.join(c)}"
        if _eval_ground_comparison(c) is False:
            return f"false_ground_hyp:{' '.join(c)}"
        if c[0] in ("¬", "Not") and len(c) >= 2:
            inner = tuple(_strip_outer_parens(c[1:]))
            if inner == ("True",):
                return "negated_true_hyp"
            neg_atoms.add(inner)
        else:
            pos_atoms.add(tuple(c))

        rel = _split_top_binary(c, ("=", "≠", "!=", "<", "≤", "<=", ">", "≥", ">="))
        if rel is None:
            continue
        lhs, op, rhs = _strip_outer_parens(rel[0]), rel[1], _strip_outer_parens(rel[2])
        lk, rk = tuple(lhs), tuple(rhs)
        if lk == rk and op in ("≠", "!=", "<", ">"):
            return f"irreflexive_hyp:{' '.join(c)}"
        if op == "=":
            for side_expr, zero_side in ((lhs, rhs), (rhs, lhs)):
                if _eval_ground_int_expr(zero_side) == 0:
                    add_sp = _split_top_binary(side_expr, ("+",))
                    if add_sp is not None:
                        a_l, a_r = _strip_outer_parens(add_sp[0]), _strip_outer_parens(add_sp[2])
                        vr, vl = _eval_ground_int_expr(a_r), _eval_ground_int_expr(a_l)
                        if (len(a_l) == 1 and a_l[0] in nat_vars and vr is not None and vr > 0) or (
                            len(a_r) == 1 and a_r[0] in nat_vars and vl is not None and vl > 0
                        ):
                            return f"nat_pos_offset_zero:{' '.join(c)}"
            pos_atoms.add(("=", lk, rk))
            pos_atoms.add(("=", rk, lk))
        elif op in ("≠", "!="):
            neg_atoms.add(("=", lk, rk))
            neg_atoms.add(("=", rk, lk))
        elif op == "<":
            strict_lt_edges.add((lk, rk))
            le_edges.add((lk, rk))
        elif op in ("≤", "<="):
            le_edges.add((lk, rk))
        elif op == ">":
            strict_lt_edges.add((rk, lk))
            le_edges.add((rk, lk))
        elif op in ("≥", ">="):
            le_edges.add((rk, lk))

        lv_int = _eval_ground_int_expr(lhs) if _is_disc(rk) else None
        rv_int = _eval_ground_int_expr(rhs) if _is_disc(lk) else None
        lv_q = Fraction(lv_int, 1) if lv_int is not None else _eval_ground_rational_expr(lhs)
        rv_q = Fraction(rv_int, 1) if rv_int is not None else _eval_ground_rational_expr(rhs)
        if lv_q is None and rv_q is not None:
            if op == "=":
                _tighten_lo(lk, rv_q, False)
                _tighten_hi(lk, rv_q, False)
            elif op in ("≠", "!="):
                _get_b(lk)[4].add(rv_q)
            elif op == "<":
                _tighten_hi(lk, rv_q, True)
            elif op in ("≤", "<="):
                _tighten_hi(lk, rv_q, False)
            elif op == ">":
                _tighten_lo(lk, rv_q, True)
            elif op in ("≥", ">="):
                _tighten_lo(lk, rv_q, False)
        elif lv_q is not None and rv_q is None:
            if op == "=":
                _tighten_lo(rk, lv_q, False)
                _tighten_hi(rk, lv_q, False)
            elif op in ("≠", "!="):
                _get_b(rk)[4].add(lv_q)
            elif op == "<":
                _tighten_lo(rk, lv_q, True)
            elif op in ("≤", "<="):
                _tighten_lo(rk, lv_q, False)
            elif op == ">":
                _tighten_hi(rk, lv_q, True)
            elif op in ("≥", ">="):
                _tighten_hi(rk, lv_q, False)

    if pos_atoms.intersection(neg_atoms):
        return "contradictory_hyp_pair"
    for a, b in strict_lt_edges:
        if (b, a) in le_edges:
            return "contradictory_order_cycle"
    for ekey, (lo, lo_s, hi, hi_s, ne_vals, _) in bounds.items():
        if lo is not None and hi is not None:
            if lo > hi:
                return f"empty_interval:{' '.join(ekey)}:[{lo},{hi}]"
            if lo == hi and (lo_s or hi_s):
                return f"empty_open_interval:{' '.join(ekey)}:{lo}"
            if lo == hi and lo in ne_vals:
                return f"excluded_singleton:{' '.join(ekey)}={lo}"
    return None


def _strip_proof_prefix(proof_tokens: list[str]) -> list[str]:
    return proof_tokens[1:] if (proof_tokens and proof_tokens[0] == ":=") else list(proof_tokens)


def _is_trivial_tautology(conclusion: list[str], prop_hyps: list[tuple[str | None, list[str]]], proof_tokens: list[str]) -> str | None:
    c = _strip_outer_parens(conclusion)
    if not c:
        return None
    conjs = _split_conjuncts(c)
    if conjs and all(_strip_outer_parens(x) == ["True"] for x in conjs):
        return "conclusion_is_True"
    pt = _strip_proof_prefix(proof_tokens)
    if pt in (["True.intro"], ["trivial"], ["by", "trivial"], ["by", "exact", "True.intro"]):
        return "trivial_True_proof"
    rel = _split_top_binary(c, ("=", "↔", "<->", "≤", "<=", "≥", ">="))
    if rel is not None:
        lhs, op, rhs = _strip_outer_parens(rel[0]), rel[1], _strip_outer_parens(rel[2])
        if lhs == rhs:
            return f"syntactic_reflexive_{op}"
        if op == "=" and _normalize_identity_expr(lhs) == _normalize_identity_expr(rhs):
            return "algebraic_identity_law_tautology"
    hyp_conj_set: set[tuple[str, ...]] = set()
    hyp_names: set[str] = set()
    for nm, h_toks in prop_hyps:
        if nm:
            hyp_names.add(nm)
        for hc in _split_conjuncts(h_toks):
            hyp_conj_set.add(tuple(_strip_outer_parens(hc)))
    if tuple(c) in hyp_conj_set:
        return "conclusion_repeats_hypothesis"
    disj = _split_top_by_any(c, frozenset({"∨", "\\/"}))
    if len(disj) >= 2 and any(tuple(_strip_outer_parens(seg)) in hyp_conj_set for seg, _ in disj):
        return "disjunction_repeats_hypothesis"
    if len(pt) == 1 and (pt[0] in hyp_names or pt[0].split(".", 1)[0] in hyp_names):
        return "direct_hypothesis_projection_proof"
    if pt == ["id"]:
        return "identity_function_proof"
    return None


def _is_ground_numeric_tautology(
    data_binders: list[tuple[str, list[str]]],
    prop_hyps: list[tuple[str | None, list[str]]],
    conclusion: list[str],
    user_defs: dict[str, dict[str, Any]],
) -> bool:
    if data_binders or prop_hyps:
        return False
    c = _strip_outer_parens(conclusion)
    if not c or any(t in ("∀", "forall", "Π", "∃", "exists") for t in c):
        return False
    has_lit = False
    for t in c:
        if t in ("true", "false") or t[0].isdigit():
            has_lit = True
            continue
        if t in OPEN_TO_CLOSE or t in CLOSE_BRACKETS or t in _SINGLE_CHAR_SYMS or t in _MULTI_CHAR_OPS or t in BUILTIN_GROUND_SYMBOLS:
            continue
        udef = user_defs.get(t) or user_defs.get(t.split(".", 1)[0])
        if udef is not None and udef.get("is_scalar_literal_const", False):
            has_lit = True
            continue
        return False
    return has_lit


def _is_pure_rfl_proof(pt: list[str]) -> bool:
    if not pt:
        return False
    if pt in (["rfl"], ["by", "rfl"], ["Iff.rfl"], ["by", "exact", "rfl"], ["Eq.refl", "_"], ["by", "exact", "Eq.refl", "_"]):
        return True
    if pt[0] == "⟨" and pt[-1] == "⟩":
        inner = [t for t in pt[1:-1] if t != ","]
        return bool(inner) and all(t in ("rfl", "Iff.rfl", "True.intro", "trivial") for t in inner)
    return "rfl" in pt and all(t in ("And.intro", "rfl", "Iff.rfl", "True.intro", "(", ")") for t in pt)


def _is_definitional_only_wrapper(
    data_binders: list[tuple[str, list[str]]],
    conclusion: list[str],
    proof_tokens: list[str],
    user_defs: dict[str, dict[str, Any]],
    known_theorems: set[str],
) -> str | None:
    pt = _strip_proof_prefix(proof_tokens)
    if not pt:
        return None
    if len(pt) == 1 and pt[0] in known_theorems:
        return f"theorem_alias_wrapper:{pt[0]}"
    if not _is_pure_rfl_proof(pt):
        return None
    c = _strip_outer_parens(conclusion)
    ref_defs = [
        user_defs[k]
        for t in c
        for k in ((t,) if t in user_defs else ((t.split(".", 1)[0],) if "." in t and t.split(".", 1)[0] in user_defs else ()))
    ]
    if not data_binders and not any(t in ("∀", "forall", "∃", "exists") for t in c):
        if not ref_defs or all(not d.get("is_computational", d["is_recursive"]) for d in ref_defs):
            return "closed_definitional_lookup_rfl"
    if ref_defs and all(not d.get("is_computational", d["is_recursive"]) for d in ref_defs):
        return "nonrecursive_def_unfolding_rfl"
    if not ref_defs:
        return "builtin_definitional_rfl"
    return None


def _is_unreferenced_existential_shell(conclusion: list[str], user_defs: dict[str, dict[str, Any]]) -> str | None:
    c = _strip_outer_parens(conclusion)
    if not c or c[0] not in ("∃", "exists"):
        return None
    c_idx = _sig_find_boundary(c, 1, (",",))
    if c_idx >= len(c) or c[c_idx] != ",":
        return None
    spec, body = c[1:c_idx], _strip_outer_parens(c[c_idx + 1 :])
    bound_names: list[str] = []
    p = 0
    while p < len(spec):
        if spec[p] in ("(", "{", "⦃"):
            m = _sig_match_close(spec, p)
            sp = _sig_split_top(spec[p + 1 : m], ":")
            bound_names.extend(t for t in (sp[0] if sp is not None else spec[p + 1 : m]) if _is_id_start(t[0]))
            p = m + 1
        else:
            sp = _sig_split_top(spec[p:], ":")
            bound_names.extend(t for t in (sp[0] if sp is not None else spec[p:]) if _is_id_start(t[0]))
            break
    if not bound_names or all(nm == "_" for nm in bound_names):
        return "wildcard_existential_binder"
    body_heads = {t.split(".", 1)[0] for t in body}
    if not any(nm != "_" and (nm in body or nm in body_heads) for nm in bound_names):
        return f"unreferenced_existential_var:{','.join(bound_names)}"
    triv = _is_trivial_tautology(body, [], [])
    if triv is not None:
        return f"trivial_existential_body:{triv}"
    if _is_ground_numeric_tautology([], [], body, user_defs):
        return "ground_numeric_existential_body"
    rel = _split_top_binary(body, ("=",))
    if rel is not None:
        bl, br = _strip_outer_parens(rel[0]), _strip_outer_parens(rel[2])
        if (len(bl) == 1 and bl[0] in bound_names and (_eval_ground_int_expr(br) is not None or br in (["true"], ["false"]))) or (
            len(br) == 1 and br[0] in bound_names and (_eval_ground_int_expr(bl) is not None or bl in (["true"], ["false"]))
        ):
            return "trivial_constant_witness_existential"
    return None


def _is_uninstantiated_predicate_shell(
    prop_vars: set[str],
    prop_pred_vars: set[str],
    prop_hyps: list[tuple[str | None, list[str]]],
    conclusion: list[str],
) -> str | None:
    abstract_preds = prop_vars.union(prop_pred_vars)
    if not abstract_preds or not prop_hyps:
        return None
    concl_set = set(conclusion).union({t.split(".", 1)[0] for t in conclusion})
    for pred in sorted(abstract_preds):
        used_in_hyp = any(pred in h_toks or pred in {t.split(".", 1)[0] for t in h_toks} for _, h_toks in prop_hyps)
        if used_in_hyp and pred not in concl_set:
            return f"unreferenced_abstract_prop_hyp:{pred}"
    return None


def classify_lean_source(
    source: str,
    *,
    allowed_local_prefixes: tuple[str, ...] = (),
    source_repo: str = "",
    rel_path: str = "",
) -> dict[str, Any]:
    """Classify every theorem/lemma in a Lean 4 source file filename-agnostically."""
    _require_ok(type(source) is str, "ERR_TYPE", "source must be str")
    preamble = audit_module_preamble(source, allowed_local_prefixes=allowed_local_prefixes)
    theorems = extract_theorem_blocks(source)
    user_defs = preamble["user_defs"]
    custom_prop_defs = set(preamble["custom_prop_defs"])
    known_theorems = {t["theorem_name"] for t in theorems} | {t["qualified_name"] for t in theorems}

    results: list[dict[str, Any]] = []
    reason_counts: Counter[str] = Counter()
    accepted = 0
    rejected = 0

    for thm in theorems:
        reasons: list[str] = []
        details: dict[str, str] = {}
        if preamble["disallowed_imports"]:
            reasons.append("NON_PURE_INIT_IMPORT")
            details["NON_PURE_INIT_IMPORT"] = ",".join(preamble["disallowed_imports"])

        sig_toks = [t.text for t in tokenize_clean_lean(thm["clean_sig"])]
        proof_toks = [t.text for t in tokenize_clean_lean(thm["clean_proof"])]
        esc_hits = sorted(
            {t for t in sig_toks + proof_toks if t in FORBIDDEN_ESCAPE_TOKENS or t.split(".")[-1] in FORBIDDEN_ESCAPE_TOKENS}
        )
        bad_opts = [opt for opt in thm["preceding_options"] if opt not in ALLOWED_SET_OPTIONS]
        if preamble["module_escapes"] or preamble["forbidden_options"] or esc_hits or bad_opts:
            reasons.append("FORBIDDEN_ESCAPE")
            details["FORBIDDEN_ESCAPE"] = ",".join(
                sorted(set(preamble["module_escapes"] + preamble["forbidden_options"] + esc_hits + bad_opts))
            )

        ast_sig = _decompose_signature(thm["clean_sig"], custom_prop_defs)
        contra = _check_contradictory_hypotheses(ast_sig["data_binders"], ast_sig["prop_hyps"], ast_sig["empty_type_binders"])
        if contra is not None:
            reasons.append("CONTRADICTORY_HYPOTHESIS")
            details["CONTRADICTORY_HYPOTHESIS"] = contra

        triv = _is_trivial_tautology(ast_sig["conclusion"], ast_sig["prop_hyps"], proof_toks)
        if triv is not None:
            reasons.append("TRIVIAL_TAUTOLOGY")
            details["TRIVIAL_TAUTOLOGY"] = triv

        if _is_ground_numeric_tautology(ast_sig["data_binders"], ast_sig["prop_hyps"], ast_sig["conclusion"], user_defs):
            reasons.append("GROUND_NUMERIC_TAUTOLOGY")
            details["GROUND_NUMERIC_TAUTOLOGY"] = "zero_quantifier_literal_arithmetic"

        def_wrap = _is_definitional_only_wrapper(
            ast_sig["data_binders"],
            ast_sig["conclusion"],
            proof_toks,
            user_defs,
            known_theorems - {thm["theorem_name"], thm["qualified_name"]},
        )
        if def_wrap is not None:
            reasons.append("DEFINITIONAL_ONLY_WRAPPER")
            details["DEFINITIONAL_ONLY_WRAPPER"] = def_wrap

        ex_shell = _is_unreferenced_existential_shell(ast_sig["conclusion"], user_defs)
        if ex_shell is not None:
            reasons.append("UNREFERENCED_EXISTENTIAL_SHELL")
            details["UNREFERENCED_EXISTENTIAL_SHELL"] = ex_shell

        pred_shell = _is_uninstantiated_predicate_shell(
            ast_sig["prop_vars"], ast_sig["prop_pred_vars"], ast_sig["prop_hyps"], ast_sig["conclusion"]
        )
        if pred_shell is not None:
            reasons.append("UNINSTANTIATED_PREDICATE_SHELL")
            details["UNINSTANTIATED_PREDICATE_SHELL"] = pred_shell

        if not proof_toks:
            reasons.append("MISSING_PROOF_BODY")
            details["MISSING_PROOF_BODY"] = "no_proof_separator_found"

        reasons_sorted = sorted(set(reasons))
        status = "ACCEPT" if not reasons_sorted else "REJECT"
        if status == "ACCEPT":
            accepted += 1
        else:
            rejected += 1
            for r in reasons_sorted:
                reason_counts[r] += 1

        results.append(
            {
                "theorem_name": thm["theorem_name"],
                "qualified_name": thm["qualified_name"],
                "decl_kind": thm["decl_kind"],
                "is_private": thm["is_private"],
                "line_number": thm["line_number"],
                "status": status,
                "reasons": reasons_sorted,
                "reason_details": details,
            }
        )

    total = len(results)
    return {
        "classifier_version": "1.0.0",
        "source_repo": source_repo,
        "rel_path": rel_path,
        "file_sha256": sha256_text(source),
        "imports": preamble["imports"],
        "disallowed_imports": preamble["disallowed_imports"],
        "module_escapes": preamble["module_escapes"],
        "custom_prop_defs": preamble["custom_prop_defs"],
        "has_concrete_witness": preamble["has_concrete_witness"],
        "total_theorems": total,
        "accepted_count": accepted,
        "rejected_count": rejected,
        "accept_rate_exact": format_exact_fraction(accepted, total),
        "reject_rate_exact": format_exact_fraction(rejected, total),
        "rejection_reason_counts": dict(sorted(reason_counts.items())),
        "theorems": results,
    }


def evaluate_labeled_benchmark(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate exact-Fraction precision, recall, and F1 over labeled Lean theorem cases."""
    tp = fp = tn = fn = 0
    mismatches: list[dict[str, Any]] = []
    reason_hits: Counter[str] = Counter()

    for case in cases:
        cid = str(case["case_id"])
        expected = str(case["expected"])
        _require_ok(expected in ("ACCEPT", "REJECT"), "ERR_LABEL", f"Invalid label {expected!r}")
        report = classify_lean_source(
            case["source"],
            allowed_local_prefixes=tuple(case.get("allowed_local_prefixes", ())),
        )
        tname = case.get("theorem_name")
        if tname:
            hits = [t for t in report["theorems"] if t["theorem_name"] == tname or t["qualified_name"] == tname]
            _require_ok(len(hits) == 1, "ERR_CASE_THEOREM", f"Case {cid}: expected 1 theorem {tname!r}, got {len(hits)}")
            thm = hits[0]
        else:
            _require_ok(len(report["theorems"]) >= 1, "ERR_CASE_EMPTY", f"Case {cid}: no theorem extracted")
            thm = report["theorems"][-1]

        actual = thm["status"]
        for r in thm["reasons"]:
            reason_hits[r] += 1
        if expected == "REJECT" and actual == "REJECT":
            tp += 1
        elif expected == "ACCEPT" and actual == "REJECT":
            fp += 1
        elif expected == "ACCEPT" and actual == "ACCEPT":
            tn += 1
        else:
            fn += 1

        exp_reason = case.get("expected_reason")
        if actual != expected or (exp_reason is not None and exp_reason not in thm["reasons"]):
            mismatches.append(
                {
                    "case_id": cid,
                    "expected": expected,
                    "actual": actual,
                    "expected_reason": exp_reason,
                    "reasons": thm["reasons"],
                }
            )

    prec = Fraction(tp, tp + fp) if (tp + fp) > 0 else Fraction(0, 1)
    rec = Fraction(tp, tp + fn) if (tp + fn) > 0 else Fraction(0, 1)
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else Fraction(0, 1)
    acc = Fraction(tp + tn, tp + fp + tn + fn) if (tp + fp + tn + fn) > 0 else Fraction(0, 1)
    return {
        "total_cases": len(cases),
        "tp_vacuous_caught": tp,
        "fp_genuine_rejected": fp,
        "tn_genuine_accepted": tn,
        "fn_vacuous_leaked": fn,
        "vacuity_precision_exact": f"{prec.numerator}/{prec.denominator}",
        "vacuity_recall_exact": f"{rec.numerator}/{rec.denominator}",
        "vacuity_f1_exact": f"{f1.numerator}/{f1.denominator}",
        "overall_accuracy_exact": f"{acc.numerator}/{acc.denominator}",
        "all_cases_matched": len(mismatches) == 0,
        "mismatches": mismatches,
        "reason_hits": dict(sorted(reason_hits.items())),
    }


__all__ = [
    "ALLOWED_SPDX",
    "NonVacuousFilterError",
    "audit_module_preamble",
    "audit_repo_manifest",
    "classify_lean_source",
    "evaluate_labeled_benchmark",
    "evaluate_repo_license",
    "extract_theorem_blocks",
    "format_exact_fraction",
    "strip_lean_comments_and_strings",
    "verify_license_file_text",
    "verify_source_spdx_header",
]
