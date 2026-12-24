"""
aletheia: Zero-dependency Python 3 stdlib toolkit for The Aletheia Method
(Portal-Driven Resonance, Own-Terms-First, Transformational Steelman & Adversarial Tomography).

Zero external dependencies. Zero bare asserts on trust paths.
Safe under all three R4 isolated modes:
  python3 -I -B
  python3 -I -O -B
  python3 -I -B -W error
"""
from __future__ import annotations

__version__ = "2.1.0"

from .strict_io import (
    AletheiaError,
    parse_strict_json_text,
    loads_strict_json,
    load_strict_json_file,
    load_strict_jsonl_file,
)

# Everything else loads on first use: importing all of it compiles ~1 MB of source, which every CLI call
# would pay under `-B`. `from aletheia import X`, `aletheia.X` and `from aletheia import *` are unchanged.
_LAZY = {
    "scaffold": (
        "init_workspace",
    ),
    "audit_check": (
        "run_audit_check",
        "verify_ancestor_dir_modes",
        "audit_ancestor_dir_permissions",
    ),
    "mutator": (
        "run_mutation_suite",
        "discover_local_refusal_wrappers",
        "discover_imported_refusal_wrappers",
    ),
    "diagnose": (
        "diagnose_expedition",
    ),
    "handoff": (
        "validate_handoff_manifest",
        "create_handoff_template",
    ),
    "installer": (
        "install_adapter",
    ),
    "calculus": (
        "list_glyphs",
        "eval_calculus_expression",
        "run_calculus_self_test",
    ),
    "gates_v2": (
        "evaluate_r6_r7_gate",
        "certify_two_direction_r3",
        "evaluate_sampled_integrity",
        "certify_oracle_contract",
        "certify_gate8_subspace_latch",
        "certify_transformational_steelman",
        "certify_own_terms_phase1",
        "run_v2_gates_self_test",
    ),
    "safety": (
        "scan_hidden_unicode",
        "scan_text_safety_surface",
        "scan_directory_safety_surface",
    ),
    "research_dag": (
        "ResearchDagError",
        "SubTrackBudget",
        "CitationSpan",
        "ConflictNode",
        "GapHandoff",
        "check_rtl_bidi_safety",
        "strip_comments_and_cr",
        "verify_proof_harness_integrity",
        "verify_research_dag",
    ),
    "sop12_guard": (
        "detect_confirmation_stall",
        "diagnose_sop12_board",
        "diagnose_sop12_transcript",
        "check_sop12_pattern",
    ),
    "law2b_rescue_guard": (
        "detect_premature_closure",
        "diagnose_law2b_audit_log",
        "diagnose_law2b_report",
        "diagnose_law2b_verdict_json",
        "check_law2b_pattern",
    ),
    "cite_witness": (
        "CITE_AUDIT_SCHEMA",
        "CiteWitnessError",
        "audit_pdf_supplements",
        "build_coordinate_index",
        "verify_coordinate_claim",
        "match_citations_linear",
        "audit_reference_identifiers",
        "scan_lean_citation_source",
        "audit_repo_citation_metadata",
        "audit_lean_citation_claim",
        "scan_pdf_zone_b_airlock",
        "run_cite_audit",
        "run_cite_witness_self_test",
    ),
}
_OWNER = {name: module for module, names in _LAZY.items() for name in names}


def __getattr__(name: str) -> object:
    import importlib

    if name in _LAZY:
        return importlib.import_module(f".{name}", __name__)
    if name in _OWNER:
        value = getattr(importlib.import_module(f".{_OWNER[name]}", __name__), name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_OWNER) | set(_LAZY))


__all__ = [
    "__version__",
    "AletheiaError",
    "parse_strict_json_text",
    "loads_strict_json",
    "load_strict_json_file",
    "load_strict_jsonl_file",
    "init_workspace",
    "run_audit_check",
    "verify_ancestor_dir_modes",
    "audit_ancestor_dir_permissions",
    "run_mutation_suite",
    "discover_local_refusal_wrappers",
    "discover_imported_refusal_wrappers",
    "diagnose_expedition",
    "validate_handoff_manifest",
    "create_handoff_template",
    "install_adapter",
    "list_glyphs",
    "eval_calculus_expression",
    "run_calculus_self_test",
    "evaluate_r6_r7_gate",
    "certify_two_direction_r3",
    "evaluate_sampled_integrity",
    "certify_oracle_contract",
    "certify_gate8_subspace_latch",
    "certify_transformational_steelman",
    "certify_own_terms_phase1",
    "run_v2_gates_self_test",
    "scan_hidden_unicode",
    "scan_text_safety_surface",
    "scan_directory_safety_surface",
    "ResearchDagError",
    "SubTrackBudget",
    "CitationSpan",
    "ConflictNode",
    "GapHandoff",
    "check_rtl_bidi_safety",
    "strip_comments_and_cr",
    "verify_proof_harness_integrity",
    "verify_research_dag",
    "detect_confirmation_stall",
    "diagnose_sop12_board",
    "diagnose_sop12_transcript",
    "check_sop12_pattern",
    "detect_premature_closure",
    "diagnose_law2b_audit_log",
    "diagnose_law2b_report",
    "diagnose_law2b_verdict_json",
    "check_law2b_pattern",
    "CITE_AUDIT_SCHEMA",
    "CiteWitnessError",
    "audit_pdf_supplements",
    "build_coordinate_index",
    "verify_coordinate_claim",
    "match_citations_linear",
    "audit_reference_identifiers",
    "scan_lean_citation_source",
    "audit_repo_citation_metadata",
    "audit_lean_citation_claim",
    "scan_pdf_zone_b_airlock",
    "run_cite_audit",
    "run_cite_witness_self_test",
]
