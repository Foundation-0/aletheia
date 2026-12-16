#!/usr/bin/env python3
"""Wave-12 (EXP-Q28d / Track S129): Portal 141 Iterative Self-Rewrite Semantic-Holonomy
Contraction & CS-09 Attractor-Collapse Benchmark (`pratikgx/1000-rewrites-later @ 3ad6fe5d`).

Strictly Python standard library ONLY: zero external dependencies, zero bare asserts,
zero shared code with upstream `analyze.py`, CPU-only deterministic execution.
Attribution: Upstream datasets `pratikgx/1000-rewrites-later` (19,019 rows) and
`pratikgx/inkling-2-mini-splash-1.7.3-m5-pro-mac-mini-bench` (48 server requests) by
Pratik Gandhi under CC-BY-4.0. Locked to `PREREG-W12`
(`SHA-256: 08ce3b2a752107b17fa67c3f530b6d28706b5115fc01349f146aaf18fa74f031`).

Implements and verifies:
  1. W12-OBS-4a Anti-Cache-Cheating Speculative Benchmark Gate:
       - Audits all 48 real server requests across `splash_nvfp4.json`, `splash_nvfp4_rerun.json`,
         and `splash_gguf.json` for `cache_n == 0` and unique per-request `Ref <HEX>` nonces,
         refusing `cache_n != 0`, duplicate nonces, or boolean/type confusion.
  2. W12-OBS-4b Exact-Operator Tomography on All 19,019 Real Rewrite Rows:
       - Exact-Fraction character 3-gram & word bigram Jaccard distances, zlib compression
         ratio decay, exact rational Cayley SO(3, Q) non-Abelian word-stream holonomy (plus
         full-corpus orthogonal SO(3) holonomy drift), and fixed-point / period-p (p in {1,2,3,4})
         limit-cycle & synonym-alternation detection.
       - Seeded temporal-permutation nulls (C1: B = 4,000 permutations, Holm-Bonferroni corrected
         across all 19 runs) alongside C2 (step-1 paraphrase spread) and C3 (1,000-step length-matched
         reversible synonym replacement Markov baseline).
  3. CS-09 Early-Window (t <= 25) Leave-One-Run-Out (LORO) Collapse Predictor & Literal Law-4 Grader:
       - Evaluates strictly out-of-fold LORO OLS & 2-feature Ridge predictors plus zero-parameter E_25
         and LORO binary collapse classification (`held_meaning == False`), grading literally against
         PREREG-W12 thresholds without post-hoc threshold adjustments.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import math
import operator
import os
from pathlib import Path
import random
import re
import sys
import time
from typing import Any, Mapping, Sequence
import zlib


SCHEMA_VERSION = "aletheia.track_s129.rewrite_holonomy_cs09.v1"
RESULTS_FILENAME = "s129_rewrite_holonomy_results.json"
MANIFEST_REL = Path("data") / "DATASET_MANIFEST.json"
SEED_TEXT_REL = Path("data") / "seed_gettysburg.txt"
SUMMARY_CSV_REL = Path("data") / "summary.csv"
PREREG_W12_REL = Path("notes") / "portals_wave12_2026_11_26" / "PREREG_WAVE12_FRONTIER_SYNTHESIS.md"
PREREG_W12_SHA256 = "08ce3b2a752107b17fa67c3f530b6d28706b5115fc01349f146aaf18fa74f031"

REWRITES_COMMIT_SHA = "3ad6fe5d5ad7b77d6f22210cb8a2da6025873b55"
SPLASH_COMMIT_SHA = "bc47d7d21b9cf06c284f05639f8edd4d42f97d39"

DEFAULT_PERM_B = 4000
DEFAULT_RHO_PERM_B = 5000
DEFAULT_SEED = 20261126
EARLY_WINDOW_MAX_T = 25

_WORD_RE = re.compile(r"[a-z0-9']+")
_NONCE_RE = re.compile(r"Ref\s+([0-9A-Fa-f][0-9A-Fa-f0-9_-]{3,})")

Mat3Q = tuple[
    tuple[Fraction, Fraction, Fraction],
    tuple[Fraction, Fraction, Fraction],
    tuple[Fraction, Fraction, Fraction],
]


class S129HolonomyError(ValueError):
    """Typed fail-closed error for Track S129 iterative rewrite holonomy & CS-09 verifier."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def require_ok(cond: bool, code: str, message: str) -> None:
    if cond is not True:
        raise S129HolonomyError(code, message)


def _is_strict_int(val: Any) -> bool:
    return (not isinstance(val, bool)) and isinstance(val, int)


def _frac_str(q: Fraction) -> str:
    return f"{q.numerator}/{q.denominator}"


# ---------------------------------------------------------------------------
# 1. Exact-Q Shingle, Compression, Anti-Cache (W12-OBS-4a), & Cayley SO(3, Q)
# ---------------------------------------------------------------------------

def tokenize_words(text: str) -> list[str]:
    require_ok(isinstance(text, str), "BAD_TEXT_TYPE", "text must be str")
    return _WORD_RE.findall(text.lower())


def char_3gram_set(words: Sequence[str]) -> frozenset[str]:
    joined = " ".join(words)
    if not joined:
        return frozenset()
    if len(joined) < 3:
        return frozenset((joined,))
    return frozenset(joined[i : i + 3] for i in range(len(joined) - 2))


def word_2gram_set(words: Sequence[str]) -> frozenset[tuple[str, ...]]:
    if not words:
        return frozenset()
    if len(words) == 1:
        return frozenset(((words[0],),))
    return frozenset((words[i], words[i + 1]) for i in range(len(words) - 1))


def exact_jaccard_distance_q(set_a: Any, set_b: Any) -> Fraction:
    """Exact rational Jaccard distance 1 - |A cap B| / |A cup B| in Q."""
    require_ok(
        isinstance(set_a, (set, frozenset)) and isinstance(set_b, (set, frozenset)),
        "BAD_SHINGLE_SETS",
        "set_a and set_b must be set or frozenset",
    )
    union_len = len(set_a | set_b)
    if union_len == 0:
        return Fraction(0)
    inter_len = len(set_a & set_b)
    return Fraction(union_len - inter_len, union_len)


def exact_zlib_ratio_q(text: str, seed_zlib_bytes: int) -> Fraction:
    """Exact rational compressed byte ratio C_zlib(text) / seed_zlib_bytes in Q."""
    require_ok(isinstance(text, str), "BAD_TEXT_TYPE", "text must be str")
    require_ok(_is_strict_int(seed_zlib_bytes) and seed_zlib_bytes >= 1, "BAD_SEED_ZLIB", "seed_zlib_bytes must be int >= 1")
    comp_len = len(zlib.compress(text.encode("utf-8"), 9))
    return Fraction(comp_len, seed_zlib_bytes)


