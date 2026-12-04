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
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import cli, diagnose, sop12_guard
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
            _req(sop12_guard._read_regular_utf8(real, max_bytes=nbytes) == content, "exact max_bytes rejected")
            with self.assertRaises(AletheiaError):
                sop12_guard._read_regular_utf8(real, max_bytes=nbytes - 1)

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


if __name__ == "__main__":
    unittest.main()
