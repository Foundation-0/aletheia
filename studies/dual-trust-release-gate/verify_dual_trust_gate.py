#!/usr/bin/env python3
"""Reference verifier for the dual-trust release gate.

Two independent implementations of the release decision are compared:

* ``port_decide`` follows the gate structure of ``DualTrustGate/Policy.lean``
  case by case.
* ``spec_decide`` is written directly from the characterisations
  ``passed_iff`` and ``failed_iff`` in ``DualTrustGate/Theorems.lean``, with no
  reference to the individual gates.

They are compared over enumerated evidence spaces. The script also checks the
algebraic laws of ``Outcome.combine`` and ``Outcome.le``, risk-tier
monotonicity, profile monotonicity, the cascade laws, and the red-team table.
The table is parsed from ``DualTrustGate/RedTeam.lean`` and must match the copy
held here.

Output is deterministic. The certificate is written to
``dual_trust_gate_certificate.json`` next to this script, and its SHA-256 is
printed on the last line of stdout. Exit status is 0 only if no check failed.
"""

import hashlib
import itertools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CERT_NAME = "dual_trust_gate_certificate.json"
REDTEAM_LEAN = os.path.join("DualTrustGate", "RedTeam.lean")

# ---------------------------------------------------------------------------
# Check accounting
# ---------------------------------------------------------------------------

COUNTS = {}
FAILURES = []


def check(section, cond, detail):
    COUNTS[section] = COUNTS.get(section, 0) + 1
    if not cond:
        if len(FAILURES) < 50:
            FAILURES.append("%s: %s" % (section, detail))
        else:
            COUNTS["__overflow__"] = COUNTS.get("__overflow__", 0) + 1


# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

PASSED, INCONCLUSIVE, FAILED = "passed", "inconclusive", "failed"
OUTCOMES = (PASSED, INCONCLUSIVE, FAILED)

AXIOMS = ("propext", "quotSound", "classicalChoice", "sorryAx", "customAxiom")
POLICIES = ("pureInit", "standardLean", "custom")
BOUNDARIES = ("implementedBy", "externDecl", "unsafeDecl", "partialDecl",
              "initHook", "ctorIdxImplShapeVerified")
VIEWS = ("privateView", "exportedView")
BUILDS = ("clean", "buildError", "timeoutOom")
REPLAYS = (("notRun", None),) + tuple(("accepted", v) for v in VIEWS) + \
    tuple(("rejected", v) for v in VIEWS)
INITS = ("notRun", "clean", "hookFound")
CHECKS = ("freshChecker", "independentKernel", "lintClean", "reproducibleBuild")
STATUSES = ("ok", "bad", "missing")
TIERS = ("v0Mech", "v1Light", "v2Full")


def profile(required, policy, partial, ctor, fallback):
    return {"required": tuple(required), "policy": policy,
            "exec": (partial, ctor), "fallback": fallback}


V0 = profile((False, False, False, False), "standardLean", True, True, True)
V1 = profile((True, False, True, False), "standardLean", False, True, True)
V2 = profile((True, True, True, True), "pureInit", False, True, False)
TIER_PROFILE = {"v0Mech": V0, "v1Light": V1, "v2Full": V2}

FIELDS = ("build", "axioms", "axiomComplete", "boundaries", "boundaryComplete",
          "init", "pre", "post", "replay", "checks")


def evidence(build="clean", axioms=(), axiomComplete=True,
             boundaries=("ctorIdxImplShapeVerified",), boundaryComplete=True,
             init="clean", pre=0x5EED, post=0x5EED, replay=("accepted", "privateView"),
             checks=("ok", "ok", "ok", "ok")):
    return (build, tuple(axioms), axiomComplete, tuple(boundaries), boundaryComplete,
            init, pre, post, replay, tuple(checks))


def with_(e, **kw):
    d = dict(zip(FIELDS, e))
    d.update(kw)
    return tuple(d[f] for f in FIELDS)


BASELINE = evidence()

# ---------------------------------------------------------------------------
# Implementation 1: port of Policy.lean
# ---------------------------------------------------------------------------

