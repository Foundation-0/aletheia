#!/usr/bin/env python3
"""Reproducible verification suite for `aletheia.pctw` (Claim-to-Witness Tomography).

Runs, in this order:
  1. three positive synthetic bundles that must pass with zero findings;
  2. twelve single-fault mutants of bundle 1, one per finding class, each of
     which must be rejected with its expected finding code;
  3. structural controls: malformed manifests and unreadable witnesses must
     fail closed with MANIFEST_INVALID / WITNESS_UNREADABLE instead of passing
     or raising;
  4. Lean lexer hardening: forbidden words and theorem keywords inside
     comments, nested comments, strings, raw strings and char literals are
     ignored, while the same words in code are caught;
  5. real bundles from this repository: the tangential-aperture formal study against
     `manifests/sop28_formal.json` (plus a one-line `sorry` mutant of it) and
     the `aletheia/pctw.py` engine module itself.

Prints a canonical JSON certificate on stdout. The certificate holds no
absolute paths and no timings, so it is byte-identical under
`python3 -I -B`, `python3 -I -O -B` and `python3 -I -B -W error`.

  --write   also write the certificate to PCTW_TOMOGRAPHY_CERT.json
  --check   fail unless the certificate equals the committed PCTW_TOMOGRAPHY_CERT.json

Stdlib only, no bare asserts. Exit code 0 only when every check passes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any, Callable

STUDY_DIR = Path(__file__).resolve().parent
REPO_ROOT = STUDY_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from aletheia import pctw  # noqa: E402
from aletheia.strict_io import load_strict_json_file  # noqa: E402

CERT_PATH = STUDY_DIR / "PCTW_TOMOGRAPHY_CERT.json"
SOP28_DIR = REPO_ROOT / "studies" / "aletheia_sop28_formal"
SOP28_MANIFEST = STUDY_DIR / "manifests" / "sop28_formal.json"


class Ledger:
    """Explicit pass/fail accounting instead of `assert`, so `-O` cannot skip a check."""

    def __init__(self) -> None:
        self.total = 0
        self.failed: list[str] = []

    def check(self, cond: bool, label: str) -> bool:
        self.total += 1
        if not cond:
            self.failed.append(label)
        return bool(cond)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_bundle(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def make_sha256sums(root: Path, rels: list[str]) -> None:
    lines = [sha256_text((root / rel).read_text(encoding="utf-8")) + "  " + rel for rel in sorted(rels)]
    (root / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


def manifest_for(root: Path, names: list[str], claims: list[dict[str, Any]]) -> dict[str, Any]:
    witnesses = [
        {"path": n, "sha256": sha256_text((root / n).read_text(encoding="utf-8")), "claim_id": "w:" + n}
        for n in sorted(names)
    ]
    return {"bundle": "pctw", "witnesses": witnesses, "claims": claims}


# ---------------------------------------------------------------------------
# Positive bundles
# ---------------------------------------------------------------------------

def build_bundle_1(root: Path) -> dict[str, Any]:
    lean = (
        "-- Proof module. This comment mentions axiom foo : False and sorry.\n"
        "/- outer block comment with /- nested sorry -/ still a comment -/\n"
        "def theorem_helper := 1\n"
        "def sorry_count := 0\n"
        "\n"
        "theorem unit_identity : 1 + 1 = 2 := by\n"
        "  rfl\n"
        "\n"
        "theorem helper_theorem : theorem_helper = 1 := by\n"
        "  rfl\n"
        "\n"
        "lemma string_trap : String := \"sorry and axiom live inside this string\"\n"
        "\n"
        "theorem third : 2 + 2 = 4 := by rfl\n"
    )
    py = (
        "import json\n"
        "import hashlib\n"
        "from fractions import Fraction\n"
        "from pathlib import Path\n"
        "\n"
        "def load(path):\n"
        "    return json.loads(Path(path).read_text(encoding='utf-8'))\n"
        "\n"
        "def main():\n"
        "    return 0\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    )
    data = json.dumps({
        "identities": {"lhs": "1/3", "rhs_a": "1/6", "rhs_b": "1/6"},
        "count": 3,
        "items": [{"name": "x", "value": 7}],
    }, indent=2, sort_keys=True) + "\n"
    readme = "# Bundle One\n\nHeadline ratio: `ratio: 1/3` and theorem count `count: 3`.\n"
    files = {"Proof.lean": lean, "verify.py": py, "data.json": data, "README.md": readme}
    write_bundle(root, files)
    make_sha256sums(root, list(files))
    claims = [
        {"claim_id": "c:count", "claim_type": "json_exact", "witness": "data.json", "json_path": "count", "expected": 3},
        {"claim_id": "c:item", "claim_type": "json_exact", "witness": "data.json", "json_path": "items[0].value", "expected": 7},
        {"claim_id": "c:frac", "claim_type": "json_fraction", "witness": "data.json", "json_path": "identities.lhs", "expected": "1/3"},
        {"claim_id": "c:lean", "claim_type": "lean_witness", "witness": "Proof.lean", "theorem_count": 4,
         "theorems": ["unit_identity", "helper_theorem", "string_trap", "third"], "pure_init": True},
        {"claim_id": "c:py", "claim_type": "python_witness", "witness": "verify.py", "stdlib_only": True, "deterministic": True},
        {"claim_id": "c:prose", "claim_type": "prose_binding", "witness": "README.md", "checks": [
            {"tag": "ratio:", "witness": "data.json", "json_path": "identities.lhs"},
            {"tag": "count:", "witness": "data.json", "json_path": "count"},
        ]},
        {"claim_id": "c:ident", "claim_type": "rational_identity", "witness": "data.json",
         "lhs": [{"path": "identities.lhs", "coeff": "1"}],
         "rhs": [{"path": "identities.rhs_a", "coeff": "1"}, {"path": "identities.rhs_b", "coeff": "1"}]},
    ]
    return manifest_for(root, list(files) + ["SHA256SUMS"], claims)


def build_bundle_2(root: Path) -> dict[str, Any]:
    data = json.dumps({"a": "1/3", "b": "2/3", "one": "1", "bound": "5/6", "den": "6"}, indent=2, sort_keys=True) + "\n"
    py = (
        "from __future__ import annotations\n"
        "import json\n"
        "import random\n"
        "from fractions import Fraction\n"
        "\n"
        "RNG = random.Random(0)\n"
        "\n"
        "def cert(path):\n"
        "    with open(path, encoding='utf-8') as fh:\n"
        "        doc = json.loads(fh.read())\n"
        "    return Fraction(doc['a']) + Fraction(doc['b'])\n"
    )
    readme = "# Bundle Two\n\nSum: `sum: 1` and bound `bound: 5/6`.\n"
    files = {"cert.json": data, "cert_writer.py": py, "README.md": readme}
    write_bundle(root, files)
    make_sha256sums(root, list(files))
    claims = [
        {"claim_id": "c:a", "claim_type": "json_fraction", "witness": "cert.json", "json_path": "a", "expected": "2/6"},
        {"claim_id": "c:sum", "claim_type": "rational_identity", "witness": "cert.json",
         "lhs": [{"path": "a", "coeff": "1"}, {"path": "b", "coeff": "1"}],
         "rhs": [{"path": "one", "coeff": "1"}]},
        {"claim_id": "c:bound", "claim_type": "rational_identity", "witness": "cert.json",
         "lhs": [{"path": "bound", "coeff": "6"}, {"path": "one", "coeff": "-5"}],
         "rhs": [{"path": "den", "coeff": "0"}]},
        {"claim_id": "c:py", "claim_type": "python_witness", "witness": "cert_writer.py", "stdlib_only": True, "deterministic": True},
        {"claim_id": "c:prose", "claim_type": "prose_binding", "witness": "README.md", "checks": [
            {"tag": "sum:", "witness": "cert.json", "json_path": "one"},
            {"tag": "bound:", "witness": "cert.json", "json_path": "bound"},
        ]},
    ]
    return manifest_for(root, list(files) + ["SHA256SUMS"], claims)


def build_bundle_3(root: Path) -> dict[str, Any]:
    mod_a = "/- module A -/\ntheorem alpha : 1 = 1 := by rfl\ntheorem beta : 2 = 2 := by rfl\n"
    mod_b = (
        "import ModA\n"
        "-- module B; line comment with sorry token\n"
        "/- nested /- axiom -/ comment -/\n"
        "lemma gamma : 3 = 3 := by rfl\n"
    )
    data = json.dumps({"total_theorems": 3, "scale": "12", "lhs": "5/12", "part": "1/12"}, sort_keys=True, indent=2) + "\n"
    readme = "# Bundle Three\n\nTotal theorems: `total: 3`, module B: `modb: 1`.\n"
    files = {"ModA.lean": mod_a, "ModB.lean": mod_b, "counts.json": data, "README.md": readme}
    write_bundle(root, files)
    make_sha256sums(root, list(files))
    claims = [
        # The prose claim comes first: Lean counts are bound from the manifest, not evaluation order.
        {"claim_id": "c:prose", "claim_type": "prose_binding", "witness": "README.md", "checks": [
            {"tag": "total:", "witness": "counts.json", "json_path": "total_theorems"},
            {"tag": "modb:", "lean_count_claim": "c:modb"},
        ]},
        {"claim_id": "c:moda", "claim_type": "lean_witness", "witness": "ModA.lean", "theorem_count": 2,
         "theorems": ["alpha", "beta"], "pure_init": True},
        {"claim_id": "c:modb", "claim_type": "lean_witness", "witness": "ModB.lean", "theorem_count": 1,
         "theorems": ["gamma"], "pure_init": True, "allowed_imports": ["ModA"]},
        {"claim_id": "c:total", "claim_type": "json_exact", "witness": "counts.json", "json_path": "total_theorems", "expected": 3},
        {"claim_id": "c:bound", "claim_type": "rational_identity", "witness": "counts.json",
         "lhs": [{"path": "lhs", "coeff": "12"}, {"path": "part", "coeff": "-60"}],
         "rhs": [{"path": "scale", "coeff": "0"}]},
    ]
    return manifest_for(root, list(files) + ["SHA256SUMS"], claims)


BUILDERS: list[tuple[str, Callable[[Path], dict[str, Any]]]] = [
    ("bundle1_full_proof", build_bundle_1),
    ("bundle2_fraction_cert", build_bundle_2),
    ("bundle3_multi_module_lean", build_bundle_3),
]


# ---------------------------------------------------------------------------
# Single-fault mutants of bundle 1 (one per finding class)
# ---------------------------------------------------------------------------

def _append(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.write_text(p.read_text(encoding="utf-8") + text, encoding="utf-8")


def _prepend(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.write_text(text + p.read_text(encoding="utf-8"), encoding="utf-8")


def _replace(root: Path, rel: str, old: str, new: str) -> None:
    p = root / rel
    p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")


def _edit_claim(manifest: dict[str, Any], claim_id: str, key: str, value: Any) -> None:
    for c in manifest["claims"]:
        if c["claim_id"] == claim_id:
            c[key] = value


def _m12(root: Path, manifest: dict[str, Any]) -> None:
    _replace(root, "README.md", "1/3", "2/3")
    _replace(root, "data.json", '"1/6"', '"1/5"')


MUTANTS: list[tuple[str, list[str], Callable[[Path, dict[str, Any]], None]]] = [
    ("M01", ["SHA_MISMATCH"], lambda r, m: m["witnesses"][0].update(sha256="0" * 64)),
    ("M02", ["MISSING_WITNESS"], lambda r, m: (r / "data.json").unlink()),
    ("M03", ["PATH_TRAVERSAL"], lambda r, m: m["witnesses"].append({"path": "../outside.txt", "sha256": "0" * 64, "claim_id": "w:evil"})),
    ("M04", ["JSON_VALUE_MISMATCH"], lambda r, m: _edit_claim(m, "c:count", "expected", 99)),
    ("M05", ["THEOREM_COUNT_MISMATCH"], lambda r, m: _edit_claim(m, "c:lean", "theorem_count", 5)),
    ("M06", ["LEAN_FORBIDDEN_TOKEN"], lambda r, m: _append(r, "Proof.lean", "\ntheorem extra : True := by sorry\n")),
    ("M07", ["LEAN_FORBIDDEN_TOKEN"], lambda r, m: _append(r, "Proof.lean", "\naxiom cheat : False\n")),
    ("M08", ["LEAN_IMPORT_VIOLATION"], lambda r, m: _prepend(r, "Proof.lean", "import Mathlib\n")),
    ("M09", ["PY_BARE_ASSERT"], lambda r, m: _append(r, "verify.py", "\nx = 1\nassert x == 1\n")),
    ("M10", ["PY_STDLIB_VIOLATION"], lambda r, m: _prepend(r, "verify.py", "import numpy\n")),
    ("M11", ["PY_NONDETERMINISM"], lambda r, m: _append(r, "verify.py", "\nimport datetime\n_ = datetime.datetime.now()\n")),
    ("M12", ["PROSE_DRIFT", "RATIONAL_IDENTITY_FAIL"], _m12),
]


def run_mutant(mid: str, expected: list[str], mutate: Callable[[Path, dict[str, Any]], None]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "bundle"
        root.mkdir()
        manifest = build_bundle_1(root)
        mutate(root, manifest)
        report = pctw.audit_claim_bundle(root, manifest)
    codes = sorted({f["code"] for f in report["findings"]})
    killed = (not report["passed"]) and all(c in codes for c in expected)
    return {"id": mid, "expected_codes": list(expected), "codes_seen": codes, "killed": killed}


# ---------------------------------------------------------------------------
# Structural controls: must fail closed, never pass and never raise
# ---------------------------------------------------------------------------

def _structural_cases() -> list[tuple[str, str, Callable[[Path, dict[str, Any]], Any]]]:
    def unknown_type(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        m["claims"].append({"claim_id": "c:typo", "claim_type": "json_exat", "witness": "data.json"})
        return m

    def empty(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        return {"bundle": "empty", "witnesses": [], "claims": []}

    def not_object(r: Path, m: dict[str, Any]) -> list[Any]:
        return [m]

    def duplicate_id(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        m["claims"].append(dict(m["claims"][0]))
        return m

    def missing_key(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        del m["claims"][3]["theorem_count"]
        return m

    def bad_sha_format(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        m["witnesses"][0]["sha256"] = "XYZ"
        return m

    def invalid_json(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        (r / "data.json").write_text("{not json", encoding="utf-8")
        return m

    def py_syntax(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        _append(r, "verify.py", "\ndef broken(:\n")
        return m

    def bad_utf8(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        (r / "README.md").write_bytes(b"\xff\xfe broken")
        return m

    def float_exact(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        _replace(r, "data.json", '"count": 3', '"count": 3.0')
        return m

    def string_exact(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        _edit_claim(m, "c:count", "expected", "three")
        return m

    def huge_exponent(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        _replace(r, "data.json", '"1/6"', '"1e999999999"')
        return m

    def absolute_path(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        m["witnesses"].append({"path": str(r.resolve() / "data.json"), "claim_id": "w:abs"})
        return m

    def symlink_escape(r: Path, m: dict[str, Any]) -> dict[str, Any]:
        outside = r.parent / "outside.json"
        outside.write_text("{}\n", encoding="utf-8")
        (r / "link.json").symlink_to(outside)
        m["witnesses"].append({"path": "link.json", "claim_id": "w:link"})
        return m

    return [
        ("S01_unknown_claim_type", "MANIFEST_INVALID", unknown_type),
        ("S02_empty_manifest", "MANIFEST_INVALID", empty),
        ("S03_manifest_not_object", "MANIFEST_INVALID", not_object),
        ("S04_duplicate_claim_id", "MANIFEST_INVALID", duplicate_id),
        ("S05_missing_required_key", "MANIFEST_INVALID", missing_key),
        ("S06_malformed_sha256", "MANIFEST_INVALID", bad_sha_format),
        ("S07_invalid_json_witness", "WITNESS_UNREADABLE", invalid_json),
        ("S08_python_syntax_error", "WITNESS_UNREADABLE", py_syntax),
        ("S09_non_utf8_witness", "WITNESS_UNREADABLE", bad_utf8),
        ("S10_float_in_exact_claim", "JSON_VALUE_MISMATCH", float_exact),
        ("S11_non_numeric_string_expected", "JSON_VALUE_MISMATCH", string_exact),
        ("S12_exponent_rational_rejected", "RATIONAL_IDENTITY_FAIL", huge_exponent),
        ("S13_absolute_witness_path", "PATH_TRAVERSAL", absolute_path),
        ("S14_symlink_escape", "PATH_TRAVERSAL", symlink_escape),
    ]


def run_structural(label: str, expected: str, mutate: Callable[[Path, dict[str, Any]], Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "bundle"
        root.mkdir()
        manifest = mutate(root, build_bundle_1(root))
        try:
            report = pctw.audit_claim_bundle(root, manifest)
            codes = sorted({f["code"] for f in report["findings"]})
            raised = None
        except Exception as exc:  # a crash is a failed control, recorded rather than propagated
            report, codes, raised = {"passed": False}, [], type(exc).__name__
    ok = raised is None and not report["passed"] and expected in codes
    return {"id": label, "expected_code": expected, "codes_seen": codes, "raised": raised, "fail_closed": ok}


# ---------------------------------------------------------------------------
# Lean lexer hardening
# ---------------------------------------------------------------------------

def _forbidden_hits(src: str) -> list[str]:
    stripped = pctw.strip_lean_comments(src)
    return [w for w in pctw.LEAN_FORBIDDEN_WORDS if pctw._word_pattern(w).search(stripped)]


def lexer_cases() -> list[tuple[str, bool]]:
    def names(src: str) -> list[str]:
        return pctw.lean_theorem_names(pctw.strip_lean_comments(src))

    return [
        ("nested_block_comment", _forbidden_hits("/- outer /- sorry axiom -/ still comment -/\ntheorem real_one : True := by trivial\n") == []),
        ("nested_block_theorem_names", names("/- outer /- theorem fake : False -/ -/\ntheorem real_one : True := by trivial\n") == ["real_one"]),
        ("line_comment", _forbidden_hits("-- axiom foo : False\ntheorem t : True := by trivial\n") == []),
        ("doc_comment", _forbidden_hits("/-- uses `sorry` nowhere; see `native_decide` -/\ntheorem t : True := by trivial\n") == []),
        ("string_literal", _forbidden_hits('theorem s : String := "sorry"\n') == []),
        ("string_escaped_quote", _forbidden_hits('def s := "a \\" sorry \\" b"\n') == []),
        ("raw_string", _forbidden_hits('def s := r#"he said "sorry" and axiom"#\n') == []),
        ("char_literal_quote", _forbidden_hits("def q := '\"'\ntheorem t : True := by trivial -- \" axiom\n") == []),
        ("identifier_prefixes", names("def theorem_helper := 1\ndef sorry_count := 0\n") == [] and _forbidden_hits("def sorry_count := 0\n") == []),
        ("primed_identifier", names("theorem h' : True := by trivial\n") == ["h'"]),
        ("code_sorry_caught", _forbidden_hits("theorem t : False := by sorry\n") == ["sorry"]),
        ("code_native_decide_caught", _forbidden_hits("theorem t : 2 + 2 = 4 := by native_decide\n") == ["native_decide"]),
        ("sorry_after_comment_caught", _forbidden_hits("/- c -/ theorem t : False := sorry\n") == ["sorry"]),
        ("unterminated_comment_blanks_rest", _forbidden_hits("/- open comment\naxiom a : False\n") == []),
        ("length_preserved", len(pctw.strip_lean_comments('/- x -/ "s" r"t" \'c\' -- y\n')) == len('/- x -/ "s" r"t" \'c\' -- y\n')),
        ("imports_parsed", pctw.lean_imports(pctw.strip_lean_comments("import Init.Data\npublic import all Foo.Bar\n-- import Mathlib\n")) == ["Init.Data", "Foo.Bar"]),
    ]


# ---------------------------------------------------------------------------
# Real bundles in this repository
# ---------------------------------------------------------------------------

def real_bundles(ledger: Ledger) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    manifest = load_strict_json_file(SOP28_MANIFEST, allow_float=False, require_object=True)
    report = pctw.audit_claim_bundle(SOP28_DIR, manifest)
    ledger.check(report["passed"], "real:sop28_formal")
    out.append({"bundle": "studies/aletheia_sop28_formal", "manifest": "manifests/sop28_formal.json",
                "passed": report["passed"], "checks_total": report["checks_total"],
                "findings_by_code": report["findings_by_code"]})

    with tempfile.TemporaryDirectory() as td:
        copy = Path(td) / "sop28"
        shutil.copytree(SOP28_DIR, copy, ignore=shutil.ignore_patterns(".lake", "__pycache__"))
        _append(copy, "TangentialApertureGate.lean", "\ntheorem pctw_planted : False := by sorry\n")
        mutated = pctw.audit_claim_bundle(copy, manifest)
    codes = sorted(mutated["findings_by_code"])
    killed = (not mutated["passed"]) and "LEAN_FORBIDDEN_TOKEN" in codes and "THEOREM_COUNT_MISMATCH" in codes
    ledger.check(killed, "real:sop28_formal_sorry_mutant")
    out.append({"bundle": "studies/aletheia_sop28_formal+planted_sorry", "manifest": "manifests/sop28_formal.json",
                "passed": mutated["passed"], "checks_total": mutated["checks_total"],
                "findings_by_code": mutated["findings_by_code"], "killed": killed})

    engine_manifest = {"bundle": "aletheia", "claims": [
        {"claim_id": "c:engine", "claim_type": "python_witness", "witness": "pctw.py",
         "stdlib_only": True, "deterministic": True},
    ]}
    report = pctw.audit_claim_bundle(REPO_ROOT / "aletheia", engine_manifest)
    ledger.check(report["passed"], "real:engine_self_check")
    out.append({"bundle": "aletheia (pctw.py)", "manifest": "inline", "passed": report["passed"],
                "checks_total": report["checks_total"], "findings_by_code": report["findings_by_code"]})
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def build_certificate() -> tuple[dict[str, Any], Ledger]:
    ledger = Ledger()

    positives: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as td:
        for name, builder in BUILDERS:
            root = Path(td) / name
            root.mkdir()
            report = pctw.audit_claim_bundle(root, builder(root))
            ledger.check(report["passed"] and report["findings"] == [] and report["checks_total"] > 0, "positive:" + name)
            positives.append({"bundle": name, "passed": report["passed"],
                              "checks_total": report["checks_total"], "checks_failed": report["checks_failed"]})

    mutants = [run_mutant(mid, expected, fn) for mid, expected, fn in MUTANTS]
    for m in mutants:
        ledger.check(m["killed"], "mutant:" + m["id"])
    classes_covered = sorted({c for m in mutants if m["killed"] for c in m["expected_codes"]})
    ledger.check(classes_covered == sorted(pctw.FINDING_CODES), "mutants_cover_every_finding_class")

    structural = [run_structural(label, code, fn) for label, code, fn in _structural_cases()]
    for s in structural:
        ledger.check(s["fail_closed"], "structural:" + s["id"])

    lexer = [{"id": label, "passed": ok} for label, ok in lexer_cases()]
    for case in lexer:
        ledger.check(case["passed"], "lexer:" + case["id"])

    real = real_bundles(ledger)

    killed = sum(1 for m in mutants if m["killed"])
    cert = {
        "schema": "aletheia.pctw_tomography_certificate.v1",
        "engine_module": "aletheia.pctw",
        "engine_schema": pctw.SCHEMA_VERSION,
        "checks_total": ledger.total,
        "failures": len(ledger.failed),
        "failed_labels": sorted(ledger.failed),
        "positive_bundles_pass": all(p["passed"] and p["checks_failed"] == 0 for p in positives),
        "positive_bundles": positives,
        "mutant_kill_rate": "%d/%d" % (killed, len(mutants)),
        "mutants": mutants,
        "finding_codes_verified": classes_covered,
        "structural_fail_closed": "%d/%d" % (sum(1 for s in structural if s["fail_closed"]), len(structural)),
        "structural_controls": structural,
        "lexer_hardening_pass": all(c["passed"] for c in lexer),
        "lexer_cases": lexer,
        "real_bundles": real,
    }
    return cert, ledger


def render(cert: dict[str, Any]) -> str:
    return json.dumps(cert, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="write PCTW_TOMOGRAPHY_CERT.json")
    mode.add_argument("--check", action="store_true", help="compare against the committed PCTW_TOMOGRAPHY_CERT.json")
    args = parser.parse_args(argv)

    cert, ledger = build_certificate()
    text = render(cert)
    sys.stdout.write(text)
    if args.write:
        CERT_PATH.write_text(text, encoding="utf-8")
    if args.check:
        committed = CERT_PATH.read_text(encoding="utf-8") if CERT_PATH.is_file() else ""
        if committed != text:
            sys.stderr.write("PCTW_CERT_MISMATCH: regenerate with --write and review the diff\n")
            return 1
    return 0 if not ledger.failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
