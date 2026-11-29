#!/usr/bin/env python3
"""Run both test files in this folder; exit 0 only if both pass."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    worst = 0
    for name in ("test_imprint.py", "test_records.py"):
        flags = ["-I", "-B"] + (["-O"] if sys.flags.optimize else [])
        code = subprocess.run([sys.executable, *flags, str(HERE / name)], check=False).returncode
        worst = max(worst, abs(code))
    return 1 if worst else 0


if __name__ == "__main__":
    raise SystemExit(main())