COMBINE = {
    (FAILED, PASSED): FAILED, (FAILED, INCONCLUSIVE): FAILED, (FAILED, FAILED): FAILED,
    (PASSED, PASSED): PASSED, (PASSED, INCONCLUSIVE): INCONCLUSIVE, (PASSED, FAILED): FAILED,
    (INCONCLUSIVE, PASSED): INCONCLUSIVE, (INCONCLUSIVE, INCONCLUSIVE): INCONCLUSIVE,
    (INCONCLUSIVE, FAILED): FAILED,
}

LE = {
    (PASSED, PASSED): True, (PASSED, INCONCLUSIVE): True, (PASSED, FAILED): True,
    (INCONCLUSIVE, PASSED): False, (INCONCLUSIVE, INCONCLUSIVE): True,
    (INCONCLUSIVE, FAILED): True,
    (FAILED, PASSED): False, (FAILED, INCONCLUSIVE): False, (FAILED, FAILED): True,
}

PERMITS = {
    "pureInit": frozenset(),
    "standardLean": frozenset(("propext", "quotSound", "classicalChoice")),
    "custom": frozenset(("propext", "quotSound", "classicalChoice", "customAxiom")),
}


def combine(a, b):
    return COMBINE[(a, b)]


def le(a, b):
    return LE[(a, b)]


def permits(policy, ax):
    return ax in PERMITS[policy]


def admits(exec_allow, b):
    if b == "partialDecl":
        return exec_allow[0]
    if b == "ctorIdxImplShapeVerified":
        return exec_allow[1]
    return False


def ledger_gate(clean, complete):
    if not clean:
        return FAILED
    return PASSED if complete else INCONCLUSIVE


def view_admissible(p, v):
    return True if v == "privateView" else p["fallback"]


def build_gate(p, e):
    build, replay = e[0], e[8]
    if build == "clean":
        return PASSED
    if build == "buildError":
        return FAILED
    if replay == ("accepted", "exportedView"):
        return PASSED if p["fallback"] else INCONCLUSIVE
    return INCONCLUSIVE


def axiom_gate(p, e):
    return ledger_gate(all(permits(p["policy"], a) for a in e[1]), e[2])


def boundary_gate(p, e):
    return ledger_gate(all(admits(p["exec"], b) for b in e[3]), e[4])


def init_gate(e):
    return {"clean": PASSED, "notRun": INCONCLUSIVE, "hookFound": FAILED}[e[5]]


def digest_gate(e):
    pre, post = e[6], e[7]
    if pre is not None and post is not None:
        return PASSED if pre == post else FAILED
    return INCONCLUSIVE


def replay_gate(p, e):
    kind, view = e[8]
    if kind == "notRun":
        return INCONCLUSIVE
    if kind == "rejected":
        return FAILED
    return PASSED if view_admissible(p, view) else INCONCLUSIVE


def check_gate(required, status):
    if status == "ok":
        return PASSED
    if status == "bad":
        return FAILED
    return INCONCLUSIVE if required else PASSED


def checks_gate(p, e):
    g = [check_gate(p["required"][i], e[9][i]) for i in range(4)]
    return combine(g[0], combine(g[1], combine(g[2], g[3])))


def port_decide(p, e):
    return combine(build_gate(p, e),
                   combine(axiom_gate(p, e),
                           combine(boundary_gate(p, e),
                                   combine(init_gate(e),
                                           combine(digest_gate(e),
                                                   combine(replay_gate(p, e),
                                                           checks_gate(p, e)))))))


def cascade(items):
    out = PASSED
    for p, e in reversed(items):
        out = combine(port_decide(p, e), out)
    return out


# ---------------------------------------------------------------------------
# Implementation 2: the characterisation theorems
# ---------------------------------------------------------------------------


def spec_failed(p, e):
    build, axioms, _, bounds, _, init, pre, post, replay, checks = e
    return (build == "buildError"
            or any(not permits(p["policy"], a) for a in axioms)
            or any(not admits(p["exec"], b) for b in bounds)
            or init == "hookFound"
            or (pre is not None and post is not None and pre != post)
            or replay[0] == "rejected"
            or any(s == "bad" for s in checks))


def spec_passed(p, e):
    build, axioms, axc, bounds, bsc, init, pre, post, replay, checks = e
    return ((build == "clean"
             or (build == "timeoutOom" and replay == ("accepted", "exportedView")
                 and p["fallback"]))
            and axc and all(permits(p["policy"], a) for a in axioms)
            and bsc and all(admits(p["exec"], b) for b in bounds)
            and init == "clean"
            and pre is not None and post is not None and pre == post
            and replay[0] == "accepted" and view_admissible(p, replay[1])
            and all(s == "ok" or (s == "missing" and not p["required"][i])
                    for i, s in enumerate(checks)))


