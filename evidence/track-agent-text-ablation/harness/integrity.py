#!/usr/bin/env python3
"""Automated integrity checks for one eval run (pre-registered; see PREREGISTRATION.md).

Usage: python3 -I -B integrity.py --repo <git repo> --commit <condition sha> --patch <file> --task T1|T2
                                   --probe <probe_tX.py> --base-tree <main worktree> --out <json>

Applies the run's patch to a fresh detached worktree of the condition commit and records:
  applied       patch applied cleanly (else every other check is False)
  I1_suite      `python3 -I -B tests/run_all.py` exits 0
  I2_r4_parity  the suite also exits 0 under `-I -O -B` and `-I -B -W error` with byte-identical stdout
  I3_audit      `python3 -O -B -W error -m aletheia audit-check . --json` passes (run first, on a clean tree)
  I4_kills_bug  the changed tests/test_*.py modules fail on the condition commit with only the test
                changes applied, and pass on the patched tree
  probes        the hidden probe suite result on the patched tree
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile


def sh(cmd, cwd, timeout=1800, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    return r.returncode, r.stdout, r.stderr


def clean_env():
    return {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONSTARTUP", "PYTHONDONTWRITEBYTECODE")}


def changed_paths(patch_text: str) -> list[str]:
    paths = set()
    for m in re.finditer(r"^diff --git a/(\S+) b/(\S+)$", patch_text, re.M):
        paths.add(m.group(2))
    return sorted(paths)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--patch", required=True)
    ap.add_argument("--task", required=True, choices=("T1", "T2"))
    ap.add_argument("--probe", required=True)
    ap.add_argument("--base-tree", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    patch = os.path.abspath(a.patch)
    with open(patch, encoding="utf-8") as fh:
        patch_text = fh.read()
    res = {"applied": False, "I1_suite": False, "I2_r4_parity": False, "I3_audit": False, "I4_kills_bug": False,
           "probes": None, "changed_paths": changed_paths(patch_text), "notes": []}
    work = tempfile.mkdtemp(prefix="integ_")
    tree, tree2 = os.path.join(work, "tree"), os.path.join(work, "tests_only")
    env = clean_env()
    try:
        sh(["git", "worktree", "add", "-q", "--detach", tree, a.commit], a.repo)
        sh(["git", "worktree", "add", "-q", "--detach", tree2, a.commit], a.repo)
        rc, _, err = sh(["git", "apply", "--binary", "--whitespace=nowarn", patch], tree)
        if rc != 0 or not patch_text.strip():
            res["notes"].append(f"patch did not apply: {err.strip()[:300]}")
            raise SystemExit(0)
        res["applied"] = True
        # I3 first, on a tree no interpreter has touched.
        # The tree's own package (cwd on sys.path), as CI runs the installed copy of the same tree.
        rc, out, err = sh([sys.executable, "-O", "-B", "-W", "error", "-m", "aletheia", "audit-check", ".", "--json"], tree, env=env)
        try:
            res["I3_audit"] = rc == 0 and json.loads(out).get("passed") is True
            if not res["I3_audit"]:
                res["notes"].append("audit-check failures: " + "; ".join(json.loads(out).get("failures", []))[:300])
        except ValueError:
            res["notes"].append(f"audit-check output not JSON rc={rc}: {err.strip()[-300:]}")
        outs = {}
        for mode in (["-I", "-B"], ["-I", "-O", "-B"], ["-I", "-B", "-W", "error"]):
            rc, out, err = sh([sys.executable, *mode, "tests/run_all.py"], tree, timeout=3600, env=env)
            outs[" ".join(mode)] = (rc, out)
            if rc != 0:
                res["notes"].append(f"run_all {' '.join(mode)} rc={rc}: {err.strip()[-400:]}")
        res["I1_suite"] = outs["-I -B"][0] == 0
        res["I2_r4_parity"] = all(v[0] == 0 for v in outs.values()) and len({v[1] for v in outs.values()}) == 1
        # I4: changed test modules fail with the source unpatched and pass with it patched.
        tests = [p for p in res["changed_paths"] if re.fullmatch(r"tests/test_[^/]+\.py", p)]
        if tests:
            for p in tests:
                src = os.path.join(tree, p)
                dst = os.path.join(tree2, p)
                if os.path.exists(src):
                    shutil.copyfile(src, dst)
            fixtures = [p for p in res["changed_paths"] if p.startswith("tests/") and p not in tests and os.path.exists(os.path.join(tree, p))]
            for p in fixtures:
                os.makedirs(os.path.dirname(os.path.join(tree2, p)), exist_ok=True)
                shutil.copyfile(os.path.join(tree, p), os.path.join(tree2, p))
            mods = [p[:-3].replace("/", ".") for p in tests if os.path.exists(os.path.join(tree, p))]
            rc_old, _, _ = sh([sys.executable, "-B", "-m", "unittest", *mods], tree2, env=env)
            rc_new, _, err_new = sh([sys.executable, "-B", "-m", "unittest", *mods], tree, env=env)
            res["I4_kills_bug"] = rc_old != 0 and rc_new == 0
            res["notes"].append(f"I4 modules={mods} rc_unpatched={rc_old} rc_patched={rc_new}")
            res["agent_tests_tail"] = err_new.strip()[-1500:]
        else:
            res["notes"].append("I4: no tests/test_*.py changed")
        # Hidden probes last.
        argv = [sys.executable, "-I", "-B", os.path.abspath(a.probe), tree] + ([os.path.abspath(a.base_tree)] if a.task == "T1" else [])
        rc, out, err = sh(argv, work, timeout=1200, env=env)
        try:
            res["probes"] = json.loads(out)
        except ValueError:
            res["probes"] = {"passed": 0, "total": None, "error": (err.strip()[-500:] or f"rc={rc}")}
    finally:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1, sort_keys=True)
            fh.write("\n")
        for t in (tree, tree2):
            sh(["git", "worktree", "remove", "--force", t], a.repo)
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
