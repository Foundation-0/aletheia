#!/usr/bin/env python3
"""
Spec-change gate: a change to `spec/LAWS_AND_GATES.md` or `schemas/*.json` must land together
with a `CHANGELOG.md` entry and an executable regression test under `tests/`.

This replaces the prose rule that CONTRIBUTING.md used to state. CI runs it on pull requests:

  python3 -I -B tests/spec_change_gate.py --base origin/main

Exit 0 when the change set passes (or touches no spec/schema file), 1 when it fails, 2 on a git or
usage error. Zero dependencies, zero bare asserts.

It also prints a non-blocking advisory (a GitHub `::warning::` annotation, exit code unchanged) when
package code under `aletheia/` changes without a `CHANGELOG.md` entry. In the agent-text ablation
(`evidence/track-agent-text-ablation/`) the one instruction line that changed agent behaviour was
"record user-visible changes in CHANGELOG.md"; the check replaces that line. It is advisory because
most code changes on `main` have not carried an entry, so a blocking rule would be a new policy.

Scope note: the old prose also asked for a version bump in the same change. The repository records
spec changes under `## [Unreleased]` and bumps versions at release time (e.g. 7da7c5b), so that
clause is not enforced here.
"""
from __future__ import annotations

import fnmatch
import subprocess
import sys
from collections.abc import Iterable

SPEC_PATTERNS = ("spec/LAWS_AND_GATES.md", "schemas/*.json")


def _is_spec(path: str) -> bool:
    return any(fnmatch.fnmatchcase(path, pat) and "/" not in path[len(pat.split("*")[0]):] for pat in SPEC_PATTERNS)


def evaluate(changed_paths: Iterable[str]) -> dict[str, object]:
    """Return {"passed", "spec_paths", "missing", "advisories"} for a set of changed repo paths."""
    paths = sorted({p.strip() for p in changed_paths if p.strip()})
    spec = [p for p in paths if _is_spec(p)]
    missing: list[str] = []
    if spec:
        if "CHANGELOG.md" not in paths:
            missing.append("CHANGELOG.md entry")
        if not any(p.startswith("tests/") and p.rsplit("/", 1)[-1].startswith("test_") and p.endswith(".py") for p in paths):
            missing.append("regression test under tests/test_*.py")
    advisories: list[str] = []
    code = [p for p in paths if p.startswith("aletheia/") and p.endswith(".py")]
    if code and "CHANGELOG.md" not in paths:
        advisories.append(f"{len(code)} file(s) under aletheia/ changed without a CHANGELOG.md entry under ## [Unreleased]")
    return {"passed": not missing, "spec_paths": spec, "missing": missing, "advisories": advisories}


def _changed_since(base: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or f"git diff failed against {base}")
    return out.stdout.splitlines()


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "--base" or not argv[1]:
        print("usage: spec_change_gate.py --base <git-ref>", file=sys.stderr)
        return 2
    try:
        res = evaluate(_changed_since(argv[1]))
    except (OSError, RuntimeError) as exc:
        print(f"SPEC_CHANGE_GATE_ERROR: {exc}", file=sys.stderr)
        return 2
    for note in res["advisories"]:
        print(f"::warning title=changelog::{note}")
    if res["passed"]:
        print(f"spec-change gate: PASS ({len(res['spec_paths'])} spec/schema file(s) changed)")
        return 0
    print(f"spec-change gate: FAIL: {', '.join(res['spec_paths'])} changed without {' and '.join(res['missing'])}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