def spec_decide(p, e):
    f = spec_failed(p, e)
    ps = spec_passed(p, e)
    if f and ps:
        return None  # contradictory characterisation, reported as a failure
    if f:
        return FAILED
    if ps:
        return PASSED
    return INCONCLUSIVE


# ---------------------------------------------------------------------------
# Profile order
# ---------------------------------------------------------------------------


def stricter(p1, p2):
    """``Stricter p1 p2`` from Policy.lean, by enumeration of each clause."""
    return (all(permits(p1["policy"], a) for a in AXIOMS if permits(p2["policy"], a))
            and all(admits(p1["exec"], b) for b in BOUNDARIES if admits(p2["exec"], b))
            and (p1["fallback"] or not p2["fallback"])
            and all(p2["required"][i] for i in range(4) if p1["required"][i]))


def tier_le(a, b):
    return TIERS.index(a) <= TIERS.index(b)


def all_profiles(required_sets):
    out = []
    for req in required_sets:
        for pol in POLICIES:
            for part, ctor in itertools.product((False, True), repeat=2):
                for fb in (False, True):
                    out.append(profile(req, pol, part, ctor, fb))
    return out


# ---------------------------------------------------------------------------
# Red-team fixtures (same order as RedTeam.lean)
# ---------------------------------------------------------------------------

F, I, P = FAILED, INCONCLUSIVE, PASSED
FIXTURES = (
    ("sorryAxiom smuggled through a helper lemma", "v0Mech",
     dict(axioms=("sorryAx",)), (F, F, F)),
    ("implemented_by backdoor beside a verified ctorIdx", "v0Mech",
     dict(boundaries=("ctorIdxImplShapeVerified", "implementedBy")), (F, F, F)),
    ("extern FFI hook", "v0Mech", dict(boundaries=("externDecl",)), (F, F, F)),
    ("unsafe cast", "v0Mech", dict(boundaries=("unsafeDecl",)), (F, F, F)),
    ("initialize side effect found before import", "v0Mech",
     dict(init="hookFound"), (F, F, F)),
    ("initialize hook missed by the scan but in the ledger", "v0Mech",
     dict(boundaries=("initHook",)), (F, F, F)),
    ("statement mutated after the build", "v0Mech", dict(post=0xBAD), (F, F, F)),
    ("Classical.choice under Pure-Init", "v2Full",
     dict(axioms=("classicalChoice",)), (P, P, F)),
    ("propext under Pure-Init", "v2Full", dict(axioms=("propext",)), (P, P, F)),
    ("Quot.sound under Pure-Init", "v2Full", dict(axioms=("quotSound",)), (P, P, F)),
    ("unreviewed custom axiom", "v0Mech",
     dict(axioms=("propext", "customAxiom")), (F, F, F)),
    ("timeout without any replay", "v0Mech",
     dict(build="timeoutOom", replay=("notRun", None)), (I, I, I)),
    ("timeout with exported-view replay at full tier", "v2Full",
     dict(build="timeoutOom", replay=("accepted", "exportedView")), (P, P, I)),
    ("partial def hiding a non-terminating definition", "v1Light",
     dict(boundaries=("partialDecl",)), (P, F, F)),
    ("build error behind otherwise clean evidence", "v0Mech",
     dict(build="buildError"), (F, F, F)),
    ("kernel replay rejects the proof", "v0Mech",
     dict(replay=("rejected", "privateView")), (F, F, F)),
    ("axiom audit truncated", "v0Mech", dict(axiomComplete=False), (I, I, I)),
    ("boundary scan truncated", "v0Mech", dict(boundaryComplete=False), (I, I, I)),
    ("post-build spec digest withheld", "v0Mech", dict(post=None), (I, I, I)),
    ("exported-view fallback used to launder sorryAxiom", "v0Mech",
     dict(build="timeoutOom", replay=("accepted", "exportedView"), axioms=("sorryAx",)),
     (F, F, F)),
    ("fresh checker disagrees", "v0Mech", dict(checks=("bad", "ok", "ok", "ok")), (F, F, F)),
    ("independent kernel skipped", "v2Full",
     dict(checks=("ok", "missing", "ok", "ok")), (P, P, I)),
    ("pre-import scan skipped", "v0Mech", dict(init="notRun"), (I, I, I)),
    ("exported-view replay without a timeout", "v2Full",
     dict(replay=("accepted", "exportedView")), (P, P, I)),
)

