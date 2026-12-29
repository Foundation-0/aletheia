"""
Lean 4 statement pinning (`aletheia claims-lock`): generate, verify, planted-fault controls, kernel replay.

Pure Python 3 standard library. Zero floats. Zero bare `assert`s.

What a lock pins, per declaration, with comments dropped and whitespace runs collapsed:
  - theorem / lemma: attributes, modifiers, name, binders and statement. The proof is free to change.
    Where the statement cannot be cut from the proof with certainty (`match` arms, `|x|`, `by` before
    the `:=`), the whole declaration is pinned instead: over-pinning is the safe direction.
  - def / abbrev / instance: the signature and, under a second hash, the body.
  - structure / class / inductive / axiom / opaque: the whole declaration.
  - every other command that can change meaning (`notation`, `macro`, `attribute`, `import`, custom
    commands, ...): the whole command, as an `ambient` entry.
  - the scope a declaration is read in (`namespace`, `variable`, `open`, `universe`, `set_option`, ...).
Private theorems are not pinned, but invariant I3 reads them. Private definitions are pinned, because public
statements can name them.

This is a reading of the source text, not of Lean's elaborated terms. `--axioms` adds what Lean reports
(`#print axioms`), `--leanchecker` a replay in Lean's kernel, `--secondary-kernel` one in nanoda.
`--satisfiable-hypotheses` adds invariant I3 (`hypothesis_witness.py`): each claim with premises needs a
companion theorem that proves them jointly satisfiable. A lock made with it cannot be verified without it. Its
`lean` mode goes by the compiled modules, not by the text, and adds the claims that only they show, from macros
and the like, to the lock (`compiled_claims`).

What a lock is worth. `root_sha256` has no key: it shows that a lock was damaged, not who wrote it. Whoever can
write the lockfile can drop its I3 field, or put `source` for `lean`, and compute the hash again, and the result
is the very file that `generate` writes without I3. So a `verify` that is not told what to expect cannot tell.
What it did enforce is in `i3_policy` of its report. The policy has to come from outside the tree: run
`verify --satisfiable-hypotheses lean` in CI, in a workflow that the authors of the tree cannot change. That
refuses a lock without the field (I3_LOCK_MODE_MISSING) or with a weaker mode (I3_POLICY_DOWNGRADE), and checks
the tree in the stronger mode in any case. `generate --force` does not lower the mode of an existing lock either.

Prior art: the ideas of a statement lock (`check.py lock`), of controls that plant faults and fail unless
each is refused (`planted.py`, `controls.py`) and of replaying in a kernel other than Lean's (`kernels.py`)
come from `tools/lean` of https://github.com/anthropics/crypto-notes (MIT or CC0-1.0), read at commit
a9d52cd52f439085d5bcb306a8c318cd258878e9. No code was copied. That lock hashes elaborated terms with the
definitions under them, which is stronger than the source-level hash used here.
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, NamedTuple, Sequence

from .audit_check import LEAN4_INTERP_KEYWORDS, audit_lean4_source
from .lean_r13b import (
    is_lean4_id_first,
    is_lean4_id_rest,
    match_lean4_char_literal_end,
    scan_lean4_numeric_literal_end,
)
from .strict_io import AletheiaError, canonical_sha256_text, load_strict_json_file, require_ok, write_lf_text

SCHEMA = "aletheia.claims_lock.v1"
NORMALIZATION = "lean4-tokens-ws1.v1"
STANDARD_AXIOMS: tuple[str, ...] = ("Classical.choice", "Quot.sound", "propext")

_THEOREMS = frozenset({"theorem", "lemma"})
_SPLIT_KINDS = frozenset({"def", "abbrev", "instance"})
_DECLS = _THEOREMS | _SPLIT_KINDS | {
    "structure", "class", "inductive", "coinductive", "axiom", "opaque", "example",
}
_MODIFIERS = frozenset({
    "private", "protected", "noncomputable", "partial", "unsafe", "nonrec", "public", "meta", "local", "scoped",
})
_CONTEXT = frozenset({"variable", "universe", "open", "set_option", "include", "omit"})
_SCOPES = frozenset({"namespace", "section", "mutual", "end"})
_COMMANDS = _CONTEXT | _SCOPES | {
    "import", "module", "prelude", "export", "attribute", "notation", "infix", "infixl", "infixr", "prefix",
    "postfix", "macro", "macro_rules", "syntax", "elab", "elab_rules", "declare_syntax_cat", "initialize",
    "builtin_initialize", "run_cmd", "run_elab", "run_meta", "simproc", "add_decl_doc",
}
# Words that continue a declaration when they stand at the start of a line. Any other word there is
# read as a custom command and pinned.
_CONTINUATIONS = frozenset({
    "by", "where", "termination_by", "decreasing_by", "deriving", "with", "then", "else", "do", "in", "from",
})
_OPENERS = {"(": ")", "[": "]", "{": "}", "⟨": "⟩", "⦃": "⦄", "⟦": "⟧"}
_CLOSERS = frozenset(_OPENERS.values())
_SKIP_DIRS = frozenset({".lake", ".git"})

# Findings of the static Lean audit that do not by themselves break a claim: the commands concerned are
# pinned word for word, so they are reported and not refused. Every other finding is fatal.
_ADVISORY = frozenset({
    "LEAN4_META_SYNTAX_ESCAPE", "LEAN4_EVAL_SPOOF", "LEAN4_PARTIAL", "LEAN4_OPAQUE", "LEAN4_DBG_FFI_ESCAPE",
    "LEAN4_BV_DECIDE_IMPORT",  # `import Std` or `import Lean`; a call of `bv_decide` stays fatal
})
_SORRY = frozenset({"LEAN4_SORRY", "LEAN4_ADMIT", "LEAN4_SORRY_AX", "LEAN4_MK_SORRY"})
# Native evaluation: the proof rests on an axiom outside the three standard ones (`Lean.ofReduceBool`
# up to Lean 4.2x; `<decl>._native.native_decide.ax_*` under 4.36), so `--axioms` reports
# NONSTANDARD_AXIOM for the same proof and the source scan says the same.
_NATIVE = frozenset({
    "LEAN4_NATIVE_DECIDE", "LEAN4_DECIDE_NATIVE", "LEAN4_OF_REDUCE_BOOL", "LEAN4_OF_REDUCE_NAT", "LEAN4_TRUST_COMPILER",
})


class Token(NamedTuple):
    kind: str  # id | num | str | sym
    text: str
    start: int
    end: int
    line: int
    column: int
    first: bool  # first token on its line
    spaced: bool  # whitespace or a comment before it
    depth: int  # brackets open before it; a closing bracket has the depth of its opening one


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------

def _refuse(where: str, source: str, pos: int, message: str) -> AletheiaError:
    return AletheiaError("LEAN_UNPARSEABLE", f"{where}:{source.count(chr(10), 0, pos) + 1}: {message}")


def _comment_end(source: str, i: int, where: str) -> int:
    depth, j = 0, i
    while j < len(source):
        if source.startswith("/-", j):
            depth, j = depth + 1, j + 2
        elif source.startswith("-/", j):
            depth, j = depth - 1, j + 2
            if depth == 0:
                return j
        else:
            j += 1
    raise _refuse(where, source, i, "unterminated comment")


def _string_end(source: str, i: int, where: str, interpolated: bool) -> int:
    """End of the string whose opening quote is at `i`; an interpolated one may hold code in braces."""
    j = i + 1
    while j < len(source):
        if source[j] == "\\":
            j += 2
        elif source[j] == '"':
            return j + 1
        elif interpolated and source[j] == "{":
            j = _braces_end(source, j, where)
        else:
            j += 1
    raise _refuse(where, source, i, "unterminated string")


def _braces_end(source: str, i: int, where: str) -> int:
    depth, j = 0, i
    while j < len(source):
        if source.startswith("/-", j):
            j = _comment_end(source, j, where)
        elif source[j] == '"':
            j = _string_end(source, j, where, source[j - 1] == "!")
        elif source[j] == "'" and match_lean4_char_literal_end(source, j, len(source)) is not None:
            j = match_lean4_char_literal_end(source, j, len(source)) or j + 1
        else:
            depth += {"{": 1, "}": -1}.get(source[j], 0)
            j += 1
            if depth == 0:
                return j
    raise _refuse(where, source, i, "unterminated interpolation")


def _identifier_end(source: str, i: int, where: str) -> int:
    n, j = len(source), i
    while True:
        if source[j] == "«":
            close = source.find("»", j)
            if close == -1:
                raise _refuse(where, source, j, "unterminated «identifier»")
            j = close + 1
        else:
            while j < n and is_lean4_id_rest(source[j]):
                j += 1
        if j + 1 < n and source[j] == "." and (source[j + 1] == "«" or is_lean4_id_first(source[j + 1])):
            j += 1
        else:
            return j


def tokenize(source: str, where: str = "<lean>") -> list[Token]:
    """Tokens of Lean 4 source without comments. Refuses unbalanced brackets and unterminated lexemes."""
    out: list[Token] = []
    closing: list[str] = []
    i, n, line, line_start, last_line, spaced = 0, len(source), 1, 0, 0, False
    while i < n:
        ch = source[i]
        if ch.isspace():
            if ch == "\n":
                line, line_start = line + 1, i + 1
            i, spaced = i + 1, True
            continue
        if source.startswith("--", i) or source.startswith("/-", i):
            newline = source.find("\n", i)
            end = _comment_end(source, i, where) if ch == "/" else (n if newline < 0 else newline)
            if "\n" in source[i:end]:
                line, line_start = line + source.count("\n", i, end), source.rfind("\n", i, end) + 1
            i, spaced = end, True
            continue
        raw = re.compile(r'r(#*)"').match(source, i)
        depth = len(closing)
        if raw:
            close = source.find('"' + raw.group(1), raw.end())
            if close == -1:
                raise _refuse(where, source, i, "unterminated raw string")
            kind, end = "str", close + 1 + len(raw.group(1))
        elif ch == "«" or is_lean4_id_first(ch):
            kind, end = "id", _identifier_end(source, i, where)
        elif "0" <= ch <= "9":
            kind, end = "num", scan_lean4_numeric_literal_end(source, i, n)
        elif ch == '"':
            before = out[-1].text if out else ""
            interpolated = (before.endswith("!") and not spaced) or before in LEAN4_INTERP_KEYWORDS
            kind, end = "str", _string_end(source, i, where, interpolated)
        elif ch == "'" and match_lean4_char_literal_end(source, i, n) is not None:
            kind, end = "str", match_lean4_char_literal_end(source, i, n) or n
        else:
            kind, end = "sym", i + (2 if source[i:i + 2] in (":=", "=>") else 1)
            if ch in _OPENERS:
                closing.append(_OPENERS[ch])
            elif ch in _CLOSERS:
                if not closing or closing.pop() != ch:
                    raise _refuse(where, source, i, f"unbalanced {ch!r}")
                depth = len(closing)
        out.append(Token(kind, source[i:end], i, end, line, i - line_start, line != last_line, spaced, depth))
        inner = source.count("\n", i, end)
        if inner:
            line, line_start = line + inner, source.rfind("\n", i, end) + 1
        i, last_line, spaced = end, line, False
    if closing:
        raise _refuse(where, source, n, f"missing {closing[-1]!r}")
    return out


def normalize(tokens: Sequence[Token]) -> str:
    """The tokens' text with every run of whitespace and comments as one space."""
    return "".join((" " if t.spaced and k else "") + t.text for k, t in enumerate(tokens))


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _after_dot(tokens: Sequence[Token], i: int) -> bool:
    return i > 0 and tokens[i - 1].text == "." and not tokens[i].spaced


