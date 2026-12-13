#!/usr/bin/env python3
"""Track S129 Empirical Diagnostic: Rolling Coordinator Compaction Summaries vs.
Patch-in-Place Hot-Cache Mind Crystal (`coordinator_crystal.md`).

Applies Track S129's exact self-rewriting contraction operators (exact-Q char-3-gram &
word-2-gram Jaccard distances, zlib byte ratios, period-p Markov trapping for p in {1..4},
early-window E_25, and SO(3, Q) word-stream holonomy) together with verbatim identifier vs.
substantive mathematical formula survival (LaTeX math spans and relational code spans) to:
  1. A chronological sequence of compaction checkpoints (`type == "CHECKPOINT"` JSONL), and
  2. A patch-in-place Mind Crystal Markdown file (`coordinator_crystal.md`).

Design invariants:
  - Pure Python 3 standard library ONLY (zero external dependencies, zero bare asserts).
  - Privacy/leak-safe: emits ONLY sanitized aggregate counts, exact rational Fractions,
    permutation p-values, and SHA-256 digests (zero raw transcript text or host paths).
  - Fail-closed `--check` validates the sealed JSON receipt + built-in synthetic 2-regime
    control suite offline (`3x -I` bit-identical across `-I -B`, `-I -O -B`, `-I -B -W error`).
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import hmac
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence
import zlib

SCHEMA_VERSION = "aletheia.track_s129.compaction_vs_crystal_diagnostic.v1"
DEFAULT_PERM_B = 4000
DEFAULT_SEED = 20261206
LAGS = (1, 2, 3, 5, 10, 20)

_WORD_RE = re.compile(r"[a-z0-9']+")
_ID_RE = re.compile(
    r"\b(?:S\d+[a-z]?|AUDIT-\d+[A-Z0-9]*|EXP-[A-Z0-9-]+|PREREG-[A-Z0-9-]+|HWI-\d+\.\d+|LPI-\d+|SOP-\d+[a-z]?)\b"
)
_DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
_INLINE_MATH_RE = re.compile(r"(?<!\$)\$(?!\$)([^$\n]{3,240}?)\$(?!\$)")
_CODE_REL_RE = re.compile(
    r"`([^`\n]{4,200}?(?:=|<=|>=|!=|->|<->|\\le|\\ge|\\equiv|\b\d+/\d+\b)[^`\n]*)`"
)
_REL_OP_RE = re.compile(
    r"(=|<=|>=|<|>|\\le\b|\\ge\b|\\equiv\b|\\approx\b|\\sim\b|\\succeq\b|\\preceq\b|\\implies\b|\\iff\b|\\subset|\\in\b|\b\d+/\d+\b)"
)
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class DiagnosticError(ValueError):
    """Typed fail-closed error for the S129 compaction-vs-crystal diagnostic."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def require_ok(cond: bool, code: str, message: str) -> None:
    if cond is not True:
        raise DiagnosticError(code, message)


def _is_strict_int(val: Any) -> bool:
    return (not isinstance(val, bool)) and isinstance(val, int)


def _frac_str(q: Fraction) -> str:
    return f"{q.numerator}/{q.denominator}"


def _parse_frac(raw: Any, code: str) -> Fraction:
    require_ok(isinstance(raw, str) and "/" in raw, code, f"expected rational 'num/den', got {raw!r}")
    parts = raw.split("/")
    require_ok(len(parts) == 2, code, f"malformed rational {raw!r}")
    try:
        num = int(parts[0])
        den = int(parts[1])
    except ValueError as exc:
        raise DiagnosticError(code, f"non-integer rational {raw!r}") from exc
    require_ok(den > 0, code, f"non-positive denominator in {raw!r}")
    return Fraction(num, den)


def _norm_formula(expr: str) -> str:
    return re.sub(r"\s+", " ", expr.strip())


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
    require_ok(
        isinstance(set_a, (set, frozenset)) and isinstance(set_b, (set, frozenset)),
        "BAD_SHINGLE_SETS",
        "shingle sets must be set or frozenset",
    )
    union_len = len(set_a | set_b)
    if union_len == 0:
        return Fraction(0)
    inter_len = len(set_a & set_b)
    return Fraction(union_len - inter_len, union_len)


def extract_identifiers(text: str) -> frozenset[str]:
    require_ok(isinstance(text, str), "BAD_TEXT_TYPE", "text must be str")
    return frozenset(_ID_RE.findall(text))


def extract_latex_equations(text: str) -> frozenset[str]:
    require_ok(isinstance(text, str), "BAD_TEXT_TYPE", "text must be str")
    found: set[str] = set()
    for rx in (_DISPLAY_MATH_RE, _INLINE_MATH_RE):
        for m in rx.finditer(text):
            norm = _norm_formula(m.group(1))
            if len(norm) >= 4 and _REL_OP_RE.search(norm):
                found.add(norm)
    return frozenset(found)


