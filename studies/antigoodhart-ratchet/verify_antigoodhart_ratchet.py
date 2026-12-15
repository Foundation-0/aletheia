"""Recompute the finite examples and exact grid checks from the study directory."""

import hashlib
import json
from fractions import Fraction


class State:
    def __init__(self, proxy, holdout, budget, *, anchor=None, spent=0,
                 invariant=True, cleared=True, margin=0):
        self.proxy = proxy
        self.holdout = holdout
        self.anchor = holdout if anchor is None else anchor
        self.budget = budget
        self.spent = spent
        self.invariant = invariant
        self.cleared = cleared
        self.margin = margin


def clauses(s, candidate):
    proxy, holdout, invariant, cleared = candidate
    loss = max(0, s.holdout - holdout)
    return (proxy > s.proxy, invariant, holdout >= s.anchor - s.budget,
            s.spent + loss <= s.budget, cleared)


def step(s, candidate, *, omit=None, local=None):
    checks = clauses(s, candidate)
    proxy, holdout, invariant, cleared = candidate
    delta = holdout - s.holdout
    if local is None:
        ok = all(value for i, value in enumerate(checks, 1) if i != omit)
    else:
        ok = checks[0] and invariant and -delta <= local and cleared
    if not ok:
        return False, s
    return True, State(proxy, holdout, s.budget, anchor=s.anchor,
                       spent=s.spent + max(0, -delta), invariant=invariant,
                       cleared=cleared, margin=delta)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)
    require.count += 1


def minimality():
    base = State(0, 0, 1)
    s = base
    for candidate in [(1, -1, True, True), (2, 0, True, True)]:
        ok, s = step(s, candidate)
        require(ok and s.spent == 1, "recovery must not refund loss")
    cases = [
        (base, (0, 0, True, True), lambda t: vars(t) == vars(base)),
        (base, (1, 0, False, True), lambda t: not t.invariant),
        (State(0, -1, 1, anchor=0), (1, -2, True, True),
         lambda t: t.holdout < t.anchor - t.budget),
        (s, (3, -1, True, True), lambda t: t.spent > t.budget),
        (base, (1, 0, True, False), lambda t: not t.cleared),
    ]
    for i, (start, candidate, failure) in enumerate(cases, 1):
        ok, original = step(start, candidate)
        mutant_ok, changed = step(start, candidate, omit=i)
        require(not ok and original is start, "atomic rejection")
        require(mutant_ok and failure(changed), f"clause {i}")
    return [candidate for _, candidate, _ in cases]


def slices(depth, budget):
    safe = naive = State(0, 0, budget)
    for i in range(1, depth + 1):
        candidate = (i, -i, True, True)
        accepted, naive = step(naive, candidate, local=1)
        require(accepted and naive.holdout == -i, "local cap")
        accepted, safe = step(safe, candidate)
        require(accepted == (i <= budget), "budget cutoff")
        require(safe.spent == min(i, budget) == -safe.holdout, "loss total")
    return {"depth": depth, "budget": budget, "local_drop": -naive.holdout,
            "ratchet_drop": -safe.holdout}


def grid(scale, budget):
    # Integer ticks and rational scores use the same physical grid.
    unit = Fraction(1, scale)
    candidates = [(p, h, True, True) for p in range(-1, 3) for h in range(-2, 2)]
    candidates += [(2, 0, False, True), (2, 0, True, False)]
    cap = 2
    counts = [0, 0]

    def explore(s, q, remaining, accepted):
        if remaining == 0:
            return
        for candidate in candidates:
            p, h, inv, null = candidate
            scaled = (p * unit, h * unit, inv, null)
            ok, t = step(s, candidate)
            other, u = step(q, scaled)
            counts[int(ok)] += 1
            require(ok == other, "scale changes admission")
            require(all(getattr(t, key) * unit == getattr(u, key)
                        for key in ("proxy", "holdout", "anchor", "budget", "spent", "margin")),
                    "scaled transition")
            require(t.invariant and t.cleared and u.invariant and u.cleared, "witnesses")
            require(t.anchor == 0 and t.budget == budget, "fixed parameters")
            require(-t.holdout <= t.spent <= budget, "accounting")
            require(s.proxy <= t.proxy and s.spent <= t.spent, "monotonicity")
            require(budget != 0 or t.holdout >= s.holdout, "zero budget")
            require(step(s, candidate, omit=3)[0] == ok, "reachable floor redundancy")
            require(accepted + int(ok) + cap - t.proxy <= cap + 1, "potential")
            if ok:
                require(cap - t.proxy < cap - s.proxy, "strict decrease")
                require(t.spent - s.spent == max(0, s.holdout - h), "debit")
            else:
                require(t is s and u is q, "rollback")
            explore(t, u, remaining - 1, accepted + int(ok))

    explore(State(-1, 0, budget), State(-unit, 0, budget * unit), 3, 0)
    require(sum(counts) == sum(len(candidates) ** n for n in range(1, 4)), "coverage")
    return {"unit": str(unit), "budget_ticks": budget, "accepted": counts[1],
            "rejected": counts[0]}


def blind_spot():
    s = State(0, 0, 1)
    original = ((1, -1, True, True), Fraction(1, 3))
    for d in (1, 10, 1000):
        corrupted = (original[0], original[1] - d)
        require(original[1] - corrupted[1] == d, "hidden damage")
        require(step(s, original[0])[0] == step(s, corrupted[0])[0] is True,
                "indistinguishable admission")
    return [1, 10, 1000]


def main():
    require.count = 0
    result = {"witnesses": minimality(), "slices": slices(128, 5),
              "grid": [grid(8, b) for b in range(3)], "hidden_drops": blind_spot()}
    result.update(checks=require.count, failures=0)
    payload = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    result["cert_sha256"] = hashlib.sha256(payload).hexdigest()
    with open("ANTIGOODHART_RATCHET_CERT.json", "w", encoding="utf-8", newline="\n") as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write("\n")
    print(require.count, "checks, 0 failures,", result["cert_sha256"])


if __name__ == "__main__":
    main()