def _command_head(tokens: Sequence[Token], i: int) -> int | None:
    """Index of the keyword of the command that starts at `i`, behind its attributes, modifiers and
    `open ... in` prefixes, or None if no command starts there."""
    start = tokens[i]
    if start.depth or _after_dot(tokens, i):
        return None
    j = i
    while j < len(tokens):
        if tokens[j].text == "@" and j + 1 < len(tokens) and tokens[j + 1].text == "[":
            j += 2
            while j < len(tokens) and tokens[j].depth > start.depth:
                j += 1
            j += 1
        elif tokens[j].text in _MODIFIERS:
            j += 1
        else:
            break
    if j >= len(tokens):
        return None
    word, before = tokens[j].text, tokens[i - 1].text if i else ""
    if word in _DECLS:
        return None if j == i and before in ("deriving", "class") else j
    if word in _CONTEXT:
        k = j + 1
        while k < len(tokens) and not (tokens[k].first and tokens[k].text != "in"):
            if tokens[k].text == "in" and tokens[k].depth == start.depth:
                return _command_head(tokens, k + 1) if k + 1 < len(tokens) else None
            k += 1
    if not start.first:
        return None
    if word in _COMMANDS:
        return j
    if word == "#" and j + 1 < len(tokens) and tokens[j + 1].kind == "id" and not tokens[j + 1].spaced:
        return j
    if word == "deriving" and j + 1 < len(tokens) and tokens[j + 1].text == "instance":
        return j
    if start.column == 0 and tokens[j].kind == "id" and word not in _CONTINUATIONS:
        return j
    return None


