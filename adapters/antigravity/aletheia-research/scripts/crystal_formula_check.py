#!/usr/bin/env python3
r"""2-second Hot-Cache Mind Crystal schema & verbatim formula-survival verifier (`SOP-17`/`SOP-21`).

Reverses the `3.4%` compaction formula-survival collapse diagnosed in `cave-expedition` Issue #39:
  1. Verifies the 5-slot patch-in-place Mind Crystal schema (`Slot 1..Slot 5`), LF-only endings,
     zero host-path leaks, bounded token footprint (`<= 32,768 B`), and static KV-cache-friendly
     prefix hygiene (no volatile ISO timestamps in the first 3 lines).
  2. Extracts substantive mathematical relations/formulae (`$...$`, `$$...$$`, equations/inequalities
     with `=`, `<=`, `>=`, `\le`, `\ge`, `\equiv`, `\implies`, `\succeq`, exact rationals) and
     verifies minimum formula density (`>= min_formulas`) plus optional verbatim anchor survival
     against `--source` files (`--min-survival`).
  3. Emits the canonical 1-line formula-preserving `/compact` instruction template via
     `--print-compact-template` when manual compaction is ever requested.

Stdlib-only, zero bare asserts, R4-parity clean across `-I -B`, `-I -O -B`, and `-I -B -W error`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

SCHEMA = "aletheia.crystal_formula_check.v1"
MAX_CRYSTAL_BYTES = 32_768
REQUIRED_SLOTS = (
    "## Slot 1",
    "## Slot 2",
    "## Slot 3",
    "## Slot 4",
    "## Slot 5",
)
COMPACT_TEMPLATE = (
    "/compact Preserve VERBATIM every equation, inequality, matrix/operator definition, "
    "exact rational/numeric constant, counterexample, kill-gate threshold, and exact file:line + "
    "SHA-256 citation from cartography/crystals/coordinator_crystal.md and PI_IDEAS_LEDGER.md; "
    "drop only intermediate command logs and superseded status prose (NEVER paraphrase formulae into labels)."
)

_HOST_LEAK_RE = re.compile(r"/" + "ho" + r"me/[A-Za-z0-9_.-]+")
_PREFIX_TS_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
_DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
_INLINE_MATH_RE = re.compile(r"(?<!\$)\$(?!\$)([^$\n]{3,240}?)\$(?!\$)")
_CODE_REL_RE = re.compile(r"`([^`\n]{4,200}?(?:=|<=|>=|!=|->|<->|\\le|\\ge|\\equiv|\b\d+/\d+\b)[^`\n]*)`")
_REL_OP_RE = re.compile(
    r"(=|<=|>=|<|>|\\le\b|\\ge\b|\\equiv\b|\\approx\b|\\sim\b|\\succeq\b|\\preceq\b|\\implies\b|\\iff\b|\\subset|\\in\b|\b\d+/\d+\b)"
)


def _norm_formula(expr: str) -> str:
    return re.sub(r"\s+", " ", expr.strip())


def extract_substantive_formulas(text: str) -> list[str]:
    """Extract distinct substantive relational formulae from Markdown/LaTeX/code spans."""
    found: list[str] = []
    seen: set[str] = set()
    for rx in (_DISPLAY_MATH_RE, _INLINE_MATH_RE, _CODE_REL_RE):
        for m in rx.finditer(text):
            norm = _norm_formula(m.group(1))
            if len(norm) < 4:
                continue
            if not _REL_OP_RE.search(norm):
                continue
            if norm not in seen:
                seen.add(norm)
                found.append(norm)
    return found


def check_crystal(
    crystal_path: Path,
    *,
    min_formulas: int = 8,
    source_paths: list[Path] | None = None,
    min_survival: float = 0.0,
) -> dict[str, Any]:
    errors: list[str] = []
    if not crystal_path.is_file() or crystal_path.is_symlink():
        return {
            "path": crystal_path.name,
            "ok": False,
            "errors": [f"crystal missing or symlink: {crystal_path.name}"],
            "formula_count": 0,
        }
    raw = crystal_path.read_bytes()
    n_bytes = len(raw)
    sha256 = hashlib.sha256(raw).hexdigest()
    if b"\r" in raw:
        errors.append("CRLF line endings detected (LF-only required)")
    if n_bytes == 0 or n_bytes > MAX_CRYSTAL_BYTES:
        errors.append(f"byte size {n_bytes} outside (0, {MAX_CRYSTAL_BYTES}]")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return {
            "path": crystal_path.name,
            "ok": False,
            "errors": [f"UTF-8 decode error: {exc}"],
            "formula_count": 0,
        }

    if _HOST_LEAK_RE.search(text):
        errors.append("unix_home_path literal detected")

    lines = text.splitlines()
    prefix_head = "\n".join(lines[:3])
    if _PREFIX_TS_RE.search(prefix_head):
        errors.append("volatile ISO timestamp in first 3 prefix lines (breaks KV prefix cache)")

    last_pos = -1
    for slot in REQUIRED_SLOTS:
        pos = text.find(slot)
        if pos < 0:
            errors.append(f"missing required heading prefix: {slot}")
        elif pos <= last_pos:
            errors.append(f"out-of-order slot heading: {slot}")
        else:
            last_pos = pos

    formulas = extract_substantive_formulas(text)
    if len(formulas) < min_formulas:
        errors.append(f"formula_count {len(formulas)} < min_formulas {min_formulas}")

    survival_info: dict[str, Any] | None = None
    if source_paths:
        norm_crystal = _norm_formula(text)
        src_formulas: list[str] = []
        seen_src: set[str] = set()
        for sp in source_paths:
            if sp.is_file() and not sp.is_symlink():
                for f in extract_substantive_formulas(sp.read_text(encoding="utf-8", errors="replace")):
                    if f not in seen_src:
                        seen_src.add(f)
                        src_formulas.append(f)
        survived = [f for f in src_formulas if f in norm_crystal]
        ratio = (len(survived) / len(src_formulas)) if src_formulas else 1.0
        survival_info = {
            "source_formulas": len(src_formulas),
            "survived_verbatim": len(survived),
            "survival_ratio": round(ratio, 4),
        }
        if src_formulas and ratio < min_survival:
            errors.append(f"verbatim formula survival {ratio:.4f} < min_survival {min_survival:.4f}")

    result: dict[str, Any] = {
        "path": crystal_path.name,
        "bytes": n_bytes,
        "approx_tokens": (n_bytes + 3) // 4,
        "sha256": sha256,
        "formula_count": len(formulas),
        "sample_formulas": formulas[:5],
        "ok": len(errors) == 0,
        "errors": errors,
    }
    if survival_info is not None:
        result["source_survival"] = survival_info
    return result


def _self_test() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="crystal_chk_") as tmp_s:
        tmp = Path(tmp_s)
        good = tmp / "kaizen-core.md"
        src = tmp / "src.md"
        src_txt = (
            "# Primary Derivation\n"
            "$$\\operatorname{In}(M) = \\operatorname{In}(A) + \\operatorname{In}(D - B^* A^{-1} B)$$\n"
            "Also $|E(A_{17})| = 17^6 + 17^3 = 24142482$ and $\\|\\mu_\\infty\\|^2 = 31/45$.\n"
        )
        src.write_text(src_txt, encoding="utf-8")
        good.write_text(
            "# Hot-Cache Mind Crystal: test\n\n"
            "## Slot 1 — Verbatim Formulae\n"
            "$$\\operatorname{In}(M) = \\operatorname{In}(A) + \\operatorname{In}(D - B^* A^{-1} B)$$\n"
            "- $|E(A_{17})| = 17^6 + 17^3 = 24142482$\n"
            "- $\\|\\mu_\\infty\\|^2 = 31/45$\n"
            "- $R_{\\mathrm{opt}} = u^2 / (S - t^2/b)$\n"
            "## Slot 2 — Proofs\n- $w_1^2 = u_2 u_3$\n"
            "## Slot 3 — Seams\n- $\\Lambda_2 = L_{BB} - L_{BI} L_{II}^{-1} L_{IB}$\n"
            "## Slot 4 — PI Threads\n- `MTE = 51/8000000000`\n"
            "## Slot 5 — Next-Wake Queue\n- $y_{\\mathrm{pitch}} = 2 y_*$\n"
            "- watermark: 7188\n",
            encoding="utf-8",
        )
        r_ok = check_crystal(good, min_formulas=6, source_paths=[src], min_survival=1.0)
        if not r_ok["ok"] or r_ok["source_survival"]["survival_ratio"] != 1.0:
            raise RuntimeError(f"self-test good crystal failed: {r_ok}")

        bad = tmp / "bad.md"
        bad.write_text("# Crystal 2026-12-06T11:00:00Z\n## Slot 1\nno math labels only\n", encoding="utf-8")
        r_bad = check_crystal(bad, min_formulas=4)
        if r_bad["ok"] or len(r_bad["errors"]) < 2:
            raise RuntimeError(f"self-test bad crystal did not fail closed: {r_bad}")
    return {"schema": SCHEMA, "self_test": "PASS"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify Hot-Cache Mind Crystal schema & verbatim formula survival.")
    ap.add_argument("--expedition", default=os.path.expanduser("~/Projects/expedition"))
    ap.add_argument("--crystals", nargs="*", default=None, help="Explicit crystal .md paths (defaults to cartography/crystals/*.md).")
    ap.add_argument("--source", nargs="*", default=None, help="Optional primary files to measure verbatim formula survival against.")
    ap.add_argument("--min-formulas", type=int, default=8)
    ap.add_argument("--min-survival", type=float, default=0.0)
    ap.add_argument("--print-compact-template", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(argv)

    if ns.self_test:
        out = _self_test()
        print(json.dumps(out, sort_keys=True))
        return 0
    if ns.print_compact_template:
        print(COMPACT_TEMPLATE)
        return 0

    exp = Path(os.path.expanduser(ns.expedition))
    if ns.crystals:
        targets = [Path(os.path.expanduser(p)) for p in ns.crystals]
    else:
        cdir = exp / "cartography" / "crystals"
        targets = sorted(p for p in cdir.glob("*.md") if p.is_file() and not p.is_symlink()) if cdir.is_dir() else []

    if not targets:
        payload = {"schema": SCHEMA, "ok": False, "error": "no crystal files found", "results": []}
        print(json.dumps(payload, indent=2 if ns.json else None, sort_keys=True))
        return 1

    srcs = [Path(os.path.expanduser(p)) for p in ns.source] if ns.source else None
    results = [
        check_crystal(t, min_formulas=ns.min_formulas, source_paths=srcs, min_survival=ns.min_survival)
        for t in targets
    ]
    all_ok = all(r["ok"] for r in results)
    payload = {
        "schema": SCHEMA,
        "ok": all_ok,
        "crystals_checked": len(results),
        "results": results,
    }
    if ns.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for r in results:
            status = "PASS" if r["ok"] else "FAIL"
            print(
                f"[{status}] {r['path']}: {r.get('bytes', 0)} B (~{r.get('approx_tokens', 0)} tok), "
                f"formulas={r['formula_count']}, sha256={str(r.get('sha256', ''))[:12]}"
            )
            for err in r["errors"]:
                print(f"  - ERROR: {err}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