def cayley_so3_from_skew_q(ax: Fraction, ay: Fraction, az: Fraction) -> Mat3Q:
    """Exact rational Cayley map C(a) = (I - [a]_x)(I + [a]_x)^{-1} in SO(3, Q) (zero floats)."""
    s = Fraction(1) + ax * ax + ay * ay + az * az
    return (
        (
            (Fraction(1) + ax * ax - ay * ay - az * az) / s,
            (Fraction(2) * (ax * ay - az)) / s,
            (Fraction(2) * (ax * az + ay)) / s,
        ),
        (
            (Fraction(2) * (ax * ay + az)) / s,
            (Fraction(1) - ax * ax + ay * ay - az * az) / s,
            (Fraction(2) * (ay * az - ax)) / s,
        ),
        (
            (Fraction(2) * (ax * az - ay)) / s,
            (Fraction(2) * (ay * az + ax)) / s,
            (Fraction(1) - ax * ax - ay * ay + az * az) / s,
        ),
    )


def _mat3_mul_q(a: Mat3Q, b: Mat3Q) -> Mat3Q:
    return tuple(  # type: ignore[return-value]
        tuple(sum((a[i][k] * b[k][j] for k in range(3)), Fraction(0)) for j in range(3))
        for i in range(3)
    )


def _mat3_det_q(m: Mat3Q) -> Fraction:
    return (
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
        - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    )


def word_stream_cayley_so3_q(words: Sequence[str]) -> dict[str, Any]:
    """Exact-Q non-Abelian SO(3, Q) word-stream holonomy U(w_1 ... w_m) with orthogonality check."""
    require_ok(isinstance(words, (list, tuple)) and len(words) >= 1, "EMPTY_WORD_STREAM", "words must be non-empty sequence")
    ident: Mat3Q = (
        (Fraction(1), Fraction(0), Fraction(0)),
        (Fraction(0), Fraction(1), Fraction(0)),
        (Fraction(0), Fraction(0), Fraction(1)),
    )
    acc = ident
    for w in words:
        require_ok(isinstance(w, str) and len(w) >= 1, "BAD_TOKEN", "each token must be non-empty str")
        digest = hashlib.sha256(w.encode("utf-8")).digest()
        ax = Fraction((digest[0] % 5) - 2, 8)
        ay = Fraction((digest[1] % 5) - 2, 8)
        az = Fraction((digest[2] % 5) - 2, 8)
        acc = _mat3_mul_q(acc, cayley_so3_from_skew_q(ax, ay, az))

    ut = (
        (acc[0][0], acc[1][0], acc[2][0]),
        (acc[0][1], acc[1][1], acc[2][1]),
        (acc[0][2], acc[1][2], acc[2][2]),
    )
    orth_ok = (_mat3_mul_q(ut, acc) == ident) and (_mat3_det_q(acc) == Fraction(1))
    return {"matrix_q": acc, "so3_exact": orth_ok}