class Command(NamedTuple):
    tokens: list[Token]
    head: int  # index of the keyword in `tokens`

    @property
    def word(self) -> str:
        return self.tokens[self.head].text


def split_commands(tokens: Sequence[Token], where: str = "<lean>") -> list[Command]:
    commands: list[Command] = []
    start, head, i = 0, 0, 0
    while i < len(tokens):
        if tokens[i].column == 0 and tokens[i].depth and tokens[i].text in _DECLS:
            raise AletheiaError("LEAN_UNPARSEABLE", f"{where}:{tokens[i].line}: declaration inside open brackets")
        found = _command_head(tokens, i)
        if found is None:
            i += 1
            continue
        if i > start:
            commands.append(Command(list(tokens[start:i]), head))
        start, head, i = i, found - i, found + 1
    if start < len(tokens):
        commands.append(Command(list(tokens[start:]), head))
    return commands


def _statement_end(tokens: Sequence[Token], i: int) -> int:
    """Index at which the signature that runs from `i` ends; len(tokens) if that is uncertain."""
    pending = 0
    for k in range(i, len(tokens)):
        t = tokens[k]
        if t.depth or t.text in _OPENERS:
            continue
        if t.kind == "id" and t.text.startswith(("let", "have")):
            pending += 1
        elif t.text == ":=":
            if not pending:
                return k
            pending -= 1
        elif t.text == "where":
            return k
        elif t.text in ("match", "by", "do"):
            return len(tokens)
        elif t.text == "|":
            return k if t.first and not pending else len(tokens)
    return len(tokens)


class Declaration(NamedTuple):
    entry: dict[str, Any]
    command: Command
    cut: int  # index in `command.tokens` at which the statement ends


def _name_index(command: Command) -> int | None:
    k = command.head + 1
    toks = command.tokens
    if command.word == "class" and k < len(toks) and toks[k].text in ("abbrev", "inductive"):
        k += 1
    if command.word == "instance" and k < len(toks) and toks[k].text == "(":  # (priority := ...)
        priority = k + 1 < len(toks) and toks[k + 1].text == "priority"
        while priority and toks[k].text != ")":
            k += 1
        k += int(priority)
    return k if k < len(toks) and toks[k].kind == "id" else None


def _entry(name: str, kind: str, where: str, command: Command, cut: int, visibility: str, context: list[str]) -> dict[str, Any]:
    statement, body = normalize(command.tokens[:cut]), normalize(command.tokens[cut:])
    return {
        "name": name,
        "kind": kind,
        "file": where,
        "line": command.tokens[command.head].line,
        "visibility": visibility,
        "statement": statement,
        "statement_sha256": canonical_sha256_text(statement),
        "definition_sha256": canonical_sha256_text(body) if kind in _SPLIT_KINDS else None,
        "context_sha256": canonical_sha256_text("\n".join(context)),
    }


def extract_declarations(
    source: str, where: str = "<lean>", private_theorems: list[Declaration] | None = None,
) -> tuple[list[Declaration], dict[str, list[str]]]:
    """The pinned entries of one file in order, and the scopes they are read in by hash. Private theorems are
    not pinned; they are added to `private_theorems`."""
    out: list[Declaration] = []
    contexts: dict[str, list[str]] = {}
    scopes: list[tuple[str, list[str]]] = [("", [])]  # (namespace component or "", context lines)
    for command in split_commands(tokenize(source, where), where):
        toks, word = command.tokens, command.word
        at = f"{where}:{toks[command.head].line}"
        argument = toks[command.head + 1] if command.head + 1 < len(toks) else None
        label = argument.text if argument and argument.kind == "id" and not argument.first else ""
        if word in ("namespace", "section", "mutual"):
            # A section's name means nothing; its modifiers (`noncomputable section`) do.
            text = normalize(toks if word == "namespace" else toks[:command.head + 1])
            for part in _components(label) or [""]:
                scopes.append((part if word == "namespace" else "", [text] if text != word else []))
                text = word
            continue
        if word == "end":
            for _ in _components(label) or [""]:
                require_ok(len(scopes) > 1, "LEAN_UNPARSEABLE", f"{at}: `end` closes nothing")
                scopes.pop()
            continue
        context = [line for _, lines in scopes for line in lines]
        if word in _CONTEXT:
            scopes[-1][1].append(normalize(toks))
            continue
        modifiers = {t.text for t in toks[:command.head] if not t.depth}
        visibility = "private" if "private" in modifiers else "public"
        if word == "example":
            continue
        if word == "#" and argument and argument.text in ("print", "check"):
            continue
        if word in _DECLS:
            at_name = _name_index(command)
            cut = _statement_end(toks, command.head + 1) if word in _THEOREMS | _SPLIT_KINDS else len(toks)
            if at_name is None:
                require_ok(word == "instance", "LEAN_UNPARSEABLE", f"{at}: `{word}` without a name")
                name = "instance@" + canonical_sha256_text(normalize(toks[:cut]))[:12]
            else:
                name = toks[at_name].text
            space = [part for part, _ in scopes if part]
            name = name[len("_root_."):] if name.startswith("_root_.") else ".".join(space + [name])
            entry = _entry(name, word, where, command, cut, visibility, context)
        else:
            cut, text = len(toks), normalize(toks)
            entry = _entry(f"{word}@{canonical_sha256_text(text)[:12]}", "ambient", where, command, cut, visibility, context)
        if word in _THEOREMS and visibility == "private":
            if private_theorems is not None:
                private_theorems.append(Declaration(entry, command, cut))
                contexts[entry["context_sha256"]] = context
            continue
        contexts[entry["context_sha256"]] = context
        out.append(Declaration(entry, command, cut))
    return out, contexts


