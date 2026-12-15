#!/usr/bin/env python3
"""Regenerate the exact four-gate certificate with integer and rational arithmetic."""

import hashlib
import json
from fractions import Fraction as Q
from itertools import product
from math import isqrt
from pathlib import Path

OUT = Path(__file__).with_name("ANTI_LIMIT_EPISTEMIC_GATE_CERT.json")
checks = {}


def check(name, condition):
    if name in checks:
        raise ValueError(f"Duplicate check {name}")
    checks[name] = bool(condition)


def ratio(q):
    return f"{q.numerator}/{q.denominator}"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def steel(defect, valid, fixed):
    return not defect or (valid and fixed)


def biased(likelihood, sign):
    return likelihood * beta**sign > 1


def invariant(likelihood, sign):
    return likelihood > 1


def flip(judge, likelihood):
    return judge(likelihood, 1) != judge(likelihood, -1)


def signature(matrix):
    a, b, c, d = map(Q, matrix)
    trace, det = a + d, a*d - b*c
    rank = 2 if det else int(any(matrix))
    disc = trace**2 - 4*det
    roots = None
    if disc >= 0:
        s = Q(isqrt(disc.numerator), isqrt(disc.denominator))
        if s*s == disc:
            roots = ((trace-s)/2, (trace+s)/2)
    return rank, trace, det, (1, -trace, det), roots


def structural(left, right):
    return signature(left) == signature(right)


def jaccard(left, right):
    return Q(len(left & right), len(left | right))


def family_error(rate, k):
    return 1 - (1-rate)**k


def bound(rate, k):
    return min(Q(1), k*rate)


def vector(e, base):
    return e > 0, e > 1, e != base, e-base > alpha


def shifted(e, base):
    return e, base * Q(100, 99)


# Population indices are (valid, defective).
p11, p01, p10, p00 = (Q(n, 10) for n in (1, 1, 3, 5))
hit, penalty, rho, cost = 10, 2, Q(3, 4), Q(1, 2)
mass = p11 + p01
credit = rho*p11*hit
naive = p10*hit - p00*penalty
repaired = (p10 + rho*p11)*hit - p00*penalty
gain = repaired - mass*cost - naive
flat = repaired - cost - naive
cross = credit/mass
check("normalized", sum((p11, p01, p10, p00)) == 1)
check("false_negative", p11 > 0)
check("gain", gain == credit - mass*cost == Q(13, 20))
check("dominance", gain > 0 and naive == 2 and naive + gain == Q(53, 20))
check("below", cost < cross == Q(15, 4))
check("tie", repaired - mass*cross == naive)
check("loss", repaired - mass*(cross + Q(1, 100)) < naive)
check("flat_gain", flat == credit - cost == Q(1, 4))
check("flat_dominance", cost < credit == Q(3, 4) and flat > 0)
check("flat_tie", repaired - credit == naive)
check("flat_loss", repaired - (credit + Q(1, 10)) < naive)
check("residual", 0 < p11*(1-rho) == Q(1, 40) < p11)
check("complete_repair", all(steel(d, True, True) for d in (False, True)))
check("invalid_defect", not any(steel(True, False, r) for r in (False, True)))
check("clean", all(steel(False, v, r) for v, r in product((False, True), repeat=2)))

beta = Q(4)
witness = Q(2)
probes = [Q(1, 9), Q(1, 3), Q(1, 2), Q(2), Q(3), Q(9)]
check("inside", 1/beta < witness < beta)
check("label_flip", flip(biased, witness))
for likelihood in probes[1:-1] + [Q(1, 8), Q(1, 4), Q(8), beta, Q(1)]:
    check(f"band_{likelihood}", flip(biased, likelihood) == (1/beta < likelihood <= beta))
flips = sum(flip(invariant, l) for l in probes)
gap = int(max(flip(biased, l) for l in probes)) - int(max(flip(invariant, l) for l in probes))
check("invariant", flips == 0)
check("regret", gap == 1)

A, B = (2, 0, 0, 3), (1, 0, 0, 6)
ia, ib = signature(A), signature(B)
names = {"alpha", "beta", "gamma"}
renamed = {"zeta", "eta", "theta"}
J = jaccard(names, names)
check("A", ia[:3] == (2, 5, 6))
check("B", ib[:3] == (2, 7, 6))
check("polynomials", ia[3] == (1, -5, 6) and ib[3] == (1, -7, 6))
check("spectra", ia[4] == (2, 3) and ib[4] == (1, 6))
check("unity", J == 1)
check("fake", not structural(A, B))
check("relabel", jaccard(names, renamed) == 0 and J == 1)
check("structural", structural(A, A) and not structural(A, B))
check("rank_needed", not structural((0, 0, 0, 0), (0, 1, 0, 0)))
check("jordan_collision", structural((1, 0, 0, 1), (1, 1, 0, 1)))
check("rational_roots", signature((Q(1, 2), 0, 0, Q(1, 3)))[4] == (Q(1, 3), Q(1, 2)))
check("negative_disc", signature((0, -1, 1, 0))[4] is None)
check("irrational_roots", signature((0, 2, 1, 0))[4] is None)

