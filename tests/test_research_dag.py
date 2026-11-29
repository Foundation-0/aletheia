#!/usr/bin/env python3
"""
R1-R7 Adversarial & Boundary Test Suite for `aletheia.research_dag` and `aletheia research-verify`.

Zero bare asserts, zero float literals, zero literal Trojan-Source bytes,
zero personal path leaks, full 3x -I parity (`-I -B`, `-I -O -B`, `-I -B -W error`).
"""
from __future__ import annotations

import contextlib
from fractions import Fraction
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from aletheia import research_dag as rd
from aletheia.cli import main as aletheia_cli_main


def _build_valid_bundle(tmp_root: Path | None = None) -> tuple[dict[str, object], dict[str, bytes]]:
    doc_a = b"Primary paper proof: accuracy equals 94/100 on held-out eval.\n"
    doc_b = b"Primary log output: latency is 12 ms per step under AVX2.\n"
    doc_c = b"Primary ablation log: recall equals 89/100 on held-out eval across 3 tracks.\n"
    sha_a = rd.canonical_sha256_bytes(doc_a)
    sha_b = rd.canonical_sha256_bytes(doc_b)
    sha_c = rd.canonical_sha256_bytes(doc_c)

    report = "Eval reached 94/100 with 12 ms latency and 89/100 recall."
    rep_bytes = report.encode("utf-8")
    span_a_start = rep_bytes.index(b"94/100")
    span_b_start = rep_bytes.index(b"12 ms")
    span_c_start = rep_bytes.index(b"89/100")

    p_a_start = doc_a.index(b"94/100")
    p_a_end = doc_a.index(b"held-out eval.") + len(b"held-out eval")
    p_b_start = doc_b.index(b"12 ms")
    p_c_start = doc_c.index(b"89/100")

    manifest: dict[str, object] = {
        "schema_version": rd.SCHEMA_VERSION,
        "report_text": report,
        "planned_track_ids": ["t1", "t2", "t3"],
        "tracks": [
            {"track_id": "t1", "scope": "accuracy", "steps_used": 12, "budget_max_steps": 12, "fan_out_min": 3, "fan_out_max": 5, "status": "COMPLETED"},
            {"track_id": "t2", "scope": "latency", "steps_used": 6, "budget_max_steps": 12, "fan_out_min": 3, "fan_out_max": 5, "status": "COMPLETED"},
            {"track_id": "t3", "scope": "recall", "steps_used": 6, "budget_max_steps": 12, "fan_out_min": 3, "fan_out_max": 5, "status": "COMPLETED"},
        ],
        "dag_nodes": ["t1", "t2", "t3"],
        "dag_edges": [["t1", "t3"], ["t2", "t3"]],
        "gap_handoffs": [],
        "required_claim_ids": ["c1", "c2", "c3"],
        "sources_gathered": ["doc_a", "doc_b", "doc_c"],
        "citations": [
            {
                "claim_id": "c1",
                "claim_kind": "numeric",
                "start_byte": span_a_start,
                "end_byte": span_a_start + len(b"94/100"),
                "doc_id": "doc_a",
                "url_or_path": "docs/doc_a.txt",
                "snapshot_sha256": sha_a,
                "primary_excerpt_sha256": rd.canonical_sha256_bytes(doc_a[p_a_start:p_a_end]),
                "primary_start_byte": p_a_start,
                "primary_end_byte": p_a_end,
                "source_tier": "primary_code_or_paper",
                "oracle_class": "exact",
                "novelty_tag": "N1",
            },
            {
                "claim_id": "c2",
                "claim_kind": "numeric",
                "start_byte": span_b_start,
                "end_byte": span_b_start + len(b"12 ms"),
                "doc_id": "doc_b",
                "url_or_path": "docs/doc_b.txt",
                "snapshot_sha256": sha_b,
                "primary_excerpt_sha256": rd.canonical_sha256_bytes(doc_b[p_b_start : p_b_start + 5]),
                "primary_start_byte": p_b_start,
                "primary_end_byte": p_b_start + 5,
                "source_tier": "primary_code_or_paper",
                "oracle_class": "exact",
                "novelty_tag": "N1",
            },
            {
                "claim_id": "c3",
                "claim_kind": "numeric",
                "start_byte": span_c_start,
                "end_byte": span_c_start + len(b"89/100"),
                "doc_id": "doc_c",
                "url_or_path": "docs/doc_c.txt",
                "snapshot_sha256": sha_c,
                "primary_excerpt_sha256": rd.canonical_sha256_bytes(doc_c[p_c_start : p_c_start + 6]),
                "primary_start_byte": p_c_start,
                "primary_end_byte": p_c_start + 6,
                "source_tier": "primary_code_or_paper",
                "oracle_class": "reference_replay",
                "novelty_tag": "N1",
            },
        ],
        "conflicts": [
            {
                "conflict_id": "cf_resolved",
                "claim_topic": "held-out eval",
                "evidence_a_doc_id": "doc_a",
                "evidence_b_doc_id": "doc_c",
                "status": "RESOLVED_BY_PRIMARY_PROOF",
                "resolution_method": "PRIMARY_PROOF_SUPERSEDES",
                "reported_in_unresolved_section": False,
                "proof_citation_id": "c1",
            }
        ],
        "unresolved_section": [],
        "reflection": {"research_loop_count": 3, "max_research_loops": 3, "is_sufficient": True, "knowledge_gaps": []},
        "rtl_artifacts": [
            (
                '<section dir="rtl" lang="ar">النتيجة: <bdi>94/100</bdi> '
                'انظر <bdi>https://example.org/spec</bdi></section>\n'
                '<style>[dir="rtl"] { letter-spacing: normal; line-height: 1.2; margin-inline-start: 1rem; text-align: start; }</style>'
            )
        ],
        "harness_integrity": {
            "required_checks": ["primary_sha256", "runner_strips"],
            "executed_checks": ["primary_sha256", "runner_strips"],
            "stripped_checks": [],
            "runner_claimed_pass": True,
        },
    }
    if tmp_root is not None:
        spec_dir = tmp_root / "specs"
        spec_dir.mkdir(parents=True, exist_ok=True)
        lean_file = spec_dir / "clean.lean"
        lean_text = "-- safe comment sorry\n/- nested /- bv_decide -/ -/\ntheorem ok : True := True.intro\n"
        lean_file.write_text(lean_text, encoding="utf-8", newline="\n")
        lean_sha = rd.canonical_sha256_bytes(lean_file.read_bytes())
        manifest["harness_integrity"] = {
            "referenced_paths": ["specs/clean.lean"],
            "required_checks": ["primary_sha256", "outside_guard", "rejudge_from_main", "runner_strips"],
            "executed_checks": ["primary_sha256", "outside_guard", "rejudge_from_main", "runner_strips"],
            "stripped_checks": [],
            "runner_claimed_pass": True,
            "baseline_pins": {"specs/clean.lean": lean_sha},
            "main_baseline_pins": {"specs/clean.lean": lean_sha},
            "spec_sources": {"specs/clean.lean": lean_text},
        }
    return manifest, {"doc_a": doc_a, "doc_b": doc_b, "doc_c": doc_c}