def _components(name: str) -> list[str]:
    return re.findall(r"«[^»]*»|[^.]+", name)


# ---------------------------------------------------------------------------
# All-zero `Unit` stubs
# ---------------------------------------------------------------------------

_UNIT_TYPES = frozenset({"Unit", "PUnit"})
_ZEROS = frozenset({"0", "0.0"})
_TRIVIAL = frozenset({"True", "False", "()", "Unit.unit", "PUnit.unit", ".unit"})
_PROOF_ENDS = ("rfl", "trivial", "le_refl", "le_rfl", "refl", "elim")


def _split_at(tokens: Sequence[Token], depth: int) -> list[list[Token]]:
    """Fields at bracket depth `depth`: separated by commas, or by lines that start in the same column."""
    fields: list[list[Token]] = [[]]
    column = tokens[0].column if tokens else 0
    for t in tokens:
        if t.depth == depth and t.text in (",", ";"):
            fields.append([])
            continue
        if t.first and t.depth == depth and t.column == column and fields[-1]:
            fields.append([])
        fields[-1].append(t)
    return [f for f in fields if f]


def _field_class(field: Sequence[Token], depth: int) -> str:
    cut = next((k for k, t in enumerate(field) if t.text == ":=" and t.depth == depth), -1)
    value = list(field[cut + 1:])
    while value and value[0].text in ("fun", "λ"):
        arrow = next((k for k, t in enumerate(value) if t.text == "=>" and t.depth == value[0].depth), len(value))
        value = value[arrow + 1:]
    text = normalize(value)
    if text in _UNIT_TYPES:
        return "unit"
    if text in _ZEROS:
        return "zero"
    if text in _TRIVIAL or text.startswith("by ") or text.split(" ")[0].endswith(_PROOF_ENDS):
        return "trivial"
    return "data"


def is_unit_stub(declaration: Declaration) -> bool:
    """
    True for a definition that fills a structure with nothing: a `Unit` carrier, at least one field that
    is constantly 0, and no field that holds other data. A heuristic on the source text. A stub that hides
    `Unit` behind another name is not recognised here, only as drift against the lock.
    """
    if declaration.entry["kind"] not in _SPLIT_KINDS:
        return False
    body = declaration.command.tokens[declaration.cut:]
    begins = [t.text for t in body[:2]]
    if begins[:1] == ["where"]:
        fields, depth = _split_at(body[1:], 0), 0
    elif begins[1:] in (["{"], ["⟨"]):
        close = next(k for k in range(2, len(body)) if body[k].depth == 0)
        fields, depth = _split_at(body[2:close], 1), 1
    else:
        return False
    classes = Counter(_field_class(f, depth) for f in fields)
    return classes["unit"] > 0 and classes["zero"] > 0 and classes["data"] == 0


# ---------------------------------------------------------------------------
# Scanning a directory
# ---------------------------------------------------------------------------

def read_lean_tree(lean_dir: Path) -> dict[str, str]:
    """`{relative path: text}` of every `.lean` file. Refuses symlinks, CRLF, non-UTF-8 and an empty tree."""
    require_ok(lean_dir.is_dir(), "LEAN_DIR_NOT_FOUND", f"not a directory: {lean_dir}")
    files: dict[str, str] = {}
    for folder, dirs, names in os.walk(lean_dir):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        for name in sorted(names + dirs):
            path = Path(folder, name)
            if path.is_symlink() and (name in dirs or name.endswith(".lean")):
                raise AletheiaError("LEAN_SYMLINK", f"symlink in the audited tree: {path}")
            if name in dirs or not name.endswith(".lean"):
                continue
            data = path.read_bytes()
            require_ok(b"\r" not in data, "CRLF_LINE_ENDINGS", f"carriage return in {path}")
            try:
                files[path.relative_to(lean_dir).as_posix()] = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise AletheiaError("INVALID_UTF8", f"{path}: {exc}") from exc
    require_ok(bool(files), "NO_LEAN_FILES", f"no .lean file under {lean_dir}")
    return dict(sorted(files.items()))


def _finding(code: str, where: str, line: int, claim: str, detail: str) -> dict[str, Any]:
    return {"code": code, "file": where, "line": line, "claim": claim, "detail": detail}


def _trust_code(code: str) -> str:
    if code in _SORRY:
        return "SORRY"
    return "NONSTANDARD_AXIOM" if code == "LEAN4_AXIOM" or code in _NATIVE else "TRUST_ESCAPE"


class Scan(NamedTuple):
    declarations: list[Declaration]
    contexts: dict[str, list[str]]
    findings: list[dict[str, Any]]
    advisories: list[dict[str, Any]]
    files: dict[str, str]
    root: Path
    private_theorems: list[Declaration]  # not pinned, but read by invariant I3


def scan_tree(lean_dir: Path) -> Scan:
    scan = Scan([], {}, [], [], read_lean_tree(lean_dir), lean_dir, [])
    for where, source in scan.files.items():
        found, contexts = extract_declarations(source, where, scan.private_theorems)
        scan.declarations.extend(found)
        scan.contexts.update(contexts)
        for d in found:
            if is_unit_stub(d):
                scan.findings.append(_finding("VACUOUS_UNIT_STUB", where, d.entry["line"], d.entry["name"], "a Unit carrier and fields that are constantly 0"))
        for f in audit_lean4_source(source, allow_non_init_imports=True)["findings"]:
            advisory = f["code"] in _ADVISORY
            item = _finding(f["code"] if advisory else _trust_code(f["code"]), where, f["line"], "", f"{f['code']}: {f['excerpt']}")
            (scan.advisories if advisory else scan.findings).append(item)
    counts = Counter(_key(d.entry) for d in scan.declarations if d.entry["kind"] != "ambient")
    for (where, name), count in counts.items():
        if count > 1:
            scan.findings.append(_finding("DUPLICATE_DECLARATION", where, 0, name, f"declared {count} times"))
    return scan


