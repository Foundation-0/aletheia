"""Planted-fault test for the transitive layer. Needs a Lean toolchain with con-leche (4.37 or later).

  python3 -I -B test_claims_lock_transitive.py --lean-bin DIR [--claims-lock-src DIR]

With `--claims-lock-src` (the directory that holds the `aletheia` package) each case also goes
through the source-text `claims-lock`, so the table shows what each layer sees.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import claims_lock_transitive as tl  # noqa: E402

BASE = "namespace Base\ndef step : Nat := 1\nend Base\n"
DEP = """import Base
namespace Dep
def bound : Nat := Base.step + 3
def small (n : Nat) : Prop := n < bound
structure Pt where
  x : Nat
  y : Nat
instance : LE Pt := ⟨fun a b => a.x ≤ b.x ∧ a.y ≤ b.y⟩
infix:50 " ≼ " => Nat.le
structure Good (n : Nat) : Prop where
  pos : 0 < n
  low : n < 10
theorem helper : 0 < 7 := by decide
def unused : Nat := 0
end Dep
"""
CLAIMS = """import Dep
open Dep
namespace Claims
theorem three_small : small 3 := by unfold small bound Base.step; decide
theorem refl_le (p : Pt) : p ≤ p := ⟨Nat.le_refl _, Nat.le_refl _⟩
theorem two_pre : 2 ≼ 2 := Nat.le_refl 2
theorem seven_good : Good 7 := by constructor <;> first | exact helper | decide
end Claims
"""
CHALLENGE = """import Dep
open Dep
namespace Claims
theorem three_small : small 3 := sorry
theorem refl_le (p : Pt) : p ≤ p := sorry
theorem two_pre : 2 ≼ 2 := sorry
theorem seven_good : Good 7 := sorry
end Claims
"""
NAMES = ["Claims.three_small", "Claims.refl_le", "Claims.two_pre", "Claims.seven_good"]
UNCHECKED = """import Lean
import Dep
open Dep Lean Elab Tactic
elab "bogus" : tactic => do (← getMainGoal).assign (mkConst ``True.intro)
"""

# name: (file, old, new, codes of the digest lock, codes of con-leche compare, codes of the text lock)
D, S, A = ["DEFINITION_CHANGED"], ["STATEMENT_CHANGED"], ["AXIOM_NOT_ALLOWED"]
NO, NJ = ["COMPARE_REFUSED"], ["COMPARE_NOT_JUSTIFIED"]
CASES = {
    # Must be accepted.
    "same": ("", "", "", [], [], []),
    "proof_changed": ("Claims", "by unfold small bound Base.step; decide", "show 3 < 4 from by decide", [], [], []),
    "bound_variable_renamed": ("Dep", "small (n : Nat) : Prop := n <", "small (k : Nat) : Prop := k <", [], [], []),
    "comment_added": ("Dep", "def bound", "/-- The bound. -/\ndef bound", [], [], []),
    "unused_definition_changed": ("Dep", "unused : Nat := 0", "unused : Nat := 1", [], [], []),
    # The meaning moved outside the scanned tree. The claim's own text is untouched.
    "helper_value": ("Dep", "Base.step + 3", "Base.step + 4", D, NO, []),
    "helper_two_modules_down": ("Base", "step : Nat := 1", "step : Nat := 2", D, NO, []),
    "instance": ("Dep", "a.y ≤ b.y", "a.y ≤ a.y", D, NO, []),
    "notation": ("Dep", "=> Nat.le", "=> fun a b => Nat.le b a", S, NO, []),
    "structure_field_dropped": ("Dep", "  low : n < 10\n", "", D, NO, []),
    # Same value, other definition: refused on purpose, a person decides.
    "definitionally_equal": ("Dep", "Base.step + 3", "3 + Base.step", D, NO, []),
    # Faults inside the tree.
    "weakened_to_true": ("Claims", "small 3 := by unfold small bound Base.step; decide", "True := trivial", D + S + ["TOOLCHAIN_DEFINITION_CHANGED"], NO, ["STATEMENT_DRIFT"]),
    "sorry_in_dependency": ("Dep", "0 < 7 := by decide", "0 < 7 := sorry", A, NO, []),
    "axiom_in_dependency": ("Dep", "theorem helper : 0 < 7 := by decide", "axiom helper : 0 < 7", A, NO, []),
    # Not a job for a digest: the proof is wrong and only a kernel notices.
    "unchecked_proof": ("Claims", "Nat.le_refl 2", "set_option debug.skipKernelTC true in by bogus", [], NO, None),
}

FAILED: list[str] = []


def check(ok: bool, what: str) -> None:
    if not ok:
        FAILED.append(what)


def run(command: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=300)


class Bench:
    def __init__(self, root: Path, lean_bin: Path, package: str | None):
        self.root, self.bin = root, lean_bin
        self.claims_lock = None
        if package:
            sys.path.insert(0, package)
            self.claims_lock = importlib.import_module("aletheia.claims_lock")

    def build(self, name: str, files: dict[str, str], *, digest: bool = True) -> tuple[dict | None, Path]:
        """Compiles one project: `Claims` in the scanned tree, `Base` and `Dep` as an installed package."""
        tree = self.root / name
        package = tree / ".lake" / "packages" / "dep"
        package.mkdir(parents=True)
        path = f"{package}:{tree}"
        env = dict(os.environ, LEAN_PATH=path, PATH=f"{self.bin}:{os.environ['PATH']}")
        for module in ("Base", "Dep", "Claims"):
            home = tree if module == "Claims" else package
            (home / f"{module}.lean").write_text(files[module], encoding="utf-8")
            ran = run([str(self.bin / "lean"), "-o", str(home / f"{module}.olean"), str(home / f"{module}.lean")], home, env)
            if ran.returncode != 0:
                raise RuntimeError(f"{name}/{module}: {ran.stdout}{ran.stderr}")
        dump = tree / "export.ndjson"
        ran = run([str(self.bin / "leanexport"), "Claims", "--", *NAMES], tree, env)
        if ran.returncode != 0:
            raise RuntimeError(f"{name}: leanexport {ran.stderr}")
        dump.write_text(ran.stdout, encoding="utf-8")
        if not digest:
            return None, dump
        text = tl.export_closure(HERE / "TransitiveDigest.lean", ["Claims"], NAMES, lean=str(self.bin / "lean"), lean_path=path)
        return tl.build_section(text, NAMES, "test"), dump

    def compare(self, challenge: Path, solution: Path) -> tuple[int, list[str]]:
        ran = run([str(self.bin / "con-leche"), "--verified", "--jobs=2", "--compare", str(challenge), str(solution)], self.root, dict(os.environ))
        return ran.returncode, codes(tl.compare_verdict(ran.returncode, ran.stdout + ran.stderr, NAMES))

    def text_lock(self, name: str) -> list[str] | None:
        if self.claims_lock is None:
            return None
        lock = self.root / "text.lock.json"
        if name == "same":
            self.claims_lock.generate_lock(self.root / name, lock)
        result = self.claims_lock.verify_lock(self.root / name, lock)
        return result["failure_codes"]


def codes(findings: list[dict[str, str]]) -> list[str]:
    return sorted({f["code"] for f in findings})


def variant(file: str, old: str, new: str) -> dict[str, str]:
    files = {"Base": BASE, "Dep": DEP, "Claims": CLAIMS}
    if file:
        if files[file].count(old) != 1:
            raise RuntimeError(f"the edit does not apply once: {old}")
        files[file] = files[file].replace(old, new)
    if "bogus" in new:
        files["Claims"] = files["Claims"].replace("import Dep\nopen Dep\n", UNCHECKED).replace(
            "theorem two_pre : 2 ≼ 2 := set_option debug.skipKernelTC true in", "set_option debug.skipKernelTC true in\ntheorem two_pre : 2 ≼ 2 :=")
    return files


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lean-bin", type=Path, required=True)
    parser.add_argument("--claims-lock-src")
    args = parser.parse_args()
    lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="claims-lock-transitive-") as tmp:
        bench = Bench(Path(tmp), args.lean_bin, args.claims_lock_src)
        with ThreadPoolExecutor(4) as pool:
            challenge = pool.submit(bench.build, "challenge", {"Base": BASE, "Dep": DEP, "Claims": CHALLENGE}, digest=False)
            edited = pool.submit(bench.build, "challenge_on_edited_import", {**variant("Dep", "Base.step + 3", "Base.step + 4"), "Claims": CHALLENGE}, digest=False)
            jobs = {n: pool.submit(bench.build, n, variant(*c[:3])) for n, c in CASES.items()}
            built = {n: j.result() for n, j in jobs.items()}
        lock = built["same"][0]
        lines.append(f"{'case':28}{'text lock':62}{'digest lock':64}con-leche compare")
        for name, (_, _, _, want_digest, want_compare, want_text) in CASES.items():
            digest = codes(tl.compare_sections(lock, built[name][0]))
            _, compared = bench.compare(challenge.result()[1], built[name][1])
            text = bench.text_lock(name)
            check(digest == sorted(want_digest), f"{name}: digest gave {digest}")
            check(compared == want_compare, f"{name}: compare gave {compared}")
            check(text is None or want_text is None or text == want_text, f"{name}: text lock gave {text}")
            show = lambda c: "not run" if c is None else "+".join(c) or "accepts"  # noqa: E731
            lines.append(f"{name:28}{show(text):62}{show(digest):64}{show(compared)}")

        # Trap 1: a challenge that proves its own claims. con-leche exits 0 having compared nothing.
        rc, got = bench.compare(built["proof_changed"][1], built["helper_value"][1])
        check((rc, got) == (0, NJ), f"self-proving challenge gave {rc} {got}")
        lines.append(f"self-proving challenge, helper changed: exit {rc}, verdict {'+'.join(got)}")
        # Trap 2: challenge and solution import the same edited definition. Only the lock remembers the old one.
        rc, got = bench.compare(edited.result()[1], built["helper_value"][1])
        seen = codes(tl.compare_sections(lock, built["helper_value"][0]))
        check((rc, got, seen) == (0, [], D), f"shared edited import gave {rc} {got} {seen}")
        lines.append(f"shared edited import: exit {rc}, verdict {'+'.join(got) or 'accepts'}; digest lock {'+'.join(seen)}")

        # The lock file itself.
        for what, edit in (("digest edited", lambda s: s["claims"][0].update(sha256="0" * 64)),
                           ("claim removed", lambda s: s["claims"].pop()),
                           ("schema changed", lambda s: s.update(schema="x"))):
            bad = json.loads(json.dumps(lock))
            edit(bad)
            try:
                tl.compare_sections(bad, lock)
                check(False, f"lock with {what} was accepted")
            except tl.TransitiveLockError:
                lines.append(f"lock with {what}: refused")
        fewer = json.loads(json.dumps(lock))
        fewer["claims"].pop()
        fewer["root_sha256"] = tl._sha({k: v for k, v in fewer.items() if k != "root_sha256"})
        check("CLAIM_REMOVED" in codes(tl.compare_sections(lock, fewer)), "a dropped claim was accepted")
        lines.append("project that dropped a claim: CLAIM_REMOVED")
        lines.append(f"lock root {lock['root_sha256']}")
    print("\n".join(lines))
    print(f"receipt {hashlib.sha256(chr(10).join(lines).encode()).hexdigest()}")
    for f in FAILED:
        print("FAIL", f)
    print("FAILED" if FAILED else "ALL CHECKS PASSED")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
