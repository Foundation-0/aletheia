"""Constructive axiom-profile (M1), self-assumption (M2) and comparator.json (M3) gates.

Constructive axiom-profile (M1), self-assumption (M2), and comparator.json (M3) gates
for `Foundation-0/aletheia`. Every gate fails closed with a named code carried by
`GateError.code`. Lean 4 source is lexed by an internal nested-comment,
raw/interpolated-string, char-literal, guillemet, and primed-identifier aware tokenizer.

M2 scope: M2 (`check_self_assumption`) is a static token-level signature
screener — a heuristic pre-filter over lexed declaration signatures, not a
Lean kernel elaborator. It does not elaborate, type-check, or prove anything;
it only screens token sequences for self-assumption/tautology shapes. Soundness
comes from pairing it with live Lean M1 (`#print axioms` axiom-profile audit)
and comparator M3, never from M2 alone. M2 results therefore carry
`"m2_scope": "static_token_screener"`.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import stat
import subprocess

PROFILES = {
    "pure_constructive": frozenset({"propext", "Quot.sound"}),
    "pure_init": frozenset({"propext", "Classical.choice", "Quot.sound"}),
}
FORBIDDEN_AXIOMS = frozenset({"sorryAx", "Lean.ofReduceBool", "Lean.trustCompiler"})
PROP_MARKERS = frozenset({"=", "≠", "<", ">", "≤", "≥", "∣", "∈", "∧", "∨", "¬", "↔", "∀", "∃", "False", "True"})
# Only known inhabited, non-trivial base types seed the data-type allowlist.
# Uninhabited/trivial heads (Empty, PEmpty, Fin -- `Fin 0` is empty --, Unit,
# PUnit) are deliberately excluded: a binder `(x : Empty)` must be treated as
# a propositional hypothesis so the non-vacuity companion requirement fires.
INHABITED_TYPE_NAMES = frozenset({"Nat", "Int", "Bool", "String", "List", "Array", "BitVec"})
TYPE_NAMES = INHABITED_TYPE_NAMES
UNINHABITED_OR_TRIVIAL_TYPES = frozenset({"Empty", "PEmpty", "Fin", "PUnit", "Unit", "False"})
SORT_NAMES = frozenset({"Prop", "Type", "Sort"})
THEOREM_KEYWORDS = frozenset({"theorem", "lemma"})
LOCAL_SIG_BINDERS = frozenset({"let", "letI", "have", "haveI", "suffices", "open"})
FORBIDDEN_LEAN_TOKENS = frozenset({
    "sorry", "admit", "axiom", "opaque", "unsafe", "native_decide", "bv_decide", "bv_check",
    "sorryAx", "Lean.ofReduceBool", "Lean.ofReduceNat", "Lean.trustCompiler",
    "ofReduceBool", "ofReduceNat", "trustCompiler",
    "set_option", "run_cmd", "elab", "syntax", "addDecl",
    "macro", "macro_rules", "notation", "infix", "infixl", "infixr",
    "prefix", "postfix", "declare_syntax_cat",
    "#eval", "IO.println", "IO.eprintln",
})
MAX_MANIFEST_BYTES = 1 << 20
NO_AXIOMS_SUFFIX = "' does not depend on any axioms"
DEPENDS_MARK = "' depends on axioms: ["
OPEN_BRACKETS = ("(", "[", "{", "⟨", "⦃")
CLOSE_BRACKETS = (")", "]", "}", "⟩", "⦄")
BINDER_CLOSERS = {"(": ")", "{": "}", "[": "]", "⦃": "⦄"}


class GateError(Exception):
    """Fail-closed gate refusal with a stable semantic code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(code + ": " + detail)
        self.code = code
        self.detail = detail


# ----------------------------------------------------------------------------- self-contained Lean 4 lexer

def _is_id_first(ch: str) -> bool:
    return ch.isalpha() or ch == "_"


def _is_id_rest(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "'", "!", "?")


_CHAR_LIT_RE = re.compile(
    r"'(?:[^'\\\n]|\\(?:[\\'\"nrt]|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|u\{[0-9a-fA-F]+\}))'"
)


def _skip_string_literal(text: str, pos: int, n: int) -> int:
    """Scan past `"..."` starting at `pos`; raise GateError on EOF."""
    i = pos + 1
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
        elif ch == '"':
            return i + 1
        else:
            i += 1
    raise GateError("FAIL_LEXER", "unterminated string literal")


def _match_char_literal_end(text: str, pos: int, _n: int) -> int | None:
    """Return end offset if `pos` starts a valid Lean 4 char literal `'...'`, else None."""
    m = _CHAR_LIT_RE.match(text, pos)
    return m.end() if m else None