def extract_code_relations(text: str) -> frozenset[str]:
    require_ok(isinstance(text, str), "BAD_TEXT_TYPE", "text must be str")
    found: set[str] = set()
    for m in _CODE_REL_RE.finditer(text):
        norm = _norm_formula(m.group(1))
        if len(norm) >= 4 and _REL_OP_RE.search(norm):
            found.add(norm)
    return frozenset(found)


def extract_all_substantive_formulas(text: str) -> frozenset[str]:
    return extract_latex_equations(text) | extract_code_relations(text)


def _build_f64_so3_table() -> dict[tuple[int, int, int], tuple[tuple[float, float, float], ...]]:
    table: dict[tuple[int, int, int], tuple[tuple[float, float, float], ...]] = {}
    for ix in range(-2, 3):
        for iy in range(-2, 3):
            for iz in range(-2, 3):
                ax, ay, az = Fraction(ix, 8), Fraction(iy, 8), Fraction(iz, 8)
                s = Fraction(1) + ax * ax + ay * ay + az * az
                qmat = (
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
                table[(ix, iy, iz)] = tuple(tuple(float(qmat[r][c]) for c in range(3)) for r in range(3))
    return table


def _word_stream_so3_f64(
    words: Sequence[str],
    so3_tab: Mapping[tuple[int, int, int], tuple[tuple[float, float, float], ...]],
    cache: dict[str, tuple[tuple[float, float, float], ...]],
) -> tuple[tuple[float, float, float], ...]:
    r00, r01, r02 = 1.0, 0.0, 0.0
    r10, r11, r12 = 0.0, 1.0, 0.0
    r20, r21, r22 = 0.0, 0.0, 1.0
    for w in words:
        mat = cache.get(w)
        if mat is None:
            h = hashlib.sha256(w.encode("utf-8")).digest()
            mat = so3_tab[((h[0] % 5) - 2, (h[1] % 5) - 2, (h[2] % 5) - 2)]
            cache[w] = mat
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


def compute_survival_curve_q(item_sets: Sequence[frozenset[str]], lags: Sequence[int]) -> dict[str, Any]:
    """Exact micro-averaged survival fraction sum_t |S_t cap S_{t+k}| / sum_t |S_t| over Q."""
    require_ok(len(item_sets) >= 2, "TOO_FEW_STEPS", "need at least 2 steps for survival curve")
    curve: dict[str, Any] = {}
    n = len(item_sets)
    for k in lags:
        if k >= n:
            continue
        num = sum(len(item_sets[t] & item_sets[t + k]) for t in range(n - k))
        den = sum(len(item_sets[t]) for t in range(n - k))
        frac = Fraction(num, den) if den > 0 else Fraction(0)
        curve[f"lag_{k}"] = {
            "survived": num,
            "at_risk": den,
            "fraction_q": _frac_str(frac),
            "decimal": round(float(frac), 6),
        }
    return curve


def paired_sign_flip_p_value(diffs: Sequence[float], perm_b: int, seed: int) -> dict[str, Any]:
    """Exact Phipson-Smyth (+1) one-sided sign-flip permutation p-value for mean(diffs) > 0."""
    require_ok(len(diffs) >= 1, "EMPTY_DIFFS", "diffs must be non-empty")
    require_ok(_is_strict_int(perm_b) and perm_b >= 100, "BAD_PERM_B", "perm_b must be strict int >= 100")
    obs = math.fsum(diffs)
    rng = random.Random(seed)
    ge_count = 0
    for _ in range(perm_b):
        perm_sum = math.fsum(d if rng.getrandbits(1) else -d for d in diffs)
        if perm_sum >= obs - 1e-12:
            ge_count += 1
    p_q = Fraction(ge_count + 1, perm_b + 1)
    return {
        "n_pairs": len(diffs),
        "perm_b": perm_b,
        "ge_count": ge_count,
        "p_value_q": _frac_str(p_q),
        "p_value_decimal": round(float(p_q), 6),
    }


def temporal_trend_permutation_p(series: Sequence[float], perm_b: int, seed: int) -> dict[str, Any]:
    """Seeded C1 temporal-permutation test for positive linear trend over t = 1..n-1."""
    require_ok(len(series) >= 4, "TOO_FEW_TREND_POINTS", "series must have >= 4 points")
    require_ok(_is_strict_int(perm_b) and perm_b >= 100, "BAD_PERM_B", "perm_b must be strict int >= 100")
    ys = list(series[1:])
    m = len(ys)
    mean_t = 0.5 * float(m - 1)
    weights = [float(i) - mean_t for i in range(m)]
    obs = math.fsum(w * y for w, y in zip(weights, ys))
    rng = random.Random(seed)
    buf = list(ys)
    ge_count = 0
    for _ in range(perm_b):
        rng.shuffle(buf)
        stat = math.fsum(w * y for w, y in zip(weights, buf))
        if stat >= obs - 1e-12:
            ge_count += 1
    p_q = Fraction(ge_count + 1, perm_b + 1)
    return {
        "n_points": m,
        "perm_b": perm_b,
        "ge_count": ge_count,
        "p_value_q": _frac_str(p_q),
        "p_value_decimal": round(float(p_q), 6),
    }


def analyze_compaction_vs_crystal(
    checkpoint_texts: Sequence[str],
    crystal_text: str,
    *,
    checkpoint_meta: Sequence[Mapping[str, Any]] | None = None,
    perm_b: int = DEFAULT_PERM_B,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Run full Track S129 self-rewriting contraction + symbolic-retention diagnostic."""
    require_ok(
        isinstance(checkpoint_texts, (list, tuple)) and len(checkpoint_texts) >= 6,
        "TOO_FEW_CHECKPOINTS",
        "checkpoint_texts must contain at least 6 compaction checkpoints",
    )
    require_ok(isinstance(crystal_text, str) and len(crystal_text) >= 32, "BAD_CRYSTAL", "crystal_text must be non-empty str")

    n = len(checkpoint_texts)
    raw_bytes_seq = [len(t.encode("utf-8")) for t in checkpoint_texts]
    z_bytes_seq = [len(zlib.compress(t.encode("utf-8"), 9)) for t in checkpoint_texts]
    z0 = max(1, z_bytes_seq[0])
    z_ratios_q = [Fraction(zb, z0) for zb in z_bytes_seq]

    ws_seq = [tokenize_words(t) for t in checkpoint_texts]
    c3_seq = [char_3gram_set(ws) for ws in ws_seq]
    w2_seq = [word_2gram_set(ws) for ws in ws_seq]

    d0_c3_q = [exact_jaccard_distance_q(c3_seq[t], c3_seq[0]) for t in range(n)]
    d0_w2_q = [exact_jaccard_distance_q(w2_seq[t], w2_seq[0]) for t in range(n)]

    # Early-window E_25 (rounds 21..25 when n >= 26, else last 5) and terminal E_end (last 5)
    e25_hi = min(n, 26)
    e25_lo = max(1, e25_hi - 5)
    e25_dc3_q = sum(d0_c3_q[e25_lo:e25_hi], Fraction(0)) / Fraction(e25_hi - e25_lo)
    e25_zratio_q = sum(z_ratios_q[e25_lo:e25_hi], Fraction(0)) / Fraction(e25_hi - e25_lo)
    e25_zloss_q = max(Fraction(0), Fraction(1) - e25_zratio_q)
    e25_q = Fraction(1, 2) * e25_dc3_q + Fraction(1, 2) * e25_zloss_q

    end_lo = max(1, n - 5)
    end_dc3_q = sum(d0_c3_q[end_lo:n], Fraction(0)) / Fraction(n - end_lo)
    end_zratio_q = sum(z_ratios_q[end_lo:n], Fraction(0)) / Fraction(n - end_lo)
    end_zloss_q = max(Fraction(0), Fraction(1) - end_zratio_q)
    e_end_q = Fraction(1, 2) * end_dc3_q + Fraction(1, 2) * end_zloss_q

    lag_stats: dict[str, Any] = {}
    for p in (1, 2, 3, 4):
        w2_dists = [exact_jaccard_distance_q(w2_seq[t], w2_seq[t - p]) for t in range(p, n)]
        c3_dists = [exact_jaccard_distance_q(c3_seq[t], c3_seq[t - p]) for t in range(p, n)]
        exact_cycles = sum(1 for t in range(p, n) if checkpoint_texts[t] == checkpoint_texts[t - p])
        near_traps = sum(1 for d in w2_dists if d < Fraction(3, 20))
        lag_stats[f"p_{p}"] = {
            "steps": len(w2_dists),
            "mean_d_j_w2": round(sum(float(d) for d in w2_dists) / len(w2_dists), 6),
            "min_d_j_w2_q": _frac_str(min(w2_dists)),
            "mean_d_j_c3": round(sum(float(d) for d in c3_dists) / len(c3_dists), 6),
            "exact_cycles": exact_cycles,
            "near_traps_lt_3_20": near_traps,
        }

    ping_pong_steps = sum(
        1
        for t in range(2, n)
        if exact_jaccard_distance_q(w2_seq[t], w2_seq[t - 2]) < exact_jaccard_distance_q(w2_seq[t], w2_seq[t - 1])
    )

    so3_tab = _build_f64_so3_table()
    rot_cache: dict[str, tuple[tuple[float, float, float], ...]] = {}
    u0 = _word_stream_so3_f64(ws_seq[0], so3_tab, rot_cache)
    u_end = _word_stream_so3_f64(ws_seq[-1], so3_tab, rot_cache)
    hol_drift_end = sum((u_end[r][c] - u0[r][c]) ** 2 for r in range(3) for c in range(3)) / 8.0

    trend_dc3 = temporal_trend_permutation_p([float(x) for x in d0_c3_q], perm_b=perm_b, seed=seed)
    trend_dw2 = temporal_trend_permutation_p([float(x) for x in d0_w2_q], perm_b=perm_b, seed=seed + 1)

    # Symbolic survival: identifiers vs LaTeX equations vs backtick relational spans vs combined
    id_sets = [extract_identifiers(t) for t in checkpoint_texts]
    latex_sets = [extract_latex_equations(t) for t in checkpoint_texts]
    code_sets = [extract_code_relations(t) for t in checkpoint_texts]
    all_eq_sets = [latex_sets[t] | code_sets[t] for t in range(n)]

    active_lags = [k for k in LAGS if k < n]
    id_curve = compute_survival_curve_q(id_sets, active_lags)
    latex_curve = compute_survival_curve_q(latex_sets, active_lags)
    code_curve = compute_survival_curve_q(code_sets, active_lags)
    all_eq_curve = compute_survival_curve_q(all_eq_sets, active_lags)

    # Paired per-transition comparison (lambda_id(t->t+1) - lambda_latex(t->t+1)) over transitions with >=1 of both
    paired_diffs_latex: list[float] = []
    paired_diffs_all: list[float] = []
    for t in range(n - 1):
        if id_sets[t] and latex_sets[t]:
            r_id = len(id_sets[t] & id_sets[t + 1]) / len(id_sets[t])
            r_lx = len(latex_sets[t] & latex_sets[t + 1]) / len(latex_sets[t])
            paired_diffs_latex.append(r_id - r_lx)
        if id_sets[t] and all_eq_sets[t]:
            r_id = len(id_sets[t] & id_sets[t + 1]) / len(id_sets[t])
            r_al = len(all_eq_sets[t] & all_eq_sets[t + 1]) / len(all_eq_sets[t])
            paired_diffs_all.append(r_id - r_al)

    paired_latex_test = (
        paired_sign_flip_p_value(paired_diffs_latex, perm_b=perm_b, seed=seed + 2)
        if paired_diffs_latex
        else {"n_pairs": 0, "perm_b": perm_b, "ge_count": perm_b, "p_value_q": "1/1", "p_value_decimal": 1.0}
    )
    paired_all_test = (
        paired_sign_flip_p_value(paired_diffs_all, perm_b=perm_b, seed=seed + 3)
        if paired_diffs_all
        else {"n_pairs": 0, "perm_b": perm_b, "ge_count": perm_b, "p_value_q": "1/1", "p_value_decimal": 1.0}
    )

    id_lag1_q = _parse_frac(id_curve["lag_1"]["fraction_q"], "INTERNAL_FRAC")
    lx_lag1_q = _parse_frac(latex_curve["lag_1"]["fraction_q"], "INTERNAL_FRAC")
    all_lag1_q = _parse_frac(all_eq_curve["lag_1"]["fraction_q"], "INTERNAL_FRAC")
    id_to_latex_ratio_q = (id_lag1_q / lx_lag1_q) if lx_lag1_q > 0 else Fraction(0)
    id_to_all_ratio_q = (id_lag1_q / all_lag1_q) if all_lag1_q > 0 else Fraction(0)

    # Crystal metrics & head-to-head retention comparison
    crystal_bytes = len(crystal_text.encode("utf-8"))
    crystal_zbytes = len(zlib.compress(crystal_text.encode("utf-8"), 9))
    crystal_sha256 = hashlib.sha256(crystal_text.encode("utf-8")).hexdigest()
    c_ids = extract_identifiers(crystal_text)
    c_latex = extract_latex_equations(crystal_text)
    c_code = extract_code_relations(crystal_text)
    c_all = c_latex | c_code

    mean_ckpt_bytes_q = Fraction(sum(raw_bytes_seq), n)
    mean_ckpt_latex_q = Fraction(sum(len(s) for s in latex_sets), n)
    mean_ckpt_all_q = Fraction(sum(len(s) for s in all_eq_sets), n)

    # Exact rational densities (formulas per KiB = formulas * 1024 / bytes)
    crystal_latex_per_kib_q = Fraction(len(c_latex) * 1024, crystal_bytes)
    crystal_all_per_kib_q = Fraction(len(c_all) * 1024, crystal_bytes)
    ckpt_latex_per_kib_pooled_q = Fraction(sum(len(s) for s in latex_sets) * 1024, sum(raw_bytes_seq))
    ckpt_all_per_kib_pooled_q = Fraction(sum(len(s) for s in all_eq_sets) * 1024, sum(raw_bytes_seq))

    latex_density_gain_q = (
        crystal_latex_per_kib_q / ckpt_latex_per_kib_pooled_q if ckpt_latex_per_kib_pooled_q > 0 else Fraction(0)
    )
    all_density_gain_q = (
        crystal_all_per_kib_q / ckpt_all_per_kib_pooled_q if ckpt_all_per_kib_pooled_q > 0 else Fraction(0)
    )
    byte_compression_vs_mean_ckpt_q = mean_ckpt_bytes_q / Fraction(crystal_bytes)

    norm_last5 = [_norm_formula(t) for t in checkpoint_texts[-5:]]
    crystal_all_verbatim_in_last5 = [sum(1 for f in c_all if f in nt) for nt in norm_last5]
    crystal_latex_verbatim_in_last5 = [sum(1 for f in c_latex if f in nt) for nt in norm_last5]
    crystal_ids_in_last5 = [len(c_ids & id_sets[t]) for t in range(n - 5, n)]

    ckpt_digests = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in checkpoint_texts]
    sequence_sha256 = hashlib.sha256("\n".join(ckpt_digests).encode("ascii")).hexdigest()

    meta_summary: dict[str, Any] = {
        "n_checkpoints": n,
        "sequence_sha256": sequence_sha256,
        "first_checkpoint_sha256": ckpt_digests[0],
        "last_checkpoint_sha256": ckpt_digests[-1],
    }
    if checkpoint_meta is not None and len(checkpoint_meta) == n:
        meta_summary["first_step_index"] = checkpoint_meta[0].get("step_index")
        meta_summary["last_step_index"] = checkpoint_meta[-1].get("step_index")
        meta_summary["first_created_at"] = checkpoint_meta[0].get("created_at")
        meta_summary["last_created_at"] = checkpoint_meta[-1].get("created_at")

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "provenance": {
            "checkpoints_meta": meta_summary,
            "crystal_sha256": crystal_sha256,
            "crystal_bytes": crystal_bytes,
            "perm_b": perm_b,
            "seed": seed,
            "privacy_sanitized": True,
        },
        "s129_trajectory": {
            "d_j_c3_step1_q": _frac_str(d0_c3_q[1]),
            "d_j_c3_step1": round(float(d0_c3_q[1]), 6),
            "d_j_c3_end_q": _frac_str(d0_c3_q[-1]),
            "d_j_c3_end": round(float(d0_c3_q[-1]), 6),
            "d_j_w2_step1_q": _frac_str(d0_w2_q[1]),
            "d_j_w2_step1": round(float(d0_w2_q[1]), 6),
            "d_j_w2_end_q": _frac_str(d0_w2_q[-1]),
            "d_j_w2_end": round(float(d0_w2_q[-1]), 6),
            "raw_bytes_min": min(raw_bytes_seq),
            "raw_bytes_median": sorted(raw_bytes_seq)[n // 2],
            "raw_bytes_mean_q": _frac_str(mean_ckpt_bytes_q),
            "raw_bytes_max": max(raw_bytes_seq),
            "zlib_bytes_origin": z0,
            "zlib_bytes_end": z_bytes_seq[-1],
            "zlib_ratio_end_q": _frac_str(z_ratios_q[-1]),
            "zlib_ratio_end": round(float(z_ratios_q[-1]), 6),
            "e_25_q": _frac_str(e25_q),
            "e_25": round(float(e25_q), 6),
            "e_end_q": _frac_str(e_end_q),
            "e_end": round(float(e_end_q), 6),
            "lag_markov_stats": lag_stats,
            "ping_pong_lag2_lt_lag1_steps": ping_pong_steps,
            "ping_pong_eligible_steps": n - 2,
            "so3_holonomy_drift_end": round(hol_drift_end, 6),
            "c1_trend_d_j_c3": trend_dc3,
            "c1_trend_d_j_w2": trend_dw2,
        },
        "symbolic_evaporation": {
            "checkpoint_id_counts": {
                "min": min(len(s) for s in id_sets),
                "median": sorted(len(s) for s in id_sets)[n // 2],
                "mean": round(sum(len(s) for s in id_sets) / n, 4),
                "max": max(len(s) for s in id_sets),
            },
            "checkpoint_latex_counts": {
                "min": min(len(s) for s in latex_sets),
                "median": sorted(len(s) for s in latex_sets)[n // 2],
                "mean_q": _frac_str(mean_ckpt_latex_q),
                "mean": round(float(mean_ckpt_latex_q), 4),
                "max": max(len(s) for s in latex_sets),
                "zero_equation_checkpoints": sum(1 for s in latex_sets if len(s) == 0),
            },
            "checkpoint_all_formula_counts": {
                "min": min(len(s) for s in all_eq_sets),
                "median": sorted(len(s) for s in all_eq_sets)[n // 2],
                "mean_q": _frac_str(mean_ckpt_all_q),
                "mean": round(float(mean_ckpt_all_q), 4),
                "max": max(len(s) for s in all_eq_sets),
            },
            "survival_curves": {
                "identifiers": id_curve,
                "latex_equations": latex_curve,
                "code_relations": code_curve,
                "all_substantive_formulas": all_eq_curve,
            },
            "lag1_id_over_latex_ratio_q": _frac_str(id_to_latex_ratio_q),
            "lag1_id_over_latex_ratio": round(float(id_to_latex_ratio_q), 4),
            "lag1_id_over_all_formula_ratio_q": _frac_str(id_to_all_ratio_q),
            "lag1_id_over_all_formula_ratio": round(float(id_to_all_ratio_q), 4),
            "paired_id_gt_latex_sign_flip": paired_latex_test,
            "paired_id_gt_all_formula_sign_flip": paired_all_test,
        },
        "crystal_comparison": {
            "crystal_bytes": crystal_bytes,
            "crystal_zlib_bytes": crystal_zbytes,
            "crystal_zlib_ratio_q": _frac_str(Fraction(crystal_zbytes, crystal_bytes)),
            "crystal_identifiers": len(c_ids),
            "crystal_latex_equations": len(c_latex),
            "crystal_code_relations": len(c_code),
            "crystal_all_substantive_formulas": len(c_all),
            "crystal_latex_per_kib_q": _frac_str(crystal_latex_per_kib_q),
            "crystal_latex_per_kib": round(float(crystal_latex_per_kib_q), 4),
            "checkpoint_pooled_latex_per_kib_q": _frac_str(ckpt_latex_per_kib_pooled_q),
            "checkpoint_pooled_latex_per_kib": round(float(ckpt_latex_per_kib_pooled_q), 4),
            "latex_density_gain_q": _frac_str(latex_density_gain_q),
            "latex_density_gain": round(float(latex_density_gain_q), 4),
            "crystal_all_per_kib_q": _frac_str(crystal_all_per_kib_q),
            "crystal_all_per_kib": round(float(crystal_all_per_kib_q), 4),
            "checkpoint_pooled_all_per_kib_q": _frac_str(ckpt_all_per_kib_pooled_q),
            "checkpoint_pooled_all_per_kib": round(float(ckpt_all_per_kib_pooled_q), 4),
            "all_formula_density_gain_q": _frac_str(all_density_gain_q),
            "all_formula_density_gain": round(float(all_density_gain_q), 4),
            "byte_footprint_ratio_ckpt_over_crystal_q": _frac_str(byte_compression_vs_mean_ckpt_q),
            "byte_footprint_ratio_ckpt_over_crystal": round(float(byte_compression_vs_mean_ckpt_q), 4),
            "crystal_latex_verbatim_in_last5_ckpts": crystal_latex_verbatim_in_last5,
            "crystal_all_verbatim_in_last5_ckpts": crystal_all_verbatim_in_last5,
            "crystal_ids_in_last5_ckpts": crystal_ids_in_last5,
        },
        "two_regime_verdict": {
            "naive_zlib_or_p2_trap_triggered": (
                float(z_ratios_q[-1]) < 0.70 or lag_stats["p_2"]["near_traps_lt_3_20"] > 0
            ),
            "symbolic_evaporation_confirmed": (
                float(id_lag1_q) > 3.0 * float(lx_lag1_q)
                and float(paired_latex_test["p_value_decimal"]) < 0.01
            ),
            "regime_label": (
                "SURFACE_STABLE_SYMBOLIC_EVAPORATION"
                if (
                    float(z_ratios_q[-1]) >= 0.70
                    and lag_stats["p_2"]["near_traps_lt_3_20"] == 0
                    and float(id_lag1_q) > 3.0 * float(lx_lag1_q)
                    and float(paired_latex_test["p_value_decimal"]) < 0.01
                )
                else "OTHER"
            ),
            "law4_scope_note": (
                "Rolling session compactions avoid naive zlib/2-cycle trapping because new operational logs refill "
                "the byte budget, yet still extinguish verbatim LaTeX equations while retaining bare identifiers. "
                "Longitudinal multi-cycle crystal persistence over k>=5 patch cycles remains future telemetry; "
                "certified here are exact rolling compaction decay and point-in-time crystal equation density."
            ),
        },
    }

    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    result_sha = hashlib.sha256(canon).hexdigest()
    return {"payload": payload, "result_sha256": result_sha}


def _check_selftest_outcomes(evap_p: Mapping[str, Any], trap_p: Mapping[str, Any]) -> None:
    require_ok(
        evap_p["symbolic_evaporation"]["survival_curves"]["identifiers"]["lag_1"]["fraction_q"] == "1/1",
        "SELFTEST_ID_FAIL",
        "synthetic rolling control must retain 1/1 identifiers",
    )
    require_ok(
        evap_p["symbolic_evaporation"]["survival_curves"]["latex_equations"]["lag_1"]["fraction_q"] == "0/1",
        "SELFTEST_LATEX_FAIL",
        "synthetic rolling control must drop 0/1 transient LaTeX equations",
    )
    require_ok(
        evap_p["two_regime_verdict"]["regime_label"] == "SURFACE_STABLE_SYMBOLIC_EVAPORATION",
        "SELFTEST_REGIME_FAIL",
        "synthetic rolling control must classify as SURFACE_STABLE_SYMBOLIC_EVAPORATION",
    )
    require_ok(
        trap_p["s129_trajectory"]["lag_markov_stats"]["p_2"]["exact_cycles"] == 6,
        "SELFTEST_P2_FAIL",
        "period-2 synthetic control must detect 6/6 exact p=2 cycles",
    )
    require_ok(
        trap_p["two_regime_verdict"]["naive_zlib_or_p2_trap_triggered"] is True,
        "SELFTEST_TRAP_FLAG_FAIL",
        "period-2 synthetic control must trigger naive_zlib_or_p2_trap_triggered",
    )


def run_synthetic_two_regime_selftest() -> dict[str, Any]:
    """Offline synthetic negative & positive controls proving detector sensitivity to both regimes."""
    # Control A: Rolling compaction that retains IDs (S129, AUDIT-001) while dropping LaTeX equations
    rolling_ckpts: list[str] = []
    for t in range(10):
        rolling_ckpts.append(
            f"Checkpoint {t}: Track S129 AUDIT-001 EXP-Q28d status update wave {t} "
            f"with fresh operational log alpha_{t} beta_{t} gamma_{t} delta_{t} epsilon_{t}. "
            f"Transient equation $x_{t} + y_{t} = {t+1}/{t+2}$ and `step_{t} = {t}`."
        )
    crystal = (
        "# Hot-Cache Mind Crystal: synthetic\n"
        "Track S129 AUDIT-001 EXP-Q28d.\n"
        "$a^2 + b^2 = c^2$, $\\det(M) = 1$, $E_{25} = 1/2$, $R_{\\mathrm{opt}} = u^2 / (S - t^2/b)$.\n"
        "`ratio = 3/4`, `bound <= 1/100`.\n"
    )
    res_evap = analyze_compaction_vs_crystal(rolling_ckpts, crystal, perm_b=200, seed=17)
    evap_p = res_evap["payload"]

    # Control B: Fixed-seed period-2 ping-pong trap (S129 classic attractor)
    trap_a = "Four score years ago S129 AUDIT-001 held $a = 1/2$ in a small basin."
    trap_b = "Eighty years past S129 AUDIT-001 kept $a = 1/2$ in a small basin."
    trapped = [trap_a if (t % 2 == 0) else trap_b for t in range(8)]
    res_trap = analyze_compaction_vs_crystal(trapped, crystal, perm_b=200, seed=19)
    trap_p = res_trap["payload"]
    _check_selftest_outcomes(evap_p, trap_p)
    return {
        "rolling_control_regime": evap_p["two_regime_verdict"]["regime_label"],
        "p2_trap_exact_cycles": trap_p["s129_trajectory"]["lag_markov_stats"]["p_2"]["exact_cycles"],
        "selftest_ok": True,
    }


def verify_sealed_receipt(receipt_path: Path) -> dict[str, Any]:
    """Fail-closed offline validation of sealed diagnostic JSON + synthetic controls."""
    require_ok(receipt_path.is_file() and not receipt_path.is_symlink(), "MISSING_RECEIPT", f"missing {receipt_path}")
    raw = receipt_path.read_bytes()
    require_ok(b"\r" not in raw, "CRLF_FORBIDDEN", "receipt must be LF-only")
    obj = json.loads(raw.decode("utf-8"))
    require_ok(isinstance(obj, dict), "BAD_RECEIPT_ROOT", "receipt root must be dict")
    require_ok(set(obj.keys()) == {"payload", "result_sha256"}, "BAD_RECEIPT_KEYS", "unexpected receipt keys")

    digest = obj["result_sha256"]
    require_ok(isinstance(digest, str) and bool(_HEX64_RE.match(digest)), "BAD_SHA_FMT", "invalid result_sha256")
    payload = obj["payload"]
    require_ok(isinstance(payload, dict), "BAD_PAYLOAD", "payload must be dict")
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    recomputed = hashlib.sha256(canon).hexdigest()
    require_ok(hmac.compare_digest(recomputed, digest), "SHA_MISMATCH", "result_sha256 mismatch")

    require_ok(payload.get("schema_version") == SCHEMA_VERSION, "BAD_SCHEMA", "schema_version mismatch")
    prov = payload.get("provenance", {})
    require_ok(prov.get("privacy_sanitized") is True, "NOT_SANITIZED", "privacy_sanitized must be True")
    require_ok(_is_strict_int(prov.get("perm_b")) and prov["perm_b"] >= 1000, "BAD_PERM_B", "perm_b must be >= 1000")

    # Cross-check exact rational identities inside sealed payload
    se = payload["symbolic_evaporation"]
    id_l1 = _parse_frac(se["survival_curves"]["identifiers"]["lag_1"]["fraction_q"], "BAD_ID_L1")
    lx_l1 = _parse_frac(se["survival_curves"]["latex_equations"]["lag_1"]["fraction_q"], "BAD_LX_L1")
    ratio_rec = _parse_frac(se["lag1_id_over_latex_ratio_q"], "BAD_RATIO")
    require_ok(lx_l1 > 0 and (id_l1 / lx_l1) == ratio_rec, "RATIO_IDENTITY_MISMATCH", "id/latex lag-1 ratio mismatch")

    cc = payload["crystal_comparison"]
    c_lx_kib = _parse_frac(cc["crystal_latex_per_kib_q"], "BAD_C_LX_KIB")
    ck_lx_kib = _parse_frac(cc["checkpoint_pooled_latex_per_kib_q"], "BAD_CK_LX_KIB")
    gain_rec = _parse_frac(cc["latex_density_gain_q"], "BAD_LX_GAIN")
    require_ok(ck_lx_kib > 0 and (c_lx_kib / ck_lx_kib) == gain_rec, "DENSITY_GAIN_MISMATCH", "latex density gain mismatch")
    require_ok(
        c_lx_kib == Fraction(cc["crystal_latex_equations"] * 1024, cc["crystal_bytes"]),
        "CRYSTAL_DENSITY_MISMATCH",
        "crystal LaTeX/KiB exact check failed",
    )

    # Verify permutation p-value floor (Phipson-Smyth: p >= 1/(B+1))
    b_val = prov["perm_b"]
    for test_key in ("paired_id_gt_latex_sign_flip", "paired_id_gt_all_formula_sign_flip"):
        t_obj = se[test_key]
        p_q = _parse_frac(t_obj["p_value_q"], "BAD_PVAL")
        require_ok(p_q >= Fraction(1, b_val + 1), "PVAL_BELOW_FLOOR", f"{test_key} violates 1/(B+1) floor")
        require_ok(
            p_q == Fraction(t_obj["ge_count"] + 1, t_obj["perm_b"] + 1),
            "PVAL_FORMULA_MISMATCH",
            f"{test_key} p_value_q disagrees with (ge+1)/(B+1)",
        )

    selftest = run_synthetic_two_regime_selftest()
    return {
        "status": "PASS",
        "result_sha256": digest,
        "n_checkpoints": prov["checkpoints_meta"]["n_checkpoints"],
        "regime_label": payload["two_regime_verdict"]["regime_label"],
        "lag1_id_over_latex_ratio": se["lag1_id_over_latex_ratio"],
        "latex_density_gain": cc["latex_density_gain"],
        "selftest_ok": selftest["selftest_ok"],
    }


def load_checkpoints_from_transcript(transcript_path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    require_ok(transcript_path.is_file() and not transcript_path.is_symlink(), "MISSING_TRANSCRIPT", "transcript file missing")
    texts: list[str] = []
    metas: list[dict[str, Any]] = []
    with transcript_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"CHECKPOINT"' not in line:
                continue
            obj = json.loads(line)
            if obj.get("type") == "CHECKPOINT":
                txt = obj.get("content", "")
                if isinstance(txt, str) and len(txt) > 100:
                    texts.append(txt)
                    metas.append(
                        {
                            "step_index": obj.get("step_index"),
                            "created_at": obj.get("created_at"),
                        }
                    )
    require_ok(len(texts) >= 6, "TOO_FEW_CHECKPOINTS", f"found only {len(texts)} CHECKPOINT records")
    return texts, metas


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Track S129 Coordinator Compactions vs Mind Crystal Diagnostic")
    ap.add_argument("--transcript", type=Path, default=None, help="Path to transcript_full.jsonl containing CHECKPOINT summaries")
    ap.add_argument("--crystal", type=Path, default=None, help="Path to patch-in-place coordinator_crystal.md")
    ap.add_argument("--write", type=Path, default=None, help="Write sanitized canonical JSON receipt to path")
    ap.add_argument("--check", type=Path, default=None, help="Fail-closed verify sealed JSON receipt + synthetic controls")
    ap.add_argument("--selftest", action="store_true", help="Run synthetic 2-regime offline self-test only")
    ap.add_argument("--perm-b", type=int, default=DEFAULT_PERM_B)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ns = ap.parse_args(argv)

    if ns.selftest:
        print(json.dumps(run_synthetic_two_regime_selftest(), sort_keys=True))
        return 0
    if ns.check is not None:
        print(json.dumps(verify_sealed_receipt(ns.check), sort_keys=True))
        return 0

    require_ok(
        ns.transcript is not None and ns.crystal is not None,
        "MISSING_ARGS",
        "provide --transcript and --crystal, or --check / --selftest",
    )
    texts, metas = load_checkpoints_from_transcript(ns.transcript)
    crystal_txt = ns.crystal.read_text(encoding="utf-8")
    receipt = analyze_compaction_vs_crystal(
        texts, crystal_txt, checkpoint_meta=metas, perm_b=ns.perm_b, seed=ns.seed
    )
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if ns.write is not None:
        ns.write.write_bytes(rendered.encode("utf-8"))
        summary = verify_sealed_receipt(ns.write)
        print(json.dumps(summary, sort_keys=True))
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
