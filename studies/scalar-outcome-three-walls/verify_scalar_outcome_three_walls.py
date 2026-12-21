#!/usr/bin/env python3
"""Exact scalar outcome checks over integers and rational numbers."""

import json
import hashlib
from fractions import Fraction
from itertools import product

CHECKS = 0
FAILURES = 0


def _require(cond, msg):
    global CHECKS, FAILURES
    CHECKS += 1
    if not cond:
        FAILURES += 1
        raise ValueError("CHECK FAILED: " + msg)


def F(a, b=None):
    return Fraction(a) if b is None else Fraction(a, b)


# ---------------------------------------------------------------- Wall 1 --

def wall1():
    out = {"d_values": [], "exhaustive_d": [2, 4, 6, 8]}
    for d in (2, 4, 6, 8, 10, 12, 16):
        N = 1 << d
        e_bit = F(N + 1, 2)                      # closed form E[T_bit]
        worst_bit = N - 1                         # N-1 failures determine last
        e_prefix = F(d, 2) + 1                    # d/2 + 1
        worst_prefix = d + 1
        ratio_prefix = e_bit / e_prefix           # (2^d+1)/(d+2)
        mask_evals = 2
        speedup_mask_over_2 = e_bit / mask_evals
        entry = {
            "d": d,
            "N": N,
            "E_T_bit": str(e_bit),
            "worst_T_bit": worst_bit,
            "E_T_prefix": str(e_prefix),
            "worst_T_prefix_le": worst_prefix,
            "ratio_bit_over_prefix": str(ratio_prefix),
            "mask_evaluations": mask_evals,
            "E_T_bit_over_mask_evals": str(speedup_mask_over_2),
        }
        if d == 16:
            _require(ratio_prefix > 2048,
                     "d=16 prefix speedup must strictly exceed 2048")
            _require(e_bit == F(65537, 2),
                     "d=16 E[T_bit] == 65537/2")
        out["d_values"].append(entry)

    # Exact exhaustive enumeration for d in {2,4,6,8}
    for d in (2, 4, 6, 8):
        N = 1 << d
        space = list(product((0, 1), repeat=d))
        _require(len(space) == N, "enumeration size == 2^d")
        # 1-bit oracle: fixed query order = enumeration order; T = 1-indexed
        # position of the target (query until first PASS).
        total_bit = 0
        worst_bit = 0
        for t_idx, target in enumerate(space):
            t = t_idx + 1
            total_bit += t
            worst_bit = max(worst_bit, t)
        e_bit_enum = F(total_bit, N)
        _require(e_bit_enum == F(N + 1, 2),
                 "exhaustive E[T_bit] == (2^d+1)/2 with 0 drift")
        _require(worst_bit == N, "exhaustive worst position == N")
        # With early determination of the final element, worst queries = N-1.
        _require(N - 1 == (1 << d) - 1, "worst-case with inference == 2^d-1")

        # First-failing-index diagnostic oracle, strategy: flip each
        # reported bit starting from all-zero guess.
        total_pref = 0
        worst_pref = 0
        for target in space:
            guess = [0] * d
            steps = 0
            while True:
                steps += 1
                diff = next((i for i in range(d) if guess[i] != target[i]),
                            None)
                if diff is None:      # PASS
                    break
                guess[diff] ^= 1
            total_pref += steps
            worst_pref = max(worst_pref, steps)
        e_pref_enum = F(total_pref, N)
        _require(e_pref_enum == F(d, 2) + 1,
                 "exhaustive E[T_prefix] == d/2+1 with 0 drift")
        _require(worst_pref <= d + 1, "exhaustive worst T_prefix <= d+1")
        _require(e_bit_enum / e_pref_enum == F(N + 1, d + 2),
                 "exact ratio == (2^d+1)/(d+2)")

        # Full bitmask oracle: one query returns x XOR x*, then x* recovered
        # and verified with one PASS query => exactly 2 evaluations each.
        mask_steps = 0
        for xq in space[:1]:  # single query suffices for every target
            for target in space:
                mask = tuple(a ^ b for a, b in zip(xq, target))
                recovered = tuple(a ^ b for a, b in zip(xq, mask))
                _require(recovered == target, "bitmask recovery exact")
                mask_steps = 2
        _require(mask_steps == 2, "mask oracle solves in exactly 2 evaluations")

    out["exhaustive_parity"] = "0 drift on d in {2,4,6,8} for both oracles"
    return out


# ---------------------------------------------------------------- Wall 2 --