class ResearchDagR5Tests(unittest.TestCase):
    def _expect_error(self, code: str, fn: object, *args: object, **kwargs: object) -> None:
        with self.assertRaises(rd.ResearchDagError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_clean_valid_multi_branch_dag_passes_with_exact_fractions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest, docs = _build_valid_bundle(root)
            res = rd.verify_research_dag(manifest, docs, repo_root=root)
            self.assertTrue(res["passed"])
            self.assertEqual(res["verdict"], "PASS")
            self.assertEqual(res["gate_reasons"], [])
            self.assertEqual(res["coverage_ratios"]["track_completion_ratio"], "1")
            self.assertEqual(res["coverage_ratios"]["claim_grounding_ratio"], "1")
            self.assertEqual(res["coverage_ratios"]["primary_source_ratio"], "1")
            self.assertEqual(res["coverage_ratios"]["step_budget_utilization"], "2/3")

            re_res = rd.verify_research_dag(manifest, docs, repo_root=root)
            self.assertEqual(res["payload_sha256"], re_res["payload_sha256"])
            self.assertEqual(res["deterministic_json"], re_res["deterministic_json"])

    def test_r5_a_snippet_only_numeric_claim_must_fail(self) -> None:
        manifest, docs = _build_valid_bundle()
        bad_cite = dict(manifest["citations"][0])
        bad_cite["source_tier"] = "search_snippet"
        manifest["citations"] = [bad_cite, manifest["citations"][1], manifest["citations"][2]]
        res = rd.verify_research_dag(manifest, docs)
        self.assertFalse(res["passed"])
        self.assertIn("SNIPPET_ONLY_NUMERIC_CLAIM", res["gate_reasons"])

        # Factual claim_kind containing digits on search_snippet tier also fails against report bytes
        m2, d2 = _build_valid_bundle()
        fact_num = dict(m2["citations"][0])
        fact_num["claim_kind"] = "factual"
        fact_num["source_tier"] = "search_snippet"
        m2["citations"] = [fact_num, m2["citations"][1], m2["citations"][2]]
        res_num = rd.verify_research_dag(m2, d2)
        self.assertFalse(res_num["passed"])
        self.assertIn("SNIPPET_ONLY_NUMERIC_CLAIM", res_num["gate_reasons"])

        # Missing / bad primary SHA-256 and primary mismatch must fail
        m3, d3 = _build_valid_bundle()
        no_sha = dict(m3["citations"][0])
        no_sha["snapshot_sha256"] = "0" * 64
        m3["citations"] = [no_sha, m3["citations"][1], m3["citations"][2]]
        res_sha = rd.verify_research_dag(m3, d3)
        self.assertIn("PRIMARY_SHA256_MISMATCH", res_sha["gate_reasons"])

        m4, d4 = _build_valid_bundle()
        bad_excerpt = dict(m4["citations"][0])
        bad_excerpt["primary_excerpt_sha256"] = "f" * 64
        m4["citations"] = [bad_excerpt, m4["citations"][1], m4["citations"][2]]
        res_exc = rd.verify_research_dag(m4, d4)
        self.assertIn("PRIMARY_EXCERPT_SHA256_MISMATCH", res_exc["gate_reasons"])

        m5, d5 = _build_valid_bundle()
        short_sha = dict(m5["citations"][0])
        short_sha["snapshot_sha256"] = ""
        m5["citations"] = [short_sha, m5["citations"][1], m5["citations"][2]]
        res_short = rd.verify_research_dag(m5, d5)
        self.assertIn("EMPTY_STR", res_short["gate_reasons"])

    def test_citation_span_boundaries_reverse_markers_and_pruning(self) -> None:
        doc = b"Exact metric pi=355/113 verified.\n"
        sha = rd.canonical_sha256_bytes(doc)
        report = "Metric pi equals 355/113; exact metric verified."
        rep_b = report.encode("utf-8")
        sp1 = rd.CitationSpan(
            claim_id="c1",
            start_byte=7,
            end_byte=16,
            doc_id="doc",
            url_or_path="doc.txt",
            snapshot_sha256=sha,
            primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper",
            oracle_class="exact",
            novelty_tag="N1",
            claim_kind="numeric",
        )
        sp2 = rd.CitationSpan(
            claim_id="c2",
            start_byte=25,
            end_byte=len(rep_b),
            doc_id="doc",
            url_or_path="doc.txt",
            snapshot_sha256=sha,
            primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper",
            oracle_class="exact",
            novelty_tag="N1",
            claim_kind="factual",
        )
        # Exact end_byte == len(rep_b) passes
        sp2.verify_against_bytes(rep_b, doc)
        spliced = rd.insert_reverse_citation_markers(report, [sp1, sp2])
        self.assertEqual(spliced, "Metric pi equals [c1] 355/113; exact metric verified. [c2]")

        # Boundary: end_byte == len(rep_b) + 1 fails
        sp_oob = rd.CitationSpan(
            claim_id="c_oob",
            start_byte=25,
            end_byte=len(rep_b) + 1,
            doc_id="doc",
            url_or_path="doc.txt",
            snapshot_sha256=sha,
            primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper",
            oracle_class="exact",
            novelty_tag="N1",
        )
        self._expect_error("INVALID_CITATION_SPAN", sp_oob.verify_against_bytes, rep_b, doc)

        # Mid-UTF-8 boundary split fails in verify_against_bytes and insert_reverse_citation_markers (L1)
        utf_doc = b"Exact metric \xcf\x80=355/113 verified.\n"
        utf_sha = rd.canonical_sha256_bytes(utf_doc)
        utf_rep = "Metric \u03c0 equals 355/113; exact metric verified."
        utf_rep_b = utf_rep.encode("utf-8")
        sp_mid = rd.CitationSpan(
            claim_id="c_mid",
            start_byte=7,
            end_byte=8,
            doc_id="doc",
            url_or_path="doc.txt",
            snapshot_sha256=utf_sha,
            primary_excerpt_sha256=utf_sha,
            source_tier="primary_code_or_paper",
            oracle_class="exact",
            novelty_tag="N1",
        )
        self._expect_error("INVALID_CITATION_SPAN", sp_mid.verify_against_bytes, utf_rep_b, utf_doc)
        self._expect_error("INVALID_CITATION_SPAN", rd.insert_reverse_citation_markers, utf_rep, [sp_mid])

        # Overlapping spans fail
        sp_overlap = rd.CitationSpan(
            claim_id="c_ov",
            start_byte=15,
            end_byte=26,
            doc_id="doc",
            url_or_path="doc.txt",
            snapshot_sha256=sha,
            primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper",
            oracle_class="exact",
            novelty_tag="N1",
        )
        self._expect_error("OVERLAPPING_CITATION_SPAN", rd.reverse_sorted_citation_spans, [sp1, sp_overlap])

        # Unbound required claim and unpruned source fail
        manifest, docs = _build_valid_bundle()
        manifest["required_claim_ids"] = ["c1", "c2", "c3", "c_missing"]
        manifest["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_unused"]
        res = rd.verify_research_dag(manifest, docs)
        self.assertIn("UNBOUND_CITATION_SPAN", res["gate_reasons"])
        self.assertIn("UNCITED_SOURCE_NOT_PRUNED", res["gate_reasons"])

    def test_r5_b_silent_dropped_straggler_without_gap_handoff_must_fail(self) -> None:
        manifest, docs = _build_valid_bundle()
        # Case 1: straggler cancelled without GapHandoff
        manifest["tracks"][2] = {
            "track_id": "t3",
            "scope": "recall",
            "steps_used": 9,
            "budget_max_steps": 12,
            "fan_out_min": 3,
            "fan_out_max": 5,
            "status": "STRAGGLER_CANCELLED",
        }
        manifest["reflection"] = {"research_loop_count": 2, "max_research_loops": 3, "is_sufficient": False, "knowledge_gaps": ["t3 gap"]}
        res = rd.verify_research_dag(manifest, docs)
        self.assertFalse(res["passed"])
        self.assertIn("STRAGGLER_MISSING_GAP_HANDOFF", res["gate_reasons"])

        # Case 2: silent dropped planned track
        m2, docs2 = _build_valid_bundle()
        m2["planned_track_ids"] = ["t1", "t2", "t3", "t4_dropped"]
        res2 = rd.verify_research_dag(m2, docs2)
        self.assertIn("SILENT_DROPPED_TRACK", res2["gate_reasons"])

        # Case 3: direct GapHandoff empty remaining_gaps / followup > 1
        self._expect_error(
            "STRAGGLER_MISSING_GAP_HANDOFF",
            rd.GapHandoff,
            track_id="t3",
            status="PARTIAL_BUDGET_EXHAUSTED",
            remaining_gaps=(),
            handoff_reason="hit budget",
        )
        self._expect_error(
            "COMPLETED_TRACK_HAS_GAPS",
            rd.GapHandoff,
            track_id="t3",
            status="COMPLETED",
            remaining_gaps=("leftover",),
            handoff_reason="invalid",
        )
        self._expect_error(
            "FOLLOWUP_PASS_LIMIT_EXCEEDED",
            rd.GapHandoff,
            track_id="t3",
            status="STRAGGLER_CANCELLED",
            remaining_gaps=("pending table",),
            handoff_reason="timeout",
            followup_pass_count=2,
        )

        # Positive control: explicit GapHandoff with followup_pass_count=1 and is_sufficient=False passes
        manifest["gap_handoffs"] = [
            {
                "track_id": "t3",
                "status": "STRAGGLER_CANCELLED",
                "remaining_gaps": ["recall ablation unfinished"],
                "handoff_reason": "straggler stalled after cohort finish",
                "followup_pass_count": 1,
            }
        ]
        res_ok = rd.verify_research_dag(manifest, docs)
        self.assertTrue(res_ok["passed"])
        self.assertEqual(res_ok["coverage_ratios"]["track_completion_ratio"], "2/3")

    def test_r5_c_unresolved_contradiction_marked_verified_or_dropped_must_fail(self) -> None:
        manifest, docs = _build_valid_bundle()
        manifest["conflicts"] = [
            {
                "conflict_id": "cf_1",
                "claim_topic": "latency variance",
                "evidence_a_doc_id": "doc_a",
                "evidence_b_doc_id": "doc_b",
                "status": "VERIFIED",
                "resolution_method": "UNRESOLVED_EXPLICIT",
                "reported_in_unresolved_section": True,
            }
        ]
        res = rd.verify_research_dag(manifest, docs)
        self.assertFalse(res["passed"])
        self.assertIn("CONFLICT_MARKED_VERIFIED", res["gate_reasons"])

        # Silent majority override forbidden
        self._expect_error(
            "SILENT_MAJORITY_OVERRIDE_FORBIDDEN",
            rd.ConflictNode,
            conflict_id="cf_maj",
            claim_topic="rate",
            evidence_a_doc_id="doc_a",
            evidence_b_doc_id="doc_b",
            status="UNRESOLVED",
            resolution_method="SILENT_MAJORITY_OVERRIDE",
            reported_in_unresolved_section=True,
        )
        # Unresolved conflict omitted from unresolved_section -> CONFLICT_SILENTLY_DROPPED + is_sufficient error
        manifest["conflicts"] = [
            {
                "conflict_id": "cf_unres",
                "claim_topic": "held-out eval",
                "evidence_a_doc_id": "doc_a",
                "evidence_b_doc_id": "doc_c",
                "status": "UNRESOLVED",
                "resolution_method": "UNRESOLVED_EXPLICIT",
                "reported_in_unresolved_section": True,
            }
        ]
        res_drop = rd.verify_research_dag(manifest, docs)
        self.assertIn("CONFLICT_SILENTLY_DROPPED", res_drop["gate_reasons"])
        self.assertIn("NON_EMPTY_GAP_WITH_SUFFICIENT_TRUE", res_drop["gate_reasons"])

        # Explicit Unresolved conflict in unresolved_section + is_sufficient=False passes
        manifest["unresolved_section"] = ["cf_unres"]
        manifest["reflection"] = {"research_loop_count": 2, "max_research_loops": 3, "is_sufficient": False, "knowledge_gaps": []}
        res_ok = rd.verify_research_dag(manifest, docs)
        self.assertTrue(res_ok["passed"])

    def test_r5_d_step_budget_overflow_and_invalid_bounds_must_fail(self) -> None:
        # Overflow > 12
        self._expect_error(
            "STEP_BUDGET_OVERFLOW",
            rd.SubTrackBudget,
            track_id="t1",
            scope="overflow",
            steps_used=13,
            budget_max_steps=12,
        )
        # Boundary: 12 / 12 passes; 9 / 8 fails
        b_ok = rd.SubTrackBudget(track_id="t1", scope="exact", steps_used=12, budget_max_steps=12)
        self.assertEqual(b_ok.step_utilization, Fraction(1, 1))
        self._expect_error(
            "STEP_BUDGET_OVERFLOW",
            rd.SubTrackBudget,
            track_id="t1",
            scope="over8",
            steps_used=9,
            budget_max_steps=8,
        )
        # Invalid configurable bounds
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t1", scope="c", steps_used=1, step_ceiling=13)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t1", scope="c", steps_used=1, budget_max_steps=9, step_ceiling=8)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t1", scope="c", steps_used=1, fan_out_min=6, fan_out_max=4)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t1", scope="c", steps_used=1, fan_out_max=4, slow_thinking_cap=True)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t1", scope="c", steps_used=1, fan_out_min=1, fan_out_max=3, narrow_mode=True)
        self._expect_error("INVALID_INT_TYPE", rd.SubTrackBudget, track_id="t1", scope="c", steps_used=True)

        # Valid boundary slow_thinking_cap (<=3) and narrow_mode (<=2) and default (3..5)
        rd.SubTrackBudget(track_id="t1", scope="slow", steps_used=3, fan_out_min=2, fan_out_max=3, slow_thinking_cap=True)
        rd.SubTrackBudget(track_id="t1", scope="narrow", steps_used=2, fan_out_min=1, fan_out_max=2, narrow_mode=True)
        rd.SubTrackBudget(track_id="t1", scope="default", steps_used=3, fan_out_min=3, fan_out_max=5)

        # DAG fan-out & cycle & reflection loop overflow in verify_research_dag
        manifest, docs = _build_valid_bundle()
        manifest["tracks"][0]["steps_used"] = 13
        res = rd.verify_research_dag(manifest, docs)
        self.assertFalse(res["passed"])
        self.assertIn("STEP_BUDGET_OVERFLOW", res["gate_reasons"])

        m_cyc, docs_cyc = _build_valid_bundle()
        m_cyc["dag_edges"] = [["t1", "t2"], ["t2", "t3"], ["t3", "t1"]]
        res_cyc = rd.verify_research_dag(m_cyc, docs_cyc)
        self.assertIn("DAG_CYCLE_DETECTED", res_cyc["gate_reasons"])

        m_fan, docs_fan = _build_valid_bundle()
        m_fan["tracks"][0]["fan_out_min"] = 4
        res_fan = rd.verify_research_dag(m_fan, docs_fan)
        self.assertIn("FAN_OUT_OUT_OF_BOUNDS", res_fan["gate_reasons"])

        m_loop, docs_loop = _build_valid_bundle()
        m_loop["reflection"] = {"research_loop_count": 4, "max_research_loops": 3, "is_sufficient": True, "knowledge_gaps": []}
        res_loop = rd.verify_research_dag(m_loop, docs_loop)
        self.assertIn("BUDGET_EXCEEDED_LOOP", res_loop["gate_reasons"])

    def test_r5_e_trojan_source_bidi_override_and_rtl_css_must_fail(self) -> None:
        rlo = chr(0x202E)
        trojan = f"if access_level != {rlo}resu: # check admin"
        res = rd.check_rtl_bidi_safety(trojan)
        self.assertFalse(res["passed"])
        self.assertIn("TROJAN_SOURCE_BIDI_OVERRIDE", res["gate_reasons"])

        # Both unmatched AND matched BiDi isolates U+2066..U+2069 fail closed (H2)
        lri = chr(0x2066)
        rli = chr(0x2067)
        fsi = chr(0x2068)
        pdi = chr(0x2069)
        self.assertIn("UNMATCHED_BIDI_ISOLATE", rd.check_rtl_bidi_safety(f"x {lri} y")["gate_reasons"])
        self.assertIn("UNMATCHED_BIDI_ISOLATE", rd.check_rtl_bidi_safety(f"x {pdi} y")["gate_reasons"])
        for open_ch in (lri, rli, fsi):
            r_iso = rd.check_rtl_bidi_safety(f"x {open_ch}admin{pdi} y")
            self.assertFalse(r_iso["passed"])
            self.assertIn("TROJAN_SOURCE_BIDI_ISOLATE", r_iso["gate_reasons"])
            self.assertNotIn("UNMATCHED_BIDI_ISOLATE", r_iso["gate_reasons"])

        # U+061C, U+200E, U+200F directional marks fail closed (H2)
        for cp in (0x061C, 0x200E, 0x200F):
            r_mk = rd.check_rtl_bidi_safety(f"role = {chr(cp)}user")
            self.assertFalse(r_mk["passed"])
            self.assertIn("TROJAN_SOURCE_BIDI_CONTROL", r_mk["gate_reasons"])

        # Arabic HTML missing dir="rtl" and unisolated LTR URL/number
        bad_html = "<div>\u0627\u0644\u0646\u062a\u064a\u062c\u0629 1234 https://example.org</div>"
        res_html = rd.check_rtl_bidi_safety(bad_html)
        self.assertIn("MISSING_DIR_RTL", res_html["gate_reasons"])
        self.assertIn("UNISOLATED_EMBEDDED_LTR_IN_RTL", res_html["gate_reasons"])

        # CSS RTL violations: letter-spacing, line-height < 1.2 (6/5), physical margin-left
        bad_css = '[dir="rtl"] { letter-spacing: 0.05em; line-height: 1.19; margin-left: 8px; }'
        res_css = rd.check_rtl_bidi_safety(bad_css)
        self.assertIn("RTL_CURSIVE_LETTER_SPACING", res_css["gate_reasons"])
        self.assertIn("RTL_LINE_HEIGHT_TOO_TIGHT", res_css["gate_reasons"])
        self.assertIn("RTL_PHYSICAL_CSS_PROPERTY", res_css["gate_reasons"])

        # Exact boundary 1.2 and logical CSS pass
        ok_css = '[dir="rtl"] { letter-spacing: 0px; line-height: 1.2; margin-inline-start: 8px; text-align: end; }'
        self.assertTrue(rd.check_rtl_bidi_safety(ok_css)["passed"])

    def test_r5_f_outside_guard_symlink_and_path_traversal_must_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            root.mkdir()
            outside = Path(td) / "secret.txt"
            outside.write_text("SECRET", encoding="utf-8", newline="\n")
            inside = root / "proofs" / "ok.lean"
            inside.parent.mkdir(parents=True)
            inside.write_text("theorem t : True := True.intro\n", encoding="utf-8", newline="\n")

            link_file = root / "proofs" / "escape.lean"
            os.symlink(outside, link_file)
            res_sym = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=["proofs/escape.lean"])
            self.assertFalse(res_sym["passed"])
            self.assertIn("OUTSIDE_GUARD_SYMLINK_ESCAPE", res_sym["gate_reasons"])

            dir_outside = Path(td) / "ext_dir"
            dir_outside.mkdir()
            (dir_outside / "x.lean").write_text("ok\n", encoding="utf-8", newline="\n")
            os.symlink(dir_outside, root / "linked_dir")
            res_dir_sym = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=["linked_dir/x.lean"])
            self.assertIn("OUTSIDE_GUARD_SYMLINK_ESCAPE", res_dir_sym["gate_reasons"])

            res_trav = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=["../secret.txt"])
            self.assertIn("OUTSIDE_GUARD_PATH_TRAVERSAL", res_trav["gate_reasons"])

            res_abs = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=[str(outside)])
            self.assertIn("OUTSIDE_GUARD_OUT_OF_TREE", res_abs["gate_reasons"])

            res_miss = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=["proofs/missing.lean"])
            self.assertIn("OUTSIDE_GUARD_MISSING_FILE", res_miss["gate_reasons"])

            res_ok = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=["proofs/ok.lean", "./proofs/ok.lean"])
            self.assertTrue(res_ok["passed"])

    def test_r5_g_runner_strips_and_rejudge_from_main_must_fail(self) -> None:
        # Stripped core check when claiming PASS
        res_strip = rd.verify_proof_harness_integrity(
            required_checks=["outside_guard", "rejudge_from_main", "primary_sha256"],
            executed_checks=["primary_sha256"],
            stripped_checks=["outside_guard"],
            runner_claimed_pass=True,
        )
        self.assertFalse(res_strip["passed"])
        self.assertIn("RUNNER_STRIPPED_CORE_CHECKS", res_strip["gate_reasons"])

        # Comment-smuggling vs live forbidden token + CR smuggling
        cr_char = chr(13)
        smuggled_cr = f"-- ok{cr_char}\ntheorem x : True := by sorry\n"
        res_src = rd.verify_proof_harness_integrity(spec_sources={"a.lean": smuggled_cr})
        self.assertFalse(res_src["passed"])
        self.assertIn("CRLF_OR_CR_SMUGGLED", res_src["gate_reasons"])
        self.assertIn("FORBIDDEN_TOKEN_AFTER_STRIP:sorry", res_src["gate_reasons"])

        # Unterminated block comment fails closed
        res_unclosed = rd.verify_proof_harness_integrity(spec_sources={"bad.lean": "/- unclosed"})
        self.assertIn("UNTERMINATED_BLOCK_COMMENT", res_unclosed["gate_reasons"])

        # Clean comment stripping blanks string/char literals and strips nested comments (L6)
        clean_src = '-- sorry\n/- outer /- sorry -/ -/\ndef «x» : String := "sorry"\n'
        stripped = rd.strip_comments_and_cr(clean_src)
        self.assertFalse(stripped["saw_cr"])
        self.assertNotIn("sorry", stripped["cleaned_text"])
        self.assertNotIn("admit", stripped["cleaned_text"])

        # rejudge-from-main pin drift & TOCTOU disk mutation
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f = root / "spec.lean"
            f.write_text("theorem x : True := True.intro\n", encoding="utf-8", newline="\n")
            sha_v1 = rd.canonical_sha256_bytes(f.read_bytes())
            sha_other = "a" * 64

            res_drift = rd.verify_proof_harness_integrity(
                repo_root=root,
                baseline_pins={"spec.lean": sha_v1},
                main_baseline_pins={"spec.lean": sha_other},
            )
            self.assertIn("REJUDGE_FROM_MAIN_DRIFT", res_drift["gate_reasons"])

            # Pin agrees with stale commit, but live disk file changed (TOCTOU drift)
            f.write_text("theorem x : True := by sorry\n", encoding="utf-8", newline="\n")
            res_toctou = rd.verify_proof_harness_integrity(
                repo_root=root,
                baseline_pins={"spec.lean": sha_v1},
                main_baseline_pins={"spec.lean": sha_v1},
            )
            self.assertIn("REJUDGE_FROM_MAIN_TOCTOU_DRIFT", res_toctou["gate_reasons"])
            self.assertIn("FORBIDDEN_TOKEN_AFTER_STRIP:sorry", res_toctou["gate_reasons"])

    def test_zone_b_strict_json_and_cli_modes(self) -> None:
        self._expect_error("JSON_DUPLICATE_KEY", rd.parse_strict_json_bytes, b'{"a":1,"a":2}')
        self._expect_error("JSON_FLOAT_FORBIDDEN", rd.parse_strict_json_bytes, b'{"a":1.5}')
        self._expect_error("JSON_CONSTANT_FORBIDDEN", rd.parse_strict_json_bytes, b'{"a":NaN}')
        self._expect_error("CRLF_LINE_ENDINGS", rd.parse_strict_json_bytes, b'{"a":1}\r\n')
        self._expect_error("CRLF_LINE_ENDINGS", rd.parse_strict_json_bytes, b'{"a":1}\r')

        # Depth boundary: 64 passes, 65 fails
        ok_nested: object = 1
        for _ in range(rd.MAX_JSON_DEPTH):
            ok_nested = [ok_nested]
        rd.canonical_json_bytes(ok_nested)
        too_deep = [ok_nested]
        self._expect_error("JSON_DEPTH_EXCEEDED", rd.canonical_json_bytes, too_deep)

        # CLI --self-test and --check
        cli_out = io.StringIO()
        with contextlib.redirect_stdout(cli_out):
            self.assertEqual(rd.main(["--self-test", "--json"]), 0)
        self.assertTrue(json.loads(cli_out.getvalue())["passed"])
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest, docs = _build_valid_bundle(root)
            m_path = root / "manifest.json"
            d_path = root / "docs.json"
            m_path.write_bytes(rd.canonical_json_bytes(manifest))
            d_path.write_bytes(rd.canonical_json_bytes({k: v.decode("utf-8") for k, v in docs.items()}))
            chk_out = io.StringIO()
            with contextlib.redirect_stdout(chk_out):
                self.assertEqual(
                    rd.main(["--check", str(m_path), "--primary-docs", str(d_path), "--repo-root", str(root), "--json"]),
                    0,
                )
            self.assertTrue(json.loads(chk_out.getvalue())["passed"])
            sym_m = root / "sym.json"
            os.symlink(m_path, sym_m)
            self._expect_error("SYMLINK_REFUSED", rd._read_regular_file_nofollow, sym_m)
            self._expect_error("IO_ERROR", rd._read_regular_file_nofollow, root / "missing.json")
            self._expect_error("NON_REGULAR_FILE", rd._read_regular_file_nofollow, root)
            self._expect_error("NON_REGULAR_FILE", rd._read_regular_file_nofollow, Path("."))
            self._expect_error("NON_REGULAR_FILE", rd._read_regular_file_nofollow, Path("/"))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(rd.main(["--check", str(sym_m)]), 1)
                self.assertEqual(rd.main(["--check", str(root / "missing.json")]), 1)
                self.assertEqual(rd.main(["--check", str(root)]), 1)

    def test_exhaustive_primitive_boundaries_and_error_paths(self) -> None:
        # Primitive strict helpers & JSON strictness
        self._expect_error("INVALID_STR_TYPE", rd._require_str, 123, "f")
        self._expect_error("INVALID_UTF8_SURROGATE", rd._require_str, chr(0xD800), "f")
        self._expect_error("INVALID_BOOL_TYPE", rd._require_bool, 1, "b")
        rd._require_int(1 << 2047, "ok_bits")
        self._expect_error("INT_BIT_LIMIT_EXCEEDED", rd._require_int, 1 << 2048, "big_bits")
        self._expect_error("INT_BELOW_MIN", rd._require_int, -1, "min", min_value=0)
        self._expect_error("INT_ABOVE_MAX", rd._require_int, 13, "max", max_value=12)
        self._expect_error("INVALID_HEX_DIGEST", rd._require_hex, "abcd", "h", (64,))
        self._expect_error("INVALID_HEX_DIGEST", rd._require_hex, "A" * 64, "h", (64,))

        self._expect_error("INVALID_UTF8", rd.parse_strict_json_bytes, b"\xff")
        self._expect_error("EMPTY_JSON", rd.parse_strict_json_bytes, b"   ")
        self._expect_error("JSON_SYNTAX_ERROR", rd.parse_strict_json_bytes, b"{bad")
        self._expect_error("JSON_ROOT_NOT_OBJECT", rd.parse_strict_json_bytes, b"[1,2]")
        self._expect_error("JSON_UNSUPPORTED_TYPE", rd.canonical_json_bytes, {"x": (1, 2)})

        # SubTrackBudget exact lower & upper boundaries (M2 enforced)
        rd.SubTrackBudget(track_id="t", scope="s", steps_used=0, budget_max_steps=1, step_ceiling=1, fan_out_min=1, fan_out_max=1, narrow_mode=True)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t", scope="s", steps_used=0, fan_out_min=1, fan_out_max=12)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t", scope="s", steps_used=0, fan_out_min=2, fan_out_max=5)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t", scope="s", steps_used=0, fan_out_min=3, fan_out_max=6)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t", scope="s", steps_used=0, step_ceiling=0)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t", scope="s", steps_used=0, budget_max_steps=0)
        self._expect_error("INVALID_BUDGET_BOUNDS", rd.SubTrackBudget, track_id="t", scope="s", steps_used=-1)
        self._expect_error("INVALID_SPEC_TYPE", rd.SubTrackBudget.from_dict, "bad")

        # CitationSpan exact & negative paths
        sha = "a" * 64
        self._expect_error(
            "SNIPPET_ONLY_NUMERIC_CLAIM",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="search_snippet", oracle_class="exact", novelty_tag="N0", claim_kind="code",
        )
        self._expect_error(
            "INVALID_CLAIM_ID",
            rd.CitationSpan,
            claim_id="c]bad", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="../secret.txt",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="/abs/secret.txt",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="win\\secret.txt",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="javascript:alert(1)",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="has space",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="https://",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path=f"bad{chr(0x202E)}",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_CITATION_SPAN",
            rd.CitationSpan,
            claim_id="c", start_byte=4, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_SOURCE_TIER",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="blog", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_ORACLE_CLASS",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="guess", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_NOVELTY_TAG",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N9",
        )
        self._expect_error(
            "INVALID_CLAIM_KIND",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0", claim_kind="bad",
        )
        self._expect_error(
            "INVALID_PRIMARY_OFFSET",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
            primary_start_byte=0, primary_end_byte=None,
        )
        self._expect_error(
            "INVALID_PRIMARY_OFFSET",
            rd.CitationSpan,
            claim_id="c", start_byte=0, end_byte=4, doc_id="d", url_or_path="u",
            snapshot_sha256=sha, primary_excerpt_sha256=sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
            primary_start_byte=2, primary_end_byte=2,
        )
        self._expect_error("INVALID_SPEC_TYPE", rd.CitationSpan.from_dict, "bad")

        p_doc_ascii = b"pi="
        p_sha_ascii = rd.canonical_sha256_bytes(p_doc_ascii)
        sp_p_ok = rd.CitationSpan(
            claim_id="cp", start_byte=0, end_byte=3, doc_id="d", url_or_path="u",
            snapshot_sha256=p_sha_ascii, primary_excerpt_sha256=p_sha_ascii,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
            primary_start_byte=0, primary_end_byte=len(p_doc_ascii),
        )
        sp_p_ok.verify_against_bytes(p_doc_ascii, p_doc_ascii)
        p_doc = ("\u03c0=").encode("utf-8")
        p_sha = rd.canonical_sha256_bytes(p_doc)
        sp_p_uni = rd.CitationSpan(
            claim_id="cp_uni", start_byte=0, end_byte=len(p_doc), doc_id="d", url_or_path="u",
            snapshot_sha256=p_sha, primary_excerpt_sha256=p_sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
            primary_start_byte=0, primary_end_byte=len(p_doc),
        )
        self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_p_uni.verify_against_bytes, p_doc, p_doc)
        sp_p_oob = rd.CitationSpan(
            claim_id="cp", start_byte=0, end_byte=3, doc_id="d", url_or_path="u",
            snapshot_sha256=p_sha, primary_excerpt_sha256=p_sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
            primary_start_byte=0, primary_end_byte=len(p_doc) + 1,
        )
        self._expect_error("INVALID_PRIMARY_OFFSET", sp_p_oob.verify_against_bytes, p_doc, p_doc)
        sp_p_mid = rd.CitationSpan(
            claim_id="cp", start_byte=0, end_byte=3, doc_id="d", url_or_path="u",
            snapshot_sha256=p_sha, primary_excerpt_sha256=p_sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
            primary_start_byte=0, primary_end_byte=1,
        )
        self._expect_error("INVALID_PRIMARY_OFFSET", sp_p_mid.verify_against_bytes, p_doc, p_doc)
        self._expect_error("INVALID_CITATION_SPAN", rd.insert_reverse_citation_markers, "ab", [sp_p_ok])

        # ConflictNode & GapHandoff negative paths
        self._expect_error(
            "CONFLICT_SAME_DOCUMENT", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="d", evidence_b_doc_id="d",
            status="UNRESOLVED", resolution_method="UNRESOLVED_EXPLICIT", reported_in_unresolved_section=True,
        )
        self._expect_error(
            "INVALID_CONFLICT_STATUS", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="a", evidence_b_doc_id="b",
            status="UNKNOWN", resolution_method="UNRESOLVED_EXPLICIT", reported_in_unresolved_section=True,
        )
        self._expect_error(
            "INVALID_RESOLUTION_METHOD", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="a", evidence_b_doc_id="b",
            status="UNRESOLVED", resolution_method="BAD", reported_in_unresolved_section=True,
        )
        self._expect_error(
            "INVALID_RESOLUTION_METHOD", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="a", evidence_b_doc_id="b",
            status="UNRESOLVED", resolution_method="PRIMARY_PROOF_SUPERSEDES", reported_in_unresolved_section=True,
        )
        self._expect_error(
            "CONFLICT_SILENTLY_DROPPED", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="a", evidence_b_doc_id="b",
            status="UNRESOLVED", resolution_method="UNRESOLVED_EXPLICIT", reported_in_unresolved_section=False,
        )
        self._expect_error(
            "UNEXPECTED_CONFLICT_PROOF", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="a", evidence_b_doc_id="b",
            status="UNRESOLVED", resolution_method="UNRESOLVED_EXPLICIT", reported_in_unresolved_section=True,
            proof_citation_id="c1",
        )
        self._expect_error(
            "INVALID_RESOLUTION_METHOD", rd.ConflictNode,
            conflict_id="cf", claim_topic="t", evidence_a_doc_id="a", evidence_b_doc_id="b",
            status="RESOLVED_BY_PRIMARY_PROOF", resolution_method="UNRESOLVED_EXPLICIT", reported_in_unresolved_section=False,
        )
        self._expect_error("INVALID_SPEC_TYPE", rd.ConflictNode.from_dict, "bad")
        self._expect_error(
            "INVALID_TRACK_STATUS", rd.GapHandoff,
            track_id="t", status="BAD", remaining_gaps=("g",), handoff_reason="r",
        )
        self._expect_error(
            "INVALID_GAPS_TYPE", rd.GapHandoff,
            track_id="t", status="FAILED", remaining_gaps=["g"], handoff_reason="r",
        )
        self._expect_error("INVALID_SPEC_TYPE", rd.GapHandoff.from_dict, "bad")
        self._expect_error("INVALID_GAPS_TYPE", rd.GapHandoff.from_dict, {"remaining_gaps": "bad"})

        # outside-guard / rejudge-from-main / compute_dag_coverage_fractions edge cases
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "r"
            root.mkdir()
            (root / "sub").mkdir()
            (root / "sub" / "f.txt").write_text("ok\n", encoding="utf-8", newline="\n")
            (root / "bs\\f.txt").write_text("bs\n", encoding="utf-8", newline="\n")
            sym_root = Path(td) / "sym_r"
            os.symlink(root, sym_root)

            for bad_p, exp_code in (
                ("", "OUTSIDE_GUARD_INVALID_PATH"),
                (".", "OUTSIDE_GUARD_INVALID_PATH"),
                ("a\x00b", "OUTSIDE_GUARD_INVALID_PATH"),
                ("/sub/f.txt", "OUTSIDE_GUARD_OUT_OF_TREE"),
                ("bs\\f.txt", "OUTSIDE_GUARD_OUT_OF_TREE"),
                ("sub", "OUTSIDE_GUARD_NON_REGULAR"),
            ):
                r_p = rd.verify_proof_harness_integrity(repo_root=root, referenced_paths=[bad_p])
                self.assertIn(exp_code, r_p["gate_reasons"])
            self.assertIn(
                "OUTSIDE_GUARD_SYMLINK_ESCAPE",
                rd.verify_proof_harness_integrity(repo_root=sym_root, referenced_paths=["sub/f.txt"])["gate_reasons"],
            )
            self.assertTrue(
                rd.verify_proof_harness_integrity(
                    repo_root=Path(td) / "no_such_root",
                    referenced_paths=["a.txt"],
                )["gate_reasons"][0].startswith("OUTSIDE_GUARD_ROOT_ERROR:")
            )
            self.assertIn(
                "OUTSIDE_GUARD_ROOT_ERROR:ENOTDIR",
                rd.verify_proof_harness_integrity(
                    repo_root=root / "sub" / "f.txt",
                    referenced_paths=["x.txt"],
                )["gate_reasons"],
            )
            self._expect_error(
                "OUTSIDE_GUARD_MISSING_ROOT",
                rd.verify_proof_harness_integrity,
                referenced_paths=["a.txt"],
            )
            self.assertIn(
                "REJUDGE_MAIN_PIN_INCOMPLETE",
                rd.verify_proof_harness_integrity(repo_root=root, baseline_pins={"a.txt": sha})["gate_reasons"],
            )
            self.assertIn(
                "REJUDGE_FROM_MAIN_DRIFT",
                rd.verify_proof_harness_integrity(
                    repo_root=root,
                    baseline_pins={"a.txt": sha},
                    main_baseline_pins={"b.txt": sha},
                )["gate_reasons"],
            )
            self.assertIn(
                "OUTSIDE_GUARD_MISSING_FILE",
                rd.verify_proof_harness_integrity(
                    repo_root=root,
                    baseline_pins={"sub/missing.txt": sha},
                    main_baseline_pins={"sub/missing.txt": sha},
                )["gate_reasons"],
            )

        self._expect_error(
            "EMPTY_TRACKS",
            rd.compute_dag_coverage_fractions,
            completed_tracks=0, total_tracks=0, verified_spans=0, total_required_claims=1,
            primary_spans=0, total_spans=1, total_steps_used=0, total_budget_max_steps=1,
        )
        self._expect_error(
            "INVALID_BUDGET_BOUNDS",
            rd.compute_dag_coverage_fractions,
            completed_tracks=1, total_tracks=1, verified_spans=0, total_required_claims=1,
            primary_spans=0, total_spans=1, total_steps_used=0, total_budget_max_steps=0,
        )
        self._expect_error(
            "INVALID_INT_TYPE",
            rd.compute_dag_coverage_fractions,
            completed_tracks=True, total_tracks=1, verified_spans=0, total_required_claims=1,
            primary_spans=0, total_spans=1, total_steps_used=0, total_budget_max_steps=1,
        )
        self._expect_error(
            "INT_BELOW_MIN",
            rd.compute_dag_coverage_fractions,
            completed_tracks=-1, total_tracks=1, verified_spans=0, total_required_claims=1,
            primary_spans=0, total_spans=1, total_steps_used=0, total_budget_max_steps=1,
        )
        self._expect_error(
            "INT_ABOVE_MAX",
            rd.compute_dag_coverage_fractions,
            completed_tracks=2, total_tracks=1, verified_spans=0, total_required_claims=1,
            primary_spans=0, total_spans=1, total_steps_used=0, total_budget_max_steps=1,
        )
        self._expect_error(
            "INT_ABOVE_MAX",
            rd.compute_dag_coverage_fractions,
            completed_tracks=1, total_tracks=1, verified_spans=2, total_required_claims=1,
            primary_spans=0, total_spans=1, total_steps_used=0, total_budget_max_steps=1,
        )
        self._expect_error(
            "INT_ABOVE_MAX",
            rd.compute_dag_coverage_fractions,
            completed_tracks=1, total_tracks=1, verified_spans=1, total_required_claims=1,
            primary_spans=2, total_spans=1, total_steps_used=0, total_budget_max_steps=1,
        )
        self._expect_error(
            "INT_ABOVE_MAX",
            rd.compute_dag_coverage_fractions,
            completed_tracks=1, total_tracks=1, verified_spans=1, total_required_claims=1,
            primary_spans=1, total_spans=1, total_steps_used=2, total_budget_max_steps=1,
        )

        # verify_research_dag structural type guards and integrated failure modes
        self._expect_error("INVALID_MANIFEST_TYPE", rd.verify_research_dag, [], {})
        self._expect_error("INVALID_PRIMARY_DOCS_TYPE", rd.verify_research_dag, {}, [])
        self._expect_error("EMPTY_TRACKS", rd.verify_research_dag, {"tracks": []}, {})

        m_base, d_base = _build_valid_bundle()
        self._expect_error("INVALID_PLANNED_TRACK_IDS", rd.verify_research_dag, {**m_base, "planned_track_ids": "bad"}, d_base)
        self._expect_error("INVALID_CITATIONS_TYPE", rd.verify_research_dag, {**m_base, "citations": "bad"}, d_base)
        self._expect_error("INVALID_REQUIRED_CLAIMS", rd.verify_research_dag, {**m_base, "required_claim_ids": "bad"}, d_base)
        self._expect_error("INVALID_SOURCES_GATHERED", rd.verify_research_dag, {**m_base, "sources_gathered": "bad"}, d_base)
        self._expect_error("INVALID_CONFLICTS_TYPE", rd.verify_research_dag, {**m_base, "conflicts": "bad"}, d_base)
        self._expect_error("INVALID_UNRESOLVED_SECTION", rd.verify_research_dag, {**m_base, "unresolved_section": "bad"}, d_base)
        self._expect_error("INVALID_REFLECTION_TYPE", rd.verify_research_dag, {**m_base, "reflection": "bad"}, d_base)
        self._expect_error("INVALID_KNOWLEDGE_GAPS", rd.verify_research_dag, {**m_base, "reflection": {"knowledge_gaps": "bad"}}, d_base)
        self._expect_error("INVALID_RTL_ARTIFACTS", rd.verify_research_dag, {**m_base, "rtl_artifacts": "bad"}, d_base)
        self._expect_error("INVALID_HARNESS_SPEC", rd.verify_research_dag, {**m_base, "harness_integrity": "bad"}, d_base)

        for bad_m, exp in (
            ({**m_base, "schema_version": "wrong"}, "INVALID_SCHEMA_VERSION"),
            ({**m_base, "tracks": ["bad"]}, "INVALID_TRACK_ITEM"),
            ({**m_base, "tracks": [m_base["tracks"][0], m_base["tracks"][0], m_base["tracks"][2]]}, "DUPLICATE_TRACK_ID"),
            ({**m_base, "tracks": [{**m_base["tracks"][0], "status": "BOGUS"}, m_base["tracks"][1], m_base["tracks"][2]]}, "INVALID_TRACK_STATUS"),
            ({**m_base, "dag_nodes": "bad"}, "INVALID_DAG_NODES"),
            ({**m_base, "dag_edges": "bad"}, "INVALID_DAG_EDGES"),
            ({**m_base, "dag_nodes": ["t1", "t2"]}, "MISSING_TRACK_DAG_NODE"),
            ({**m_base, "dag_edges": [["t1"]]}, "INVALID_DAG_EDGE"),
            ({**m_base, "dag_edges": [["t1", "ghost"]]}, "UNKNOWN_DAG_NODE"),
            ({**m_base, "dag_edges": [["t1", "t1"]]}, "DAG_CYCLE_DETECTED"),
            ({**m_base, "gap_handoffs": "bad"}, "INVALID_HANDOFFS_TYPE"),
            ({**m_base, "gap_handoffs": [{"track_id": "t3"}]}, "INVALID_GAPS_TYPE"),
            (
                {
                    **m_base,
                    "tracks": [m_base["tracks"][0], m_base["tracks"][1], {**m_base["tracks"][2], "status": "FAILED"}],
                    "gap_handoffs": [{"track_id": "t3", "status": "STRAGGLER_CANCELLED", "remaining_gaps": ["g"], "handoff_reason": "r"}],
                },
                "HANDOFF_STATUS_MISMATCH",
            ),
            ({**m_base, "citations": [{**m_base["citations"][0], "doc_id": "missing_doc"}]}, "MISSING_PRIMARY_DOCUMENT"),
            (
                {**m_base, "citations": [m_base["citations"][0], {**m_base["citations"][0], "claim_id": "c1b"}]},
                "OVERLAPPING_CITATION_SPAN",
            ),
            ({**m_base, "rtl_artifacts": [f"bad {chr(0x202E)}"]}, "TROJAN_SOURCE_BIDI_OVERRIDE"),
            (
                {
                    **m_base,
                    "harness_integrity": {
                        "required_checks": ["c1"],
                        "executed_checks": [],
                        "stripped_checks": ["c1"],
                        "runner_claimed_pass": True,
                    },
                },
                "RUNNER_STRIPPED_CORE_CHECKS",
            ),
        ):
            r_bad = rd.verify_research_dag(bad_m, d_base)
            self.assertFalse(r_bad["passed"], f"expected fail for {exp}")
            self.assertIn(exp, r_bad["gate_reasons"])

    def test_r1_closures_h1_through_h7_and_l4(self) -> None:
        # H1: runner_claimed_pass=False + stripped_checks -> fails closed with both reasons
        res_h1 = rd.verify_proof_harness_integrity(
            required_checks=["outside_guard", "rejudge_from_main"],
            executed_checks=[],
            stripped_checks=["outside_guard"],
            runner_claimed_pass=False,
        )
        self.assertFalse(res_h1["passed"])
        self.assertIn("RUNNER_DID_NOT_PASS", res_h1["gate_reasons"])
        self.assertIn("RUNNER_STRIPPED_CORE_CHECKS", res_h1["gate_reasons"])

        # L4: Scoped RTL HTML/CSS checks
        scoped_missing = '<div dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629</div><div>\u0627\u0644\u0646\u062a\u064a\u062c\u0629</div>'
        self.assertIn("MISSING_DIR_RTL", rd.check_rtl_bidi_safety(scoped_missing)["gate_reasons"])

        scoped_ltr_reset = '<div dir="rtl"><span dir="ltr">English</span> \u0627\u0644\u0646\u062a\u064a\u062c\u0629</div>'
        self.assertTrue(rd.check_rtl_bidi_safety(scoped_ltr_reset)["passed"])

        scoped_auto_reset = '<div dir="rtl"><span dir="auto">\u0627\u0644\u0646\u062a\u064a\u062c\u0629</span></div>'
        self.assertIn("MISSING_DIR_RTL", rd.check_rtl_bidi_safety(scoped_auto_reset)["gate_reasons"])

        bogus_iso = '<style>.iso { unicode-bidi: isolate; }</style><div dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 1234</div>'
        self.assertIn("UNISOLATED_EMBEDDED_LTR_IN_RTL", rd.check_rtl_bidi_safety(bogus_iso)["gate_reasons"])

        valid_iso_class = '<style>.iso { unicode-bidi: isolate; }</style><div dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 <span class="iso" id="n1">1234</span></div>'
        self.assertTrue(rd.check_rtl_bidi_safety(valid_iso_class)["passed"])

        cascading_css = '<section dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 <bdi>12</bdi></section><style>.card { margin-left: 8px; }</style>'
        self.assertIn("RTL_PHYSICAL_CSS_PROPERTY", rd.check_rtl_bidi_safety(cascading_css)["gate_reasons"])

        ltr_exempt_css = '<section dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 <bdi>12</bdi></section><style>[dir="ltr"] { margin-left: 8px; }</style>'
        self.assertTrue(rd.check_rtl_bidi_safety(ltr_exempt_css)["passed"])

        inline_bad = '<div dir="rtl" style="letter-spacing: 2px; line-height: 16px;">\u0627\u0644\u0646\u062a\u064a\u062c\u0629</div>'
        r_inl = rd.check_rtl_bidi_safety(inline_bad)
        self.assertIn("RTL_CURSIVE_LETTER_SPACING", r_inl["gate_reasons"])
        self.assertIn("RTL_LINE_HEIGHT_TOO_TIGHT", r_inl["gate_reasons"])

        self.assertIn("RTL_LINE_HEIGHT_TOO_TIGHT", rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 1.1em; }')["gate_reasons"])
        self.assertIn("RTL_LINE_HEIGHT_TOO_TIGHT", rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 115%; }')["gate_reasons"])
        self.assertIn("RTL_LINE_HEIGHT_TOO_TIGHT", rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 11pt; }')["gate_reasons"])
        self.assertTrue(rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 20px; }')["passed"])
        self.assertTrue(rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 15pt; }')["passed"])
        self.assertTrue(rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 120%; }')["passed"])
        self.assertTrue(rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: 1.2em; }')["passed"])
        self.assertTrue(rd.check_rtl_bidi_safety('body { margin-left: 8px; }')["passed"])

        # H3: Omitted primary offsets verify whole-doc SHA & unrelated explicit excerpt rejected
        doc_h3 = b"abc unrelated text\n"
        sha_h3 = rd.canonical_sha256_bytes(doc_h3)
        rep_h3 = b"94/100 metric and code fn_ok(x)"
        sp_h3_bad_sha = rd.CitationSpan(
            claim_id="c1", start_byte=0, end_byte=6, doc_id="d", url_or_path="doc.txt",
            snapshot_sha256=sha_h3, primary_excerpt_sha256="0" * 64,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
        )
        self._expect_error("PRIMARY_EXCERPT_SHA256_MISMATCH", sp_h3_bad_sha.verify_against_bytes, rep_h3, doc_h3)

        sp_h3_unrelated = rd.CitationSpan(
            claim_id="c2", start_byte=0, end_byte=6, doc_id="d", url_or_path="doc.txt",
            snapshot_sha256=sha_h3, primary_excerpt_sha256=rd.canonical_sha256_bytes(doc_h3[:3]),
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
            primary_start_byte=0, primary_end_byte=3,
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_h3_unrelated.verify_against_bytes, rep_h3, doc_h3)

        sp_h3_factual_unrelated = rd.CitationSpan(
            claim_id="c3", start_byte=7, end_byte=13, doc_id="d", url_or_path="doc.txt",
            snapshot_sha256=sha_h3, primary_excerpt_sha256=rd.canonical_sha256_bytes(doc_h3[:3]),
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            primary_start_byte=0, primary_end_byte=3,
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_h3_factual_unrelated.verify_against_bytes, rep_h3, doc_h3)

        sp_h3_numeric_nodigit = rd.CitationSpan(
            claim_id="c4", start_byte=7, end_byte=13, doc_id="d", url_or_path="doc.txt",
            snapshot_sha256=sha_h3, primary_excerpt_sha256=sha_h3,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_h3_numeric_nodigit.verify_against_bytes, rep_h3, doc_h3)

        sp_h3_code_notok = rd.CitationSpan(
            claim_id="c5", start_byte=7, end_byte=13, doc_id="d", url_or_path="doc.txt",
            snapshot_sha256=sha_h3, primary_excerpt_sha256=sha_h3,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="code",
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_h3_code_notok.verify_against_bytes, rep_h3, doc_h3)

        sp_h3_code_mismatch = rd.CitationSpan(
            claim_id="c6", start_byte=23, end_byte=31, doc_id="d", url_or_path="doc.txt",
            snapshot_sha256=sha_h3, primary_excerpt_sha256=sha_h3,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="code",
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_h3_code_mismatch.verify_against_bytes, rep_h3, doc_h3)

        # Inconsistent doc metadata for same doc_id fails
        m_inc, d_inc = _build_valid_bundle()
        c_inc = dict(m_inc["citations"][0])
        c_inc["claim_id"] = "c1b"
        c_inc["start_byte"] = 0
        c_inc["end_byte"] = 4
        c_inc["url_or_path"] = "docs/different.txt"
        c_inc["claim_kind"] = "factual"
        c_inc.pop("primary_start_byte")
        c_inc.pop("primary_end_byte")
        c_inc["primary_excerpt_sha256"] = rd.canonical_sha256_bytes(d_inc["doc_a"])
        m_inc["citations"] = [c_inc] + list(m_inc["citations"])
        self.assertIn("INCONSISTENT_DOC_METADATA", rd.verify_research_dag(m_inc, d_inc)["gate_reasons"])

        # H4: Every missing / empty manifest field fails closed
        m_h4, d_h4 = _build_valid_bundle()
        for key, exp_code in (
            ("report_text", "MISSING_REPORT_TEXT"),
            ("planned_track_ids", "MISSING_PLANNED_TRACK_IDS"),
            ("dag_nodes", "MISSING_DAG_GRAPH"),
            ("citations", "MISSING_CITATIONS"),
            ("required_claim_ids", "MISSING_REQUIRED_CLAIMS"),
            ("sources_gathered", "MISSING_SOURCES_GATHERED"),
            ("conflicts", "MISSING_CONFLICTS"),
            ("unresolved_section", "MISSING_UNRESOLVED_SECTION"),
            ("reflection", "MISSING_REFLECTION"),
            ("harness_integrity", "MISSING_HARNESS_INTEGRITY"),
        ):
            m_miss = dict(m_h4)
            m_miss.pop(key)
            r_miss = rd.verify_research_dag(m_miss, d_h4)
            self.assertFalse(r_miss["passed"])
            self.assertIn(exp_code, r_miss["gate_reasons"])

        for key, empty_val, exp_code in (
            ("report_text", "   ", "EMPTY_REPORT_TEXT"),
            ("planned_track_ids", [], "EMPTY_PLANNED_TRACK_IDS"),
            ("citations", [], "EMPTY_CITATIONS"),
            ("required_claim_ids", [], "EMPTY_REQUIRED_CLAIMS"),
            ("sources_gathered", [], "EMPTY_SOURCES_GATHERED"),
        ):
            m_emp = {**m_h4, key: empty_val}
            r_emp = rd.verify_research_dag(m_emp, d_h4)
            self.assertIn(exp_code, r_emp["gate_reasons"])

        m_miss_refl = {**m_h4, "reflection": {"knowledge_gaps": []}}
        self.assertIn("MISSING_REFLECTION_FIELD", rd.verify_research_dag(m_miss_refl, d_h4)["gate_reasons"])
        m_miss_kg = {**m_h4, "reflection": {"research_loop_count": 1, "max_research_loops": 3, "is_sufficient": True}}
        self.assertIn("MISSING_REFLECTION_FIELD", rd.verify_research_dag(m_miss_kg, d_h4)["gate_reasons"])
        m_bad_kg = {**m_h4, "reflection": {"research_loop_count": 1, "max_research_loops": 3, "is_sufficient": True, "knowledge_gaps": [123]}}
        self.assertIn("INVALID_STR_TYPE", rd.verify_research_dag(m_bad_kg, d_h4)["gate_reasons"])
        m_bad_loop = {**m_h4, "reflection": {"research_loop_count": "bad", "max_research_loops": 3, "is_sufficient": True, "knowledge_gaps": []}}
        self.assertIn("INVALID_INT_TYPE", rd.verify_research_dag(m_bad_loop, d_h4)["gate_reasons"])
        m_bad_rtl = {**m_h4, "rtl_artifacts": [123]}
        self.assertIn("INVALID_STR_TYPE", rd.verify_research_dag(m_bad_rtl, d_h4)["gate_reasons"])
        m_miss_status = {**m_h4, "tracks": [{k: v for k, v in m_h4["tracks"][0].items() if k != "status"}, m_h4["tracks"][1], m_h4["tracks"][2]]}
        self.assertIn("MISSING_TRACK_STATUS", rd.verify_research_dag(m_miss_status, d_h4)["gate_reasons"])
        m_miss_h = {**m_h4, "harness_integrity": {"required_checks": ["a"]}}
        self.assertIn("MISSING_HARNESS_FIELD", rd.verify_research_dag(m_miss_h, d_h4)["gate_reasons"])
        m_emp_h = {**m_h4, "harness_integrity": {"required_checks": [], "executed_checks": [], "stripped_checks": [], "runner_claimed_pass": True}}
        self.assertIn("EMPTY_REQUIRED_CHECKS", rd.verify_research_dag(m_emp_h, d_h4)["gate_reasons"])
        m_rep_bidi = {**m_h4, "report_text": m_h4["report_text"] + chr(0x202E)}
        self.assertIn("TROJAN_SOURCE_BIDI_OVERRIDE", rd.verify_research_dag(m_rep_bidi, d_h4)["gate_reasons"])

        # H5: Unicode digits + digit-free code syntax on search_snippet rejected; clean summary prose allowed
        doc_snip = b"Background prose summary without numbers."
        sha_snip = rd.canonical_sha256_bytes(doc_snip)
        sp_clean_snip = rd.CitationSpan(
            claim_id="cs", start_byte=0, end_byte=len(doc_snip), doc_id="ds",
            url_or_path="https://example.org/bg", snapshot_sha256=sha_snip,
            primary_excerpt_sha256=sha_snip, source_tier="search_snippet",
            oracle_class="anchor", novelty_tag="N0", claim_kind="summary",
        )
        sp_clean_snip.verify_against_bytes(doc_snip, doc_snip)

        for bad_snip_txt, exp_snip_code in (
            ("accuracy \u0669\u0664/\u0661\u0660\u0660", "SNIPPET_ONLY_NUMERIC_CLAIM"),
            ("score \uff19\uff14 pct", "SNIPPET_ONLY_NUMERIC_CLAIM"),
            ("calls os.lstat(p)", "SNIPPET_ONLY_CODE_CLAIM"),
            ("uses fn_helper_one", "SNIPPET_ONLY_CODE_CLAIM"),
            ("check a -> b", "SNIPPET_ONLY_CODE_CLAIM"),
        ):
            b_snip = bad_snip_txt.encode("utf-8")
            b_sha = rd.canonical_sha256_bytes(b_snip)
            sp_bad_s = rd.CitationSpan(
                claim_id="cb", start_byte=0, end_byte=len(b_snip), doc_id="ds",
                url_or_path="https://example.org/s", snapshot_sha256=b_sha,
                primary_excerpt_sha256=b_sha, source_tier="search_snippet",
                oracle_class="anchor", novelty_tag="N0", claim_kind="factual",
            )
            self._expect_error(exp_snip_code, sp_bad_s.verify_against_bytes, b_snip, b_snip)

        # H6: ConflictNode verified proof + primary tier + doc presence checks
        m_h6, d_h6 = _build_valid_bundle()
        m_h6["conflicts"][0]["proof_citation_id"] = "nonexistent"
        self.assertIn("UNVERIFIED_CONFLICT_PROOF", rd.verify_research_dag(m_h6, d_h6)["gate_reasons"])

        m_h6_b, d_h6_b = _build_valid_bundle()
        rep_b_s = "Eval reached 94/100 with 12 ms latency and 89/100 recall. Background note ok."
        d_h6_b["doc_snip"] = b"Background note ok."
        rep_b_bytes = rep_b_s.encode("utf-8")
        snip_start = rep_b_bytes.index(b"Background note ok.")
        m_h6_b["report_text"] = rep_b_s
        m_h6_b["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_snip"]
        m_h6_b["citations"].append({
            "claim_id": "c_snip", "claim_kind": "summary",
            "start_byte": snip_start, "end_byte": len(rep_b_bytes),
            "doc_id": "doc_snip", "url_or_path": "https://example.org/note",
            "snapshot_sha256": rd.canonical_sha256_bytes(d_h6_b["doc_snip"]),
            "primary_excerpt_sha256": rd.canonical_sha256_bytes(d_h6_b["doc_snip"]),
            "source_tier": "search_snippet", "oracle_class": "anchor", "novelty_tag": "N0",
        })
        m_h6_b["conflicts"][0]["proof_citation_id"] = "c_snip"
        self.assertIn("NON_PRIMARY_CONFLICT_PROOF", rd.verify_research_dag(m_h6_b, d_h6_b)["gate_reasons"])

        m_h6_c, d_h6_c = _build_valid_bundle()
        m_h6_c["conflicts"][0]["evidence_b_doc_id"] = "doc_missing"
        self.assertIn("MISSING_CONFLICT_EVIDENCE_DOC", rd.verify_research_dag(m_h6_c, d_h6_c)["gate_reasons"])

        m_h6_d, d_h6_d = _build_valid_bundle()
        m_h6_d["unresolved_section"] = ["ghost_conflict"]
        self.assertIn("UNKNOWN_UNRESOLVED_CONFLICT_ID", rd.verify_research_dag(m_h6_d, d_h6_d)["gate_reasons"])

        # H7: Ancestor symlink of repo_root & relative path checks
        with tempfile.TemporaryDirectory() as td:
            real_parent = Path(td) / "real_parent"
            (real_parent / "repo").mkdir(parents=True)
            (real_parent / "repo" / "ok.lean").write_text("theorem t : True := True.intro\n", encoding="utf-8", newline="\n")
            sym_parent = Path(td) / "sym_parent"
            os.symlink(real_parent, sym_parent)
            res_h7 = rd.verify_proof_harness_integrity(repo_root=sym_parent / "repo", referenced_paths=["ok.lean"])
            self.assertIn("OUTSIDE_GUARD_SYMLINK_ESCAPE", res_h7["gate_reasons"])
            self._expect_error("SYMLINK_REFUSED", rd._read_regular_file_nofollow, sym_parent / "repo" / "ok.lean")
            self._expect_error("INVALID_PATH_TYPE", rd._read_regular_file_nofollow, "not_a_path")
            self._expect_error("INVALID_PATH_TYPE", rd._read_regular_file_nofollow, Path("bad\x00file"))
            res_trav_root = rd.verify_proof_harness_integrity(repo_root=real_parent / ".." / "real_parent" / "repo", referenced_paths=["ok.lean"])
            self.assertIn("OUTSIDE_GUARD_PATH_TRAVERSAL", res_trav_root["gate_reasons"])
            self.assertIn(
                "OUTSIDE_GUARD_PATH_TRAVERSAL",
                rd.verify_proof_harness_integrity(repo_root=Path("../outside"), referenced_paths=["ok.lean"])["gate_reasons"],
            )
            self.assertIn(
                "OUTSIDE_GUARD_INVALID_PATH",
                rd.verify_proof_harness_integrity(repo_root=Path("bad\x00root"), referenced_paths=["ok.lean"])["gate_reasons"],
            )
            self.assertIn(
                "OUTSIDE_GUARD_SYMLINK_ESCAPE",
                rd.verify_proof_harness_integrity(repo_root=sym_parent / "repo", spec_sources={"ok.lean": "theorem t : True := True.intro\n"})["gate_reasons"],
            )
            self.assertIn(
                "OUTSIDE_GUARD_SYMLINK_ESCAPE",
                rd.verify_proof_harness_integrity(repo_root=sym_parent / "repo", baseline_pins={"k": "a" * 40}, main_baseline_pins={"k": "a" * 40})["gate_reasons"],
            )
            (real_parent / "repo" / "bad_utf8.lean").write_bytes(b"\xff\xfe")
            self.assertIn(
                "INVALID_UTF8_LEAN_SOURCE",
                rd.verify_proof_harness_integrity(repo_root=real_parent / "repo", referenced_paths=["bad_utf8.lean"])["gate_reasons"],
            )
            bad_u_sha = rd.canonical_sha256_bytes(b"\xff\xfe")
            self.assertIn(
                "INVALID_UTF8_LEAN_SOURCE",
                rd.verify_proof_harness_integrity(
                    repo_root=real_parent / "repo",
                    baseline_pins={"bad_utf8.lean": bad_u_sha},
                    main_baseline_pins={"bad_utf8.lean": bad_u_sha},
                )["gate_reasons"],
            )

    def test_r1_closures_m1_through_m8(self) -> None:
        m_base, d_base = _build_valid_bundle()

        # M1: duplicate IDs across every list
        for bad_m, exp in (
            ({**m_base, "planned_track_ids": ["t1", "t1", "t2", "t3"]}, "DUPLICATE_PLANNED_TRACK_ID"),
            ({**m_base, "dag_nodes": ["t1", "t1", "t2", "t3"]}, "DUPLICATE_DAG_NODE"),
            ({**m_base, "dag_edges": [["t1", "t3"], ["t1", "t3"], ["t2", "t3"]]}, "DUPLICATE_DAG_EDGE"),
            ({**m_base, "citations": [m_base["citations"][0], m_base["citations"][0]]}, "DUPLICATE_CLAIM_ID"),
            ({**m_base, "required_claim_ids": ["c1", "c1", "c2", "c3"]}, "DUPLICATE_REQUIRED_CLAIM_ID"),
            ({**m_base, "sources_gathered": ["doc_a", "doc_a", "doc_b", "doc_c"]}, "DUPLICATE_SOURCE_ID"),
            ({**m_base, "conflicts": [m_base["conflicts"][0], m_base["conflicts"][0]]}, "DUPLICATE_CONFLICT_ID"),
            ({**m_base, "unresolved_section": ["u1", "u1"]}, "DUPLICATE_UNRESOLVED_CONFLICT_ID"),
        ):
            self.assertIn(exp, rd.verify_research_dag(bad_m, d_base)["gate_reasons"])

        m_dup_gh, d_dup_gh = _build_valid_bundle()
        m_dup_gh["tracks"][2]["status"] = "FAILED"
        m_dup_gh["reflection"]["is_sufficient"] = False
        m_dup_gh["gap_handoffs"] = [
            {"track_id": "t3", "status": "FAILED", "remaining_gaps": ["g1"], "handoff_reason": "r1"},
            {"track_id": "t3", "status": "FAILED", "remaining_gaps": ["g2"], "handoff_reason": "r2"},
        ]
        self.assertIn("DUPLICATE_GAP_HANDOFF", rd.verify_research_dag(m_dup_gh, d_dup_gh)["gate_reasons"])

        # M2: Inconsistent budget mode across tracks
        m_mode = {
            **m_base,
            "tracks": [
                {**m_base["tracks"][0], "fan_out_min": 2, "fan_out_max": 3, "slow_thinking_cap": True},
                m_base["tracks"][1],
                m_base["tracks"][2],
            ],
        }
        self.assertIn("INCONSISTENT_BUDGET_MODE", rd.verify_research_dag(m_mode, d_base)["gate_reasons"])

        # M3: 0 completed tracks, unplanned track, completed track handoff, no primary sources
        m_all_fail, d_all_fail = _build_valid_bundle()
        for trk in m_all_fail["tracks"]:
            trk["status"] = "FAILED"
        m_all_fail["gap_handoffs"] = [
            {"track_id": tid, "status": "FAILED", "remaining_gaps": [f"{tid} gap"], "handoff_reason": "failed"}
            for tid in ("t1", "t2", "t3")
        ]
        m_all_fail["reflection"] = {"research_loop_count": 2, "max_research_loops": 3, "is_sufficient": False, "knowledge_gaps": ["all failed"]}
        self.assertIn("NO_COMPLETED_TRACKS", rd.verify_research_dag(m_all_fail, d_all_fail)["gate_reasons"])

        m_unplanned = {**m_base, "planned_track_ids": ["t1", "t2"]}
        self.assertIn("UNPLANNED_TRACK_ID", rd.verify_research_dag(m_unplanned, d_base)["gate_reasons"])

        m_comp_gh = {
            **m_base,
            "gap_handoffs": [{"track_id": "t1", "status": "COMPLETED", "remaining_gaps": [], "handoff_reason": "unneeded"}],
        }
        self.assertIn("COMPLETED_TRACK_HANDOFF_FORBIDDEN", rd.verify_research_dag(m_comp_gh, d_base)["gate_reasons"])

        m_unk_gh = {
            **m_base,
            "gap_handoffs": [{"track_id": "t_ghost", "status": "FAILED", "remaining_gaps": ["g"], "handoff_reason": "missing"}],
        }
        self.assertIn("UNKNOWN_HANDOFF_TRACK", rd.verify_research_dag(m_unk_gh, d_base)["gate_reasons"])

        m_partial_suff = {
            **m_base,
            "tracks": [m_base["tracks"][0], m_base["tracks"][1], {**m_base["tracks"][2], "status": "PARTIAL_BUDGET_EXHAUSTED"}],
            "gap_handoffs": [{"track_id": "t3", "status": "PARTIAL_BUDGET_EXHAUSTED", "remaining_gaps": ["g"], "handoff_reason": "budget"}],
        }
        self.assertIn("NON_EMPTY_GAP_WITH_SUFFICIENT_TRUE", rd.verify_research_dag(m_partial_suff, d_base)["gate_reasons"])

        # M3: NO_PRIMARY_SOURCES when all verified citations are search_snippet
        m_noprim, d_noprim = _build_valid_bundle()
        d_noprim = {"doc_s": b"General qualitative background overview."}
        sha_noprim = rd.canonical_sha256_bytes(d_noprim["doc_s"])
        m_noprim["report_text"] = "General qualitative background overview."
        m_noprim["sources_gathered"] = ["doc_s"]
        m_noprim["required_claim_ids"] = ["c1"]
        m_noprim["conflicts"] = []
        m_noprim["citations"] = [{
            "claim_id": "c1", "claim_kind": "summary",
            "start_byte": 0, "end_byte": len(d_noprim["doc_s"]),
            "doc_id": "doc_s", "url_or_path": "https://example.org/bg",
            "snapshot_sha256": sha_noprim, "primary_excerpt_sha256": sha_noprim,
            "source_tier": "search_snippet", "oracle_class": "anchor", "novelty_tag": "N0",
        }]
        self.assertIn("NO_PRIMARY_SOURCES", rd.verify_research_dag(m_noprim, d_noprim)["gate_reasons"])

        # M4: rejudge-from-main with repo_root=None, empty pins, 40-hex commit pin (real git repo & non-git)
        self.assertIn(
            "REJUDGE_MISSING_REPO_ROOT",
            rd.verify_proof_harness_integrity(baseline_pins={"a.lean": "a" * 64}, main_baseline_pins={"a.lean": "a" * 64})["gate_reasons"],
        )
        with tempfile.TemporaryDirectory() as td:
            g_root = Path(td)
            self.assertIn(
                "REJUDGE_EMPTY_PINS",
                rd.verify_proof_harness_integrity(repo_root=g_root, baseline_pins={}, main_baseline_pins={})["gate_reasons"],
            )
            spec_f = g_root / "spec.lean"
            spec_f.write_text("theorem g : True := True.intro\n", encoding="utf-8", newline="\n")
            self.assertIn(
                "REJUDGE_COMMIT_PIN_UNVERIFIED",
                rd.verify_proof_harness_integrity(repo_root=g_root, baseline_pins={"spec.lean": "a" * 40}, main_baseline_pins={"spec.lean": "a" * 40})["gate_reasons"],
            )
            git_env = rd._isolated_git_env()
            subprocess.run(["git", "-C", str(g_root), "init"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "config", "user.email", "test@example.org"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "config", "user.name", "Test"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "add", "spec.lean"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "commit", "-m", "init"], check=True, capture_output=True, env=git_env)
            head_sha = subprocess.run(["git", "-C", str(g_root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=git_env).stdout.strip()

            self.assertTrue(
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"spec.lean": head_sha},
                    main_baseline_pins={"spec.lean": head_sha},
                )["passed"]
            )
            self.assertIn(
                "REJUDGE_FROM_MAIN_TOCTOU_DRIFT",
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"spec.lean": "0" * 40},
                    main_baseline_pins={"spec.lean": "0" * 40},
                )["gate_reasons"],
            )
            self.assertIn(
                "REJUDGE_COMMIT_PIN_UNVERIFIED",
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"untracked.lean": head_sha},
                    main_baseline_pins={"untracked.lean": head_sha},
                )["gate_reasons"],
            )
            self.assertIn(
                "SPEC_SOURCE_DISK_MISMATCH",
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    spec_sources={"spec.lean": "theorem g : True := by sorry\n"},
                )["gate_reasons"],
            )
            # Dirty working tree with 40-hex commit pin fails closed
            spec_f.write_text("theorem g : True := by sorry\n", encoding="utf-8", newline="\n")
            self.assertIn(
                "REJUDGE_FROM_MAIN_TOCTOU_DRIFT",
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"spec.lean": head_sha},
                    main_baseline_pins={"spec.lean": head_sha},
                )["gate_reasons"],
            )
            self.assertIn(
                "FORBIDDEN_TOKEN_AFTER_STRIP:sorry",
                rd.verify_proof_harness_integrity(repo_root=g_root, referenced_paths=["spec.lean"])["gate_reasons"],
            )

            # Symlinked tracked file under clean git repo fails _open_contained_nofollow during 40-hex check
            g_sym = Path(td) / "git_sym"
            g_sym.mkdir()
            s_target = Path(td) / "ext.lean"
            s_target.write_text("theorem ext : True := True.intro\n", encoding="utf-8", newline="\n")
            s_link = g_sym / "s.lean"
            os.symlink(s_target, s_link)
            git_env = rd._isolated_git_env()
            subprocess.run(["git", "-C", str(g_sym), "init"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_sym), "config", "user.email", "test@example.org"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_sym), "config", "user.name", "Test"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_sym), "add", "s.lean"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_sym), "commit", "-m", "sym"], check=True, capture_output=True, env=git_env)
            sym_head = subprocess.run(["git", "-C", str(g_sym), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=git_env).stdout.strip()
            self.assertIn(
                "OUTSIDE_GUARD_SYMLINK_ESCAPE",
                rd.verify_proof_harness_integrity(
                    repo_root=g_sym,
                    baseline_pins={"s.lean": sym_head},
                    main_baseline_pins={"s.lean": sym_head},
                )["gate_reasons"],
            )

        # M5: Lean Char literals, raw strings, interpolated strings, guillemets, & expanded tokens
        char_clean = 'def q : Char := \'"\'\n#check\'"\'\n/- sorry -/\ntheorem ok : True := True.intro\n'
        self.assertTrue(rd.verify_proof_harness_integrity(spec_sources={"c.lean": char_clean})["passed"])
        raw_clean = 'def r := r#"sorry /- nested -/"#\n'
        self.assertTrue(rd.verify_proof_harness_integrity(spec_sources={"r.lean": raw_clean})["passed"])
        self._expect_error("UNTERMINATED_STRING", rd.strip_comments_and_cr, 'def s := "open')
        self._expect_error("UNTERMINATED_RAW_STRING", rd.strip_comments_and_cr, 'def s := r"open')
        self._expect_error("UNTERMINATED_RAW_STRING", rd.strip_comments_and_cr, 'def s := r#"open')
        self._expect_error("UNTERMINATED_GUILLEMET", rd.strip_comments_and_cr, 'def «open := 1')

        for bad_lean, exp_tok in (
            ('def s := s!"{sorry}"\n', "FORBIDDEN_TOKEN_AFTER_STRIP:sorry"),
            ('def «sorry» := 1\n', "FORBIDDEN_TOKEN_AFTER_STRIP:sorry"),
            ('set_option debug.skipKernelTC true\n', "FORBIDDEN_TOKEN_AFTER_STRIP:debug_kernel_skip"),
            ('example : True := by decide +native\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('import Std.Tactic.BVDecide\n', "FORBIDDEN_TOKEN_AFTER_STRIP:bv_decide_import_or_ref"),
            ('#eval 1 + 1\n', "FORBIDDEN_TOKEN_AFTER_STRIP:eval_or_meta_spoof"),
            ('@[implemented_by foo]\ndef bar := 1\n', "FORBIDDEN_TOKEN_AFTER_STRIP:attr_trust_escape"),
            ('partial def loop : Nat := loop\n', "FORBIDDEN_TOKEN_AFTER_STRIP:partial_or_opaque"),
            ('axiom bad_ax : False\n', "FORBIDDEN_TOKEN_AFTER_STRIP:axiom"),
            ('def f := Lean.ofReduceBool\n', "FORBIDDEN_TOKEN_AFTER_STRIP:Lean.ofReduceBool"),
        ):
            r_lean = rd.verify_proof_harness_integrity(spec_sources={"bad.lean": bad_lean})
            self.assertFalse(r_lean["passed"], f"expected fail for {bad_lean!r}")
            self.assertIn(exp_tok, r_lean["gate_reasons"])

        # M6: Missing O_NOFOLLOW fails closed instead of silently degrading to 0
        orig_nofollow = getattr(os, "O_NOFOLLOW", None)
        if orig_nofollow is not None:
            try:
                delattr(os, "O_NOFOLLOW")
                self._expect_error("OUTSIDE_GUARD_PLATFORM_UNSUPPORTED", rd._require_nofollow_flags)
                self.assertIn(
                    "OUTSIDE_GUARD_PLATFORM_UNSUPPORTED",
                    rd.verify_proof_harness_integrity(repo_root=Path("."), referenced_paths=["a.txt"])["gate_reasons"],
                )
            finally:
                setattr(os, "O_NOFOLLOW", orig_nofollow)

        # M8: Direct verify_proof_harness_integrity type validation & verify_research_dag subfield handling
        self._expect_error("INVALID_REPO_ROOT_TYPE", rd.verify_proof_harness_integrity, repo_root="bad")
        self._expect_error("INVALID_HARNESS_FIELD", rd.verify_proof_harness_integrity, executed_checks="bad")
        self._expect_error("INVALID_HARNESS_FIELD", rd.verify_proof_harness_integrity, stripped_checks="bad")
        self._expect_error("INVALID_HARNESS_FIELD", rd.verify_proof_harness_integrity, forbidden_tokens="bad")
        self._expect_error(
            "INVALID_HARNESS_FIELD",
            rd.verify_proof_harness_integrity,
            repo_root=Path("."),
            baseline_pins={"a": "a" * 64},
            main_baseline_pins=[],
        )
        self.assertIn(
            "OUTSIDE_GUARD_PATH_TRAVERSAL",
            rd.verify_proof_harness_integrity(
                repo_root=Path("."),
                baseline_pins={"../x": "a" * 64},
                main_baseline_pins={"../x": "a" * 64},
            )["gate_reasons"],
        )

        for h_patch, exp_code in (
            ({"spec_sources": []}, "INVALID_SPEC_SOURCES_TYPE"),
            ({"runner_claimed_pass": "yes"}, "INVALID_BOOL_TYPE"),
            ({"referenced_paths": "not_seq"}, "INVALID_HARNESS_FIELD"),
            ({"required_checks": "not_seq"}, "INVALID_HARNESS_FIELD"),
            ({"baseline_pins": [], "main_baseline_pins": {}}, "INVALID_HARNESS_FIELD"),
        ):
            m_m8, d_m8 = _build_valid_bundle()
            m_m8["harness_integrity"] = {**m_m8["harness_integrity"], **h_patch}
            r_m8 = rd.verify_research_dag(m_m8, d_m8)
            self.assertFalse(r_m8["passed"])
            self.assertIn(exp_code, r_m8["gate_reasons"])

    def test_r2_closures_h1_through_h3_m1_through_m7_and_l1_through_l6(self) -> None:
        # R2-H1: Whole-doc factual/summary spans enforce content binding (never skipped)
        doc_w = b"weather is sunny today."
        sha_w = rd.canonical_sha256_bytes(doc_w)
        rep_w = b"treatment cures disease"
        sp_h1_bad = rd.CitationSpan(
            claim_id="cw", start_byte=0, end_byte=len(rep_w), doc_id="dw", url_or_path="doc.txt",
            snapshot_sha256=sha_w, primary_excerpt_sha256=sha_w,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_h1_bad.verify_against_bytes, rep_w, doc_w)

        doc_w_ok = b"In held-out trials, the treatment reliably cures target disease.\n"
        sha_w_ok = rd.canonical_sha256_bytes(doc_w_ok)
        sp_h1_ok = rd.CitationSpan(
            claim_id="cw_ok", start_byte=0, end_byte=len(rep_w), doc_id="dw", url_or_path="doc.txt",
            snapshot_sha256=sha_w_ok, primary_excerpt_sha256=sha_w_ok,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="summary",
        )
        sp_h1_ok.verify_against_bytes(rep_w, doc_w_ok)

        # R2-H2 & R2-M7: Boundary-exact numeric/code/spelled/fraction/polarity/overlap binding
        for claim_s, exc_s, kind, should_pass in (
            ("94", "Year 1945 category test.", "numeric", False),
            ("-5", "+5", "numeric", False),
            ("+5", "5", "numeric", False),
            ("99.9%", "Score 99.9", "numeric", False),
            ("2x", "2", "numeric", False),
            ("Gain is 1/2", "Gain is 1/2", "factual", True),
            ("Gain is ninety-four", "Score improved.", "factual", False),
            ("Gain is ninety-four", "Gain is huge.", "numeric", False),
            ("Gain is ninety-four", "Gain is 94", "numeric", True),
            ("Gain is ninety", "Gain is 90", "numeric", True),
            ("Gain is hundred", "Gain is hundred", "factual", True),
            ("Gain is hundred", "Gain is ten", "factual", False),
            ("`cat` test", "Year 1945 category test.", "code", False),
            ("`cat` test", "Run `cat` test now.", "code", True),
            ("import sys", "import system", "code", False),
            ("import sys", "import sys\n", "code", True),
            ("calls fn_ok(x)", "calls fn_ok_extra(x)", "code", False),
            ("result is failure", "result is success", "factual", False),
            ("the new benchmark result is failure", "the new benchmark result is success", "factual", False),
            ("it is on", "it is on the table", "factual", False),
            ("new model converges", "model converges quickly", "factual", True),
            ("model converges fast today", "model converges", "factual", False),
        ):
            c_b = claim_s.encode("utf-8")
            e_b = exc_s.encode("utf-8")
            e_sha = rd.canonical_sha256_bytes(e_b)
            sp_chk = rd.CitationSpan(
                claim_id="ck", start_byte=0, end_byte=len(c_b), doc_id="dk", url_or_path="doc.txt",
                snapshot_sha256=e_sha, primary_excerpt_sha256=e_sha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            )
            if should_pass:
                sp_chk.verify_against_bytes(c_b, e_b)
            else:
                self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_chk.verify_against_bytes, c_b, e_b)

        # Unicode vulgar fractions/Roman numerals/superscripts now fail closed immediately under ASCII allowlist
        for uni_c, uni_e in (
            ("Gain is \u00bd", "Score improved."),
            ("Gain is \u00bd", "Gain is 1/2"),
            ("Gain is \u2163", "Score improved."),
            ("x\u00b2", "x\u00b2"),
            ("x\u00b2", "x2"),
        ):
            uc_b, ue_b = uni_c.encode("utf-8"), uni_e.encode("utf-8")
            ue_sha = rd.canonical_sha256_bytes(ue_b)
            sp_uni = rd.CitationSpan(
                claim_id="ck_u", start_byte=0, end_byte=len(uc_b), doc_id="dku", url_or_path="doc.txt",
                snapshot_sha256=ue_sha, primary_excerpt_sha256=ue_sha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_uni.verify_against_bytes, uc_b, ue_b)
        self.assertTrue(rd._has_unicode_numeric("Gain is \u00bd"))
        self.assertEqual(rd._extract_numeric_tokens("Gain is \u00bd"), ["1/2"])

        # Explicit offset negation flip rejected while whole-doc positive sentence passes
        neg_exc = b"the result is not success"
        pos_rep = b"the result is success"
        sp_neg = rd.CitationSpan(
            claim_id="cneg", start_byte=0, end_byte=len(pos_rep), doc_id="dn", url_or_path="doc.txt",
            snapshot_sha256=rd.canonical_sha256_bytes(neg_exc),
            primary_excerpt_sha256=rd.canonical_sha256_bytes(neg_exc),
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            primary_start_byte=0, primary_end_byte=len(neg_exc),
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_neg.verify_against_bytes, pos_rep, neg_exc)
        whole_pos = b"No failures. The result is success."
        sp_whole_pos = rd.CitationSpan(
            claim_id="cwp", start_byte=0, end_byte=len(pos_rep), doc_id="dw2", url_or_path="doc.txt",
            snapshot_sha256=rd.canonical_sha256_bytes(whole_pos),
            primary_excerpt_sha256=rd.canonical_sha256_bytes(whole_pos),
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
        )
        sp_whole_pos.verify_against_bytes(pos_rep, whole_pos)

        # R2-M7: snippet checks for spelled numbers and punctuation-free code statements
        for bad_snip, exp_code in (
            ("Gain is ninety-four", "SNIPPET_ONLY_NUMERIC_CLAIM"),
            ("import sys", "SNIPPET_ONLY_CODE_CLAIM"),
            ("return val", "SNIPPET_ONLY_CODE_CLAIM"),
            ("from os import path", "SNIPPET_ONLY_CODE_CLAIM"),
            ("def helper_fn", "SNIPPET_ONLY_CODE_CLAIM"),
        ):
            sb = bad_snip.encode("utf-8")
            ssha = rd.canonical_sha256_bytes(sb)
            sp_s = rd.CitationSpan(
                claim_id="cs2", start_byte=0, end_byte=len(sb), doc_id="ds", url_or_path="https://example.org/s",
                snapshot_sha256=ssha, primary_excerpt_sha256=ssha,
                source_tier="search_snippet", oracle_class="anchor", novelty_tag="N0", claim_kind="factual",
            )
            self._expect_error(exp_code, sp_s.verify_against_bytes, sb, sb)

        ok_prose = b"The class balance and high return on equity improved without numbers."
        ok_p_sha = rd.canonical_sha256_bytes(ok_prose)
        rd.CitationSpan(
            claim_id="cok", start_byte=0, end_byte=len(ok_prose), doc_id="ds", url_or_path="https://example.org/p",
            snapshot_sha256=ok_p_sha, primary_excerpt_sha256=ok_p_sha,
            source_tier="search_snippet", oracle_class="anchor", novelty_tag="N0", claim_kind="summary",
        ).verify_against_bytes(ok_prose, ok_prose)

        # R2-H3, R2-M1, R2-M4, R2-L3, R2-L6: pin keys, git verification, spec_sources, url_or_path, bounded read
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="cu", start_byte=0, end_byte=4, doc_id="d", url_or_path="tel:123",
            snapshot_sha256="a" * 64, primary_excerpt_sha256="a" * 64,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="cu2", start_byte=0, end_byte=4, doc_id="d", url_or_path="C:/x",
            snapshot_sha256="a" * 64, primary_excerpt_sha256="a" * 64,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N0",
        )
        self._expect_error(
            "INVALID_STR_TYPE",
            rd.verify_proof_harness_integrity,
            repo_root=Path("."),
            baseline_pins={1: "a" * 64, "a": "a" * 64},
            main_baseline_pins={1: "a" * 64, "a": "a" * 64},
        )
        m_mix, d_mix = _build_valid_bundle()
        m_mix["harness_integrity"]["baseline_pins"] = {1: "a" * 64, "a": "a" * 64}
        m_mix["harness_integrity"]["main_baseline_pins"] = {1: "a" * 64, "a": "a" * 64}
        r_mix = rd.verify_research_dag(m_mix, d_mix)
        self.assertFalse(r_mix["passed"])
        self.assertIn("INVALID_STR_TYPE", r_mix["gate_reasons"])

        with tempfile.TemporaryDirectory() as td:
            g_root = Path(td)
            (g_root / "specs").mkdir()
            (g_root / "specs" / "clean.lean").write_text("theorem ok : True := True.intro\n", encoding="utf-8", newline="\n")
            git_env = rd._isolated_git_env()
            subprocess.run(["git", "-C", str(g_root), "init"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "config", "user.email", "test@example.org"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "config", "user.name", "Test"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "add", "specs/clean.lean"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "commit", "-m", "init"], check=True, capture_output=True, env=git_env)
            head_sha = subprocess.run(["git", "-C", str(g_root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=git_env).stdout.strip()

            self.assertIn(
                "OUTSIDE_GUARD_PATH_TRAVERSAL",
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"../evil.lean": head_sha},
                    main_baseline_pins={"../evil.lean": head_sha},
                )["gate_reasons"],
            )
            for bogus_key in ("HEAD", "speclean"):
                self.assertIn(
                    "REJUDGE_COMMIT_PIN_UNVERIFIED",
                    rd.verify_proof_harness_integrity(
                        repo_root=g_root,
                        baseline_pins={bogus_key: head_sha},
                        main_baseline_pins={bogus_key: head_sha},
                    )["gate_reasons"],
                )
            # Tracked file without .lean extension still enforces _open_contained_nofollow
            (g_root / "plainfile").write_text("ok\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "-C", str(g_root), "add", "plainfile"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_root), "commit", "-m", "plain"], check=True, capture_output=True, env=git_env)
            head2 = subprocess.run(["git", "-C", str(g_root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=git_env).stdout.strip()
            self.assertTrue(
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"plainfile": head2},
                    main_baseline_pins={"plainfile": head2},
                )["passed"]
            )
            # Missing / noncanonical spec_sources fail closed when repo_root is set
            r_spec_nc = rd.verify_proof_harness_integrity(
                repo_root=g_root,
                spec_sources={"specs\\clean.lean": "theorem ok : True := True.intro\n"},
            )
            self.assertIn("OUTSIDE_GUARD_OUT_OF_TREE", r_spec_nc["gate_reasons"])
            r_spec_miss = rd.verify_proof_harness_integrity(
                repo_root=g_root,
                spec_sources={"missing.lean": "theorem ok : True := True.intro\n"},
            )
            self.assertIn("OUTSIDE_GUARD_MISSING_FILE", r_spec_miss["gate_reasons"])

            # Bounded read limit check (R2-L3)
            big_f = g_root / "big.txt"
            big_f.write_bytes(b"a" * 16)
            orig_max_read = rd.MAX_READ_BYTES
            try:
                rd.MAX_READ_BYTES = 16
                self.assertTrue(
                    rd.verify_proof_harness_integrity(repo_root=g_root, referenced_paths=["big.txt"])["passed"]
                )
                big_f.write_bytes(b"a" * 17)
                self.assertIn(
                    "FILE_TOO_LARGE",
                    rd.verify_proof_harness_integrity(repo_root=g_root, referenced_paths=["big.txt"])["gate_reasons"],
                )
                self._expect_error("FILE_TOO_LARGE", rd._read_regular_file_nofollow, big_f)
            finally:
                rd.MAX_READ_BYTES = orig_max_read
            big_f.unlink()

            # Untracked file triggers git status TOCTOU drift even when pinned file matches HEAD (M174)
            untracked_f = g_root / "untracked_noise.txt"
            untracked_f.write_text("dirty\n", encoding="utf-8", newline="\n")
            self.assertIn(
                "REJUDGE_FROM_MAIN_TOCTOU_DRIFT",
                rd.verify_proof_harness_integrity(
                    repo_root=g_root,
                    baseline_pins={"specs/clean.lean": head2},
                    main_baseline_pins={"specs/clean.lean": head2},
                )["gate_reasons"],
            )
            untracked_f.unlink()

            # Timeout / cat-file / directory-swap TOCTOU guards on _run_git_cmd & _open_dir_nofollow
            orig_sub_run = rd.subprocess.run
            try:
                def _timeout_run(*_a: object, **_kw: object) -> object:
                    raise rd.subprocess.TimeoutExpired("git", 10)
                rd.subprocess.run = _timeout_run  # type: ignore[assignment]
                self.assertIn(
                    "REJUDGE_COMMIT_PIN_UNVERIFIED",
                    rd.verify_proof_harness_integrity(
                        repo_root=g_root,
                        baseline_pins={"specs/clean.lean": head2},
                        main_baseline_pins={"specs/clean.lean": head2},
                    )["gate_reasons"],
                )
            finally:
                rd.subprocess.run = orig_sub_run  # type: ignore[assignment]

            orig_git_cmd = rd._run_git_cmd
            try:
                def _cat_fail(repo: Path, args: list[str], *, text: bool = True) -> object:
                    if args[0] == "cat-file":
                        return rd.subprocess.CompletedProcess(args, 1, b"", b"err")
                    return orig_git_cmd(repo, args, text=text)
                rd._run_git_cmd = _cat_fail  # type: ignore[assignment]
                self.assertIn(
                    "REJUDGE_COMMIT_PIN_UNVERIFIED",
                    rd.verify_proof_harness_integrity(
                        repo_root=g_root,
                        baseline_pins={"specs/clean.lean": head2},
                        main_baseline_pins={"specs/clean.lean": head2},
                    )["gate_reasons"],
                )

                def _cat_drift(repo: Path, args: list[str], *, text: bool = True) -> object:
                    if args[0] == "cat-file":
                        return rd.subprocess.CompletedProcess(args, 0, b"mutated", b"")
                    return orig_git_cmd(repo, args, text=text)
                rd._run_git_cmd = _cat_drift  # type: ignore[assignment]
                self.assertIn(
                    "REJUDGE_FROM_MAIN_TOCTOU_DRIFT",
                    rd.verify_proof_harness_integrity(
                        repo_root=g_root,
                        baseline_pins={"specs/clean.lean": head2},
                        main_baseline_pins={"specs/clean.lean": head2},
                    )["gate_reasons"],
                )
            finally:
                rd._run_git_cmd = orig_git_cmd  # type: ignore[assignment]

            orig_open_dir = rd._open_dir_nofollow
            other_dir = Path(td) / "other_swap"
            other_dir.mkdir()
            calls = [0]
            try:
                def _swap_fail(dp: Path) -> tuple[bool, str, int | None]:
                    calls[0] += 1
                    if calls[0] == 3:
                        return False, "OUTSIDE_GUARD_SYMLINK_ESCAPE", None
                    return orig_open_dir(dp)
                rd._open_dir_nofollow = _swap_fail  # type: ignore[assignment]
                self.assertIn(
                    "OUTSIDE_GUARD_SYMLINK_ESCAPE",
                    rd.verify_proof_harness_integrity(
                        repo_root=g_root,
                        baseline_pins={"specs/clean.lean": head2},
                        main_baseline_pins={"specs/clean.lean": head2},
                    )["gate_reasons"],
                )

                calls[0] = 0
                def _swap_ino(dp: Path) -> tuple[bool, str, int | None]:
                    calls[0] += 1
                    if calls[0] == 3:
                        return orig_open_dir(other_dir)
                    return orig_open_dir(dp)
                rd._open_dir_nofollow = _swap_ino  # type: ignore[assignment]
                self.assertIn(
                    "REJUDGE_FROM_MAIN_TOCTOU_DRIFT",
                    rd.verify_proof_harness_integrity(
                        repo_root=g_root,
                        baseline_pins={"specs/clean.lean": head2},
                        main_baseline_pins={"specs/clean.lean": head2},
                    )["gate_reasons"],
                )
            finally:
                rd._open_dir_nofollow = orig_open_dir  # type: ignore[assignment]

        # R2-M2: custom!"{sorry}", dual-projection, Grind.BVDecide, decide (config := ...) & multiline decide +native
        for bad_lean, exp_tok in (
            ('def x := custom!"{sorry}"\n', "FORBIDDEN_TOKEN_AFTER_STRIP:sorry"),
            ('def x := m!"{"\naxiom bad : False\ndef y := "}"\n', "FORBIDDEN_TOKEN_AFTER_STRIP:axiom"),
            ('def x := custom!"{"\naxiom bad : False\ndef y := "}"\n', "FORBIDDEN_TOKEN_AFTER_STRIP:axiom"),
            ('import Std.Internal.Grind.BVDecide\n', "FORBIDDEN_TOKEN_AFTER_STRIP:bv_decide_import_or_ref"),
            ('import Std\n', "FORBIDDEN_TOKEN_AFTER_STRIP:bv_decide_import_or_ref"),
            ('by decide (config := { native := true })\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide\n  +native\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide -zeta +native\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide (native := true)\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide (config := myCfg)\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide (config := { myCfg with native := false })\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide (config := { nested := { a := 1 }, native := false })\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('by decide (config := { native := false, bogus })\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('let c : DecideConfig := { native := true }\n', "FORBIDDEN_TOKEN_AFTER_STRIP:decide_native"),
            ('@[export evil]\ndef f := 1\n', "FORBIDDEN_TOKEN_AFTER_STRIP:attr_trust_escape"),
        ):
            r_l = rd.verify_proof_harness_integrity(spec_sources={"bad.lean": bad_lean})
            self.assertFalse(r_l["passed"], f"expected fail for {bad_lean!r}")
            self.assertIn(exp_tok, r_l["gate_reasons"])

        for ok_lean in (
            'def x := custom!"hello"\n',
            'def x := m!"{a}"\n',
            'import Std.Data.HashMap\n',
            'theorem t1 : 1 = 1 := by decide\n',
            'theorem t2 : 1 = 1 := by decide (native := false)\n',
            'theorem t3 : 1 = 1 := by decide (config := ({ native := Bool.false, maxSteps := 10 }))\n',
            'let c : DecideConfig := { native := false }\n',
            'theorem t4 : 1 = 1 := by decide (foo)\n',
            'theorem t5 : 1 = 1 := by decide (\n',
        ):
            self.assertTrue(
                rd.verify_proof_harness_integrity(spec_sources={"ok.lean": ok_lean})["passed"],
                f"unexpected fail for {ok_lean!r}",
            )

        # R2-M3: ConflictNode evidence & proof binding
        m_cf, d_cf = _build_valid_bundle()
        d_cf["doc_x"] = b""
        d_cf["doc_y"] = b""
        m_cf["conflicts"] = [{
            "conflict_id": "cf_x", "claim_topic": "unrelated topic",
            "evidence_a_doc_id": "doc_x", "evidence_b_doc_id": "doc_y",
            "status": "RESOLVED_BY_PRIMARY_PROOF", "resolution_method": "PRIMARY_PROOF_SUPERSEDES",
            "reported_in_unresolved_section": False, "proof_citation_id": "c1",
        }]
        r_cf = rd.verify_research_dag(m_cf, d_cf)
        self.assertIn("UNCITED_CONFLICT_EVIDENCE", r_cf["gate_reasons"])
        self.assertIn("UNBOUND_CONFLICT_PROOF", r_cf["gate_reasons"])

        m_cf2, d_cf2 = _build_valid_bundle()
        m_cf2["conflicts"][0]["proof_citation_id"] = "c2"  # doc_b not in (doc_a, doc_c)
        self.assertIn("UNBOUND_CONFLICT_PROOF", rd.verify_research_dag(m_cf2, d_cf2)["gate_reasons"])

        m_cf3, d_cf3 = _build_valid_bundle()
        m_cf3["conflicts"][0]["claim_topic"] = "the"
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_cf3, d_cf3)["gate_reasons"])

        m_cf4, d_cf4 = _build_valid_bundle()
        m_cf4["conflicts"][0]["claim_topic"] = "recall"  # in doc_c but NOT in proof doc_a
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_cf4, d_cf4)["gate_reasons"])

        m_cf5, d_cf5 = _build_valid_bundle()
        m_cf5["conflicts"] = [{
            "conflict_id": "cf_unres_unbound", "claim_topic": "quantum gravity",
            "evidence_a_doc_id": "doc_a", "evidence_b_doc_id": "doc_c",
            "status": "UNRESOLVED", "resolution_method": "UNRESOLVED_EXPLICIT",
            "reported_in_unresolved_section": True,
        }]
        m_cf5["unresolved_section"] = ["cf_unres_unbound"]
        m_cf5["reflection"]["is_sufficient"] = False
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_cf5, d_cf5)["gate_reasons"])

        # R2-M5: Unknown keys, missing trust fields, & unexercised harness checks
        m_base, d_base = _build_valid_bundle()
        self.assertIn("UNKNOWN_FIELD", rd.verify_research_dag({**m_base, "extra_field": 1}, d_base)["gate_reasons"])
        self.assertIn(
            "UNKNOWN_FIELD",
            rd.verify_research_dag({**m_base, "reflection": {**m_base["reflection"], "extra": 1}}, d_base)["gate_reasons"],
        )
        self.assertIn(
            "UNKNOWN_FIELD",
            rd.verify_research_dag({**m_base, "harness_integrity": {**m_base["harness_integrity"], "extra": 1}}, d_base)["gate_reasons"],
        )
        self.assertIn(
            "UNKNOWN_FIELD",
            rd.verify_research_dag({**m_base, "tracks": [{**m_base["tracks"][0], "extra": 1}, m_base["tracks"][1], m_base["tracks"][2]]}, d_base)["gate_reasons"],
        )
        self.assertIn(
            "UNKNOWN_FIELD",
            rd.verify_research_dag({**m_base, "citations": [{**m_base["citations"][0], "primary_start_bye": 0}, m_base["citations"][1], m_base["citations"][2]]}, d_base)["gate_reasons"],
        )
        self._expect_error(
            "MISSING_TRUST_FIELD",
            rd.SubTrackBudget.from_dict,
            {"track_id": "t", "scope": "s", "steps_used": 1, "budget_max_steps": 12},
        )
        self._expect_error(
            "MISSING_TRUST_FIELD",
            rd.CitationSpan.from_dict,
            {k: v for k, v in m_base["citations"][0].items() if k != "claim_kind"},
        )
        self._expect_error("UNKNOWN_FIELD", rd.ConflictNode.from_dict, {**m_base["conflicts"][0], "extra": 1})
        self._expect_error(
            "UNKNOWN_FIELD",
            rd.GapHandoff.from_dict,
            {"track_id": "t3", "status": "FAILED", "remaining_gaps": ["g"], "handoff_reason": "r", "extra": 1},
        )
        self._expect_error("INVALID_STR_TYPE", rd.CitationSpan.from_dict, {1: "bad"})

        r_unex = rd.verify_proof_harness_integrity(
            required_checks=["outside_guard", "rejudge_from_main"],
            executed_checks=["outside_guard", "rejudge_from_main"],
            stripped_checks=[],
            runner_claimed_pass=True,
        )
        self.assertIn("OUTSIDE_GUARD_MISSING_ROOT", r_unex["gate_reasons"])
        self.assertIn("REJUDGE_MISSING_REPO_ROOT", r_unex["gate_reasons"])
        with tempfile.TemporaryDirectory() as td:
            r_unex2 = rd.verify_proof_harness_integrity(
                repo_root=Path(td),
                required_checks=["outside_guard", "rejudge_from_main"],
                executed_checks=["outside_guard", "rejudge_from_main"],
                stripped_checks=[],
                runner_claimed_pass=True,
            )
            self.assertIn("OUTSIDE_GUARD_UNEXERCISED", r_unex2["gate_reasons"])
            self.assertIn("REJUDGE_UNEXERCISED", r_unex2["gate_reasons"])

        # R2-M6: Uncited numeric/code assertions in report_text
        m_unc_num, d_unc_num = _build_valid_bundle()
        m_unc_num["report_text"] = str(m_unc_num["report_text"]) + " Uncited claim: 99.9% accuracy."
        self.assertIn("UNCITED_NUMERIC_ASSERTION", rd.verify_research_dag(m_unc_num, d_unc_num)["gate_reasons"])

        m_unc_code, d_unc_code = _build_valid_bundle()
        m_unc_code["report_text"] = str(m_unc_code["report_text"]) + " Uncited code: import sys."
        self.assertIn("UNCITED_CODE_ASSERTION", rd.verify_research_dag(m_unc_code, d_unc_code)["gate_reasons"])

        # R2-L1 & R2-L2: RTL HTML/CSS & hidden Unicode
        self.assertIn("MISSING_DIR_RTL", rd.check_rtl_bidi_safety("<label>\u0627\u0644\u0646\u062a\u064a\u062c\u0629 7</label>")["gate_reasons"])
        self.assertIn(
            "UNISOLATED_EMBEDDED_LTR_IN_RTL",
            rd.check_rtl_bidi_safety('<div dir="rtl" style="unicode-bidi: isolate">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 123</div>')["gate_reasons"],
        )
        self.assertIn(
            "UNISOLATED_EMBEDDED_LTR_IN_RTL",
            rd.check_rtl_bidi_safety('<div dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 7</div>')["gate_reasons"],
        )
        self.assertIn("RTL_PHYSICAL_CSS_PROPERTY", rd.check_rtl_bidi_safety('[dir="rtl"] { margin: 0 0 0 8px; }')["gate_reasons"])
        self.assertTrue(rd.check_rtl_bidi_safety('[dir="rtl"] { margin: 0 8px 0 8px; }')["passed"])
        self.assertIn("RTL_LINE_HEIGHT_TOO_TIGHT", rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: calc(1); }')["gate_reasons"])
        self.assertTrue(rd.check_rtl_bidi_safety('[dir="rtl"] { line-height: normal; }')["passed"])
        for hid_s in ("x = \u200b1\ufeff", "x\ufe00", f"x{chr(0xE0001)}"):
            self.assertIn("TROJAN_SOURCE_HIDDEN_UNICODE", rd.check_rtl_bidi_safety(hid_s)["gate_reasons"])

    def test_r3_closures_h1_h2_and_m1_through_m7(self) -> None:
        # R3-H1: whole-doc spans enforce sentence-scoped negation parity (never bypassed)
        for bad_c, bad_d, kind in (
            ("the result is success", "the result is not success", "factual"),
            ("the result is success", "The result is not success. The result is success.", "factual"),
            ("the result is success", "The result is not. Success is achieved.", "factual"),
            ("the benchmark result is success", "No crashes. The benchmark result is shown. Unrelated success.", "factual"),
            ("accuracy 94/100", "accuracy is not 94/100", "numeric"),
            ("accuracy 94/100", "No errors. Accuracy is reported. Baseline 94/100.", "numeric"),
            ("Gain is ninety-four", "No errors. Gain is high. Score 94.", "numeric"),
            ("calls fn_ok(x)", "never calls fn_ok(x)", "code"),
            ("calls fn_ok(x)", "No errors. Calls helper. Uses fn_ok(x).", "code"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_d.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp = rd.CitationSpan(
                claim_id="ch1", start_byte=0, end_byte=len(cb), doc_id="dh1", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp.verify_against_bytes, cb, eb)

        for ok_c, ok_d, kind in (
            ("the result is success", "No failures. The result is success.", "factual"),
            ("the result is not success", "note: the result is not success", "factual"),
            ("accuracy 94/100", "No errors. Accuracy is 94/100.", "numeric"),
            ("94/100", "No errors. Accuracy 94/100.", "numeric"),
            ("Gain is ninety-four", "No errors. Gain is 94.", "numeric"),
            ("Gain is hundred", "No errors. Gain is hundred.", "factual"),
            ("calls fn_ok(x)", "No errors. Calls fn_ok(x).", "code"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_d.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="ch1_ok", start_byte=0, end_byte=len(cb), doc_id="dh1", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            ).verify_against_bytes(cb, eb)

        # Explicit offset span covering unrelated negation fails while whole-doc positive sentence passes
        neg_prefix_doc = b"No failures. The result is success."
        neg_prefix_sha = rd.canonical_sha256_bytes(neg_prefix_doc)
        pos_c = b"the result is success"
        sp_off_neg = rd.CitationSpan(
            claim_id="ch1_off", start_byte=0, end_byte=len(pos_c), doc_id="dh1", url_or_path="doc.txt",
            snapshot_sha256=neg_prefix_sha, primary_excerpt_sha256=neg_prefix_sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            primary_start_byte=0, primary_end_byte=len(neg_prefix_doc),
        )
        self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_off_neg.verify_against_bytes, pos_c, neg_prefix_doc)

        # R3-H2: numeric & code claims enforce 2/3 prose-word overlap
        for bad_c, bad_d, kind in (
            ("accuracy", "accuracy on eval", "numeric"),
            ("accuracy", "accuracy on eval", "code"),
            ("drug kills 94/100 patients", "accuracy 94/100 on held-out eval", "numeric"),
            ("kills 94/100", "accuracy 94/100 on held-out eval", "numeric"),
            ("backdoor deletes database via fn_ok(x)", "unit test calls fn_ok(x) safely", "code"),
            ("backdoor fn_ok(x)", "unit test calls fn_ok(x) safely", "code"),
            ("aa bb def helper_fn", "aa def helper_fn()", "code"),
            ("calls fn_ok(evil)", "calls fn_ok(safe)", "code"),
            ("94/100", "accuracy 94/100", "factual"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_d.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp2 = rd.CitationSpan(
                claim_id="ch2", start_byte=0, end_byte=len(cb), doc_id="dh2", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp2.verify_against_bytes, cb, eb)

        for ok_c, ok_d, kind in (
            ("94/100", "accuracy 94/100 on held-out eval", "numeric"),
            ("5%", "rate 5% ok", "numeric"),
            ("accuracy 94/100 on eval", "accuracy 94/100 on held-out eval", "numeric"),
            ("fn_ok(x)", "unit test calls fn_ok(x) safely", "code"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_d.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="ch2_ok", start_byte=0, end_byte=len(cb), doc_id="dh2", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            ).verify_against_bytes(cb, eb)

        # Uncited numeric and code report scan scope
        # Conflict topic 2/3 overlap, AND binding, proof excerpt, and evidence opposition
        m_m2, d_m2 = _build_valid_bundle()
        m_m2["conflicts"][0]["claim_topic"] = "accuracy fraud"
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_m2, d_m2)["gate_reasons"])

        m_m2_a, d_m2_a = _build_valid_bundle()
        m_m2_a["conflicts"][0]["claim_topic"] = "accuracy"  # only in doc_a, not doc_c
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_m2_a, d_m2_a)["gate_reasons"])

        m_m2_sl, d_m2_sl = _build_valid_bundle()
        doc_a_b = d_m2_sl["doc_a"]
        m_m2_sl["citations"][0]["primary_start_byte"] = 0
        m_m2_sl["citations"][0]["primary_end_byte"] = len(b"Primary paper proof: accuracy equals 94/100")
        m_m2_sl["citations"][0]["primary_excerpt_sha256"] = rd.canonical_sha256_bytes(
            doc_a_b[: m_m2_sl["citations"][0]["primary_end_byte"]]
        )
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_m2_sl, d_m2_sl)["gate_reasons"])

        # Whole-doc proof_sp without offsets & numeric/code/spelled topics + opposition edges
        m_m2_wd, d_m2_wd = _build_valid_bundle()
        m_m2_wd["citations"][0].pop("primary_start_byte")
        m_m2_wd["citations"][0].pop("primary_end_byte")
        m_m2_wd["citations"][0]["primary_excerpt_sha256"] = rd.canonical_sha256_bytes(d_m2_wd["doc_a"])
        self.assertTrue(rd.verify_research_dag(m_m2_wd, d_m2_wd)["passed"])
        m_m2_wd["conflicts"][0]["claim_topic"] = "quantum"
        self.assertIn("CONFLICT_TOPIC_UNBOUND", rd.verify_research_dag(m_m2_wd, d_m2_wd)["gate_reasons"])

        self.assertTrue(rd._doc_grounds_topic("94/100", b"score 94/100 ok"))
        self.assertFalse(rd._doc_grounds_topic("94/100", b"score 89/100 ok"))
        self.assertTrue(rd._doc_grounds_topic("ninety-four", b"score 94 ok"))
        self.assertTrue(rd._doc_grounds_topic("hundred", b"score hundred ok"))
        self.assertFalse(rd._doc_grounds_topic("hundred", b"score ten ok"))
        self.assertTrue(rd._doc_grounds_topic("fn_ok(x)", b"calls fn_ok(x)"))
        self.assertFalse(rd._doc_grounds_topic("fn_ok(x)", b"calls fn_other(x)"))

        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is ninety-four", b"accuracy is 94"))
        self.assertTrue(rd._conflict_evidence_opposes(b"gain is hundred", b"gain is thousand"))
        m_noop, d_noop = _build_valid_bundle()
        d_noop["doc_x"] = b"accuracy is 94/100 on eval."
        d_noop["doc_y"] = b"accuracy is 94/100 on held-out eval."
        sx, sy = rd.canonical_sha256_bytes(d_noop["doc_x"]), rd.canonical_sha256_bytes(d_noop["doc_y"])
        rep_no = str(m_noop["report_text"]) + " eval 94/100 and held-out 94/100."
        rep_no_b = rep_no.encode("utf-8")
        px, py = rep_no_b.index(b"eval 94/100"), rep_no_b.index(b"held-out 94/100")
        m_noop["report_text"] = rep_no
        m_noop["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_x", "doc_y"]
        m_noop["required_claim_ids"] = ["c1", "c2", "c3", "cx", "cy"]
        m_noop["citations"].extend([
            {"claim_id": "cx", "claim_kind": "numeric", "start_byte": px, "end_byte": px + len(b"eval 94/100"), "doc_id": "doc_x", "url_or_path": "docs/x.txt", "snapshot_sha256": sx, "primary_excerpt_sha256": sx, "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1"},
            {"claim_id": "cy", "claim_kind": "numeric", "start_byte": py, "end_byte": py + len(b"held-out 94/100"), "doc_id": "doc_y", "url_or_path": "docs/y.txt", "snapshot_sha256": sy, "primary_excerpt_sha256": sy, "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1"},
        ])
        m_noop["conflicts"] = [{"conflict_id": "cf_noop", "claim_topic": "accuracy", "evidence_a_doc_id": "doc_x", "evidence_b_doc_id": "doc_y", "status": "RESOLVED_BY_PRIMARY_PROOF", "resolution_method": "PRIMARY_PROOF_SUPERSEDES", "reported_in_unresolved_section": False, "proof_citation_id": "cx"}]
        self.assertIn("CONFLICT_NO_OPPOSITION", rd.verify_research_dag(m_noop, d_noop)["gate_reasons"])

        # R3-M3: spelled "one", ordinals, & multipliers guarded
        for c_txt, e_txt, kind, should_pass in (
            ("Gain is one", "Gain is 1", "numeric", True),
            ("first trial", "1st trial", "numeric", True),
            ("twenty-first trial", "21st trial", "numeric", True),
            ("twenty-second trial", "22nd trial", "numeric", True),
            ("twenty-third trial", "23rd trial", "numeric", True),
            ("twenty-fourth trial", "24th trial", "numeric", True),
            ("first trial failed", "second trial failed", "factual", False),
            ("Gain is one", "Score improved.", "factual", False),
            ("twice daily", "once daily", "factual", False),
        ):
            cb, eb = c_txt.encode("utf-8"), e_txt.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp3 = rd.CitationSpan(
                claim_id="cm3", start_byte=0, end_byte=len(cb), doc_id="dm3", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            )
            if should_pass:
                sp3.verify_against_bytes(cb, eb)
            else:
                self._expect_error("CLAIM_EXCERPT_MISMATCH", sp3.verify_against_bytes, cb, eb)

        for bad_snip in ("one fatal error occurred", "first trial failed", "second trial failed", "twice daily"):
            sb = bad_snip.encode("utf-8")
            ssha = rd.canonical_sha256_bytes(sb)
            sp_s = rd.CitationSpan(
                claim_id="cm3s", start_byte=0, end_byte=len(sb), doc_id="dm3s", url_or_path="https://example.org/m3",
                snapshot_sha256=ssha, primary_excerpt_sha256=ssha,
                source_tier="search_snippet", oracle_class="anchor", novelty_tag="N0", claim_kind="factual",
            )
            self._expect_error("SNIPPET_ONLY_NUMERIC_CLAIM", sp_s.verify_against_bytes, sb, sb)

        for unc_txt in (" One fatal error occurred.", " First trial failed.", " Twice daily failed."):
            m_u, d_u = _build_valid_bundle()
            m_u["report_text"] = str(m_u["report_text"]) + unc_txt
            self.assertIn("UNCITED_NUMERIC_ASSERTION", rd.verify_research_dag(m_u, d_u)["gate_reasons"])

        # R3-M4: git env isolation & .git/config showUntrackedFiles=no override
        with tempfile.TemporaryDirectory() as td:
            g_m4 = Path(td)
            (g_m4 / "spec.lean").write_text("theorem ok : True := True.intro\n", encoding="utf-8", newline="\n")
            git_env = rd._isolated_git_env()
            subprocess.run(["git", "-C", str(g_m4), "init"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_m4), "config", "user.email", "test@example.org"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_m4), "config", "user.name", "Test"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_m4), "add", "spec.lean"], check=True, capture_output=True, env=git_env)
            subprocess.run(["git", "-C", str(g_m4), "commit", "-m", "init"], check=True, capture_output=True, env=git_env)
            h_m4 = subprocess.run(["git", "-C", str(g_m4), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=git_env).stdout.strip()
            orig_gd, orig_wt = os.environ.get("GIT_DIR"), os.environ.get("GIT_WORK_TREE")
            try:
                os.environ["GIT_DIR"] = str(g_m4 / "bogus_dir")
                os.environ["GIT_WORK_TREE"] = str(g_m4 / "bogus_wt")
                iso = rd._isolated_git_env()
                self.assertNotIn("GIT_DIR", iso)
                self.assertNotIn("GIT_WORK_TREE", iso)
                self.assertEqual(iso["GIT_CONFIG_NOSYSTEM"], "1")
                self.assertEqual(iso["GIT_CONFIG_GLOBAL"], os.devnull)
                self.assertEqual(iso["GIT_TERMINAL_PROMPT"], "0")
                self.assertTrue(
                    rd.verify_proof_harness_integrity(repo_root=g_m4, baseline_pins={"spec.lean": h_m4}, main_baseline_pins={"spec.lean": h_m4})["passed"]
                )
                with (g_m4 / ".git" / "config").open("a", encoding="utf-8", newline="\n") as cfg_fh:
                    cfg_fh.write("[status]\n\tshowUntrackedFiles = no\n")
                (g_m4 / "evil.lean").write_text("axiom bad : False\n", encoding="utf-8", newline="\n")
                self.assertIn(
                    "REJUDGE_FROM_MAIN_TOCTOU_DRIFT",
                    rd.verify_proof_harness_integrity(repo_root=g_m4, baseline_pins={"spec.lean": h_m4}, main_baseline_pins={"spec.lean": h_m4})["gate_reasons"],
                )
            finally:
                if orig_gd is None:
                    os.environ.pop("GIT_DIR", None)
                else:
                    os.environ["GIT_DIR"] = orig_gd
                if orig_wt is None:
                    os.environ.pop("GIT_WORK_TREE", None)
                else:
                    os.environ["GIT_WORK_TREE"] = orig_wt

        # Verify _run_git_cmd explicitly passes -c core.fsmonitor=false -c status.showUntrackedFiles=all
        seen_cmds: list[list[str]] = []
        orig_sub_run = rd.subprocess.run
        try:
            def _spy_run(cmd: list[str], **_kw: object) -> rd.subprocess.CompletedProcess[str]:
                seen_cmds.append(cmd)
                return rd.subprocess.CompletedProcess(cmd, 0, "", "")
            rd.subprocess.run = _spy_run  # type: ignore[assignment]
            rd._run_git_cmd(Path("."), ["status", "--porcelain"])
            self.assertEqual(seen_cmds[0][:5], ["git", "-c", "core.fsmonitor=false", "-c", "status.showUntrackedFiles=all"])
        finally:
            rd.subprocess.run = orig_sub_run  # type: ignore[assignment]

        # CLI subcommand integration: `aletheia research-verify`
        cli_buf = io.StringIO()
        with contextlib.redirect_stdout(cli_buf):
            rc_st = aletheia_cli_main(["research-verify", "--self-test", "--json"])
        self.assertEqual(rc_st, 0)
        cli_st_obj = json.loads(cli_buf.getvalue())
        self.assertTrue(cli_st_obj["passed"])
        self.assertEqual(cli_st_obj["verdict"], "PASS")
        self.assertEqual(cli_st_obj["payload_sha256"], rd._self_test_payload()["payload_sha256"])

        cli_err_buf = io.StringIO()
        with contextlib.redirect_stdout(cli_err_buf):
            rc_bad_args = aletheia_cli_main(
                ["research-verify", "--self-test", "--primary-docs", "docs.json", "--json"]
            )
        self.assertEqual(rc_bad_args, 2)
        self.assertEqual(json.loads(cli_err_buf.getvalue())["code"], "INVALID_CLI_ARGS")

    def test_r4_closures_h1_and_m1_through_m3(self) -> None:
        # R4-H1 (part 1): negation contractions in BOTH directions (ASCII straight apostrophes; curly \u2019 fails closed via ASCII allowlist)
        contraction_pairs = (
            ("the result is success", "the result isn't success", "factual"),
            ("the result does pass", "the result doesn't pass", "factual"),
            ("they do pass", "they don't pass", "factual"),
            ("they did pass", "they didn't pass", "factual"),
            ("it was valid", "it wasn't valid", "factual"),
            ("they were valid", "they weren't valid", "factual"),
            ("it will pass", "it won't pass", "factual"),
            ("it can pass", "it can't pass", "factual"),
            ("it could pass", "it couldn't pass", "factual"),
            ("it should pass", "it shouldn't pass", "factual"),
            ("it would pass", "it wouldn't pass", "factual"),
            ("they have passed", "they haven't passed", "factual"),
            ("it has passed", "it hasn't passed", "factual"),
            ("it had passed", "it hadn't passed", "factual"),
            ("they are valid", "they aren't valid", "factual"),
            ("it is valid", "it ain't valid", "factual"),
            ("accuracy 94/100", "accuracy isn't 94/100", "numeric"),
            ("calls fn_ok(x)", "doesn't call fn_ok(x)", "code"),
        )
        for pos_txt, neg_txt, kind in contraction_pairs:
            # Direction A: positive claim vs negated contraction excerpt (whole-doc + bounded)
            pb, nb = pos_txt.encode("utf-8"), neg_txt.encode("utf-8")
            nsha = rd.canonical_sha256_bytes(nb)
            for p_start, p_end in ((None, None), (0, len(nb))):
                sp_a = rd.CitationSpan(
                    claim_id="cr4a", start_byte=0, end_byte=len(pb), doc_id="dr4", url_or_path="doc.txt",
                    snapshot_sha256=nsha, primary_excerpt_sha256=nsha,
                    source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1",
                    claim_kind=kind, primary_start_byte=p_start, primary_end_byte=p_end,
                )
                self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_a.verify_against_bytes, pb, nb)
            # Direction B: negated contraction claim vs positive excerpt (Vibe F1 symmetric)
            psha = rd.canonical_sha256_bytes(pb)
            for p_start, p_end in ((None, None), (0, len(pb))):
                sp_b = rd.CitationSpan(
                    claim_id="cr4b", start_byte=0, end_byte=len(nb), doc_id="dr4", url_or_path="doc.txt",
                    snapshot_sha256=psha, primary_excerpt_sha256=psha,
                    source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1",
                    claim_kind=kind, primary_start_byte=p_start, primary_end_byte=p_end,
                )
                self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_b.verify_against_bytes, nb, pb)

        for bad_c_curly, bad_e_curly in (
            ("the result is success", "the result isn\u2019t success"),
            ("the result isn\u2019t success", "the result is success"),
            ("the result is not success", "the result isn\u2019t success"),
            ("the result does pass", "the result doesn\u2019t pass"),
        ):
            cb, eb = bad_c_curly.encode("utf-8"), bad_e_curly.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_curly = rd.CitationSpan(
                claim_id="cr4_curly", start_byte=0, end_byte=len(cb), doc_id="dr4", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_curly.verify_against_bytes, cb, eb)
        self.assertEqual(rd._tokens_pol_neg("the result isn\u2019t success"), ({"not", "success"}, {"not"}))

        for ok_c, ok_e in (
            ("the result is not success", "the result isn't success"),
            ("the test cannot pass", "the test can't pass"),
            ("it's valid", "it is valid"),
            ("they're valid", "they are valid"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr4_eq", start_byte=0, end_byte=len(cb), doc_id="dr4", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(cb, eb)

        # R4-H1 (part 2): non-ASCII Cyrillic/Greek homoglyphs & standalone Greek fail closed under strict ASCII allowlist
        for bad_c, bad_e in (
            ("the result is success", "the result is n\u043et success"),
            ("the result is n\u043et success", "the result is success"),
            ("the result is success", "the result is n\u03bft success"),
            ("the result is n\u03bft success", "the result is success"),
            ("the result is n\u043et success", "the result is n\u043et success"),
            ("the result is success", "the result is n\u04e9t success"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_h = rd.CitationSpan(
                claim_id="cr4h", start_byte=0, end_byte=len(cb), doc_id="dr4h", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_h.verify_against_bytes, cb, eb)

        pol_cyr, neg_cyr = rd._tokens_pol_neg("the result is n\u043et success")
        self.assertEqual((pol_cyr, neg_cyr), ({"not", "success"}, {"not"}))
        pol_grk, neg_grk = rd._tokens_pol_neg("the result is \u039d\u03bf\u03c4 success")
        self.assertEqual((pol_grk, neg_grk), ({"not", "success"}, {"not"}))

        m_rep_conf, d_rep_conf = _build_valid_bundle()
        m_rep_conf["report_text"] = str(m_rep_conf["report_text"]) + " Verified n\u043et failed."
        self.assertIn("NON_ASCII_OR_CONTROL_CHAR", rd.verify_research_dag(m_rep_conf, d_rep_conf)["gate_reasons"])

        pi_b = "Metric \u03c0 equals 355/113".encode("utf-8")
        pi_sha = rd.canonical_sha256_bytes(pi_b)
        sp_pi = rd.CitationSpan(
            claim_id="cpi", start_byte=0, end_byte=len(pi_b), doc_id="dpi", url_or_path="doc.txt",
            snapshot_sha256=pi_sha, primary_excerpt_sha256=pi_sha,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
        )
        self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_pi.verify_against_bytes, pi_b, pi_b)

        # R4-H1 (part 3): \n-split & Q&A/follow-up negation cannot hide negation across adjacent lines
        for bad_c, bad_e in (
            ("treatment cures patient disease", "The treatment cures patient\nnot disease"),
            ("treatment cures patient disease", "The treatment cures patient\n\nnot disease"),
            ("treatment cures patient disease", "The treatment cures patient.\nNot disease."),
            ("the result is success", "The result is success? No."),
            ("the result is success", "The result is success?\nNo."),
            ("the result is success", "The result is success. Not true."),
            ("the result is success", "The result is success. It isn't."),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_nl = rd.CitationSpan(
                claim_id="cr4nl", start_byte=0, end_byte=len(cb), doc_id="dr4nl", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_nl.verify_against_bytes, cb, eb)

        for ok_c, ok_e in (
            ("the result is success", "No failures.\nThe result is success."),
            ("the result is success", "The result is success. No error."),
            ("the result is success", "The result is success. No crashes."),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr4nl_ok", start_byte=0, end_byte=len(cb), doc_id="dr4nl", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(cb, eb)

        # R4-M1: conflict opposition rejects agreeing docs with incidental run labels or off-topic diffs
        m_r4m1, d_r4m1 = _build_valid_bundle()
        d_r4m1["doc_x"] = b"accuracy is 94/100 on eval (run 1)."
        d_r4m1["doc_y"] = b"accuracy is 94/100 on held-out eval (run 2)."
        sx, sy = rd.canonical_sha256_bytes(d_r4m1["doc_x"]), rd.canonical_sha256_bytes(d_r4m1["doc_y"])
        rep_r4m1 = str(m_r4m1["report_text"]) + " eval 94/100 and held-out 94/100."
        rep_r4m1_b = rep_r4m1.encode("utf-8")
        px = rep_r4m1_b.index(b"eval 94/100")
        py = rep_r4m1_b.index(b"held-out 94/100")
        m_r4m1["report_text"] = rep_r4m1
        m_r4m1["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_x", "doc_y"]
        m_r4m1["required_claim_ids"] = ["c1", "c2", "c3", "cx", "cy"]
        m_r4m1["citations"].extend([
            {"claim_id": "cx", "claim_kind": "numeric", "start_byte": px, "end_byte": px + len(b"eval 94/100"), "doc_id": "doc_x", "url_or_path": "docs/x.txt", "snapshot_sha256": sx, "primary_excerpt_sha256": sx, "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1"},
            {"claim_id": "cy", "claim_kind": "numeric", "start_byte": py, "end_byte": py + len(b"held-out 94/100"), "doc_id": "doc_y", "url_or_path": "docs/y.txt", "snapshot_sha256": sy, "primary_excerpt_sha256": sy, "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1"},
        ])
        m_r4m1["conflicts"] = [{"conflict_id": "cf_run", "claim_topic": "accuracy", "evidence_a_doc_id": "doc_x", "evidence_b_doc_id": "doc_y", "status": "RESOLVED_BY_PRIMARY_PROOF", "resolution_method": "PRIMARY_PROOF_SUPERSEDES", "reported_in_unresolved_section": False, "proof_citation_id": "cx"}]
        res_r4m1 = rd.verify_research_dag(m_r4m1, d_r4m1)
        self.assertIn("CONFLICT_NO_OPPOSITION", res_r4m1["gate_reasons"])

        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100 on eval (run 1).", b"accuracy is 94/100 on held-out eval (run 2).", topic="accuracy"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100 on eval. Latency is 10 ms.", b"accuracy is 94/100 on eval. Latency is 20 ms.", topic="accuracy"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100.", b"accuracy is 94/100 across 3 runs."))
        self.assertFalse(rd._conflict_evidence_opposes(b"result is valid", b"result is success"))
        self.assertFalse(rd._conflict_evidence_opposes(b"result is invalid", b"result is failure"))
        self.assertFalse(rd._conflict_evidence_opposes(b"calls fn_ok(x)", b"calls fn_ok(x) and helper_log(x)"))
        self.assertTrue(rd._conflict_evidence_opposes(b"accuracy is 94/100 on eval (run 1).", b"accuracy is 89/100 on held-out eval (run 2).", topic="accuracy"))
        self.assertTrue(rd._conflict_evidence_opposes(b"accuracy is 94/100 on eval.", b"accuracy isn't 94/100 on eval.", topic="accuracy"))
        self.assertTrue(rd._conflict_evidence_opposes(b"calls fn_ok(x)", b"calls fn_ok(y)"))
        self.assertTrue(rd._conflict_evidence_opposes(b"accuracy is 94/100 on eval. Appendix ok.", b"accuracy is 89/100 on eval. Appendix ok.", topic="accuracy eval"))

        # R4-M2: 1-char code arguments & variables preserved without breaking numeric/code binding
        for bad_c, bad_e, kind in (
            ("fn_ok(x)", "fn_ok(y)", "code"),
            ("fn_ok(a, b, c)", "fn_ok(d, e, f)", "code"),
            ("foo(bar(x))", "foo(bar(y))", "code"),
            ("foo(bar(x))", "baz(bar(x))", "code"),
            ("x 94/100", "y 94/100", "numeric"),
            ("n=100", "k=100", "numeric"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_m2 = rd.CitationSpan(
                claim_id="cr4m2", start_byte=0, end_byte=len(cb), doc_id="dr4m2", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_m2.verify_against_bytes, cb, eb)

        for ok_c, ok_e, kind in (
            ("x 94/100", "x 94/100 on held-out eval", "numeric"),
            ("fn_ok(a, b, c)", "calls fn_ok(a, b, c) safely", "code"),
            ("a score of 94/100", "94/100 score", "numeric"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr4m2_ok", start_byte=0, end_byte=len(cb), doc_id="dr4m2", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            ).verify_against_bytes(cb, eb)

        # R4-M3: Syriac, Thaana, NKo, Hebrew Presentation Forms, & Adlam RTL scripts detected
        for rtl_html in (
            "<label>\u0710\u0720\u0722\u072c\u071d\u0713\u0710 7</label>",
            "<label>\u0780\u0781\u0782\u0783 7</label>",
            "<label>\u07ca\u07cb\u07cc 7</label>",
            "<label>\ufb1d\ufb2a 7</label>",
            "<label>\U0001e900\U0001e901 7</label>",
        ):
            r_rtl = rd.check_rtl_bidi_safety(rtl_html)
            self.assertFalse(r_rtl["passed"])
            self.assertIn("MISSING_DIR_RTL", r_rtl["gate_reasons"])
            self.assertIn("UNISOLATED_EMBEDDED_LTR_IN_RTL", r_rtl["gate_reasons"])

        for ok_rtl in (
            '<section dir="rtl"><bdi>7</bdi> \u0710\u0720\u0722\u072c\u071d\u0713\u0710</section>',
            '<section dir="rtl"><bdi>7</bdi> \u0780\u0781\u0782\u0783</section>',
        ):
            self.assertTrue(rd.check_rtl_bidi_safety(ok_rtl)["passed"])
        self.assertFalse(rd._is_rtl_char(0x061C))
        self.assertFalse(rd._is_rtl_char(0x200F))

    def test_r5_closures_h1_h2_and_m1_through_m5(self) -> None:
        # R5-H1: hidden Unicode & Cf codepoints rejected across claim, excerpt, primary_docs, & report_text
        # Strict printable-ASCII allowlist rejects with NON_ASCII_OR_CONTROL_CHAR in DAG/excerpts,
        # while check_rtl_bidi_safety enforces exact TROJAN_SOURCE_* diagnostics.
        for bad_c, bad_e, exp_rtl_code in (
            ("the result is success", "the result is n\u200bot success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is n\u200bot success", "the result is success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u00adot success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u200cot success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u2060ot success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\ufeffot success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u206aot success", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u200fot success", "TROJAN_SOURCE_BIDI_CONTROL"),
            ("the result is success", "the result is n\u200eot success", "TROJAN_SOURCE_BIDI_CONTROL"),
            ("the result is success", "the result is n\u202eot success", "TROJAN_SOURCE_BIDI_OVERRIDE"),
            ("the result is success", "the result is n\u2066ot\u2069 success", "TROJAN_SOURCE_BIDI_ISOLATE"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_h1 = rd.CitationSpan(
                claim_id="cr5h1", start_byte=0, end_byte=len(cb), doc_id="dr5h1", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_h1.verify_against_bytes, cb, eb)
            target_rtl = bad_e if not bad_e.endswith("success") or any(ord(c) > 0x7E for c in bad_e) else bad_c
            self.assertIn(exp_rtl_code, rd.check_rtl_bidi_safety(target_rtl)["gate_reasons"])

        # Hidden Unicode in primary_bytes outside bounded primary_start_byte..primary_end_byte still fails closed
        clean_prefix = b"the result is success. "
        dirty_doc = clean_prefix + "trailer n\u200bot".encode("utf-8")
        sp_h1_outer = rd.CitationSpan(
            claim_id="cr5h1_out", start_byte=0, end_byte=21, doc_id="dr5h1o", url_or_path="doc.txt",
            snapshot_sha256=rd.canonical_sha256_bytes(dirty_doc),
            primary_excerpt_sha256=rd.canonical_sha256_bytes(clean_prefix[:21]),
            primary_start_byte=0, primary_end_byte=21,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
        )
        self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_h1_outer.verify_against_bytes, b"the result is success", dirty_doc)

        for hid_ch, exp_code in (("\u200b", "TROJAN_SOURCE_HIDDEN_UNICODE"), ("\u200f", "TROJAN_SOURCE_BIDI_CONTROL"), ("\u206a", "TROJAN_SOURCE_HIDDEN_UNICODE")):
            m_h1, d_h1 = _build_valid_bundle()
            d_h1["doc_uncited"] = f"note n{hid_ch}ot ok".encode("utf-8")
            res_h1 = rd.verify_research_dag(m_h1, d_h1)
            self.assertFalse(res_h1["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_h1["gate_reasons"])
            self.assertIn(exp_code, rd.check_rtl_bidi_safety(f"note n{hid_ch}ot ok")["gate_reasons"])

        self.assertIn("TROJAN_SOURCE_HIDDEN_UNICODE", rd.check_rtl_bidi_safety("x\u206ay")["gate_reasons"])
        self.assertEqual(rd._tokens_pol_neg("the result is n\u200bot success"), ({"not", "success"}, {"not"}))
        self.assertEqual(rd._tokens_pol_neg("the result is n\u200fot success"), ({"not", "success"}, {"not"}))
        self.assertEqual(rd._tokens_pol_neg("the result is n\u202eot success"), ({"not", "success"}, {"not"}))
        self.assertEqual(rd._tokens_pol_neg("the result is n\u2066ot\u2069 success"), ({"not", "success"}, {"not"}))
        self.assertEqual(rd._extract_prose_words("the result is n\u200bot success"), {"result", "not", "success"})

        # R5-H2: Any non-ASCII (fullwidth, math-bold, small-caps, Armenian, circled, pure-Greek/Cyrillic/TM) fails closed
        for bad_c, bad_e in (
            ("the result is success", "the result is \uff4e\uff4f\uff54 success"),
            ("the result is \uff4e\uff4f\uff54 success", "the result is success"),
            ("the result is success", "the result is \U0001d427\U0001d428\U0001d42d success"),
            ("the result is success", "the result is \u0274\u1d0f\u1d1b success"),
            ("the result is success", "the result is \u039d\u03bf\u03c4 success"),
            ("the result is \u039d\u03bf", "the result is \u039d\u03bf"),
            ("the result is success", "the result is n\u0578t success"),
            ("the result is success", "the result is n\u24det success"),
            ("the result is success", "the result is \u212aot success"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_h2 = rd.CitationSpan(
                claim_id="cr5h2", start_byte=0, end_byte=len(cb), doc_id="dr5h2", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_h2.verify_against_bytes, cb, eb)
            non_ascii_s = bad_e if any(ord(c) > 0x7E for c in bad_e) else bad_c
            self.assertIn("DISALLOWED_NON_RTL_CHAR", rd.check_rtl_bidi_safety(non_ascii_s)["gate_reasons"])

        m_h2, d_h2 = _build_valid_bundle()
        d_h2["doc_uncited"] = "the result is \uff4e\uff4f\uff54 success".encode("utf-8")
        res_h2 = rd.verify_research_dag(m_h2, d_h2)
        self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_h2["gate_reasons"])

        m_pd, d_pd = _build_valid_bundle()
        d_pd["doc_bad_type"] = 123  # type: ignore[assignment]
        self.assertIn("INVALID_PRIMARY_DOC_TYPE", rd.verify_research_dag(m_pd, d_pd)["gate_reasons"])

        for tok_spoof in ("\uff4e\uff4f\uff54", "\U0001d427\U0001d428\U0001d42d", "\u0274\u1d0f\u1d1b"):
            self.assertEqual(rd._tokens_pol_neg(f"the result is {tok_spoof} success"), ({"not", "success"}, {"not"}))

        for bad_uni in (
            "Metric \u03b1 equals 1",
            "Model\u2122 94/100",
        ):
            ub = bad_uni.encode("utf-8")
            usha = rd.canonical_sha256_bytes(ub)
            sp_u_fail = rd.CitationSpan(
                claim_id="cr5h2_u", start_byte=0, end_byte=len(ub), doc_id="dr5h2_u", url_or_path="doc.txt",
                snapshot_sha256=usha, primary_excerpt_sha256=usha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_u_fail.verify_against_bytes, ub, ub)

        # R5-M1: 1-letter variable "a" retained in symbolic assignments & "a <num>" claims
        for bad_c, bad_e in (
            ("a 94/100", "b 94/100"),
            ("a=94/100", "b=94/100"),
            ("a = 94/100", "b = 94/100"),
            ("Accuracy a=94/100 on held-out eval", "Accuracy b=94/100 on held-out eval"),
            ("a 94/100", "94/100 score"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_m1 = rd.CitationSpan(
                claim_id="cr5m1", start_byte=0, end_byte=len(cb), doc_id="dr5m1", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_m1.verify_against_bytes, cb, eb)

        for ok_c, ok_e in (
            ("a 94/100", "a 94/100 on held-out eval"),
            ("a=94/100", "a = 94/100 on held-out eval"),
            ("a score of 94/100", "94/100 score"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr5m1_ok", start_byte=0, end_byte=len(cb), doc_id="dr5m1_ok", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
            ).verify_against_bytes(cb, eb)

        # R5-M2: multiline / newline-split function call args bound consistently
        for bad_c, bad_e in (
            ("fn_ok(\nx)", "fn_ok(\ny)"),
            ("fn_ok(\na)", "fn_ok(\nb)"),
            ("fn_ok(\nthe)", "fn_ok(\nand)"),
            ("foo(bar(\nx))", "foo(bar(\ny))"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_m2 = rd.CitationSpan(
                claim_id="cr5m2", start_byte=0, end_byte=len(cb), doc_id="dr5m2", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="code",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_m2.verify_against_bytes, cb, eb)

        for ok_c, ok_e in (("fn_ok(\nx)", "calls fn_ok(x) safely"), ("fn_ok(\nx)", "calls fn_ok(\nx) safely")):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr5m2_ok", start_byte=0, end_byte=len(cb), doc_id="dr5m2_ok", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="code",
            ).verify_against_bytes(cb, eb)

        # R5-M3 & R5-M4: snake_case run_1/run_2 stripped & whole-doc ungrounded fallback removed
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100 (run_1).", b"accuracy is 94/100 (run_2).", topic="accuracy"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100 in seed_1.", b"accuracy is 94/100 in seed_2.", topic="accuracy"))
        self.assertTrue(rd._conflict_evidence_opposes(b"accuracy is 94/100 (run_1).", b"accuracy is 89/100 (run_2).", topic="accuracy"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100. Recall appendix: latency 12 ms.", b"accuracy is 94/100. Recall appendix: latency 99 ms.", topic="accuracy recall"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100 on eval.", b"accuracy is high. eval was run at 99 fps.", topic="accuracy eval"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is not 94/100 on eval.", b"accuracy is high. eval was run at 99 fps.", topic="accuracy eval"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is high. eval was run at 99 fps.", b"accuracy is 94/100 on eval.", topic="accuracy eval"))
        self.assertFalse(rd._conflict_evidence_opposes(b"accuracy is 94/100. Eval ok.", b"accuracy is 89/100. Eval ok.", topic="accuracy eval"))

        # R5-M5: backtick & space-split contractions (ASCII) + non-ASCII apostrophes fail closed
        for bad_c, bad_e, exp_m5_code in (
            ("the result is success", "the result isn`t success", "CLAIM_EXCERPT_MISMATCH"),
            ("the result is success", "the result isn\u00b4t success", "NON_ASCII_OR_CONTROL_CHAR"),
            ("the result is success", "the result isn\uff07t success", "NON_ASCII_OR_CONTROL_CHAR"),
            ("the result is success", "the result isn\u201bt success", "NON_ASCII_OR_CONTROL_CHAR"),
            ("the result is success", "the result isn\u02b9t success", "NON_ASCII_OR_CONTROL_CHAR"),
            ("the result is success", "the result isn t success", "CLAIM_EXCERPT_MISMATCH"),
            ("the result does pass", "the result doesn t pass", "CLAIM_EXCERPT_MISMATCH"),
            ("the result isn`t success", "the result is success", "CLAIM_EXCERPT_MISMATCH"),
            ("the result isn t success", "the result is success", "CLAIM_EXCERPT_MISMATCH"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_m5 = rd.CitationSpan(
                claim_id="cr5m5", start_byte=0, end_byte=len(cb), doc_id="dr5m5", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error(exp_m5_code, sp_m5.verify_against_bytes, cb, eb)

        for ok_c, ok_e in (
            ("the result is not success", "the result isn`t success"),
            ("the result is not success", "the result isn t success"),
            ("we can t=1", "we can t=1"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr5m5_ok", start_byte=0, end_byte=len(cb), doc_id="dr5m5_ok", url_or_path="doc.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(cb, eb)

    def test_r6_closures_h1_and_m1_through_m2(self) -> None:
        # R6-H1: Combining marks (Mn/Mc/Me), NFKD-on-ASCII, CGJ U+034F, blank-spoofs (U+2800/U+3164/etc.),
        # non-ASCII Latin (\u019e), Cc/non-ASCII Zs fail closed immediately under strict ASCII allowlist
        for bad_c, bad_e, kind, _exp_code in (
            ("the result is success", "the result is n\u0307ot success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is n\u0307ot success", "the result is success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is no\u0308t success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is n\u0336ot success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is n\u1e45ot success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is n\u00f6t success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is \u019eot success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is \u019e\u00f8\u01ab success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("caf\u00e9 94/100", "caf\u00e9 94/100", "numeric", "CONFUSABLE_OR_COMBINING_MARK"),
            ("cafe\u0301 94/100", "cafe\u0301 94/100", "numeric", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is x\u0903y success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is x\u20ddy success", "factual", "CONFUSABLE_OR_COMBINING_MARK"),
            ("the result is success", "the result is n\u034fot success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u2800ot success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u3164ot success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is \u3164 success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is \u115f success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is \u1160 success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is \uffa0 success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u200aot success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\u00a0ot success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("the result is success", "the result is n\x07ot success", "factual", "TROJAN_SOURCE_HIDDEN_UNICODE"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_r6 = rd.CitationSpan(
                claim_id="cr6h1", start_byte=0, end_byte=len(cb), doc_id="dr6h1", url_or_path="docs/r6.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind,
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_r6.verify_against_bytes, cb, eb)

        # Combining/confusable Unicode outside bounded primary_start_byte..primary_end_byte still fails closed
        clean_p = b"the result is success. "
        dirty_comb = clean_p + "trailer n\u0307ot".encode("utf-8")
        sp_comb_outer = rd.CitationSpan(
            claim_id="cr6h1_out", start_byte=0, end_byte=21, doc_id="dr6o", url_or_path="docs/r6o.txt",
            snapshot_sha256=rd.canonical_sha256_bytes(dirty_comb),
            primary_excerpt_sha256=rd.canonical_sha256_bytes(clean_p[:21]),
            primary_start_byte=0, primary_end_byte=21,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
        )
        self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_comb_outer.verify_against_bytes, b"the result is success", dirty_comb)

        # Defense-in-depth polarity recovery even if helper is called directly
        self.assertEqual(rd._tokens_pol_neg("the result is n\u0307ot success"), ({"not", "success"}, {"not"}))
        self.assertEqual(rd._tokens_pol_neg("the result is no\u0308t success"), ({"not", "success"}, {"not"}))
        self.assertEqual(rd._tokens_pol_neg("the result is n\u034fot success"), ({"not", "success"}, {"not"}))

        # Full verify_research_dag rejects combining/CGJ/blank/non-ASCII-Latin in report_text, primary_docs, & cited claims
        for spoof_tok, _exp_code in (
            ("n\u0307ot", "CONFUSABLE_OR_COMBINING_MARK"),
            ("no\u0308t", "CONFUSABLE_OR_COMBINING_MARK"),
            ("\u019eot", "CONFUSABLE_OR_COMBINING_MARK"),
            ("n\u034fot", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("n\u2800ot", "TROJAN_SOURCE_HIDDEN_UNICODE"),
        ):
            m_doc, d_doc = _build_valid_bundle()
            d_doc["doc_uncited"] = f"the result is {spoof_tok} success".encode("utf-8")
            res_doc = rd.verify_research_dag(m_doc, d_doc)
            self.assertFalse(res_doc["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_doc["gate_reasons"])

            m_rep, d_rep = _build_valid_bundle()
            m_rep["report_text"] = str(m_rep["report_text"]) + f" Verified {spoof_tok} failed."
            res_rep = rd.verify_research_dag(m_rep, d_rep)
            self.assertFalse(res_rep["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_rep["gate_reasons"])

        # R6-L1 & R6-L2: Metadata fields reject hidden & combining/confusable Unicode
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="cx", start_byte=0, end_byte=4, doc_id="d", url_or_path="docs/doc\u200b.txt",
            snapshot_sha256="a" * 64, primary_excerpt_sha256="a" * 64,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1",
        )
        self._expect_error(
            "INVALID_URL_OR_PATH",
            rd.CitationSpan,
            claim_id="cx", start_byte=0, end_byte=4, doc_id="d", url_or_path="docs/n\u0307ot.txt",
            snapshot_sha256="a" * 64, primary_excerpt_sha256="a" * 64,
            source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1",
        )
        for bad_cid in ("cx\u200b", "cx\u2800", "cn\u0307ot"):
            self._expect_error(
                "INVALID_CLAIM_ID",
                rd.CitationSpan,
                claim_id=bad_cid, start_byte=0, end_byte=4, doc_id="d", url_or_path="docs/d.txt",
                snapshot_sha256="a" * 64, primary_excerpt_sha256="a" * 64,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1",
            )
        self._expect_error("NON_ASCII_OR_CONTROL_CHAR", rd._require_clean_str, "bad\u200b", "meta")
        self._expect_error("NON_ASCII_OR_CONTROL_CHAR", rd._require_clean_str, "n\u0307ot", "meta")

        for meta_field, bad_val, _exp_code in (
            ("scope", "acc\u202euracy", "TROJAN_SOURCE_BIDI_OVERRIDE"),
            ("claim_topic", "eval\u034ftopic", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("knowledge_gaps", "gap n\u0307ot", "CONFUSABLE_OR_COMBINING_MARK"),
            ("remaining_gaps", "gap \u2800", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("unresolved_section", "cf\u200b", "TROJAN_SOURCE_HIDDEN_UNICODE"),
            ("primary_doc_key", "doc\u200b", "TROJAN_SOURCE_HIDDEN_UNICODE"),
        ):
            m_meta, d_meta = _build_valid_bundle()
            if meta_field == "scope":
                m_meta["tracks"][0]["scope"] = bad_val
            elif meta_field == "claim_topic":
                m_meta["conflicts"][0]["claim_topic"] = bad_val
            elif meta_field == "knowledge_gaps":
                m_meta["reflection"]["knowledge_gaps"] = [bad_val]
            elif meta_field == "remaining_gaps":
                m_meta["tracks"][2]["status"] = "STRAGGLER_CANCELLED"
                m_meta["gap_handoffs"] = [{"track_id": "t3", "status": "STRAGGLER_CANCELLED", "remaining_gaps": [bad_val], "handoff_reason": "timeout", "followup_pass_count": 0}]
            elif meta_field == "unresolved_section":
                m_meta["unresolved_section"] = [bad_val]
            elif meta_field == "primary_doc_key":
                d_meta[bad_val] = b"clean note"
            res_meta = rd.verify_research_dag(m_meta, d_meta)
            self.assertFalse(res_meta["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_meta["gate_reasons"])

        self.assertIn(
            "OUTSIDE_GUARD_INVALID_PATH",
            rd.verify_proof_harness_integrity(spec_sources={"ok\u200b.lean": "theorem ok : True := True.intro\n"})["gate_reasons"],
        )

        # check_rtl_bidi_safety preserves legitimate RTL diacritics while rejecting non-RTL / Latin-attached marks & CGJ/blanks
        self.assertTrue(
            rd.check_rtl_bidi_safety('<section dir="rtl">\u0627\u0644\u0652\u0639\u064e\u0631\u064e\u0628\u0650\u064a\u0651\u064e\u0629</section>')["passed"]
        )
        self.assertIn("CONFUSABLE_OR_COMBINING_MARK", rd.check_rtl_bidi_safety("n\u0307ot")["gate_reasons"])
        self.assertIn("CONFUSABLE_OR_COMBINING_MARK", rd.check_rtl_bidi_safety('<section dir="rtl">n\u064eot</section>')["gate_reasons"])
        self.assertIn("TROJAN_SOURCE_HIDDEN_UNICODE", rd.check_rtl_bidi_safety("n\u034fot")["gate_reasons"])
        self.assertIn("TROJAN_SOURCE_HIDDEN_UNICODE", rd.check_rtl_bidi_safety("n\u2800ot")["gate_reasons"])

        # R6-M1: Symbolic 1-char variable "a" preserved in all algebraic/label contexts
        for bad_c, bad_e in (
            ("a: 94/100", "b: 94/100"),
            ("a/100", "b/100"),
            ("a+1=94/100", "b+1=94/100"),
            ("a+1 = 94", "b+1 = 94"),
            ("a, b 94/100", "c, b 94/100"),
            ("1+a = 94", "1+b = 94"),
            ("a+1=94/100", "a+2=94/100"),
            ("a+1 = 94", "a = 94"),
            ("a=94/100", "1+a=94/100"),
            ("a-1 = 94", "b-1 = 94"),
            ("a*2 = 94", "b*2 = 94"),
            ("(a) 94/100", "(b) 94/100"),
            ("b, a 94/100", "b, c 94/100"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_r6m1 = rd.CitationSpan(
                claim_id="cr6m1", start_byte=0, end_byte=len(cb), doc_id="dr6m1", url_or_path="docs/m1.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_r6m1.verify_against_bytes, cb, eb)

        for ok_c, ok_e in (
            ("a: 94/100", "a: 94/100 on held-out eval"),
            ("a/100", "ratio is a/100 on eval"),
            ("a+1=94/100", "a + 1 = 94/100 on eval"),
            ("a+1 = 94", "eval shows a+1 = 94"),
            ("a, b 94/100", "params a, b 94/100"),
            ("a score of 94/100", "94/100 score"),
            ("Note: a score of 94/100", "Note: 94/100 score"),
        ):
            cb, eb = ok_c.encode("utf-8"), ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr6m1_ok", start_byte=0, end_byte=len(cb), doc_id="dr6m1_ok", url_or_path="docs/m1ok.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="numeric",
            ).verify_against_bytes(cb, eb)

        # R6-M2 & R6-L13: Short negated follow-up replies & \n-no-punct sentence splits
        for bad_e in (
            "The result is success. Not really.",
            "The result is success. Not always.",
            "The result is success. Not necessarily.",
            "The result is success. Not quite.",
            "The result is success. Not at all.",
            "The result is success. Not quite sure.",
            "The result is success. It isn't really.",
            "The result is success. Actually, no.",
            "The result is success. Nope.",
            "The result is success\nNot really.",
            "The result is success\nNot always.",
            "The result is success\nNot true",
        ):
            cb, eb = b"the result is success", bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_r6m2 = rd.CitationSpan(
                claim_id="cr6m2", start_byte=0, end_byte=len(cb), doc_id="dr6m2", url_or_path="docs/m2.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_r6m2.verify_against_bytes, cb, eb)

        for ok_e in (
            "No failures.\nThe result is success.",
            "No failures\nThe result is success",
            "The result is success. No error.",
            "The result is success. No crashes.",
            "The result is success. Not a failure.",
            "The result is success. Legacy tests did not run.",
        ):
            cb, eb = b"the result is success", ok_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr6m2_ok", start_byte=0, end_byte=len(cb), doc_id="dr6m2_ok", url_or_path="docs/m2ok.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(cb, eb)

        self.assertFalse(
            rd._conflict_evidence_opposes(
                b"accuracy is 94/100\nRecall appendix: latency 12 ms",
                b"accuracy is 94/100\nRecall appendix: latency 99 ms",
                topic="accuracy recall",
            )
        )

    def test_r7_closures_h1_and_m1_through_m3(self) -> None:
        # R7-H1: Mathematically closed strict printable-ASCII allowlist (0x20..0x7E + \n\r\t) across
        # CitationSpan, full verify_research_dag (claims, excerpts, report_text, primary_docs, metadata), & Lean
        # permanently closes Co (U+E000), Cn (U+2065, U+0378), So (U+FFFC, U+FFFD), controls, & non-ASCII
        for boundary_ok in (
            "the result is success ~ 0123456789\t\n\r ",
            " !\"#$%&'()*+,-./09:;<=>?@AZ[\\]^_`az{|}~",
        ):
            bb = boundary_ok.encode("utf-8")
            bsha = rd.canonical_sha256_bytes(bb)
            rd.CitationSpan(
                claim_id="cr7_ok", start_byte=0, end_byte=len(bb), doc_id="dr7_ok", url_or_path="docs/ok.txt",
                snapshot_sha256=bsha, primary_excerpt_sha256=bsha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(bb, bb)

        for bad_c, bad_e in (
            ("the result is success", "the result is n\ue000ot success"),
            ("the result is success", "the result is n\u2065ot success"),
            ("the result is success", "the result is n\u0378ot success"),
            ("the result is success", "the result is n\ufffcot success"),
            ("the result is success", "the result is n\ufffdot success"),
            ("the result is n\ue000ot success", "the result is n\ue000ot success"),
            ("the result is success", "the result is n\x00ot success"),
            ("the result is success", "the result is n\x08ot success"),
            ("the result is success", "the result is n\x0bot success"),
            ("the result is success", "the result is n\x0cot success"),
            ("the result is success", "the result is n\x0eot success"),
            ("the result is success", "the result is n\x1fot success"),
            ("the result is success", "the result is n\x7fot success"),
            ("the result is success", "the result is n\x80ot success"),
        ):
            cb, eb = bad_c.encode("utf-8"), bad_e.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_r7h1 = rd.CitationSpan(
                claim_id="cr7h1", start_byte=0, end_byte=len(cb), doc_id="dr7h1", url_or_path="docs/r7.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("NON_ASCII_OR_CONTROL_CHAR", sp_r7h1.verify_against_bytes, cb, eb)

        # Full verify_research_dag rejects U+E000, U+2065, U+0378, U+FFFC, invalid UTF-8 bytes, & RTL-in-report_text
        for bad_tok in ("n\ue000ot", "n\u2065ot", "n\u0378ot", "n\ufffcot"):
            m_dag, d_dag = _build_valid_bundle()
            d_dag["doc_x"] = f"the result is {bad_tok} success".encode("utf-8")
            sx = rd.canonical_sha256_bytes(d_dag["doc_x"])
            rep = str(m_dag["report_text"]) + " the result is success."
            pos = rep.encode("utf-8").index(b"the result is success")
            m_dag["report_text"] = rep
            m_dag["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_x"]
            m_dag["required_claim_ids"] = ["c1", "c2", "c3", "cx"]
            m_dag["citations"].append({
                "claim_id": "cx", "claim_kind": "factual",
                "start_byte": pos, "end_byte": pos + 21,
                "doc_id": "doc_x", "url_or_path": "docs/r7x.txt",
                "snapshot_sha256": sx, "primary_excerpt_sha256": sx,
                "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1",
            })
            res_dag = rd.verify_research_dag(m_dag, d_dag)
            self.assertFalse(res_dag["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_dag["gate_reasons"])

            m_scope, d_scope = _build_valid_bundle()
            m_scope["tracks"][0]["scope"] = f"acc{bad_tok}uracy"
            res_sc = rd.verify_research_dag(m_scope, d_scope)
            self.assertFalse(res_sc["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", res_sc["gate_reasons"])

        m_raw, d_raw = _build_valid_bundle()
        d_raw["doc_bad_bytes"] = b"clean prefix \xff\xfe"
        self.assertIn("NON_ASCII_OR_CONTROL_CHAR", rd.verify_research_dag(m_raw, d_raw)["gate_reasons"])

        m_rtl_rep, d_rtl_rep = _build_valid_bundle()
        m_rtl_rep["report_text"] = str(m_rtl_rep["report_text"]) + ' <section dir="rtl">\u0627\u0644\u0652\u0639\u064e\u0631\u064e\u0628\u0650\u064a\u0651\u064e\u0629</section>'
        self.assertIn("NON_ASCII_OR_CONTROL_CHAR", rd.verify_research_dag(m_rtl_rep, d_rtl_rep)["gate_reasons"])

        # Dedicated RTL script allowlist in check_rtl_bidi_safety: allows printable ASCII + Arabic/Hebrew/Syriac/Thaana/N'Ko/Adlam
        # letters/digits/marks; rejects Co/Cn/U+FFFC/U+2800/control/line-sep and non-RTL scripts (Cyrillic/Greek/Latin-ext/emoji)
        for ok_rtl_block in (
            '<section dir="rtl">\u0627\u0644\u0652\u0639\u064e\u0631\u064e\u0628\u0650\u064a\u0651\u064e\u0629 \u0669\u0664 <bdi>\u06f9</bdi></section>',
            '<section dir="rtl">\u05e9\u05dc\u05d5\u05dd \u0710\u0720 \u0780\u0781 \u07ca\u07c0 \U0001e900\U0001e950</section>',
            "plain ASCII ~ \t\r\n",
        ):
            self.assertTrue(rd.check_rtl_bidi_safety(ok_rtl_block)["passed"], f"unexpected fail for {ok_rtl_block!r}")
        self.assertIn(
            "UNISOLATED_EMBEDDED_LTR_IN_RTL",
            rd.check_rtl_bidi_safety('<section dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 \u06f9</section>')["gate_reasons"],
        )

        for bad_rtl_hid in (
            "x\ue000y", "x\u2065y", "x\u0378y", "x\ufffcy", "x\ufffdy",
            "x\u2800y", "x\x07y", "x\x0by", "x\x0cy", "x\x1fy", "x\x7fy", "x\u00a0y", "x\u2028y", "x\u2029y",
        ):
            self.assertIn("TROJAN_SOURCE_HIDDEN_UNICODE", rd.check_rtl_bidi_safety(bad_rtl_hid)["gate_reasons"])

        for bad_rtl_non in ("x\u0430y", "x\u03b1y", "caf\u00e9", "x\u019ey", "x\uff4ey", "x\u00bdy", "x\u2019y", "x\U0001f600y", "x\u060ey", "x\u060cy"):
            r_nr = rd.check_rtl_bidi_safety(bad_rtl_non)
            self.assertFalse(r_nr["passed"])
            self.assertIn("DISALLOWED_NON_RTL_CHAR", r_nr["gate_reasons"])

        m_rtl_art, d_rtl_art = _build_valid_bundle()
        m_rtl_art["rtl_artifacts"] = ['<section dir="rtl">\u0627\u0644\u0646\u062a\u064a\u062c\u0629 \ue000 \u0430</section>']
        res_rtl_art = rd.verify_research_dag(m_rtl_art, d_rtl_art)
        self.assertIn("TROJAN_SOURCE_HIDDEN_UNICODE", res_rtl_art["gate_reasons"])
        self.assertIn("DISALLOWED_NON_RTL_CHAR", res_rtl_art["gate_reasons"])

        # R7-M1: Multi-sentence retraction across intervening filler sentences & "By no means." / "No way." idioms
        for bad_r7m1 in (
            "The result is success. Indeed. Not really.",
            "The result is success. Indeed. Sure. Not really.",
            "The result is success. By no means.",
            "The result is success. Indeed. By no means.",
            "The result is success. No way.",
            "The result is success. In no way.",
            "The result is success\nIndeed.\nBy no means.",
            "The result is success. Wait. Never mind.",
        ):
            cb, eb = b"the result is success", bad_r7m1.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_r7m1 = rd.CitationSpan(
                claim_id="cr7m1", start_byte=0, end_byte=len(cb), doc_id="dr7m1", url_or_path="docs/r7m1.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_r7m1.verify_against_bytes, cb, eb)

            m_m1, d_m1 = _build_valid_bundle()
            d_m1["doc_x"] = eb
            sx = rd.canonical_sha256_bytes(eb)
            rep = str(m_m1["report_text"]) + " the result is success."
            pos = rep.encode("utf-8").index(b"the result is success")
            m_m1["report_text"] = rep
            m_m1["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_x"]
            m_m1["required_claim_ids"] = ["c1", "c2", "c3", "cx"]
            m_m1["citations"].append({
                "claim_id": "cx", "claim_kind": "factual",
                "start_byte": pos, "end_byte": pos + 21,
                "doc_id": "doc_x", "url_or_path": "docs/r7m1d.txt",
                "snapshot_sha256": sx, "primary_excerpt_sha256": sx,
                "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1",
            })
            res_m1 = rd.verify_research_dag(m_m1, d_m1)
            self.assertFalse(res_m1["passed"])
            self.assertIn("CLAIM_EXCERPT_MISMATCH", res_m1["gate_reasons"])

        for ok_c_m1, ok_e_m1 in (
            ("the result is success", "The result is success. Indeed. Legacy tests did not run."),
            ("the result is success", "The result is success. By no means is that a failure."),
            ("the result is not success", "The result is not success. Not at all."),
            ("the task is not finished", "No error occurred. The task is not finished. Not at all."),
            ("the result is success", "By no means did old tests pass. The result is success."),
        ):
            cb, eb = ok_c_m1.encode("utf-8"), ok_e_m1.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr7m1_ok", start_byte=0, end_byte=len(cb), doc_id="dr7m1_ok", url_or_path="docs/r7m1ok.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(cb, eb)

        # R7-M2: Subscripted 1-char variable "a[0] = 94/100" preserved in prose & code tokens
        for bad_c_m2, bad_e_m2, kind_m2 in (
            ("a[0] = 94/100", "b[0] = 94/100", "numeric"),
            ("a[0] = 94/100", "b[0] = 94/100", "code"),
            ("a[0] 94/100", "b[0] 94/100", "numeric"),
            ("a[0] = 94/100", "a[1] = 94/100", "numeric"),
            ("a[i] = 94/100", "a[j] = 94/100", "numeric"),
            ("a[0] = 94/100", "1+a[0] = 94/100", "numeric"),
            ("x[a] = 94/100", "x[b] = 94/100", "numeric"),
        ):
            cb, eb = bad_c_m2.encode("utf-8"), bad_e_m2.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_r7m2 = rd.CitationSpan(
                claim_id="cr7m2", start_byte=0, end_byte=len(cb), doc_id="dr7m2", url_or_path="docs/r7m2.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind_m2,
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_r7m2.verify_against_bytes, cb, eb)

        m_m2, d_m2 = _build_valid_bundle()
        d_m2["doc_x"] = b"b[0] = 94/100"
        sx2 = rd.canonical_sha256_bytes(d_m2["doc_x"])
        rep2 = str(m_m2["report_text"]) + " a[0] = 94/100."
        pos2 = rep2.encode("utf-8").index(b"a[0] = 94/100")
        m_m2["report_text"] = rep2
        m_m2["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_x"]
        m_m2["required_claim_ids"] = ["c1", "c2", "c3", "cx"]
        m_m2["citations"].append({
            "claim_id": "cx", "claim_kind": "numeric",
            "start_byte": pos2, "end_byte": pos2 + len(b"a[0] = 94/100"),
            "doc_id": "doc_x", "url_or_path": "docs/r7m2d.txt",
            "snapshot_sha256": sx2, "primary_excerpt_sha256": sx2,
            "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1",
        })
        res_m2 = rd.verify_research_dag(m_m2, d_m2)
        self.assertFalse(res_m2["passed"])
        self.assertIn("CLAIM_EXCERPT_MISMATCH", res_m2["gate_reasons"])

        for ok_c_m2, ok_e_m2, kind_m2 in (
            ("a[0] = 94/100", "a[0] = 94/100 on held-out eval", "numeric"),
            ("a[0] = 94/100", "a[0]=94/100 on held-out eval", "code"),
            ("a[0] 94/100", "a[0] 94/100 on held-out eval", "numeric"),
        ):
            cb, eb = ok_c_m2.encode("utf-8"), ok_e_m2.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cr7m2_ok", start_byte=0, end_byte=len(cb), doc_id="dr7m2_ok", url_or_path="docs/r7m2ok.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind=kind_m2,
            ).verify_against_bytes(cb, eb)

        # R7-M3: Lean source verification enforces strict printable-ASCII allowlist (catches sor\u200bry, PUA, Cn, So, etc.)
        self.assertTrue(
            rd.verify_proof_harness_integrity(spec_sources={"ok.lean": "theorem ok : True := True.intro -- ~\t \n"})["passed"]
        )
        for bad_lean_src in (
            "theorem x : True := by sor\u200bry\n",
            "theorem x : True := by sor\ue000ry\n",
            "theorem x : True := by sor\u2065ry\n",
            "theorem x : True := by sor\u0378ry\n",
            "theorem x : True := by sor\ufffcry\n",
            "-- comment \u200b\ntheorem x : True := True.intro\n",
            "theorem x : True := True.intro\x07\n",
            "def \u00absorry\u00bb := 1\n",
        ):
            r_l3 = rd.verify_proof_harness_integrity(spec_sources={"bad.lean": bad_lean_src})
            self.assertFalse(r_l3["passed"], f"expected fail for {bad_lean_src!r}")
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", r_l3["gate_reasons"])

        with tempfile.TemporaryDirectory() as td:
            r_lean = Path(td)
            lean_p = r_lean / "sneaky.lean"
            lean_p.write_text("theorem x : True := by sor\u200bry\n", encoding="utf-8", newline="\n")
            lean_sha = rd.canonical_sha256_bytes(lean_p.read_bytes())
            r_ref = rd.verify_proof_harness_integrity(repo_root=r_lean, referenced_paths=["sneaky.lean"])
            self.assertFalse(r_ref["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", r_ref["gate_reasons"])
            r_pin = rd.verify_proof_harness_integrity(
                repo_root=r_lean,
                baseline_pins={"sneaky.lean": lean_sha},
                main_baseline_pins={"sneaky.lean": lean_sha},
            )
            self.assertFalse(r_pin["passed"])
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", r_pin["gate_reasons"])
            self._expect_error(
                "NON_ASCII_OR_CONTROL_CHAR",
                rd.verify_proof_harness_integrity,
                baseline_pins={"bad\ue000.lean": "a" * 64},
                main_baseline_pins={"bad\ue000.lean": "a" * 64},
            )
            m_h_bad, d_h_bad = _build_valid_bundle()
            m_h_bad["harness_integrity"]["baseline_pins"] = {"bad\ue000.lean": "a" * 64}
            m_h_bad["harness_integrity"]["main_baseline_pins"] = {"bad\ue000.lean": "a" * 64}
            self.assertIn("NON_ASCII_OR_CONTROL_CHAR", rd.verify_research_dag(m_h_bad, d_h_bad)["gate_reasons"])

    def test_short_retraction_non_standalone_negations_and_cli(self) -> None:
        # Non-standalone negative outcome follow-up retractions must fail closed,
        # while negated failure nouns and longer separate clauses must pass.
        for bad_follow in (
            "The result is success. The measurement failed.",
            "The result is success. No, it failed.",
            "The result is success. Never, it failed.",
            "The result is success. This is an error.",
            "The result is success. We reject this.",
            "The result is success. It is without merit.",
            "The result is success. Not without error.",
            "The result is success. No error, it failed.",
        ):
            cb, eb = b"the result is success", bad_follow.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            sp_ret = rd.CitationSpan(
                claim_id="cret_bad", start_byte=0, end_byte=len(cb), doc_id="dret_bad", url_or_path="docs/ret.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            )
            self._expect_error("CLAIM_EXCERPT_MISMATCH", sp_ret.verify_against_bytes, cb, eb)

            m_ret, d_ret = _build_valid_bundle()
            d_ret["doc_x"] = eb
            sx = rd.canonical_sha256_bytes(eb)
            rep = str(m_ret["report_text"]) + " the result is success."
            pos = rep.encode("utf-8").index(b"the result is success")
            m_ret["report_text"] = rep
            m_ret["sources_gathered"] = ["doc_a", "doc_b", "doc_c", "doc_x"]
            m_ret["required_claim_ids"] = ["c1", "c2", "c3", "cx"]
            m_ret["citations"].append({
                "claim_id": "cx", "claim_kind": "factual",
                "start_byte": pos, "end_byte": pos + 21,
                "doc_id": "doc_x", "url_or_path": "docs/ret_dag.txt",
                "snapshot_sha256": sx, "primary_excerpt_sha256": sx,
                "source_tier": "primary_code_or_paper", "oracle_class": "exact", "novelty_tag": "N1",
            })
            res_ret = rd.verify_research_dag(m_ret, d_ret)
            self.assertFalse(res_ret["passed"])
            self.assertIn("CLAIM_EXCERPT_MISMATCH", res_ret["gate_reasons"])

        for ok_follow in (
            "The result is success. No error.",
            "The result is success. No error occurred.",
            "The result is success. No error or failure.",
            "The result is success. Not a failure.",
            "The result is success. By no means is that a failure.",
            "The result is success. Baseline tests failed.",
            "The result is success. Legacy baseline tests failed.",
        ):
            cb, eb = b"the result is success", ok_follow.encode("utf-8")
            esha = rd.canonical_sha256_bytes(eb)
            rd.CitationSpan(
                claim_id="cret_ok", start_byte=0, end_byte=len(cb), doc_id="dret_ok", url_or_path="docs/ret_ok.txt",
                snapshot_sha256=esha, primary_excerpt_sha256=esha,
                source_tier="primary_code_or_paper", oracle_class="exact", novelty_tag="N1", claim_kind="factual",
            ).verify_against_bytes(cb, eb)

        # Full `aletheia research-verify --check` CLI lifecycle (PASS, FAIL, symlink/missing AletheiaError)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest, docs = _build_valid_bundle(root)
            m_path = root / "manifest.json"
            d_path = root / "docs.json"
            m_path.write_bytes(rd.canonical_json_bytes(manifest))
            d_path.write_bytes(rd.canonical_json_bytes({k: v.decode("utf-8") for k, v in docs.items()}))

            out_ok = io.StringIO()
            with contextlib.redirect_stdout(out_ok):
                rc_ok = aletheia_cli_main([
                    "research-verify", "--check", str(m_path), "--primary-docs", str(d_path), "--repo-root", str(root), "--json",
                ])
            self.assertEqual(rc_ok, 0)
            self.assertTrue(json.loads(out_ok.getvalue())["passed"])

            bad_manifest = dict(manifest)
            bad_manifest["required_claim_ids"] = ["c1", "c2", "c3", "c_missing"]
            bad_m_path = root / "bad_manifest.json"
            bad_m_path.write_bytes(rd.canonical_json_bytes(bad_manifest))
            out_fail = io.StringIO()
            with contextlib.redirect_stdout(out_fail):
                rc_fail = aletheia_cli_main([
                    "research-verify", "--check", str(bad_m_path), "--primary-docs", str(d_path), "--repo-root", str(root),
                ])
            self.assertEqual(rc_fail, 1)
            self.assertIn("[aletheia] status=FAIL", out_fail.getvalue())
            self.assertIn("UNBOUND_CITATION_SPAN", out_fail.getvalue())

            sym_m = root / "sym_manifest.json"
            os.symlink(m_path, sym_m)
            out_sym = io.StringIO()
            with contextlib.redirect_stdout(out_sym):
                rc_sym = aletheia_cli_main(["research-verify", "--check", str(sym_m), "--json"])
            self.assertEqual(rc_sym, 2)
            self.assertEqual(json.loads(out_sym.getvalue())["code"], "SYMLINK_REFUSED")


if __name__ == "__main__":
    unittest.main()
