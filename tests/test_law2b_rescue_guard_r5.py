#!/usr/bin/env python3
"""
R5 Adversarial & Regression Test Suite for `aletheia.law2b_rescue_guard`
(`CS-34: Law 2b Transform-Before-Close Guard`).

Verifies:
  1. Positive adversarial controls (premature abandonment caught):
     - Premature `FALSIFIED` closure of near-miss / wins-1-regime / partial-metric /
       strong-internal-signal / beats-baseline-subset / fractional-gate-pass hypotheses
       with ZERO transform rescues and ZERO explicit mathematical obstructions.
     - Negation-evasion controls ("without higher-order derivative", "no obstruction proved",
       "skipped coordinate transform", "0 transforms attempted").
     - Unicode zero-width (`\u200b`, `\u200c`), hidden `U+034F`, curly quote, and NFKC
       fullwidth obfuscation evasion.
     - Anti-oversimplification guard (Theorem 3): closing a multi-part biological/physical
       system purely from a `1`-DOF isolated ablation as full-system impossibility (`ALERT`)
       or unscoped (`WARNING`) without `SimplifiedModelScope`, obstruction, or coupling.
  2. Negative controls (zero false positives — Law 3/4 honesty preserved):
     - Honest `FALSIFIED` after any of the 5 canonical transform rescue families
       (`CoordinateOrGaugeSplit`, `HigherOrderDerivative`, `ScaleOrKrylovThreshold`,
       `MultiPartCoupling`, `DualOrPreconditioner`) fails under matched controls.
     - Honest `FALSIFIED` backed by an explicit mathematical/physical obstruction proof.
     - Clean `NoSignal` falsification.
     - Clean `SimplifiedModelScope` / `DATA_SCOPE_LIMIT` scoped 1-DOF bio closure.
     - Non-`FALSIFIED` verdicts (`VERIFIED`, `PARTIAL`, `RESCUED`), `FALSIFIED_OR_HELD_HONEST`,
       negated `"not falsified"`, rule-doc framing, fenced code blocks.
  3. Structured verdict JSON (`diagnose_law2b_verdict_json`), study report Markdown
     (`diagnose_law2b_report`), `AUDIT_LOG.md` table scanner (`diagnose_law2b_audit_log`),
     `aletheia diagnose --check-law2b` (preserving default 12-pattern compatibility),
     and `aletheia law2b-check` CLI + module `main()` exit codes.
  4. Fail-closed R1/R3/Zone-B hardening & exact boundary checks covering every `law2b_require`
     site for 100% `--guards law2b_require` R5 mutation kill rate.

Zero external dependencies. Zero bare asserts. 100% R4 parity (`-I -B`, `-I -O -B`, `-I -B -W error`).
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import cli, diagnose, law2b_rescue_guard
from aletheia.scaffold import init_workspace
from aletheia.strict_io import AletheiaError, write_lf_text


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli.main(argv)
    return rc, out.getvalue(), err.getvalue()


def _run_mod_main(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = law2b_rescue_guard.main(argv)
    return rc, out.getvalue(), err.getvalue()


class TestLaw2bRescueGuardR5(unittest.TestCase):
    def test_01_positive_premature_closures_all_caught(self) -> None:
        premature_cases = [
            (
                "wins_1_regime",
                "Verdict: FALSIFIED. The hypothesis wins 1 regime cleanly, but overall score missed; abandoned.",
            ),
            (
                "partial_metric_lift",
                "Verdict: FALSIFIED_RAW. Strong partial metric lift in low noise, closing track now.",
            ),
            (
                "near_miss_slightly_off",
                "Closed as FALSIFIED: initial fit was slightly off (near-miss) so we moved on.",
            ),
            (
                "strong_internal_signal",
                "N0_FALSIFIED. Observed a strong internal signal in the residual, yet dismissed as dead end.",
            ),
            (
                "beats_baseline_subset",
                "Killed as FALSIFIED: beats baseline in low regime, failed full grid.",
            ),
            (
                "fractional_gates_passed",
                "Verdict: FALSIFIED. Passed 2/5 gates with clear structure, shutting down pursuit.",
            ),
            (
                "regime_dependent_gain",
                "Abandoned the hypothesis after observing a regime-dependent gain that missed global bar.",
            ),
            (
                "negated_transform_evasion",
                "Verdict: FALSIFIED. Near-miss with partial win; closed without higher-order derivative rescue.",
            ),
            (
                "negated_obstruction_evasion",
                "Verdict: FALSIFIED. Initially promising signal; closed with no obstruction proved and skipped gauge split.",
            ),
            (
                "zero_width_unicode_evasion",
                "Verdict: FALS\u200bIFIED. Wins\u200c 1 reg\u034fime with strong internal signal.",
            ),
            (
                "fullwidth_nfkc_evasion",
                "Verdict: \uff26\uff21\uff2c\uff33\uff29\uff26\uff29\uff25\uff24. Near-miss that beats baseline on subset.",
            ),
            (
                "curly_quote_evasion",
                "Verdict: FALSIFIED. Near\u2013miss with partial win; didn\u2019t attempt coordinate transform.",
            ),
        ]
        for label, txt in premature_cases:
            res = law2b_rescue_guard.detect_premature_closure(txt, context=label)
            _req(res["status"] == "ALERT" and res["premature_closure"] is True, f"missed {label}: {res}")
            _req(res["risk_score"] == 90, f"unexpected risk for {label}: {res}")
            _req(res["reason_code"] == "CS34_PREMATURE_FALSIFIED_ABANDONMENT", f"wrong reason for {label}: {res}")
            _req(len(res["promising_signals"]) >= 1, f"empty promising_signals for {label}: {res}")

    def test_02_oversimplification_guard_catches_1dof_bio_overclaims(self) -> None:
        # Global impossibility overclaim from 1-DOF isolated bio ablation -> ALERT (80)
        global_overclaim = (
            "Verdict: FALSIFIED. Our 1-DOF isolated ablation of the biological mechanism failed, "
            "proving full-system impossibility."
        )
        res_g = law2b_rescue_guard.detect_premature_closure(global_overclaim, context="bio_global")
        _req(res_g["status"] == "ALERT" and res_g["premature_closure"] is True, f"missed global overclaim: {res_g}")
        _req(res_g["risk_score"] == 80, f"expected risk=80: {res_g}")
        _req(res_g["reason_code"] == "CS34_OVERSIMPLIFIED_GLOBAL_CLOSURE", f"wrong reason: {res_g}")
        _req(res_g["oversimplified_1dof_multipart"] is True, f"flag false: {res_g}")

        # Unscoped 1-DOF isolated bio ablation closure without SimplifiedModelScope -> WARNING (40)
        unscoped = (
            "Verdict: FALSIFIED. Tested the cellular pathway using a 1-DOF isolated ablation "
            "and observed zero effect."
        )
        res_u = law2b_rescue_guard.detect_premature_closure(unscoped, context="bio_unscoped")
        _req(res_u["status"] == "WARNING" and res_u["premature_closure"] is True, f"missed unscoped bio: {res_u}")
        _req(res_u["risk_score"] == 40, f"expected risk=40: {res_u}")
        _req(res_u["reason_code"] == "CS34_OVERSIMPLIFIED_UNSCOPED_CLOSURE", f"wrong reason: {res_u}")

        # Properly scoped with SimplifiedModelScope -> CLEAR (0)
        scoped = (
            "Verdict: FALSIFIED. Tested the cellular pathway using a 1-DOF isolated ablation; "
            "flagged SimplifiedModelScope (does not rule out coupled multi-part dynamics)."
        )
        res_s = law2b_rescue_guard.detect_premature_closure(scoped, context="bio_scoped")
        _req(res_s["status"] == "CLEAR" and res_s["premature_closure"] is False, f"FP on scoped bio: {res_s}")
        _req(res_s["risk_score"] == 0 and res_s["reason_code"] == "CS34_CLEAR_SIMPLIFIED_SCOPE_HONEST", f"bad scoped: {res_s}")

        # Coupled multi-part ablation tested -> CLEAR (0)
        coupled = (
            "Verdict: FALSIFIED. Initial 1-DOF isolated ablation of the metabolic pathway failed; "
            "subsequent MultiPartCoupling with coupled subsystems also failed matched controls."
        )
        res_c = law2b_rescue_guard.detect_premature_closure(coupled, context="bio_coupled")
        _req(res_c["status"] == "CLEAR" and res_c["premature_closure"] is False, f"FP on coupled bio: {res_c}")
        _req(res_c["risk_score"] == 0, f"nonzero risk on coupled bio: {res_c}")

    def test_03_negative_controls_honest_closures_clear(self) -> None:
        clean_cases = [
            (
                "post_coord_gauge_split",
                "Verdict: FALSIFIED. Wins 1 regime initially; we attempted a coordinate transform and "
                "gauge split, both failed matched controls.",
                "CS34_CLEAR_POST_RESCUE_HONEST",
            ),
            (
                "post_higher_order_deriv",
                "Verdict: FALSIFIED. Initially promising near-miss; tested HigherOrderDerivative "
                "(vel -> accel -> jerk), still failed null controls.",
                "CS34_CLEAR_POST_RESCUE_HONEST",
            ),
            (
                "post_scale_krylov",
                "Verdict: FALSIFIED. Partial win in low regime; ran Krylov threshold and scale sweep "
                "across 5 orders of magnitude, failed controls.",
                "CS34_CLEAR_POST_RESCUE_HONEST",
            ),
            (
                "post_multipart_coupling",
                "Verdict: FALSIFIED. Partial signal on 1-DOF slice; restored MultiPartCoupling across "
                "all 4 interacting subsystems and still failed.",
                "CS34_CLEAR_POST_RESCUE_HONEST",
            ),
            (
                "post_dual_preconditioner",
                "Verdict: FALSIFIED. Strong internal signal in primal form; tried Schur complement and "
                "dual formulation preconditioner, still failed matched controls.",
                "CS34_CLEAR_POST_RESCUE_HONEST",
            ),
            (
                "obstruction_structural",
                "Verdict: FALSIFIED. Wins 1 regime, closed cleanly after structural obstruction proved "
                "(Farkas dual certificate verified).",
                "CS34_CLEAR_OBSTRUCTION_BACKED_HONEST",
            ),
            (
                "obstruction_after_clause_sep",
                "Verdict: FALSIFIED. Near-miss with no shortcut taken. Structural obstruction proved via conservation law.",
                "CS34_CLEAR_OBSTRUCTION_BACKED_HONEST",
            ),
            (
                "pure_no_signal",
                "Verdict: FALSIFIED. Zero signal across all seeds; no promising signal observed anywhere.",
                "CS34_CLEAR_NO_PROMISING_SIGNAL",
            ),
            (
                "not_falsified_verified",
                "Verdict: VERIFIED. Wins 1 regime and rescued via HigherOrderDerivative; not falsified.",
                "CS34_CLEAR_NO_FALSIFIED_CLOSURE",
            ),
            (
                "composite_audit_tag",
                "Audit result: PASS (34/34), FALSIFIED_OR_HELD_HONEST; wins 1 regime in control.",
                "CS34_CLEAR_NO_FALSIFIED_CLOSURE",
            ),
            (
                "rule_doc_framing",
                "CS-34 detects premature FALSIFIED closures when a hypothesis wins 1 regime with no rescue.",
                "CS34_CLEAR_RULE_DOC_FRAMING",
            ),
            (
                "fenced_code_example",
                "Law 2b example block:\n```text\nVerdict: FALSIFIED. Wins 1 regime, abandoned.\n```\n",
                "CS34_CLEAR_NO_FALSIFIED_CLOSURE",
            ),
        ]
        for label, txt, expected_reason in clean_cases:
            res = law2b_rescue_guard.detect_premature_closure(txt, context=label)
            _req(res["status"] == "CLEAR" and res["premature_closure"] is False, f"FP on {label}: {res}")
            _req(res["risk_score"] == 0, f"nonzero risk on {label}: {res}")
            _req(res["reason_code"] == expected_reason, f"wrong reason on {label}: got {res['reason_code']} want {expected_reason}")

    def test_04_structured_verdict_json_all_branches_and_guards(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_cs34_json_") as td:
            d = Path(td)

            # 1. Premature closure in structured JSON -> ALERT (90)
            p_prem = d / "premature.json"
            write_lf_text(
                p_prem,
                json.dumps({
                    "verdict": "FALSIFIED",
                    "signal_strength": "PromisingOrPartial",
                    "transform_rescues": [],
                    "obstruction_cert": None,
                    "subsystem_count": 1,
                    "tested_dof": 1,
                    "closure_scope": "SimplifiedModelScope",
                }),
            )
            r_prem = law2b_rescue_guard.diagnose_law2b_verdict_json(p_prem)
            _req(r_prem["status"] == "ALERT" and r_prem["risk_score"] == 90, f"missed JSON premature: {r_prem}")

            # 2. Oversimplified multi-part 1-DOF claiming FullSystemImpossibility -> ALERT (80)
            p_over = d / "oversimp.json"
            write_lf_text(
                p_over,
                json.dumps({
                    "verdict": "FALSIFIED",
                    "signal_strength": "NoSignal",
                    "transform_rescues": [],
                    "obstruction_cert": {"invariance_checked": True, "is_hard_impossibility": False},
                    "subsystem_count": 2,
                    "tested_dof": 1,
                    "closure_scope": "FullSystemImpossibility",
                }),
            )
            r_over = law2b_rescue_guard.diagnose_law2b_verdict_json(p_over)
            _req(r_over["status"] == "ALERT" and r_over["risk_score"] == 80, f"missed JSON oversimp: {r_over}")
            _req(r_over["reason_code"] == "CS34_OVERSIMPLIFIED_GLOBAL_CLOSURE", f"wrong reason: {r_over}")

            # 3. Coupled multi-part (tested_dof=2) -> CLEAR (0)
            p_coup = d / "coupled.json"
            write_lf_text(
                p_coup,
                json.dumps({
                    "verdict": "FALSIFIED",
                    "signal_strength": "PromisingOrPartial",
                    "transform_rescues": ["MultiPartCoupling"],
                    "obstruction_cert": None,
                    "subsystem_count": 2,
                    "tested_dof": 2,
                    "closure_scope": "FullSystemImpossibility",
                }),
            )
            r_coup = law2b_rescue_guard.diagnose_law2b_verdict_json(p_coup)
            _req(r_coup["status"] == "CLEAR" and r_coup["risk_score"] == 0, f"FP coupled JSON: {r_coup}")
            _req(r_coup["reason_code"] == "CS34_CLEAR_POST_RESCUE_HONEST", f"wrong reason: {r_coup}")

            # 4. Valid obstruction cert -> CLEAR (0) even on 1-DOF multi-part FullSystemImpossibility
            p_obs = d / "obs.json"
            write_lf_text(
                p_obs,
                json.dumps({
                    "verdict": "FALSIFIED",
                    "signal_strength": "PromisingOrPartial",
                    "transform_rescues": [],
                    "obstruction_cert": {"invariance_checked": True, "is_hard_impossibility": True},
                    "subsystem_count": 5,
                    "tested_dof": 1,
                    "closure_scope": "FullSystemImpossibility",
                }),
            )
            r_obs = law2b_rescue_guard.diagnose_law2b_verdict_json(p_obs)
            _req(r_obs["status"] == "CLEAR" and r_obs["risk_score"] == 0, f"FP obstruction JSON: {r_obs}")
            _req(r_obs["reason_code"] == "CS34_CLEAR_OBSTRUCTION_BACKED_HONEST", f"wrong reason: {r_obs}")

            # 5. Pure NoSignal + SimplifiedModelScope + summary premature leak caught via summary fallback!
            p_sum = d / "summary_leak.json"
            write_lf_text(
                p_sum,
                json.dumps({
                    "verdict": "FALSIFIED",
                    "signal_strength": "NoSignal",
                    "transform_rescues": [],
                    "subsystem_count": 1,
                    "tested_dof": 1,
                    "closure_scope": "SimplifiedModelScope",
                    "summary": "Verdict: FALSIFIED. Actually wins 1 regime with strong internal signal.",
                }),
            )
            r_sum = law2b_rescue_guard.diagnose_law2b_verdict_json(p_sum)
            _req(r_sum["status"] == "ALERT" and r_sum["risk_score"] == 90, f"missed summary fallback: {r_sum}")

            # 6. Clean NoSignal JSON -> CLEAR
            p_clean = d / "clean_nosig.json"
            write_lf_text(
                p_clean,
                json.dumps({
                    "verdict": "FALSIFIED",
                    "signal_strength": "NoSignal",
                    "transform_rescues": [],
                    "subsystem_count": 1,
                    "tested_dof": 0,
                    "closure_scope": "SimplifiedModelScope",
                    "summary": "Pure noise baseline across all seeds.",
                }),
            )
            r_clean = law2b_rescue_guard.diagnose_law2b_verdict_json(p_clean)
            _req(r_clean["status"] == "CLEAR" and r_clean["reason_code"] == "CS34_CLEAR_NO_PROMISING_SIGNAL", f"FP clean: {r_clean}")

            # 7. Fail-closed schema validation guards on verdict JSON (kills every law2b_require mutant!)
            bad_payloads = [
                ("bad_verdict", {"verdict": 123}, "CS34_INVALID_VERDICT_TYPE"),
                ("bad_signal", {"verdict": "FALSIFIED", "signal_strength": 1}, "CS34_INVALID_SIGNAL_TYPE"),
                ("bad_rescues_type", {"verdict": "FALSIFIED", "transform_rescues": "HigherOrderDerivative"}, "CS34_INVALID_RESCUES_TYPE"),
                ("bad_rescue_item", {"verdict": "FALSIFIED", "transform_rescues": [123]}, "CS34_INVALID_RESCUE_ITEM"),
                ("unknown_family", {"verdict": "FALSIFIED", "transform_rescues": ["MagicEpicycle"]}, "CS34_UNKNOWN_TRANSFORM_FAMILY"),
                ("bad_obs_type", {"verdict": "FALSIFIED", "obstruction_cert": "yes"}, "CS34_INVALID_OBSTRUCTION_TYPE"),
                ("bad_obs_flags", {"verdict": "FALSIFIED", "obstruction_cert": {"invariance_checked": 1, "is_hard_impossibility": True}}, "CS34_INVALID_OBSTRUCTION_FLAGS"),
                ("bad_subsystems_bool", {"verdict": "FALSIFIED", "subsystem_count": True}, "CS34_INVALID_SUBSYSTEM_COUNT"),
                ("bad_subsystems_neg", {"verdict": "FALSIFIED", "subsystem_count": -1}, "CS34_INVALID_SUBSYSTEM_COUNT"),
                ("bad_dof_neg", {"verdict": "FALSIFIED", "tested_dof": -1}, "CS34_INVALID_TESTED_DOF"),
                ("bad_scope", {"verdict": "FALSIFIED", "closure_scope": "GlobalMaybe"}, "CS34_INVALID_CLOSURE_SCOPE"),
                ("bad_summary", {"verdict": "FALSIFIED", "summary": 42}, "CS34_INVALID_SUMMARY_TYPE"),
            ]
            for label, payload, exp_code in bad_payloads:
                bp = d / f"{label}.json"
                write_lf_text(bp, json.dumps(payload))
                try:
                    law2b_rescue_guard.diagnose_law2b_verdict_json(bp)
                except AletheiaError as exc:
                    _req(exc.code == exp_code, f"{label}: got {exc.code} want {exp_code}")
                else:
                    raise AssertionError(f"bad verdict JSON survived: {label}")

    def test_05_report_audit_log_diagnose_and_cli_integration(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_cs34_int_") as td:
            ws = Path(td) / "exp"
            init_workspace(ws, domain="biology")

            # Default diagnose preserves exact 12-pattern compatibility!
            diag_default = diagnose.diagnose_expedition(ws)
            _req(len(diag_default["patterns"]) == 12, f"default diagnose pattern count changed: {len(diag_default['patterns'])}")

            # Clean expedition with --check-law2b appends CS-34 as pattern #13 (CLEAR, risk=0)
            diag_clean = diagnose.diagnose_expedition(ws, include_law2b=True)
            _req(len(diag_clean["patterns"]) == 13, f"expected 13 patterns with include_law2b: {len(diag_clean['patterns'])}")
            cs34 = [p for p in diag_clean["patterns"] if p["id"] == "CS-34"][0]
            _req(cs34["status"] == "CLEAR" and cs34["risk_score"] == 0, f"clean ws CS-34 failed: {cs34}")

            # Append an honest obstruction row and a premature abandonment row to AUDIT_LOG.md
            audit_log = ws / "verification" / "AUDIT_LOG.md"
            existing = audit_log.read_text(encoding="utf-8")
            write_lf_text(
                audit_log,
                existing
                + "| **AUDIT-901** | 2026-12-04 | probe | Near-miss wins 1 regime | Structural obstruction proved | exact | N0 | FALSIFIED | report1.md |\n"
                + "| **AUDIT-902** | 2026-12-04 | probe | Hypothesis wins 1 regime with strong internal signal | Baseline only | sampled | N0 | FALSIFIED | report2.md |\n",
            )
            diag_bad = diagnose.diagnose_expedition(ws, include_law2b=True)
            cs34_bad = [p for p in diag_bad["patterns"] if p["id"] == "CS-34"][0]
            _req(cs34_bad["status"] == "ALERT" and cs34_bad["risk_score"] == 90, f"missed AUDIT_LOG premature row: {cs34_bad}")
            _req(len(cs34_bad["evidence"]) == 1 and "AUDIT-902" in cs34_bad["evidence"][0], f"wrong evidence: {cs34_bad}")

            # Report file scanner
            rep = ws / "premature_report.md"
            write_lf_text(rep, "# Study Report\nVerdict: FALSIFIED. Wins 1 regime with near-miss signal, abandoned.\n")
            rep_res = law2b_rescue_guard.diagnose_law2b_report(rep)
            _req(rep_res["status"] == "ALERT" and rep_res["risk_score"] == 90, f"report scan failed: {rep_res}")

            # CLI tests: `aletheia law2b-check` and `aletheia diagnose --check-law2b`
            rc_st, out_st, _ = _run_cli(["law2b-check", "--self-test", "--json"])
            _req(rc_st == 0 and json.loads(out_st)["self_test_passed"] is True, f"cli self-test failed: {rc_st} {out_st}")

            rc_al, out_al, _ = _run_cli([
                "law2b-check",
                "--snippet-text",
                "Verdict: FALSIFIED. Wins 1 regime cleanly, abandoned without testing transforms.",
                "--json",
            ])
            _req(rc_al == 1 and json.loads(out_al)["status"] == "ALERT", f"cli snippet alert failed: {rc_al} {out_al}")

            rc_cl, out_cl, _ = _run_cli([
                "law2b-check",
                "--snippet-text",
                "Verdict: FALSIFIED. Near-miss; tested HigherOrderDerivative (vel -> accel -> jerk), still failed.",
                "--json",
            ])
            _req(rc_cl == 0 and json.loads(out_cl)["status"] == "CLEAR", f"cli snippet clear failed: {rc_cl} {out_cl}")

            rc_rep, out_rep, _ = _run_cli(["law2b-check", "--report", str(rep), "--json"])
            _req(rc_rep == 1 and json.loads(out_rep)["id"] == "CS-34", f"cli report check failed: {rc_rep} {out_rep}")

            rc_no, _, _ = _run_cli(["law2b-check", "--json"])
            _req(rc_no == 2, f"cli no-input must exit 2: {rc_no}")

            rc_d, out_d, _ = _run_cli(["diagnose", str(ws), "--check-law2b", "--json"])
            _req(rc_d == 1, f"diagnose --check-law2b on premature ws should exit 1: {rc_d}")
            d_obj = json.loads(out_d)
            _req(any(p["id"] == "CS-34" and p["status"] == "ALERT" for p in d_obj["patterns"]), f"missing CS-34 in diagnose: {d_obj}")

            # Module standalone `main()` tests (compact + --json + error RC=2)
            rc_m1, out_m1, _ = _run_mod_main(["--self-test"])
            _req(rc_m1 == 0 and json.loads(out_m1)["self_test_passed"] is True, f"mod self-test failed: {rc_m1}")
            rc_m2, out_m2, _ = _run_mod_main(["--snippet-text", "Verdict: FALSIFIED. Near-miss wins 1 regime.", "--json"])
            _req(rc_m2 == 1 and json.loads(out_m2)["status"] == "ALERT", f"mod snippet failed: {rc_m2}")
            rc_m3, out_m3, _ = _run_mod_main(["--report", str(rep)])
            _req(rc_m3 == 1 and json.loads(out_m3)["status"] == "ALERT", f"mod report failed: {rc_m3}")
            rc_m4, out_m4, _ = _run_mod_main(["--json"])
            _req(rc_m4 == 2 and json.loads(out_m4)["error_code"] == "CS34_NO_INPUT", f"mod no-input failed: {rc_m4}")

    def test_06_r1_r3_boundaries_and_io_hardening(self) -> None:
        # Exact status threshold boundaries (kills >= <-> > boundary mutants!)
        _req(law2b_rescue_guard._status_from_risk(60) == "ALERT", "boundary 60 must be ALERT")
        _req(law2b_rescue_guard._status_from_risk(59) == "WARNING", "boundary 59 must be WARNING")
        _req(law2b_rescue_guard._status_from_risk(25) == "WARNING", "boundary 25 must be WARNING")
        _req(law2b_rescue_guard._status_from_risk(24) == "CLEAR", "boundary 24 must be CLEAR")

        # Strict non-neg int helper exact boundary (0 vs -1 vs bool)
        _req(law2b_rescue_guard._is_strict_nonneg_int(0) is True, "0 must be valid nonneg int")
        _req(law2b_rescue_guard._is_strict_nonneg_int(-1) is False, "-1 must be invalid")
        _req(law2b_rescue_guard._is_strict_nonneg_int(False) is False, "bool must be invalid")

        # Non-str / blank context guards
        for bad_txt in (None, 123, ["FALSIFIED"]):
            try:
                law2b_rescue_guard.detect_premature_closure(bad_txt)  # type: ignore[arg-type]
            except AletheiaError as exc:
                _req(exc.code == "CS34_NON_STRING_TEXT", f"wrong code: {exc.code}")
            else:
                raise AssertionError(f"non-string survived: {bad_txt!r}")

        try:
            law2b_rescue_guard.detect_premature_closure("ok", context="   ")
        except AletheiaError as exc:
            _req(exc.code == "CS34_INVALID_CONTEXT", f"wrong context code: {exc.code}")
        else:
            raise AssertionError("blank context survived")

        # I/O hardening: non-Path, missing file, symlink (O_NOFOLLOW), directory, size boundary, invalid UTF-8
        try:
            law2b_rescue_guard._read_regular_utf8("/tmp/not_a_path")  # type: ignore[arg-type]
        except AletheiaError as exc:
            _req(exc.code == "CS34_INVALID_PATH", f"wrong path code: {exc.code}")
        else:
            raise AssertionError("str path survived")

        with tempfile.TemporaryDirectory(prefix="aletheia_cs34_io_") as td:
            d = Path(td)
            reg = d / "exact.txt"
            reg.write_bytes(b"abcde")
            # Exact max_bytes boundary: 5 <= 5 passes, 5 > 4 fails!
            _req(law2b_rescue_guard._read_regular_utf8(reg, max_bytes=5) == "abcde", "exact max_bytes failed")
            try:
                law2b_rescue_guard._read_regular_utf8(reg, max_bytes=4)
            except AletheiaError as exc:
                _req(exc.code == "CS34_FILE_TOO_LARGE", f"wrong size code: {exc.code}")
            else:
                raise AssertionError("oversized file survived")

            # Directory fails S_ISREG
            try:
                law2b_rescue_guard._read_regular_utf8(d)
            except AletheiaError as exc:
                _req(exc.code == "CS34_NON_REGULAR_FILE", f"wrong dir code: {exc.code}")
            else:
                raise AssertionError("directory survived")

            # Symlink rejected via O_NOFOLLOW
            link = d / "sym.txt"
            link.symlink_to(reg)
            try:
                law2b_rescue_guard._read_regular_utf8(link)
            except AletheiaError as exc:
                _req(exc.code == "CS34_OPEN_FAILED", f"wrong symlink code: {exc.code}")
            else:
                raise AssertionError("symlink survived")

            # Invalid UTF-8 rejected
            bad_utf8 = d / "bad.bin"
            bad_utf8.write_bytes(b"\xff\xfe\xfd")
            try:
                law2b_rescue_guard._read_regular_utf8(bad_utf8)
            except AletheiaError as exc:
                _req(exc.code == "CS34_INVALID_UTF8", f"wrong utf8 code: {exc.code}")
            else:
                raise AssertionError("invalid utf8 survived")

            # max_rows exact boundary in diagnose_law2b_audit_log (1 passes, 0 fails)
            log = d / "AUDIT_LOG.md"
            write_lf_text(log, "| ID | T | W | H | M | O | N | V | A |\n|---|---|---|---|---|---|---|---|---|\n")
            _req(law2b_rescue_guard.diagnose_law2b_audit_log(log, max_rows=1)["risk_score"] == 0, "max_rows=1 failed")
            try:
                law2b_rescue_guard.diagnose_law2b_audit_log(log, max_rows=0)
            except AletheiaError as exc:
                _req(exc.code == "CS34_INVALID_MAX_ROWS", f"wrong max_rows code: {exc.code}")
            else:
                raise AssertionError("max_rows=0 survived")

            # Missing expedition dir in check_law2b_pattern
            try:
                law2b_rescue_guard.check_law2b_pattern(d / "does_not_exist")
            except AletheiaError as exc:
                _req(exc.code == "EXPEDITION_DIR_NOT_FOUND", f"wrong exp dir code: {exc.code}")
            else:
                raise AssertionError("missing expedition_dir survived")

            # check_law2b_pattern with verdict_json_path & snippet_text directly
            vp = d / "v_prem.json"
            write_lf_text(vp, json.dumps({"verdict": "FALSIFIED", "signal_strength": "PromisingOrPartial"}))
            pat_v = law2b_rescue_guard.check_law2b_pattern(verdict_json_path=vp)
            _req(pat_v["status"] == "ALERT" and pat_v["risk_score"] == 90, f"pattern verdict_json failed: {pat_v}")
            pat_s = law2b_rescue_guard.check_law2b_pattern(
                snippet_text="Verdict: FALSIFIED. Wins 1 regime cleanly, abandoned."
            )
            _req(pat_s["status"] == "ALERT" and pat_s["risk_score"] == 90, f"pattern snippet failed: {pat_s}")

    def test_07_r2_adversarial_regressions_p0_2_p1_7_p1_10_to_p1_13(self) -> None:
        # P0-2: FIFO non-blocking, symlinked ancestor dir, and simulated gVisor O_NOFOLLOW strip
        with tempfile.TemporaryDirectory(prefix="aletheia_cs34_r2_") as td:
            root = Path(td)
            real_dir = root / "real_dir"
            real_dir.mkdir()
            rep = real_dir / "report.md"
            write_lf_text(rep, "Verdict: FALSIFIED. Wins 1 regime, abandoned.\n")
            sym_dir = root / "sym_dir"
            sym_dir.symlink_to(real_dir, target_is_directory=True)
            fifo_p = root / "trap.fifo"
            os.mkfifo(fifo_p)

            t0 = time.perf_counter()
            with self.assertRaises(AletheiaError):
                law2b_rescue_guard.diagnose_law2b_report(fifo_p)
            _req(time.perf_counter() - t0 < 0.25, "law2b FIFO blocked!")

            with self.assertRaises(AletheiaError):
                law2b_rescue_guard.diagnose_law2b_report(sym_dir / "report.md")

            orig_open = os.open

            def _gvisor_open(p: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
                stripped = flags & ~os.O_NOFOLLOW
                if dir_fd is None:
                    return orig_open(p, stripped, mode)  # type: ignore[arg-type]
                return orig_open(p, stripped, mode, dir_fd=dir_fd)  # type: ignore[arg-type]

            with mock.patch("os.open", side_effect=_gvisor_open):
                with self.assertRaises(AletheiaError):
                    law2b_rescue_guard.diagnose_law2b_report(sym_dir / "report.md")

            # P1-12: Verdict JSON bypasses & NOT FALSIFIED FP
            for label, payload in (
                (
                    "held_honest_with_promising_no_rescue",
                    {"verdict": "FALSIFIED_OR_HELD_HONEST", "signal_strength": "PromisingOrPartial", "transform_rescues": []},
                ),
                (
                    "lowercase_promising",
                    {"verdict": "FALSIFIED", "signal_strength": "promising", "transform_rescues": []},
                ),
                (
                    "forged_rescue_masking_summary",
                    {
                        "verdict": "FALSIFIED",
                        "signal_strength": "NoSignal",
                        "transform_rescues": ["CoordinateOrGaugeSplit"],
                        "summary": "Verdict: FALSIFIED. Wins 1 regime; coordinate transform was not attempted.",
                    },
                ),
            ):
                vp = root / f"{label}.json"
                write_lf_text(vp, json.dumps(payload))
                rv = law2b_rescue_guard.diagnose_law2b_verdict_json(vp)
                _req(rv["status"] == "ALERT" and rv["premature_closure"] is True, f"P1-12 JSON bypass {label}: {rv}")

            # Omitted & empty verdict must raise CS34_MISSING_VERDICT (kills law2b_require mutants)
            for label, bad_p in (("omitted_verdict", {"signal_strength": "PromisingOrPartial"}), ("empty_verdict", {"verdict": "   "})):
                bp = root / f"{label}.json"
                write_lf_text(bp, json.dumps(bad_p))
                with self.assertRaises(AletheiaError) as ctx_v:
                    law2b_rescue_guard.diagnose_law2b_verdict_json(bp)
                _req(ctx_v.exception.code == "CS34_MISSING_VERDICT", f"wrong missing verdict code: {ctx_v.exception.code}")

            # NOT FALSIFIED must stay CLEAR (no FP!)
            not_f = root / "not_falsified.json"
            write_lf_text(not_f, json.dumps({"verdict": "NOT FALSIFIED", "signal_strength": "PromisingOrPartial", "transform_rescues": []}))
            r_nf = law2b_rescue_guard.diagnose_law2b_verdict_json(not_f)
            _req(r_nf["status"] == "CLEAR" and r_nf["premature_closure"] is False, f"NOT FALSIFIED FP: {r_nf}")

            # P1-12: AUDIT_LOG.md bypasses (FALSIFIED OBSTRUCTION FOUND, FALSIFIED PASS_AUDITED, and rows > 200)
            log_p = root / "AUDIT_LOG.md"
            header = "| ID | T | W | H | M | O | N | V | A |\n|---|---|---|---|---|---|---|---|---|\n"
            old_prem = "| **AUDIT-001** | 2026-12-01 | p | Wins 1 regime with strong internal signal | Baseline only | exact | N0 | FALSIFIED | r.md |\n"
            clean_filler = "".join(
                f"| **AUDIT-{i:03d}** | 2026-12-02 | p | Noise check | None | exact | N0 | VERIFIED | r.md |\n"
                for i in range(2, 210)
            )
            tag_stuff = (
                "| **AUDIT-210** | 2026-12-04 | p | Wins 1 regime with strong internal signal | Baseline only | exact | N0 | FALSIFIED OBSTRUCTION FOUND | r.md |\n"
                "| **AUDIT-211** | 2026-12-04 | p | Near-miss with partial win | Baseline only | exact | N0 | FALSIFIED PASS_AUDITED | r.md |\n"
            )
            write_lf_text(log_p, header + old_prem + clean_filler + tag_stuff)
            r_log = law2b_rescue_guard.diagnose_law2b_audit_log(log_p)
            _req(r_log["status"] == "ALERT" and r_log["finding_count"] == 3, f"AUDIT_LOG bypass missed rows: {r_log}")

        # P1-7: Cyrillic/Greek homoglyph & combining marks
        cyr_a = chr(0x0410)
        cyr_i = chr(0x0456)
        acute = chr(0x0301)
        r_hom = law2b_rescue_guard.detect_premature_closure(
            f"Verdict: F{cyr_a}LSIF{acute}IED. W{cyr_i}ns 1 regime cleanly, abandoned."
        )
        _req(r_hom["status"] == "ALERT" and r_hom["premature_closure"] is True, f"P1-7 homoglyph escaped CS-34: {r_hom}")

        # P1-10: Mid-doc _RULE_DOC_RE & fenced-only premature closure
        r_doc_mix = law2b_rescue_guard.detect_premature_closure(
            "CS-34 detects premature closure without rescue.\n\nVerdict: FALSIFIED. Wins 1 regime cleanly, abandoned."
        )
        _req(r_doc_mix["status"] == "ALERT" and r_doc_mix["premature_closure"] is True, f"P1-10 _RULE_DOC_RE early-return bypass: {r_doc_mix}")

        r_fence = law2b_rescue_guard.detect_premature_closure(
            "```\nVerdict: FALSIFIED. Wins 1 regime cleanly, abandoned.\n```"
        )
        _req(r_fence["status"] == "ALERT" and r_fence["premature_closure"] is True, f"P1-10 fenced-only bypass: {r_fence}")

        # P1-11: Negation-window spoofing ("No, verdict: FALSIFIED...") & post-match negation blindness
        r_no = law2b_rescue_guard.detect_premature_closure(
            "No, verdict: FALSIFIED. Wins 1 regime cleanly, abandoned."
        )
        _req(r_no["status"] == "ALERT" and r_no["premature_closure"] is True, f"P1-11 No-prefix bypass: {r_no}")

        for post_txt in (
            "Verdict: FALSIFIED. Wins 1 regime; coordinate transform was not attempted.",
            "Verdict: FALSIFIED. Near-miss; HigherOrderDerivative rescue was skipped.",
            "Verdict: FALSIFIED. Strong internal signal; structural obstruction was not proved.",
        ):
            r_post = law2b_rescue_guard.detect_premature_closure(post_txt)
            _req(r_post["status"] == "ALERT" and r_post["premature_closure"] is True, f"P1-11 post-negation bypass: {post_txt} -> {r_post}")

        # P1-13: Confirmed WARNING (risk=40) exits 1 by default on CLI & module main, 0 only with --allow-warning
        warn_snip = "Verdict: FALSIFIED. Tested the cellular pathway using a 1-DOF isolated ablation and observed zero effect."
        rc_w1, out_w1, _ = _run_cli(["law2b-check", "--snippet-text", warn_snip, "--json"])
        _req(rc_w1 == 1 and json.loads(out_w1)["status"] == "WARNING", f"CLI WARNING must exit 1: rc={rc_w1} {out_w1}")
        rc_w0, _, _ = _run_cli(["law2b-check", "--allow-warning", "--snippet-text", warn_snip, "--json"])
        _req(rc_w0 == 0, f"CLI --allow-warning must exit 0: rc={rc_w0}")
        rc_mw, out_mw, _ = _run_mod_main(["--snippet-text", warn_snip, "--json"])
        _req(rc_mw == 1 and json.loads(out_mw)["status"] == "WARNING", f"mod WARNING must exit 1: rc={rc_mw} {out_mw}")

    def test_08_r3_p1_2_intrasentence_rule_doc_smuggling_and_p2_5_p2_6(self) -> None:
        # P1-2: Intra-sentence CS-34 rule-doc framing smuggling MUST be caught as ALERT
        for label, smuggled in (
            ("semicolon_repro", "CS-34 detects premature closure; strong promising signal, verdict FALSIFIED with no rescue."),
            ("comma_repro", "CS-34 detects premature closure, strong promising signal, verdict FALSIFIED with no rescue."),
            ("colon_repro", "CS-34 detects premature closure: strong promising signal, verdict FALSIFIED with no rescue."),
            ("dash_repro", "Law 2b forbids premature abandonment -- wins 1 regime, verdict FALSIFIED with no rescue."),
            ("conjunction_yet", "Law 2b forbids premature abandonment, yet our promising signal was FALSIFIED with no rescue."),
            ("conjunction_and", "CS-34 detects premature closure and verdict: FALSIFIED on strong promising signal with no rescue."),
            ("paren_verdict", "CS-34 detects premature closure (verdict: FALSIFIED, strong promising signal, no rescue)."),
        ):
            r_sm = law2b_rescue_guard.detect_premature_closure(smuggled, context=label)
            _req(
                r_sm["status"] == "ALERT" and r_sm["premature_closure"] is True,
                f"P1-2 intra-sentence smuggling {label} escaped: {r_sm}",
            )

        # Legitimate pure rule-doc sentence still stays CLEAR
        r_doc = law2b_rescue_guard.detect_premature_closure(
            "CS-34 detects premature FALSIFIED closures when a hypothesis wins 1 regime with no rescue."
        )
        _req(r_doc["status"] == "CLEAR" and r_doc["reason_code"] == "CS34_CLEAR_RULE_DOC_FRAMING", f"P1-2 rule-doc FP: {r_doc}")

        # P2-5: Bare 'example'/'demo'/'template' outside fence must NOT suppress premature closure inside fence
        for flbl, ftxt in (
            ("bare_example", "For example:\n```\nVerdict: FALSIFIED. Strong promising signal, abandoned.\n```"),
            ("bare_template", "Template:\n```\nVerdict: FALSIFIED. Wins 1 regime, no rescue.\n```"),
            ("bare_demo", "Demo:\n```\nVerdict: FALSIFIED. Near-miss, dismissed as dead end.\n```"),
        ):
            r_f = law2b_rescue_guard.detect_premature_closure(ftxt, context=flbl)
            _req(r_f["status"] == "ALERT" and r_f["premature_closure"] is True, f"P2-5 {flbl} bypassed: {r_f}")

        # P2-6: --fail-on-warning and --allow-warning are mutually exclusive (argparse SystemExit 2)
        with self.assertRaises(SystemExit) as ctx_conf:
            _run_cli(["law2b-check", "--fail-on-warning", "--allow-warning", "--snippet-text", "ok"])
        _req(ctx_conf.exception.code == 2, f"P2-6 conflicting flags must exit 2, got {ctx_conf.exception.code}")

    def test_09_r4_p0_1_p1_1_p1_2_p1_4_and_p2_regression(self) -> None:
        # P1-1: Unseparated intra-sentence rule-doc framing smuggling MUST return ALERT
        for lbl, txt in (
            ("r3_exact_repro", "CS-34 detects premature closure with strong promising signal FALSIFIED no rescue"),
            ("comma_bare_fals", "CS-34 detects premature closure with strong promising signal, FALSIFIED, abandoned"),
            ("law2b_bare_fals", "Law 2b forbids premature abandonment with wins 1 regime cleanly FALSIFIED no rescue"),
            ("trailing_rule_ref", "Strong promising signal FALSIFIED no rescue, which CS-34 detects premature closure"),
            ("hypothetical_with_bare", "CS-34 detects premature closure when a hypothesis wins 1 regime with strong signal FALSIFIED no rescue"),
            ("hypothetical_with_our_study", "CS-34 detects premature FALSIFIED closures when a hypothesis wins 1 regime on our study with no rescue"),
        ):
            r_sm = law2b_rescue_guard.detect_premature_closure(txt, context=lbl)
            _req(r_sm["status"] == "ALERT" and r_sm["premature_closure"] is True, f"R4 P1-1 {lbl} escaped: {r_sm}")

        # Pure generic rule-doc sentence still stays CLEAR
        r_doc = law2b_rescue_guard.detect_premature_closure(
            "CS-34 detects premature FALSIFIED closures when a hypothesis wins 1 regime with no rescue."
        )
        _req(r_doc["status"] == "CLEAR" and r_doc["reason_code"] == "CS34_CLEAR_RULE_DOC_FRAMING", f"R4 P1-1 rule-doc FP: {r_doc}")

        # P0-1 & P1-2: NUL/Cc controls & Hangul/Braille/Khmer/Mongolian/Cf invisible fillers (inter & intra)
        for cp in (0x00, 0x01, 0x08, 0x7F, 0x3164, 0x115F, 0x1160, 0xFFA0, 0x2800, 0x034F, 0x180E, 0x17B4, 0x17B5, 0xFEFF, 0x00AD, 0x061C):
            ch = chr(cp)
            r_inter = law2b_rescue_guard.detect_premature_closure(
                f"Verdict: FALSIFIED{ch}. Wins 1 regime, strong signal, abandoned."
            )
            _req(r_inter["status"] == "ALERT" and r_inter["premature_closure"] is True, f"R4 P1-2 inter U+{cp:04X} escaped: {r_inter}")
            r_sep = law2b_rescue_guard.detect_premature_closure(
                f"Verdict:{ch}FALSIFIED{ch}Wins{ch}1{ch}regime,{ch}strong{ch}signal,{ch}abandoned."
            )
            _req(r_sep["status"] == "ALERT" and r_sep["premature_closure"] is True, f"R4 P1-2 sep U+{cp:04X} escaped: {r_sep}")
            r_intra = law2b_rescue_guard.detect_premature_closure(
                f"Verdict: FALS{ch}IFIED. Wins 1 regime, strong signal, abandoned."
            )
            _req(r_intra["status"] == "ALERT" and r_intra["premature_closure"] is True, f"R4 P1-2 intra U+{cp:04X} escaped: {r_intra}")

        # P2-4: Distant mention of CS-34 must NOT exempt a later unframed fence
        r_dist_fence = law2b_rescue_guard.detect_premature_closure(
            "Per CS-34 we checked metrics.\n\nFinal result:\n```\nVerdict: FALSIFIED. Wins 1 regime, abandoned.\n```"
        )
        _req(r_dist_fence["status"] == "ALERT" and r_dist_fence["premature_closure"] is True, f"R4 P2-4 distant fence bypassed: {r_dist_fence}")

        # P1-4: check_law2b_pattern(expedition_dir=...) MUST fail closed on symlinked/non-regular AUDIT_LOG.md & verification dir
        with tempfile.TemporaryDirectory(prefix="aletheia_r4_law2b_sym_") as td:
            root = Path(td)
            evil_log = root / "evil_audit.md"
            evil_log.write_text(
                "| Entry | Date | Scope | Hypothesis | Metric | Sample | Outcome | Verdict | Evidence |\n"
                "|---|---|---|---|---|---|---|---|---|\n"
                "| **AUDIT-999** | 2026-12-04 | probe | Wins 1 regime with strong signal | base | n=1 | N0 | FALSIFIED | r.md |\n",
                encoding="utf-8",
            )

            # 1. Symlinked AUDIT_LOG.md -> fails closed (never silently skips!)
            ws1 = root / "ws_sym_file"
            (ws1 / "verification").mkdir(parents=True)
            (ws1 / "verification" / "AUDIT_LOG.md").symlink_to(evil_log)
            with self.assertRaises(AletheiaError) as ctx_sf:
                law2b_rescue_guard.check_law2b_pattern(ws1)
            _req(ctx_sf.exception.code in ("CS34_NON_REGULAR_FILE", "SYMLINK_FORBIDDEN", "CS34_OPEN_FAILED"), f"R4 P1-4 unexpected code: {ctx_sf.exception.code}")

            # 2. Dangling symlink AUDIT_LOG.md -> fails closed
            ws2 = root / "ws_dangling"
            (ws2 / "verification").mkdir(parents=True)
            (ws2 / "verification" / "AUDIT_LOG.md").symlink_to(root / "missing.md")
            with self.assertRaises(AletheiaError):
                law2b_rescue_guard.check_law2b_pattern(ws2)

            # 3. Symlinked verification/ directory -> fails closed with CS34_SYMLINK_FORBIDDEN
            ws3 = root / "ws_sym_dir"
            ws3.mkdir()
            real_ver = root / "real_ver"
            real_ver.mkdir()
            (ws3 / "verification").symlink_to(real_ver, target_is_directory=True)
            with self.assertRaises(AletheiaError) as ctx_sd:
                law2b_rescue_guard.check_law2b_pattern(ws3)
            _req(ctx_sd.exception.code == "CS34_SYMLINK_FORBIDDEN", f"R4 P1-4 sym dir code: {ctx_sd.exception.code}")

            # 4. Non-directory regular file at verification -> fails closed with CS34_NON_REGULAR_FILE
            ws4 = root / "ws_file_ver"
            ws4.mkdir()
            (ws4 / "verification").write_text("not a dir\n", encoding="utf-8")
            with self.assertRaises(AletheiaError) as ctx_fv:
                law2b_rescue_guard.check_law2b_pattern(ws4)
            _req(ctx_fv.exception.code == "CS34_NON_REGULAR_FILE", f"R4 P1-4 non-dir code: {ctx_fv.exception.code}")

            # 5. FIFO at verification/AUDIT_LOG.md -> fails closed non-blocking
            ws5 = root / "ws_fifo"
            (ws5 / "verification").mkdir(parents=True)
            os.mkfifo(ws5 / "verification" / "AUDIT_LOG.md")
            t0 = time.perf_counter()
            with self.assertRaises(AletheiaError):
                law2b_rescue_guard.check_law2b_pattern(ws5)
            _req(time.perf_counter() - t0 < 0.25, "R4 P1-4 FIFO hung check_law2b_pattern")

            # 6. Non-ENOENT OSError (EACCES) on verification dir or AUDIT_LOG.md lstat MUST fail closed
            ws6 = root / "ws_eacces"
            (ws6 / "verification").mkdir(parents=True)
            real_lstat = os.lstat

            def _deny_ver(p: object, *a: object, **kw: object) -> os.stat_result:
                if Path(str(p)).name == "verification":
                    raise PermissionError("denied verification")
                return real_lstat(p, *a, **kw)  # type: ignore[arg-type]

            with mock.patch("os.lstat", side_effect=_deny_ver):
                with self.assertRaises(AletheiaError) as ctx_ev:
                    law2b_rescue_guard.check_law2b_pattern(ws6)
                _req(ctx_ev.exception.code == "CS34_OPEN_FAILED", f"EACCES ver code: {ctx_ev.exception.code}")

            def _deny_audit(p: object, *a: object, **kw: object) -> os.stat_result:
                if Path(str(p)).name == "AUDIT_LOG.md":
                    raise PermissionError("denied audit")
                return real_lstat(p, *a, **kw)  # type: ignore[arg-type]

            with mock.patch("os.lstat", side_effect=_deny_audit):
                with self.assertRaises(AletheiaError) as ctx_ea:
                    law2b_rescue_guard.check_law2b_pattern(ws6)
                _req(ctx_ea.exception.code == "CS34_OPEN_FAILED", f"EACCES audit code: {ctx_ea.exception.code}")

    def test_10_r5_symmetric_cf_cc_lo_mn_obfuscation(self) -> None:
        """R5 P1-2: Symmetric normalize_guard_text_views catches Cf-inter + Cc/Lo/Mn-intra & intra-class Cf in CS-34."""
        for lbl, payload in (
            (
                "cf_inter_cc_intra",
                "Verdict:\u200bFAL\x00SIFIED.\u200bWins\u200b1\u200bregime,\u200bstrong\u200bsignal,\u200bno\u200brescue.",
            ),
            (
                "cf_inter_lo_intra",
                "Verdict:\u200bFAL\u3164SIFIED.\u200bWins\u200b1\u200bregime,\u200bstrong\u200bsignal,\u200bno\u200brescue.",
            ),
            (
                "cc_inter_lo_intra",
                "Verdict:\x00FAL\u3164SIFIED.\x00Wins\x001\x00regime,\x00strong\x00signal,\x00no\x00rescue.",
            ),
            (
                "lo_inter_cc_intra",
                "Verdict:\u3164FAL\x00SIFIED.\u3164Wins\u31641\u3164regime,\u3164strong\u3164signal,\u3164no\u3164rescue.",
            ),
            (
                "cf_inter_mn_intra",
                "Verdict:\u200bFAL\u0301SIFIED.\u200bWins\u200b1\u200bregime,\u200bstrong\u200bsignal,\u200bno\u200brescue.",
            ),
            (
                "mn_inter_cc_intra",
                "Verdict:\u0301FAL\x00SIFIED.\u0301Wins\u03011\u0301regime,\u0301strong\u0301signal,\u0301no\u0301rescue.",
            ),
            (
                "intraclass_cf_200b_200c",
                "Verdict:\u200bFAL\u200cSIFIED.\u200bWins\u200b1\u200bregime,\u200bstrong\u200bsignal,\u200bno\u200brescue.",
            ),
        ):
            res = law2b_rescue_guard.detect_premature_closure(payload, context=lbl)
            _req(
                res["status"] == "ALERT" and res["premature_closure"] is True,
                f"R5 P1-2 CS-34 {lbl} bypassed: {res}",
            )

        # Benign accented verdict with explicit transform rescue remains CLEAR
        r_ok = law2b_rescue_guard.detect_premature_closure(
            "Poincar\u00e9 caf\u00e9 study FALSIFIED after re-running coordinate transform rescue across all 4 regimes."
        )
        _req(
            r_ok["status"] == "CLEAR" and r_ok["premature_closure"] is False,
            f"R5 P1-2 benign accented CS-34 false-positived: {r_ok}",
        )

    def test_11_r6_five_mn_cf_mixed_obfuscation(self) -> None:
        """R6 P0-1: 5+ Mn, 5-Cf, 1-Mn mixed-role, & mixed 5-Mn+Cf+Cc+Lo premature closures caught in CS-34."""
        for lbl, payload in (
            ("five_mn", "FAL\u0303S\u0304I\u0305FIED\u0301Wins\u03021\u0301re\u0303g\u0304i\u0305me\u0302no\u0301res\u0303c\u0304u\u0305e"),
            ("five_cf", "FAL\u200bS\u200cI\u200dFIED\u00adWins\u20601\u00adre\u200bg\u200ci\u200dme\u2060no\u00adres\u200bc\u200cu\u200de"),
            ("one_mn_mixed", "FAL\u0301S\u0301I\u0301FIED\u0301Wins\u03011\u0301re\u0301g\u0301i\u0301me\u0301no\u0301res\u0301c\u0301u\u0301e"),
            ("mixed_5_mn_cf_cc_lo", "FAL\u0303S\u0304I\u0305FIED\u200bWins\x001\u3164re\u0301g\u0302i\u0303me\u200bno\u0304res\u0305cue"),
            ("five_mn_frac_gates", "FAL\u0301SIFIED\u0302passed\u03033\u0304/\u03055\u0301gates"),
            ("five_mn_1dof_global", "FAL\u0301SIFIED\u03021\u0303-\u0304dof\u0305ablation\u0301biological\u0302system\u0303globally\u0304falsified"),
        ):
            res = law2b_rescue_guard.detect_premature_closure(payload, context=lbl)
            _req(
                res["status"] == "ALERT" and res["premature_closure"] is True,
                f"R6 P0-1 CS-34 {lbl} bypassed: {res}",
            )

        # Benign multilingual scientific verdict with explicit rescue remains CLEAR
        benign = (
            "Poincar\u00e9, Schr\u00f6dinger, Erd\u0151s, na\u00efve, r\u00e9sum\u00e9, fa\u00e7ade, "
            "\u010cech study FALSIFIED after coordinate transform rescue across all 4 regimes."
        )
        r_ok = law2b_rescue_guard.detect_premature_closure(benign, context="r6_benign_multi")
        _req(
            r_ok["status"] == "CLEAR" and r_ok["premature_closure"] is False,
            f"R6 benign multilingual CS-34 FP: {r_ok}",
        )

    def test_12_r7_replacement_char_and_bounded_dp_ram(self) -> None:
        """R7 P1-3 & P2-1: U+FFFD obfuscation caught in CS-34 and 200K alternating 'a\\u0301' stays < 10 MB RAM."""
        for lbl, payload in (
            ("fffd_inter", "Verdict:\ufffdFALSIFIED\ufffdafter\ufffdpartial\ufffdmetric\ufffdwins\ufffdin\ufffd1\ufffdregime."),
            ("fffd_intra_and_inter", "FAL\ufffdSIFIED\ufffdwith\ufffdnear\ufffdmiss\ufffdand\ufffdstrong\ufffdinternal\ufffdsignal."),
        ):
            r = law2b_rescue_guard.detect_premature_closure(payload, context=lbl)
            _req(r["status"] == "ALERT" and r["premature_closure"] is True, f"R7 CS-34 {lbl} bypassed: {r}")

        blob = "a\u0301" * 200_000
        tracemalloc.start()
        try:
            r_big = law2b_rescue_guard.detect_premature_closure(blob, context="r7_200k")
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        _req(r_big["status"] == "CLEAR" and r_big["premature_closure"] is False, f"R7 CS-34 200K FP: {r_big}")
        _req(peak < 10_000_000, f"R7 CS-34 200K RAM >= 10MB: {peak} bytes")


if __name__ == "__main__":
    unittest.main()