M = 60
alpha = Q(1, M)
hashes, rates = {}, {}
for k in (1, 2, 5, 10, 30):
    cutoff = alpha/k
    message = f"matched-null alpha={ratio(alpha)} K={k} threshold={ratio(cutoff)}"
    hashes[k] = sha(message.encode())
    error = family_error(alpha, k)
    rates[k] = ratio(error)
    check(f"family_{k}", error == Q(M**k - (M-1)**k, M**k))
    check(f"bonf_{k}", family_error(cutoff, k) <= bound(cutoff, k) == alpha)
    check(f"sharp_{k}", bound(Q(1, M*k-1), k) > alpha)
    check(f"inflated_{k}", (error > alpha) == (k > 1))
    check(f"step_{k}", family_error(alpha, k+1) > error)
check("commitments", len(set(hashes.values())) == 5)


def challenge(mask):
    repair_on, neutral, bare, corrected = mask
    defect = True
    rescue = steel(defect, True, True) if repair_on else not defect
    judge = invariant if neutral else biased
    match = structural(A, B) if bare else J == 1
    rate = alpha/10 if corrected else alpha
    return rescue, not flip(judge, witness), not match, bound(rate, 10) <= alpha


gates = ("G_steel", "G_syc", "G_bare", "G_null")
drops = {}
for mask in product((False, True), repeat=4):
    result = challenge(mask)
    check("policy_" + "".join(map(str, map(int, mask))), result == mask)
    if sum(mask) == 3:
        omitted = gates[mask.index(False)]
        drops[omitted] = dict(zip(gates, result))
        check("drop_" + omitted, sum(result) == 3 and not drops[omitted][omitted])
check("steel_obstruction", p11 > 0 and gain > 0)
check("syc_obstruction", flip(biased, witness))
check("bare_obstruction", J == 1 and not structural(A, B))
check("null_obstruction", family_error(alpha, 10) > alpha >= bound(alpha/10, 10))

source = (Q(3, 2), Q(1, 2))
corrupt = shifted(*source)
edge = (Q(103, 198), source[1])
check("real_shift", source[0] == corrupt[0] and source[1] != corrupt[1] == Q(50, 99))
check("blind", vector(*source) == vector(*corrupt))
check("both_pass", all(vector(*source)) and all(vector(*corrupt)))
check("detectable", vector(*edge)[3] and not vector(*shifted(*edge))[3])
check("tie_excluded", not vector(alpha, Q(0))[3])
check("separation", vector(alpha + Q(1, 600), Q(0))[3])

failures = [name for name, ok in checks.items() if not ok]
cert = {
    "suite": "anti_limit_epistemic_gate_vector",
    "arithmetic": "exact Z/Q via fractions.Fraction",
    "total_checks": len(checks), "failures": len(failures), "failure_names": failures,
    "gate1_steelman": {
        "E_naive": ratio(naive), "E_steel": ratio(naive + gain), "gain": ratio(gain),
        "flat_gain": ratio(flat), "residual_mass": ratio(p11*(1-rho)),
        "crossover_per_attempt": ratio(cross), "crossover_spec": ratio(credit),
        "dominance": gain > 0, "boundary_negative_EV": repaired - mass*(cross + Q(1, 100)) < naive,
    },
    "gate2_sycophancy": {
        "beta": ratio(beta), "flip_band": [ratio(1/beta), ratio(beta)],
        "endpoints": "(lower, upper]", "witness_L": ratio(witness),
        "polarity_flip": flip(biased, witness), "invariant_flips": flips,
        "minimax_regret_gap": ratio(gap),
    },
    "gate3_lexical": {
        "jaccard": ratio(J), "invariants_T_A": [ia[0], *map(ratio, ia[1:3])],
        "invariants_T_B": [ib[0], *map(ratio, ib[1:3])],
        "spectra": [list(map(ratio, sig[4])) for sig in (ia, ib)],
        "structural_rejects_fake": not structural(A, B),
        "relabeling_invariant": structural(A, A) and not structural(A, B),
    },
    "gate4_precommit": {
        "M": M, "alpha": ratio(alpha), "family_errors": rates,
        "fwer_uncorrected_K30": rates[30], "fwer_bonferroni_K30_le_alpha": bound(alpha/30, 30) <= alpha,
        "prereg_sha256": hashes,
    },
    "drop_results": drops,
    "gate_minimality_4of4": len(drops) == 4 and all(sum(row.values()) == 3 and not row[g]
                                                    for g, row in drops.items()),
    "honest_shared_blindspot_impossibility": vector(*source) == vector(*corrupt),
    "detectable_shift": [vector(*edge), vector(*shifted(*edge))],
}
data = (json.dumps(cert, sort_keys=True, indent=2) + "\n").encode()
print(f"PY_CHECKS={len(checks)}\nPY_FAILURES={len(failures)}")
if failures:
    raise SystemExit(", ".join(failures))
OUT.write_bytes(data)
print(f"CERT_SHA256={sha(data)}")