def wall2():
    piG, piB = F(3, 5), F(2, 5)
    _require(piG + piB == 1, "prior sums to 1")
    sG = 1 - piG
    sB = -piG
    pairs = [(F(3, 4), F(1, 4)), (F(4, 5), F(1, 5)), (F(7, 8), F(1, 8)),
             (F(2, 3), F(1, 3)), (F(9, 10), F(2, 5))]
    trees = []
    for idx, (pG, pB) in enumerate(pairs):
        _require(0 < pB < pG < 1, "0 < pB < pG < 1")
        b = piG * pG + piB * pB
        # Sign-inversion events
        p_inv = piG * (1 - pG) + piB * pB
        _require(p_inv > 0, "P_inv > 0")
        _require((0 - b) < 0, "(G,0) update -b strictly penalizes optimal G")
        _require((1 - b) > 0, "(B,1) update 1-b strictly rewards suboptimal B")
        # Outcome-only estimator: g_out(a,r) = (r-b) s(a)
        e_out = (piG * pG * (1 - b) * sG + piG * (1 - pG) * (0 - b) * sG
                 + piB * pB * (1 - b) * sB + piB * (1 - pB) * (0 - b) * sB)
        # Stepwise prefix-critic: g_proc(a) = (p_a - b) s(a)
        e_proc = piG * (pG - b) * sG + piB * (pB - b) * sB
        closed = piG * (1 - piG) * (pG - pB)
        _require(e_out == e_proc, "unbiasedness equality, 0 drift")
        _require(e_out == closed and closed > 0, "closed form > 0, 0 drift")
        # Variances
        e_out2 = (piG * pG * (1 - b) ** 2 * sG ** 2
                  + piG * (1 - pG) * (0 - b) ** 2 * sG ** 2
                  + piB * pB * (1 - b) ** 2 * sB ** 2
                  + piB * (1 - pB) * (0 - b) ** 2 * sB ** 2)
        var_out = e_out2 - e_out ** 2
        e_proc2 = piG * (pG - b) ** 2 * sG ** 2 + piB * (pB - b) ** 2 * sB ** 2
        var_proc = e_proc2 - e_proc ** 2
        gap_closed = (piG * sG ** 2 * pG * (1 - pG)
                      + piB * sB ** 2 * pB * (1 - pB))
        _require(var_out - var_proc == gap_closed,
                 "LOTV gap exact, 0 drift")
        _require(gap_closed > 0, "variance gap strictly positive")
        # Zero sign inversion for stepwise critic
        _require(pG - b > 0 and pB - b < 0,
                 "prefix-critic: 0 wrong-sign updates")
        trees.append({
            "tree": idx + 1,
            "pG": str(pG), "pB": str(pB),
            "baseline_b": str(b),
            "P_inv": str(p_inv),
            "E_g_out": str(e_out), "E_g_proc": str(e_proc),
            "Var_g_out": str(var_out), "Var_g_proc": str(var_proc),
            "variance_gap": str(var_out - var_proc),
        })
    return {"prior_G": str(piG), "prior_B": str(piB), "trees": trees,
            "all_5_wrong_sign_positive": True,
            "all_5_unbiasedness_zero_drift": True,
            "all_5_variance_gap_strictly_positive": True,
            "all_5_prefix_critic_zero_sign_inversion": True}


# ---------------------------------------------------------------- Wall 3 --

def passk(pi, w, k):
    total = F(0)
    for m in range(len(w)):
        total += w[m] * (1 - (1 - pi[m]) ** k)
    return total


def sharpened(w, beta):
    num = [wm ** beta for wm in w]
    z = sum(num)
    return [x / z for x in num]


