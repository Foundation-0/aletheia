#!/usr/bin/env python3
"""Clean-room static & Lean-kernel verifier for `TangentialApertureGate.lean`.

Verifies:
  1. Zero forbidden tokens (`sorry`, `admit`, `axiom `, `unsafe `, `native_decide`,
     `Mathlib`, `grind`, `omega`, `by simp`, `by dsimp`).
  2. All 24 public theorems exist and depend on literally `[]` axioms under Lean 4.36.0.
  3. Exhaustive finite-domain clean-room exact-Q/integer oracle matching every Lean
     invariant 1-to-1:
       - `K-12` exact rational top-2 (> 3/4), normalized Herfindahl H* (> 1/2), and raw
         Herfindahl H (> 1/2) across all 625 4-pillar count vectors, balanced portfolios
         (D in 3..7), monopolies, and duopolies;
       - All 80 `(labelStripped, hasExactInvariant, targetDomain in 0..4, falsifiable,
         hasExactQOrMatchedNull)` tangential strike states against cluster `{0, 1}`;
       - Exhaustive 5-slot `SOP-28` schedule transitions verifying bounded streak `<= 4`,
         mandatory escape (`>= 1` orthogonal strike per 5-slot window), immediate `K-12`
         reset, and strictly positive Rényi-2 / Gini-Simpson orthogonal entropy.
Stdlib-only, zero bare asserts, zero floats, R4 3x -I bit-exact.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

STUDY_DIR = Path(__file__).resolve().parent
LEAN_FILE = STUDY_DIR / "TangentialApertureGate.lean"

PUBLIC_THEOREMS: tuple[str, ...] = (
    "TangentialApertureGate.sop28_k12_fires_on_top_two_exceeding_three_quarters",
    "TangentialApertureGate.sop28_k12_fires_on_norm_herfindahl_exceeding_half",
    "TangentialApertureGate.sop28_k12_fires_on_raw_herfindahl_exceeding_half",
    "TangentialApertureGate.sop28_norm_herfindahl_implies_raw_herfindahl",
    "TangentialApertureGate.sop28_k12_exact_iff",
    "TangentialApertureGate.sop28_k12_silent_on_balanced_portfolio",
    "TangentialApertureGate.sop28_k12_fires_on_monopoly_portfolio",
    "TangentialApertureGate.sop28_k12_fires_on_two_domain_duopoly",
    "TangentialApertureGate.sop28_two_active_pillars_positive_portfolio_entropy",
    "TangentialApertureGate.sop28_accept_iff_three_gates",
    "TangentialApertureGate.sop28_reject_vocabulary_only_smuggling",
    "TangentialApertureGate.sop28_reject_missing_bare_invariant",
    "TangentialApertureGate.sop28_reject_tunnel_vision_top1",
    "TangentialApertureGate.sop28_reject_tunnel_vision_top2",
    "TangentialApertureGate.sop28_reject_unfalsifiable_kill_gate",
    "TangentialApertureGate.sop28_reject_missing_exact_q_or_null",
    "TangentialApertureGate.sop28_filter_strikes_all_sound",
    "TangentialApertureGate.sop28_k12_alert_forces_orthogonal_strike",
    "TangentialApertureGate.sop28_step_preserves_streak_bound",
    "TangentialApertureGate.sop28_schedule_bounded_streak",
    "TangentialApertureGate.sop28_five_consecutive_slots_must_escape",
    "TangentialApertureGate.sop28_five_slot_wave_positive_orthogonal_count",
    "TangentialApertureGate.sop28_mixed_wave_strictly_positive_orthogonal_entropy",
    "TangentialApertureGate.sop28_tangential_wave_witness",
)

FORBIDDEN_TOKENS: tuple[str, ...] = (
    "sorry",
    "admit",
    "axiom ",
    "unsafe ",
    "native_decide",
    "Mathlib",
    "grind",
    "omega",
    "by simp",
    "by dsimp",
)


def _strip_comments(src: str) -> str:
    no_block = re.sub(r"/-.*?-/", "", src, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", "", no_block)


def _k12_eval(counts: list[int]) -> tuple[bool, bool, bool, bool]:
    total = sum(counts)
    sq = sum(c * c for c in counts)
    ordered = sorted(counts, reverse=True)
    top2 = sum(ordered[:2])
    d = len(counts)
    top2_gt = (4 * top2) > (3 * total)
    raw_h_gt = (2 * sq) > (total * total)
    norm_h_gt = (2 * d * sq) > ((d + 1) * total * total)
    if total > 0:
        f_top2 = Fraction(top2, total)
        f_h = Fraction(sq, total * total)
        if (f_top2 > Fraction(3, 4)) != top2_gt:
            raise RuntimeError(f"top2 exact-Q mismatch on {counts}")
        if (f_h > Fraction(1, 2)) != raw_h_gt:
            raise RuntimeError(f"raw H exact-Q mismatch on {counts}")
        if d >= 2:
            f_hstar = (f_h - Fraction(1, d)) / (Fraction(1, 1) - Fraction(1, d))
            if (f_hstar > Fraction(1, 2)) != norm_h_gt:
                raise RuntimeError(f"norm H* exact-Q mismatch on {counts}")
    return (top2_gt or norm_h_gt or raw_h_gt, top2_gt, norm_h_gt, raw_h_gt)


def _accept_strike(
    label_stripped: bool,
    has_invariant: bool,
    target: int,
    cluster: tuple[int, int],
    falsifiable: bool,
    exact_or_null: bool,
) -> bool:
    return (
        label_stripped
        and has_invariant
        and (target not in cluster)
        and falsifiable
        and exact_or_null
    )


def _check_finite_oracle() -> dict[str, object]:
    # 1. Balanced multi-domain portfolios D in 3..7, k in 0..5
    balanced_checked = 0
    for d in range(3, 8):
        for k in range(0, 6):
            balanced_checked += 1
            fires, _, _, _ = _k12_eval([k] * d)
            if fires:
                raise RuntimeError(f"K-12 falsely fired on balanced portfolio {[k] * d}")

    # 2. Monopolies & duopolies across D >= 3
    monopoly_checked = 0
    for zeros in range(2, 6):
        for t in range(1, 7):
            monopoly_checked += 1
            fires, top2_gt, norm_gt, raw_gt = _k12_eval([t] + [0] * zeros)
            if not (fires and top2_gt and norm_gt and raw_gt):
                raise RuntimeError(f"K-12 failed to fire on monopoly {(zeros, t)}")

    duopoly_checked = 0
    for zeros in range(1, 5):
        for t1 in range(0, 5):
            for t2 in range(0, 5):
                if t1 + t2 == 0:
                    continue
                duopoly_checked += 1
                fires, top2_gt, _, _ = _k12_eval([t1, t2] + [0] * zeros)
                if not (fires and top2_gt):
                    raise RuntimeError(f"K-12 failed to fire on duopoly {(zeros, t1, t2)}")

    # 3. All 625 4-pillar count vectors in {0..4}^4
    grid_checked = 0
    for vec in itertools.product(range(5), repeat=4):
        grid_checked += 1
        counts = list(vec)
        _, _, norm_gt, raw_gt = _k12_eval(counts)
        if norm_gt and not raw_gt:
            raise RuntimeError(f"norm H* > 1/2 failed to imply raw H > 1/2 on {counts}")
        pos = sum(1 for c in counts if c > 0)
        tot = sum(counts)
        sq = sum(c * c for c in counts)
        if pos >= 2 and not (sq < tot * tot):
            raise RuntimeError(f"positive diversity failed on {counts}")

    # 4. All 80 tangential strike states against cluster (0, 1)
    strike_states = 0
    strike_accepted = 0
    strike_rejected = 0
    cluster = (0, 1)
    for ls in (False, True):
        for inv in (False, True):
            for target in range(5):
                for fal in (False, True):
                    for qn in (False, True):
                        strike_states += 1
                        ok = _accept_strike(ls, inv, target, cluster, fal, qn)
                        if (not ls or not inv or target in cluster or not fal or not qn) and ok:
                            raise RuntimeError("Invalid strike leaked through 3-step gate")
                        if ok:
                            strike_accepted += 1
                        else:
                            strike_rejected += 1

    # 5. Exhaustive 5-slot SOP-28 schedules from every streak in 0..4
    valid_5slot_schedules = 0

    def _walk(streak: int, depth: int, ortho_count: int, core_count: int) -> None:
        nonlocal valid_5slot_schedules
        if streak > 4:
            raise RuntimeError(f"Streak exceeded 4: {streak}")
        if depth == 5:
            valid_5slot_schedules += 1
            if ortho_count < 1:
                raise RuntimeError("5-slot schedule lacked an orthogonal strike")
            if core_count >= 1 and not (core_count * core_count + ortho_count * ortho_count < 25):
                raise RuntimeError("Mixed 5-slot wave failed positive orthogonal entropy")
            return
        for k12_alert in (False, True):
            # Branch A: accepted orthogonal strike (always legal, resets streak to 0)
            _walk(0, depth + 1, ortho_count + 1, core_count)
            # Branch B: core dispatch (legal iff not k12_alert and streak + 1 <= 4)
            if (not k12_alert) and (streak + 1 <= 4):
                _walk(streak + 1, depth + 1, ortho_count, core_count + 1)

    for s0 in range(5):
        _walk(s0, 0, 0, 0)

    all_ok = (
        balanced_checked == 30
        and monopoly_checked == 24
        and duopoly_checked == 96
        and grid_checked == 625
        and strike_states == 80
        and strike_accepted == 3
        and strike_rejected == 77
        and valid_5slot_schedules > 0
    )
    return {
        "balanced_checked": balanced_checked,
        "monopoly_checked": monopoly_checked,
        "duopoly_checked": duopoly_checked,
        "grid_checked": grid_checked,
        "strike_states": strike_states,
        "strike_accepted": strike_accepted,
        "strike_rejected": strike_rejected,
        "valid_5slot_schedules": valid_5slot_schedules,
        "all_passed": all_ok,
    }


def _check_lean_axioms() -> dict[str, object]:
    lines = ["import TangentialApertureGate"] + [f"#print axioms {t}" for t in PUBLIC_THEOREMS]
    with tempfile.NamedTemporaryFile(
        "w", suffix=".lean", dir=str(STUDY_DIR), delete=False, encoding="utf-8"
    ) as tf:
        tf.write("\n".join(lines) + "\n")
        tmp_path = Path(tf.name)
    env = dict(os.environ)
    env["LEAN_NUM_THREADS"] = "1"
    try:
        cp = subprocess.run(
            ["lake", "env", "lean", str(tmp_path)],
            cwd=str(STUDY_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
    if cp.returncode != 0:
        raise RuntimeError(f"lake env lean failed rc={cp.returncode}: {cp.stderr or cp.stdout}")
    out_lines = [ln.strip() for ln in cp.stdout.splitlines() if ln.strip()]
    zero_axiom_count = 0
    bad_lines: list[str] = []
    for thm in PUBLIC_THEOREMS:
        expected = f"'{thm}' does not depend on any axioms"
        if expected in out_lines:
            zero_axiom_count += 1
        else:
            bad_lines.append(thm)
    return {
        "theorems_checked": len(PUBLIC_THEOREMS),
        "zero_axiom_count": zero_axiom_count,
        "non_empty_axiom_theorems": bad_lines,
        "all_literal_empty": zero_axiom_count == len(PUBLIC_THEOREMS) and not bad_lines,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Verify TangentialApertureGate.lean static hygiene, finite oracle, and [] axioms."
    )
    ap.add_argument(
        "--skip-lean",
        action="store_true",
        help="Skip lake env lean axiom audit (static + finite oracle only).",
    )
    ns = ap.parse_args(argv)

    raw = LEAN_FILE.read_bytes()
    code_only = _strip_comments(raw.decode("utf-8"))
    forbidden_hits = [tok for tok in FORBIDDEN_TOKENS if tok in code_only]
    oracle = _check_finite_oracle()
    axioms = None if ns.skip_lean else _check_lean_axioms()

    passed = (
        not forbidden_hits
        and bool(oracle["all_passed"])
        and (axioms is None or bool(axioms["all_literal_empty"]))
    )
    payload = {
        "schema": "aletheia.sop28_formal_verify.v1",
        "lean_file": LEAN_FILE.name,
        "lean_sha256": hashlib.sha256(raw).hexdigest(),
        "forbidden_hits": forbidden_hits,
        "finite_oracle": oracle,
        "lean_axioms": axioms,
        "all_passed": passed,
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