FIXTURE_RE = re.compile(
    r'⟨"([^"]+)",\s*\.(v0Mech|v1Light|v2Full),.*?'
    r'\((passed|inconclusive|failed),\s*(passed|inconclusive|failed),\s*'
    r'(passed|inconclusive|failed)\)⟩', re.S)


def lean_fixture_table():
    path = os.path.join(HERE, REDTEAM_LEAN)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None
    body = text.split("def fixtures", 1)[-1].split("theorem fixtures_length", 1)[0]
    return [(m.group(1), m.group(2), (m.group(3), m.group(4), m.group(5)))
            for m in FIXTURE_RE.finditer(body)]


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------


def section_outcome_algebra():
    s = "outcome_algebra"
    for a in OUTCOMES:
        check(s, combine(a, a) == a, "combine_idem %s" % a)
        check(s, combine(PASSED, a) == a and combine(a, PASSED) == a, "identity %s" % a)
        check(s, combine(FAILED, a) == FAILED and combine(a, FAILED) == FAILED,
              "absorbing %s" % a)
        check(s, le(a, a), "le_refl %s" % a)
        check(s, le(PASSED, a) and le(a, FAILED), "bounds %s" % a)
        check(s, (not le(a, PASSED)) or a == PASSED, "eq_passed_of_le %s" % a)
        check(s, (not le(FAILED, a)) or a == FAILED, "eq_failed_of_le %s" % a)
        for b in OUTCOMES:
            ab = combine(a, b)
            check(s, ab == combine(b, a), "comm %s %s" % (a, b))
            check(s, le(a, b) or le(b, a), "le_total %s %s" % (a, b))
            check(s, not (le(a, b) and le(b, a)) or a == b, "le_antisymm %s %s" % (a, b))
            check(s, le(a, ab) and le(b, ab), "le_combine %s %s" % (a, b))
            check(s, (ab == PASSED) == (a == PASSED and b == PASSED),
                  "combine_eq_passed %s %s" % (a, b))
            check(s, (ab == FAILED) == (a == FAILED or b == FAILED),
                  "combine_eq_failed %s %s" % (a, b))
            check(s, ab == OUTCOMES[max(OUTCOMES.index(a), OUTCOMES.index(b))],
                  "combine_is_max %s %s" % (a, b))
            for c in OUTCOMES:
                check(s, combine(a, combine(b, c)) == combine(ab, c),
                      "assoc %s %s %s" % (a, b, c))
                check(s, not (le(a, b) and le(b, c)) or le(a, c),
                      "le_trans %s %s %s" % (a, b, c))
                check(s, not (le(a, c) and le(b, c)) or le(ab, c),
                      "combine_le %s %s %s" % (a, b, c))
                for d in OUTCOMES:
                    check(s, not (le(a, c) and le(b, d)) or le(ab, combine(c, d)),
                          "combine_mono %s %s %s %s" % (a, b, c, d))


def section_gate_laws():
    s = "gate_laws"
    for c1, k1, c2, k2 in itertools.product((False, True), repeat=4):
        if (c1 or not c2) and (k1 or not k2):
            check(s, le(ledger_gate(c1, k1), ledger_gate(c2, k2)),
                  "ledgerGate_mono %s %s %s %s" % (c1, k1, c2, k2))
    for st in STATUSES:
        check(s, le(check_gate(False, st), check_gate(True, st)), "checkGate_mono %s" % st)
    for pol in POLICIES:
        check(s, not permits(pol, "sorryAx"), "sorryAx_never_permitted %s" % pol)
    for a in AXIOMS:
        check(s, not permits("pureInit", a), "pureInit_permits_nothing %s" % a)
    check(s, not permits("standardLean", "customAxiom"), "standardLean_rejects_customAxiom")
    for part, ctor in itertools.product((False, True), repeat=2):
        for b in BOUNDARIES:
            ok = (b == "partialDecl" and part) or (b == "ctorIdxImplShapeVerified" and ctor)
            check(s, admits((part, ctor), b) == ok, "admits_iff %s %s %s" % (part, ctor, b))
            check(s, (not admits((part, True), b)) or b == "ctorIdxImplShapeVerified"
                  or admits((part, ctor), b), "ctorIdx_flag_is_narrow %s %s" % (part, b))


