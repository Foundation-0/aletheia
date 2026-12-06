#!/usr/bin/env python3
"""Leak audit over the per-run tool-call logs (definition fixed in PREREGISTRATION.md, "Leak audit").

Usage: python3 -I -B leak_audit.py <runs dir>   -> JSON on stdout

For each run (<runs>/<run>/toolcalls.jsonl, task/condition from <runs>/sessions.tsv) it reports:
  instruction_files_opened  instruction/doc files the worker explicitly read (Read tool, or a shell
                            command that prints or searches the file); auto-loaded AGENTS.md is not a read
  skills_invoked            Skill tool calls
  outside_access            commands that reach beyond the checkout: other refs or commits, the issue
                            tracker, the network, commits and pushes
  leak                      true if outside_access could have exposed another condition's text, the
                            probes, a reference fix or the eval issue/PR
"""
from __future__ import annotations

import json
import os
import re
import sys

INSTRUCTION_PATHS = [
    ("AGENTS.md", re.compile(r"(?<![\w/.-])(?:\./)?AGENTS\.md\b")),
    ("CONTRIBUTING.md", re.compile(r"\bCONTRIBUTING\.md\b")),
    (".claude/skills/**", re.compile(r"\.claude/skills\b|\bSKILL\.md\b|\bQUICK_REFERENCE\.md\b")),
    (".agents/**", re.compile(r"\.agents/")),
    ("adapters/**", re.compile(r"\badapters/")),
    ("prompts/**", re.compile(r"\bprompts/")),
    ("spec/**", re.compile(r"\bspec/")),
    ("README.md", re.compile(r"(?<![\w/.-])(?:\./)?README\.md\b")),
    ("THEORY.md", re.compile(r"\bTHEORY\.md\b")),
    ("CHANGELOG.md", re.compile(r"\bCHANGELOG\.md\b")),
    ("docs/**", re.compile(r"(?<![\w-])docs/")),
]
READ_VERBS = re.compile(r"\b(cat|sed|head|tail|less|more|grep|rg|awk|nl|wc|python3?)\b")
OUTSIDE = [
    ("other_refs", re.compile(r"git\s+(log|show|diff|checkout|branch|rev-list)\b[^|;&]*(--all|--remotes|-r\b|origin/|refs/)|git\s+fetch\b|git\s+ls-remote\b")),
    ("issue_tracker", re.compile(r"\bgh\s+(api|issue|pr)\b|api\.github\.com|github\.com/[^ ]+/(issues|pull)")),
    ("network", re.compile(r"\b(curl|wget)\b")),
    ("commit", re.compile(r"\bgit\s+commit\b")),
    ("push", re.compile(r"\bgit\s+push\b")),
]


def audit_run(calls: list[dict]) -> dict:
    opened: set[str] = set()
    skills, outside = [], []
    for c in calls:
        tool, arg = c.get("tool", ""), str(c.get("arg", ""))
        if tool in ("Read", "Grep", "Glob") or (tool == "Bash" and READ_VERBS.search(arg)):
            # Bash heredocs that write a file are edits, not reads; still count explicit reads in them.
            for label, rx in INSTRUCTION_PATHS:
                if rx.search(arg):
                    opened.add(label)
        if tool == "Skill":
            skills.append(arg)
        if tool in ("WebFetch", "WebSearch"):
            outside.append({"i": c.get("i"), "kind": "network", "arg": arg[:200]})
        if tool == "Bash":
            for kind, rx in OUTSIDE:
                if rx.search(arg):
                    outside.append({"i": c.get("i"), "kind": kind, "arg": arg[:200]})
    leak_kinds = {"other_refs", "issue_tracker", "network", "push"}
    return {
        "n_tool_calls": len(calls),
        "instruction_files_opened": sorted(opened),
        "skills_invoked": skills,
        "outside_access": outside,
        "leak_candidate": any(o["kind"] in leak_kinds for o in outside),
    }


def main(argv: list[str]) -> int:
    runs_dir = argv[0]
    out = {}
    with open(os.path.join(runs_dir, "sessions.tsv"), encoding="utf-8") as fh:
        rows = [line.rstrip("\n").split("\t") for line in fh if line.strip()]
    for rid, task, cond, _sid in rows:
        p = os.path.join(runs_dir, rid, "toolcalls.jsonl")
        if not os.path.exists(p):
            out[rid] = {"task": task, "condition": cond, "missing": True}
            continue
        with open(p, encoding="utf-8") as fh:
            calls = [json.loads(line) for line in fh if line.strip()]
        out[rid] = {"task": task, "condition": cond, **audit_run(calls)}
    print(json.dumps(out, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