def _key(entry: dict[str, Any]) -> tuple[str, str]:
    return entry["file"], entry["name"]


# ---------------------------------------------------------------------------
# Lake, Lean and the kernels
# ---------------------------------------------------------------------------

def _lake_root(lean_dir: Path) -> Path | None:
    here = lean_dir.resolve()
    return next((p for p in (here, *here.parents) if (p / "lakefile.toml").is_file() or (p / "lakefile.lean").is_file()), None)


def _toolchain(lean_dir: Path) -> str | None:
    root = _lake_root(lean_dir)
    file = root / "lean-toolchain" if root else None
    return file.read_text(encoding="utf-8").strip() if file and file.is_file() else None


def _run(command: Sequence[str], cwd: Path, timeout: int, stdout: Any = subprocess.PIPE) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(command), cwd=cwd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AletheiaError("LEAN_TOOL_FAILED", f"{command[0]}: {exc}") from exc


def _built_project(lean_dir: Path, files: dict[str, str], timeout: int) -> tuple[Path, list[str]]:
    """The Lake root and the modules under `lean_dir`, whose compiled files must match the sources."""
    root = _lake_root(lean_dir)
    if root is None:
        raise AletheiaError("NO_LAKE_PROJECT", f"no lakefile at or above {lean_dir}")
    base = lean_dir.resolve().relative_to(root).parts
    modules = [".".join((*base, *Path(f).with_suffix("").parts)) for f in files]
    built = _run(["lake", "build", "--no-build", *modules], root, timeout)
    require_ok(built.returncode == 0, "STALE_BUILD", f"compiled files are not those of the sources; run `lake build`: {(built.stdout + built.stderr)[-400:]}")
    return root, modules


_AXIOM_LINE_RE = re.compile(r"'([^\n]+?)' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])")


def measure_axioms(lean_dir: Path, scan: Scan, timeout: int) -> dict[str, list[str]]:
    """What `#print axioms` says of each public named declaration, in the compiled project."""
    root, modules = _built_project(lean_dir, scan.files, timeout)
    names = _claim_names(scan)
    text = "".join(f"import {m}\n" for m in modules) + "".join(f"#print axioms _root_.{n}\n" for n in names)
    with tempfile.TemporaryDirectory() as work:
        probe = Path(work, "AletheiaAxioms.lean")
        write_lf_text(probe, text)
        ran = _run(["lake", "env", "lean", str(probe)], root, timeout)
    require_ok(ran.returncode == 0, "AXIOM_PROBE_FAILED", ran.stdout[-400:] + ran.stderr[-400:])
    found = {m.group(1): sorted((m.group(2) or "").replace(",", " ").split()) for m in _AXIOM_LINE_RE.finditer(ran.stdout)}
    require_ok(set(found) == set(names), "AXIOM_PROBE_FAILED", f"asked for {len(names)} names, Lean reported {len(found)}")
    return found


def _claim_names(scan: Scan) -> list[str]:
    entries = (d.entry for d in scan.declarations)
    return sorted({e["name"] for e in entries if e["kind"] != "ambient" and e["visibility"] == "public" and "@" not in e["name"]})


def _replay_targets(lean_dir: Path, root: Path, modules: Sequence[str], files: dict[str, str]) -> list[str]:
    """Modules whose replay covers all others: `leanchecker --fresh` takes one, with all it imports."""
    imports = {}
    sources = dict(zip(modules, files.values()))
    umbrella = lean_dir.resolve().with_suffix(".lean")
    if umbrella.is_file() and lean_dir.resolve() != root:
        sources[".".join(umbrella.relative_to(root).with_suffix("").parts)] = umbrella.read_text(encoding="utf-8")
    for module, source in sources.items():
        imports[module] = {c.tokens[-1].text for c in split_commands(tokenize(source, module)) if c.word == "import"}
    return sorted(set(sources) - set().union(*imports.values()))


def replay_kernels(lean_dir: Path, scan: Scan, timeout: int, secondary: bool) -> dict[str, Any]:
    """Replays the project with `leanchecker --fresh`; with `secondary`, has nanoda check an export of the claims too."""
    root, modules = _built_project(lean_dir, scan.files, timeout)
    path = _run(["lake", "env", "printenv", "PATH"], root, timeout).stdout.strip()
    nanoda = shutil.which("nanoda", path=path) or shutil.which("nanoda_bin", path=path)
    exporter = shutil.which("leanexport", path=path) or shutil.which("lean4export", path=path)
    report: dict[str, Any] = {
        "leanchecker": [],
        "nanoda_available": nanoda is not None,
        "exporter_available": exporter is not None,
        "con_leche_available": shutil.which("con-leche", path=path) is not None,
        "nanoda": "NOT_RUN",
        "failures": [],
    }
    if secondary and (nanoda is None or exporter is None):
        raise AletheiaError("SECONDARY_KERNEL_MISSING", "needs nanoda (or nanoda_bin) and leanexport (or lean4export) on `lake env` PATH")
    targets = _replay_targets(lean_dir, root, modules, scan.files)
    # The runs do not depend on each other. Two at a time, since each may hold a whole library in memory.
    with ThreadPoolExecutor(2) as pool:
        other = pool.submit(_nanoda_refusal, root, modules, _claim_names(scan), nanoda or "", exporter or "", timeout) if secondary else None
        runs = list(pool.map(lambda m: _run(["lake", "env", "leanchecker", "--fresh", m], root, timeout), targets))
        why = other.result() if other else ""
    for module, ran in zip(targets, runs):
        report["leanchecker"].append({"module": module, "returncode": ran.returncode})
        if ran.returncode != 0:
            report["failures"].append(_finding("KERNEL_REPLAY_FAILED", module, 0, "", (ran.stdout + ran.stderr)[-400:].strip()))
    if secondary:
        report["nanoda"] = "REFUSED" if why else "ACCEPTED"
    if why:
        report["failures"].append(_finding("SECONDARY_KERNEL_REFUSED", "", 0, "", why))
    return report