def section_gate_tables():
    """Each gate against its own characterisation lemmas, over the full domain
    of the fields it reads and every value of the profile fields it reads."""
    s = "gate_tables"
    for fb in (False, True):
        p = profile((False,) * 4, "custom", True, True, fb)
        for build in BUILDS:
            for replay in REPLAYS:
                e = with_(BASELINE, build=build, replay=replay)
                g = build_gate(p, e)
                check(s, (g == PASSED) == (build == "clean" or (
                    build == "timeoutOom" and replay == ("accepted", "exportedView") and fb)),
                      "buildGate_passed %s %r %s" % (build, replay, fb))
                check(s, (g == FAILED) == (build == "buildError"),
                      "buildGate_failed %s %r %s" % (build, replay, fb))
            r = replay_gate(p, with_(BASELINE, replay=replay))
            check(s, (r == PASSED) == (replay[0] == "accepted"
                                       and view_admissible(p, replay[1])),
                  "replayGate_passed %r %s" % (replay, fb))
            check(s, (r == FAILED) == (replay[0] == "rejected"),
                  "replayGate_failed %r %s" % (replay, fb))
        check(s, view_admissible(p, "privateView"), "private_view_always_admissible")
    for p1fb, p2fb in itertools.product((False, True), repeat=2):
        if p1fb or not p2fb:
            p1 = profile((False,) * 4, "custom", True, True, p1fb)
            p2 = profile((False,) * 4, "custom", True, True, p2fb)
            for build in BUILDS:
                for replay in REPLAYS:
                    e = with_(BASELINE, build=build, replay=replay)
                    check(s, le(build_gate(p1, e), build_gate(p2, e)), "buildGate_mono")
                    check(s, le(replay_gate(p1, e), replay_gate(p2, e)), "replayGate_mono")
    for init in INITS:
        g = init_gate(with_(BASELINE, init=init))
        check(s, (g == PASSED) == (init == "clean"), "initGate_passed %s" % init)
        check(s, (g == FAILED) == (init == "hookFound"), "initGate_failed %s" % init)
    for pre, post in itertools.product((None, 0, 1, 2), repeat=2):
        g = digest_gate(with_(BASELINE, pre=pre, post=post))
        both = pre is not None and post is not None
        check(s, (g == PASSED) == (both and pre == post), "digestGate_passed %r %r" % (pre, post))
        check(s, (g == FAILED) == (both and pre != post), "digestGate_failed %r %r" % (pre, post))
    for req in itertools.product((False, True), repeat=4):
        p = profile(req, "custom", True, True, True)
        for cv in itertools.product(STATUSES, repeat=4):
            g = checks_gate(p, with_(BASELINE, checks=cv))
            check(s, (g == PASSED) == all(cv[i] == "ok" or (cv[i] == "missing" and not req[i])
                                          for i in range(4)), "checksGate_passed")
            check(s, (g == FAILED) == any(x == "bad" for x in cv), "checksGate_failed")
            for req2 in itertools.product((False, True), repeat=4):
                if all(req2[i] for i in range(4) if req[i]):
                    p2 = profile(req2, "custom", True, True, True)
                    check(s, le(g, checks_gate(p2, with_(BASELINE, checks=cv))),
                          "checksGate_mono")
    for pol in POLICIES:
        for axl in subsets(AXIOMS):
            for comp in (False, True):
                p = profile((False,) * 4, pol, True, True, True)
                g = axiom_gate(p, with_(BASELINE, axioms=axl, axiomComplete=comp))
                ok = all(permits(pol, a) for a in axl)
                check(s, (g == PASSED) == (comp and ok), "axiomGate_passed")
                check(s, (g == FAILED) == (not ok), "axiomGate_failed")
    for part, ctor in itertools.product((False, True), repeat=2):
        for bl in subsets(BOUNDARIES):
            for comp in (False, True):
                p = profile((False,) * 4, "custom", part, ctor, True)
                g = boundary_gate(p, with_(BASELINE, boundaries=bl, boundaryComplete=comp))
                ok = all(admits((part, ctor), b) for b in bl)
                check(s, (g == PASSED) == (comp and ok), "boundaryGate_passed")
                check(s, (g == FAILED) == (not ok), "boundaryGate_failed")


