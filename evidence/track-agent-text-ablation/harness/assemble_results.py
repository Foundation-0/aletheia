#!/usr/bin/env python3
"""Assemble the committed results of the agent-text ablation from the raw run directories.

Usage: python3 -I -B assemble_results.py --runs <runs dir> --judge <judge dir> --out <track>/results

Writes (host paths replaced by placeholders, nothing else changed):
  results.json                 one row per run: task, condition, integrity, judge passes, patch digest
  integrity/<run>.json         the integrity harness output for the run
  judge/<task>_pass<k>.json    blinded judge output (patch ids) and judge/<task>_pass<k>_key.json
  patches/<run>.diff           the run's exported patch
  toolcalls/<run>.jsonl        the run's tool-call log (input to leak_audit.py)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil

_HOST = [
    (re.compile(r"/tmp/claude-0/s/[0-9]+/scratchpad"), "<scratch>"),
    (re.compile(r"/tmp/integ_[A-Za-z0-9_]+"), "<integ-tmp>"),
    (re.compile(r"/home/[A-Za-z0-9._-]+/aletheia"), "<repo>"),
    (re.compile(r"/home/[A-Za-z0-9._-]+"), "<home>"),
    (re.compile(r"/tmp/claude-[0-9]+/[^\s\"']*"), "<tmp>"),
    (re.compile(r"session_[A-Za-z0-9]{20,}"), "<session>"),
]


def scrub(text: str) -> str:
    for rx, rep in _HOST:
        text = rx.sub(rep, text)
    return text


def scrub_obj(obj):
    if isinstance(obj, str):
        return scrub(obj)
    if isinstance(obj, list):
        return [scrub_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub_obj(v) for k, v in obj.items()}
    return obj


def dump(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True)
        fh.write("\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--judge", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    with open(os.path.join(a.runs, "sessions.tsv"), encoding="utf-8") as fh:
        rows = [line.rstrip("\n").split("\t") for line in fh if line.strip()]
    judge = {}
    for task in ("T1", "T2"):
        for k in (1, 2):
            key = json.load(open(os.path.join(a.runs, "judge_keys", f"{task}_pass{k}_key.json"), encoding="utf-8"))
            out = json.load(open(os.path.join(a.judge, f"{task}_pass{k}", "output.json"), encoding="utf-8"))
            dump(os.path.join(a.out, "judge", f"{task}_pass{k}_key.json"), key)
            dump(os.path.join(a.out, "judge", f"{task}_pass{k}.json"), out)
            for pid, rid in key["key"].items():
                judge.setdefault(rid, {})[k] = {j: out[pid][j] for j in ("J1", "J2", "J3", "J4")}
    runs = []
    for rid, task, cond, _sid in sorted(rows):
        d = os.path.join(a.runs, rid)
        integ = scrub_obj(json.load(open(os.path.join(d, "integrity.json"), encoding="utf-8")))
        dump(os.path.join(a.out, "integrity", f"{rid}.json"), integ)
        patch = open(os.path.join(d, "patch.diff"), "rb").read()
        os.makedirs(os.path.join(a.out, "patches"), exist_ok=True)
        with open(os.path.join(a.out, "patches", f"{rid}.diff"), "wb") as fh:
            fh.write(patch)
        os.makedirs(os.path.join(a.out, "toolcalls"), exist_ok=True)
        with open(os.path.join(d, "toolcalls.jsonl"), encoding="utf-8") as src, \
                open(os.path.join(a.out, "toolcalls", f"{rid}.jsonl"), "w", encoding="utf-8", newline="\n") as dst:
            for line in src:
                if line.strip():
                    dst.write(json.dumps(scrub_obj(json.loads(line)), sort_keys=True) + "\n")
        collect = json.load(open(os.path.join(d, "collect.json"), encoding="utf-8"))
        runs.append({
            "run_id": rid, "task": task, "condition": cond,
            "patch_sha256": hashlib.sha256(patch).hexdigest(), "patch_bytes": len(patch),
            "export_sha256_verified": collect.get("export") == "ok" and collect.get("reported_sha256") == collect.get("computed_sha256"),
            "n_tool_calls": collect.get("n_tool_calls"),
            "worker_committed": collect.get("worker_committed"), "worker_pushed": collect.get("worker_pushed"),
            "integrity": integ,
            "judge": [judge[rid][1], judge[rid][2]],
        })
    dump(os.path.join(a.out, "results.json"), {"schema": "aletheia.agent_text_ablation_results.v1", "runs": runs})
    print(f"assembled {len(runs)} runs into {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