def _tokenize_lean_spans(source: str) -> list[tuple[str, str, int, int, int]]:
    """Lex Lean 4 source into `(kind, value, line, start, end)`; handles nested `/- -/`, raw/interp strings, char literals, `«...»`, primes."""
    raw_toks: list[tuple[str, str, int, int, int]] = []
    i = 0
    n = len(source)
    line = 1
    pending_interp = False
    in_interp_str = False
    interp_stack: list[int] = []

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if in_interp_str:
            if ch == "\\" and i + 1 < n:
                if nxt == "\n":
                    line += 1
                i += 2
            elif ch == "{":
                interp_stack.append(1)
                raw_toks.append(("SYM", "{", line, i, i + 1))
                in_interp_str = False
                i += 1
            elif ch == '"':
                raw_toks.append(("STR", "", line, i, i + 1))
                in_interp_str = False
                i += 1
            else:
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if ch == "/" and nxt == "-":
            depth = 1
            i += 3 if i + 2 < n and source[i + 2] in ("-", "!") else 2
            while i < n and depth > 0:
                if source[i] == "/" and i + 1 < n and source[i + 1] == "-":
                    depth += 1
                    i += 2
                elif source[i] == "-" and i + 1 < n and source[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    if source[i] == "\n":
                        line += 1
                    i += 1
            if depth > 0:
                raise GateError("FAIL_LEXER", "unterminated block comment")
            continue

        if ch == "-" and nxt == "-":
            while i < n and source[i] != "\n":
                i += 1
            continue

        if ch.isspace():
            if ch == "\n":
                line += 1
            i += 1
            continue

        if ch != '"':
            pending_interp = False

        if interp_stack and ch in ("{", "}"):
            if ch == "{":
                interp_stack[-1] += 1
                raw_toks.append(("SYM", "{", line, i, i + 1))
            else:
                interp_stack[-1] -= 1
                raw_toks.append(("SYM", "}", line, i, i + 1))
                if interp_stack[-1] == 0:
                    interp_stack.pop()
                    in_interp_str = True
            i += 1
            continue

        if ch == '"':
            if pending_interp:
                pending_interp = False
                in_interp_str = True
                i += 1
                continue
            end_s = _skip_string_literal(source, i, n)
            line += source.count("\n", i, end_s)
            raw_toks.append(("STR", source[i + 1 : end_s - 1], line, i, end_s))
            i = end_s
            continue

        if ch == "«":
            end_g = source.find("»", i + 1)
            if end_g == -1:
                raise GateError("FAIL_LEXER", "unterminated guillemet identifier")
            inner = source[i + 1 : end_g]
            line += inner.count("\n")
            raw_toks.append(("IDENT", inner, line, i, end_g + 1))
            i = end_g + 1
            continue

        if ch == "'":
            cend = _match_char_literal_end(source, i, n)
            if cend is not None:
                raw_toks.append(("CHAR", source[i:cend], line, i, cend))
                i = cend
            else:
                raw_toks.append(("SYM", "'", line, i, i + 1))
                i += 1
            continue

        if ch == "#" and i + 1 < n and _is_id_first(source[i + 1]):
            j = i + 2
            while j < n and _is_id_rest(source[j]):
                j += 1
            raw_toks.append(("SYM", source[i:j], line, i, j))
            i = j
            continue

        if "0" <= ch <= "9":
            j = i + 1
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            raw_toks.append(("NUM", source[i:j], line, i, j))
            i = j
            continue

        dot_prev = i > 0 and source[i - 1] == "."
        if ch == "r" and not dot_prev:
            j = i + 1
            while j < n and source[j] == "#":
                j += 1
            if j < n and source[j] == '"':
                close_seq = '"' + ("#" * (j - (i + 1)))
                close_pos = source.find(close_seq, j + 1)
                if close_pos == -1:
                    raise GateError("FAIL_LEXER", "unterminated raw string literal")
                end_pos = close_pos + len(close_seq)
                line += source.count("\n", j + 1, close_pos)
                raw_toks.append(("STR", source[j + 1 : close_pos], line, i, end_pos))
                i = end_pos
                continue

        if _is_id_first(ch):
            j = i + 1
            while j < n and _is_id_rest(source[j]):
                if source[j : j + 2] == '!"' or (source[j - 1] in ("!", "?") and source[j] == '"'):
                    break
                j += 1
            if j < n and source[j] == "!" and j + 1 < n and source[j + 1] == '"':
                j += 1
            word = source[i:j]
            if not dot_prev and word.endswith("!") and j < n and source[j] == '"':
                pending_interp = True
            raw_toks.append(("IDENT", word, line, i, j))
            i = j
            continue

        raw_toks.append(("SYM", ch, line, i, i + 1))
        i += 1

    if in_interp_str or interp_stack:
        raise GateError("FAIL_LEXER", "unterminated interpolated string")

    merged: list[list] = []
    for kind, value, tok_line, start, end in raw_toks:
        if merged and merged[-1][0] == "IDENT" and merged[-1][4] == start and (
            (kind == "SYM" and value == ".") or (kind == "IDENT" and merged[-1][1].endswith("."))
        ):
            merged[-1][1] += value
            merged[-1][4] = end
        else:
            merged.append([kind, value, tok_line, start, end])
    return [(kind, value, tok_line, start, end) for kind, value, tok_line, start, end in merged]


def _tokenize_lean_pos(source: str) -> list[tuple[str, str, int]]:
    """Lex Lean 4 source into `(kind, value, line)` tokens (span-free view of `_tokenize_lean_spans`)."""
    return [(kind, value, tok_line) for kind, value, tok_line, _start, _end in _tokenize_lean_spans(source)]


def tokenize_lean(source: str) -> list[tuple[str, str]]:
    """Lex Lean 4 source into `(kind, value)` tokens; fail closed on any lexer error."""
    return [(kind, value) for kind, value, _line in _tokenize_lean_pos(source)]


# ----------------------------------------------------------------------------- M2 normalization & parsing

def _balanced(seq: tuple[str, ...]) -> bool:
    depth = 0
    for tok in seq:
        if tok in OPEN_BRACKETS:
            depth += 1
        elif tok in CLOSE_BRACKETS:
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _strip_parens(seq: tuple[str, ...]) -> tuple[str, ...]:
    while len(seq) > 1 and seq[0] == "(" and seq[-1] == ")" and _balanced(seq[1:-1]):
        seq = seq[1:-1]
    return seq


def _split_top(seq: tuple[str, ...], seps: frozenset[str]) -> list[tuple[str, ...]]:
    parts: list[tuple[str, ...]] = []
    cur: list[str] = []
    depth = 0
    for tok in seq:
        if tok in OPEN_BRACKETS:
            depth += 1
        elif tok in CLOSE_BRACKETS:
            depth -= 1
        if depth == 0 and tok in seps:
            parts.append(tuple(cur))
            cur = []
        else:
            cur.append(tok)
    parts.append(tuple(cur))
    return parts


def _find_top(seq: tuple[str, ...], target: str, start: int = 0) -> int:
    depth = 0
    for idx in range(start, len(seq)):
        tok = seq[idx]
        if tok in OPEN_BRACKETS:
            depth += 1
        elif tok in CLOSE_BRACKETS:
            depth -= 1
        elif depth == 0 and tok == target:
            return idx
    return -1


def _canon_seq(seq: tuple[str, ...]) -> tuple[str, ...]:
    """Normalize ASCII multi-char Lean operators and `_root_.` prefixes."""
    out: list[str] = []
    i = 0
    n = len(seq)
    while i < n:
        if i + 2 < n and seq[i] == "<" and seq[i + 1] == "-" and seq[i + 2] == ">":
            out.append("↔")
            i += 3
        elif i + 1 < n and seq[i] == "-" and seq[i + 1] == ">":
            out.append("→")
            i += 2
        elif i + 1 < n and seq[i] == "/" and seq[i + 1] == "\\":
            out.append("∧")
            i += 2
        elif i + 1 < n and seq[i] == "\\" and seq[i + 1] == "/":
            out.append("∨")
            i += 2
        elif i + 1 < n and seq[i] == "<" and seq[i + 1] == "=":
            out.append("≤")
            i += 2
        elif i + 1 < n and seq[i] == ">" and seq[i + 1] == "=":
            out.append("≥")
            i += 2
        elif i + 1 < n and seq[i] == "!" and seq[i + 1] == "=":
            out.append("≠")
            i += 2
        elif i + 1 < n and seq[i] == ":" and seq[i + 1] == "=":
            out.append(":=")
            i += 2
        else:
            tok = seq[i]
            while tok.startswith("_root_."):
                tok = tok[7:]
            out.append(tok)
            i += 1
    return tuple(out)


def _is_sort_expr(seq: tuple[str, ...]) -> bool:
    cur = _strip_parens(seq)
    colon = _find_top(cur, ":")
    if colon != -1:
        lhs = _strip_parens(cur[:colon])
        rhs = _strip_parens(cur[colon + 1 :])
        return _is_sort_expr(lhs) and _is_sort_expr(rhs)
    return bool(cur) and cur[0] in SORT_NAMES and (len(cur) == 1 or cur[0] in ("Type", "Sort"))


def _normalize_prop_expr(seq: tuple[str, ...]) -> tuple[str, ...]:
    """Recursively peel type ascriptions, `show..from`, and `id`."""
    cur = _canon_seq(seq)
    while True:
        prev = cur
        cur = _strip_parens(cur)
        if cur[:1] == ("show",):
            idx = _find_top(cur, "from", 1)
            if idx != -1:
                cur = cur[idx + 1 :]
                continue
        if cur[:1] == ("id",) and len(cur) >= 2:
            cur = cur[1:]
            continue
        if len(cur) >= 4 and cur[0] == "@" and cur[1] == "id":
            cur = cur[3:]
            continue
        colon = _find_top(cur, ":")
        if colon != -1 and _find_top(cur, "→") == -1 and _find_top(cur, "∀") == -1 and _is_sort_expr(cur[colon + 1 :]):
            cur = cur[:colon]
            continue
        if cur == prev:
            break
    return cur


def _parse_binder_group(seq: tuple[str, ...]) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Parse bracketed `(x : T) ...` or unbracketed `x y : T` binders into `[(names, type)]`."""
    out: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
    i = 0
    n = len(seq)
    while i < n:
        tok = seq[i]
        if tok in BINDER_CLOSERS:
            close = BINDER_CLOSERS[tok]
            depth = 0
            k = i
            while k < n:
                if seq[k] == tok:
                    depth += 1
                elif seq[k] == close:
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            if k >= n:
                raise GateError("FAIL_SIGNATURE_PARSE", "unclosed binder")
            inner = seq[i + 1 : k]
            colon = _find_top(inner, ":")
            if colon != -1:
                out.append((inner[:colon], _canon_seq(inner[colon + 1 :])))
            i = k + 1
        else:
            rest = seq[i:]
            colon = _find_top(rest, ":")
            if colon != -1:
                out.append((rest[:colon], _canon_seq(rest[colon + 1 :])))
            else:
                mem = _find_top(rest, "∈")
                if mem != -1:
                    out.append((rest[:mem], _canon_seq(rest[mem + 1 :])))
                elif rest:
                    out.append((rest, ()))
            break
    return out


def _drop_forall(body: tuple[str, ...]) -> tuple[list[tuple[tuple[str, ...], tuple[str, ...]]], tuple[str, ...]]:
    depth = 0
    for idx, tok in enumerate(body):
        if tok in OPEN_BRACKETS:
            depth += 1
        elif tok in CLOSE_BRACKETS:
            depth -= 1
        elif tok == "," and depth == 0:
            return _parse_binder_group(body[1:idx]), body[idx + 1 :]
    raise GateError("FAIL_SIGNATURE_PARSE", "forall without comma")


def _is_data_or_type(side: tuple[str, ...], prop_vars: set[str], type_vars: set[str], data_types: set[str]) -> bool:
    """Return True iff `side` is manifestly a non-Prop type/sort or data-typed identifier."""
    cur = _normalize_prop_expr(side)
    if not cur:
        return True
    if _is_sort_expr(cur):
        return True
    parts = [_normalize_prop_expr(p) for p in _split_top(cur, frozenset({"→"}))]
    cod = parts[-1]
    if not cod:
        return True
    if _is_sort_expr(cod):
        return cod != ("Prop",)
    head = cod[0]
    if head in data_types or head in type_vars:
        return True
    return False


def _is_propositional(side: tuple[str, ...], prop_vars: set[str], type_vars: set[str], data_types: set[str]) -> bool:
    """True for relations, Prop variables, predicate applications, and Prop-codomain arrows."""
    cur = _normalize_prop_expr(side)
    if PROP_MARKERS.intersection(cur):
        return True
    if len(cur) == 1:
        tok = cur[0]
        if tok in prop_vars:
            return True
        if tok in data_types or tok in type_vars or tok in SORT_NAMES:
            return False
        return True
    return not _is_data_or_type(cur, prop_vars, type_vars, data_types)


def _peel_conclusion(
    concl: tuple[str, ...],
    prop_vars: set[str],
    type_vars: set[str],
    data_types: set[str],
) -> tuple[list[tuple[str, ...]], tuple[str, ...]]:
    """Iteratively peel `∀`, `→`, named Pi `(h : P) →`, and wrapper forms from a conclusion."""
    antecedents: list[tuple[str, ...]] = []
    body = _normalize_prop_expr(concl)
    while True:
        prev = body
        body = _normalize_prop_expr(body)
        if body[:1] in (("∀",), ("forall",), ("Π",)):
            f_binders, rest = _drop_forall(body)
            for names, btype in f_binders:
                nb = _normalize_prop_expr(btype)
                if nb == ("Prop",):
                    prop_vars.update(names)
                elif _is_sort_expr(nb):
                    type_vars.update(names)
                else:
                    if _is_propositional(nb, prop_vars, type_vars, data_types):
                        antecedents.append(nb)
                    else:
                        type_vars.update(names)
            body = _normalize_prop_expr(rest)
            continue
        arrows = _split_top(body, frozenset({"→"}))
        if len(arrows) > 1:
            for part in arrows[:-1]:
                p = _strip_parens(part)
                colon = _find_top(p, ":")
                if colon != -1 and _find_top(p, "→") == -1 and _find_top(p, "∀") == -1 and not _is_sort_expr(p[colon + 1 :]):
                    names = p[:colon]
                    btype = _normalize_prop_expr(p[colon + 1 :])
                    if btype == ("Prop",):
                        prop_vars.update(names)
                    elif _is_sort_expr(btype):
                        type_vars.update(names)
                    elif _is_propositional(btype, prop_vars, type_vars, data_types):
                        antecedents.append(btype)
                    else:
                        type_vars.update(names)
                else:
                    np = _normalize_prop_expr(p)
                    if _is_propositional(np, prop_vars, type_vars, data_types):
                        antecedents.append(np)
            body = _normalize_prop_expr(arrows[-1])
            continue
        if body == prev:
            break
    return antecedents, body


def _split_top_app_args(seq: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Split a sequence of prefix-application argument tokens into top-level balanced units."""
    args: list[tuple[str, ...]] = []
    i = 0
    n = len(seq)
    while i < n:
        tok = seq[i]
        if tok in OPEN_BRACKETS:
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                if seq[j] in OPEN_BRACKETS:
                    depth += 1
                elif seq[j] in CLOSE_BRACKETS:
                    depth -= 1
                j += 1
            args.append(seq[i:j])
            i = j
        else:
            args.append((tok,))
            i += 1
    return args


def _split_conjuncts(expr: tuple[str, ...]) -> list[tuple[str, ...]]:
    cur = _peel_exists(expr)
    parts = _split_top(cur, frozenset({"∧"}))
    if len(parts) > 1:
        out: list[tuple[str, ...]] = []
        for part in parts:
            out.extend(_split_conjuncts(part))
        return out
    if cur[:1] in (("And",), ("Prod",), ("PProd",)):
        args = _split_top_app_args(cur[1:])
        if len(args) == 2:
            return _split_conjuncts(args[0]) + _split_conjuncts(args[1])
    return [cur]


_FORBIDDEN_LAST_SEGMENTS = frozenset(tok.rsplit(".", 1)[-1] for tok in FORBIDDEN_LEAN_TOKENS)


def _scan_forbidden_tokens(toks: list[tuple[str, str, int]]) -> None:
    for idx, (kind, val, _line) in enumerate(toks):
        if val == "#print":
            # Only the stripped `#print axioms <ident>` form (same line) is
            # allowed; any other `#print` (e.g. `#print "..."`) could forge
            # harness stdout. `#eval` is already in FORBIDDEN_LEAN_TOKENS.
            if not (
                idx + 2 < len(toks)
                and toks[idx + 1][1] == "axioms"
                and toks[idx + 1][2] == _line
                and toks[idx + 2][0] == "IDENT"
                and toks[idx + 2][2] == _line
            ):
                raise GateError("FAIL_FORBIDDEN_TOKEN", "#print")
            continue
        if val in FORBIDDEN_LEAN_TOKENS:
            raise GateError("FAIL_FORBIDDEN_TOKEN", val)
        if kind == "IDENT":
            # The lexer dot-merges qualified names (e.g. `_root_.sorryAx`,
            # `_root_.Lean.ofReduceBool`) into one IDENT; match every dotted
            # suffix and the final segment so qualification cannot bypass.
            parts = val.split(".")
            suffixes = [".".join(parts[i:]) for i in range(len(parts))]
            if any(sfx in FORBIDDEN_LEAN_TOKENS for sfx in suffixes) or (
                parts[-1] in _FORBIDDEN_LAST_SEGMENTS
            ):
                raise GateError("FAIL_FORBIDDEN_TOKEN", val)
            if val == "open" and idx + 1 < len(toks) and toks[idx + 1][1] in ("Lean", "_root_.Lean"):
                raise GateError("FAIL_FORBIDDEN_TOKEN", "open Lean")
        if kind == "IDENT" and val == "decide" and idx + 2 < len(toks):
            if toks[idx + 1][1] == "+" and toks[idx + 2][1] == "native":
                raise GateError("FAIL_FORBIDDEN_TOKEN", "decide +native")


def _consume_binders(
    toks: list[tuple[str, str, int]], j: int, name: str
) -> tuple[list[tuple[tuple[str, ...], tuple[str, ...]]], int]:
    binders: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
    n = len(toks)
    while j < n and toks[j][1] in BINDER_CLOSERS:
        opener = toks[j][1]
        close = BINDER_CLOSERS[opener]
        depth = 0
        k = j
        while k < n:
            if toks[k][1] == opener:
                depth += 1
            elif toks[k][1] == close:
                depth -= 1
                if depth == 0:
                    break
            k += 1
        if k >= n:
            raise GateError("FAIL_SIGNATURE_PARSE", "unclosed binder in " + name)
        inner = tuple(toks[m][1] for m in range(j + 1, k))
        colon = _find_top(inner, ":")
        if colon != -1:
            binders.append((inner[:colon], _canon_seq(inner[colon + 1 :])))
        j = k + 1
    return binders, j


def _find_decl_body_sep(toks: list[tuple[str, str, int]], start: int, name: str) -> int:
    """Find the declaration's top-level `:=`, `where`, or `|`, failing closed on local binders in the type signature."""
    n = len(toks)
    depth = 0
    k = start
    while k < n:
        kind, val, _ln = toks[k]
        if kind == "IDENT" and val in LOCAL_SIG_BINDERS:
            raise GateError("FAIL_TYPE_SIG_LOCAL_BINDING", name + ": " + val)
        if val in OPEN_BRACKETS:
            depth += 1
        elif val in CLOSE_BRACKETS:
            depth -= 1
        elif depth == 0:
            if kind == "IDENT" and val in _DECL_STOP_KEYWORDS:
                return -1
            if val == ":" and k + 1 < n and toks[k + 1][1] == "=":
                return k
            if val in ("where", "|"):
                return k
        k += 1
    return -1


_DECL_STOP_KEYWORDS = frozenset({
    "theorem", "lemma", "example", "def", "abbrev", "instance",
    "structure", "inductive", "namespace", "section", "end",
    "variable", "include", "omit", "import", "attribute", "set_option",
    "#print", "#check", "#eval",
})


def _scan_body_until_next_decl(toks: list[tuple[str, str, int]], start: int) -> tuple[tuple[str, ...], int]:
    """Collect tokens from `start` until the next top-level command keyword at bracket depth 0."""
    n = len(toks)
    depth = 0
    k = start
    out: list[str] = []
    while k < n:
        kind, val, _ln = toks[k]
        if depth == 0 and kind == "IDENT" and val in _DECL_STOP_KEYWORDS:
            break
        if val in OPEN_BRACKETS:
            depth += 1
        elif val in CLOSE_BRACKETS:
            depth -= 1
        out.append(val)
        k += 1
    return tuple(out), k


def _is_nonprop_type_decl(body_toks: tuple[str, ...]) -> bool:
    """Allowlist `structure`/`inductive` into `data_types` iff non-Prop (unannotated or explicit `Type`/`Sort >= 1`)."""
    if not body_toks or body_toks[0] != ":":
        return True
    sep_idx = len(body_toks)
    depth = 0
    for idx in range(1, len(body_toks)):
        tok = body_toks[idx]
        if tok in OPEN_BRACKETS:
            depth += 1
        elif tok in CLOSE_BRACKETS:
            depth -= 1
        elif depth == 0 and (
            tok in ("where", "|", ":=")
            or (tok == ":" and idx + 1 < len(body_toks) and body_toks[idx + 1] == "=")
        ):
            sep_idx = idx
            break
    ann = _canon_seq(body_toks[1:sep_idx])
    while ann[:1] in (("∀",), ("forall",), ("Π",)):
        _fb, rest = _drop_forall(ann)
        ann = _normalize_prop_expr(rest)
    parts = _split_top(ann, frozenset({"→"}))
    target = _normalize_prop_expr(parts[-1]) if parts else ()
    if not target:
        return False
    if target[0] == "Type":
        return True
    if target[0] == "Sort" and len(target) == 2 and target[1].isdigit() and int(target[1]) >= 1:
        return True
    return False


def _head_name(tok: str) -> str:
    name = tok
    while name.startswith("_root_."):
        name = name[7:]
    return name.rsplit(".", 1)[-1]


def _is_inhabited_type_expr(seq: tuple[str, ...], data_types: set[str]) -> bool:
    """True iff `seq` is manifestly inhabited: an allowlisted base/verified type head.

    Fail-closed: unknown heads, type parameters, Prop-valued or uninhabited /
    trivial heads, and any propositional marker make the answer False. Arrow
    types are inhabited iff their codomain is. Container heads (`List`,
    `Array`) are inhabited regardless of their element type.
    """
    cur = _normalize_prop_expr(seq)
    if not cur:
        return False
    parts = [_normalize_prop_expr(p) for p in _split_top(cur, frozenset({"→"}))]
    cod = parts[-1]
    if not cod:
        return False
    if _is_sort_expr(cod):
        return cod != ("Prop",)
    if PROP_MARKERS.intersection(cod):
        return False
    head = _head_name(cod[0])
    if head in UNINHABITED_OR_TRIVIAL_TYPES or cod[0] in UNINHABITED_OR_TRIVIAL_TYPES:
        return False
    if head in ("List", "Array"):
        return True
    if any(_head_name(tok) in UNINHABITED_OR_TRIVIAL_TYPES for tok in cod):
        return False
    return head in {_head_name(d) for d in data_types} or cod[0] in data_types


def _field_type_segments(body: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Split a structure `where` body into field-type segments at top-level `name :` starts."""
    segments: list[tuple[str, ...]] = []
    cur: list[str] | None = None
    depth = 0
    i = 0
    while i < len(body):
        tok = body[i]
        is_field_start = (
            depth == 0 and i + 1 < len(body) and body[i + 1] == ":"
            and not (i + 2 < len(body) and body[i + 2] == "=")
            and tok not in OPEN_BRACKETS and tok not in CLOSE_BRACKETS
        )
        if is_field_start:
            if cur is not None:
                segments.append(tuple(cur))
            cur = []
            i += 2
            continue
        if tok in OPEN_BRACKETS:
            depth += 1
        elif tok in CLOSE_BRACKETS:
            depth -= 1
        if cur is not None:
            cur.append(tok)
        i += 1
    if cur is not None:
        segments.append(tuple(cur))
    return segments


def _is_inhabited_type_decl(
    kind_decl: str, short: str, body_toks: tuple[str, ...], data_types: set[str]
) -> bool:
    """True iff a `structure`/`inductive` is non-Prop AND manifestly inhabited.

    A sort annotation alone never suffices: structures need >= 1 field and
    every field type inhabited (so `structure S : Type where h : False` is
    rejected); inductives need >= 1 constructor whose argument types are all
    inhabited (so empty inductives are rejected).
    """
    if not _is_nonprop_type_decl(body_toks):
        return False
    body = _canon_seq(body_toks)
    where_idx = _find_top(body, "where")
    rest = body[where_idx + 1 :] if where_idx != -1 else body
    if kind_decl == "structure":
        if where_idx == -1 or not rest:
            return False
        segments = _field_type_segments(rest)
        if not segments:
            return False
        return all(_is_inhabited_type_expr(seg, data_types) for seg in segments)
    # inductive
    if "|" not in rest:
        return False
    ctors = [c for c in _split_top(rest, frozenset({"|"})) if c]
    if rest[:1] != ("|",):
        ctors = ctors[1:]
    for ctor in ctors:
        ctor = _normalize_prop_expr(ctor)
        if not ctor:
            continue
        colon = _find_top(ctor, ":")
        if colon == -1:
            # Nullary or binder-only constructor: binder types must be inhabited.
            binders = _parse_binder_group(ctor[1:])
            if all(_is_inhabited_type_expr(bt, data_types) for _n, bt in binders if bt):
                return True
            continue
        pre = ctor[1:colon]
        binders = _parse_binder_group(pre) if pre and pre[0] in BINDER_CLOSERS else []
        if any(not _is_inhabited_type_expr(bt, data_types) for _n, bt in binders if bt):
            continue
        arg_parts = [_normalize_prop_expr(p) for p in _split_top(ctor[colon + 1 :], frozenset({"→"}))]
        if not arg_parts or not arg_parts[-1] or _head_name(arg_parts[-1][0]) != short:
            continue
        args = arg_parts[:-1]
        ok = True
        for arg in args:
            inner = arg
            bcolon = _find_top(_strip_parens(arg), ":")
            if arg[:1] == ("(",) and bcolon != -1:
                inner = _strip_parens(arg)[bcolon + 1 :]
            if _head_name(inner[0]) == short or not _is_inhabited_type_expr(inner, data_types):
                ok = False
                break
        if ok:
            return True
    return False


def _extract_declarations(source: str) -> dict:
    """Parse Lean 4 declarations (`theorem`/`lemma`/`example`/`def`/`abbrev`/`instance`/`structure`/`inductive`)."""
    toks = _tokenize_lean_pos(source)
    _scan_forbidden_tokens(toks)
    n = len(toks)
    ns: list[str] = []
    scopes: list[tuple[str, str | None, list[tuple[tuple[str, ...], tuple[str, ...]]], set[str]]] = [("root", None, [], set())]
    data_types: set[str] = set(TYPE_NAMES)
    prop_alias_types: set[str] = set()
    theorems: list[dict] = []
    examples: list[dict] = []
    prop_defs: list[dict] = []
    audit_defs: list[str] = []
    unnamed_instances = 0

    i = 0
    while i < n:
        kind, val, _line = toks[i]
        if kind == "IDENT" and val == "namespace" and i + 1 < n:
            ns_name = toks[i + 1][1]
            ns.append(ns_name)
            scopes.append(("namespace", ns_name, [], set()))
            i += 2
            continue
        if kind == "IDENT" and val == "section":
            sec_name = toks[i + 1][1] if i + 1 < n and toks[i + 1][0] == "IDENT" and toks[i + 1][2] == _line else None
            scopes.append(("section", sec_name, [], set()))
            i += 2 if sec_name is not None else 1
            continue
        if kind == "IDENT" and val == "end":
            end_name = toks[i + 1][1] if i + 1 < n and toks[i + 1][0] == "IDENT" and toks[i + 1][2] == _line else None
            if len(scopes) > 1:
                s_kind, s_name, _, _ = scopes.pop()
                if s_kind == "namespace" and ns and (end_name is None or end_name == ns[-1]):
                    ns.pop()
            elif ns and end_name == ns[-1]:
                ns.pop()
            i += 2 if end_name is not None else 1
            continue
        if kind == "IDENT" and val == "variable":
            vbinders, _j = _consume_binders(toks, i + 1, "variable")
            for _names, btype in vbinders:
                for tok in btype:
                    if tok in LOCAL_SIG_BINDERS:
                        raise GateError("FAIL_TYPE_SIG_LOCAL_BINDING", "variable: " + tok)
            raise GateError("FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN", "variable")
        if kind == "IDENT" and val == "include":
            raise GateError("FAIL_VARIABLE_OR_INCLUDE_FORBIDDEN", "include")
        if kind == "IDENT" and val == "omit":
            j = i + 1
            while j < n and toks[j][0] == "IDENT" and toks[j][2] == _line and toks[j][1] not in _DECL_STOP_KEYWORDS:
                scopes[-1][3].add(toks[j][1])
                j += 1
            i = j
            continue
        if kind == "IDENT" and val in ("structure", "inductive") and i + 1 < n and toks[i + 1][0] == "IDENT":
            short = toks[i + 1][1]
            s_binders, j = _consume_binders(toks, i + 2, short)
            for _names, btype in s_binders:
                for tok in btype:
                    if tok in LOCAL_SIG_BINDERS:
                        raise GateError("FAIL_TYPE_SIG_LOCAL_BINDING", short + ": " + tok)
            body_toks, next_i = _scan_body_until_next_decl(toks, j)
            for tok in body_toks:
                if tok in LOCAL_SIG_BINDERS:
                    raise GateError("FAIL_TYPE_SIG_LOCAL_BINDING", short + ": " + tok)
            if _is_inhabited_type_decl(val, short, body_toks, data_types):
                data_types.add(short)
                if ns:
                    data_types.add(".".join(ns + [short]))
            i = next_i
            continue
        if kind == "IDENT" and val in ("theorem", "lemma", "example", "def", "abbrev", "instance"):
            is_example = val == "example"
            is_thm = val in THEOREM_KEYWORDS
            is_instance = val == "instance"
            if is_example:
                name = "<example>"
                j = i + 1
            elif is_instance and (i + 1 >= n or toks[i + 1][1] == ":" or toks[i + 1][1] in BINDER_CLOSERS):
                unnamed_instances += 1
                name = "<unnamed_instance>"
                j = i + 1
            else:
                if i + 1 >= n or toks[i + 1][0] != "IDENT":
                    raise GateError("FAIL_SIGNATURE_PARSE", val + " keyword without a name")
                name = ".".join(ns + [toks[i + 1][1]])
                j = i + 2
            local_binders, j = _consume_binders(toks, j, name)
            for _names, btype in local_binders:
                for tok in btype:
                    if tok in LOCAL_SIG_BINDERS:
                        raise GateError("FAIL_TYPE_SIG_LOCAL_BINDING", name + ": " + tok)
            is_assign_at_j = (
                j + 1 < n and toks[j][1] == ":" and toks[j + 1][1] == "="
            ) if j < n else False
            if j >= n or toks[j][1] != ":" or is_assign_at_j:
                # Untyped `def`/`abbrev`/`instance` (e.g. `def bad := sorryAx`
                # or `def foo (x : Nat) := ...`): never skip silently. Audit
                # the full declaration span fail-closed via `audit_defs` so
                # the live harness `#print axioms` covers it; theorems and
                # examples without a type colon are rejected outright.
                if is_thm or is_example:
                    raise GateError("FAIL_SIGNATURE_PARSE", "missing type colon in " + name)
                if j >= n:
                    raise GateError("FAIL_SIGNATURE_PARSE", "missing body in " + name)
                sep = j if is_assign_at_j else _find_decl_body_sep(toks, j, name)
                if sep < 0:
                    raise GateError("FAIL_SIGNATURE_PARSE", "missing := in untyped " + name)
                _body_toks, next_i = _scan_body_until_next_decl(toks, sep)
                audit_defs.append(name)
                prop_defs.append({
                    "name": name,
                    "binders": list(local_binders),
                    "conclusion": (),
                    "kind": val,
                })
                i = next_i if next_i > sep else sep + 1
                continue
            k = _find_decl_body_sep(toks, j + 1, name)
            if k < 0:
                raise GateError("FAIL_SIGNATURE_PARSE", "missing := in " + name)
            concl = _canon_seq(tuple(toks[m][1] for m in range(j + 1, k)))
            next_decl = k + 1
            # `variable`/`include` are forbidden above, so no binders are
            # ever inherited from scope; only local binders count.
            inherited: list = []
            entry = {
                "name": name,
                "binders": inherited + local_binders,
                "conclusion": concl,
                "kind": val,
            }
            if is_thm:
                theorems.append(entry)
            elif is_example:
                examples.append(entry)
            else:
                audit_defs.append(name)
                if _is_sort_expr(concl):
                    body_start = k + 2 if (k + 1 < n and toks[k + 1][1] == "=") else k + 1
                    body_toks, _ = _scan_body_until_next_decl(toks, body_start)
                    body_norm = _normalize_prop_expr(body_toks)
                    short_def = name.rsplit(".", 1)[-1]
                    aliases_prop_or_sort = (
                        _normalize_prop_expr(concl) == ("Prop",)
                        or _is_sort_expr(body_norm)
                        or any(tok in SORT_NAMES or tok in prop_alias_types for tok in body_norm)
                    )
                    if aliases_prop_or_sort or not _is_inhabited_type_expr(body_norm, data_types):
                        # Only aliases of manifestly inhabited types join the
                        # data allowlist; `def MyEmpty : Type := Empty` must not.
                        prop_alias_types.add(short_def)
                        prop_alias_types.add(name)
                    else:
                        data_types.add(short_def)
                        data_types.add(name)
                else:
                    prop_defs.append(entry)
            i = next_decl
            continue
        i += 1

    return {
        "theorems": theorems,
        "examples": examples,
        "prop_defs": prop_defs,
        "audit_defs": audit_defs,
        "unnamed_instances": unnamed_instances,
        "data_types": data_types,
    }


def extract_theorems(source: str) -> list[dict]:
    """Return `[{name, binders: [(names, type)], conclusion}]` for every `theorem`/`lemma` command."""
    return _extract_declarations(source)["theorems"]


def _check_entry_m2(entry: dict, data_types: set[str]) -> None:
    prop_vars: set[str] = set()
    type_vars: set[str] = set()
    hyps: list[tuple[str, ...]] = []
    for names, btype in entry["binders"]:
        nb = _normalize_prop_expr(btype)
        if nb == ("Prop",):
            prop_vars.update(names)
        elif _is_sort_expr(nb):
            type_vars.update(names)
        else:
            hyps.append(nb)
            if not _is_propositional(nb, prop_vars, type_vars, data_types):
                type_vars.update(names)
    antecedents, final = _peel_conclusion(entry["conclusion"], prop_vars, type_vars, data_types)
    for hyp in hyps + antecedents:
        sides = [_normalize_prop_expr(p) for p in _split_top(hyp, frozenset({"→"}))]
        if len(sides) >= 2 and sides[-1] in sides[:-1] and _is_propositional(sides[-1], prop_vars, type_vars, data_types):
            raise GateError("FAIL_TAUTOLOGICAL_HYPOTHESIS", entry["name"])
    # Recursively conjunct-split hypotheses/antecedents too (as M1 does), so
    # e.g. `(h : P ∧ Q) : Q ∧ P` is caught: each conclusion conjunct is
    # compared against both whole hypotheses and their `∧` conjuncts.
    hyp_pool: list[tuple[str, ...]] = list(hyps) + list(antecedents)
    for hyp in list(hyps) + list(antecedents):
        for conj in _split_conjuncts(hyp):
            norm_conj = _normalize_prop_expr(conj)
            if norm_conj not in hyp_pool:
                hyp_pool.append(norm_conj)
    if ("False",) in hyp_pool:
        raise GateError("FAIL_SELF_ASSUMPTION", entry["name"] + " (ex falso)")
    for conj in _split_conjuncts(final):
        if _normalize_prop_expr(conj) in hyp_pool:
            raise GateError("FAIL_SELF_ASSUMPTION", entry["name"])


def check_self_assumption(source: str) -> dict:
    """Gate M2 (static token-level signature screener, not a Lean kernel elaborator).

    Heuristic pre-filter paired with live Lean M1 and comparator M3: refuse
    any theorem/example/Prop-def whose conclusion restates a hypothesis or
    is tautological.
    """
    info = _extract_declarations(source)
    data_types = info["data_types"]
    for entry in info["prop_defs"]:
        pvars: set[str] = set()
        tvars: set[str] = set()
        for names, btype in entry["binders"]:
            nb = _normalize_prop_expr(btype)
            if nb == ("Prop",):
                pvars.update(names)
            elif _is_sort_expr(nb) or not _is_propositional(nb, pvars, tvars, data_types):
                tvars.update(names)
        if _is_propositional(entry["conclusion"], pvars, tvars, data_types):
            _check_entry_m2(entry, data_types)
    theorems = info["theorems"]
    if not theorems and not info["examples"]:
        raise GateError("FAIL_NO_THEOREMS", "no theorem declarations found")
    for entry in theorems + info["examples"]:
        _check_entry_m2(entry, data_types)
    return {"gate": "M2", "status": "PASS", "m2_scope": "static_token_screener", "theorems_checked": len(theorems)}


# ----------------------------------------------------------------------------- M1

def parse_axiom_report(text: str) -> dict[str, tuple[str, ...]]:
    """Parse Lean `#print axioms` output; every quoted line must match one of the two exact forms."""
    report: dict[str, tuple[str, ...]] = {}
    for line in text.split("\n"):
        line = line.rstrip("\r")
        if ": error" in line:
            raise GateError("FAIL_LEAN_ERROR", line)
        if not line.startswith("'"):
            continue
        if line.endswith(NO_AXIOMS_SUFFIX):
            name = line[1 : -len(NO_AXIOMS_SUFFIX)]
            axioms: tuple[str, ...] = ()
        elif DEPENDS_MARK in line and line.endswith("]"):
            name, rest = line[1:].split(DEPENDS_MARK, 1)
            axioms = tuple(a.strip() for a in rest[:-1].split(","))
        else:
            raise GateError("FAIL_AXIOM_REPORT_PARSE", line)
        if not name or "'" in name or name in report:
            raise GateError("FAIL_AXIOM_REPORT_PARSE", "bad or duplicate name: " + line)
        report[name] = axioms
    return report


def _extract_prop_hypotheses(
    thm: dict, data_types: set[str] | None = None
) -> tuple[list[tuple[str, ...]], set[str]]:
    """Return `(prop_hyp_conjuncts, data_bound_vars)` for `thm`."""
    dtypes = data_types if data_types is not None else set(TYPE_NAMES)
    prop_vars: set[str] = set()
    type_vars: set[str] = set()
    data_bound_vars: set[str] = set()
    raw_hyps: list[tuple[str, ...]] = []
    for names, btype in thm["binders"]:
        nb = _normalize_prop_expr(btype)
        if nb == ("Prop",):
            prop_vars.update(names)
        elif _is_sort_expr(nb):
            type_vars.update(names)
            data_bound_vars.update(names)
        elif _is_propositional(nb, prop_vars, type_vars, dtypes):
            raw_hyps.append(nb)
        else:
            type_vars.update(names)
            data_bound_vars.update(names)
    tv_before = set(type_vars)
    antecedents, _final = _peel_conclusion(thm["conclusion"], prop_vars, type_vars, dtypes)
    data_bound_vars.update(type_vars - tv_before)
    raw_hyps.extend(antecedents)
    hyps: list[tuple[str, ...]] = []
    for hyp in raw_hyps:
        hyps.extend(_split_conjuncts(hyp))
    return hyps, data_bound_vars


def _has_prop_hypothesis(thm: dict, data_types: set[str] | None = None) -> bool:
    """Return True iff `thm` takes any Prop-valued hypothesis in its binders or peeled conclusion."""
    hyps, _bvars = _extract_prop_hypotheses(thm, data_types)
    return len(hyps) > 0


def _validate_axioms(report: dict[str, tuple[str, ...]], allowed: frozenset[str]) -> set[str]:
    union: set[str] = set()
    for name in sorted(report):
        axs = set(report[name])
        union |= axs
        if axs & FORBIDDEN_AXIOMS:
            raise GateError("FAIL_FORBIDDEN_AXIOM", name + " uses " + ",".join(sorted(axs & FORBIDDEN_AXIOMS)))
        if "Classical.choice" in axs and "Classical.choice" not in allowed:
            raise GateError("FAIL_CLASSICAL_CHOICE", name)
        if not axs <= allowed:
            raise GateError("FAIL_AXIOM_PROFILE", name + " uses " + ",".join(sorted(axs - allowed)))
    return union


_NONVACUITY_GENERIC = frozenset({
    "(", ")", "[", "]", "{", "}", ",", ":", ".", "→", "∀", "∃", "∧", "∨", "¬", "↔", "∈", "∉",
    "Nat", "Int", "Prop", "Type", "Sort", "Bool", "List", "True", "False", "Fin",
    "forall", "Exists", "Or", "Not", "And", "Iff",
})

_REL_GROUPS: dict[str, frozenset[str]] = {
    "=": frozenset({"="}),
    "≠": frozenset({"≠"}),
    "<": frozenset({"<", ">"}),
    ">": frozenset({"<", ">"}),
    "≤": frozenset({"≤", "≥"}),
    "≥": frozenset({"≤", "≥"}),
}
_ARITH_OPS = frozenset({"+", "-", "*", "/", "%"})


def _is_trivial_nonvacuity_concl(concl: tuple[str, ...]) -> bool:
    norm = _normalize_prop_expr(concl)
    if norm in (("True",), ("False",), ("¬", "False"), ("Not", "False")):
        return True
    for conj in _split_conjuncts(norm):
        if conj in (("True",), ("False",), ("¬", "False"), ("Not", "False")):
            return True
        eq_parts = _split_top(conj, frozenset({"="}))
        if len(eq_parts) == 2 and _normalize_prop_expr(eq_parts[0]) == _normalize_prop_expr(eq_parts[1]):
            return True
    return False


def _peel_exists(expr: tuple[str, ...]) -> tuple[str, ...]:
    cur = _normalize_prop_expr(expr)
    while cur[:1] in (("∃",), ("Exists",)):
        if cur[:1] == ("∃",):
            comma = _find_top(cur, ",")
            if comma == -1:
                raise GateError("FAIL_NONVACUITY_WITNESS", "malformed existential witness")
            cur = _normalize_prop_expr(cur[comma + 1 :])
            continue
        rest = _normalize_prop_expr(cur[1:])
        if rest[:1] in (("fun",), ("λ",)):
            depth = 0
            body_start = -1
            for idx in range(1, len(rest)):
                tok = rest[idx]
                if tok in OPEN_BRACKETS:
                    depth += 1
                elif tok in CLOSE_BRACKETS:
                    depth -= 1
                elif depth == 0:
                    if tok == "↦":
                        body_start = idx + 1
                        break
                    if tok == "=" and idx + 1 < len(rest) and rest[idx + 1] == ">":
                        body_start = idx + 2
                        break
            if body_start == -1 or body_start >= len(rest):
                raise GateError("FAIL_NONVACUITY_WITNESS", "malformed Exists witness")
            cur = _normalize_prop_expr(rest[body_start:])
        else:
            if not rest:
                raise GateError("FAIL_NONVACUITY_WITNESS", "malformed Exists witness")
            cur = rest
    return cur


def _validate_nonvacuity_conjunct(conj: tuple[str, ...], allow_forall_impl: bool, name: str) -> None:
    cur = _peel_exists(conj)
    if not cur or _is_trivial_nonvacuity_concl(cur):
        raise GateError("FAIL_NONVACUITY_WITNESS", name + " is trivial")
    if cur[0] in ("∀", "forall", "Π"):
        _fb, rest = _drop_forall(cur)
        inner = _normalize_prop_expr(rest)
        if not inner or inner[0] in ("¬", "Not"):
            raise GateError("FAIL_NONVACUITY_WITNESS", name + " uses negative witness")
        if inner[0] in ("Or", "Iff"):
            raise GateError("FAIL_NONVACUITY_WITNESS", name + " uses disjunctive/biconditional witness")
        seps = frozenset({"∨", "Or", "↔"}) if allow_forall_impl else frozenset({"∨", "Or", "→", "↔"})
        if len(_split_top(inner, seps)) > 1:
            raise GateError("FAIL_NONVACUITY_WITNESS", name + " uses disjunctive/implication/biconditional witness")
        return
    if cur[0] in ("¬", "Not"):
        raise GateError("FAIL_NONVACUITY_WITNESS", name + " uses negative/refutation witness")
    if cur[0] in ("Or", "Iff"):
        raise GateError("FAIL_NONVACUITY_WITNESS", name + " uses disjunctive/biconditional witness")
    if len(_split_top(cur, frozenset({"∨", "Or", "→", "↔"}))) > 1:
        raise GateError("FAIL_NONVACUITY_WITNESS", name + " uses disjunctive/implication/biconditional witness")


def _conj_instantiates_hyp(conj: tuple[str, ...], hyp: tuple[str, ...], data_bound_vars: set[str]) -> bool:
    h_cur = _normalize_prop_expr(hyp)
    h_bound = set(data_bound_vars)
    if h_cur[:1] in (("∀",), ("forall",), ("Π",)):
        fb, rest = _drop_forall(h_cur)
        for names, _bt in fb:
            h_bound.update(names)
        h_cur = _normalize_prop_expr(rest)

    c_cur = _peel_exists(conj)
    c_bound: set[str] = set()
    if c_cur[:1] in (("∀",), ("forall",), ("Π",)):
        fb, rest = _drop_forall(c_cur)
        for names, _bt in fb:
            c_bound.update(names)
        c_cur = _normalize_prop_expr(rest)

    req_preds: set[str] = set()
    req_rel_groups: list[frozenset[str]] = []
    req_arith: set[str] = set()
    for tok in h_cur:
        if tok in _REL_GROUPS:
            req_rel_groups.append(_REL_GROUPS[tok])
        elif tok in _ARITH_OPS:
            req_arith.add(tok)
        elif tok in _NONVACUITY_GENERIC or tok in h_bound:
            continue
        else:
            req_preds.add(tok)

    if not req_preds and not req_rel_groups:
        return False

    c_toks = {t for t in c_cur if t not in c_bound}
    if not req_preds.issubset(c_toks):
        return False
    for rgrp in req_rel_groups:
        if not (rgrp & c_toks):
            return False
    if req_arith and not (req_arith & c_toks):
        return False
    return True


def check_axiom_profile(
    report: dict[str, tuple[str, ...]],
    theorems: list[dict],
    profile: str,
    data_types: set[str] | None = None,
) -> dict:
    """Gate M1: axiom profile containment + exact declared/printed set + NonVacuity companions."""
    if profile not in PROFILES:
        raise GateError("FAIL_UNKNOWN_PROFILE", profile)
    allowed = PROFILES[profile]
    declared = {t["name"] for t in theorems}
    if not declared:
        raise GateError("FAIL_NO_THEOREMS", "empty theorem set")
    missing = sorted(declared - set(report))
    if missing:
        raise GateError("FAIL_MISSING_AXIOM_REPORT", missing[0])
    extra = sorted(set(report) - declared)
    if extra:
        raise GateError("FAIL_UNDECLARED_AXIOM_REPORT", extra[0])
    union = _validate_axioms(report, allowed)
    by_name = {t["name"]: t for t in theorems}
    hyp_bundles = 0
    for thm in theorems:
        short = thm["name"].rsplit(".", 1)[-1]
        if short.startswith("nonvacuity_"):
            if _has_prop_hypothesis(thm, data_types):
                raise GateError("FAIL_NONVACUITY_MISSING", thm["name"] + " has uninstantiated Prop hypothesis")
            parent_name = thm["name"][: len(thm["name"]) - len(short)] + short[len("nonvacuity_") :]
            standalone_allow_impl = False
            if parent_name in by_name:
                p_hyps, _p_bound = _extract_prop_hypotheses(by_name[parent_name], data_types)
                standalone_allow_impl = any(h[:1] in (("∀",), ("forall",), ("Π",)) for h in p_hyps)
            for conj in _split_conjuncts(_peel_exists(thm["conclusion"])):
                _validate_nonvacuity_conjunct(conj, allow_forall_impl=standalone_allow_impl, name=thm["name"])
            continue
        prop_hyps, data_bound_vars = _extract_prop_hypotheses(thm, data_types)
        if not prop_hyps:
            continue
        hyp_bundles += 1
        companion = thm["name"][: len(thm["name"]) - len(short)] + "nonvacuity_" + short
        if companion not in report or companion not in by_name:
            raise GateError("FAIL_NONVACUITY_MISSING", thm["name"])
        comp_conjs = _split_conjuncts(_peel_exists(by_name[companion]["conclusion"]))
        allow_forall_impl = any(h[:1] in (("∀",), ("forall",), ("Π",)) for h in prop_hyps)
        for conj in comp_conjs:
            _validate_nonvacuity_conjunct(conj, allow_forall_impl=allow_forall_impl, name=companion)
        for hyp in prop_hyps:
            if not any(_conj_instantiates_hyp(conj, hyp, data_bound_vars) for conj in comp_conjs):
                raise GateError("FAIL_NONVACUITY_WITNESS", companion + " does not witness " + thm["name"])
    return {
        "gate": "M1",
        "status": "PASS",
        "profile": profile,
        "theorems": len(declared),
        "hypothesis_bundles_with_nonvacuity": hyp_bundles,
        "axiom_union": sorted(union),
    }


def run_lean(path: str, lean_bin: str, timeout_s: int) -> str:
    """Live Lean elaboration of one standalone file; rc != 0 or any error fails closed."""
    env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/nonexistent"), "LC_ALL": "C.UTF-8"}
    try:
        proc = subprocess.run(
            [lean_bin, os.path.basename(path)],
            cwd=os.path.dirname(os.path.abspath(path)),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GateError("FAIL_LEAN_RUN", type(exc).__name__) from exc
    if proc.returncode != 0:
        raise GateError("FAIL_LEAN_ERROR", "rc=" + str(proc.returncode) + " " + (proc.stdout + proc.stderr)[:300])
    return proc.stdout + proc.stderr


def _run_lean_stdin(source: str, cwd: str, lean_bin: str, timeout_s: int) -> str:
    env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/nonexistent"), "LC_ALL": "C.UTF-8"}
    try:
        proc = subprocess.run(
            [lean_bin, "--stdin"],
            cwd=cwd,
            input=source,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GateError("FAIL_LEAN_RUN", type(exc).__name__) from exc
    if proc.returncode != 0:
        raise GateError("FAIL_LEAN_ERROR", "rc=" + str(proc.returncode) + " " + (proc.stdout + proc.stderr)[:300])
    return proc.stdout + proc.stderr


def _strip_own_axiom_prints(source: str) -> str:
    """Blank only each `#print axioms <ident>` directive (token/span-aware), preserving other code on the line."""
    toks = _tokenize_lean_spans(source)
    spans: list[tuple[int, int]] = []
    for idx, (kind, val, _line, start, _end) in enumerate(toks):
        if kind == "SYM" and val == "#print" and idx + 1 < len(toks) and toks[idx + 1][1] == "axioms":
            span_end = toks[idx + 1][4]
            if idx + 2 < len(toks) and toks[idx + 2][0] == "IDENT":
                span_end = toks[idx + 2][4]
            spans.append((start, span_end))
    if not spans:
        return source
    chars = list(source)
    for start, span_end in spans:
        for pos in range(start, span_end):
            if chars[pos] != "\n":
                chars[pos] = " "
    return "".join(chars)


def _run_axiom_harness(
    source: str, path: str, names: list[str], lean_bin: str, timeout_s: int
) -> dict[str, tuple[str, ...]]:
    """Run a gate-generated `#print axioms <name>` harness; never trust the file's own output.

    The audited source's own `#print axioms` lines are stripped, output-
    forging tokens (`#eval`, arbitrary `#print`, `IO.println`, ...) are
    forbidden in audited source, and a unique random nonce sentinel is
    emitted immediately before the harness `#print axioms` commands: only
    lines after the sentinel are parsed, so any spoofed axiom line printed
    earlier (which cannot know the nonce) is ignored. A missing sentinel
    fails closed. Any forged/duplicate line after the sentinel fails closed
    in `parse_axiom_report`, and any declared name without a printed axiom
    line fails closed downstream.
    """
    harness_src = _strip_own_axiom_prints(source)
    sentinel = "ALETHEIA_AXIOM_SENTINEL_" + secrets.token_hex(16)
    extra_cmds = (
        '#eval IO.println "' + sentinel + '"\n'
        + "\n".join("#print axioms " + name for name in names)
        + "\n"
    )
    output = _run_lean_stdin(
        harness_src + "\n" + extra_cmds,
        os.path.dirname(os.path.abspath(path)),
        lean_bin,
        timeout_s,
    )
    lines = output.split("\n")
    for pos, line in enumerate(lines):
        if line.strip() == sentinel:
            return parse_axiom_report("\n".join(lines[pos + 1 :]))
    raise GateError("FAIL_AXIOM_REPORT_PARSE", "missing harness sentinel")


def _audit_defs_live(
    source: str, path: str, audit_defs: list[str], allowed: frozenset[str], lean_bin: str, timeout_s: int
) -> set[str]:
    if not audit_defs:
        return set()
    def_report = _run_axiom_harness(source, path, list(audit_defs), lean_bin, timeout_s)
    def_only = {k: v for k, v in def_report.items() if k in set(audit_defs)}
    missing_defs = sorted(set(audit_defs) - set(def_only))
    if missing_defs:
        raise GateError("FAIL_MISSING_AXIOM_REPORT", missing_defs[0])
    return _validate_axioms(def_only, allowed)


def gate_m1_live(path: str, profile: str, lean_bin: str, timeout_s: int = 600) -> dict:
    """Gate M1 end-to-end on one `.lean` file (live `#print axioms` for theorems + defs/instances)."""
    source = read_text_strict(path)
    info = _extract_declarations(source)
    if info["examples"] or info["unnamed_instances"] > 0:
        raise GateError("FAIL_UNAUDITABLE_DECL", "example or unnamed instance cannot be axiom-audited")
    theorems = info["theorems"]
    # Gate-generated harness: append our own `#print axioms <thm>` for every
    # declared theorem instead of trusting the audited file to print (or
    # forge) its own axiom lines. `check_axiom_profile` then requires the
    # printed set to equal the declared set exactly (fail closed otherwise).
    if theorems:
        report = _run_axiom_harness(
            source, path, [t["name"] for t in theorems], lean_bin, timeout_s
        )
        missing = sorted({t["name"] for t in theorems} - set(report))
        if missing:
            raise GateError("FAIL_MISSING_AXIOM_REPORT", missing[0])
    else:
        report = {}
    result = check_axiom_profile(report, theorems, profile, data_types=info["data_types"])
    def_union = _audit_defs_live(source, path, info["audit_defs"], PROFILES[profile], lean_bin, timeout_s)
    result["axiom_union"] = sorted(set(result["axiom_union"]) | def_union)
    result["axioms_by_theorem"] = {k: list(v) for k, v in sorted(report.items())}
    return result


def audit_lean_spec_module(path: str, profile: str, lean_bin: str | None = None, timeout_s: int = 600) -> dict:
    """Audit a Lean root/challenge spec module (forbidden tokens + theorems M2 + optional live axiom check)."""
    if profile not in PROFILES:
        raise GateError("FAIL_UNKNOWN_PROFILE", profile)
    source = read_text_strict(path)
    info = _extract_declarations(source)
    if info["examples"] or info["unnamed_instances"] > 0:
        raise GateError("FAIL_UNAUDITABLE_DECL", "example or unnamed instance cannot be axiom-audited")
    for entry in info["theorems"]:
        _check_entry_m2(entry, info["data_types"])
    union: set[str] = set()
    if lean_bin is not None:
        if info["theorems"]:
            # Gate-generated harness only; the file's own printed axiom lines
            # are never trusted (they could be forged via `#eval` output).
            rep = _run_axiom_harness(
                source, path, [t["name"] for t in info["theorems"]], lean_bin, timeout_s
            )
            m1_res = check_axiom_profile(rep, info["theorems"], profile, data_types=info["data_types"])
            union.update(m1_res["axiom_union"])
        else:
            run_lean(path, lean_bin, timeout_s)  # elaboration check only; output untrusted/ignored
        union.update(_audit_defs_live(source, path, info["audit_defs"], PROFILES[profile], lean_bin, timeout_s))
    if lean_bin is None:
        return {
            "status": "STATIC_PASS",
            "m2_scope": "static_token_screener",
            "axiom_verification_mode": "static_only",
            "live_lean_verified": False,
            "defs_audited": 0,
            "defs_declared": len(info["audit_defs"]),
            "axiom_union": [],
        }
    return {
        "status": "PASS",
        "m2_scope": "static_token_screener",
        "axiom_verification_mode": "live_lean",
        "live_lean_verified": True,
        "defs_audited": len(info["audit_defs"]),
        "defs_declared": len(info["audit_defs"]),
        "axiom_union": sorted(union),
    }


# ----------------------------------------------------------------------------- strict IO + M3

def read_text_strict(path: str) -> str:
    """O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC read of a regular LF-only UTF-8 file."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise GateError("FAIL_IO", type(exc).__name__ + " " + os.path.basename(path)) from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise GateError("FAIL_IO", "not a regular file")
        if st.st_size > MAX_MANIFEST_BYTES * 8:
            raise GateError("FAIL_IO", "file too large")
        chunks = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
    except OSError as exc:
        raise GateError("FAIL_IO", type(exc).__name__ + " " + os.path.basename(path)) from exc
    finally:
        os.close(fd)
    data = b"".join(chunks)
    if b"\r" in data:
        raise GateError("FAIL_CRLF", os.path.basename(path))
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GateError("FAIL_UTF8", os.path.basename(path)) from exc


def _no_dup_pairs(pairs: list[tuple[str, object]]) -> dict:
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise GateError("FAIL_JSON_STRICT", "duplicate key " + key)
        out[key] = value
    return out


def _reject_constant(name: str) -> None:
    raise GateError("FAIL_JSON_STRICT", "non-finite constant " + name)


def loads_strict(text: str) -> object:
    if type(text) is not str:
        raise GateError("FAIL_JSON_STRICT", "manifest text must be str")
    try:
        n_bytes = len(text.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise GateError("FAIL_JSON_STRICT", type(exc).__name__) from exc
    if n_bytes > MAX_MANIFEST_BYTES:
        raise GateError("FAIL_MANIFEST_TOO_LARGE", str(n_bytes) + " > " + str(MAX_MANIFEST_BYTES))
    try:
        return json.loads(text, object_pairs_hook=_no_dup_pairs, parse_constant=_reject_constant)
    except RecursionError as exc:
        raise GateError("FAIL_JSON_STRICT", "RecursionError") from exc
    except ValueError as exc:
        raise GateError("FAIL_JSON_STRICT", type(exc).__name__) from exc


def _resolve_lean_module(lean_dir: str, mod_name: str) -> str:
    parts = mod_name.split(".")
    if not mod_name or any(not p or p in (".", "..") or "/" in p or "\\" in p for p in parts):
        raise GateError("FAIL_MANIFEST_SHAPE", "invalid module name " + mod_name)
    root = os.path.realpath(lean_dir)
    target = os.path.realpath(os.path.join(root, *parts) + ".lean")
    if os.path.commonpath([root, target]) != root or not os.path.isfile(target):
        raise GateError("FAIL_MISSING_MODULE", mod_name)
    return target


def check_comparator_manifest(
    text: str,
    require_nanoda: bool,
    profile: str,
    *,
    declared_theorems: set[str] | None = None,
    lean_dir: str | None = None,
) -> dict:
    """Gate M3: comparator.json hard-error policy + conditional semantic validation.

    Unconditional: hard-error policy, permitted-axiom/profile containment, and
    theorem-name shape. Conditional (only when the caller opts in): module
    existence/disjointness and the challenge-import closure run only when
    `lean_dir` is supplied; theorem coverage only when `declared_theorems` is
    supplied; the `enable_nanoda` requirement only when `require_nanoda=True`.
    The result's `semantic_checks` reports which conditional checks ran.
    """
    if profile not in PROFILES:
        raise GateError("FAIL_UNKNOWN_PROFILE", profile)
    if type(text) is not str:
        raise GateError("FAIL_MANIFEST_SHAPE", "manifest text must be str")
    if len(text.encode("utf-8", "surrogatepass")) > MAX_MANIFEST_BYTES:
        raise GateError("FAIL_MANIFEST_TOO_LARGE", "manifest exceeds " + str(MAX_MANIFEST_BYTES) + " bytes")
    doc = loads_strict(text)
    if type(doc) is not dict:
        raise GateError("FAIL_MANIFEST_SHAPE", "top level must be an object")
    if "enable_nanoda" not in doc:
        if require_nanoda:
            raise GateError("FAIL_NANODA_MISSING", "enable_nanoda absent")
    elif type(doc["enable_nanoda"]) is not bool:
        raise GateError("FAIL_NANODA_TYPE", repr(doc["enable_nanoda"]))
    elif require_nanoda and doc["enable_nanoda"] is not True:
        raise GateError("FAIL_NANODA_DISABLED", "enable_nanoda is false")
    if doc.get("unpermitted_axiom_hard_error", None) is not True:
        raise GateError("FAIL_HARD_ERROR_POLICY", repr(doc.get("unpermitted_axiom_hard_error", None)))
    permitted = doc.get("permitted_axioms", None)
    if type(permitted) is not list or not permitted or not all(type(a) is str for a in permitted):
        raise GateError("FAIL_MANIFEST_SHAPE", "permitted_axioms must be a non-empty list of str")
    if len(set(permitted)) != len(permitted):
        raise GateError("FAIL_MANIFEST_SHAPE", "duplicate permitted axiom")
    bad = sorted(set(permitted) & FORBIDDEN_AXIOMS)
    if bad:
        raise GateError("FAIL_FORBIDDEN_PERMITTED_AXIOM", bad[0])
    if not set(permitted) <= PROFILES[profile]:
        raise GateError("FAIL_PERMITTED_OUTSIDE_PROFILE", ",".join(sorted(set(permitted) - PROFILES[profile])))
    names = doc.get("theorem_names", None)
    if type(names) is not list or not names or not all(type(t) is str and t for t in names):
        raise GateError("FAIL_MANIFEST_SHAPE", "theorem_names must be a non-empty list of str")
    if len(set(names)) != len(names):
        raise GateError("FAIL_MANIFEST_SHAPE", "duplicate theorem_names entry")

    if lean_dir is not None:
        chl = doc.get("challenge_module", None)
        sol = doc.get("solution_module", None)
        if type(chl) is not str or not chl or type(sol) is not str or not sol:
            raise GateError("FAIL_MANIFEST_SHAPE", "challenge_module and solution_module required")
        if chl == sol:
            raise GateError("FAIL_MANIFEST_SHAPE", "challenge_module equals solution_module")
        chl_path = _resolve_lean_module(lean_dir, chl)
        sol_path = _resolve_lean_module(lean_dir, sol)
        queue = [(sol, sol_path)]
        visited = {sol}
        sol_root = sol.split(".", 1)[0]
        lean_root = os.path.realpath(lean_dir)
        sub_dir = os.path.join(lean_root, sol_root)
        if os.path.isdir(sub_dir):
            for dirpath, _dirnames, filenames in os.walk(sub_dir, followlinks=False):
                for fn in sorted(filenames):
                    if fn.endswith(".lean"):
                        fpath = os.path.realpath(os.path.join(dirpath, fn))
                        if fpath == chl_path:
                            continue
                        rel = os.path.relpath(fpath, lean_root)
                        mod = rel[:-5].replace(os.sep, ".")
                        if mod != chl and not mod.startswith(chl + ".") and mod not in visited:
                            visited.add(mod)
                            queue.append((mod, fpath))
        while queue:
            _cur_mod, cur_path = queue.pop(0)
            cur_toks = tokenize_lean(read_text_strict(cur_path))
            for idx, (k, v) in enumerate(cur_toks):
                if k == "IDENT" and v == "import" and idx + 1 < len(cur_toks):
                    imp = cur_toks[idx + 1][1]
                    if imp == chl or imp.startswith(chl + "."):
                        raise GateError("FAIL_CHALLENGE_IMPORTED", imp)
                    if imp not in visited:
                        # Follow ALL transitive local imports present under
                        # `lean_dir`, whatever their root component: a
                        # cross-root local module can itself import the
                        # challenge module. Imports with no file under
                        # `lean_dir` are external (e.g. Init) unless rooted
                        # at the solution/challenge root, which must resolve.
                        try:
                            imp_path = _resolve_lean_module(lean_dir, imp)
                        except GateError as exc:
                            local_roots = {sol.split(".", 1)[0], chl.split(".", 1)[0]}
                            if exc.code == "FAIL_MISSING_MODULE" and imp.split(".", 1)[0] not in local_roots:
                                visited.add(imp)
                                continue
                            raise
                        visited.add(imp)
                        queue.append((imp, imp_path))

    if declared_theorems is not None:
        unknown = sorted(set(names) - declared_theorems)
        if unknown:
            raise GateError("FAIL_UNDECLARED_THEOREM", unknown[0])
        missing_cov = sorted(declared_theorems - set(names))
        if missing_cov:
            raise GateError("FAIL_MANIFEST_COVERAGE", missing_cov[0])

    return {
        "gate": "M3",
        "status": "PASS",
        "enable_nanoda": doc.get("enable_nanoda", None),
        "permitted_axioms": sorted(permitted),
        "theorem_names": len(names),
        "nanoda_executed": False,
        "semantic_checks": {
            "lean_modules_checked": lean_dir is not None,
            "theorem_coverage_checked": declared_theorems is not None,
            "nanoda_required": bool(require_nanoda),
        },
    }