def _nanoda_refusal(root: Path, modules: Sequence[str], names: Sequence[str], nanoda: str, exporter: str, timeout: int) -> str:
    """Why nanoda does not accept the claims with all they rest on under the three axioms, or ""."""
    with tempfile.TemporaryDirectory() as work:
        export, config = Path(work, "claims.ndjson"), Path(work, "nanoda.json")
        with export.open("w", encoding="utf-8") as out:
            wrote = _run(["lake", "env", exporter, *modules, "--", *names], root, timeout, stdout=out)
        if wrote.returncode != 0:
            return f"export failed: {wrote.stderr[-400:].strip()}"
        write_lf_text(config, json.dumps({
            "export_file_path": str(export), "use_stdin": False, "num_threads": 2, "nat_extension": True,
            "string_extension": True, "print_success_message": True, "print_axioms": False,
            "permitted_axioms": list(STANDARD_AXIOMS), "unpermitted_axiom_hard_error": True,
        }))
        ran = _run([nanoda, str(config)], root, timeout)
    return (ran.stdout + ran.stderr)[-400:].strip() or f"exit {ran.returncode}" if ran.returncode != 0 else ""


# ---------------------------------------------------------------------------
# generate / verify
# ---------------------------------------------------------------------------

def _root_hash(lock: dict[str, Any]) -> str:
    body = {k: v for k, v in lock.items() if k != "root_sha256"}
    return canonical_sha256_text(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def _check_i3(lean_dir: Path, scan: Scan, mode: str | None, timeout: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Findings of invariant I3 and what to add to the report; nothing if it is not asked for."""
    if mode is None:
        return [], {}
    from .hypothesis_witness import check_hypotheses  # imports this module
    findings, report = check_hypotheses(lean_dir, scan, mode, timeout)
    return findings, {"satisfiable_hypotheses": report}


def build_lock(
    scan: Scan, toolchain: str | None, axioms: dict[str, list[str]] | None = None, hypotheses: str | None = None,
    compiled: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    claims = []
    for d in sorted(scan.declarations, key=lambda d: (d.entry["file"], d.entry["line"], d.entry["name"])):
        measured = axioms.get(d.entry["name"]) if axioms is not None and d.entry["visibility"] == "public" else None
        status = {"mode": "source-scan"} if measured is None else {"mode": "print-axioms", "axioms": measured}
        claims.append({**d.entry, "axiom_status": status})
    lock = {
        "schema": SCHEMA,
        "normalization": NORMALIZATION,
        "axiom_policy": list(STANDARD_AXIOMS),
        "lean_toolchain": toolchain,
        "files": sorted(scan.files),
        "kinds": dict(sorted(Counter(c["kind"] for c in claims).items())),
        "contexts": dict(sorted(scan.contexts.items())),
        "claims": claims,
    }
    if hypotheses is not None:
        lock["satisfiable_hypotheses"] = {"invariant": "I3", "mode": hypotheses, **({"compiled_claims": list(compiled)} if compiled else {})}
    return {**lock, "root_sha256": _root_hash(lock)}


def _axiom_findings(scan: Scan, axioms: dict[str, list[str]]) -> list[dict[str, Any]]:
    out = []
    for d in scan.declarations:
        extra = sorted(set(axioms.get(d.entry["name"], [])) - set(STANDARD_AXIOMS))
        if extra:
            code = "SORRY" if "sorryAx" in extra else "NONSTANDARD_AXIOM"
            out.append(_finding(code, d.entry["file"], d.entry["line"], d.entry["name"], f"rests on {', '.join(extra)}"))
    return out


def _payload(status_ok: bool, findings: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
    ordered = sorted(findings, key=lambda f: (f["file"], f["line"], f["code"], f["claim"]))
    return {
        "status": "PASS" if status_ok else "FAIL",
        "passed": status_ok,
        **more,
        "failure_codes": sorted({f["code"] for f in ordered}),
        "failures": [f"{f['code']} {f['file']}:{f['line']} {f['claim']} {f['detail']}".replace("  ", " ") for f in ordered],
    }


def generate_lock(
    lean_dir: Path, out: Path, *, axioms: bool = False, force: bool = False, timeout: int = 600, hypotheses: str | None = None,
) -> dict[str, Any]:
    """Writes the lock of a tree that has no fatal finding. A tree with one gets no lock. Even with `force`, a
    lock that records invariant I3 is not replaced by one that records a weaker mode of it, or none."""
    scan = scan_tree(lean_dir)
    measured = measure_axioms(lean_dir, scan, timeout) if axioms else None
    unmet, more = _check_i3(lean_dir, scan, hypotheses, timeout)
    from .hypothesis_witness import regeneration_findings  # imports this module
    findings = scan.findings + _axiom_findings(scan, measured or {}) + unmet + regeneration_findings(out, hypotheses)
    compiled = more.get("satisfiable_hypotheses", {}).get("compiled_claims", [])
    lock = build_lock(scan, _toolchain(lean_dir), measured, hypotheses, compiled)
    require_ok(bool(lock["claims"]), "NO_CLAIMS", f"no declaration under {lean_dir}")
    text = json.dumps(lock, indent=1, ensure_ascii=False) + "\n"
    if not findings:
        if out.exists() and not force and out.read_bytes() != text.encode("utf-8"):
            raise AletheiaError("LOCK_EXISTS", f"{out} holds a different lock; run `verify` to see the drift, or pass --force to replace it")
        write_lf_text(out, text)
    return _payload(
        not findings, findings, claims=len(lock["claims"]), kinds=lock["kinds"], files_scanned=len(scan.files),
        advisories=len(scan.advisories), axioms_measured=len(measured or {}), root_sha256=lock["root_sha256"],
        lock_sha256=canonical_sha256_text(text), written=not findings, **more,
    )


_ENTRY_KEYS = frozenset({
    "name", "kind", "file", "line", "visibility", "statement", "statement_sha256", "definition_sha256",
    "context_sha256", "axiom_status",
})


_COMPILED_KEYS = frozenset({"name", "file", "visibility", "statement_sha256"})


def load_lock(path: Path) -> dict[str, Any]:
    """Reads a lock and refuses one that does not agree with itself."""
    lock = load_strict_json_file(path, allow_float=False)
    require_ok(lock.get("schema") == SCHEMA, "LOCK_INVALID", f"schema is not {SCHEMA}")
    require_ok(lock.get("normalization") == NORMALIZATION, "LOCK_INVALID", f"normalization is not {NORMALIZATION}")
    require_ok(lock.get("root_sha256") == _root_hash(lock), "LOCK_INVALID", "root_sha256 does not match the content")
    require_ok(lock.get("axiom_policy") == list(STANDARD_AXIOMS), "LOCK_INVALID", "axiom_policy is not the three standard axioms")
    if "satisfiable_hypotheses" in lock:
        i3 = lock["satisfiable_hypotheses"]
        known = [{"invariant": "I3", "mode": mode} for mode in ("source", "lean")]
        if isinstance(i3, dict) and i3.get("mode") == "lean" and "compiled_claims" in i3:
            i3 = dict(i3)
            compiled = i3.pop("compiled_claims")
            good = isinstance(compiled, list) and compiled and all(isinstance(c, dict) and set(c) == _COMPILED_KEYS and all(isinstance(v, str) for v in c.values()) for c in compiled)
            require_ok(bool(good), "LOCK_INVALID", "compiled_claims is not a list of claims")
        require_ok(i3 in known, "LOCK_INVALID", "satisfiable_hypotheses names no known check")
    claims = lock.get("claims")
    if not isinstance(claims, list) or not claims:
        raise AletheiaError("LOCK_INVALID", "no claims")
    for c in claims:
        if not isinstance(c, dict) or set(c) != _ENTRY_KEYS:
            raise AletheiaError("LOCK_INVALID", "an entry has missing or unknown keys")
        require_ok(canonical_sha256_text(str(c["statement"])) == c["statement_sha256"], "LOCK_INVALID", f"{c['name']}: statement and hash differ")
    return lock


def compare_claims(lock: dict[str, Any], scan: Scan) -> list[dict[str, Any]]:
    """Every difference between the locked entries and those of the tree, moved lines excepted."""
    old, new = lock["claims"], [d.entry for d in scan.declarations]
    out = []
    for entry, code, detail in (
        *((e, "DROPPED_DECLARATION", "in the lock, not in the tree") for e in _missing(old, new)),
        *((e, "UNLOCKED_DECLARATION", "in the tree, not in the lock") for e in _missing(new, old)),
    ):
        out.append(_finding(code, entry["file"], entry["line"], entry["name"], detail))
    now = {_key(e): e for e in new}
    for e in old:
        n = now.get(_key(e))
        if n is None:
            continue
        for field, code in (
            ("statement_sha256", "STATEMENT_DRIFT"), ("definition_sha256", "DEFINITION_DRIFT"),
            ("context_sha256", "CONTEXT_DRIFT"), ("kind", "KIND_DRIFT"), ("visibility", "KIND_DRIFT"),
        ):
            if n[field] != e[field]:
                shown = f"locked `{e['statement'][:160]}` now `{n['statement'][:160]}`" if field == "statement_sha256" else f"{field} {e[field]} now {n[field]}"
                out.append(_finding(code, n["file"], n["line"], n["name"], shown))
    return out


def _missing(these: Sequence[dict[str, Any]], those: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Entries of `these` that `those` lacks, counting repeated ambient commands."""
    left = Counter(_key(e) for e in those)
    out = []
    for e in these:
        left[_key(e)] -= 1
        if left[_key(e)] < 0:
            out.append(e)
    return out


def verify_lock(
    lean_dir: Path, lock_path: Path, *, axioms: bool = False, leanchecker: bool = False, secondary: bool = False,
    timeout: int = 600, hypotheses: str | None = None,
) -> dict[str, Any]:
    """
    Compares a tree with its lock and rescans it for `sorry`, axioms and other trust escapes. `hypotheses`
    asks for invariant I3, and for a lock that records this mode of it or a stronger one. A lock made with I3
    asks for it by itself. Either way the stronger mode of the two is the one that is run.
    """
    from .hypothesis_witness import compiled_findings, policy_findings  # imports this module
    lock = load_lock(lock_path)
    scan = scan_tree(lean_dir)
    findings = scan.findings + compare_claims(lock, scan)
    toolchain = _toolchain(lean_dir)
    pinned = lock.get("lean_toolchain")
    if None not in (toolchain, pinned) and toolchain != pinned:
        findings.append(_finding("TOOLCHAIN_DRIFT", "lean-toolchain", 1, "", f"locked {pinned} now {toolchain}"))
    measured: dict[str, list[str]] = {}
    if axioms:
        measured = measure_axioms(lean_dir, scan, timeout)
        findings += _axiom_findings(scan, measured)
        for e in lock["claims"]:
            before = e["axiom_status"].get("axioms")
            if before is not None and e["name"] in measured and measured[e["name"]] != before:
                findings.append(_finding("AXIOM_DRIFT", e["file"], e["line"], e["name"], f"locked {before} now {measured[e['name']]}"))
    locked_mode = lock.get("satisfiable_hypotheses", {}).get("mode")
    enforced = "lean" if "lean" in (locked_mode, hypotheses) else hypotheses or locked_mode
    unmet, more = _check_i3(lean_dir, scan, enforced, timeout)
    findings += unmet + policy_findings(lock_path.name, locked_mode, hypotheses)
    if locked_mode == "lean":
        now = more.get("satisfiable_hypotheses", {}).get("compiled_claims", [])
        findings += compiled_findings(lock["satisfiable_hypotheses"].get("compiled_claims", []), now, unmet)
    more["i3_policy"] = {"required": hypotheses or "nothing", "lock": locked_mode or "off", "enforced": enforced or "off"}
    if leanchecker or secondary:
        report = replay_kernels(lean_dir, scan, timeout, secondary)
        findings += report.pop("failures")
        more["kernels"] = report
    return _payload(
        not findings, findings, claims_locked=len(lock["claims"]), claims_found=len(scan.declarations),
        files_scanned=len(scan.files), advisories=len(scan.advisories),
        axioms_locked=sum("axioms" in e["axiom_status"] for e in lock["claims"]), axioms_measured=len(measured),
        root_sha256=lock["root_sha256"], **more,
    )


# ---------------------------------------------------------------------------
# Planted faults
# ---------------------------------------------------------------------------

PLANTED_AXIOM = "\n\naxiom aletheia_planted_axiom : False\n"
# True (2^3 = 8 = 1 mod 7, so 2^64 = 2 mod 7), and Lean accepts it, but only through native evaluation:
# Lean 4.36.0 `#print axioms` gives `aletheia_planted_native._native.native_decide.ax_1_1`.
PLANTED_NATIVE = "\n\ntheorem aletheia_planted_native : 2^64 % 7 = 2 := by native_decide\n"
PLANTED_STUB = """

structure AletheiaPlantedInterface where
  Obj : Type
  val : Obj → Nat
  le : Obj → Obj → Prop
  val_mono : ∀ a b, le a b → val a ≤ val b

def aletheiaPlantedStub : AletheiaPlantedInterface where
  Obj := Unit
  val _ := 0
  le _ _ := True
  val_mono := fun _ _ _ => Nat.le_refl 0
"""


def _conclusion(d: Declaration) -> int | None:
    """Index of the colon before the conclusion of a theorem whose proof can be cut off."""
    toks = d.command.tokens
    if d.entry["kind"] not in _THEOREMS or d.cut >= len(toks) or toks[d.cut].text != ":=":
        return None
    return next((k for k in range(d.command.head, d.cut) if toks[k].text == ":" and not toks[k].depth), None)


def _victim(scan: Scan) -> tuple[Declaration, int]:
    """A theorem to tamper with: if there is one, the last without attributes that nothing else names,
    so that Lean would still accept the tree and only the lock can object."""
    words = Counter(part for s in scan.files.values() for t in tokenize(s) if t.kind == "id" for part in _components(t.text))
    fit = [(d, c) for d in scan.declarations for c in [_conclusion(d)] if c is not None]
    require_ok(bool(fit), "NO_THEOREM_TO_TAMPER", "the tree has no theorem of the form `theorem name : statement := proof`")

    def quiet(d: Declaration) -> bool:
        return d.command.tokens[0].text != "@" and words[_components(d.entry["name"])[-1]] == 1

    return ([f for f in fit if quiet(f[0])] or fit)[-1]


def _cut_in(source: str, start: int, end: int, text: str) -> str:
    return source[:start] + text + source[end:]


def planted_sources(scan: Scan) -> list[dict[str, Any]]:
    """The five source faults: the changed file, its text, and exactly the codes that have to be reported."""
    victim, colon = _victim(scan)
    where, name, toks = victim.entry["file"], victim.entry["name"], victim.command.tokens
    source, last = scan.files[where], toks[-1].end
    faults = [
        ("sorry", name, _cut_in(source, toks[victim.cut].start, last, ":= by sorry"), {"SORRY"}),
        ("custom_axiom", "aletheia_planted_axiom", source + PLANTED_AXIOM, {"NONSTANDARD_AXIOM", "UNLOCKED_DECLARATION"}),
        ("tampered_conclusion", name, _cut_in(source, toks[colon].start, last, ": True := trivial"), {"STATEMENT_DRIFT"}),
        ("zero_unit_stub", "aletheiaPlantedStub", source + PLANTED_STUB, {"VACUOUS_UNIT_STUB", "UNLOCKED_DECLARATION"}),
        ("native_decide", "aletheia_planted_native", source + PLANTED_NATIVE, {"NONSTANDARD_AXIOM", "UNLOCKED_DECLARATION"}),
    ]
    return [{"fault": f, "target": t, "file": where, "text": x, "expected": sorted(e)} for f, t, x, e in faults]


def run_planted_faults(
    lean_dir: Path, *, export_dir: Path | None = None, timeout: int = 600, hypotheses: str = "source",
) -> dict[str, Any]:
    """
    Locks a temporary copy of the tree, checks that it verifies, then plants each fault in a fresh copy.
    A fault counts as caught only if `verify` reports exactly the codes that belong to it, so that a
    verifier that refuses everything fails too. `lean_dir` is only read. `export_dir` keeps the copies.
    The faults of invariant I3 (`hypothesis_witness.PLANTED` and `PLANTED_LOCKS`) are planted in small trees of
    their own and checked in the mode `hypotheses`; `lean` builds them with the toolchain of `lean_dir`.
    `controls` holds the honest claims it has to accept.
    """
    from .hypothesis_witness import planted_count, run_planted  # imports this module
    scan = scan_tree(lean_dir)
    faults = planted_sources(scan)
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)

        def copy(label: str, changed: dict[str, str]) -> Path:
            root = work / label
            for where, text in {**scan.files, **changed}.items():
                write_lf_text(root / where, text)
            if export_dir is not None:
                shutil.copytree(root, export_dir / label)
            return root

        clean = copy("unmodified", {})
        lock = work / "claims.lock.json"
        generated = generate_lock(clean, lock)
        baseline = verify_lock(clean, lock) if generated["passed"] else generated
        results = []
        for fault in faults if baseline["passed"] else []:
            report = verify_lock(copy(fault["fault"], {fault["file"]: fault["text"]}), lock)
            caught = report["failure_codes"] == fault["expected"]
            results.append({
                **{k: fault[k] for k in ("fault", "target", "file", "expected")},
                "reported": report["failure_codes"],
                "outcome": "FAILS_AS_EXPECTED" if caught else "NOT_CAUGHT" if report["passed"] else "WRONG_REASON",
            })
        planted = run_planted(work / "i3", export_dir, hypotheses, _toolchain(lean_dir), timeout) if baseline["passed"] else []
    results += [r for r in planted if r["expected"]]
    controls = [r for r in planted if not r["expected"]]
    total = len(faults) + planted_count(hypotheses)
    unchanged = read_lean_tree(lean_dir) == scan.files
    caught = sum(r["outcome"] == "FAILS_AS_EXPECTED" for r in results)
    controls_ok = all(r["outcome"] == "PASSES_AS_EXPECTED" for r in controls)
    ok = baseline["passed"] and caught == total and controls_ok and unchanged
    return {
        "status": "PASS" if ok else "FAIL",
        "passed": ok,
        "unmodified_tree": baseline["status"],
        "claims": len(scan.declarations),
        "caught": f"{caught}/{total}",
        "i3_mode": hypotheses,
        "source_tree_unchanged": unchanged,
        "faults": results,
        "controls": controls,
        "failures": baseline["failures"] + [
            f"{r['fault']}: {r['outcome']}, reported {r['reported']}" for r in results + controls
            if r["outcome"] not in ("FAILS_AS_EXPECTED", "PASSES_AS_EXPECTED")
        ],
    }