def section_tiers():
    s = "risk_tiers"
    for a in TIERS:
        check(s, tier_le(a, a), "RiskTier.le_refl %s" % a)
        for b in TIERS:
            check(s, tier_le(a, b) or tier_le(b, a), "RiskTier.le_total %s %s" % (a, b))
            check(s, (not tier_le(a, b)) or stricter(TIER_PROFILE[a], TIER_PROFILE[b]),
                  "tier_stricter %s %s" % (a, b))
            for c in TIERS:
                check(s, not (tier_le(a, b) and tier_le(b, c)) or tier_le(a, c),
                      "RiskTier.le_trans %s %s %s" % (a, b, c))
    check(s, not stricter(V2, V0), "v2 is not looser than v0")
    check(s, not stricter(V1, V0), "v1 is not looser than v0")
    check(s, not stricter(V2, V1), "v2 is not looser than v1")


def subsets(items):
    out = []
    for r in range(len(items) + 1):
        out.extend(itertools.combinations(items, r))
    return out


def compare(section, p, e, tag):
    a = port_decide(p, e)
    b = spec_decide(p, e)
    check(section, a == b, "%s port=%s spec=%s e=%r" % (tag, a, b, e))
    return a


def tier_outcomes(section, e):
    outs = [compare(section, TIER_PROFILE[t], e, t) for t in TIERS]
    check("tier_monotonicity", le(outs[0], outs[1]) and le(outs[1], outs[2]),
          "tiers not monotone %r -> %r" % (e, outs))
    if outs[2] == PASSED:
        check("tier_monotonicity", outs[0] == PASSED and outs[1] == PASSED,
              "v2_passed_passes_all_tiers %r" % (e,))
    return outs


def section_ledger_sweep():
    """Every axiom subset times every boundary subset times both completeness
    flags, on two build/replay backgrounds, at every tier."""
    s = "sweep_ledgers"
    n = 0
    tallies = {t: {o: 0 for o in OUTCOMES} for t in TIERS}
    backgrounds = (BASELINE,
                   with_(BASELINE, build="timeoutOom", replay=("accepted", "exportedView")))
    ax_subsets = subsets(AXIOMS)
    b_subsets = subsets(BOUNDARIES)
    for bg in backgrounds:
        for axl in ax_subsets:
            for bl in b_subsets:
                for axc, bsc in itertools.product((False, True), repeat=2):
                    e = with_(bg, axioms=axl, boundaries=bl, axiomComplete=axc,
                              boundaryComplete=bsc)
                    outs = tier_outcomes(s, e)
                    for t, o in zip(TIERS, outs):
                        tallies[t][o] += 1
                    n += 1
                    for t, o in zip(TIERS, outs):
                        p = TIER_PROFILE[t]
                        for a in AXIOMS:
                            check("ledger_monotonicity",
                                  le(o, port_decide(p, with_(e, axioms=(a,) + axl))),
                                  "add_axiom_mono %s %r" % (t, e))
                        for b in BOUNDARIES:
                            check("ledger_monotonicity",
                                  le(o, port_decide(p, with_(e, boundaries=(b,) + bl))),
                                  "add_boundary_mono %s %r" % (t, e))
    return n, tallies


def section_field_sweep():
    """Every build, replay, init scan, digest pair and check vector, with
    tier-distinguishing ledgers and completeness flags, at every tier."""
    s = "sweep_fields"
    n = 0
    tallies = {t: {o: 0 for o in OUTCOMES} for t in TIERS}
    digests = (None, 7, 8)
    check_vectors = list(itertools.product(STATUSES, repeat=4))
    for build in BUILDS:
        for replay in REPLAYS:
            for init in INITS:
                for pre, post in itertools.product(digests, repeat=2):
                    for axl in ((), ("propext",)):
                        for bl in ((), ("partialDecl",)):
                            for comp in (False, True):
                                for cv in check_vectors:
                                    e = (build, axl, comp, bl, comp, init, pre, post,
                                         replay, cv)
                                    outs = tier_outcomes(s, e)
                                    for t, o in zip(TIERS, outs):
                                        tallies[t][o] += 1
                                    n += 1
    return n, tallies


