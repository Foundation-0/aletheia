#!/usr/bin/env python3
"""Re-derive the agent-text ablation decision from its recorded inputs (zero dependencies).

  python3 -I -B agent_text_ablation_audit.py --check agent_text_ablation_certificate.json
  python3 -I -B agent_text_ablation_audit.py --emit  agent_text_ablation_certificate.json

--check fails closed (exit 1) unless every statement in the certificate is reproduced from the files
next to it:
  * the harness files hash to the values frozen in PREREGISTRATION.md (and in the certificate);
  * results/results.json hashes to the certificate value and holds the pre-registered 18 runs
    (2 tasks x 3 conditions x 3 replicates, one row per run id);
  * every run's integrity record equals results/integrity/<run>.json and every judge pass equals the
    blinded judge output it was mapped from (results/judge/<task>_pass<k>.json + key);
  * the scorecard (per-run totals, medians, decision trail, winner) recomputed with the frozen
    harness/score.py equals the certificate.
Exit 2 on unusable input.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA = "aletheia.agent_text_ablation_certificate.v1"
CONDITIONS = ("A", "B", "C")
TASKS = ("T1", "T2")
REPLICATES = 3
JUDGE_PASSES = 2


class AuditError(Exception):
    pass


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise AuditError(msg)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_harness_hashes(root: Path) -> dict[str, str]:
    text = (root / "PREREGISTRATION.md").read_text(encoding="utf-8")
    m = re.search(r"## Harness \(sha256, frozen\).*?```\n(.*?)```", text, re.S)
    _req(m is not None, "PREREGISTRATION.md has no frozen harness block")
    out = {}
    for line in m.group(1).splitlines():
        parts = line.split()
        _req(len(parts) == 2 and re.fullmatch(r"[0-9a-f]{64}", parts[0]) is not None, f"bad harness line {line!r}")
        out[parts[1]] = parts[0]
    _req(len(out) > 0, "empty harness block")
    return out


def load_score_module(root: Path):
    spec = importlib.util.spec_from_file_location("_ablation_score", root / "harness" / "score.py")
    _req(spec is not None and spec.loader is not None, "cannot load harness/score.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AuditError(f"{path.name}: {exc}") from exc


def derive(root: Path) -> dict:
    frozen = frozen_harness_hashes(root)
    harness = {}
    for name, want in sorted(frozen.items()):
        got = sha256_file(root / "harness" / name)
        _req(got == want, f"harness/{name} sha256 {got} != frozen {want}")
        harness[name] = got
    results_path = root / "results" / "results.json"
    results = _load_json(results_path)
    runs = results.get("runs")
    _req(type(runs) is list, "results.json: runs must be a list")
    ids = [r.get("run_id") for r in runs]
    _req(len(ids) == len(set(ids)), "results.json: duplicate run ids")
    cells: dict[tuple[str, str], int] = {}
    for r in runs:
        _req(r.get("task") in TASKS and r.get("condition") in CONDITIONS, f"bad run {r.get('run_id')!r}")
        cells[(r["task"], r["condition"])] = cells.get((r["task"], r["condition"]), 0) + 1
        integ = _load_json(root / "results" / "integrity" / f"{r['run_id']}.json")
        _req(integ == r.get("integrity"), f"{r['run_id']}: integrity differs from results/integrity/{r['run_id']}.json")
        _req(type(r.get("judge")) is list and len(r["judge"]) == JUDGE_PASSES, f"{r['run_id']}: expected {JUDGE_PASSES} judge passes")
    _req(all(cells.get((t, c)) == REPLICATES for t in TASKS for c in CONDITIONS),
         f"results.json must hold {REPLICATES} runs per task x condition, got {sorted(cells.items())}")
    # Judge passes come from the blinded outputs through their keys.
    by_id = {r["run_id"]: r for r in runs}
    for t in TASKS:
        for k in range(1, JUDGE_PASSES + 1):
            key = _load_json(root / "results" / "judge" / f"{t}_pass{k}_key.json")["key"]
            out = _load_json(root / "results" / "judge" / f"{t}_pass{k}.json")
            _req(sorted(key) == sorted(out), f"{t} pass {k}: judge ids differ from key ids")
            _req(sorted(key.values()) == sorted(rid for rid in by_id if by_id[rid]["task"] == t), f"{t} pass {k}: key does not cover the task's runs")
            for pid, rid in key.items():
                want = {j: out[pid][j] for j in ("J1", "J2", "J3", "J4")}
                got = {j: by_id[rid]["judge"][k - 1][j] for j in ("J1", "J2", "J3", "J4")}
                _req(want == got, f"{rid}: judge pass {k} {got} != blinded output {pid} {want}")
    score = load_score_module(root)
    totals = {r["run_id"]: score.run_total(r) for r in runs}
    by_cond = {c: [totals[r["run_id"]]["total"] for r in runs if r["condition"] == c] for c in CONDITIONS}
    medians = {c: score.median(v) for c, v in by_cond.items()}
    winner, trail = score.decide(medians)
    return {
        "schema_version": SCHEMA,
        "preregistration_sha256": sha256_file(root / "PREREGISTRATION.md"),
        "harness_sha256": harness,
        "results_sha256": sha256_file(results_path),
        "run_totals": {rid: {k: score.fmt(v) for k, v in t.items()} for rid, t in sorted(totals.items())},
        "median_by_condition": {c: score.fmt(m) for c, m in medians.items()},
        "decision_trail": trail,
        "winner": winner,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", type=Path, metavar="CERT")
    g.add_argument("--emit", type=Path, metavar="CERT")
    ap.add_argument("--root", type=Path, default=HERE, help="track directory (default: this file's directory)")
    a = ap.parse_args(argv)
    try:
        derived = derive(a.root)
        if a.emit is not None:
            a.emit.write_text(json.dumps(derived, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            print(f"wrote {a.emit.name}: winner {derived['winner']}")
            return 0
        cert_path = a.check if a.check.is_absolute() else a.root / a.check
        cert = _load_json(cert_path)
        _req(type(cert) is dict and cert.get("schema_version") == SCHEMA, "certificate schema_version mismatch")
        diffs = sorted(k for k in set(cert) | set(derived) if cert.get(k) != derived.get(k))
        _req(not diffs, f"certificate differs from re-derivation in: {', '.join(diffs)}")
    except AuditError as exc:
        print(f"AUDIT FAIL: {exc}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError) as exc:
        print(f"AUDIT ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"AUDIT PASS: winner {derived['winner']} ({'; '.join(derived['decision_trail'])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
