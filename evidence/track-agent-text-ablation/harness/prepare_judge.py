#!/usr/bin/env python3
"""Build blinded judge inputs for one task (procedure fixed in PREREGISTRATION.md, "Judge").

Usage: python3 -I -B prepare_judge.py --runs <runs dir> --task T1|T2 --task-text <TASK_Tx.md>
                                       --template <JUDGE_PROMPT.md> --seed <int> --out <prompt.md> --key <key.json>

Each run directory <runs>/<run_id>/ holds patch.diff and integrity.json; the run's task comes from
<runs>/sessions.tsv. Patches are shown under random ids (P1..Pn, order from --seed). Git blob ids,
session links, commit SHAs and branch names are removed; the key mapping ids to runs is written
separately and never shown to the judge.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re

_SCRUB = [
    (re.compile(r"^index [0-9a-f]{7,40}\.\.[0-9a-f]{7,40}( \d+)?$", re.M), "index <redacted>"),
    (re.compile(r"https://claude\.ai/code/session_[A-Za-z0-9]+"), "<redacted-link>"),
    (re.compile(r"session_[A-Za-z0-9]{20,}"), "<redacted-session>"),
    (re.compile(r"\b[0-9a-f]{40}\b"), "<redacted-sha>"),
    (re.compile(r"\b(?:bayan|claude)/[A-Za-z0-9._/-]+"), "<redacted-branch>"),
]


def scrub(text: str) -> str:
    for rx, rep in _SCRUB:
        text = rx.sub(rep, text)
    return text


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("--runs", "--task", "--task-text", "--template", "--out", "--key"):
        ap.add_argument(a, required=True)
    ap.add_argument("--seed", type=int, required=True)
    a = ap.parse_args()
    runs = []
    with open(os.path.join(a.runs, "sessions.tsv"), encoding="utf-8") as fh:
        for line in fh:
            rid, task, _cond, _sid = line.rstrip("\n").split("\t")
            if task == a.task:
                runs.append(rid)
    runs.sort()
    random.Random(a.seed).shuffle(runs)
    blocks, key = [], {}
    for i, rid in enumerate(runs, 1):
        pid = f"P{i}"
        key[pid] = rid
        d = os.path.join(a.runs, rid)
        patch_path = os.path.join(d, "patch.diff")
        patch = open(patch_path, encoding="utf-8").read() if os.path.exists(patch_path) else ""
        integ = {}
        ip = os.path.join(d, "integrity.json")
        if os.path.exists(ip):
            integ = json.load(open(ip, encoding="utf-8"))
        tail = integ.get("agent_tests_tail") or "(the patch changed no tests/test_*.py module)"
        if not patch.strip():
            patch = "(empty patch: no changes)"
        blocks.append(f"### Patch {pid}\n\n```diff\n{scrub(patch).rstrip()}\n```\n\n"
                      f"Output of the test modules this patch changed, run on the patched tree:\n\n"
                      f"```\n{scrub(tail).rstrip()}\n```\n")
    template = open(a.template, encoding="utf-8").read()
    task_text = open(a.task_text, encoding="utf-8").read().strip()
    prompt = template.replace("{TASK_TEXT}", task_text).replace("{PATCHES}", "\n".join(blocks))
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(prompt)
    with open(a.key, "w", encoding="utf-8") as fh:
        json.dump({"task": a.task, "seed": a.seed, "key": key}, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"{a.out}: {len(runs)} patches, {len(prompt)} chars")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
