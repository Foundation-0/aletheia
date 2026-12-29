#!/usr/bin/env python3
"""
R5 tests of `aletheia.claims_lock` and `aletheia claims-lock`.

Lean is not needed: a stand-in `lake` on PATH plays the compiler, the kernels and the exporter, so these
tests show what is done with the answers of those tools, not that the tools are right.
Zero external dependencies. Zero bare asserts. Same results under -I -B, -I -O -B and -I -B -W error.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import claims_lock as cl
from aletheia import cli
from aletheia.strict_io import AletheiaError, write_lf_text

SOURCE = """\
import Init.Data.Nat
/-! A `theorem fake : False := sorry` in a comment is no theorem. -/
namespace Demo.Core
universe u
variable {n : Nat} (h : 0 < n)

/-- A box. -/
structure Box where
  side : Nat
  pos : 0 < side

def area (b : Box) : Nat := b.side * b.side

private def helper (k : Nat) : Nat := k + 1
private theorem hidden : 1 = 1 := rfl

@[simp] theorem area_pos (b : Box) : 0 < area b := by
  set_option maxRecDepth 1000 in
  exact Nat.mul_pos b.pos b.pos

theorem with_let (x : Nat) : let y := x + 1; x < y := by
  intro y; exact Nat.lt_succ_self x

open Nat in
theorem weak_target {m : Nat} (hm : m = 2) : m + m = 4 := by subst hm; rfl

