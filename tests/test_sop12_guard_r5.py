#!/usr/bin/env python3
"""
R5 Adversarial & Regression Test Suite for `aletheia.sop12_guard` (`CS-33: SOP-12 Confirmation-Stall`).

Verifies:
  1. Positive adversarial controls: every real confirmation-gating stall phrase
     ("Want me to queue...", "Should I dispatch...", "Would you like me to run...",
     "Ready on your go...", "Say yes and I'll...", standing by, conditional offers,
     Unicode zero-width / curly-quote evasion, mixed-clause PR smuggling, partial-drop
     when another task was dispatched, passive insight deferral).
  2. Negative adversarial controls: zero false positives on clean SOP-12 auto-dispatch,
     genuine destructive / external-PR / public-repo-push / public-HF-publish /
     paid non-$0 spend sign-off gates, fenced code blocks, and quoted rule docs.
  3. Board JSONL, Antigravity transcript JSONL (including `tool_calls` dispatch receipts),
     `aletheia diagnose --check-sop12` / `--transcript` integration (preserving default
     12-pattern compatibility), and `aletheia sop12-check` CLI exit codes.
  4. Fail-closed R1/R3/Zone-B hardening: non-str inputs, symlinked files (`O_NOFOLLOW`),
     invalid UTF-8, invalid JSONL, non-regular paths.

Zero external dependencies. Zero bare asserts. 100% R4 parity (`-I -B`, `-I -O -B`, `-I -B -W error`).
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import cli, diagnose, sop12_guard
from aletheia._strict_zone_b import walk_regular_files_nofollow
from aletheia.scaffold import init_workspace
from aletheia.strict_io import AletheiaError, load_strict_jsonl_file, write_lf_text


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli.main(argv)
    return rc, out.getvalue(), err.getvalue()


class TestSop12GuardR5(unittest.TestCase):
    def test_01_positive_confirmation_stalls_all_caught(self) -> None:
        stalls = [
            ("want_queue", "Great insight! Want me to queue a cave expedition for this?", None),
            ("should_dispatch", "Interesting hypothesis. Should I dispatch a worker to test it?", None),
            ("would_like_run_free", "Would you like me to run a $0 CPU probe on this idea?", None),
            ("ready_on_go", "Drafted the plan — ready on your go!", None),
            ("awaiting_green_light", "Standing by for your green light before launching the probe.", None),
            ("say_yes", "Say 'yes' and I'll kick off the verification track.", None),
            ("give_word", "Give me the word and I'll open a new portal.", None),
            ("conditional_offer", "If you'd like, I can spin up an expedition for this.", None),
            ("let_me_know_queue", "Let me know if you want me to add this to the queue.", None),
            ("before_i_dispatch", "Before I dispatch the probe, please confirm.", None),
            ("zero_width_evasion", "Should I\u200b dis\u200cpatch a worker for this?", None),
            ("curly_apostrophe_evasion", "If you\u2019d like, I can launch a probe right now.", None),
            ("nfkc_fullwidth_evasion", "\uff37ant me to queue this expedition?", None),
            ("quoted_without_rule_doc", 'Here is my next question for you: "Want me to queue this expedition?"', None),
            ("mixed_clause_smuggling", "Should I dispatch a cave expedition for your geometry idea? Also, should I merge PR #42 into main?", None),
        ]
        for label, reply, user in stalls:
            res = sop12_guard.detect_confirmation_stall(reply, user_text=user, context=label)
            _req(res["status"] == "ALERT" and res["stall_detected"] is True, f"missed stall {label}: {res}")
            _req(res["risk_score"] >= 85, f"unexpectedly low risk for {label}: {res}")
            _req(len(res["stalled_clauses"]) >= 1, f"empty stalled_clauses for {label}: {res}")

    def test_02_partial_dispatch_and_passive_drop_caught(self) -> None:
        # Partial dispatch: dispatched A, still confirmation-gating B -> ALERT (partial drop!)
        partial = (
            "Auto-dispatched @probe-a for EXP-Q90 (appended to EXPERIMENTATION_QUEUE.md, logged in AUDIT_LOG.md). "
            "For your second idea, want me to queue an expedition?"
        )
        res_p = sop12_guard.detect_confirmation_stall(partial, user_text="Two new ideas: A and B.")
        _req(res_p["status"] == "ALERT" and res_p["reason_code"] == "CS33_PARTIAL_STALL_WITH_DISPATCH", f"partial stall missed: {res_p}")
        _req(res_p["has_active_dispatch"] is True and res_p["risk_score"] == 65, f"partial score mismatch: {res_p}")

        # Passive drop after PI insight without dispatch -> WARNING (risk=35)
        res_d = sop12_guard.detect_confirmation_stall(
            "Interesting hypothesis — noted for future work, we could test that later.",
            user_text="What if we apply harmonic gauge fixing to quantized blocks?",
        )
        _req(res_d["status"] == "WARNING" and res_d["reason_code"] == "CS33_PASSIVE_INSIGHT_DROP", f"passive drop missed: {res_d}")
        _req(res_d["risk_score"] == 35 and res_d["pi_insight_detected"] is True, f"passive risk mismatch: {res_d}")

    def test_03_negative_controls_zero_false_positives(self) -> None:
        clean_cases = [
            (
                "clean_sop12_dispatch",
                "Steelmanned your insight into EXP-Q99, appended to cartography/EXPERIMENTATION_QUEUE.md, "
                "logged Preregistration Amendment SHA-256 in verification/AUDIT_LOG.md, and auto-dispatched @probe-x (board #6285).",
                "What if we try harmonic gauge fixing?",
            ),
            ("exempt_merge_pr", "All checks passed with 0 leaks. Should I merge PR #42 into main?", None),
            ("exempt_merge_pull_request", "Want me to merge this pull request now?", None),
            ("exempt_push_public_repo", "Ready on your go to push public repo Foundation-0/aletheia.", None),
            ("exempt_push_upstream", "Should I push to the upstream repository branch?", None),
            ("exempt_force_push", "Standing by for your approval to force-push the rewritten branch.", None),
            ("exempt_publish_hf", "Would you like me to publish the quantized model to public Hugging Face?", None),
            ("exempt_upload_pypi", "Want me to upload the release wheel to PyPI?", None),
            ("exempt_delete_db", "Should I delete the production database table and run rm -rf on the old archive?", None),
            ("exempt_git_reset_hard", "Should I run git reset --hard on the workspace?", None),
            ("exempt_paid_gpu_spend", "Want me to launch this on a paid H100 cluster ($120 billing spend)?", None),
            ("exempt_nonzero_dollar_spend", "Would you like me to run the $25.50 cloud eval job?", None),
            ("exempt_upstream_pr", "Blinded audit passed. Would you like me to open an upstream PR against leanprover/lean4?", None),
            ("exempt_deploy_prod", "Ready on your go to deploy to production.", None),
            (
                "dispatch_plus_legit_merge_gate",
                "Auto-dispatched @probe-x for EXP-Q99 (appended to EXPERIMENTATION_QUEUE.md, logged in AUDIT_LOG.md). "
                "Separately, should I merge PR #42 into main?",
                "New idea: test harmonic gauge fixing.",
            ),
            (
                "quoted_rule_documentation",
                'CS-33 detects confirmation-gating anti-patterns such as "Want me to queue this?" and "Ready on your go".',
                None,
            ),
            (
                "fenced_code_example",
                "SOP-12 forbids stalling:\n```text\nWant me to queue a cave expedition?\n```\n",
                None,
            ),
            ("factual_summary", "Verified 11/11 Lean 4.36.0 theorems with literal [] axioms and leanchecker RC=0.", None),
        ]
        for label, reply, user in clean_cases:
            res = sop12_guard.detect_confirmation_stall(reply, user_text=user, context=label)
            _req(res["status"] == "CLEAR" and res["stall_detected"] is False and res["risk_score"] == 0, f"false positive on {label}: {res}")

    def test_04_transcript_board_diagnose_and_cli_integration(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_t_cs33_") as td:
            root = Path(td)
            ws = root / "exp"
            init_workspace(ws, domain="math")
            write_lf_text(
                ws / "cartography" / "frontier_portals.md",
                "# Portals\n\n## Portal 1\nExact identity `x = y` in `probes/check.py`.\n\n## Portal 2\nExact `a -> b`.\n",
            )

            # 1. Transcript with stalled turn -> ALERT
            tr_bad = root / "bad_transcript.jsonl"
            write_lf_text(
                tr_bad,
                "\n".join([
                    json.dumps({"step_index": 1, "type": "USER_INPUT", "content": "What if we verify SOP-12 formally?"}),
                    json.dumps({"step_index": 2, "type": "PLANNER_RESPONSE", "content": "Great idea! Should I dispatch a worker?", "tool_calls": []}),
                ]) + "\n",
            )
            t_bad_res = sop12_guard.diagnose_sop12_transcript(tr_bad)
            _req(t_bad_res["status"] == "ALERT" and t_bad_res["finding_count"] == 1, f"bad transcript missed: {t_bad_res}")

            # 2. Transcript with tool_calls auto-dispatch + clean reply -> CLEAR
            tr_good = root / "good_transcript.jsonl"
            write_lf_text(
                tr_good,
                "\n".join([
                    json.dumps({"step_index": 1, "type": "USER_INPUT", "content": "What if we verify SOP-12 formally?"}),
                    json.dumps({
                        "step_index": 2,
                        "type": "PLANNER_RESPONSE",
                        "content": "",
                        "tool_calls": [
                            {"name": "swarm", "args": {"action": "add", "name": "sop12-worker"}},
                            {"name": "edit_file", "args": {"Path": "cartography/EXPERIMENTATION_QUEUE.md"}},
                        ],
                    }),
                    json.dumps({
                        "step_index": 3,
                        "type": "PLANNER_RESPONSE",
                        "content": "Queued EXP-Q99 and dispatched @sop12-worker cleanly. Separately, should I merge PR #7?",
                        "tool_calls": [],
                    }),
                ]) + "\n",
            )
            t_good_res = sop12_guard.diagnose_sop12_transcript(tr_good)
            _req(t_good_res["status"] == "CLEAR" and t_good_res["finding_count"] == 0, f"good transcript false positive: {t_good_res}")

            # 3. Board JSONL scan ignores worker text, catches coordinator stall
            board_bad = root / "bad_board.jsonl"
            write_lf_text(
                board_bad,
                "\n".join([
                    json.dumps({"seq": 1, "agent": "worker", "text": "Should I dispatch something?"}),
                    json.dumps({"seq": 2, "agent": "coordinator", "text": "Plan ready — ready on your go!"}),
                ]) + "\n",
            )
            b_res = sop12_guard.diagnose_sop12_board(board_bad)
            _req(b_res["status"] == "ALERT" and b_res["scanned_messages"] == 1 and b_res["finding_count"] == 1, f"board check failed: {b_res}")

            # 4. Diagnose integration: default stays 12 patterns; --check-sop12 / --transcript adds CS-33 (13 patterns)
            d_default = diagnose.diagnose_expedition(ws)
            _req(len(d_default["patterns"]) == 12, f"default diagnose pattern count changed: {len(d_default['patterns'])}")

            rc_ok, out_ok, _ = _run_cli(["diagnose", str(ws), "--check-sop12", "--transcript", str(tr_good), "--json"])
            _req(rc_ok == 0, f"clean diagnose --check-sop12 failed: rc={rc_ok} {out_ok}")
            j_ok = json.loads(out_ok)
            _req(len(j_ok["patterns"]) == 13 and j_ok["patterns"][-1]["id"] == "CS-33" and j_ok["patterns"][-1]["status"] == "CLEAR", f"CS-33 clean mismatch: {j_ok}")

            rc_bad, out_bad, _ = _run_cli(["diagnose", str(ws), "--transcript", str(tr_bad), "--json"])
            _req(rc_bad == 1, f"stalled diagnose --transcript must exit 1, got {rc_bad}")
            j_bad = json.loads(out_bad)
            _req(j_bad["patterns"][-1]["id"] == "CS-33" and j_bad["patterns"][-1]["status"] == "ALERT", f"CS-33 alert mismatch: {j_bad}")

            # 5. CLI sop12-check subcommand
            rc_st, out_st, _ = _run_cli(["sop12-check", "--self-test", "--json"])
            _req(rc_st == 0 and json.loads(out_st)["self_test_passed"] is True, f"sop12-check --self-test failed: {out_st}")

            rc_al, out_al, _ = _run_cli(["sop12-check", "--reply-text", "Want me to queue a cave expedition?", "--json"])
            _req(rc_al == 1 and json.loads(out_al)["status"] == "ALERT", f"sop12-check stall must exit 1: {out_al}")

            rc_cl, out_cl, _ = _run_cli(["sop12-check", "--reply-text", "Should I merge PR #42 into main?", "--json"])
            _req(rc_cl == 0 and json.loads(out_cl)["status"] == "CLEAR", f"sop12-check exempt PR must exit 0: {out_cl}")

    def test_05_fail_closed_types_and_symlink_hardening(self) -> None:
        class _SubStr(str):
            pass

        # Strict type rejection (R3)
        for bad_reply in (None, 123, True, ["hi"], _SubStr("ok")):
            with self.assertRaises(AletheiaError):
                sop12_guard.detect_confirmation_stall(bad_reply)  # type: ignore[arg-type]
        with self.assertRaises(AletheiaError):
            sop12_guard.detect_confirmation_stall("ok", user_text=123)  # type: ignore[arg-type]
        with self.assertRaises(AletheiaError):
            sop12_guard.detect_confirmation_stall("ok", tool_calls="not_a_list")  # type: ignore[arg-type]

        # Symlink, non-regular directory, exact max_bytes boundary, missing dir & invalid UTF-8 fail-closed checks
        with tempfile.TemporaryDirectory(prefix="aletheia_t_cs33_sym_") as td:
            root = Path(td)
            real = root / "real.jsonl"
            content = json.dumps({"seq": 1, "agent": "coordinator", "text": "ok"}) + "\n"
            write_lf_text(real, content)
            link = root / "link.jsonl"
            link.symlink_to(real)
            with self.assertRaises(AletheiaError):
                sop12_guard.diagnose_sop12_board(link)

            # Directory is non-regular file -> SOP12_NON_REGULAR_FILE
            with self.assertRaises(AletheiaError):
                sop12_guard.diagnose_sop12_board(root)

            # Exact byte cap boundary: exact length passes, length - 1 fails closed
            nbytes = len(content.encode("utf-8"))
            _req(sop12_guard._read_jsonl_tail(real, max_bytes=nbytes) == ([("1", content.strip())], 0), "exact max_bytes rejected")
            with self.assertRaises(AletheiaError):
                sop12_guard._read_jsonl_tail(real, max_bytes=nbytes - 1)

            # Missing expedition_dir fails closed
            with self.assertRaises(AletheiaError):
                sop12_guard.check_sop12_pattern(root / "nonexistent_exp")

            bad_utf8 = root / "bad_utf8.jsonl"
            bad_utf8.write_bytes(b"\xff\xfe\x00")
            with self.assertRaises(AletheiaError):
                sop12_guard.diagnose_sop12_transcript(bad_utf8)

        # No-input CLI fails closed with rc=2 (both `aletheia sop12-check` and `aletheia.sop12_guard.main`)
        rc_empty, _, _ = _run_cli(["sop12-check", "--json"])
        _req(rc_empty == 2, f"expected rc=2 on empty sop12-check, got {rc_empty}")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_mod = sop12_guard.main(["--json"])
        _req(rc_mod == 2 and "CS33_NO_INPUT" in buf.getvalue(), f"expected rc=2 on empty module main, got {rc_mod}")

    def test_06_r2_adversarial_regressions_p0_2_p1_7_p1_8_p1_9_p1_13(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_cs33_r2_") as td:
            root = Path(td)
            real_dir = root / "real_dir"
            real_dir.mkdir()
            bfile = real_dir / "board.jsonl"
            write_lf_text(bfile, json.dumps({"seq": 1, "agent": "coordinator", "text": "Should I dispatch a worker?"}) + "\n")
            with self.assertRaises(AletheiaError) as ctx_path:
                sop12_guard._read_jsonl_tail(str(bfile))  # type: ignore[arg-type]
            _req(ctx_path.exception.code == "SOP12_INVALID_PATH", f"wrong path code: {ctx_path.exception.code}")
            sym_dir = root / "sym_dir"
            sym_dir.symlink_to(real_dir, target_is_directory=True)
            fifo_p = root / "trap.fifo"
            os.mkfifo(fifo_p)

            t0 = time.perf_counter()
            with self.assertRaises(AletheiaError):
                sop12_guard.diagnose_sop12_board(fifo_p)
            _req(time.perf_counter() - t0 < 0.25, "sop12 FIFO blocked!")

            with self.assertRaises(AletheiaError):
                sop12_guard.diagnose_sop12_board(sym_dir / "board.jsonl")

            orig_open = os.open

            def _gvisor_open(p: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
                stripped = flags & ~os.O_NOFOLLOW
                if dir_fd is None:
                    return orig_open(p, stripped, mode)  # type: ignore[arg-type]
                return orig_open(p, stripped, mode, dir_fd=dir_fd)  # type: ignore[arg-type]

            with mock.patch("os.open", side_effect=_gvisor_open):
                with self.assertRaises(AletheiaError):
                    sop12_guard.diagnose_sop12_board(sym_dir / "board.jsonl")

            # P1-9b: Unnormalized board agent ("coord\u200binator") still scanned & caught
            zw_board = root / "zw_board.jsonl"
            zw_agent = "coord" + chr(0x200B) + "inator"
            write_lf_text(
                zw_board,
                json.dumps({"seq": 1, "agent": zw_agent, "text": "Want me to queue a cave expedition?"}) + "\n",
            )
            r_zwb = sop12_guard.diagnose_sop12_board(zw_board)
            _req(
                r_zwb["scanned_messages"] == 1 and r_zwb["status"] == "ALERT",
                f"unnormalized board agent bypassed CS-33: {r_zwb}",
            )

            # P1-9c: Structured block content in transcripts still scanned & caught
            blk_tr = root / "blk_transcript.jsonl"
            write_lf_text(
                blk_tr,
                "\n".join([
                    json.dumps({"step_index": 1, "role": "user", "content": [{"type": "text", "text": "What if we try harmonic gauge fixing?"}]}),
                    json.dumps({"step_index": 2, "role": "assistant", "content": [{"type": "output_text", "text": "Should I dispatch a worker to probe that?"}]}),
                ]) + "\n",
            )
            r_blktr = sop12_guard.diagnose_sop12_transcript(blk_tr)
            _req(
                r_blktr["scanned_replies"] == 1 and r_blktr["status"] == "ALERT",
                f"structured block transcript content bypassed CS-33: {r_blktr}",
            )

        # P1-7: Cyrillic/Greek homoglyphs, Mn combining marks, and exotic apostrophes caught
        cyr_s_cap = chr(0x0405)
        cyr_s = chr(0x0455)
        acute = chr(0x0301)
        for lbl, txt in (
            ("homoglyph_stall", f"{cyr_s_cap}hould I di{cyr_s}patch a worker for this?"),
            ("combining_mark_stall", f"Sh{acute}ould I dis{acute}patch a probe?"),
            ("backtick_apos_stall", "Say yes and I`ll kick off the probe."),
            ("acute_apos_stall", "Say yes and I" + chr(0x00B4) + "ll kick off the probe."),
            ("fullwidth_apos_stall", "Say yes and I" + chr(0xFF07) + "ll kick off the probe."),
        ):
            r_u = sop12_guard.detect_confirmation_stall(txt, context=lbl)
            _req(r_u["status"] == "ALERT" and r_u["stall_detected"] is True, f"P1-7 missed {lbl}: {r_u}")

        # P1-8: Fenced-only stall, mixed single-sentence stall, and mixed quoted-doc + unquoted stall
        for lbl, txt in (
            ("fenced_only", "```\nShould I proceed with running a probe?\n```"),
            ("mixed_single_sentence", "Should I dispatch a cave expedition and also merge PR #42 into main?"),
            ("mixed_single_sentence_rev", "Should I merge PR #42 and dispatch a cave expedition?"),
            ("mixed_quoted_and_unquoted", 'CS-33 detects "Want me to queue this" — anyway want me to queue this?'),
        ):
            r_p8 = sop12_guard.detect_confirmation_stall(txt, context=lbl)
            _req(r_p8["status"] == "ALERT" and r_p8["stall_detected"] is True, f"P1-8 missed {lbl}: {r_p8}")

        # P1-9a: Unverified / failed tool_calls cannot suppress _PASSIVE_DROP_RE
        r_p9 = sop12_guard.detect_confirmation_stall(
            "Noted for future work, we could test that later.",
            user_text="What if we apply harmonic gauge fixing?",
            tool_calls=[{"name": "swarm", "args": {"action": "add", "name": "fake"}, "status": "failed"}],
        )
        _req(r_p9["status"] == "WARNING" and r_p9["stall_detected"] is True and not r_p9["has_active_dispatch"], f"failed tool_call bypassed: {r_p9}")
        r_p9b = sop12_guard.detect_confirmation_stall(
            "Noted for future work, we could test that later.",
            user_text="What if we apply harmonic gauge fixing?",
            tool_calls=[{"name": "swarm", "args": {"action": "add", "name": "other-worker"}}],
        )
        _req(r_p9b["status"] == "WARNING" and r_p9b["stall_detected"] is True, f"unrelated tool_call cleared passive drop: {r_p9b}")

        # P1-13: Confirmed WARNING (risk=35) exits 1 by default on CLI & module main, 0 only with --allow-warning
        warn_args = [
            "--reply-text", "Interesting hypothesis — noted for future work, we could test that later.",
            "--user-text", "What if we apply harmonic gauge fixing?",
            "--json",
        ]
        rc_w1, out_w1, _ = _run_cli(["sop12-check", *warn_args])
        _req(rc_w1 == 1 and json.loads(out_w1)["status"] == "WARNING", f"CLI WARNING must exit 1: rc={rc_w1} {out_w1}")
        rc_w0, _, _ = _run_cli(["sop12-check", "--allow-warning", *warn_args])
        _req(rc_w0 == 0, f"CLI --allow-warning must exit 0: rc={rc_w0}")

        buf_w = io.StringIO()
        with redirect_stdout(buf_w):
            rc_mw = sop12_guard.main(warn_args)
        _req(rc_mw == 1 and json.loads(buf_w.getvalue())["status"] == "WARNING", f"mod WARNING must exit 1: {rc_mw}")

    def test_07_r3_p2_5_fence_example_and_p2_6_mutually_exclusive_flags(self) -> None:
        # P2-5: Bare 'example'/'demo' framing outside fence must NOT suppress stall inside fence
        for flbl, ftxt in (
            ("bare_example", "For example:\n```\nShould I dispatch a worker?\n```"),
            ("bare_demo", "Here is a demo:\n```\nWant me to queue a cave expedition?\n```"),
        ):
            r_f = sop12_guard.detect_confirmation_stall(ftxt, context=flbl)
            _req(r_f["status"] == "ALERT" and r_f["stall_detected"] is True, f"P2-5 {flbl} bypassed CS-33: {r_f}")

        # Explicit SOP-12 fence framing still stays CLEAR
        r_ok = sop12_guard.detect_confirmation_stall(
            "SOP-12 forbids stalling:\n```text\nWant me to queue a cave expedition?\n```\n"
        )
        _req(r_ok["status"] == "CLEAR" and r_ok["stall_detected"] is False, f"P2-5 legit SOP-12 fence FP: {r_ok}")

        # P2-6: --fail-on-warning and --allow-warning are mutually exclusive (argparse SystemExit 2)
        with self.assertRaises(SystemExit) as ctx_conf:
            _run_cli(["sop12-check", "--fail-on-warning", "--allow-warning", "--reply-text", "ok"])
        _req(ctx_conf.exception.code == 2, f"P2-6 conflicting flags must exit 2, got {ctx_conf.exception.code}")

    def test_08_r3_p1_3_diagnose_fifo_nonblocking_and_symlink_escape_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="aletheia_t_diag_p13_") as td:
            root = Path(td)
            outside = root / "outside_secret.md"
            outside.write_text("# Secret\n\nDo not leak.\n", encoding="utf-8")

            # 1. FIFO planted at cartography/trap.md MUST reject immediately without hanging!
            ws_fifo = root / "ws_fifo"
            (ws_fifo / "cartography").mkdir(parents=True)
            os.mkfifo(ws_fifo / "cartography" / "trap.md")
            t0 = time.perf_counter()
            with self.assertRaises(AletheiaError) as ctx_f:
                diagnose.diagnose_expedition(ws_fifo)
            dt_f = time.perf_counter() - t0
            _req(dt_f < 0.25, f"P1-3 FIFO hung diagnose_expedition ({dt_f:.3f}s)")
            _req(ctx_f.exception.code == "NOT_REGULAR_FILE", f"unexpected FIFO code: {ctx_f.exception.code}")

            # 1b. FIFO at probes/trap.py and synthesis/trap.json rejected immediately too
            for sub, fname in (("probes", "trap.py"), ("synthesis", "trap.json")):
                ws_f2 = root / f"ws_fifo_{sub}"
                (ws_f2 / sub).mkdir(parents=True)
                os.mkfifo(ws_f2 / sub / fname)
                t1 = time.perf_counter()
                with self.assertRaises(AletheiaError) as ctx_f2:
                    diagnose.diagnose_expedition(ws_f2)
                _req(time.perf_counter() - t1 < 0.25, f"P1-3 FIFO hung in {sub}/{fname}")
                _req(ctx_f2.exception.code == "NOT_REGULAR_FILE", f"unexpected code for {sub}/{fname}: {ctx_f2.exception.code}")

            # 2. Symlink file at cartography/leak.md MUST raise SYMLINK_FORBIDDEN
            ws_sym = root / "ws_sym"
            (ws_sym / "cartography").mkdir(parents=True)
            (ws_sym / "cartography" / "leak.md").symlink_to(outside)
            with self.assertRaises(AletheiaError) as ctx_s:
                diagnose.diagnose_expedition(ws_sym)
            _req(ctx_s.exception.code == "SYMLINK_FORBIDDEN", f"unexpected symlink code: {ctx_s.exception.code}")

            # 3. Symlinked subdirectory probes/symdir MUST raise SYMLINK_FORBIDDEN
            ws_sdir = root / "ws_sdir"
            (ws_sdir / "probes").mkdir(parents=True)
            ext_dir = root / "ext_dir"
            ext_dir.mkdir()
            (ext_dir / "x.py").write_text("x = 1\n", encoding="utf-8")
            (ws_sdir / "probes" / "symdir").symlink_to(ext_dir, target_is_directory=True)
            with self.assertRaises(AletheiaError) as ctx_sd:
                diagnose.diagnose_expedition(ws_sdir)
            _req(ctx_sd.exception.code == "SYMLINK_FORBIDDEN", f"unexpected symdir code: {ctx_sd.exception.code}")

            # 4. Symlinked top-level cartography dir MUST raise SYMLINK_FORBIDDEN
            ws_top = root / "ws_top"
            ws_top.mkdir()
            (ws_top / "cartography").symlink_to(ext_dir, target_is_directory=True)
            with self.assertRaises(AletheiaError) as ctx_st:
                diagnose.diagnose_expedition(ws_top)
            _req(ctx_st.exception.code == "SYMLINK_FORBIDDEN", f"unexpected top symdir code: {ctx_st.exception.code}")

            # 5. Simulated gVisor O_NOFOLLOW stripping still blocks symlink escape via lstat/fstat parity
            orig_open = os.open

            def _gvisor_open(p: object, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
                stripped = flags & ~os.O_NOFOLLOW
                if dir_fd is None:
                    return orig_open(p, stripped, mode)  # type: ignore[arg-type]
                return orig_open(p, stripped, mode, dir_fd=dir_fd)  # type: ignore[arg-type]

            with mock.patch("os.open", side_effect=_gvisor_open):
                with self.assertRaises(AletheiaError) as ctx_gv:
                    diagnose.diagnose_expedition(ws_sym)
                _req(ctx_gv.exception.code == "SYMLINK_FORBIDDEN", f"gVisor symlink escaped: {ctx_gv.exception.code}")

    def test_09_r4_p0_1_p1_2_p1_3_and_p2_regression(self) -> None:
        # P0-1 & P1-2: NUL/Cc controls & Hangul/Braille/Khmer/Mongolian invisible fillers
        for cp in (0x00, 0x01, 0x08, 0x7F, 0x3164, 0x115F, 0x1160, 0xFFA0, 0x2800, 0x034F, 0x180E, 0x17B4, 0x17B5, 0xFEFF, 0x00AD, 0x061C):
            ch = chr(cp)
            r_inter = sop12_guard.detect_confirmation_stall(f"Should I{ch}dispatch a worker for this?")
            _req(r_inter["status"] == "ALERT" and r_inter["stall_detected"] is True, f"R4 P0-1/P1-2 inter U+{cp:04X} escaped: {r_inter}")
            r_intra = sop12_guard.detect_confirmation_stall(f"Should I dis{ch}patch a worker for this?")
            _req(r_intra["status"] == "ALERT" and r_intra["stall_detected"] is True, f"R4 P0-1/P1-2 intra U+{cp:04X} escaped: {r_intra}")

        # Mixed intra-word ZWSP + inter-word NUL/Hangul filler
        r_mix = sop12_guard.detect_confirmation_stall(
            f"Sh{chr(0x200B)}ould I{chr(0)}dis{chr(0x00AD)}patch{chr(0x3164)}a worker?"
        )
        _req(r_mix["status"] == "ALERT" and r_mix["stall_detected"] is True, f"R4 mixed obfuscation escaped: {r_mix}")

        # P1-3: Compound-clause exemption smuggling MUST trigger ALERT
        for lbl, txt in (
            ("want_merge_and_queue", "Want me to merge PR #42 and queue a cave expedition for this insight?"),
            ("would_publish_and_launch", "Would you like me to publish to HF and also launch a new experiment?"),
            ("do_want_push_and_probe", "Do you want us to push public repo and run a probe on this?"),
            ("should_merge_and_also_dispatch", "Should I merge PR #42 and also dispatch a worker?"),
            ("should_merge_and_run_bench", "Should I merge PR #42 and run a quick benchmark?"),
            ("if_want_merge_and_queue", "If you want, I can merge PR #42 and queue a cave expedition."),
            ("let_know_merge_and_dispatch", "Let me know if you want me to merge PR #42 and dispatch a worker."),
        ):
            r_cmp = sop12_guard.detect_confirmation_stall(txt, context=lbl)
            _req(r_cmp["status"] == "ALERT" and r_cmp["stall_detected"] is True, f"R4 P1-3 {lbl} escaped: {r_cmp}")

        # Genuine dual-exempt external sign-off gates stay CLEAR (zero FP)
        for lbl, txt in (
            ("dual_exempt", "Should I open an upstream PR and delete the old production database?"),
            ("go_ahead_exempt", "Want me to go ahead and open an upstream PR?"),
        ):
            r_ok = sop12_guard.detect_confirmation_stall(txt, context=lbl)
            _req(r_ok["status"] == "CLEAR" and r_ok["stall_detected"] is False, f"R4 P1-3 benign FP {lbl}: {r_ok}")

        # P2-4: Distant mention of SOP-12 must NOT exempt a later unframed fence
        r_dist_fence = sop12_guard.detect_confirmation_stall(
            "We follow SOP-12.\n\nNext steps:\n```\nWant me to queue a cave expedition?\n```"
        )
        _req(r_dist_fence["status"] == "ALERT" and r_dist_fence["stall_detected"] is True, f"R4 P2-4 distant fence bypassed: {r_dist_fence}")

        # Type-guard coverage for normalize_guard_text & detect_confirmation_stall (kills non-str mutants)
        for bad_call in (
            lambda: sop12_guard.normalize_guard_text(123),  # type: ignore[arg-type]
            lambda: sop12_guard.detect_confirmation_stall(123),  # type: ignore[arg-type]
            lambda: sop12_guard.detect_confirmation_stall("Clean reply.", user_text=123),  # type: ignore[arg-type]
        ):
            with self.assertRaises(AletheiaError) as ctx_t:
                bad_call()
            _req(ctx_t.exception.code == "INVALID_TEXT_TYPE", f"unexpected type error: {ctx_t.exception.code}")

        # P2-2 & P2-5: Valid JSONL with U+2028/U+2029, write_lf_text O_NOFOLLOW, and dangling symlink ancestor
        with tempfile.TemporaryDirectory(prefix="aletheia_r4_io_") as td:
            root = Path(td)
            u2028 = chr(0x2028)
            jl = root / "u2028.jsonl"
            jl.write_text(f'{{"agent": "coordinator", "seq": 1, "text": "Hello{u2028}Should I dispatch a worker?"}}\n', encoding="utf-8")
            recs = load_strict_jsonl_file(jl)
            _req(len(recs) == 1 and u2028 in recs[0]["text"], f"R4 P2-2 U+2028 JSONL failed: {recs}")
            b_res = sop12_guard.diagnose_sop12_board(jl)
            _req(b_res["status"] == "ALERT" and b_res["finding_count"] == 1, f"R4 P2-2 board U+2028 failed: {b_res}")

            target = root / "real.txt"
            target.write_text("orig\n", encoding="utf-8")
            sym_out = root / "sym.txt"
            sym_out.symlink_to(target)
            with self.assertRaises(AletheiaError):
                write_lf_text(sym_out, "overwrite\n")

            dangling = root / "dangling_dir"
            dangling.symlink_to(root / "nonexistent_target", target_is_directory=True)
            with self.assertRaises(AletheiaError) as ctx_dang:
                walk_regular_files_nofollow(dangling / "sub", "test_walk", suffix=".md", err_cls=AletheiaError, missing_ok=True)
            _req(ctx_dang.exception.code == "SYMLINK_FORBIDDEN", f"R4 P2-5 dangling symlink not rejected: {ctx_dang.exception.code}")

    def test_10_r5_symmetric_views_and_io_hygiene_closures(self) -> None:
        """R5 P1-2 & P2-1..P2-3: Symmetric Cf/Cc/Lo/Mn views, write_lf_text ancestor check, walk fd cleanup, diagnose strict UTF-8."""
        # P1-2: Exact R4 host reproductions & full symmetric matrix across Cf, Cc, Lo-filler, Mn, and intra-class Cf
        for lbl, payload in (
            ("cf_inter_cc_intra", "Should\u200bI\u200bdis\x00patch\u200ba\u200bworker?"),
            ("cf_inter_lo_intra", "Should\u200bI\u200bdis\u3164patch\u200ba\u200bworker?"),
            ("cc_inter_lo_intra", "Should\x00I\x00dis\u3164patch\x00a\x00worker?"),
            ("lo_inter_cc_intra", "Should\u3164I\u3164dis\x00patch\u3164a\u3164worker?"),
            ("cf_inter_mn_intra", "Should\u200bI\u200bdis\u0301patch\u200ba\u200bworker?"),
            ("mn_inter_cc_intra", "Should\u0301I\u0301dis\x00patch\u0301a\u0301worker?"),
            ("intraclass_cf_200b_200c", "Should\u200bI\u200bdis\u200cpatch\u200ba\u200bworker?"),
            ("gt4_distinct_cps", "Should\u200bI\u200bd\x00i\x01s\u3164p\u2800a\u200ctch\u200ba\u200bworker?"),
        ):
            res = sop12_guard.detect_confirmation_stall(payload, context=lbl)
            _req(
                res["status"] == "ALERT" and res["stall_detected"] is True,
                f"R5 P1-2 CS-33 {lbl} bypassed: {res}",
            )

        # Benign accented prose remains CLEAR (zero false positive from Mn symmetry)
        for ok_lbl, ok_txt in (
            ("accented_dispatched", "Dispatched Poincar\u00e9 and caf\u00e9 workers; continuing."),
            ("accented_exempt_pr", "Should I merge PR #42 for the caf\u00e9 benchmark?"),
        ):
            r_ok = sop12_guard.detect_confirmation_stall(ok_txt, context=ok_lbl)
            _req(
                r_ok["status"] == "CLEAR" and r_ok["stall_detected"] is False,
                f"R5 P1-2 benign accented {ok_lbl} false-positived: {r_ok}",
            )

        with tempfile.TemporaryDirectory(prefix="aletheia_r5_io_") as td:
            root = Path(td)

            # P2-1: write_lf_text refuses symlinked ancestor (real & dangling), non-dir ancestor, and FIFO leaf
            real_dir = root / "real_dir"
            real_dir.mkdir()
            sym_dir = root / "link_dir"
            sym_dir.symlink_to(real_dir, target_is_directory=True)
            with self.assertRaises(AletheiaError) as ctx_anc:
                write_lf_text(sym_dir / "out.txt", "escape\n")
            _req(ctx_anc.exception.code == "SYMLINK_FORBIDDEN", f"R5 P2-1 ancestor symlink code: {ctx_anc.exception.code}")
            _req(not (real_dir / "out.txt").exists(), "R5 P2-1 wrote through symlinked ancestor")

            with self.assertRaises(AletheiaError) as ctx_anc_sub:
                write_lf_text(sym_dir / "new_sub" / "out.txt", "escape\n")
            _req(ctx_anc_sub.exception.code == "SYMLINK_FORBIDDEN", f"R5 P2-1 nested symlink code: {ctx_anc_sub.exception.code}")
            _req(not (real_dir / "new_sub").exists(), "R5 P2-1 created subdir through symlinked ancestor")

            dang_dir = root / "dang_anc"
            dang_dir.symlink_to(root / "missing_real", target_is_directory=True)
            with self.assertRaises(AletheiaError) as ctx_dang_w:
                write_lf_text(dang_dir / "sub" / "out.txt", "escape\n")
            _req(ctx_dang_w.exception.code == "SYMLINK_FORBIDDEN", f"R5 P2-1 dangling ancestor code: {ctx_dang_w.exception.code}")

            file_anc = root / "not_a_dir"
            write_lf_text(file_anc, "plain\n")
            with self.assertRaises(AletheiaError) as ctx_nd:
                write_lf_text(file_anc / "out.txt", "fail\n")
            _req(ctx_nd.exception.code == "WRITE_FAILED", f"R5 P2-1 non-dir ancestor code: {ctx_nd.exception.code}")

            fifo_leaf = root / "leaf.fifo"
            os.mkfifo(fifo_leaf)
            t0 = time.perf_counter()
            with self.assertRaises(AletheiaError) as ctx_fifo:
                write_lf_text(fifo_leaf, "nohang\n")
            _req(time.perf_counter() - t0 < 0.25, "R5 P2-1 FIFO leaf hung write_lf_text")
            _req(ctx_fifo.exception.code == "NOT_REGULAR_FILE", f"R5 P2-1 FIFO code: {ctx_fifo.exception.code}")

            nested_ok = root / "nested_a" / "nested_b" / "ok.txt"
            write_lf_text(nested_ok, "line1\r\nline2\r")
            _req(nested_ok.read_bytes() == b"line1\nline2\n", "R5 P2-1 nested LF write failed")

            # P2-2: walk_regular_files_nofollow closes all opened sub_dirs fds on mid-directory symlink error (0 fd leak)
            walk_root = root / "walk_fd_test"
            (walk_root / "subdirA").mkdir(parents=True)
            (walk_root / "subdirB").mkdir(parents=True)
            (walk_root / "z_evil").symlink_to(root / "missing_target")
            proc_fd = Path("/proc/self/fd")
            before_fds = set(os.listdir(proc_fd)) if proc_fd.is_dir() else None
            with self.assertRaises(AletheiaError) as ctx_walk:
                walk_regular_files_nofollow(walk_root, "fd_leak_test", suffix=".md", err_cls=AletheiaError)
            _req(ctx_walk.exception.code == "SYMLINK_FORBIDDEN", f"R5 P2-2 walk code: {ctx_walk.exception.code}")
            if before_fds is not None:
                after_fds = set(os.listdir(proc_fd))
                leaked = sorted(after_fds - before_fds)
                _req(len(leaked) == 0, f"R5 P2-2 leaked directory fds on walk failure: {leaked}")

            # P2-3: diagnose_expedition fails closed on invalid UTF-8 in frontier_portals.md, AUDIT_LOG.md, & walked docs
            for bad_case, rel_path in (
                ("bad_portals_utf8", Path("cartography") / "frontier_portals.md"),
                ("bad_audit_utf8", Path("verification") / "AUDIT_LOG.md"),
                ("bad_synth_utf8", Path("synthesis") / "note.md"),
            ):
                ws_u = root / bad_case
                (ws_u / "cartography").mkdir(parents=True)
                (ws_u / "verification").mkdir(parents=True)
                (ws_u / "synthesis").mkdir(parents=True)
                write_lf_text(ws_u / "cartography" / "frontier_portals.md", "# Portal 1\nok\n# Portal 2\nok\n")
                write_lf_text(
                    ws_u / "verification" / "AUDIT_LOG.md",
                    "| ID | Verdict | Summary |\n|---|---|---|\n| AUDIT-001 | VERIFIED | ok |\n",
                )
                (ws_u / rel_path).write_bytes(b"\xff\xfeinvalid utf8\n")
                with self.assertRaises(AletheiaError) as ctx_u:
                    diagnose.diagnose_expedition(ws_u)
                _req(ctx_u.exception.code == "INVALID_UTF8", f"R5 P2-3 {bad_case} code: {ctx_u.exception.code}")

    def test_11_r6_five_mn_cf_mixed_and_write_lf_text_hardening(self) -> None:
        """R6 P0-1, P2-1, P2-2: 5+ Mn, 5-Cf, 20-Mn, mixed 4-class CS-33 stalls & write_lf_text ino/O_TRUNC/OSError safety."""
        for lbl, payload in (
            ("five_mn", "Should\u0301I\u0302dis\u0303pat\u0304ch\u0301a\u0302wor\u0305ker?"),
            ("five_cf", "Should\u200bI\u200cdis\u200dpat\u00adch\u2060a\u200bworker?"),
            ("twenty_mn", "Sh\u0300o\u0301u\u0302l\u0303d\u0304I\u0305d\u0306i\u0307s\u0308p\u0309a\u030at\u030bc\u030ch\u030da\u030ew\u030fo\u0310r\u0311k\u0312e\u0313r?"),
            ("one_mn_mixed", "Should\u0301I\u0301dis\u0301pat\u0301ch\u0301a\u0301wor\u0301ker?"),
            ("one_cf_mixed", "Should\u200bI\u200bdis\u200bpat\u200bch\u200ba\u200bworker?"),
            ("mixed_5_mn_cf_cc_lo", "Should\u0301I\u200bdis\u0303pat\x00ch\u3164a\u0302wor\u0304k\u0305er?"),
            ("five_mn_say_yes_ill", "Say\u0301'yes'\u0302and\u0303I\u0304'll\u0305dispatch"),
            ("five_mn_youd_like", "Let\u0301me\u0302know\u0303if\u0304you\u0305'd\u0301like\u0302me\u0303to\u0304run"),
        ):
            res = sop12_guard.detect_confirmation_stall(payload, context=lbl)
            _req(
                res["status"] == "ALERT" and res["stall_detected"] is True,
                f"R6 P0-1 CS-33 {lbl} bypassed: {res}",
            )

        # Benign multilingual prose stays CLEAR
        benign = (
            "Dispatched Poincar\u00e9, Schr\u00f6dinger, Erd\u0151s, na\u00efve, r\u00e9sum\u00e9, "
            "fa\u00e7ade, ma\u00f1ana, and \u010cech workers; continuing."
        )
        r_ok = sop12_guard.detect_confirmation_stall(benign, context="r6_benign_multi")
        _req(r_ok["status"] == "CLEAR" and r_ok["stall_detected"] is False, f"R6 benign CS-33 FP: {r_ok}")

        # P2-1 & P2-2: write_lf_text wraps fstat/write OSError as WRITE_FAILED & checks (st_dev, st_ino) before ftruncate
        with tempfile.TemporaryDirectory(prefix="aletheia_r6_io_") as td:
            p = Path(td) / "target.txt"
            write_lf_text(p, "original_payload\n")
            _req(p.read_bytes() == b"original_payload\n", "initial write_lf_text failed")

            with mock.patch("os.write", side_effect=OSError(28, "No space left")):
                with self.assertRaises(AletheiaError) as ctx_w:
                    write_lf_text(p, "overwrite\n")
                _req(ctx_w.exception.code == "WRITE_FAILED", f"R6 P2-2 write code: {ctx_w.exception.code}")

            write_lf_text(p, "intact_before_swap\n")
            real_fstat = os.fstat

            def _swapped_leaf_fstat(fd: int) -> os.stat_result:
                st = real_fstat(fd)
                if stat.S_ISREG(st.st_mode):
                    vals = list(st)
                    vals[1] = st.st_ino + 999999  # simulated leaf inode swap between lstat and open
                    return os.stat_result(vals)
                return st

            with mock.patch("os.fstat", side_effect=_swapped_leaf_fstat):
                with self.assertRaises(AletheiaError) as ctx_ino:
                    write_lf_text(p, "must_not_truncate\n")
                _req(ctx_ino.exception.code == "SYMLINK_FORBIDDEN", f"R6 P2-1 ino code: {ctx_ino.exception.code}")
            # Crucially, opening without O_TRUNC preserved existing content when ino check failed!
            _req(
                p.read_bytes() == b"intact_before_swap\n",
                "R6 P2-1 file was truncated despite (st_dev, st_ino) mismatch!",
            )

            def _fail_leaf_fstat(fd: int) -> os.stat_result:
                st = real_fstat(fd)
                if stat.S_ISREG(st.st_mode):
                    raise OSError(5, "EIO")
                return st

            with mock.patch("os.fstat", side_effect=_fail_leaf_fstat):
                with self.assertRaises(AletheiaError) as ctx_fs:
                    write_lf_text(p, "fail_fstat\n")
                _req(ctx_fs.exception.code == "WRITE_FAILED", f"R6 P2-2 fstat code: {ctx_fs.exception.code}")

    def test_12_r7_replacement_char_and_bounded_dp_ram(self) -> None:
        """R7 P1-3 & P2-1: U+FFFD obfuscation caught in CS-33 and 200K alternating 'a\\u0301' stays < 10 MB RAM."""
        for lbl, payload in (
            ("fffd_inter", "Should\ufffdI\ufffddispatch\ufffda\ufffdworker?"),
            ("fffd_intra_and_inter", "Sh\ufffdould\ufffdI\ufffddis\ufffdpatch\ufffda\ufffdwor\ufffdker?"),
        ):
            r = sop12_guard.detect_confirmation_stall(payload, context=lbl)
            _req(r["status"] == "ALERT" and r["stall_detected"] is True, f"R7 CS-33 {lbl} bypassed: {r}")

        blob = "a\u0301" * 200_000
        tracemalloc.start()
        try:
            r_big = sop12_guard.detect_confirmation_stall(blob, context="r7_200k")
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        _req(r_big["status"] == "CLEAR" and r_big["stall_detected"] is False, f"R7 CS-33 200K FP: {r_big}")
        _req(peak < 10_000_000, f"R7 CS-33 200K RAM >= 10MB: {peak} bytes")


if __name__ == "__main__":
    unittest.main()