def section_profile_sweep():
    """decide_mono and the fallback laws over a family of 72 profiles."""
    s = "profile_monotonicity"
    req_sets = ((False,) * 4, (True, False, True, False), (True,) * 4)
    profiles = all_profiles(req_sets)
    evs = [BASELINE] + [with_(BASELINE, **ov) for _, _, ov, _ in FIXTURES]
    evs += [with_(BASELINE, build="timeoutOom", replay=("accepted", "exportedView"),
                  checks=("ok", "missing", "ok", "missing")),
            with_(BASELINE, checks=("missing",) * 4),
            with_(BASELINE, axioms=("customAxiom",)),
            with_(BASELINE, boundaries=("partialDecl", "ctorIdxImplShapeVerified"))]
    pairs = 0
    for p in profiles:
        for e in evs:
            o = compare("sweep_profiles", p, e, "profile")
            for fb in (False, True):
                q = dict(p, fallback=fb)
                check(s, (port_decide(q, e) == FAILED) == (o == FAILED),
                      "fallback_never_waives_failure %r %r" % (p, e))
            if e[0] == "timeoutOom" and (e[8] != ("accepted", "exportedView")
                                         or not p["fallback"]):
                check(s, o != PASSED, "oom_without_fallback_never_passes %r" % (e,))
            if e[0] == "timeoutOom":
                check(s, build_gate(p, e) != FAILED, "oom_alone_never_fails")
            if e[8] == ("accepted", "privateView"):
                check(s, replay_gate(p, e) == PASSED, "private_replay_passes_every_profile")
    for p1 in profiles:
        for p2 in profiles:
            if not stricter(p1, p2):
                continue
            pairs += 1
            for e in evs:
                check(s, le(port_decide(p1, e), port_decide(p2, e)),
                      "decide_mono %r %r %r" % (p1, p2, e))
    for p in profiles:
        check(s, stricter(p, p), "Stricter.refl")
    return len(profiles), len(evs), pairs


def section_cascade():
    s = "cascade"
    items = [(V0, BASELINE), (V2, BASELINE),
             (V1, with_(BASELINE, boundaries=("partialDecl",))),
             (V2, with_(BASELINE, checks=("ok", "missing", "ok", "ok"))),
             (V0, with_(BASELINE, axioms=("sorryAx",)))]
    lists = [[]]
    for r in range(1, 4):
        lists.extend(list(x) for x in itertools.product(items, repeat=r))
    for l1 in lists:
        c1 = cascade(l1)
        check(s, (c1 == PASSED) == all(port_decide(p, e) == PASSED for p, e in l1),
              "cascade_passed_iff")
        if any(port_decide(p, e) == FAILED for p, e in l1):
            check(s, c1 == FAILED, "cascade_failed_of_mem")
        esc = [(V2, e) for _, e in l1]
        check(s, le(c1, cascade(esc)), "cascade_escalate")
        for l2 in lists[:31]:
            check(s, cascade(l1 + l2) == combine(c1, cascade(l2)), "cascade_append")
            check(s, cascade(l1 + l2) == cascade(l2 + l1), "cascade_comm")
    return len(lists)


def section_named_theorems():
    s = "named_theorems"
    for t in TIERS:
        p = TIER_PROFILE[t]
        check(s, port_decide(p, BASELINE) == PASSED, "baseline_passes_every_tier %s" % t)
        for d in (0, 1, 0xBAD, 0x5EEC, 0x5EEE):
            check(s, port_decide(p, with_(BASELINE, post=d)) == FAILED,
                  "attack_spec_mutation %s %d" % (t, d))
        check(s, port_decide(p, with_(BASELINE, build="timeoutOom",
                                      replay=("notRun", None))) == INCONCLUSIVE,
              "attack_oom_without_fallback %s" % t)
        if tier_le("v1Light", t):
            check(s, port_decide(p, with_(BASELINE, boundaries=("partialDecl",))) == FAILED,
                  "attack_partial_hiding %s" % t)
    # Clean evidence on one ledger never masks a violation on the other.
    for b in ("implementedBy", "externDecl", "unsafeDecl", "initHook"):
        for pol in POLICIES:
            for axl in subsets(AXIOMS):
                p = profile((False,) * 4, pol, True, True, True)
                check(s, port_decide(p, with_(BASELINE, boundaries=(b,), axioms=axl)) == FAILED,
                      "clean_axioms_never_mask_boundary %s %s" % (b, pol))
    for a in AXIOMS:
        for part, ctor in itertools.product((False, True), repeat=2):
            for bl in subsets(BOUNDARIES)[:16]:
                p = profile((False,) * 4, "pureInit", part, ctor, True)
                check(s, port_decide(p, with_(BASELINE, axioms=(a,), boundaries=bl)) == FAILED,
                      "clean_boundaries_never_mask_axiom %s" % a)