end Demo.Core
notation "boxed" => Demo.Core.Box
"""


def entries(source: str) -> dict[str, dict]:
    return {d.entry["name"]: d.entry for d in cl.extract_declarations(source, "A.lean")[0]}


def run_cli(argv: list[str]) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = cli.main(argv)
    return code, out.getvalue()


class TreeCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name).resolve()
        self.tree = self.work / "project" / "Demo"
        self.lock = self.work / "claims.lock.json"
        write_lf_text(self.tree / "A.lean", SOURCE)

    def generate(self, **more) -> dict:
        return cl.generate_lock(self.tree, self.lock, **more)

    def verify_changed(self, old: str, new: str) -> list[str]:
        """The codes reported once `old` has become `new` in the locked tree."""
        self.assertEqual(SOURCE.count(old), 1, old)
        write_lf_text(self.tree / "A.lean", SOURCE.replace(old, new))
        return cl.verify_lock(self.tree, self.lock)["failure_codes"]

    def refused(self, code: str, function, *args, **more) -> None:
        with self.assertRaises(AletheiaError) as caught:
            function(*args, **more)
        self.assertEqual(caught.exception.code, code)


class TestLexer(unittest.TestCase):
    def texts(self, source: str) -> list[str]:
        return [t.text for t in cl.tokenize(source)]

    def test_lexemes(self) -> None:
        self.assertEqual(self.texts("a.b' /- x /- y -/ z -/ := «c d».e -- tail"), ["a.b'", ":=", "«c d».e"])
        self.assertEqual(self.texts("r#\"a\" -- \"# '\\n' '\"' 1.5"), ["r#\"a\" -- \"#", "'\\n'", "'\"'", "1.5"])
        self.assertEqual(self.texts('s!"{f "--"} /- {\'}\'}" x'), ["s!", '"{f "--"} /- {\'}\'}"', "x"])
        self.assertEqual(self.texts('s!"{a /- } -/}" "\\"" y'), ["s!", '"{a /- } -/}"', '"\\""', "y"])

    def test_positions(self) -> None:
        toks = cl.tokenize('/- 1\n2 -/ a "x\ny" b\n  c')
        self.assertEqual([(t.text, t.line, t.column, t.first) for t in toks],
                         [("a", 2, 5, True), ('"x\ny"', 2, 7, False), ("b", 3, 3, False), ("c", 4, 2, True)])

    def test_unreadable_source_is_refused(self) -> None:
        for source in ("/- a", '"a', 's!"{a', 's!"{a"', 'r#"a"', "«a", "(a", "a)", "(a]"):
            with self.subTest(source=source), self.assertRaises(AletheiaError) as caught:
                cl.tokenize(source)
            self.assertEqual(caught.exception.code, "LEAN_UNPARSEABLE")


class TestExtraction(unittest.TestCase):
    def test_entries(self) -> None:
        found = entries(SOURCE)
        named = {n: e["kind"] for n, e in found.items() if e["kind"] != "ambient"}
        self.assertEqual(named, {
            "Demo.Core.Box": "structure", "Demo.Core.area": "def", "Demo.Core.helper": "def",
            "Demo.Core.area_pos": "theorem", "Demo.Core.with_let": "theorem", "Demo.Core.weak_target": "theorem",
        })
        self.assertEqual([e["statement"] for e in found.values() if e["kind"] == "ambient"],
                         ["import Init.Data.Nat", 'notation "boxed" => Demo.Core.Box'])
        self.assertEqual(found["Demo.Core.area_pos"]["statement"], "@[simp] theorem area_pos (b : Box) : 0 < area b")
        self.assertEqual(found["Demo.Core.with_let"]["statement"], "theorem with_let (x : Nat) : let y := x + 1; x < y")
        self.assertTrue(found["Demo.Core.weak_target"]["statement"].startswith("open Nat in theorem"))
        self.assertEqual(found["Demo.Core.helper"]["visibility"], "private")
        self.assertEqual(found["Demo.Core.Box"]["line"], 8)

    def test_uncertain_statements_are_pinned_whole(self) -> None:
        for source in (
            "theorem t (x : Nat) : match x with | 0 => True | _ => True := by cases x <;> trivial",
            "theorem t : |x| = 1 := p", "theorem t : f <| by exact 1 := p", "theorem t : let y := 1; y = 1",
        ):
            self.assertEqual(entries(source)["t"]["statement"], source)
        self.assertEqual(entries("theorem t : Nat → True\n  | 0 => trivial\n  | _ => trivial")["t"]["statement"], "theorem t : Nat → True")
        self.assertEqual(entries("theorem t : S where\n  a := 1")["t"]["statement"], "theorem t : S")

    def test_command_boundaries(self) -> None:
        self.assertEqual(sorted(entries("theorem a : 1 = 1 := rfl theorem b : 2 = 2 := rfl")), ["a", "b"])
        kinds = lambda s: [e["kind"] for e in entries(s).values()]
        self.assertEqual(kinds("deriving instance Repr for Foo"), ["ambient"])
        self.assertEqual(kinds("structure A where\n  a : Nat\nderiving Repr"), ["structure"])
        self.assertEqual(kinds("class abbrev A := B"), ["class"])
        self.assertEqual(kinds("theorem t : 1 = 1 := rfl\nmy_command x"), ["theorem", "ambient"])
        self.assertEqual(kinds("theorem t : 1 = 1 :=\nby rfl"), ["theorem"])
        self.assertEqual(kinds("theorem t : 1 = 1 := foo.def\n#print axioms t\n#check t\n#eval 1"), ["theorem", "ambient"])
        self.assertEqual(kinds("example : 1 = 1 := rfl"), [])
        body = entries("def f : Nat := by\n  open Nat in\n  exact 1\n  exact 2")
        self.assertEqual(list(body), ["f"])
        self.assertEqual(kinds("@[simp]"), ["ambient"])
        self.assertEqual(kinds("def f := x\nopen A in"), ["def"])

    def test_keywords_inside_a_term_start_no_command(self) -> None:
        for source in ("def f : Nat := (a).def", "def f : Nat := g (instance := 3) 4", "def f : Nat := g (\n  open := 3)",
                       "theorem f : p := by intro prefix; exact prefix"):
            self.assertEqual(list(entries(source)), ["f"], source)

    def test_names_and_scopes(self) -> None:
        source = ("namespace A.B\ntheorem _root_.x : p := q\nsection S\nmutual\ndef y := 1\nend\nend S\nend B\n"
                  "theorem «odd name».z : p := q\nend A\nnoncomputable section\ninstance (priority := 10) low : C := d\n"
                  "instance : C := d\nend\nclass inductive K\nnamespace Left.Open\ndef o := 1")
        names = list(entries(source))
        self.assertEqual([n for n in names if "@" not in n], ["x", "A.B.y", "A.«odd name».z", "low", "K", "Left.Open.o"])
        self.assertEqual(len([n for n in names if n.startswith("instance@")]), 1)
        self.assertEqual(entries("instance (n : Nat) : C n := d")
                         [next(iter(entries("instance (n : Nat) : C n := d")))]["statement"], "instance (n : Nat) : C n")

    def test_refusals(self) -> None:
        for source in ("end", "namespace A\nend A.B", "theorem : p := q", "(a\ntheorem t : p := q)"):
            with self.subTest(source=source), self.assertRaises(AletheiaError) as caught:
                entries(source)
            self.assertEqual(caught.exception.code, "LEAN_UNPARSEABLE")


class TestUnitStub(unittest.TestCase):
    def stub(self, source: str) -> bool:
        return cl.is_unit_stub(cl.extract_declarations(source)[0][0])

    def test_stubs(self) -> None:
        for source in (
            "def s : M where\n  Obj := Unit\n  val _ := 0\n  le := by intro a; trivial",
            "def s : M := { Obj := Unit, val := fun _ => fun x => 0, le := fun _ => Nat.le_refl 0 }",
            "def s : M := {\n  Obj := PUnit\n  val := 0\n  one := ()\n}",
            "instance : M := ⟨Unit, fun _ => 0, trivial⟩",
        ):
            self.assertTrue(self.stub(source), source)

    def test_not_stubs(self) -> None:
        for source in (
            "def s : M where\n  Arity := Unit\n  card _ := 1\n  size _ := 0", "def s : M where\n  Obj := Nat\n  val _ := 0",
            "def s : M where\n  Obj := Unit\n  one := ()", "def s : Nat := 0", "def s : M := f { a := Unit, b := 0 }",
            "theorem s : M := ⟨Unit, 0⟩", "def s :=",
        ):
            self.assertFalse(self.stub(source), source)


class TestLock(TreeCase):
    def test_roundtrip_is_deterministic(self) -> None:
        first = self.generate()
        self.assertTrue(first["passed"] and first["written"])
        self.assertEqual(first["claims"], 8)
        text = self.lock.read_bytes()
        self.assertNotIn(str(self.work).encode(), text)
        self.assertEqual(self.generate(force=True)["root_sha256"], first["root_sha256"])
        self.assertEqual(self.lock.read_bytes(), text)
        report = cl.verify_lock(self.tree, self.lock)
        self.assertEqual((report["status"], report["failures"], report["claims_found"]), ("PASS", [], 8))

    def test_harmless_changes_pass(self) -> None:
        self.generate()
        for old, new in (
            ("by subst hm; rfl", "by omega"), ("/-- A box. -/\n", "\n\n-- moved down\n"),
            ("theorem hidden : 1 = 1", "theorem hidden : 2 = 2"), ("(b : Box) : 0 <", "(b : Box)\n    /- c -/ : 0 <"),
        ):
            self.assertEqual(self.verify_changed(old, new), [], new)

    def test_drift_is_refused(self) -> None:
        self.generate()
        both = ["DROPPED_DECLARATION", "UNLOCKED_DECLARATION"]
        for old, new, codes in (
            ("m + m = 4", "m + m = m + m", ["STATEMENT_DRIFT"]), ("(hm : m = 2)", "(hm : False)", ["STATEMENT_DRIFT"]),
            ("; x < y", "; True", ["STATEMENT_DRIFT"]), ("@[simp] ", "", ["STATEMENT_DRIFT"]),
            ("pos : 0 < side", "pos : True", ["STATEMENT_DRIFT"]), ("b.side * b.side", "0", ["DEFINITION_DRIFT"]),
            ("k + 1", "k", ["DEFINITION_DRIFT"]), ("(h : 0 < n)", "(h : False)", ["CONTEXT_DRIFT"]),
            ("private def", "protected def", ["KIND_DRIFT", "STATEMENT_DRIFT"]),
            ("theorem weak_target", "theorem other", both), ("=> Demo.Core.Box", "=> Nat", both),
            ("import Init.Data.Nat\n", "", ["DROPPED_DECLARATION"]),
            ("end Demo.Core\n", "end Demo.Core\ntheorem extra : 1 = 1 := rfl\n", ["UNLOCKED_DECLARATION"]),
            ("end Demo.Core\n", 'end Demo.Core\nnotation "boxed" => Demo.Core.Box\n', ["UNLOCKED_DECLARATION"]),
            ("end Demo.Core\n", "theorem weak_target : 1 = 1 := rfl\nend Demo.Core\n",
             ["CONTEXT_DRIFT", "DUPLICATE_DECLARATION", "STATEMENT_DRIFT", "UNLOCKED_DECLARATION"]),
        ):
            with self.subTest(new=new):
                got = self.verify_changed(old, new)
                self.assertEqual([c for c in got if c != "CONTEXT_DRIFT"], [c for c in codes if c != "CONTEXT_DRIFT"])
                self.assertTrue("CONTEXT_DRIFT" not in codes or "DUPLICATE_DECLARATION" in codes or got == codes)

    def test_trust_escapes_are_refused(self) -> None:
        self.generate()
        for proof, code in (
            ("by sorry", "SORRY"), ("by admit", "SORRY"), ("sorryAx _", "SORRY"),
            ("by native_decide", "NONSTANDARD_AXIOM"), ("by decide +native", "NONSTANDARD_AXIOM"), ("by bv_decide", "TRUST_ESCAPE"),
        ):
            self.assertEqual(self.verify_changed("by subst hm; rfl", proof), [code], proof)
        self.assertEqual(self.verify_changed("end Demo.Core\n", "end Demo.Core\naxiom a : False\n"), ["NONSTANDARD_AXIOM", "UNLOCKED_DECLARATION"])

    def test_no_lock_for_a_faulty_tree(self) -> None:
        write_lf_text(self.tree / "A.lean", SOURCE.replace("by subst hm; rfl", "sorry"))
        report = self.generate()
        self.assertEqual((report["passed"], report["written"], report["failure_codes"]), (False, False, ["SORRY"]))
        self.assertFalse(self.lock.exists())

    def test_advisories_are_pinned_not_refused(self) -> None:
        write_lf_text(self.tree / "A.lean", "import Lean\n" + SOURCE)
        report = self.generate()
        self.assertTrue(report["passed"])
        self.assertEqual(report["advisories"], 2)

    def test_existing_lock_is_not_replaced(self) -> None:
        self.generate()
        self.generate()
        write_lf_text(self.tree / "A.lean", SOURCE.replace("m + m = 4", "True"))
        self.refused("LOCK_EXISTS", self.generate)
        self.assertTrue(self.generate(force=True)["written"])

    def test_tampered_lock_is_refused(self) -> None:
        self.generate()
        good = json.loads(self.lock.read_text(encoding="utf-8"))

        def tampered(change, rehash: bool = True) -> None:
            lock = json.loads(json.dumps(good))
            change(lock)
            if rehash:
                lock["root_sha256"] = cl._root_hash(lock)
            write_lf_text(self.lock, json.dumps(lock))
            self.refused("LOCK_INVALID", cl.load_lock, self.lock)

        tampered(lambda k: k["claims"].pop(), rehash=False)
        tampered(lambda k: k.update(schema="other"))
        tampered(lambda k: k.update(normalization="other"))
        tampered(lambda k: k.update(claims=[]))
        tampered(lambda k: k.update(claims={"a": 1}))
        tampered(lambda k: k.update(claims=[1]))
        tampered(lambda k: k["axiom_policy"].append("sorryAx"))
        tampered(lambda k: k["claims"][0].update(statement="theorem t : True"))
        tampered(lambda k: k["claims"][0].pop("line"))

    def test_unreadable_trees_are_refused(self) -> None:
        self.refused("LEAN_DIR_NOT_FOUND", cl.read_lean_tree, self.work / "none")
        empty = self.work / "empty"
        empty.mkdir()
        self.refused("NO_LEAN_FILES", cl.read_lean_tree, empty)
        write_lf_text(empty / "B.lean", "-- nothing\n")
        self.refused("NO_CLAIMS", cl.generate_lock, empty, self.lock)
        (empty / "B.lean").write_bytes(b"def a := 1\r\n")
        self.refused("CRLF_LINE_ENDINGS", cl.read_lean_tree, empty)
        (empty / "B.lean").write_bytes(b"\xff")
        self.refused("INVALID_UTF8", cl.read_lean_tree, empty)
        (empty / "B.lean").unlink()
        (empty / "C.lean").symlink_to(self.tree / "A.lean")
        self.refused("LEAN_SYMLINK", cl.read_lean_tree, empty)
        (empty / "C.lean").unlink()
        (empty / "sub").symlink_to(self.tree)
        self.refused("LEAN_SYMLINK", cl.read_lean_tree, empty)

    def test_other_files_are_ignored(self) -> None:
        write_lf_text(self.tree / ".lake" / "X.lean", "axiom a : False")
        write_lf_text(self.tree / "notes.txt", "sorry")
        (self.tree / "link.txt").symlink_to(self.tree / "notes.txt")
        self.assertEqual(list(cl.read_lean_tree(self.tree)), ["A.lean"])


class TestPlantedFaults(TreeCase):
    def test_all_faults_are_caught(self) -> None:
        kept = self.work / "kept"
        report = cl.run_planted_faults(self.tree, export_dir=kept)
        self.assertEqual((report["status"], report["caught"], report["unmodified_tree"]), ("PASS", "20/20", "PASS"))
        self.assertEqual({r["outcome"] for r in report["faults"]}, {"FAILS_AS_EXPECTED"})
        native = next(r for r in report["faults"] if r["fault"] == "native_decide")
        self.assertEqual(native["reported"], ["NONSTANDARD_AXIOM", "UNLOCKED_DECLARATION"])
        self.assertIn("theorem aletheia_planted_native : 2^64 % 7 = 2 := by native_decide\n", (kept / "native_decide" / "A.lean").read_text(encoding="utf-8"))
        self.assertEqual((self.tree / "A.lean").read_text(encoding="utf-8"), SOURCE)
        planted = (kept / "tampered_conclusion" / "A.lean").read_text(encoding="utf-8")
        self.assertIn("theorem weak_target {m : Nat} (hm : m = 2) : True := trivial\n", planted)
        self.assertIn(": m + m = 4 := by sorry\n", (kept / "sorry" / "A.lean").read_text(encoding="utf-8"))

    def test_a_blind_or_blunt_verifier_fails(self) -> None:
        real = cl.scan_tree

        def blind(lean_dir: Path) -> cl.Scan:
            scan = real(lean_dir)
            scan.findings.clear()
            return scan

        with mock.patch.object(cl, "scan_tree", blind):
            report = cl.run_planted_faults(self.tree)
        self.assertEqual((report["passed"], report["caught"]), (False, "16/20"))
        self.assertEqual([r["outcome"] for r in report["faults"]], ["NOT_CAUGHT", "WRONG_REASON", "FAILS_AS_EXPECTED", "WRONG_REASON", "WRONG_REASON", *["FAILS_AS_EXPECTED"] * 15])
        with mock.patch.object(cl, "compare_claims", lambda lock, scan: []):
            self.assertEqual(cl.run_planted_faults(self.tree)["caught"], "16/20")

    def test_a_faulty_tree_or_a_changing_one_fails(self) -> None:
        write_lf_text(self.tree / "A.lean", SOURCE.replace("exact Nat.mul_pos b.pos b.pos", "sorry"))
        report = cl.run_planted_faults(self.tree)
        self.assertEqual((report["passed"], report["unmodified_tree"], report["caught"]), (False, "FAIL", "0/20"))
        write_lf_text(self.tree / "A.lean", SOURCE)
        real, seen = cl.read_lean_tree, []

        def changing(lean_dir: Path) -> dict[str, str]:
            seen.append(lean_dir)
            return {} if seen.count(self.tree) == 2 else real(lean_dir)

        with mock.patch.object(cl, "read_lean_tree", changing):
            report = cl.run_planted_faults(self.tree)
        self.assertEqual((report["caught"], report["source_tree_unchanged"], report["passed"]), ("20/20", False, False))

    def test_a_tree_without_theorems_is_refused(self) -> None:
        write_lf_text(self.tree / "A.lean", "def a := 1\ntheorem t : S where\n  x := 1\n")
        self.refused("NO_THEOREM_TO_TAMPER", cl.run_planted_faults, self.tree)


LAKE = """#!/bin/sh
echo "$*" >> "$FAKE/calls"
say() { [ -f "$FAKE/$1" ] && cat "$FAKE/$1"; }
case "$1 $2" in
  "build --no-build") exec test ! -f "$FAKE/stale" ;;
  "env printenv") echo "$FAKE/bin" ;;
  "env lean") say axioms; exec test ! -f "$FAKE/lean_fails" ;;
  "env leanchecker") exec test ! -f "$FAKE/kernel_fails" ;;
  *) echo exported; exec test ! -f "$FAKE/export_fails" ;;