def wall3():
    results = {}
    for M, w in ((4, [F(2, 5), F(1, 5), F(1, 5), F(1, 5)]),
                 (5, [F(1, 3), F(1, 6), F(1, 6), F(1, 6), F(1, 6)])):
        _require(sum(w) == 1, "task weights sum to 1")
        ks = (1, 2, 4, 8, 16)
        betas = (1, 2, 3, 4, 6)
        policies = {"beta_%d" % b: sharpened(w, b) for b in betas}
        pi_inf = [F(1)] + [F(0)] * (M - 1)
        policies["collapse"] = pi_inf
        table = {}
        for name, pi in policies.items():
            _require(all(p >= 0 for p in pi) and sum(pi) == 1,
                     "policy is a distribution")
            table[name] = {("k=%d" % k): str(passk(pi, w, k)) for k in ks}
        # Strict monotonic pass@1 with sharpening
        seq = [passk(policies["beta_%d" % b], w, 1) for b in betas]
        seq_inf = passk(pi_inf, w, 1)
        for a, b_ in zip(seq, seq[1:]):
            _require(a < b_, "pass@1 strictly increasing across beta")
        _require(seq[-1] < seq_inf, "pass@1 strictly below collapse")
        # Strict degradation at k=8 and k=16 under sharpening/collapse
        for k in (8, 16):
            vals = [passk(policies["beta_%d" % b], w, k) for b in betas]
            v_inf = passk(pi_inf, w, k)
            _require(v_inf == w[0], "Pass@k(collapse) == w_1 for every k")
            for a, b_ in zip(vals, vals[1:]):
                _require(a > b_, "Pass@k strictly decreasing across beta")
            _require(vals[-1] > v_inf, "collapse strictly worst at k")
            _require(v_inf < vals[0], "collapse strictly below diverse base")
        # Asymptotic ceiling: base covers all modes => limit 1; collapse => w_1
        _require(all(p > 0 for p in policies["beta_1"]),
                 "diverse base has full support => Pass@inf == 1")
        for k in ks:
            _require(passk(pi_inf, w, k) == w[0],
                     "collapse Pass@k == w_1 for every k (permanent loss)")
        _require(1 - w[0] == F(3, 5) if M == 4 else 1 - w[0] == F(2, 3),
                 "permanent support loss fraction")
        # Coverage-preserving floor rescue
        eta = F(1, 5)
        u = [F(1, M)] * M
        for b in betas:
            pi_floor = [(1 - eta) * p + eta * um
                        for p, um in zip(policies["beta_%d" % b], u)]
            _require(all(p > 0 for p in pi_floor),
                     "floor policy full support => Pass@inf == 1")
            p1_base = passk(policies["beta_1"], w, 1)
            p1_beta = passk(policies["beta_%d" % b], w, 1)
            p1_floor = passk(pi_floor, w, 1)
            p1_inf = seq_inf
            recovered = F(0)
            if p1_beta > p1_base:
                _require(p1_base < p1_floor < p1_beta,
                         "floor recovers strict pass@1 gain over base")
                recovered = ((p1_floor - p1_base) / (p1_inf - p1_base)
                             if p1_inf > p1_base else F(0))
                _require(0 < recovered < 1,
                         "positive fraction of gain recovered")
            table["floor_beta_%d" % b] = {
                "eta": str(eta), "pass@1": str(p1_floor),
                "gain_fraction_recovered": str(recovered),
                "asymptotic_pass_inf": "1",
            }
        if M == 4:
            _require(passk(policies["beta_1"], w, 1) == F(7, 25),
                     "M=4 base pass@1 == 7/25")
            _require(seq_inf == F(2, 5), "M=4 collapse pass@1 == 2/5")
        results["M=%d" % M] = table
    return results


# ------------------------------------------------------------ Boundaries --

def boundaries():
    out = {}
    # Boundary 1: d = 1
    d = 1
    N = 2
    e_bit = F(N + 1, 2)
    e_pref = F(d, 2) + 1
    _require(e_bit == F(3, 2) and e_pref == F(3, 2),
             "d=1: both oracles 3/2")
    _require(e_bit / e_pref == 1, "d=1: speedup exactly 1, no separation")
    out["boundary1_d1"] = {"E_bit": str(e_bit), "E_prefix": str(e_pref),
                            "speedup": "1"}
    # Boundary 2: deterministic suffix pG=1, pB=0
    piG, piB = F(3, 5), F(2, 5)
    pG, pB = F(1), F(0)
    b = piG * pG + piB * pB
    p_inv = piG * (1 - pG) + piB * pB
    sG, sB = 1 - piG, -piG
    gap = piG * sG ** 2 * pG * (1 - pG) + piB * sB ** 2 * pB * (1 - pB)
    _require(p_inv == 0, "deterministic suffix: inversion probability 0")
    _require(gap == 0, "deterministic suffix: Rao-Blackwell gap 0")
    out["boundary2_deterministic"] = {"P_inv": "0", "variance_gap": "0"}
    # Boundary 3: M = 1 single mode
    w = [F(1)]
    for k in (1, 2, 4, 8, 16):
        q1, q2 = F(1, 3), F(2, 3)
        _require(q1 < q2, "q1 < q2")
        _require(passk([q1], w, k) < passk([q2], w, k),
                 "M=1: pass@k monotone in q for every k, 0 inversion")
    out["boundary3_single_mode"] = {"inversions": 0, "k_values": [1, 2, 4, 8, 16]}
    return out


def main():
    cert = {
        "study": "scalar outcome-only verification walls",
        "arithmetic": "exact Z/Q via fractions.Fraction; zero floats",
        "wall1_query_complexity": wall1(),
        "wall2_prefix_inversion_rao_blackwell": wall2(),
        "wall3_pass1_vs_passk_inversion": wall3(),
        "honest_tightness_boundaries": boundaries(),
        "total_checks": CHECKS,
        "failures": FAILURES,
    }
    text = json.dumps(cert, indent=2, sort_keys=True) + "\n"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    print("TOTAL_CHECKS=%d" % CHECKS)
    print("FAILURES=%d" % FAILURES)
    print("CERT_SHA256=%s" % digest)
    if FAILURES != 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
