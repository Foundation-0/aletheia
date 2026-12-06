#!/usr/bin/env python3
"""Inventory of agent-facing text: every doc, rule and skill file, its bytes, role and consumers,
split mechanically into claim units so each unit can carry one classification.

Usage:
  python3 -I -B inventory.py --root <repo> [--classes classes.json] [--summary] [--out inventory.json]

`--summary` replaces the unit list with per-file and per-group tallies by class (units and bytes).

The split is deterministic (headings, list items, table rows, fenced blocks, paragraphs), so every
byte of an instruction file lands in exactly one unit. `--classes` merges a {unit_id: record} map of
classifications made against the same split; unit ids are `<path>#L<start>-L<end>` and the record's
`sha256` must match the unit text, so a stale classification fails closed instead of drifting.

Zero dependencies. Zero bare asserts. Output is byte-identical across `-I -B`, `-I -O -B` and
`-I -B -W error`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

# Files whose text is an instruction to an agent or a contributor (claim-level split).
INSTRUCTION_GLOBS = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "CONTRIBUTING.md",
    ".agents/**/*.md",
    ".claude/**/*.md",
    ".cursor/**/*.mdc",
    "adapters/**/*.md",
    "adapters/**/*.mdc",
    "prompts/*.md",
)
# Architecture / spec / product docs (section-level split).
DOC_GLOBS = (
    "README.md",
    "THEORY.md",
    "spec/**/*.md",
    "domains/*.md",
    "examples/**/README.md",
)
# Records and history (file-level only: they are evidence, not instructions).
RECORD_GLOBS = ("CHANGELOG.md", "evidence/**/*.md", "studies/**/*.md", "captures/**/*.md")

# Who reads each path family at run time (verified by reading the consumers; see README.md).
GLOB_CONSUMERS = (
    ("AGENTS.md", "aletheia/installer.py (install --target repo/codex fallback)"),
    (".agents/plugins/", "aletheia/installer.py (install --target antigravity)"),
    ("adapters/", "aletheia/installer.py (install --target <platform>)"),
    ("AGENTS.md", "tests/test_spec_count_binding.py (DOC_FILES)"),
    ("CONTRIBUTING.md", "tests/test_spec_count_binding.py (DOC_FILES)"),
    ("README.md", "tests/test_spec_count_binding.py (DOC_FILES)"),
    ("THEORY.md", "tests/test_spec_count_binding.py (DOC_FILES)"),
    ("adapters/", "tests/test_spec_count_binding.py (DOC_GLOBS)"),
    (".agents/", "tests/test_spec_count_binding.py (DOC_GLOBS)"),
    ("prompts/", "tests/test_spec_count_binding.py (DOC_GLOBS)"),
    ("domains/", "tests/test_spec_count_binding.py (DOC_GLOBS)"),
    ("README.md", "spec/twin_contract.json (aletheia twin-check)"),
    ("THEORY.md", "spec/twin_contract.json (aletheia twin-check)"),
    ("spec/", "spec/twin_contract.json (aletheia twin-check)"),
    ("domains/", "spec/twin_contract.json (aletheia twin-check)"),
    ("README.md", "tests/test_external_evidence.py"),
    ("THEORY.md", "tests/test_external_evidence.py"),
    ("CHANGELOG.md", "tests/test_external_evidence.py"),
    ("spec/", "tests/test_external_evidence.py"),
    ("domains/", "tests/test_external_evidence.py"),
    ("spec/LAWS_AND_GATES.md", "tests/test_spec_s6_clauses.py"),
    ("spec/LAWS_AND_GATES.md", "tests/test_spec_count_binding.py (spec_gates)"),
)

# How the file reaches an agent working in this repository.
AUTOLOAD = {
    "AGENTS.md": "always (Codex, Claude Code, Antigravity project instructions)",
    "CLAUDE.md": "always (Claude Code)",
    "GEMINI.md": "always (Gemini CLI)",
}

_HEADING = re.compile(r"^#{1,6} ")
_BULLET = re.compile(r"^(\s*)([-*+]|\d+[.)]) ")
_FENCE = re.compile(r"^\s*(```|~~~)")
_WORD = re.compile(r"[a-z0-9]+")


class InventoryError(Exception):
    pass


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise InventoryError(msg)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _glob(root: Path, patterns: tuple[str, ...]) -> list[str]:
    out: set[str] = set()
    for pat in patterns:
        for p in root.glob(pat):
            rel = p.relative_to(root).as_posix()
            if p.is_file() and not p.is_symlink() and "/.git/" not in f"/{rel}":
                out.add(rel)
    return sorted(out)


def role_of(rel: str) -> str:
    if rel in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
        return "root_instructions"
    if rel.startswith((".agents/", ".claude/", ".cursor/")):
        if "/rules/" in rel or rel.endswith(".mdc"):
            return "workspace_rule"
        if rel.endswith("/SKILL.md"):
            return "workspace_skill"
        return "workspace_skill_reference"
    if rel == "CONTRIBUTING.md":
        return "contributor_guide"
    if rel.startswith("adapters/"):
        return "installer_payload" if not rel.endswith("README.md") else "adapter_readme"
    if rel.startswith("prompts/"):
        return "role_prompt_template"
    if rel.startswith("spec/"):
        return "spec"
    if rel.startswith("domains/"):
        return "domain_pack"
    if rel in ("README.md", "THEORY.md") or rel.startswith("examples/"):
        return "product_doc"
    if rel == "CHANGELOG.md":
        return "history"
    return "evidence_record"


def split_units(text: str, *, sections_only: bool) -> list[tuple[int, int, str, str]]:
    """Return (start_line, end_line, kind, text) covering every non-blank line exactly once."""
    lines = text.split("\n")
    units: list[tuple[int, int, str, str]] = []
    i = 0
    n = len(lines)
    # YAML front matter
    if n > 0 and lines[0].strip() == "---":
        j = 1
        while j < n and lines[j].strip() != "---":
            j += 1
        _req(j < n, "unterminated front matter")
        units.append((1, j + 1, "frontmatter", "\n".join(lines[0 : j + 1])))
        i = j + 1
    if sections_only:
        start = i
        for k in range(i, n + 1):
            if k == n or (k > start and _HEADING.match(lines[k]) and lines[k].startswith(("# ", "## "))):
                chunk = "\n".join(lines[start:k]).strip("\n")
                if chunk.strip():
                    first = start + next(idx for idx, ln in enumerate(lines[start:k]) if ln.strip())
                    last = start + max(idx for idx, ln in enumerate(lines[start:k]) if ln.strip())
                    units.append((first + 1, last + 1, "section", "\n".join(lines[first : last + 1])))
                start = k
        return units
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if _FENCE.match(line):
            j = i + 1
            while j < n and not _FENCE.match(lines[j]):
                j += 1
            _req(j < n, f"unterminated code fence at line {i + 1}")
            units.append((i + 1, j + 1, "code", "\n".join(lines[i : j + 1])))
            i = j + 1
            continue
        if _HEADING.match(line):
            units.append((i + 1, i + 1, "heading", line))
            i += 1
            continue
        if line.lstrip().startswith("|"):
            # header + separator rows travel together; each body row is one claim
            if i + 1 < n and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
                units.append((i + 1, i + 2, "table_header", "\n".join(lines[i : i + 2])))
                i += 2
                continue
            units.append((i + 1, i + 1, "table_row", line))
            i += 1
            continue
        m = _BULLET.match(line)
        if m:
            indent = len(m.group(1))
            j = i + 1
            while j < n and lines[j].strip() and not _HEADING.match(lines[j]) and not _FENCE.match(lines[j]):
                m2 = _BULLET.match(lines[j])
                if m2 and len(m2.group(1)) <= indent:
                    break
                if m2 and len(m2.group(1)) > indent:
                    break  # nested bullet: its own claim
                j += 1
            units.append((i + 1, j, "bullet", "\n".join(lines[i:j])))
            i = j
            continue
        j = i + 1
        while (
            j < n
            and lines[j].strip()
            and not _HEADING.match(lines[j])
            and not _FENCE.match(lines[j])
            and not _BULLET.match(lines[j])
            and not lines[j].lstrip().startswith("|")
        ):
            j += 1
        units.append((i + 1, j, "paragraph", "\n".join(lines[i:j])))
        i = j
    return units


def _shingles(text: str, k: int = 5) -> set[tuple[str, ...]]:
    words = _WORD.findall(text.lower())
    return {tuple(words[x : x + k]) for x in range(max(0, len(words) - k + 1))}


def build(root: Path, classes: dict[str, Any] | None) -> dict[str, Any]:
    instr = _glob(root, INSTRUCTION_GLOBS)
    docs = [p for p in _glob(root, DOC_GLOBS) if p not in instr]
    records = [p for p in _glob(root, RECORD_GLOBS) if p not in instr and p not in docs]
    files: list[dict[str, Any]] = []
    units: list[dict[str, Any]] = []
    for group, paths in (("instruction", instr), ("doc", docs), ("record", records)):
        for rel in paths:
            raw = (root / rel).read_bytes()
            _req(b"\r" not in raw, f"{rel}: CR byte")
            text = raw.decode("utf-8")
            consumers = sorted({c for prefix, c in GLOB_CONSUMERS if rel == prefix or (prefix.endswith("/") and rel.startswith(prefix))})
            entry: dict[str, Any] = {
                "path": rel,
                "group": group,
                "role": role_of(rel),
                "autoload": AUTOLOAD.get(rel, "workspace rule (Antigravity)" if role_of(rel) == "workspace_rule" else ("skill description always; body on trigger" if role_of(rel) == "workspace_skill" else "on demand")),
                "bytes": len(raw),
                "lines": text.count("\n"),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "consumers": consumers,
            }
            if group != "record":
                file_units = split_units(text, sections_only=(group == "doc"))
                entry["units"] = len(file_units)
                for start, end, kind, utext in file_units:
                    uid = f"{rel}#L{start}-L{end}"
                    units.append({
                        "id": uid,
                        "path": rel,
                        "kind": kind,
                        "bytes": len(utext.encode("utf-8")),
                        "sha256": _sha(utext),
                        "text": utext,
                    })
            files.append(entry)
    # Cross-file duplication: share of a unit's 5-word shingles found in OTHER instruction/doc files.
    by_file: dict[str, set[tuple[str, ...]]] = {}
    for u in units:
        by_file.setdefault(u["path"], set()).update(_shingles(u["text"]))
    for u in units:
        sh = _shingles(u["text"])
        if not sh:
            u["dup_share"] = 0.0
            u["dup_with"] = []
            continue
        best: list[tuple[int, str]] = []
        hit: set[tuple[str, ...]] = set()
        for other, osh in by_file.items():
            if other == u["path"]:
                continue
            inter = sh & osh
            if inter:
                hit |= inter
                best.append((len(inter), other))
        best.sort(key=lambda t: (-t[0], t[1]))
        u["dup_share"] = round(len(hit) / len(sh), 3)
        u["dup_with"] = [b[1] for b in best[:3]]
    if classes is not None:
        known = {u["id"]: u for u in units}
        for uid, rec in classes.items():
            _req(uid in known, f"classification for unknown unit {uid}")
            _req(rec.get("sha256") == known[uid]["sha256"], f"stale classification for {uid}")
            for key in ("class", "audience", "restates", "enforced_by", "proposed_check", "concise", "note"):
                if key in rec:
                    known[uid][key] = rec[key]
    totals: dict[str, Any] = {}
    for f in files:
        g = totals.setdefault(f["group"], {"files": 0, "bytes": 0})
        g["files"] += 1
        g["bytes"] += f["bytes"]
    return {"schema": "aletheia.agent_text_inventory.v1", "totals": totals, "files": files, "units": units}


def summarize(inv: dict[str, Any]) -> dict[str, Any]:
    """Per-file and per-group tallies of units and bytes by class (unclassified units count as `?`)."""
    per_file: dict[str, dict[str, dict[str, int]]] = {}
    per_group: dict[str, dict[str, dict[str, int]]] = {}
    group_of = {f["path"]: f["group"] for f in inv["files"]}
    for u in inv["units"]:
        cls = str(u.get("class", "?"))
        for table, key in ((per_file, u["path"]), (per_group, group_of[u["path"]])):
            slot = table.setdefault(key, {}).setdefault(cls, {"units": 0, "bytes": 0})
            slot["units"] += 1
            slot["bytes"] += u["bytes"]
    files = []
    for f in inv["files"]:
        row = {k: f[k] for k in ("path", "group", "role", "autoload", "bytes", "lines", "consumers") if k in f}
        row["by_class"] = per_file.get(f["path"], {})
        files.append(row)
    return {"schema": "aletheia.agent_text_inventory_summary.v1", "totals": inv["totals"], "by_group_class": per_group, "files": files}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--classes", type=Path)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    classes = json.loads(args.classes.read_text(encoding="utf-8")) if args.classes else None
    try:
        inv = build(args.root.resolve(), classes)
    except InventoryError as exc:
        print(f"INVENTORY_ERROR: {exc}", file=sys.stderr)
        return 2
    if args.summary:
        inv = summarize(inv)
    blob = json.dumps(inv, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(blob, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(blob)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
