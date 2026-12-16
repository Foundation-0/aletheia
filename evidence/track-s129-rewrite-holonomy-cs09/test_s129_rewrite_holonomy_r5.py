#!/usr/bin/env python3
"""Pure-Stdlib R5 Unit, Boundary, BoolOp & 100%-Mutation-Kill Suite for `verify_s129_rewrite_holonomy.py`.

Zero bare asserts, zero skips, zero third-party dependencies. Exercises every `require_ok`
guard, numeric comparison boundary, and boolean conjunction branch across W12-OBS-4a,
W12-OBS-4b, CS-09 LORO grading, dataset SHA-256 anchoring, and receipt tamper refusal.
"""

from __future__ import annotations

import contextlib
import copy
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any, Callable

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import verify_s129_rewrite_holonomy as s129  # noqa: E402


def _resign(payload: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(payload)
    body = {k: v for k, v in out.items() if k not in ("result_sha256", "elapsed_seconds")}
    out["result_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return out


class TestS129RewriteHolonomyR5(unittest.TestCase):
    def _expect_code(self, fn: Callable[[], Any], code: str) -> None:
        with self.assertRaises(s129.S129HolonomyError) as ctx:
            fn()
        self.assertEqual(ctx.exception.code, code)

    def test_01_shingles_zlib_so3_and_w12_obs4a_anti_cache_guards(self) -> None:
        self._expect_code(lambda: s129.tokenize_words(123), "BAD_TEXT_TYPE")  # type: ignore[arg-type]
        self.assertEqual(s129.tokenize_words("Four-score, & 7!"), ["four", "score", "7"])
        self.assertEqual(s129.char_3gram_set([]), frozenset())
        self.assertEqual(s129.char_3gram_set(["hi"]), frozenset({"hi"}))
        self.assertEqual(s129.word_2gram_set([]), frozenset())
        self.assertEqual(s129.word_2gram_set(["one"]), frozenset({("one",)}))

        self._expect_code(lambda: s129.exact_jaccard_distance_q([], set()), "BAD_SHINGLE_SETS")
        self._expect_code(lambda: s129.exact_jaccard_distance_q(set(), []), "BAD_SHINGLE_SETS")
        self.assertEqual(s129.exact_jaccard_distance_q(set(), set()), Fraction(0))
        self.assertEqual(s129.exact_jaccard_distance_q({"a", "b"}, {"b", "c"}), Fraction(2, 3))

        self._expect_code(lambda: s129.exact_zlib_ratio_q(123, 10), "BAD_TEXT_TYPE")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.exact_zlib_ratio_q("ok", True), "BAD_SEED_ZLIB")
        self._expect_code(lambda: s129.exact_zlib_ratio_q("ok", "1"), "BAD_SEED_ZLIB")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.exact_zlib_ratio_q("ok", 0), "BAD_SEED_ZLIB")
        self.assertGreater(s129.exact_zlib_ratio_q("ok", 1), Fraction(0))

        self._expect_code(lambda: s129.word_stream_cayley_so3_q("four"), "EMPTY_WORD_STREAM")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.word_stream_cayley_so3_q([]), "EMPTY_WORD_STREAM")
        self._expect_code(lambda: s129.word_stream_cayley_so3_q([123]), "BAD_TOKEN")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.word_stream_cayley_so3_q([""]), "BAD_TOKEN")
        single_so3 = s129.word_stream_cayley_so3_q(["a"])
        self.assertTrue(single_so3["so3_exact"])
        fwd = s129.word_stream_cayley_so3_q(["four", "score", "seven"])
        rev = s129.word_stream_cayley_so3_q(["seven", "score", "four"])
        self.assertTrue(fwd["so3_exact"] and rev["so3_exact"])
        self.assertNotEqual(fwd["matrix_q"], rev["matrix_q"])

        # W12-OBS-4a anti-cache-cheating guards & exact boundaries
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests("bad"), "EMPTY_SPLASH_REQS")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([]), "EMPTY_SPLASH_REQS")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests(["not_dict"]), "BAD_SPLASH_REQ")  # type: ignore[list-item]

        valid_req = {"cache_n": 0, "nonce_id": "A1B2", "prompt_tokens": 1, "gen_tokens": 1}
        ok_obs4a = s129.audit_w12_obs4a_splash_requests([valid_req])
        self.assertEqual(ok_obs4a["verified_requests"], 1)
        self.assertEqual(ok_obs4a["total_gen_tokens"], 1)

        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([{**valid_req, "cache_n": True}]), "BAD_CACHE_N_TYPE")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([{**valid_req, "cache_n": "0"}]), "BAD_CACHE_N_TYPE")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([{**valid_req, "cache_n": 512}]), "NONZERO_CACHE_N")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([{**valid_req, "cache_n": -1}]), "NONZERO_CACHE_N")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([{**valid_req, "nonce_id": 1234}]), "MISSING_PROMPT_NONCE")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([{**valid_req, "nonce_id": "ABC"}]), "MISSING_PROMPT_NONCE")
        self._expect_code(lambda: s129.audit_w12_obs4a_splash_requests([valid_req, copy.deepcopy(valid_req)]), "DUPLICATE_PROMPT_NONCE")

        for bad_field, bad_val in (
            ("prompt_tokens", True), ("prompt_tokens", "1"), ("prompt_tokens", 0),
            ("gen_tokens", True), ("gen_tokens", "1"), ("gen_tokens", 0),
        ):
            self._expect_code(
                lambda f=bad_field, v=bad_val: s129.audit_w12_obs4a_splash_requests([{**valid_req, f: v}]),
                "BAD_TOKEN_COUNTS",
            )

    def test_02_holm_spearman_and_literal_law4_grading_boundaries(self) -> None:
        self._expect_code(lambda: s129.holm_bonferroni_adjust("bad"), "EMPTY_PVALS")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.holm_bonferroni_adjust([]), "EMPTY_PVALS")
        self.assertEqual(s129.holm_bonferroni_adjust([0.0]), [0.0])
        self.assertEqual(s129.holm_bonferroni_adjust([1.0]), [1.0])
        for bad_p in (True, "0.5", -0.001, 1.001):
            self._expect_code(lambda v=bad_p: s129.holm_bonferroni_adjust([v]), "PVAL_OUT_OF_RANGE")  # type: ignore[list-item]
        adj = s129.holm_bonferroni_adjust([0.01, 0.002, 0.04])
        self.assertAlmostEqual(adj[1], 0.006)
        self.assertAlmostEqual(adj[0], 0.02)
        self.assertAlmostEqual(adj[2], 0.04)

        self._expect_code(lambda: s129.spearman_rho("bad", [1, 2, 3]), "BAD_SPEARMAN_INPUT")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.spearman_rho([1, 2, 3], "bad"), "BAD_SPEARMAN_INPUT")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.spearman_rho([1, 2], [1, 2]), "BAD_SPEARMAN_INPUT")
        self._expect_code(lambda: s129.spearman_rho([1, 2, 3], [1, 2, 3, 4]), "BAD_SPEARMAN_INPUT")
        self._expect_code(lambda: s129.spearman_rho([2, 2, 2], [1, 2, 3]), "CONSTANT_RANK_VECTOR")
        self._expect_code(lambda: s129.spearman_rho([1, 2, 3], [2, 2, 2]), "CONSTANT_RANK_VECTOR")
        self.assertAlmostEqual(s129.spearman_rho([1.0, 2.0, 3.0], [10.0, 20.0, 30.0]), 1.0)
        self.assertLess(s129.spearman_rho([1.0, 1.0, 3.0], [3.0, 2.0, 1.0]), 0.0)

        base_g = dict(
            w12_obs4a_pass=True,
            dissipative_sig_runs=15,
            markov_trap_sig_runs=15,
            total_runs=19,
            loro_rho_semantic=0.60,
            loro_p_semantic=0.005,
            zero_param_rho_shingle=0.60,
            loro_rho_shingle_fitted=0.60,
        )
        self.assertEqual(s129.grade_s129_experiment(**base_g)["verdict"], "CONFIRMED")
        self.assertEqual(s129.grade_s129_experiment(**{**base_g, "loro_rho_shingle_fitted": 0.30})["verdict"], "PARTIAL")
        self.assertEqual(s129.grade_s129_experiment(**{**base_g, "loro_rho_shingle_fitted": 0.29})["verdict"], "FALSIFIED")
        self.assertEqual(s129.grade_s129_experiment(**{**base_g, "dissipative_sig_runs": 0, "markov_trap_sig_runs": 19})["verdict"], "FALSIFIED")
        self.assertEqual(s129.grade_s129_experiment(**{**base_g, "dissipative_sig_runs": 19, "markov_trap_sig_runs": 0})["verdict"], "FALSIFIED")
        self.assertEqual(s129.grade_s129_experiment(**{**base_g, "w12_obs4a_pass": False})["verdict"], "FALSIFIED")

        self._expect_code(lambda: s129.grade_s129_experiment(**{**base_g, "w12_obs4a_pass": 1}), "BAD_GATE_BOOL")  # type: ignore[arg-type]
        self._expect_code(lambda: s129.grade_s129_experiment(**{**base_g, "total_runs": True}), "BAD_TOTAL_RUNS")
        self._expect_code(lambda: s129.grade_s129_experiment(**{**base_g, "total_runs": 18}), "BAD_TOTAL_RUNS")
        for k, bad_v in (
            ("dissipative_sig_runs", True), ("dissipative_sig_runs", -1), ("dissipative_sig_runs", 20),
            ("markov_trap_sig_runs", True), ("markov_trap_sig_runs", -1), ("markov_trap_sig_runs", 20),
        ):
            self._expect_code(lambda f=k, v=bad_v: s129.grade_s129_experiment(**{**base_g, f: v}), "BAD_SIG_COUNTS")

    def test_03_recompute_upstream_anchor_and_continuity_refusals(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "track"
            (root / "data").mkdir(parents=True)
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, perm_b=True), "BAD_PERM_B")  # type: ignore[arg-type]
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, perm_b=999), "BAD_PERM_B")
            # perm_b == 1000 exact boundary passes BAD_PERM_B and hits MISSING_LOCAL_DATA_ANCHOR!
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, perm_b=1000), "MISSING_LOCAL_DATA_ANCHOR")

            # Test each of the 3 local anchor files missing individually
            seed_bytes = b"Four score and seven years ago"
            csv_bytes = b"run_type,run_label\n"
            seed_sha = hashlib.sha256(seed_bytes).hexdigest()
            csv_sha = hashlib.sha256(csv_bytes).hexdigest()

            hub = Path(td) / "hub"
            rew_dir = hub / "datasets--pratikgx--1000-rewrites-later" / "snapshots" / s129.REWRITES_COMMIT_SHA
            spl_dir = hub / "datasets--pratikgx--inkling-2-mini-splash-1.7.3-m5-pro-mac-mini-bench" / "snapshots" / s129.SPLASH_COMMIT_SHA
            rew_dir.mkdir(parents=True)
            self._expect_code(lambda: s129.resolve_upstream_snapshots(hub), "UPSTREAM_CACHE_MISSING")
            rew_dir.rmdir()
            spl_dir.mkdir(parents=True)
            self._expect_code(lambda: s129.resolve_upstream_snapshots(hub), "UPSTREAM_CACHE_MISSING")
            rew_dir.mkdir(parents=True)
            (rew_dir / "jsonl").mkdir()
            (spl_dir / "raw").mkdir()

            spl_json = json.dumps(
                {"speed": {"512": {"warmup": {"cache_n": 0, "nonce_prompt_head": "Ref AAAA-1", "prompt_tokens": 10, "gen_tokens": 10}, "runs": []}}}
            ).encode("utf-8")
            spl_sha = hashlib.sha256(spl_json).hexdigest()
            (spl_dir / "raw" / "splash_nvfp4.json").write_bytes(spl_json)

            readme_b = b"# readme\n"
            (rew_dir / "README.md").write_bytes(readme_b)
            (rew_dir / "seed_gettysburg.txt").write_bytes(seed_bytes)
            (rew_dir / "summary.csv").write_bytes(csv_bytes)
            (rew_dir / "jsonl" / "summary.jsonl").write_bytes(b"{}\n")

            def _write_manifest(main_b: bytes, hot_b: bytes, front_b: bytes) -> None:
                (rew_dir / "jsonl" / "main.jsonl").write_bytes(main_b)
                (rew_dir / "jsonl" / "hot.jsonl").write_bytes(hot_b)
                (rew_dir / "jsonl" / "frontier.jsonl").write_bytes(front_b)
                man = {
                    "datasets": {
                        "rewrites_1000": {
                            "files": {
                                "README.md": {"sha256": hashlib.sha256(readme_b).hexdigest()},
                                "seed_gettysburg.txt": {"sha256": seed_sha},
                                "summary.csv": {"sha256": csv_sha},
                                "jsonl/summary.jsonl": {"sha256": hashlib.sha256(b"{}\n").hexdigest()},
                                "jsonl/main.jsonl": {"sha256": hashlib.sha256(main_b).hexdigest()},
                                "jsonl/hot.jsonl": {"sha256": hashlib.sha256(hot_b).hexdigest()},
                                "jsonl/frontier.jsonl": {"sha256": hashlib.sha256(front_b).hexdigest()},
                            }
                        },
                        "inkling_splash_bench": {
                            "files": {"raw/splash_nvfp4.json": {"sha256": spl_sha}}
                        },
                    }
                }
                (root / s129.MANIFEST_REL).write_text(json.dumps(man), encoding="utf-8")

            _write_manifest(b"", b"", b"")
            (root / s129.SEED_TEXT_REL).write_bytes(seed_bytes)
            # summary.csv still missing -> MISSING_LOCAL_DATA_ANCHOR
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "MISSING_LOCAL_DATA_ANCHOR")
            (root / s129.SUMMARY_CSV_REL).write_bytes(csv_bytes)
            (root / s129.SEED_TEXT_REL).unlink()
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "MISSING_LOCAL_DATA_ANCHOR")
            (root / s129.SEED_TEXT_REL).write_bytes(seed_bytes)

            # PREREG_W12_MISMATCH when sibling notes file exists with bad content
            prereg_p = Path(td) / s129.PREREG_W12_REL
            prereg_p.parent.mkdir(parents=True)
            prereg_p.write_text("tampered", encoding="utf-8")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "PREREG_W12_MISMATCH")
            prereg_p.unlink()

            # SEED_COPY_MISMATCH & SUMMARY_COPY_MISMATCH
            (root / s129.SEED_TEXT_REL).write_bytes(b"corrupt")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "SEED_COPY_MISMATCH")
            (root / s129.SEED_TEXT_REL).write_bytes(seed_bytes)

            (root / s129.SUMMARY_CSV_REL).write_bytes(b"corrupt")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "SUMMARY_COPY_MISMATCH")
            (root / s129.SUMMARY_CSV_REL).write_bytes(csv_bytes)

            # UPSTREAM_SHA_MISMATCH on rewrites (missing file AND bad hash) & splash (missing file AND bad hash)
            (rew_dir / "README.md").write_bytes(b"tampered")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "UPSTREAM_SHA_MISMATCH")
            (rew_dir / "README.md").unlink()
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "UPSTREAM_SHA_MISMATCH")
            (rew_dir / "README.md").write_bytes(readme_b)

            (spl_dir / "raw" / "splash_nvfp4.json").write_bytes(b"{}")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "UPSTREAM_SHA_MISMATCH")
            (spl_dir / "raw" / "splash_nvfp4.json").unlink()
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "UPSTREAM_SHA_MISMATCH")
            (spl_dir / "raw" / "splash_nvfp4.json").write_bytes(spl_json)

            # DATASET_SHAPE_MISMATCH: (a) 19 runs but only 19 rows, (b) 1 run with 19,019 rows
            nineteen_runs_19_rows = "".join(
                json.dumps({"run_type": "main", "run_label": f"r{i}", "round": 0, "status": "seed", "text": "ok"}) + "\n"
                for i in range(19)
            ).encode("utf-8")
            _write_manifest(nineteen_runs_19_rows, b"", b"")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "DATASET_SHAPE_MISMATCH")

            one_run_19019_rows = (
                json.dumps({"run_type": "main", "run_label": "only1", "round": 0, "status": "seed", "text": "ok"}) + "\n"
            ).encode("utf-8") * 19019
            _write_manifest(one_run_19019_rows, b"", b"")
            self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "DATASET_SHAPE_MISMATCH")

            # RUN_ROUND_CONTINUITY_ERROR: 19 runs & 19,019 rows, testing each of the 3 clauses:
            # (i) uneven run lengths (1000 + 1002), (ii) duplicate round index, (iii) bad round-0 status
            def _make_19019(uneven: bool = False, dup_round: bool = False, bad_seed_status: bool = False) -> bytes:
                lines: list[str] = []
                for r_idx in range(19):
                    n_r = 1000 if (uneven and r_idx == 0) else (1002 if (uneven and r_idx == 1) else 1001)
                    for step in range(n_r):
                        rnd = 0 if (dup_round and r_idx == 0 and step == 1) else step
                        st = "not_seed" if (bad_seed_status and r_idx == 0 and step == 0) else ("seed" if step == 0 else "ok")
                        lines.append(
                            json.dumps(
                                {
                                    "run_type": "main",
                                    "run_label": f"r{r_idx:02d}",
                                    "round": rnd,
                                    "status": st,
                                    "finish_reason": "stop",
                                    "retries": 0,
                                    "preamble": False,
                                    "text": "ok",
                                }
                            )
                        )
                return ("\n".join(lines) + "\n").encode("utf-8")

            for kw in ({"uneven": True}, {"dup_round": True}, {"bad_seed_status": True}):
                _write_manifest(_make_19019(**kw), b"", b"")
                self._expect_code(lambda: s129.recompute_s129_tomography(track_dir=root, hub_root=hub), "RUN_ROUND_CONTINUITY_ERROR")

    def test_04_sealed_receipt_tamper_refusals_and_cli(self) -> None:
        res_path = _HERE / s129.RESULTS_FILENAME
        self.assertTrue(res_path.is_file(), f"missing {s129.RESULTS_FILENAME}")
        cert = json.loads(res_path.read_text(encoding="utf-8"))
        s129.validate_s129_results(cert, track_dir=_HERE)

        self._expect_code(lambda: s129.validate_s129_results("bad", track_dir=_HERE), "BAD_RESULT_HEADER")  # type: ignore[arg-type]
        for hk, hv in (
            ("schema", "bad"),
            ("track", "S000"),
            ("preregistration_sha256", "0" * 64),
            ("rewrites_commit_sha", "0" * 40),
            ("splash_bench_commit_sha", "0" * 40),
        ):
            m = copy.deepcopy(cert)
            m[hk] = hv
            self._expect_code(lambda x=m: s129.validate_s129_results(_resign(x), track_dir=_HERE), "BAD_RESULT_HEADER")

        m_short = copy.deepcopy(cert)
        m_short["result_sha256"] = "short"
        self._expect_code(lambda: s129.validate_s129_results(m_short, track_dir=_HERE), "MISSING_RESULT_SHA")
        m_none = copy.deepcopy(cert)
        m_none["result_sha256"] = None
        self._expect_code(lambda: s129.validate_s129_results(m_none, track_dir=_HERE), "MISSING_RESULT_SHA")
        m_bad_sha = copy.deepcopy(cert)
        m_bad_sha["result_sha256"] = "0" * 64
        self._expect_code(lambda: s129.validate_s129_results(m_bad_sha, track_dir=_HERE), "RESULT_SHA_MISMATCH")

        # validate_s129_results local anchor & manifest binding checks
        with tempfile.TemporaryDirectory() as td:
            t_root = Path(td)
            (t_root / "data").mkdir()
            self._expect_code(lambda: s129.validate_s129_results(cert, track_dir=t_root), "MISSING_LOCAL_DATA_ANCHOR")
            (t_root / s129.MANIFEST_REL).write_bytes((_HERE / s129.MANIFEST_REL).read_bytes())
            self._expect_code(lambda: s129.validate_s129_results(cert, track_dir=t_root), "MISSING_LOCAL_DATA_ANCHOR")
            (t_root / s129.SEED_TEXT_REL).write_bytes((_HERE / s129.SEED_TEXT_REL).read_bytes())
            self._expect_code(lambda: s129.validate_s129_results(cert, track_dir=t_root), "MISSING_LOCAL_DATA_ANCHOR")
            (t_root / s129.SUMMARY_CSV_REL).write_bytes(b"corrupt")
            self._expect_code(lambda: s129.validate_s129_results(cert, track_dir=t_root), "MANIFEST_BINDING_MISMATCH")
            (t_root / s129.SUMMARY_CSV_REL).write_bytes((_HERE / s129.SUMMARY_CSV_REL).read_bytes())
            (t_root / s129.SEED_TEXT_REL).write_bytes(b"corrupt")
            self._expect_code(lambda: s129.validate_s129_results(cert, track_dir=t_root), "MANIFEST_BINDING_MISMATCH")

        m_man = copy.deepcopy(cert)
        m_man["dataset_manifest_sha256"] = "0" * 64
        self._expect_code(lambda: s129.validate_s129_results(_resign(m_man), track_dir=_HERE), "MANIFEST_BINDING_MISMATCH")

        for dk, dv in (
            ("total_runs", 18), ("total_rows", 100), ("total_rewrite_steps", 100),
            ("stop_finish_count", 18999), ("zero_retry_count", 18999), ("flagged_preamble_count", 0),
            ("seed_words_regex", 270), ("so3_cayley_non_abelian_witness", False),
        ):
            m = copy.deepcopy(cert)
            m["data_integrity"][dk] = dv
            self._expect_code(lambda x=m: s129.validate_s129_results(_resign(x), track_dir=_HERE), "DATA_INTEGRITY_INVALID")

        m_4a = copy.deepcopy(cert)
        m_4a["w12_obs4a_anti_cache_gate"]["total_verified_requests"] = 47
        self._expect_code(lambda: s129.validate_s129_results(_resign(m_4a), track_dir=_HERE), "OBS4A_CERT_INVALID")

        # Exact permutation_b == 1000 boundary passes OBS4B_CERT_INVALID while 999 fails!
        m_pb_ok = copy.deepcopy(cert)
        m_pb_ok["w12_obs4b_markov_tomography"]["permutation_b"] = 1000
        s129.validate_s129_results(_resign(m_pb_ok), track_dir=_HERE)

        obs4b_tampers: list[Callable[[dict[str, Any]], None]] = [
            lambda c: c["w12_obs4b_markov_tomography"].update({"permutation_b": 999}),
            lambda c: c["w12_obs4b_markov_tomography"].update({"dissipative_drift_p_holm_lt_0p01_runs": 16}),
            lambda c: c["w12_obs4b_markov_tomography"].update({"markov_trap_p_holm_lt_0p01_runs": 18}),
            lambda c: c["w12_obs4b_markov_tomography"].update({"joint_38_test_p_holm_lt_0p01_runs": 18}),
            lambda c: c["w12_obs4b_markov_tomography"].update({"per_run": []}),
        ]
        for fn in obs4b_tampers:
            m = copy.deepcopy(cert)
            fn(m)
            self._expect_code(lambda x=m: s129.validate_s129_results(_resign(x), track_dir=_HERE), "OBS4B_CERT_INVALID")

        # Exact 0.60 boundaries on CS09_CERT_INVALID
        m_cs_ok = copy.deepcopy(cert)
        m_cs_ok["cs09_early_window_t25_predictor"]["loro_ols_spearman_rho_semantic_loss"] = 0.60
        m_cs_ok["cs09_early_window_t25_predictor"]["zero_param_e25_spearman_rho_shingle_dJ"] = 0.60
        s129.validate_s129_results(_resign(m_cs_ok), track_dir=_HERE)

        for ck, cv in (
            ("early_window_max_round", 24),
            ("loro_binary_collapse_accuracy_runs", 17),
            ("collapse_auroc_concordant_pairs_of_34", 33),
            ("loro_ols_spearman_rho_semantic_loss", 0.599),
            ("zero_param_e25_spearman_rho_shingle_dJ", 0.599),
        ):
            m = copy.deepcopy(cert)
            m["cs09_early_window_t25_predictor"][ck] = cv
            self._expect_code(lambda x=m: s129.validate_s129_results(_resign(x), track_dir=_HERE), "CS09_CERT_INVALID")

        # CLI checks: mutual exclusion, --check, --json, missing file, and --recompute drift refusal
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(s129.main(["--write", "--check"]), 2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s129.main(["--check"]), 0)
            self.assertEqual(s129.main(["--json"]), 0)

        with tempfile.TemporaryDirectory() as td:
            orig_file = s129.__file__
            try:
                s129.__file__ = str(Path(td) / "verify_s129_rewrite_holonomy.py")
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(s129.main(["--check"]), 2)
            finally:
                s129.__file__ = orig_file

        orig_recomp = s129.recompute_s129_tomography
        try:
            s129.recompute_s129_tomography = lambda **kw: {**cert, "result_sha256": "f" * 64}  # type: ignore[assignment]
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(s129.main(["--recompute"]), 2)
            s129.recompute_s129_tomography = lambda **kw: cert  # type: ignore[assignment]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(s129.main(["--recompute"]), 0)
        finally:
            s129.recompute_s129_tomography = orig_recomp


if __name__ == "__main__":
    unittest.main()
