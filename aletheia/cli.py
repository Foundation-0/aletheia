"""
Command-line interface for The Aletheia Method (`aletheia` / `python3 -m aletheia`).

Subcommands:
  - init         Scaffold a non-colliding Aletheia research workspace
  - audit-check  Run automated R1-R4 hygiene, AST, 3-mode R4 parity, Lean 4, prereg & AUDIT_LOG checks
                 (R5 is `mutate`; R6/R7 not automated by this command)
  - mutate       Run generic AST refusal-site mutation testing (R5, incl. dict-verdict & accumulator checkers)
  - diagnose     Run quantitative Anti-Cave relapse diagnostics (CS-01..CS-12 + optional CS-33/CS-34)
  - handoff      Generate or validate portable `aletheia.compute_handoff.v1` manifests
  - install      Deploy Aletheia rules/skills/adapters to antigravity/claude-code/codex/cursor/gemini-cli/repo
  - ratchet      Run Aletheia Ratchet 5-gate demo or verify float-free hash-chained ratchet ledgers
  - mde          Emit/verify Plane-1 `zone-canon-v0` Aletheia-MDE manifests, lineage DAGs & SYM-2P packets
  - calculus     List, evaluate, or self-test the 8-glyph Aletheia Operator Calculus
  - safety-scan      Scan a file or directory for CYA-GAP-01..06 agent safety-surface hazards
  - twin-check       Machine-check the claims aletheia and cave-expedition make about each other
  - research-verify  Verify multi-branch research DAGs, SHA-256 citation spans, scoped RTL safety & proof-harness integrity
  - sop12-check      Run CS-33 SOP-12 Confirmation-Stall mechanical detector
  - law2b-check      Run CS-34 Law 2b Transform-Before-Close mechanical detector
  - cite-audit       Verify PDF embedded supplements, O(N+M) citation witnesses, Lean/CI claims & Zone-B PDF airlock
  - claims-lock      Pin Lean 4 statements in a lockfile, verify a tree against it, and plant faults to test the verifier
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from . import __version__
from .audit_check import run_audit_check
from .calculus import eval_calculus_expression, list_glyphs, run_calculus_self_test
from .cite_witness import MAX_CITE_FILE_BYTES, run_cite_audit, run_cite_witness_self_test
from .claims_lock import generate_lock, run_planted_faults, verify_lock
from .diagnose import diagnose_expedition
from .gates_v2 import run_v2_gates_self_test
from .handoff import create_handoff_template, validate_handoff_manifest
from .installer import VALID_TARGETS, install_adapter
from .law2b_rescue_guard import (
    check_law2b_pattern,
    detect_premature_closure,
    run_self_test as run_law2b_self_test,
)
from .mde import build_aletheia_mde_manifest, run_mde_demo, verify_lineage_dag_file
from .mutator import run_mutation_suite
from .ratchet import run_ratchet_demo, verify_ratchet_ledger_file
from .research_dag import (
    ResearchDagError,
    _read_regular_file_nofollow,
    _require_str as _rd_require_str,
    _self_test_payload as run_research_dag_self_test,
    canonical_json_bytes as canonical_research_dag_json_bytes,
    parse_strict_json_bytes as parse_strict_research_dag_json_bytes,
    verify_research_dag,
)
from .safety import MAX_SCAN_FILE_BYTES, parse_max_file_bytes_arg, scan_directory_safety_surface
from .scaffold import init_workspace
from .sop12_guard import check_sop12_pattern, detect_confirmation_stall, run_self_test as run_sop12_self_test
from .strict_io import AletheiaError
from .twin_check import format_twin_table, resolve_contract_path, resolve_roots, run_twin_check


def _max_file_bytes_type(text: str) -> int:
    """argparse `type=` for byte caps: strict ASCII positive int (see `safety.parse_max_file_bytes_arg`)."""
    try:
        return parse_max_file_bytes_arg(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected a positive decimal integer (ASCII digits, no sign/spaces/underscores/leading zero), got {text!r}"
        ) from None


def _emit(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=False))
        return
    # Concise human-readable summary
    status = payload.get("status") or payload.get("overall_status") or payload.get("verdict")
    if status is None and "clean" in payload and isinstance(payload["clean"], bool):
        status = "CLEAN" if payload["clean"] else "FAIL"
    status = status or "OK"
    print(f"[aletheia] status={status}")
    for key, val in payload.items():
        if key in ("status", "overall_status", "verdict", "results", "patterns", "files", "r4_scripts", "glyphs"):
            continue
        if isinstance(val, (str, int, float, bool)):
            print(f"  {key}: {val}")
    for list_key in ("skipped_files", "undecodable_files", "unreadable_files"):
        items = payload.get(list_key)
        if isinstance(items, list):
            print(f"  {list_key}_count: {len(items)}")
            for item in items:
                if isinstance(item, dict):
                    detail = item.get("reason") or item.get("error") or ""
                    print(f"    - {item.get('file', '<unknown>')}: {detail}")
                else:
                    print(f"    - {item}")
    if "summary" in payload and isinstance(payload["summary"], dict):
        for k, v in payload["summary"].items():
            print(f"  {k}: {v}")
    if "glyphs" in payload and isinstance(payload["glyphs"], list):
        print("  operator glyphs (reported 0 / 227,540 Lean 4 collisions, not reproduced here):")
        for g in payload["glyphs"]:
            print(f"    - {g['id']} {g['codepoint']} ({g['ascii_fallback']}): {g['name']}")
    if "failures" in payload and payload["failures"]:
        print("  failures:")
        for f in payload["failures"]:
            print(f"    - {f}")
    if "gate_reasons" in payload and payload["gate_reasons"]:
        print("  gate_reasons:")
        for reason in payload["gate_reasons"]:
            print(f"    - {reason}")
    if "coverage_ratios" in payload and isinstance(payload["coverage_ratios"], dict):
        for k, v in payload["coverage_ratios"].items():
            print(f"  {k}: {v}")
    if "errors" in payload and payload["errors"]:
        print("  errors:")
        for e in payload["errors"]:
            print(f"    - {e}")
    if "patterns" in payload and isinstance(payload["patterns"], list):
        print("  anti-cave patterns:")
        for p in payload["patterns"]:
            print(f"    - {p['id']} {p['name']}: {p['status']} (risk={p['risk_score']})")
    if "files" in payload and isinstance(payload["files"], list):
        for f in payload["files"]:
            print(f"  [{f['action']}] {f['relative_path']} ({f['bytes']} bytes)")
    if "survivors" in payload and payload["survivors"]:
        print("  surviving mutants:")
        for s in payload["survivors"]:
            print(f"    - {s['id']} line {s['line']} ({s['kind']}): {s['original']} -> {s['mutated']}")
    if "covered_lines" in payload and isinstance(payload["covered_lines"], list):
        print(f"  covered_lines: {payload['covered_lines']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aletheia",
        description="The Aletheia Method: Portal-Driven Resonance & Adversarial Tomography CLI",
    )
    parser.add_argument("--version", action="version", version=f"aletheia {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. init
    p_init = sub.add_parser("init", help="Scaffold a clean Aletheia research workspace")
    p_init.add_argument("dir", type=Path, help="Target workspace directory")
    p_init.add_argument("--domain", default="general", help="Domain slug (default: general)")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing workspace files")
    p_init.add_argument("--json", action="store_true", help="Emit JSON output")

    # claims-lock (Lean 4 statement pinning)
    p_cl = sub.add_parser("claims-lock", help="Pin Lean 4 statements in a lockfile, verify a tree against it, and plant faults to test the verifier")
    cl_sub = p_cl.add_subparsers(dest="claims_command", required=True)
    cl_gen = cl_sub.add_parser("generate", help="Write the lock of a tree without sorry, custom axioms or all-zero Unit stubs")
    cl_gen.add_argument("--out", type=Path, required=True, help="Lockfile to write")
    cl_gen.add_argument("--force", action="store_true", help="Replace an existing lock that differs")
    cl_ver = cl_sub.add_parser("verify", help="Exit 1 on any drift from the lock, sorry, or non-standard axiom")
    cl_ver.add_argument("--lock", type=Path, required=True, help="Lockfile to verify against")
    cl_ver.add_argument("--leanchecker", action="store_true", help="Also replay the built project with `lake env leanchecker --fresh` and report which other kernels are installed")
    cl_ver.add_argument("--secondary-kernel", action="store_true", help="Also have nanoda check an export of the claims (implies --leanchecker; exit 2 if it is not installed)")
    cl_pla = cl_sub.add_parser("planted-faults", help="Plant faults in temporary copies and exit 1 unless verify catches each for its own reason")
    for p_any in (cl_gen, cl_ver, cl_pla):
        p_any.add_argument("lean_dir", type=Path, help="Directory of .lean files (only read)")
        p_any.add_argument("--json", action="store_true", help="Emit JSON output")
    for p_any in (cl_gen, cl_ver):
        p_any.add_argument("--axioms", action="store_true", help="Also ask Lean (`#print axioms`) about every public declaration; needs a built Lake project")
    i3_help = (
        "Invariant I3: each claim with premises needs a companion `<claim>_satisfiable_witness` that proves them jointly satisfiable, "
        "and `<claim>_satisfiable_witness_1`, `_2`, ... for premises inside its conclusion. `source` reads the text and refuses what it cannot decide; "
        "`lean` compares elaborated types, sees through definitions of every module outside the libraries, and needs a built Lake project. "
    )
    cl_gen.add_argument("--satisfiable-hypotheses", choices=("source", "lean"), default=None, help=i3_help + "The lock records the mode, and --force does not lower it")
    cl_ver.add_argument("--satisfiable-hypotheses", choices=("source", "lean"), default=None, help=i3_help + "Also refuses a lock that records no mode or a weaker one. Pass `lean` in CI: a lock has no signature, so without this flag whoever can write the lock can switch I3 off")
    cl_pla.add_argument("--satisfiable-hypotheses", choices=("source", "lean"), default="source", help="Mode in which the faults of invariant I3 are checked; `lean` builds them with the toolchain of the project (default: source)")
    for p_any in (cl_gen, cl_ver, cl_pla):
        p_any.add_argument("--timeout", type=int, default=600, help="Timeout in seconds of each Lean process")

    # 2. audit-check
    p_aud = sub.add_parser("audit-check", help="Run automated R1-R4 hygiene, AST, R4 parity, Lean 4, prereg & AUDIT_LOG checks (R5 is `aletheia mutate`; R6/R7 not automated by this command)")
    p_aud.add_argument("path", type=Path, help="Directory or file to audit")
    p_aud.add_argument("--scripts", nargs="*", default=[], type=Path, help="Verifier scripts to run across 3 R4 modes")
    p_aud.add_argument("--audit-log", type=Path, default=None, help="Explicit path to AUDIT_LOG.md")
    p_aud.add_argument("--receipt", type=Path, default=None, help="Optional aletheia.audit_receipt.v1 JSON receipt")
    p_aud.add_argument("--strict-unseeded", action="store_true", help="Treat unseeded RNG calls as errors")
    p_aud.add_argument("--strict-ancestors", action="store_true", help="Verify canonical 0o022-free permissions along all ancestor directories of target path")
    p_aud.add_argument("--no-isolated", action="store_true", help="Omit -I when running --scripts (for uninstalled cwd imports)")
    p_aud.add_argument("--lean-audit", action="store_true", help="Run hardened v1.4 static Lean 4 audit on *.lean files")
    p_aud.add_argument("--allow-project-import", action="extend", nargs="+", default=[], help="Allow specific project Lean module prefixes under --lean-audit (repeatable)")
    p_aud.add_argument("--comparator-config", type=Path, default=None, help="Validate a Lean 4 Comparator JSON config (enable_nanoda & isolation)")
    p_aud.add_argument("--allow-no-nanoda", action="store_true", help="Downgrade missing/false enable_nanoda in --comparator-config to warning")
    p_aud.add_argument("--pinned-manifest", type=Path, default=None, help="Verify a CORE_MANIFEST.json (SHA-256) or SafeVerify (commit SHA) manifest")
    p_aud.add_argument("--prereg-check", action="store_true", help="Verify Gate 8 git-DAG plan-before-data ancestor ordering")
    p_aud.add_argument("--plan-commit", default=None, help="Explicit plan commit SHA for --prereg-check")
    p_aud.add_argument("--data-commit", default=None, help="Explicit data/audit commit SHA for --prereg-check")
    p_aud.add_argument("--safety-scan", action="store_true", help="Run CYA-GAP-01..05 deterministic agent safety-surface scan")
    p_aud.add_argument("--include-host-hygiene", action="store_true", help="Include CYA-GAP-06 host-hygiene rules when using --safety-scan")
    p_aud.add_argument("--safety-max-file-bytes", type=_max_file_bytes_type, default=None, metavar="N", help=f"Per-file byte cap for --safety-scan (default {MAX_SCAN_FILE_BYTES}); larger files are skipped and fail closed. Requires --safety-scan")
    p_aud.add_argument("--allow-symlinks", action="store_true", help="Downgrade SYMLINK_DIR, SYMLINK_OUTSIDE_ROOT and BROKEN_SYMLINK path findings to non-fatal (default: fail closed). NON_REGULAR_FILE and UNREADABLE_FILE stay fatal")
    p_aud.add_argument("--outside-rulings", type=Path, default=None, help="outside_observer.rulings.v1 JSON (e.g. cave-expedition verification/outside/rulings.json): a VERIFIED N2 row that it does not name and that lists no G10 gets novelty status NOT_SHOWN")
    p_aud.add_argument("--strict-novelty", action="store_true", help="Treat N2_NOVELTY_NOT_SHOWN (VERIFIED N2 row with no G10 and no outside ruling) as an error")
    p_aud.add_argument("--claims-lock", type=Path, default=None, metavar="LOCK", help="Also verify the .lean files under path against this lock (see `claims-lock verify`)")
    p_aud.add_argument("--satisfiable-hypotheses", choices=("source", "lean"), default=None, help="Invariant I3 for --claims-lock: refuses a lock that records no mode of it or a weaker one, and claims without a witness")
    p_aud.add_argument("--timeout", type=int, default=120, help="Per-mode script timeout in seconds")
    p_aud.add_argument("--json", action="store_true", help="Emit JSON output")

    # 3. mutate
    p_mut = sub.add_parser("mutate", help="Run generic AST refusal-site mutation tester (R5)")
    p_mut.add_argument("script", type=Path, help="Python file containing trust-path guards")
    p_mut.add_argument("--test-cmd", required=True, help="Test command (supports {target} placeholder)")
    p_mut.add_argument("--work-root", type=Path, default=None, help="Workspace root directory to copy into tempdir")
    p_mut.add_argument("--add-cwd", action="store_true", help="Keep work_root on sys.path (uses -s -O -B instead of -I) for repo-local unittest imports")
    p_mut.add_argument("--guards", action="extend", nargs="+", default=[], help="Extra guard function names (e.g. need or fail_if:reject)")
    p_mut.add_argument("--max-mutants", type=int, default=100, help="Maximum mutant sites to execute (0 = all; truncating yields NOT_SHOWN)")
    p_mut.add_argument("--timeout", type=int, default=30, help="Per-mutant test timeout in seconds")
    p_mut.add_argument("--workers", type=int, default=1, help="Parallel worker slots (default: 1; >1 uses private 0o700 /dev/shm snaps on Linux with tempdir fallback; N workers replicate work_root N times into RAM-backed /dev/shm or the tempdir, so pick N to fit available RAM/tmpfs)")
    p_mut.add_argument("--no-boundaries", action="store_true", help="Only mutate if/require guard deletion (skip boundary flips)")
    p_mut.add_argument("--json", action="store_true", help="Emit JSON output")

    # 4. diagnose
    p_diag = sub.add_parser("diagnose", help="Run quantitative Anti-Cave relapse detector (CS-01..CS-12; optional --check-sop12 / --check-law2b)")
    p_diag.add_argument("expedition_dir", type=Path, help="Expedition workspace directory")
    p_diag.add_argument("--board", type=Path, default=None, help="Optional swarm board JSONL file")
    p_diag.add_argument("--portals-path", type=Path, default=None, help="Explicit path to frontier_portals.md")
    p_diag.add_argument("--transcript", type=Path, default=None, help="Optional transcript JSONL file (enables CS-33 check)")
    p_diag.add_argument("--check-sop12", action="store_true", help="Include CS-33 (SOP-12 Confirmation-Stall) diagnostic pattern")
    p_diag.add_argument("--check-law2b", action="store_true", help="Include CS-34 (Law 2b Transform-Before-Close) diagnostic pattern")
    p_diag.add_argument("--fail-on-warning", action="store_true", help="Return non-zero on WARNING as well as ALERT")
    p_diag.add_argument("--json", action="store_true", help="Emit JSON output")

    # 5. handoff
    p_ho = sub.add_parser("handoff", help="Validate or initialize an aletheia.compute_handoff.v1 manifest")
    p_ho.add_argument("manifest", type=Path, help="Path to manifest JSON file")
    p_ho.add_argument("--init-template", action="store_true", help="Create a valid template manifest at path")
    p_ho.add_argument("--source-repo", default="https://github.com/org/repo", help="Source repo URL for template")
    p_ho.add_argument("--domain", default="general", help="Domain slug for template")
    p_ho.add_argument("--force", action="store_true", help="Overwrite existing manifest when using --init-template")
    p_ho.add_argument("--json", action="store_true", help="Emit JSON output")

    # 6. install
    p_ins = sub.add_parser("install", help="Install Aletheia rules/skills/adapters for a target platform")
    p_ins.add_argument("--target", required=True, choices=list(VALID_TARGETS), help="Target platform")
    p_ins.add_argument("--dest", type=Path, default=None, help="Destination directory")
    p_ins.add_argument("--source", type=Path, default=None, help="Optional local Aletheia repo root")
    p_ins.add_argument("--dry-run", action="store_true", help="Preview installation without writing files")
    p_ins.add_argument("--force", action="store_true", help="Overwrite existing files")
    p_ins.add_argument("--json", action="store_true", help="Emit JSON output")

    # 7. ratchet (v1.1)
    p_rat = sub.add_parser("ratchet", help="Run Aletheia Ratchet 5-gate demo or verify a hash-chained ratchet ledger")
    rat_grp = p_rat.add_mutually_exclusive_group(required=True)
    rat_grp.add_argument("--demo", action="store_true", help="Run deterministic 4-regime Aletheia Ratchet showcase")
    rat_grp.add_argument("--verify-ledger", type=Path, default=None, help="Verify a float-free zone-canon-v0 ratchet JSONL ledger")
    p_rat.add_argument("--json", action="store_true", help="Emit JSON output")

    # 8. mde (v1.1)
    p_mde = sub.add_parser("mde", help="Emit/verify Plane-1 zone-canon-v0 Aletheia-MDE manifests, lineage DAGs & SYM-2P packets")
    mde_grp = p_mde.add_mutually_exclusive_group(required=True)
    mde_grp.add_argument("--manifest", action="store_true", help="Emit canonical zone-canon-v0 aletheia-mde-manifest/v0.1")
    mde_grp.add_argument("--verify-dag", type=Path, default=None, help="Verify a Plane-1 causal audit lineage JSONL DAG")
    mde_grp.add_argument("--demo", action="store_true", help="Run full zone-canon-v0 + lineage DAG + SYM-2P/2.0-rcp demo")
    p_mde.add_argument("--json", action="store_true", help="Emit JSON output")

    # 9. calculus (v1.3 — AUDIT-051 8-glyph operator calculus)
    p_calc = sub.add_parser("calculus", help="List, evaluate, or self-test the 8-glyph Aletheia Operator Calculus")
    calc_grp = p_calc.add_mutually_exclusive_group(required=True)
    calc_grp.add_argument("--list", action="store_true", help="List the verified 8-glyph operator registry (Unicode Sm & ASCII fallbacks)")
    calc_grp.add_argument("--eval", dest="eval_expr", default=None, metavar="EXPR", help="Evaluate a pure-Q Unicode or ASCII operator-calculus expression (exit 1 if the value is the boolean false)")
    calc_grp.add_argument("--self-test", action="store_true", help="Run 8-glyph registry verification, 13 compressed theorems & 6 commutator probes")
    p_calc.add_argument("--json", action="store_true", help="Emit zero-float JSON output")

    # 10. gate-v2 (v2.0 — R6/R7, Two-Direction R3, Gate-8 Subspace Latch, Law 2b Steelman, Own-Terms-First)
    p_gv2 = sub.add_parser("gate-v2", help="Self-test pure-Q Aletheia v2.0 gates (R6/R7, 2-dir R3, Gate-8 latch, Law 2b, Own-Terms-First)")
    p_gv2.add_argument("--self-test", action="store_true", required=True, help="Run deterministic zero-float self-test across all 7 v2.0 gates")
    p_gv2.add_argument("--json", action="store_true", help="Emit zero-float JSON output")

    # 11. safety-scan (v2.0 — CYA-GAP-01..06 deterministic agent safety-surface scanner)
    p_saf = sub.add_parser("safety-scan", help="Scan a file or directory for CYA-GAP-01..06 agent safety-surface hazards")
    p_saf.add_argument("path", type=Path, help="File or directory to scan")
    p_saf.add_argument("--include-host-hygiene", action="store_true", help="Include CYA-GAP-06 alias-rm and cloud-sync rules")
    p_saf.add_argument("--max-file-bytes", type=_max_file_bytes_type, default=MAX_SCAN_FILE_BYTES, metavar="N", help=f"Per-file byte cap (default {MAX_SCAN_FILE_BYTES}); larger files are skipped and fail closed")
    p_saf.add_argument("--json", action="store_true", help="Emit JSON output")

    # 12. twin-check (machine-checked coupling with the sibling cave-expedition repo)
    p_twin = sub.add_parser("twin-check", help="Check the claims aletheia and cave-expedition make about each other against spec/twin_contract.json")
    p_twin.add_argument("--aletheia-root", type=Path, default=None, help="Aletheia repo root (default: $ALETHEIA_ROOT, else this package's repo)")
    p_twin.add_argument("--cave-root", type=Path, default=None, help="cave-expedition repo root (default: $CAVE_ROOT, else the sibling 'cave-expedition' directory)")
    p_twin.add_argument("--contract", type=Path, default=None, help="Twin contract JSON (default: <aletheia-root>/spec/twin_contract.json, else the packaged one)")
    p_twin.add_argument("--json", action="store_true", help="Emit the machine-readable report as JSON")

    # 13. research-verify (Research-DAG, reverse-offset citation span, scoped RTL safety & proof-harness verifier)
    p_rdag = sub.add_parser(
        "research-verify",
        help="Verify multi-branch research DAGs, SHA-256 citation spans, scoped RTL safety, and proof-harness integrity",
    )
    rdag_grp = p_rdag.add_mutually_exclusive_group(required=True)
    rdag_grp.add_argument("--self-test", action="store_true", help="Run deterministic zero-float research-DAG self-test")
    rdag_grp.add_argument("--check", type=Path, default=None, metavar="MANIFEST", help="Verify a research-DAG manifest JSON file fail-closed")
    p_rdag.add_argument("--primary-docs", type=Path, default=None, help="JSON map of doc_id -> primary text for --check")
    p_rdag.add_argument("--repo-root", type=Path, default=None, help="Optional repository root for O_NOFOLLOW path and pin checks")
    p_rdag.add_argument("--json", action="store_true", help="Emit canonical ASCII JSON output")

    # 14. sop12-check (CS-33 SOP-12 Confirmation-Stall mechanical detector)
    p_s12 = sub.add_parser("sop12-check", help="Run CS-33 SOP-12 Confirmation-Stall detector on reply text, board, or transcript")
    p_s12.add_argument("--reply-text", default=None, help="Coordinator reply text to inspect")
    p_s12.add_argument("--user-text", default=None, help="Optional preceding PI insight prompt")
    p_s12.add_argument("--board", type=Path, default=None, help="Optional swarm board JSONL file")
    p_s12.add_argument("--transcript", type=Path, default=None, help="Optional transcript JSONL file")
    p_s12.add_argument("--expedition-dir", type=Path, default=None, help="Optional expedition workspace directory")
    s12_warn = p_s12.add_mutually_exclusive_group()
    s12_warn.add_argument("--fail-on-warning", dest="fail_on_warning", action="store_true", help="Exit 1 on WARNING as well as ALERT (default: enabled)")
    s12_warn.add_argument("--allow-warning", dest="fail_on_warning", action="store_false", help="Exit 0 on WARNING (fail only on ALERT)")
    p_s12.set_defaults(fail_on_warning=True)
    p_s12.add_argument("--self-test", action="store_true", help="Run built-in CS-33 R5 adversarial self-test")
    p_s12.add_argument("--json", action="store_true", help="Emit JSON output")

    # 15. law2b-check (CS-34 Law 2b Transform-Before-Close mechanical detector)
    p_l2b = sub.add_parser("law2b-check", help="Run CS-34 Law 2b Transform-Before-Close detector on verdicts, reports, or AUDIT_LOG")
    p_l2b.add_argument("--snippet-text", default=None, help="Study verdict or report snippet to inspect")
    p_l2b.add_argument("--report", type=Path, default=None, help="Optional study report Markdown/text file")
    p_l2b.add_argument("--audit-log", type=Path, default=None, help="Optional verification/AUDIT_LOG.md file")
    p_l2b.add_argument("--verdict-json", type=Path, default=None, help="Optional structured verdict JSON file")
    p_l2b.add_argument("--expedition-dir", type=Path, default=None, help="Optional expedition workspace directory")
    l2b_warn = p_l2b.add_mutually_exclusive_group()
    l2b_warn.add_argument("--fail-on-warning", dest="fail_on_warning", action="store_true", help="Exit 1 on WARNING as well as ALERT (default: enabled)")
    l2b_warn.add_argument("--allow-warning", dest="fail_on_warning", action="store_false", help="Exit 0 on WARNING (fail only on ALERT)")
    p_l2b.set_defaults(fail_on_warning=True)
    p_l2b.add_argument("--self-test", action="store_true", help="Run built-in CS-34 R5 adversarial self-test")
    p_l2b.add_argument("--json", action="store_true", help="Emit JSON output")

    # 16. cite-audit (Deterministic PDF supplement, O(N+M) citation witness, Lean/CI & Zone-B PDF airlock)
    p_cite = sub.add_parser(
        "cite-audit",
        help="Verify PDF /EmbeddedFiles supplements, O(N+M) citation witnesses, Lean/CI claims, and Zone-B PDF airlock",
    )
    p_cite.add_argument("--pdf", type=Path, default=None, help="Local PDF file for supplement witness + Zone-B airlock scan")
    p_cite.add_argument("--tex", type=Path, default=None, help="Optional LaTeX companion file for \\embedfile supplement cross-check")
    p_cite.add_argument("--doc", type=Path, default=None, help="Local Markdown/TeX/text document for O(N+M) indexing + airlock scan")
    p_cite.add_argument("--lean", type=Path, default=None, help="Local Lean 4 source file for citation claim audit")
    p_cite.add_argument("--repo-meta", type=Path, default=None, help="Strict JSON file with cited repository license/commit/CI metadata")
    p_cite.add_argument("--manifest", type=Path, default=None, help="Strict JSON manifest with references, coordinate_claims, and/or lean/repo fields")
    p_cite.add_argument("--require-zero-axioms", action="store_true", help="Require literal [] axioms in Lean #print axioms checks")
    p_cite.add_argument("--max-file-bytes", type=_max_file_bytes_type, default=MAX_CITE_FILE_BYTES, metavar="N", help=f"Per-file byte cap (default {MAX_CITE_FILE_BYTES})")
    p_cite.add_argument("--self-test", action="store_true", help="Run built-in 4-pillar cite-audit R5 self-test")
    p_cite.add_argument("--json", action="store_true", help="Emit JSON output")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "json", False))

    try:
        if args.command == "init":
            res = init_workspace(args.dir, domain=args.domain, force=args.force)
            _emit(res, as_json)
            return 0

        if args.command == "claims-lock":
            if args.claims_command == "generate":
                res = generate_lock(args.lean_dir, args.out, axioms=args.axioms, force=args.force, timeout=args.timeout, hypotheses=args.satisfiable_hypotheses)
            elif args.claims_command == "verify":
                res = verify_lock(
                    args.lean_dir, args.lock, axioms=args.axioms, leanchecker=args.leanchecker,
                    secondary=args.secondary_kernel, timeout=args.timeout, hypotheses=args.satisfiable_hypotheses,
                )
            else:
                res = run_planted_faults(args.lean_dir, timeout=args.timeout, hypotheses=args.satisfiable_hypotheses)
            _emit(res, as_json)
            for fault in res.get("faults", []) + res.get("controls", []) if not as_json else []:
                print(f"  {fault['fault']}: {fault['outcome']} {fault['reported']}")
            if "kernels" in res and not as_json:
                print(f"  kernels: {json.dumps(res['kernels'])}")
            return 0 if res["passed"] else 1

        if args.command == "audit-check":
            res = run_audit_check(
                args.path,
                scripts=args.scripts,
                audit_log=args.audit_log,
                receipt=args.receipt,
                strict_unseeded=args.strict_unseeded,
                strict_ancestors=args.strict_ancestors,
                isolated=not args.no_isolated,
                timeout=args.timeout,
                lean_audit=args.lean_audit,
                allow_project_imports=args.allow_project_import,
                comparator_config=args.comparator_config,
                require_nanoda=not args.allow_no_nanoda,
                pinned_manifest=args.pinned_manifest,
                claims_lock=args.claims_lock,
                satisfiable_hypotheses=args.satisfiable_hypotheses,
                prereg_check=args.prereg_check,
                plan_commit=args.plan_commit,
                data_commit=args.data_commit,
                safety_scan=args.safety_scan,
                include_host_hygiene=args.include_host_hygiene,
                safety_max_file_bytes=args.safety_max_file_bytes,
                allow_symlinks=args.allow_symlinks,
                outside_rulings=args.outside_rulings,
                strict_novelty=args.strict_novelty,
            )
            _emit(res, as_json)
            return 0 if res["passed"] else 1

        if args.command == "mutate":
            res = run_mutation_suite(
                args.script,
                args.test_cmd,
                work_root=args.work_root,
                max_mutants=args.max_mutants,
                timeout=args.timeout,
                include_boundaries=not args.no_boundaries,
                add_cwd=args.add_cwd,
                extra_guards=args.guards,
                workers=args.workers,
            )
            _emit(res, as_json)
            return 0 if res["passed"] else 1

        if args.command == "diagnose":
            res = diagnose_expedition(
                args.expedition_dir,
                board_path=args.board,
                portals_file=args.portals_path,
                transcript_path=args.transcript,
                include_sop12=args.check_sop12,
                include_law2b=args.check_law2b,
            )
            _emit(res, as_json)
            if res["overall_status"] == "RELAPSE_DETECTED":
                return 1
            if args.fail_on_warning and res["overall_status"] == "WATCH":
                return 1
            return 0

        if args.command == "handoff":
            if args.init_template:
                res = create_handoff_template(
                    args.manifest,
                    source_repo=args.source_repo,
                    domain=args.domain,
                    force=args.force,
                )
                _emit(res, as_json)
                return 0
            res = validate_handoff_manifest(args.manifest)
            _emit(res, as_json)
            return 0 if res["valid"] else 1

        if args.command == "install":
            res = install_adapter(
                args.target,
                dest=args.dest,
                source_dir=args.source,
                dry_run=args.dry_run,
                force=args.force,
            )
            _emit(res, as_json)
            return 0

        if args.command == "ratchet":
            if args.demo:
                res = run_ratchet_demo()
            else:
                res = verify_ratchet_ledger_file(args.verify_ledger)
            _emit(res, as_json)
            return 0

        if args.command == "mde":
            if args.manifest:
                res = build_aletheia_mde_manifest()
            elif args.demo:
                res = run_mde_demo()
            else:
                res = verify_lineage_dag_file(args.verify_dag)
            _emit(res, as_json)
            return 0

        if args.command == "calculus":
            if args.list:
                res = list_glyphs()
                _emit(res, as_json)
                return 0 if res["passed"] else 1
            if args.self_test:
                res = run_calculus_self_test()
                _emit(res, as_json)
                return 0 if res["passed"] else 1
            res = eval_calculus_expression(args.eval_expr)
            _emit(res, as_json)
            # A false boolean (a failed equivalence) exits 1 so a shell pipeline can gate on truth.
            return 1 if res["value_type"] == "bool" and res["value"] is False else 0

        if args.command == "gate-v2":
            res = run_v2_gates_self_test()
            _emit(res, as_json)
            return 0 if res["passed"] else 1

        if args.command == "safety-scan":
            try:
                res = scan_directory_safety_surface(
                    args.path,
                    include_host_hygiene=args.include_host_hygiene,
                    max_file_bytes=args.max_file_bytes,
                )
            except (ValueError, OSError) as exc:
                raise AletheiaError("SAFETY_SCAN_ERROR", str(exc)) from exc
            _emit(res, as_json)
            return 0 if res["clean"] else 1

        if args.command == "twin-check":
            a_root, c_root = resolve_roots(args.aletheia_root, args.cave_root)
            res = run_twin_check(a_root, c_root, resolve_contract_path(args.contract, a_root))
            if as_json:
                _emit(res, True)
            else:
                print(format_twin_table(res))
            return 0 if res["passed"] else 1

        if args.command == "research-verify":
            if args.self_test and (args.primary_docs is not None or args.repo_root is not None):
                raise AletheiaError(
                    "INVALID_CLI_ARGS",
                    "--primary-docs and --repo-root require --check MANIFEST (cannot be combined with --self-test)",
                )
            try:
                if args.self_test:
                    res = run_research_dag_self_test()
                else:
                    raw_m = _read_regular_file_nofollow(args.check)
                    manifest = parse_strict_research_dag_json_bytes(raw_m, args.check.name)
                    docs: dict[str, bytes] = {}
                    if args.primary_docs is not None:
                        raw_d = _read_regular_file_nofollow(args.primary_docs)
                        parsed_d = parse_strict_research_dag_json_bytes(raw_d, args.primary_docs.name)
                        docs = {
                            k: _rd_require_str(v, f"primary_docs[{k}]", non_empty=False).encode("utf-8")
                            for k, v in parsed_d.items()
                        }
                    res = verify_research_dag(manifest, docs, repo_root=args.repo_root)
            except ResearchDagError as exc:
                raise AletheiaError(exc.code, exc.message) from exc
            except (OSError, UnicodeError, ValueError) as exc:
                raise AletheiaError("RESEARCH_DAG_IO_ERROR", str(exc)) from exc
            out_payload = {k: v for k, v in res.items() if k != "deterministic_json"}
            if as_json:
                print(canonical_research_dag_json_bytes(out_payload).decode("ascii"))
            else:
                _emit(out_payload, False)
            return 0 if res["passed"] else 1

        if args.command == "sop12-check":
            fail_statuses = ("ALERT", "WARNING") if args.fail_on_warning else ("ALERT",)
            if args.self_test:
                res = run_sop12_self_test()
                _emit(res, as_json)
                return 0 if res["self_test_passed"] else 1
            if args.reply_text is not None and args.board is None and args.transcript is None and args.expedition_dir is None:
                res = detect_confirmation_stall(args.reply_text, user_text=args.user_text)
                _emit(res, as_json)
                return 1 if res["status"] in fail_statuses else 0
            if not any(x is not None for x in (args.board, args.transcript, args.reply_text, args.expedition_dir)):
                raise AletheiaError("CS33_NO_INPUT", "provide --self-test, --reply-text, --board, --transcript, or --expedition-dir")
            res = check_sop12_pattern(
                args.expedition_dir,
                board_path=args.board,
                transcript_path=args.transcript,
                reply_text=args.reply_text,
                user_text=args.user_text,
            )
            _emit(res, as_json)
            return 1 if res["status"] in fail_statuses else 0

        if args.command == "law2b-check":
            fail_statuses = ("ALERT", "WARNING") if args.fail_on_warning else ("ALERT",)
            if args.self_test:
                res = run_law2b_self_test()
                _emit(res, as_json)
                return 0 if res["self_test_passed"] else 1
            if args.snippet_text is not None and all(
                x is None for x in (args.report, args.audit_log, args.verdict_json, args.expedition_dir)
            ):
                res = detect_premature_closure(args.snippet_text)
                _emit(res, as_json)
                return 1 if res["status"] in fail_statuses else 0
            if not any(x is not None for x in (args.report, args.audit_log, args.verdict_json, args.snippet_text, args.expedition_dir)):
                raise AletheiaError(
                    "CS34_NO_INPUT",
                    "provide --self-test, --snippet-text, --report, --audit-log, --verdict-json, or --expedition-dir",
                )
            res = check_law2b_pattern(
                args.expedition_dir,
                report_path=args.report,
                audit_log_path=args.audit_log,
                verdict_json_path=args.verdict_json,
                snippet_text=args.snippet_text,
            )
            _emit(res, as_json)
            return 1 if res["status"] in fail_statuses else 0

        if args.command == "cite-audit":
            if args.self_test:
                res = run_cite_witness_self_test()
                _emit(res, as_json)
                return 0 if res["self_test_passed"] else 1
            res = run_cite_audit(
                pdf_path=args.pdf,
                tex_path=args.tex,
                doc_path=args.doc,
                lean_path=args.lean,
                repo_meta_path=args.repo_meta,
                manifest_path=args.manifest,
                require_zero_axioms=args.require_zero_axioms,
                max_file_bytes=args.max_file_bytes,
            )
            _emit(res, as_json)
            return 0 if res["passed"] else 1

        raise AletheiaError("UNKNOWN_COMMAND", f"unknown command: {args.command}")

    except AletheiaError as exc:
        err_payload = {"status": "ERROR", "code": exc.code, "message": exc.message}
        if as_json:
            print(json.dumps(err_payload, indent=2))
        else:
            print(f"[aletheia] ERROR {exc.code}: {exc.message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
