#!/usr/bin/env python3
"""
Run every evidence track's own tests and certificate audits (CI job `evidence-tracks`).

`tests/run_all.py` only discovers `tests/test_*.py`; the tracks under `evidence/` ship their
own. For each track this runs, from inside the track directory and in this order:
  1. every `test_*.py` in the three R4 modes (-I -B, -I -O -B, -I -B -W error)
  2. `<the one *_audit.py> --check <cert>` for every `*_certificate.json`

Different tracks run in parallel. Steps of one track never overlap, because they share a
directory. A failing step does not stop the others: every failure is listed at the end.

  python3 -I -B tests/run_evidence_tracks.py [--jobs N] [track-name ...]

Zero external dependencies (Python 3 stdlib only). Exit status is 0 only if every step passed.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
R4_MODES = (("-I", "-B"), ("-I", "-O", "-B"), ("-I", "-B", "-W", "error"))

Step = tuple[str, list[str]]


def plan_track(track: Path) -> list[Step]:
    """Ordered (label, argv) steps for one track; empty if it ships neither tests nor certificates."""
    steps: list[Step] = []
    for test in sorted(track.glob("test_*.py")):
        for flags in R4_MODES:
            label = f"{track.name}/{test.name} (python3 {' '.join(flags)})"
            steps.append((label, [sys.executable, *flags, test.name]))
    certs = sorted(track.glob("*_certificate.json"))
    if certs:
        audits = sorted(track.glob("*_audit.py"))
        if len(audits) != 1:
            raise SystemExit(f"expected exactly one *_audit.py in {track}, found {len(audits)}")
        for cert in certs:
            label = f"{track.name}/{audits[0].name} --check {cert.name}"
            steps.append((label, [sys.executable, "-I", "-B", audits[0].name, "--check", cert.name]))
    return steps


def run_track(track: Path, steps: list[Step]) -> tuple[str, float, list[str]]:
    """Run one track's steps in order; return (log text, seconds, labels of failed steps)."""
    log: list[str] = []
    failed: list[str] = []
    # Some audits refuse a $PWD that disagrees with the real working directory; `cwd=` alone leaves it stale.
    env = {**os.environ, "PWD": str(track)}
    t_track = time.monotonic()
    for label, argv in steps:
        t_step = time.monotonic()
        proc = subprocess.run(
            argv,
            cwd=track,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        verdict = "ok" if proc.returncode == 0 else f"FAILED rc={proc.returncode}"
        log.append(f"== {label}: {verdict} in {time.monotonic() - t_step:.1f}s\n")
        log.append(proc.stdout.decode("utf-8", errors="replace"))
        if proc.returncode != 0:
            failed.append(f"{label}: {verdict}")
    return "".join(log), time.monotonic() - t_track, failed


def main() -> None:
    ap = argparse.ArgumentParser(description="Run every evidence track's tests and certificate audits.")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="tracks to run at once (default: CPU count)")
    ap.add_argument("tracks", nargs="*", help="track directory names under evidence/ (default: all)")
    args = ap.parse_args()
    if args.jobs < 1:
        raise SystemExit(f"--jobs must be >= 1, got {args.jobs}")

    evidence = ROOT / "evidence"
    names = args.tracks or sorted(p.name for p in evidence.iterdir() if p.is_dir())
    plans: dict[Path, list[Step]] = {}
    for name in names:
        track = evidence / name
        if not track.is_dir():
            raise SystemExit(f"no such evidence track: {name}")
        steps = plan_track(track)
        if steps:
            plans[track] = steps
        elif args.tracks:
            raise SystemExit(f"evidence track has no tests or certificates: {name}")
    if not any(any(track.glob("test_*.py")) for track in plans):
        raise SystemExit("no evidence-track tests found")

    failures: list[str] = []
    seconds: list[tuple[float, str]] = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run_track, track, steps): track for track, steps in plans.items()}
        for fut in as_completed(futures):
            log, took, failed = fut.result()
            sys.stdout.write(log)
            sys.stdout.flush()
            seconds.append((took, futures[fut].name))
            failures.extend(failed)

    n_steps = sum(len(steps) for steps in plans.values())
    print(f"\nslowest tracks: {', '.join(f'{name} {took:.0f}s' for took, name in sorted(seconds, reverse=True)[:5])}")
    if failures:
        print(f"{len(failures)} of {n_steps} steps FAILED:")
        for line in sorted(failures):
            print(f"  {line}")
        raise SystemExit(1)
    print(f"all {n_steps} steps passed across {len(plans)} tracks")


if __name__ == "__main__":
    main()
