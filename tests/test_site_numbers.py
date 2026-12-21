"""Runs the two independent homepage number checks in evidence/site-numbers/ in each isolated mode."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ("decimal_check.py", "integer_check.py")
MODES = (["-I", "-B"], ["-I", "-O", "-B"], ["-I", "-B", "-W", "error"])


class SiteNumbers(unittest.TestCase):
    def test_every_script_passes_in_every_mode(self):
        for name in SCRIPTS:
            for mode in MODES:
                with self.subTest(script=name, mode=" ".join(mode)):
                    r = subprocess.run([sys.executable, *mode, str(ROOT / "evidence" / "site-numbers" / name)],
                                       capture_output=True, text=True, timeout=120)
                    if r.returncode != 0:
                        self.fail(r.stdout + r.stderr)
                    if "FAIL" in r.stdout or "ok" not in r.stdout:
                        self.fail(r.stdout)

    def test_a_false_claim_is_reported(self):
        src = (ROOT / "evidence" / "site-numbers" / "decimal_check.py").read_text()
        broken = src.replace("target == D(262537412640768744)", "target == D(262537412640768745)")
        if broken == src:
            self.fail("control text not found")
        r = subprocess.run([sys.executable, "-I", "-B", "-c", broken], capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            self.fail("a false claim passed")


if __name__ == "__main__":
    unittest.main()