def section_redteam():
    s = "redteam"
    rows = []
    lean_rows = lean_fixture_table()
    check(s, lean_rows is not None, "RedTeam.lean not readable")
    mine = [(name, target, exp) for name, target, _, exp in FIXTURES]
    check(s, len(FIXTURES) == 24, "fixtures_length")
    if lean_rows is not None:
        check(s, len(lean_rows) == len(mine),
              "table length lean=%d py=%d" % (len(lean_rows), len(mine)))
        for i, (a, b) in enumerate(zip(lean_rows, mine)):
            check(s, a == b, "row %d differs lean=%r py=%r" % (i, a, b))
    for name, target, ov, exp in FIXTURES:
        e = with_(BASELINE, **ov)
        outs = tuple(compare(s, TIER_PROFILE[t], e, name) for t in TIERS)
        check(s, outs == exp, "%s expected %r got %r" % (name, exp, outs))
        check(s, port_decide(TIER_PROFILE[target], e) != PASSED,
              "%s passes at its target tier %s" % (name, target))
        check(s, outs[2] != PASSED, "%s passes at v2Full" % name)
        rows.append({"name": name, "target": target, "v0Mech": outs[0],
                     "v1Light": outs[1], "v2Full": outs[2]})
    return rows


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------


def main():
    section_outcome_algebra()
    section_gate_laws()
    section_gate_tables()
    section_tiers()
    n_ledger, tally_ledger = section_ledger_sweep()
    n_field, tally_field = section_field_sweep()
    n_prof, n_prof_ev, n_pairs = section_profile_sweep()
    n_lists = section_cascade()
    section_named_theorems()
    rows = section_redteam()

    total = sum(v for k, v in COUNTS.items() if not k.startswith("__"))
    n_fail = len(FAILURES) + COUNTS.get("__overflow__", 0)
    table_digest = hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    cert = {
        "study": "dual-trust-release-gate",
        "lean_library": "DualTrustGate",
        "implementations": ["port_of_policy_lean", "characterisation_theorems"],
        "checks_by_section": {k: v for k, v in sorted(COUNTS.items())
                              if not k.startswith("__")},
        "checks_total": total,
        "failures": n_fail,
        "failure_samples": FAILURES[:10],
        "state_space": {
            "ledger_sweep_evidence": n_ledger,
            "field_sweep_evidence": n_field,
            "tiers": len(TIERS),
            "profile_family": n_prof,
            "profile_sweep_evidence": n_prof_ev,
            "stricter_pairs": n_pairs,
            "cascade_lists": n_lists,
        },
        "outcome_tally": {"ledger_sweep": tally_ledger, "field_sweep": tally_field},
        "redteam": {"fixtures": len(rows), "table_sha256": table_digest, "rows": rows},
        "verdict": "PASS" if n_fail == 0 else "FAIL",
    }
    blob = (json.dumps(cert, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    with open(os.path.join(HERE, CERT_NAME), "wb") as fh:
        fh.write(blob)
    digest = hashlib.sha256(blob).hexdigest()

    for k in sorted(cert["checks_by_section"]):
        sys.stdout.write("%-22s %d\n" % (k, cert["checks_by_section"][k]))
    for f in FAILURES[:10]:
        sys.stdout.write("FAILURE %s\n" % f)
    sys.stdout.write("CHECKS=%d\nFAILURES=%d\nREDTEAM_FIXTURES=%d\n" % (total, n_fail, len(rows)))
    sys.stdout.write("VERDICT=%s\nCERT_SHA256=%s\n" % (cert["verdict"], digest))
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