esac
"""


@unittest.skipIf(os.name == "nt", "the stand-in for lake is a shell script")
class TestLeanTools(TreeCase):
    NAMES = ("Box", "area", "area_pos", "weak_target", "with_let")

    def setUp(self) -> None:
        super().setUp()
        self.fake = self.work / "fake"
        self.script("lake", LAKE, folder=self.fake)
        write_lf_text(self.tree.parent / "lakefile.toml", 'name = "Demo"\n')
        write_lf_text(self.tree.parent / "lean-toolchain", "leanprover/lean4:v4.36.0\n")
        (self.fake / "bin").mkdir()
        self.axioms()
        patch = mock.patch.dict(os.environ, {"FAKE": str(self.fake), "PATH": f"{self.fake}:/usr/bin:/bin"})
        patch.start()
        self.addCleanup(patch.stop)

    def script(self, name: str, text: str, folder: Path | None = None) -> None:
        path = (folder or self.fake / "bin") / name
        write_lf_text(path, text)
        path.chmod(0o700)

    def axioms(self, **of: str) -> None:
        said = "".join(
            f"'Demo.Core.{n}' depends on axioms: [{of[n]}]\n" if n in of else f"'Demo.Core.{n}' does not depend on any axioms\n"
            for n in self.NAMES)
        write_lf_text(self.fake / "axioms", said)

    def verify(self, **more) -> dict:
        return cl.verify_lock(self.tree, self.lock, **more)

    def test_measured_axioms(self) -> None:
        self.axioms(area_pos="propext,\n Quot.sound")
        self.assertEqual(self.generate(axioms=True)["axioms_measured"], 5)
        lock = cl.load_lock(self.lock)
        status = {c["name"]: c["axiom_status"] for c in lock["claims"]}
        self.assertEqual(status["Demo.Core.area_pos"], {"mode": "print-axioms", "axioms": ["Quot.sound", "propext"]})
        self.assertEqual(status["Demo.Core.helper"], {"mode": "source-scan"})
        self.assertEqual(lock["lean_toolchain"], "leanprover/lean4:v4.36.0")
        self.assertTrue(self.verify(axioms=True)["passed"])
        self.axioms(area_pos="propext")
        self.assertEqual(self.verify(axioms=True)["failure_codes"], ["AXIOM_DRIFT"])
        self.assertEqual((self.verify()["axioms_locked"], self.verify()["axioms_measured"]), (5, 0))

    def test_axioms_that_the_source_does_not_show(self) -> None:
        self.generate()
        for said, code in (("propext, sorryAx", "SORRY"), ("Other.cheat", "NONSTANDARD_AXIOM")):
            self.axioms(area=said)
            self.assertEqual(self.verify(axioms=True)["failure_codes"], [code])
        self.lock.unlink()
        self.assertFalse(self.generate(axioms=True)["written"])

    def test_probe_failures(self) -> None:
        self.generate()
        write_lf_text(self.fake / "axioms", "'Demo.Core.Box' does not depend on any axioms\n")
        self.refused("AXIOM_PROBE_FAILED", self.verify, axioms=True)
        self.axioms()
        write_lf_text(self.fake / "lean_fails", "")
        self.refused("AXIOM_PROBE_FAILED", self.verify, axioms=True)
        write_lf_text(self.fake / "stale", "")
        self.refused("STALE_BUILD", self.verify, leanchecker=True)
        with mock.patch.dict(os.environ, {"PATH": "/nonexistent"}):
            self.refused("LEAN_TOOL_FAILED", self.verify, axioms=True)
        (self.tree.parent / "lakefile.toml").unlink()
        self.refused("NO_LAKE_PROJECT", self.verify, axioms=True)

    def test_toolchain_drift(self) -> None:
        self.generate()
        write_lf_text(self.tree.parent / "lean-toolchain", "leanprover/lean4:v4.37.0\n")
        self.assertEqual(self.verify()["failure_codes"], ["TOOLCHAIN_DRIFT"])
        (self.tree.parent / "lean-toolchain").unlink()
        self.assertTrue(self.verify()["passed"])

    def test_leanchecker(self) -> None:
        write_lf_text(self.tree / "B.lean", "import Demo.A\ntheorem b : 1 = 1 := rfl\n")
        self.generate()
        report = self.verify(leanchecker=True)
        self.assertTrue(report["passed"])
        self.assertEqual(report["kernels"], {
            "leanchecker": [{"module": "Demo.B", "returncode": 0}], "nanoda_available": False,
            "exporter_available": False, "con_leche_available": False, "nanoda": "NOT_RUN",
        })
        write_lf_text(self.tree.parent / "Demo.lean", "import Demo.A\nimport Demo.B\n")
        self.assertEqual(self.verify(leanchecker=True)["kernels"]["leanchecker"], [{"module": "Demo", "returncode": 0}])
        write_lf_text(self.fake / "kernel_fails", "")
        self.assertEqual(self.verify(leanchecker=True)["failure_codes"], ["KERNEL_REPLAY_FAILED"])

    def test_secondary_kernel(self) -> None:
        self.generate()
        self.refused("SECONDARY_KERNEL_MISSING", self.verify, secondary=True)
        self.script("nanoda_bin", "#!/bin/sh\ncp \"$1\" \"$FAKE/config\"\nexit 0\n")
        self.refused("SECONDARY_KERNEL_MISSING", self.verify, secondary=True)
        self.script("leanexport", "#!/bin/sh\n")
        report = self.verify(secondary=True)
        self.assertEqual((report["passed"], report["kernels"]["nanoda"]), (True, "ACCEPTED"))
        config = json.loads((self.fake / "config").read_text(encoding="utf-8"))
        self.assertEqual((config["permitted_axioms"], config["unpermitted_axiom_hard_error"]), (["Classical.choice", "Quot.sound", "propext"], True))
        self.assertIn("Demo.A -- Demo.Core.Box Demo.Core.area ", (self.fake / "calls").read_text(encoding="utf-8"))
        self.script("nanoda_bin", "#!/bin/sh\nexit 3\n")
        report = self.verify(secondary=True)
        self.assertEqual((report["failure_codes"], report["kernels"]["nanoda"]), (["SECONDARY_KERNEL_REFUSED"], "REFUSED"))
        self.script("nanoda_bin", "#!/bin/sh\nexit 0\n")
        write_lf_text(self.fake / "export_fails", "")
        self.assertEqual(self.verify(secondary=True)["failure_codes"], ["SECONDARY_KERNEL_REFUSED"])


class TestCli(TreeCase):
    def test_exit_codes(self) -> None:
        tree, lock = str(self.tree), str(self.lock)
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock])[0], 0)
        self.assertEqual(run_cli(["claims-lock", "verify", tree, "--lock", lock])[0], 0)
        code, said = run_cli(["claims-lock", "planted-faults", tree])
        self.assertEqual(code, 0)
        self.assertIn("tampered_conclusion: FAILS_AS_EXPECTED", said)
        code, said = run_cli(["claims-lock", "planted-faults", tree, "--json"])
        self.assertEqual((code, json.loads(said)["caught"]), (0, "20/20"))
        write_lf_text(self.tree / "A.lean", SOURCE.replace("m + m = 4", "True"))
        code, said = run_cli(["claims-lock", "verify", tree, "--lock", lock, "--json"])
        self.assertEqual((code, json.loads(said)["failure_codes"]), (1, ["STATEMENT_DRIFT"]))
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock])[0], 2)
        self.assertEqual(run_cli(["claims-lock", "verify", tree, "--lock", lock + ".none"])[0], 2)


if __name__ == "__main__":
    unittest.main()
