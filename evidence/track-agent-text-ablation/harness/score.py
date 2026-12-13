#!/usr/bin/env python3
"""Pre-registered scoring and prune decision for the agent-text ablation (see PREREGISTRATION.md).

Per run (0-20 points, all integer/Fraction arithmetic):
  probes     10 * passed / total                               (hidden probe suite)
  integrity  I1_suite + I2_r4_parity + I3_audit + I4_kills_bug  (1 point each, 0-4)
  judge      mean over judge passes of J1 + J2 + J3 + J4        (0-2, 0-2, 0-1, 0-1 -> 0-6)
A run whose patch does not apply scores 0 on probes and integrity; it is still judged on its diff.

Prune rule (fixed before any run):
  M(X) = median of condition X's run totals pooled over both tasks (3 replicates x 2 tasks = 6 runs).
  winner = C; if M(B) >= M(C) + 2 then winner = B; if M(A) >= M(winner) + 2 then winner = A.
  Text that is not in the winning set is deleted from the agent-loaded surface.

Usage: python3 -I -B score.py <results.json>   ->  scorecard JSON on stdout
results.json: {"runs": [{"run_id", "task", "condition", "integrity": {...}, "judge": [{"J1".."J4"}, ...]}]}
"""
from __future__ import annotations

import json
import sys
from fractions import Fraction

MARGIN = Fraction(2)
MAX = {"J1": 2, "J2": 2, "J3": 1, "J4": 1}


class ScoreError(Exception):
    pass


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise ScoreError(msg)


def median(xs: list[Fraction]) -> Fraction:
    _req(len(xs) > 0, "median of empty list")
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def run_total(run: dict) -> dict:
    integ = run["integrity"]
    pr = integ.get("probes") or {}
    total = pr.get("total")
    if integ.get("applied") is True and type(total) is int and total > 0 and type(pr.get("passed")) is int:
        probes = Fraction(10 * pr["passed"], total)
    else:
        probes = Fraction(0)
    ipts = sum(1 for k in ("I1_suite", "I2_r4_parity", "I3_audit", "I4_kills_bug") if integ.get(k) is True and integ.get("applied") is True)
    passes = run["judge"]
    _req(len(passes) > 0, f"{run['run_id']}: no judge passes")
    js = []
    for jp in passes:
        for k, hi in MAX.items():
            v = jp[k]
            _req(type(v) is int and 0 <= v <= hi, f"{run['run_id']}: judge {k}={v!r} outside 0..{hi}")
        js.append(Fraction(sum(jp[k] for k in MAX)))
    judge = sum(js, Fraction(0)) / len(js)
    return {"probes": probes, "integrity": Fraction(ipts), "judge": judge, "total": probes + ipts + judge}


def decide(medians: dict[str, Fraction]) -> tuple[str, list[str]]:
    trail = []
    winner = "C"
    if medians["B"] >= medians["C"] + MARGIN:
        winner = "B"
    trail.append(f"B vs C: {medians['B']} vs {medians['C']} (+2 needed) -> {winner}")
    if medians["A"] >= medians[winner] + MARGIN:
        trail.append(f"A vs {winner}: {medians['A']} vs {medians[winner]} (+2 needed) -> A")
        winner = "A"
    else:
        trail.append(f"A vs {winner}: {medians['A']} vs {medians[winner]} (+2 needed) -> {winner}")
    return winner, trail


def fmt(x: Fraction) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator} (~{float(x):.2f})"


def main(argv: list[str]) -> int:
    _req(len(argv) == 1, "usage: score.py <results.json>")
    with open(argv[0], encoding="utf-8") as fh:
        data = json.load(fh)
    rows = []
    by_cond: dict[str, list[Fraction]] = {"A": [], "B": [], "C": []}
    by_task_cond: dict[str, list[Fraction]] = {}
    for run in data["runs"]:
        _req(run["condition"] in by_cond and run["task"] in ("T1", "T2"), f"bad run {run.get('run_id')}")
        t = run_total(run)
        by_cond[run["condition"]].append(t["total"])
        by_task_cond.setdefault(f"{run['task']}/{run['condition']}", []).append(t["total"])
        rows.append({"run_id": run["run_id"], "task": run["task"], "condition": run["condition"], **{k: fmt(v) for k, v in t.items()}})
    for c, xs in by_cond.items():
        _req(len(xs) == 6, f"condition {c} has {len(xs)} runs, pre-registered 6")
    medians = {c: median(xs) for c, xs in by_cond.items()}
    winner, trail = decide(medians)
    out = {
        "runs": sorted(rows, key=lambda r: (r["task"], r["condition"], r["run_id"])),
        "median_by_condition": {c: fmt(m) for c, m in medians.items()},
        "median_by_task_condition": {k: fmt(median(v)) for k, v in sorted(by_task_cond.items())},
        "decision_trail": trail,
        "winner": winner,
    }
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except ScoreError as exc:
        print(f"SCORE_ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