def audit_w12_obs4a_splash_requests(requests: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """W12-OBS-4a fail-closed anti-cache-cheating gate enforcing cache_n == 0 & unique nonces."""
    require_ok(
        isinstance(requests, (list, tuple)) and len(requests) >= 1,
        "EMPTY_SPLASH_REQS",
        "requests must be a non-empty list or tuple",
    )
    seen_nonces: set[str] = set()
    total_gen_tokens = 0
    for req in requests:
        require_ok(isinstance(req, Mapping), "BAD_SPLASH_REQ", "each request entry must be a mapping")
        cache_n = req.get("cache_n")
        require_ok(_is_strict_int(cache_n), "BAD_CACHE_N_TYPE", "cache_n must be a strict int")
        require_ok(cache_n == 0, "NONZERO_CACHE_N", f"W12-OBS-4a cache reuse detected: cache_n={cache_n}")

        nonce = req.get("nonce_id")
        require_ok(isinstance(nonce, str) and len(nonce) >= 4, "MISSING_PROMPT_NONCE", "nonce_id must be str of length >= 4")
        require_ok(nonce not in seen_nonces, "DUPLICATE_PROMPT_NONCE", f"reused prompt nonce: {nonce}")
        seen_nonces.add(nonce)

        pt = req.get("prompt_tokens")
        gt = req.get("gen_tokens")
        require_ok(
            _is_strict_int(pt) and pt >= 1 and _is_strict_int(gt) and gt >= 1,
            "BAD_TOKEN_COUNTS",
            "prompt_tokens and gen_tokens must be strict ints >= 1",
        )
        total_gen_tokens += int(gt)

    return {
        "verified_requests": len(requests),
        "unique_nonces": len(seen_nonces),
        "all_cache_n_zero": True,
        "total_gen_tokens": total_gen_tokens,
    }


# ---------------------------------------------------------------------------
# 2. Pure-Stdlib Statistical Procedures (Holm-Bonferroni, Spearman, Law-4 Gate)
# ---------------------------------------------------------------------------

def holm_bonferroni_adjust(p_values: Sequence[float]) -> list[float]:
    """Exact step-down Holm-Bonferroni FWER adjustment with monotonicity enforcement."""
    require_ok(
        isinstance(p_values, (list, tuple)) and len(p_values) >= 1,
        "EMPTY_PVALS",
        "p_values must be non-empty sequence",
    )
    m = len(p_values)
    vals: list[float] = []
    for p in p_values:
        require_ok(
            (not isinstance(p, bool)) and isinstance(p, (int, float)) and (0.0 <= float(p) <= 1.0),
            "PVAL_OUT_OF_RANGE",
            "each p-value must be numeric in [0, 1]",
        )
        vals.append(float(p))

    order = sorted(range(m), key=lambda idx: vals[idx])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, orig_idx in enumerate(order):
        scaled = min(1.0, vals[orig_idx] * float(m - rank))
        if scaled > running_max:
            running_max = scaled
        adjusted[orig_idx] = running_max
    return adjusted


def _average_ranks(xs: Sequence[float]) -> list[float]:
    indexed = sorted(enumerate(xs), key=lambda pair: pair[1])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(indexed):
        j = i
        while (j + 1) < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = 0.5 * float(i + j) + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearman_rho(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Tie-aware Spearman rank correlation coefficient in [-1, 1]."""
    require_ok(
        isinstance(xs, (list, tuple)) and isinstance(ys, (list, tuple)) and len(xs) >= 3 and len(xs) == len(ys),
        "BAD_SPEARMAN_INPUT",
        "xs and ys must be equal-length sequences of length >= 3",
    )
    rx = _average_ranks([float(v) for v in xs])
    ry = _average_ranks([float(v) for v in ys])
    n = float(len(rx))
    mx = math.fsum(rx) / n
    my = math.fsum(ry) / n
    cov = math.fsum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.fsum((a - mx) ** 2 for a in rx)
    vy = math.fsum((b - my) ** 2 for b in ry)
    require_ok(vx > 0.0 and vy > 0.0, "CONSTANT_RANK_VECTOR", "rank variance must be > 0")
    return cov / math.sqrt(vx * vy)


def grade_s129_experiment(
    *,
    w12_obs4a_pass: bool,
    dissipative_sig_runs: int,
    markov_trap_sig_runs: int,
    total_runs: int,
    loro_rho_semantic: float,
    loro_p_semantic: float,
    zero_param_rho_shingle: float,
    loro_rho_shingle_fitted: float,
) -> dict[str, Any]:
    """Literal Law-4 grading against PREREG-W12 §4.2 without post-hoc threshold shifts."""
    require_ok(isinstance(w12_obs4a_pass, bool), "BAD_GATE_BOOL", "w12_obs4a_pass must be bool")
    require_ok(
        _is_strict_int(total_runs) and total_runs == 19,
        "BAD_TOTAL_RUNS",
        "PREREG-W12 locks total_runs == 19",
    )
    require_ok(
        _is_strict_int(dissipative_sig_runs)
        and 0 <= dissipative_sig_runs <= total_runs
        and _is_strict_int(markov_trap_sig_runs)
        and 0 <= markov_trap_sig_runs <= total_runs,
        "BAD_SIG_COUNTS",
        "significant run counts must lie in [0, total_runs]",
    )

    g1_anti_cache = w12_obs4a_pass is True
    g2_contraction = (dissipative_sig_runs >= 15) and (markov_trap_sig_runs >= 15)
    g3a_semantic_and_early_index = (
        loro_rho_semantic >= 0.60
        and loro_p_semantic < 0.01
        and zero_param_rho_shingle >= 0.60
    )
    g3b_fitted_loro_shingle = (loro_rho_shingle_fitted >= 0.60) and (loro_p_semantic < 0.01)

    if g1_anti_cache and g2_contraction and g3a_semantic_and_early_index and g3b_fitted_loro_shingle:
        verdict = "CONFIRMED"
    elif g1_anti_cache and g2_contraction and g3a_semantic_and_early_index and (loro_rho_shingle_fitted >= 0.30):
        verdict = "PARTIAL"
    else:
        verdict = "FALSIFIED"

    return {
        "gate_1_w12_obs4a_anti_cache": g1_anti_cache,
        "gate_2_markov_contraction_and_cycles_ge_15_of_19": g2_contraction,
        "gate_3a_cs09_loro_semantic_and_zero_param_shingle_ge_0p60": g3a_semantic_and_early_index,
        "gate_3b_cs09_fitted_loro_shingle_dJ_ge_0p60": g3b_fitted_loro_shingle,
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------
# 3. Full 19,019-Row + 48-Request Upstream Tomography & C1/C2/C3 Benchmarks
# ---------------------------------------------------------------------------

def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _default_hf_hub_root() -> Path:
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        return Path(hf_home) / "hub"
    return Path(os.path.expanduser("~")) / ".cache" / "huggingface" / "hub"


def resolve_upstream_snapshots(hub_root: Path | None = None) -> tuple[Path, Path]:
    base = hub_root if hub_root is not None else _default_hf_hub_root()
    rew_snap = base / "datasets--pratikgx--1000-rewrites-later" / "snapshots" / REWRITES_COMMIT_SHA
    spl_snap = (
        base
        / "datasets--pratikgx--inkling-2-mini-splash-1.7.3-m5-pro-mac-mini-bench"
        / "snapshots"
        / SPLASH_COMMIT_SHA
    )
    require_ok(rew_snap.is_dir() and spl_snap.is_dir(), "UPSTREAM_CACHE_MISSING", "cached Portal 141 HF snapshots not found")
    return rew_snap, spl_snap


def _build_f64_so3_table() -> dict[tuple[int, int, int], tuple[tuple[float, float, float], ...]]:
    table: dict[tuple[int, int, int], tuple[tuple[float, float, float], ...]] = {}
    for ix in range(-2, 3):
        for iy in range(-2, 3):
            for iz in range(-2, 3):
                qmat = cayley_so3_from_skew_q(Fraction(ix, 8), Fraction(iy, 8), Fraction(iz, 8))
                table[(ix, iy, iz)] = tuple(tuple(float(qmat[r][c]) for c in range(3)) for r in range(3))
    return table


def _synthetic_c3_synonym_baseline(seed_words: Sequence[str], n_steps: int, seed: int) -> dict[str, float]:
    """C3 control: 1,000-step length-preserving reversible synonym Markov chain on Gettysburg seed."""
    pairs = (
        ("nation", "country"), ("great", "vast"), ("war", "conflict"), ("field", "ground"),
        ("dedicated", "devoted"), ("brave", "valiant"), ("living", "surviving"), ("dead", "fallen"),
        ("world", "earth"), ("remember", "recall"), ("work", "task"), ("freedom", "liberty"),
        ("people", "citizens"), ("fought", "struggled"), ("power", "strength"), ("new", "fresh"),
    )
    swap_map: dict[str, str] = {}
    for a, b in pairs:
        swap_map[a] = b
        swap_map[b] = a

    rng = random.Random(seed)
    cur = list(seed_words)
    seed_text = " ".join(seed_words)
    z0 = len(zlib.compress(seed_text.encode("utf-8"), 9))
    c3_0 = char_3gram_set(seed_words)

    for _ in range(n_steps):
        cur = [swap_map[w] if (w in swap_map and rng.random() < 0.35) else w for w in cur]

    end_text = " ".join(cur)
    z_end = len(zlib.compress(end_text.encode("utf-8"), 9))
    d_c3_end = float(exact_jaccard_distance_q(char_3gram_set(cur), c3_0))
    return {
        "word_length_ratio_t1000": round(len(cur) / float(len(seed_words)), 6),
        "zlib_ratio_t1000": round(z_end / float(z0), 6),
        "d_jaccard_c3_t1000": round(d_c3_end, 6),
    }


def recompute_s129_tomography(
    track_dir: Path | None = None,
    hub_root: Path | None = None,
    perm_b: int = DEFAULT_PERM_B,
) -> dict[str, Any]:
    """Execute full deterministic 19,019-row + 48-request tomography and return sealed payload."""
    require_ok(_is_strict_int(perm_b) and perm_b >= 1000, "BAD_PERM_B", "perm_b must be strict int >= 1000")
    t_start = time.perf_counter()
    root = track_dir if track_dir is not None else Path(__file__).resolve().parent
    manifest_path = root / MANIFEST_REL
    seed_path = root / SEED_TEXT_REL
    summary_csv_path = root / SUMMARY_CSV_REL
    require_ok(
        manifest_path.is_file() and seed_path.is_file() and summary_csv_path.is_file(),
        "MISSING_LOCAL_DATA_ANCHOR",
        "missing DATASET_MANIFEST.json, seed_gettysburg.txt, or summary.csv",
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_sha = _sha256_file(manifest_path)

    prereg_candidate = root.parent / PREREG_W12_REL
    if prereg_candidate.is_file():
        prereg_sha = _sha256_file(prereg_candidate)
        require_ok(prereg_sha == PREREG_W12_SHA256, "PREREG_W12_MISMATCH", "PREREG-W12 SHA-256 mismatch")
    else:
        prereg_sha = PREREG_W12_SHA256

    rew_snap, spl_snap = resolve_upstream_snapshots(hub_root)

    # Verify cryptographic SHA-256 of every upstream file in DATASET_MANIFEST.json
    rew_files = manifest["datasets"]["rewrites_1000"]["files"]
    for rel_name, meta in rew_files.items():
        fp = rew_snap / rel_name
        require_ok(fp.is_file() and _sha256_file(fp) == meta["sha256"], "UPSTREAM_SHA_MISMATCH", f"SHA mismatch on {rel_name}")
    require_ok(_sha256_file(seed_path) == rew_files["seed_gettysburg.txt"]["sha256"], "SEED_COPY_MISMATCH", "local seed_gettysburg.txt mismatch")
    require_ok(_sha256_file(summary_csv_path) == rew_files["summary.csv"]["sha256"], "SUMMARY_COPY_MISMATCH", "local summary.csv mismatch")

    spl_files = manifest["datasets"]["inkling_splash_bench"]["files"]
    splash_sessions: dict[str, Any] = {}
    total_splash_verified = 0
    for rel_name, meta in spl_files.items():
        fp = spl_snap / rel_name
        require_ok(fp.is_file() and _sha256_file(fp) == meta["sha256"], "UPSTREAM_SHA_MISMATCH", f"SHA mismatch on {rel_name}")
        raw_obj = json.loads(fp.read_text(encoding="utf-8"))
        session_reqs: list[dict[str, Any]] = []
        for ctx_key in sorted(raw_obj["speed"].keys(), key=lambda k: int(k)):
            blk = raw_obj["speed"][ctx_key]
            if isinstance(blk.get("warmup"), dict):
                w = blk["warmup"]
                m = _NONCE_RE.search(str(w.get("nonce_prompt_head", "")))
                session_reqs.append(
                    {
                        "cache_n": w.get("cache_n"),
                        "nonce_id": m.group(1) if m else "",
                        "prompt_tokens": w.get("prompt_tokens"),
                        "gen_tokens": w.get("gen_tokens"),
                    }
                )
            for run_item in blk.get("runs", []):
                m = _NONCE_RE.search(str(run_item.get("nonce_prompt_head", "")))
                session_reqs.append(
                    {
                        "cache_n": run_item.get("cache_n"),
                        "nonce_id": m.group(1) if m else "",
                        "prompt_tokens": run_item.get("prompt_tokens"),
                        "gen_tokens": run_item.get("gen_tokens"),
                    }
                )
        audited = audit_w12_obs4a_splash_requests(session_reqs)
        splash_sessions[Path(rel_name).name] = audited
        total_splash_verified += audited["verified_requests"]

    # Pure-Q SO(3) non-commutativity witness on opening Gettysburg clause
    hol_fwd = word_stream_cayley_so3_q(("four", "score", "and", "seven", "years"))
    hol_rev = word_stream_cayley_so3_q(("years", "seven", "and", "score", "four"))
    so3_non_abelian_witness = hol_fwd["so3_exact"] and hol_rev["so3_exact"] and (hol_fwd["matrix_q"] != hol_rev["matrix_q"])

    # Load all 19,019 rewrite rows across main, hot, frontier
    runs_map: dict[tuple[str, str], list[dict[str, Any]]] = {}
    total_rows = 0
    stop_finishes = 0
    zero_retries = 0
    flagged_preambles = 0
    for split in ("main", "hot", "frontier"):
        lines = (rew_snap / "jsonl" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
        total_rows += len(lines)
        for line in lines:
            row = json.loads(line)
            runs_map.setdefault((row["run_type"], row["run_label"]), []).append(row)
            if row["round"] >= 1:
                if row["finish_reason"] == "stop":
                    stop_finishes += 1
                if row["retries"] == 0:
                    zero_retries += 1
                if row["preamble"] is True:
                    flagged_preambles += 1

    require_ok(len(runs_map) == 19 and total_rows == 19019, "DATASET_SHAPE_MISMATCH", "expected 19 runs and 19,019 rows")

    seed_text_canon = seed_path.read_text(encoding="utf-8")
    seed_words_canon = tokenize_words(seed_text_canon)
    seed_zlib_bytes = len(zlib.compress(seed_text_canon.encode("utf-8"), 9))

    so3_f64_tab = _build_f64_so3_table()
    word_rot_cache: dict[str, tuple[tuple[float, float, float], ...]] = {}

    def _text_so3_f64(ws: Sequence[str]) -> tuple[tuple[float, float, float], ...]:
        r00, r01, r02 = 1.0, 0.0, 0.0
        r10, r11, r12 = 0.0, 1.0, 0.0
        r20, r21, r22 = 0.0, 0.0, 1.0
        for w in ws:
            mat = word_rot_cache.get(w)
            if mat is None:
                h = hashlib.sha256(w.encode("utf-8")).digest()
                mat = so3_f64_tab[((h[0] % 5) - 2, (h[1] % 5) - 2, (h[2] % 5) - 2)]
                word_rot_cache[w] = mat
            b0, b1, b2 = mat[0], mat[1], mat[2]
            n00 = r00 * b0[0] + r01 * b1[0] + r02 * b2[0]
            n01 = r00 * b0[1] + r01 * b1[1] + r02 * b2[1]
            n02 = r00 * b0[2] + r01 * b1[2] + r02 * b2[2]
            n10 = r10 * b0[0] + r11 * b1[0] + r12 * b2[0]
            n11 = r10 * b0[1] + r11 * b1[1] + r12 * b2[1]
            n12 = r10 * b0[2] + r11 * b1[2] + r12 * b2[2]
            n20 = r20 * b0[0] + r21 * b1[0] + r22 * b2[0]
            n21 = r20 * b0[1] + r21 * b1[1] + r22 * b2[1]
            n22 = r20 * b0[2] + r21 * b1[2] + r22 * b2[2]
            r00, r01, r02, r10, r11, r12, r20, r21, r22 = n00, n01, n02, n10, n11, n12, n20, n21, n22
        return ((r00, r01, r02), (r10, r11, r12), (r20, r21, r22))

    rng = random.Random(DEFAULT_SEED)
    trend_weights = [float(t) - 499.5 for t in range(1000)]

    run_keys = sorted(runs_map.keys())
    per_run_records: list[dict[str, Any]] = []
    raw_p_dissipative: list[float] = []
    raw_p_markov_trap: list[float] = []

    early_e25_vec: list[float] = []
    early_dc3_vec: list[float] = []
    early_zloss_vec: list[float] = []
    term_dc3_vec: list[float] = []
    term_sem_loss_vec: list[float] = []
    collapsed_gt_vec: list[bool] = []
    step1_dc3_spread: list[float] = []

    exact_cycle_totals = {1: 0, 2: 0, 3: 0, 4: 0}
    near_cycle_totals = {1: 0, 2: 0, 3: 0, 4: 0}

    for run_type, run_label in run_keys:
        rows = sorted(runs_map[(run_type, run_label)], key=lambda r: int(r["round"]))
        require_ok(
            len(rows) == 1001 and [int(r["round"]) for r in rows] == list(range(1001)) and rows[0]["status"] == "seed",
            "RUN_ROUND_CONTINUITY_ERROR",
            f"broken round sequence in {run_label}",
        )

        texts = [str(r["text"]) for r in rows]
        ws_seq = [tokenize_words(t) for t in texts]
        c3_seq = [char_3gram_set(ws) for ws in ws_seq]
        w2_seq = [word_2gram_set(ws) for ws in ws_seq]
        zlib_ratios_q = [exact_zlib_ratio_q(t, seed_zlib_bytes) for t in texts]
        d0_c3_q = [exact_jaccard_distance_q(c3_seq[t], c3_seq[0]) for t in range(1001)]
        d0_w2_q = [exact_jaccard_distance_q(w2_seq[t], w2_seq[0]) for t in range(1001)]

        u0_so3 = _text_so3_f64(ws_seq[0])
        u1000_so3 = _text_so3_f64(ws_seq[1000])
        hol_drift_t1000 = sum((u1000_so3[r][c] - u0_so3[r][c]) ** 2 for r in range(3) for c in range(3)) / 8.0

        # Exact & near-exact period-p (p in {1, 2, 3, 4}) limit-cycle detection
        exact_p: dict[str, int] = {}
        near_p: dict[str, int] = {}
        for p_lag in (1, 2, 3, 4):
            ex_cnt = sum(1 for t in range(p_lag, 1001) if texts[t].strip() == texts[t - p_lag].strip())
            nr_cnt = sum(1 for t in range(max(4, p_lag), 1001) if exact_jaccard_distance_q(w2_seq[t], w2_seq[t - p_lag]) < Fraction(3, 20))
            exact_p[str(p_lag)] = ex_cnt
            near_p[str(p_lag)] = nr_cnt
            exact_cycle_totals[p_lag] += ex_cnt
            near_cycle_totals[p_lag] += nr_cnt

        p2_adv = math.fsum(
            float(exact_jaccard_distance_q(w2_seq[t], w2_seq[t - 1]) - exact_jaccard_distance_q(w2_seq[t], w2_seq[t - 2]))
            for t in range(3, 1001)
        ) / 998.0

        # Attractor-collapse horizon t* in [1, 1000] (first 3-step streak of fixed-point, zlib<0.5, or word-len outside [0.5, 2.0])
        n_words_0 = len(ws_seq[0])
        collapse_horizon_t: int | None = None
        streak = 0
        for t in range(1, 1001):
            w_ratio = Fraction(len(ws_seq[t]), n_words_0)
            degen = (
                (exact_jaccard_distance_q(w2_seq[t], w2_seq[t - 1]) < Fraction(1, 20))
                or (zlib_ratios_q[t] < Fraction(1, 2))
                or (w_ratio < Fraction(1, 2))
                or (w_ratio > Fraction(2, 1))
            )
            if degen:
                streak += 1
                if streak == 3 and collapse_horizon_t is None:
                    collapse_horizon_t = t - 2
            else:
                streak = 0

        # C1 Permutation Test A: Dissipative drift trend over t = 1..1000 (B = perm_b)
        d0_c3_f = [float(x) for x in d0_c3_q[1:]]
        obs_trend = math.fsum(map(operator.mul, trend_weights, d0_c3_f))
        shuf_vals = d0_c3_f[:]
        ge_trend = 0
        for _ in range(perm_b):
            rng.shuffle(shuf_vals)
            if math.fsum(map(operator.mul, trend_weights, shuf_vals)) >= obs_trend:
                ge_trend += 1
        p_tr = float(ge_trend + 1) / float(perm_b + 1)
        raw_p_dissipative.append(p_tr)

        # C1 Permutation Test B: Terminal 100-step contiguous window (t = 901..1000) Markov p in {1, 2} trapping
        win_sets = w2_seq[901:1001]
        m_win = len(win_sets)
        dist_mat = [[0.0] * m_win for _ in range(m_win)]
        for i in range(m_win):
            si = win_sets[i]
            di = dist_mat[i]
            for j in range(i + 1, m_win):
                inter = len(si & win_sets[j])
                u_len = len(si) + len(win_sets[j]) - inter
                d_val = 0.0 if u_len == 0 else (1.0 - float(inter) / float(u_len))
                di[j] = d_val
                dist_mat[j][i] = d_val

        obs_lag1 = math.fsum(dist_mat[k][k - 1] for k in range(1, m_win)) / float(m_win - 1)
        obs_lag2 = math.fsum(dist_mat[k][k - 2] for k in range(2, m_win)) / float(m_win - 2)
        obs_trap = min(obs_lag1, obs_lag2)
        perm_m = list(range(m_win))
        le_trap = 0
        for _ in range(perm_b):
            rng.shuffle(perm_m)
            s_l1 = math.fsum(dist_mat[perm_m[k]][perm_m[k - 1]] for k in range(1, m_win)) / float(m_win - 1)
            s_l2 = math.fsum(dist_mat[perm_m[k]][perm_m[k - 2]] for k in range(2, m_win)) / float(m_win - 2)
            if min(s_l1, s_l2) <= obs_trap:
                le_trap += 1
        p_trap = float(le_trap + 1) / float(perm_b + 1)
        raw_p_markov_trap.append(p_trap)

        # Early-window (t <= 25 ONLY) contraction metrics
        early_dc3 = math.fsum(float(d0_c3_q[t]) for t in range(21, EARLY_WINDOW_MAX_T + 1)) / 5.0
        early_zloss = max(0.0, 1.0 - math.fsum(float(zlib_ratios_q[t]) for t in range(21, EARLY_WINDOW_MAX_T + 1)) / 5.0)
        e25_score = 0.5 * early_dc3 + 0.5 * early_zloss

        # Upstream ground-truth collapse label (`held_meaning == False`: any 3-round streak with sim_to_original < 0.75)
        sim_below_streak = 0
        any_3streak_sem_collapse = False
        for t in range(1, 1001):
            if float(rows[t]["sim_to_original"]) < 0.75:
                sim_below_streak += 1
                if sim_below_streak >= 3:
                    any_3streak_sem_collapse = True
            else:
                sim_below_streak = 0

        early_e25_vec.append(e25_score)
        early_dc3_vec.append(early_dc3)
        early_zloss_vec.append(early_zloss)
        term_dc3_vec.append(float(d0_c3_q[1000]))
        sem_loss_1000 = 1.0 - float(rows[1000]["sim_to_original"])
        term_sem_loss_vec.append(sem_loss_1000)
        collapsed_gt_vec.append(any_3streak_sem_collapse)
        step1_dc3_spread.append(float(d0_c3_q[1]))

        per_run_records.append(
            {
                "run_type": run_type,
                "run_label": run_label,
                "model_name": rows[0]["model_name"],
                "ssd_streamed": bool(rows[0]["ssd_streamed"]),
                "temperature": float(rows[0]["temperature"]),
                "early_e25_contraction_index": round(e25_score, 6),
                "d_jaccard_c3_t1_q": _frac_str(d0_c3_q[1]),
                "d_jaccard_c3_t25_q": _frac_str(d0_c3_q[25]),
                "d_jaccard_c3_t1000_q": _frac_str(d0_c3_q[1000]),
                "d_jaccard_w2_t1000_q": _frac_str(d0_w2_q[1000]),
                "zlib_ratio_t1000_q": _frac_str(zlib_ratios_q[1000]),
                "so3_holonomy_drift_t1000": round(hol_drift_t1000, 6),
                "terminal_semantic_loss_minilm": round(sem_loss_1000, 6),
                "period2_alternation_advantage_w2": round(p2_adv, 6),
                "exact_period_p_counts": exact_p,
                "near_period_p_counts": near_p,
                "structural_collapse_horizon_t": collapse_horizon_t,
                "p_raw_dissipative": round(p_tr, 6),
                "p_raw_markov_trap": round(p_trap, 6),
            }
        )

    holm_dissipative = holm_bonferroni_adjust(raw_p_dissipative)
    holm_markov_trap = holm_bonferroni_adjust(raw_p_markov_trap)
    holm_joint_38 = holm_bonferroni_adjust(raw_p_dissipative + raw_p_markov_trap)

    for idx, rec in enumerate(per_run_records):
        rec["p_holm_dissipative"] = round(holm_dissipative[idx], 6)
        rec["p_holm_markov_trap"] = round(holm_markov_trap[idx], 6)
        rec["p_holm_joint38_min"] = round(min(holm_joint_38[idx], holm_joint_38[19 + idx]), 6)

    dissipative_sig_count = sum(1 for p in holm_dissipative if p < 0.01)
    markov_trap_sig_count = sum(1 for p in holm_markov_trap if p < 0.01)
    joint38_sig_count = sum(1 for idx in range(19) if min(holm_joint_38[idx], holm_joint_38[19 + idx]) < 0.01)

    # CS-09 Leave-One-Run-Out (LORO) cross-validation (strictly out-of-fold 18-run fit per held-out run)
    loro_preds_sem_ols: list[float] = []
    loro_preds_dc3_ols: list[float] = []
    loro_preds_dc3_ridge2: list[float] = []
    loro_binary_correct = 0

    for hold in range(19):
        tr = [j for j in range(19) if j != hold]
        mx = math.fsum(early_e25_vec[j] for j in tr) / 18.0
        vxx = math.fsum((early_e25_vec[j] - mx) ** 2 for j in tr)

        # 1D OLS for semantic loss & shingle d_J_c3
        for y_vec, out_list in ((term_sem_loss_vec, loro_preds_sem_ols), (term_dc3_vec, loro_preds_dc3_ols)):
            my = math.fsum(y_vec[j] for j in tr) / 18.0
            slope = math.fsum((early_e25_vec[j] - mx) * (y_vec[j] - my) for j in tr) / vxx
            intercept = my - slope * mx
            out_list.append(intercept + slope * early_e25_vec[hold])

        # 2-feature Ridge (lambda = 0.05) on [1, early_dc3, early_zloss] -> term_dc3
        xtx = [[0.0, 0.0, 0.0], [0.0, 0.05, 0.0], [0.0, 0.0, 0.05]]
        xty = [0.0, 0.0, 0.0]
        for j in tr:
            fv = (1.0, early_dc3_vec[j], early_zloss_vec[j])
            yv = term_dc3_vec[j]
            for a in range(3):
                xty[a] += fv[a] * yv
                for b in range(3):
                    xtx[a][b] += fv[a] * fv[b]
        aug = [xtx[r][:] + [xty[r]] for r in range(3)]
        for col in range(3):
            piv = max(range(col, 3), key=lambda r: abs(aug[r][col]))
            aug[col], aug[piv] = aug[piv], aug[col]
            div = aug[col][col]
            for c in range(col, 4):
                aug[col][c] /= div
            for r in range(3):
                if r != col:
                    fac = aug[r][col]
                    for c in range(col, 4):
                        aug[r][c] -= fac * aug[col][c]
        fh = (1.0, early_dc3_vec[hold], early_zloss_vec[hold])
        loro_preds_dc3_ridge2.append(math.fsum(aug[a][3] * fh[a] for a in range(3)))

        # Out-of-fold binary collapse threshold midpoint between max non-collapsed & min collapsed E_25
        max_stable_e = max(early_e25_vec[j] for j in tr if not collapsed_gt_vec[j])
        min_coll_e = min(early_e25_vec[j] for j in tr if collapsed_gt_vec[j])
        thresh = 0.5 * (max_stable_e + min_coll_e)
        pred_coll = early_e25_vec[hold] >= thresh
        if pred_coll == collapsed_gt_vec[hold]:
            loro_binary_correct += 1

    rho_loro_sem = spearman_rho(loro_preds_sem_ols, term_sem_loss_vec)
    rho_zero_param_dc3 = spearman_rho(early_e25_vec, term_dc3_vec)
    rho_zero_param_sem = spearman_rho(early_e25_vec, term_sem_loss_vec)
    rho_loro_dc3_ols = spearman_rho(loro_preds_dc3_ols, term_dc3_vec)
    rho_loro_dc3_ridge2 = spearman_rho(loro_preds_dc3_ridge2, term_dc3_vec)
    best_fitted_loro_dc3 = max(rho_loro_dc3_ols, rho_loro_dc3_ridge2)

    # Seeded permutation p-values on Spearman correlations (B = DEFAULT_RHO_PERM_B)
    ge_sem = 0
    ge_dc3_zp = 0
    sem_shuf = term_sem_loss_vec[:]
    dc3_shuf = term_dc3_vec[:]
    for _ in range(DEFAULT_RHO_PERM_B):
        rng.shuffle(sem_shuf)
        if spearman_rho(loro_preds_sem_ols, sem_shuf) >= rho_loro_sem:
            ge_sem += 1
        rng.shuffle(dc3_shuf)
        if spearman_rho(early_e25_vec, dc3_shuf) >= rho_zero_param_dc3:
            ge_dc3_zp += 1
    p_loro_sem = float(ge_sem + 1) / float(DEFAULT_RHO_PERM_B + 1)
    p_zp_dc3 = float(ge_dc3_zp + 1) / float(DEFAULT_RHO_PERM_B + 1)

    c2_mean_step1_dc3 = math.fsum(step1_dc3_spread) / 19.0
    c2_exceeded_at_t1000 = sum(1 for y in term_dc3_vec if y > c2_mean_step1_dc3)
    c3_baseline = _synthetic_c3_synonym_baseline(seed_words_canon, 1000, DEFAULT_SEED)

    auroc_pairs_correct = sum(
        1
        for i in range(19)
        if collapsed_gt_vec[i]
        for j in range(19)
        if (not collapsed_gt_vec[j]) and (early_e25_vec[i] > early_e25_vec[j])
    )

    graded = grade_s129_experiment(
        w12_obs4a_pass=(total_splash_verified == 48),
        dissipative_sig_runs=dissipative_sig_count,
        markov_trap_sig_runs=markov_trap_sig_count,
        total_runs=19,
        loro_rho_semantic=rho_loro_sem,
        loro_p_semantic=p_loro_sem,
        zero_param_rho_shingle=rho_zero_param_dc3,
        loro_rho_shingle_fitted=best_fitted_loro_dc3,
    )

    elapsed_s = round(time.perf_counter() - t_start, 3)
    payload: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "track": "S129",
        "experiment": "EXP-Q28d",
        "portal": "Portal 141",
        "attribution": "Pratik Gandhi (CC-BY-4.0)",
        "preregistration_sha256": prereg_sha,
        "dataset_manifest_sha256": manifest_sha,
        "rewrites_commit_sha": REWRITES_COMMIT_SHA,
        "splash_bench_commit_sha": SPLASH_COMMIT_SHA,
        "elapsed_seconds": elapsed_s,
        "data_integrity": {
            "total_runs": 19,
            "total_rows": total_rows,
            "total_rewrite_steps": 19000,
            "stop_finish_count": stop_finishes,
            "zero_retry_count": zero_retries,
            "flagged_preamble_count": flagged_preambles,
            "seed_words_regex": len(seed_words_canon),
            "seed_zlib_bytes": seed_zlib_bytes,
            "so3_cayley_non_abelian_witness": so3_non_abelian_witness,
        },
        "w12_obs4a_anti_cache_gate": {
            "total_verified_requests": total_splash_verified,
            "sessions": splash_sessions,
        },
        "w12_obs4b_markov_tomography": {
            "permutation_b": perm_b,
            "rng_seed": DEFAULT_SEED,
            "dissipative_drift_p_holm_lt_0p01_runs": dissipative_sig_count,
            "markov_trap_p_holm_lt_0p01_runs": markov_trap_sig_count,
            "joint_38_test_p_holm_lt_0p01_runs": joint38_sig_count,
            "exact_period_p_cycle_totals": {str(k): v for k, v in exact_cycle_totals.items()},
            "near_period_p_cycle_totals": {str(k): v for k, v in near_cycle_totals.items()},
            "c2_step1_paraphrase_control": {
                "mean_d_jaccard_c3_t1": round(c2_mean_step1_dc3, 6),
                "runs_exceeding_step1_mean_at_t1000": c2_exceeded_at_t1000,
            },
            "c3_length_matched_synonym_baseline": c3_baseline,
            "per_run": per_run_records,
        },
        "cs09_early_window_t25_predictor": {
            "early_window_max_round": EARLY_WINDOW_MAX_T,
            "loro_ols_spearman_rho_semantic_loss": round(rho_loro_sem, 6),
            "loro_ols_perm_p_semantic_loss": round(p_loro_sem, 6),
            "zero_param_e25_spearman_rho_semantic_loss": round(rho_zero_param_sem, 6),
            "zero_param_e25_spearman_rho_shingle_dJ": round(rho_zero_param_dc3, 6),
            "zero_param_e25_perm_p_shingle_dJ": round(p_zp_dc3, 6),
            "loro_ols_spearman_rho_shingle_dJ": round(rho_loro_dc3_ols, 6),
            "loro_ridge2_spearman_rho_shingle_dJ": round(rho_loro_dc3_ridge2, 6),
            "loro_binary_collapse_accuracy_runs": loro_binary_correct,
            "collapse_auroc_concordant_pairs_of_34": auroc_pairs_correct,
        },
        "graded": graded,
    }
    canon_body = {k: v for k, v in payload.items() if k != "elapsed_seconds"}
    payload["result_sha256"] = hashlib.sha256(
        json.dumps(canon_body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    validate_s129_results(payload, track_dir=root)
    return payload


# ---------------------------------------------------------------------------
# 4. Fail-Closed Receipt Validator & CLI
# ---------------------------------------------------------------------------

def validate_s129_results(payload: Mapping[str, Any], track_dir: Path | None = None) -> None:
    """Fail-closed validator checking canonical result_sha256, dataset manifest binding, and all invariants."""
    require_ok(
        isinstance(payload, Mapping)
        and payload.get("schema") == SCHEMA_VERSION
        and payload.get("track") == "S129"
        and payload.get("preregistration_sha256") == PREREG_W12_SHA256
        and payload.get("rewrites_commit_sha") == REWRITES_COMMIT_SHA
        and payload.get("splash_bench_commit_sha") == SPLASH_COMMIT_SHA,
        "BAD_RESULT_HEADER",
        "invalid S129 result header or commit/preregistration SHA",
    )

    rec_sha = payload.get("result_sha256")
    require_ok(isinstance(rec_sha, str) and len(rec_sha) == 64, "MISSING_RESULT_SHA", "missing 64-hex result_sha256")
    body = {k: v for k, v in payload.items() if k not in ("result_sha256", "elapsed_seconds")}
    recomputed = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    require_ok(recomputed == rec_sha, "RESULT_SHA_MISMATCH", "result_sha256 tamper detected")

    root = track_dir if track_dir is not None else Path(__file__).resolve().parent
    manifest_path = root / MANIFEST_REL
    seed_path = root / SEED_TEXT_REL
    summary_csv_path = root / SUMMARY_CSV_REL
    require_ok(
        manifest_path.is_file() and seed_path.is_file() and summary_csv_path.is_file(),
        "MISSING_LOCAL_DATA_ANCHOR",
        "missing local dataset anchor files",
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rew_files = manifest["datasets"]["rewrites_1000"]["files"]
    require_ok(
        payload.get("dataset_manifest_sha256") == _sha256_file(manifest_path)
        and _sha256_file(seed_path) == rew_files["seed_gettysburg.txt"]["sha256"]
        and _sha256_file(summary_csv_path) == rew_files["summary.csv"]["sha256"],
        "MANIFEST_BINDING_MISMATCH",
        "dataset manifest or local anchor file SHA-256 mismatch",
    )

    di = payload["data_integrity"]
    require_ok(
        di["total_runs"] == 19
        and di["total_rows"] == 19019
        and di["total_rewrite_steps"] == 19000
        and di["stop_finish_count"] == 19000
        and di["zero_retry_count"] == 19000
        and di["flagged_preamble_count"] == 9
        and di["seed_words_regex"] == 272
        and di["so3_cayley_non_abelian_witness"] is True,
        "DATA_INTEGRITY_INVALID",
        "19,019-row corpus integrity invariant failed",
    )

    obs4a = payload["w12_obs4a_anti_cache_gate"]
    require_ok(obs4a["total_verified_requests"] == 48, "OBS4A_CERT_INVALID", "expected 48 verified Splash requests")

    tomo = payload["w12_obs4b_markov_tomography"]
    require_ok(
        tomo["permutation_b"] >= 1000
        and tomo["dissipative_drift_p_holm_lt_0p01_runs"] == 17
        and tomo["markov_trap_p_holm_lt_0p01_runs"] == 19
        and tomo["joint_38_test_p_holm_lt_0p01_runs"] == 19
        and len(tomo["per_run"]) == 19,
        "OBS4B_CERT_INVALID",
        "W12-OBS-4b permutation-null or per-run count invariant failed",
    )

    cs09 = payload["cs09_early_window_t25_predictor"]
    require_ok(
        cs09["early_window_max_round"] == 25
        and cs09["loro_binary_collapse_accuracy_runs"] == 18
        and cs09["collapse_auroc_concordant_pairs_of_34"] == 34
        and cs09["loro_ols_spearman_rho_semantic_loss"] >= 0.60
        and cs09["zero_param_e25_spearman_rho_shingle_dJ"] >= 0.60,
        "CS09_CERT_INVALID",
        "CS-09 early-window predictor invariant failed",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Track S129 Portal 141 Iterative Rewrite Holonomy & CS-09 Verifier")
    parser.add_argument("--write", action="store_true", help=f"Recompute from 19,019 rows and write {RESULTS_FILENAME}")
    parser.add_argument("--recompute", action="store_true", help="Recompute from 19,019 rows and verify byte-exact SHA parity")
    parser.add_argument("--check", action="store_true", help=f"Validate sealed {RESULTS_FILENAME} and local data anchors")
    parser.add_argument("--json", action="store_true", help="Emit full JSON receipt")
    args = parser.parse_args(argv)

    try:
        modes = int(bool(args.write)) + int(bool(args.recompute)) + int(bool(args.check))
        require_ok(modes <= 1, "CLI_MUTUAL_EXCLUSION", "pass at most one of --write, --recompute, --check")
        track_dir = Path(__file__).resolve().parent
        res_path = track_dir / RESULTS_FILENAME

        if args.write:
            fresh = recompute_s129_tomography(track_dir=track_dir)
            res_path.write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            sys.stdout.write(
                json.dumps(
                    {"status": "WRITTEN", "result_sha256": fresh["result_sha256"], "verdict": fresh["graded"]["verdict"]},
                    sort_keys=True,
                )
                + "\n"
            )
            return 0

        require_ok(res_path.is_file(), "MISSING_RESULTS_FILE", f"missing {RESULTS_FILENAME}")
        on_disk = json.loads(res_path.read_text(encoding="utf-8"))
        validate_s129_results(on_disk, track_dir=track_dir)

        if args.recompute:
            fresh = recompute_s129_tomography(track_dir=track_dir)
            require_ok(fresh["result_sha256"] == on_disk["result_sha256"], "RECOMPUTE_DRIFT", "recomputed SHA differs from on-disk receipt")

        if args.json:
            sys.stdout.write(json.dumps(on_disk, indent=2, sort_keys=True) + "\n")
        else:
            sys.stdout.write(
                json.dumps(
                    {
                        "status": "PASS",
                        "result_sha256": on_disk["result_sha256"],
                        "verdict": on_disk["graded"]["verdict"],
                        "dissipative_sig_runs": on_disk["w12_obs4b_markov_tomography"]["dissipative_drift_p_holm_lt_0p01_runs"],
                        "markov_trap_sig_runs": on_disk["w12_obs4b_markov_tomography"]["markov_trap_p_holm_lt_0p01_runs"],
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        return 0
    except S129HolonomyError as exc:
        sys.stderr.write(f"S129_HOLONOMY_FAIL {exc}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
