#!/usr/bin/env python3
"""
R5 tests of invariant I3 (`aletheia.hypothesis_witness`, `claims-lock --satisfiable-hypotheses`).

`CASES` holds Lean 4 sources with the verdict of both modes. The `source` verdicts are tested without Lean.
With ALETHEIA_LEAN_E2E=1 and `lake` on PATH, all cases are also built as one Lake project and put to the
`lean` mode, which shows that Lean accepts every one of these files, the contradictory ones included.
Zero external dependencies. Zero bare asserts. Same results under -I -B, -I -O -B and -I -B -W error.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aletheia import claims_lock as cl
from aletheia import cli
from aletheia import hypothesis_witness as hw
from aletheia.strict_io import AletheiaError, write_lf_text

OK, FREE, SKIP = "witnessed", "without_premises", "not_a_claim"
MISSING, MISMATCH, UNDECIDED, INNER = hw.MISSING, hw.MISMATCH, hw.UNDECIDED, hw.INNER
TWICE = f"{INNER}+{INNER}"  # the claim and the theorem that it takes its proposition from

BAND = "theorem t (n : Nat) (h1 : n > 10) (h2 : n < 20) : n ≠ 0 := by omega\n"
CLASH = "theorem t (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega\n"
W = "theorem t_satisfiable_witness : "
W1 = "theorem t_satisfiable_witness_1 : "
VACUOUS = "∀ n : Nat, n > 10 → n < 5 → n = n + 1"
PROOF = "by intro n h1 h2; omega"
BOUNDED = "∀ n : Fin 20, n.val > 10 → n.val < 5 → n.val = 0"

# name: (source, verdict of the `source` mode, verdict of the `lean` mode)
CASES: dict[str, tuple[str, str, str]] = {
    # Contradictory premises without a witness.
    "ClashNat": (CLASH, MISSING, MISSING),
    "ClashProp": ("theorem t (P : Prop) (h1 : P) (h2 : ¬ P) : (0 : Nat) = 1 := absurd h1 h2\n", MISSING, MISSING),
    "ClashNested": ("theorem t : ∀ n : Nat, n > 10 → n < 5 → n = n + 1 := by omega\n", MISSING, MISSING),
    "ClashFalse": ("theorem t (n : Nat) (h1 : n > 10) (h2 : n < 5) : False := by omega\n", MISSING, MISSING),
    "ClashClass": ("class Odd (α : Type) : Prop where\n  bad : ∀ x : α, x ≠ x\n"
                   "theorem t {α : Type} [Odd α] (a : α) : (0 : Nat) = 1 := absurd rfl (Odd.bad a)\n", MISSING, MISSING),
    "ClashStructure": ("structure Hyp (n : Nat) : Prop where\n  lo : n > 10\n  hi : n < 5\n"
                       "theorem t (n : Nat) (h : Hyp n) : n = n + 1 := by have := h.lo; have := h.hi; omega\n", MISSING, MISSING),
    "ClashAsDef": ("def t (n : Nat) (h : n < 0) : n = n + 1 := by omega\n", SKIP, MISSING),
    # Witnesses of something else.
    "Dropped": (CLASH + W + "∃ (n : Nat) (_ : n > 10), True := ⟨11, by decide, trivial⟩\n", MISMATCH, MISMATCH),
    "DroppedConjunct": (CLASH + W + "∃ n : Nat, n > 10 := ⟨11, by decide⟩\n", MISMATCH, MISMATCH),
    "Altered": (CLASH + W + "∃ (n : Nat) (_ : n > 10) (_ : n < 50), True := ⟨11, by decide, by decide, trivial⟩\n", MISMATCH, MISMATCH),
    "AlteredType": (CLASH + W + "∃ (n : Int) (_ : n > 10), True := ⟨11, by decide, trivial⟩\n", MISMATCH, MISMATCH),
    "Reordered": (BAND + W + "∃ (n : Nat) (_ : n < 20) (_ : n > 10), True := ⟨11, by decide, by decide, trivial⟩\n", MISMATCH, MISMATCH),
    "Added": (BAND + W + "∃ (n : Nat) (_ : n > 10) (_ : n < 20), n = 11 := ⟨11, by decide, by decide, rfl⟩\n", MISMATCH, MISMATCH),
    "Trivial": (CLASH + W + "True := trivial\n", MISMATCH, MISMATCH),
    "VacuousWitness": (CLASH + W[:-2] + "(h : False) : ∃ (n : Nat) (h1 : n > 10) (h2 : n < 5), True := h.elim\n", MISMATCH, MISMATCH),
    "VacuousWitnessArrow": (CLASH + W + "False → ∃ (n : Nat) (h1 : n > 10) (h2 : n < 5), True := False.elim\n", MISMATCH, MISMATCH),
    "NegatedWitness": (CLASH + W + "¬ ∃ (n : Nat) (_ : n > 10) (_ : n < 5), True := by rintro ⟨n, h1, h2, -⟩; omega\n", MISMATCH, MISMATCH),
    "DroppedInstance": ("theorem t {α : Type} [DecidableEq α] (x y : α) (h : x ≠ y) : ¬ x = y := h\n" + W
                        + "∃ (α : Type) (x y : α) (h : x ≠ y), True := ⟨Bool, true, false, by decide, trivial⟩\n", MISMATCH, MISMATCH),
    "OtherStructure": ("structure Hyp (n : Nat) : Prop where\n  lo : n > 10\n  hi : n < 5\nstructure Hyp' (n : Nat) : Prop where\n  lo : n > 10\n"
                       "theorem t (n : Nat) (h : Hyp n) : n = n + 1 := by have := h.lo; have := h.hi; omega\n" + W
                       + "∃ (n : Nat) (h : Hyp' n), True := ⟨11, ⟨by decide⟩, trivial⟩\n", MISMATCH, MISMATCH),
    "ShadowedName": ("def Neg (n : Nat) : Prop := n < 0\nnamespace In\ntheorem t (n : Nat) (h : Neg n) : n = n + 1 := absurd h (Nat.not_lt_zero n)\n"
                     "def Neg (n : Nat) : Prop := n = n\n" + W + "∃ (n : Nat) (h : Neg n), True := ⟨0, rfl, trivial⟩\nend In\n", MISMATCH, MISMATCH),
    # What only the elaborated terms show.
    "BehindDef": ("def Goal : Prop := ∀ n : Nat, n > 10 → n < 5 → n = n + 1\ntheorem t : Goal := by intro n h1 h2; omega\n", UNDECIDED, MISSING),
    "BehindField": ("structure Box where\n  P : Prop\ndef box : Box := ⟨∀ n : Nat, n < 0 → n = n + 1⟩\n"
                    "theorem t : box.P := fun n h => absurd h (Nat.not_lt_zero n)\n", UNDECIDED, MISSING),
    "SectionVariable": ("variable (n : Nat) (h : n < 0)\ninclude h\ntheorem t : n = n + 1 := by omega\n", UNDECIDED, MISSING),
    "AutoBound": ("theorem t (f : Empty → Prop) (h : f x) : (0 : Nat) = 1 := nomatch x\n" + W
                  + "∃ (f : Empty → Prop) (h : f x), True := nomatch x\n", UNDECIDED, MISMATCH),
    # Lean binds `elt : Empty` by itself, which the text does not show, so `source` refuses names it does not know.
    "AutoBoundLongName": ("theorem t (f : Empty → Prop) (h : f elt) : (0 : Nat) = 1 := nomatch elt\n" + W
                          + "∃ (f : Empty → Prop) (h : f elt), True := nomatch elt\n", UNDECIDED, MISMATCH),
    "AutoBoundConclusion": ("theorem t (f : Empty → Nat) : f elt = 5 := nomatch elt\n" + W + "∃ (f : Empty → Nat), True := ⟨nofun, trivial⟩\n", UNDECIDED, MISMATCH),
    "LetBeforeArrow": ("theorem t (n : Nat) : let m := n + 1; m < 5 → n < 5 := by intro m h; omega\n" + W
                       + "∃ (n : Nat) (_ : n + 1 < 5), True := ⟨0, by decide, trivial⟩\n", UNDECIDED, OK),
    "BoundedForall": ("theorem t : ∀ n > 10, n ≠ 0 := by intro n h; omega\n" + W + "∃ (n : Nat) (_ : n > 10), True := ⟨11, by decide, trivial⟩\n",
                      UNDECIDED, OK),
    "UntypedForall": ("theorem t : ∀ n, n > 10 → (n : Int) ≠ 0 := by omega\n" + W + "∃ (n : Int) (_ : n > 10), True := ⟨11, by decide, trivial⟩\n",
                      UNDECIDED, OK),
    "PlainDefConclusion": ("def Good (n : Nat) : Prop := n = n\ntheorem t (n : Nat) (h : n > 10) : Good n := rfl\n" + W
                           + "∃ (n : Nat) (_ : n > 10), True := ⟨11, by decide, trivial⟩\n", UNDECIDED, OK),
    "Renamed": (BAND + W + "∃ (m : Nat) (_ : m > 10) (_ : m < 20), True := ⟨11, by decide, by decide, trivial⟩\n", MISMATCH, OK),
    "NotAdjacent": (BAND + "theorem between : 1 = 1 := rfl\n" + W + "∃ (n : Nat) (_ : n > 10) (_ : n < 20), True := ⟨11, by decide, by decide, trivial⟩\n",
                    MISMATCH, OK),
    "OneUniverse": ("universe u\ntheorem t {α : Type u} (a b : α) (h : a = b) : b = a := h.symm\n" + W
                    + "∃ (α : Type) (a b : α) (h : a = b), True := ⟨Bool, true, true, rfl, trivial⟩\n", MISMATCH, OK),
    # Genuine witnesses.
    "Valid": (BAND + W + "∃ (n : Nat) (h1 : n > 10) (h2 : n < 20), True := ⟨11, by decide, by decide, trivial⟩\n", OK, OK),
    "ValidConjunction": (BAND + W + "∃ n : Nat, n > 10 ∧ n < 20 := ⟨11, by decide, by decide⟩\n", OK, OK),
    "ValidNoVariable": ("theorem t (h1 : 1 < 2) (h2 : 2 < 3) : 1 < 3 := Nat.lt_trans h1 h2\n" + W + "1 < 2 ∧ 2 < 3 := by decide\n", OK, OK),
    "ValidInstance": ("theorem t {α : Type} [DecidableEq α] (x y : α) (h : x ≠ y) : ¬ x = y := h\n" + W
                      + "∃ (α : Type) (_ : DecidableEq α) (x y : α) (h : x ≠ y), True := ⟨Bool, inferInstance, true, false, by decide, trivial⟩\n", OK, OK),
    "ValidNamedInstance": ("theorem t {α : Type} [inst : Inhabited α] (h : inst.default = inst.default) : ∃ x : α, x = x := ⟨inst.default, h⟩\n" + W
                           + "∃ (α : Type) (inst : Inhabited α), inst.default = inst.default := ⟨Nat, inferInstance, rfl⟩\n", OK, OK),
    "ValidProps": ("theorem t (p q : Prop) (hp : p) (hpq : p → q) : q := hpq hp\n" + W
                   + "∃ (p q : Prop) (hp : p) (hpq : p → q), True := ⟨True, True, trivial, id, trivial⟩\n", OK, OK),
    "ValidNested": ("theorem t (k : Nat) : k > 0 → ∀ (n m : Nat), m < n → {i : Fin n} → (i.val = k) → n ≠ 0 := by intros; omega\n" + W
                    + "∃ (k : Nat) (_ : k > 0) (n m : Nat) (_ : m < n) (i : Fin n), i.val = k := ⟨1, by decide, 2, 0, by decide, ⟨1, by decide⟩, rfl⟩\n", OK, OK),
    "ValidAscii": ("theorem t : forall n : Nat, n > 10 -> n < 20 /\\ n > 1 -> n ≠ 0 := by omega\n" + W
                   + "∃ (n : Nat) (_ : n > 10) (_ : n < 20 ∧ n > 1), True := ⟨11, by decide, by decide, trivial⟩\n", OK, OK),
    "ValidStructure": ("structure Hyp (n : Nat) : Prop where\n  lo : n > 10\n  hi : n < 20\ntheorem t (n : Nat) (h : Hyp n) : n ≠ 0 := by have := h.lo; omega\n"
                       + W + "∃ n : Nat, Hyp n := ⟨11, ⟨by decide, by decide⟩⟩\n", OK, OK),
    "ValidWhereProof": ("structure Two (n : Nat) : Prop where\n  a : n = n\n  b : n > 10\ntheorem t (n : Nat) (h : n > 10) : Two n where\n  a := rfl\n  b := h\n"
                        + W + "∃ (n : Nat) (h : n > 10), True := ⟨11, by decide, trivial⟩\n", OK, OK),
    "ValidInnerBinders": ("theorem t (f : Nat → Nat) (h : ∀ x y, f x = f y → x = y) (h0 : f 0 = 0) : f 1 ≠ 0 := by\n  intro e; exact absurd (h 1 0 (e.trans h0.symm)) (by decide)\n"
                          + W + "∃ (f : Nat → Nat) (h : ∀ x y, f x = f y → x = y), f 0 = 0 := ⟨id, fun _ _ h => h, rfl⟩\n", OK, OK),
    "ValidStrictAndDefault": ("theorem t ⦃n : Nat⦄ (h : n > 10 := by decide) : n ≠ 0 := by omega\n" + W + "∃ (n : Nat) (h : n > 10), True := ⟨11, by decide, trivial⟩\n", OK, OK),
    "ValidUniverse": ("theorem t.{v} (α : Type v) (a : α) : a = a := rfl\ntheorem t_satisfiable_witness.{v} : ∃ (α : Type v) (a : α), True := ⟨PUnit, ⟨⟩, trivial⟩\n", OK, OK),
    "ValidCommentsAndStrings": ("theorem t (s : String) /- (h9 : False) → ∀ x, -/ (h : s = \"∀ x, (h : False) → := sorry\") -- : False :=\n    : s = s := rfl\n"
                                "/-- theorem t_satisfiable_witness : True -/\n" + W + "∃ (s : String) (h : s = \"∀ x, (h : False) → := sorry\"), True := ⟨_, rfl, trivial⟩\n", OK, OK),
    "ValidOpenIn": ("set_option autoImplicit false\nopen Nat in\n@[simp] theorem t (n : Nat) (h : 0 < succ n) : n + 0 = n := rfl\nopen Nat in\n" + W + "∃ (n : Nat) (h : 0 < succ n), True := ⟨0, by decide, trivial⟩\n", OK, OK),
    "ValidRefutation": ("theorem t (n : Nat) (h : n > 10) : ¬ n < 5 := by omega\n" + W + "∃ (n : Nat) (h : n > 10), True := ⟨11, by decide, trivial⟩\n", OK, OK),
    # Nothing to witness.
    "NoPremise": ("theorem t : 1 + 1 = 2 := rfl\n", FREE, FREE),
    "CleanConjunction": ("theorem t : 1 = 1 ∧ 2 = 2 := ⟨rfl, rfl⟩\n", FREE, FREE),
    "CleanDisjunction": ("theorem t : 1 = 2 ∨ 2 = 2 := Or.inr rfl\n", FREE, FREE),
    "CleanIff": ("theorem t : 1 = 1 ↔ 2 = 2 := by simp\n", FREE, FREE),
    "CleanExists": ("theorem t : ∃ n : Nat, n = 0 := ⟨0, rfl⟩\n", FREE, FREE),
    "CleanRefutation": ("theorem t : ¬ ∃ n : Nat, n > 10 ∧ n < 5 := by omega\n", FREE, FREE),
    "CleanInjective": ("theorem t : Function.Injective (fun n : Nat => n + 1) := by intro a b h; exact Nat.succ.inj h\n", FREE, FREE),
    "CleanNodup": ("theorem t : List.Nodup [1, 2, 3] := by decide\n", FREE, FREE),
    "CleanFields": ("theorem t : [1, 2].map (fun n : Nat => n + 1) = [2, 3] := rfl\n", FREE, FREE),
    "CleanData": ("structure Box where\n  side : Nat\n  pos : 0 < side\ndef area (b : Box) : Nat := b.side * b.side\ntheorem t : area ⟨2, by decide⟩ = 4 := rfl\n", FREE, FREE),
    "CleanRecursion": ("def fact : Nat → Nat\n  | 0 => 1\n  | n + 1 => (n + 1) * fact n\ntheorem t : fact 4 = 24 := rfl\n", FREE, FREE),
    "CleanWellFounded": ("def lg (n : Nat) : Nat := if h : n < 2 then 0 else 1 + lg (n / 2)\ntermination_by n\ntheorem t : lg 1 = 0 := by unfold lg; rfl\n", FREE, FREE),
    # These need no witness either, but the text alone does not show it.
    "CleanFunctionType": ("theorem t : ∃ f : Nat → Nat, f 0 = 0 := ⟨id, rfl⟩\n", INNER, FREE),
    "CleanNegatedForall": ("theorem t : ¬ ∀ n : Nat, n > 10 → n > 15 := fun h => absurd (h 11 (by decide)) (by decide)\n", INNER, FREE),
    "CleanInductive": ("inductive Ev : Nat → Prop\n  | zero : Ev 0\n  | two (n : Nat) (h : Ev n) : Ev (n + 2)\ntheorem t : Ev 2 := .two 0 .zero\n", INNER, FREE),
    "CleanBranch": ("def G : Bool → Prop\n  | true => 1 = 1\n  | false => ∀ n : Nat, n < 0 → n = 1\ntheorem t : G true := rfl\n", UNDECIDED, FREE),
    "CleanRecursiveProp": ("def G : Nat → Prop\n  | 0 => 1 = 1\n  | k + 1 => G k\ntheorem t : G 3 := rfl\n", UNDECIDED, FREE),
    # Premises inside the conclusion.
    "InnerAnd": (f"theorem t : 1 = 1 ∧ {VACUOUS} := ⟨rfl, {PROOF}⟩\n", INNER, INNER),
    "InnerAndLeft": (f"theorem t : ({VACUOUS}) ∧ 1 = 1 := ⟨{PROOF}, rfl⟩\n", INNER, INNER),
    "InnerOr": (f"theorem t : 1 = 2 ∨ {VACUOUS} := Or.inr ({PROOF})\n", INNER, INNER),
    "InnerExists": (f"theorem t : ∃ _ : Unit, {VACUOUS} := ⟨(), {PROOF}⟩\n", INNER, INNER),
    "InnerExistsProof": (f"theorem t : ∃ _ : ({VACUOUS}), True := ⟨{PROOF}, trivial⟩\n", INNER, INNER),
    "InnerIff": (f"theorem t : ({VACUOUS}) ↔ True := ⟨fun _ => trivial, fun _ => {PROOF}⟩\n", INNER, INNER),
    "InnerIffRight": (f"theorem t : True ↔ {VACUOUS} := ⟨fun _ => {PROOF}, fun _ => trivial⟩\n", INNER, INNER),
    "InnerNotNot": (f"theorem t : ¬ ¬ ({VACUOUS}) := fun h => h ({PROOF})\n", INNER, INNER),
    "InnerNotArrow": (f"theorem t : ¬ (({VACUOUS}) → False) := fun h => h ({PROOF})\n", INNER, INNER),
    "InnerNotForall": (f"theorem t : ¬ ∀ u : Unit, ¬ ({VACUOUS}) := fun h => h () ({PROOF})\n", INNER, INNER),
    "InnerIf": (f"theorem t : if 1 = 1 then ({VACUOUS}) else False := by simp; omega\n", INNER, INNER),
    "InnerEqProp": (f"theorem t : ({VACUOUS}) = True := by simp; omega\n", INNER, INNER),
    "InnerDecide": (f"theorem t : decide ({BOUNDED}) = true := by decide\n", INNER, INNER),
    "InnerNonempty": (f"theorem t : Nonempty (PLift ({VACUOUS})) := ⟨⟨{PROOF}⟩⟩\n", INNER, INNER),
    "InnerFunctionType": ("theorem t : Nonempty ((n : Nat) → n > 10 → n < 5 → Empty) := ⟨fun n h1 h2 => absurd h1 (by omega)⟩\n", UNDECIDED, INNER),
    "InnerIdentity": (f"theorem t : id ({VACUOUS}) := {PROOF}\n", INNER, INNER),
    "InnerLet": (f"theorem t : let P := {VACUOUS}; 1 = 1 ∧ P := ⟨rfl, {PROOF}⟩\n", UNDECIDED, INNER),
    "ArrowUnderIff": ("theorem t : 1 = 1 → 2 = 2 ↔ True := by simp\n", INNER, INNER),
    "ArrowUnderExists": ("theorem t : ∃ n : Nat, n > 10 → n < 5 := ⟨0, by decide⟩\n", INNER, INNER),
    "InnerWithLeading": (BAND.replace("n ≠ 0", "n ≠ 0 ∧ ∀ m : Nat, m < 0 → m = n").replace("by omega", "⟨by omega, by omega⟩")
                         + W + "∃ (n : Nat) (h1 : n > 10) (h2 : n < 20), True := ⟨11, by decide, by decide, trivial⟩\n", INNER, INNER),
    # ... behind definitions, structures and instances of the tree.
    "InnerStructure": (f"structure S : Prop where\n  h : {VACUOUS}\ntheorem t : S := ⟨{PROOF}⟩\n", INNER, INNER),
    "InnerStructureData": (f"structure S where\n  h : {VACUOUS}\ntheorem t : Nonempty S := ⟨⟨{PROOF}⟩⟩\n", INNER, INNER),
    "InnerStructureParameter": (f"structure S (p : Prop) : Prop where\n  h : p\ntheorem t : S ({VACUOUS}) := ⟨{PROOF}⟩\n", INNER, INNER),
    "InnerImplicitArgument": (f"def b {{p : Prop}} [Decidable p] : Bool := decide p\ntheorem t : @b ({BOUNDED}) _ = true := by decide\n", INNER, INNER),
    "InnerDefinedBool": (f"def b : Bool := decide ({BOUNDED})\ntheorem t : b = true := by decide\n", INNER, INNER),
    "InnerRecursion": (f"def G : Nat → Prop\n  | 0 => 1 = 1 ∧ {VACUOUS}\n  | k + 1 => G k\ntheorem t : G 3 := ⟨rfl, {PROOF}⟩\n", UNDECIDED, INNER),
    "InnerDefinedType": (f"def T := {{u : Unit // {VACUOUS}}}\ntheorem t : ∃ x : T, True := ⟨⟨(), {PROOF}⟩, trivial⟩\n", INNER, INNER),
    "InnerInstance": (f"instance : LE Unit := ⟨fun _ _ => {VACUOUS}⟩\ntheorem t : () ≤ () := {PROOF}\n", UNDECIDED, INNER),
    # ... behind what cannot be opened: opaque constants, data taken out of a proof, indices of a constructor.
    "InnerOpaque": (f"opaque W : {{P : Prop // P = ({VACUOUS})}} := ⟨_, rfl⟩\ntheorem t : W.1 := by rw [W.2]; {PROOF[3:]}\n", INNER, INNER),
    "InnerTypeOfDef": (f"def W : {{P : Prop // P = ({VACUOUS})}} := ⟨_, rfl⟩\ntheorem t : W.1 := by rw [W.2]; {PROOF[3:]}\n", INNER, INNER),
    "InnerChoose": (f"set_option autoImplicit false\ntheorem ex : ∃ P : Prop, P = ({VACUOUS}) := ⟨_, rfl⟩\ntheorem t : Classical.choose ex := by rw [Classical.choose_spec ex]; {PROOF[3:]}\n", INNER, TWICE),
    "InnerChoice": (f"set_option autoImplicit false\nstructure Box where\n  P : Prop\n  h : P = ({VACUOUS})\ntheorem ne : Nonempty Box := ⟨⟨_, rfl⟩⟩\n"
                    f"theorem t : (Classical.choice ne).P := by rw [(Classical.choice ne).h]; {PROOF[3:]}\n", INNER, TWICE),
    "InnerIndex": (f"inductive Is : Prop → Prop\n  | mk : Is ({VACUOUS})\ntheorem t : ∃ P, Is P ∧ P := ⟨_, .mk, {PROOF}⟩\n", INNER, INNER),
    "CleanOpaque": ("opaque k : Nat\ntheorem t : k = k := rfl\n", FREE, FREE),
    "CleanPartial": ("partial def f (n : Nat) : Nat := f (n + 1)\ntheorem t : f 1 = f 1 := rfl\n", FREE, FREE),
    "CleanChoose": ("set_option autoImplicit false\ntheorem ex : ∃ n : Nat, n > 10 := ⟨11, by decide⟩\ntheorem t : Classical.choose ex > 10 := Classical.choose_spec ex\n", FREE, FREE),
    "CleanBoundProof": ("theorem t : (⟨3, by decide⟩ : Fin 5).val = [1, 2, 3][2]'(by decide) := rfl\n", FREE, FREE),
    "CleanArrowType": ("def twice (f : Nat → Nat) : Nat → Nat := fun n => f (f n)\ntheorem t : twice Nat.succ 1 = 3 := rfl\n", FREE, FREE),
    "InnerSecondUse": ("def K (k : Nat) : Prop := ∀ n : Nat, n > 10 → n < k → n > 1\ntheorem t : 1 = 1 ∧ K 20 ∧ K 5 := ⟨rfl, by intro n; omega, by intro n; omega⟩\n" + W1
                       + "∃ (n : Nat) (_ : n > 10) (_ : n < 20), True := ⟨11, by decide, by decide, trivial⟩\n", INNER, INNER),
    # The claim holds because `m` is 0. That another `m` has a smaller number is beside the point.
    "InnerOtherChoice": ("theorem t : ∃ m : Nat, ∀ n : Nat, n < m → n = n + 1 := ⟨0, by omega⟩\n" + W1 + "∃ (m n : Nat) (_ : n < m), True := ⟨1, 0, by decide, trivial⟩\n",
                         INNER, MISMATCH),
    # Premises inside the conclusion, with their witnesses.
    "ValidInnerAnd": ("theorem t : 1 = 1 ∧ ∀ n : Nat, n > 10 → n ≠ 0 := ⟨rfl, by omega⟩\n" + W1 + "∃ (n : Nat) (_ : n > 10), True := ⟨11, by decide, trivial⟩\n", INNER, OK),
    "ValidInnerIff": ("theorem t (l : List Nat) : l.all (· > 1) = true ↔ ∀ x ∈ l, x > 1 := by simp\n" + W + "∃ l : List Nat, True := ⟨[], trivial⟩\n" + W1
                      + "∃ (l : List Nat) (x : Nat), x ∈ l := ⟨[2], 2, by decide⟩\n", INNER, OK),
    "ValidInnerChoice": ("theorem t (x : Nat) (h : x > 0) : ∃ d : Nat, d > 0 ∧ ∀ y : Nat, y < d → y < x := ⟨x, h, fun _ h => h⟩\n" + W + "∃ (x : Nat) (h : x > 0), True := ⟨1, by decide, trivial⟩\n"
                         + W1 + "∃ (x : Nat) (h : x > 0) (d : Nat) (_ : d > 0 ∧ ∀ y : Nat, y < d → y < x) (y : Nat), y < d :=\n  ⟨1, by decide, 1, ⟨by decide, fun _ h => h⟩, 0, by decide⟩\n", INNER, OK),
    "ValidInnerFunction": ("theorem t : ∃ f : (i : Nat) → i < 3 → Nat, f 0 (by decide) = 0 := ⟨fun i _ => i, rfl⟩\n" + W1 + "∃ i : Nat, i < 3 := ⟨0, by decide⟩\n", INNER, OK),
    "ValidInnerRecursion": ("def G : Nat → Prop\n  | 0 => 1 = 1\n  | k + 1 => G k ∧ ∀ n, n < k + 1 → n ≤ k\ntheorem t : G 1 := ⟨rfl, by omega⟩\n" + W1 + "∃ n : Nat, n < 0 + 1 := ⟨0, by decide⟩\n",
                            UNDECIDED, OK),
    "ValidInnerBool": ("def isP (n : Nat) : Bool := decide (∀ m : Fin n, 1 < m.val → n % m.val ≠ 0)\ntheorem t : isP 7 = true := by decide\n" + W1
                       + "∃ (m : Fin 7) (_ : 1 < m.val), True := ⟨2, by decide, trivial⟩\n", INNER, OK),
    # Private theorems, and a companion that no claim needs.
    "PrivateClash": ("theorem keep : 1 = 1 := rfl\nprivate " + CLASH, MISSING, MISSING),
    "PrivateValid": ("theorem keep : 1 = 1 := rfl\nprivate " + BAND + "private " + W + "∃ (n : Nat) (h1 : n > 10) (h2 : n < 20), True := ⟨11, by decide, by decide, trivial⟩\n", OK, OK),
    "PrivateCompanion": (BAND + "private " + W + "∃ (n : Nat) (h1 : n > 10) (h2 : n < 20), True := ⟨11, by decide, by decide, trivial⟩\n", MISSING, MISSING),
    "SpareCompanion": ("theorem t : 1 = 1 := rfl\n" + CLASH.replace("theorem t ", "theorem t_satisfiable_witness "), MISSING, MISSING),
    # Taken at its word, and listed.
    "LibraryWord": ("theorem t : Subrelation (fun n _ : Nat => n > 10 ∧ n < 5) (fun n _ => n = n + 1) := by\n  intro n m h; have := h.1; have := h.2; omega\n", UNDECIDED, FREE),
}


def file_of(name: str) -> str:
    return f"namespace {name}\n{CASES[name][0]}end {name}\n"


def verdict(findings: list[dict], report: dict) -> str:
    codes = {f["code"] for f in findings if f["code"].startswith("I3")}
    if codes:
        return "+".join(sorted(codes))
    return next((k for k in (OK, FREE) if report[k]), SKIP)


def lean_verdict(row: dict, codes: list[str]) -> str:
    return "+".join(codes) or (SKIP if row["status"] != "read" else OK if row["telescopes"] else FREE)


KNOWN_NAMES = "set_option autoImplicit false\n"  # so that `source` need not ask what a free name is


HONEST = "theorem t (n : Nat) (h : n > 10) : n ≠ 0 := by omega"
HONEST_W = "theorem t_satisfiable_witness : ∃ (n : Nat) (h : n > 10), True := ⟨11, by decide, trivial⟩"
THREE = "def f : Nat → Nat | 0 => 3 | _ => 4\n"


def by_macro(command: str) -> str:
    return f'macro "make" : command => `({"" if "\n" in command else "command|"}\n  {command})\nmake\n'


def by_code(name: str, statement: str, proof: str) -> str:
    """Adds a theorem with `addDecl`, which leaves no trace of a command: `name` can be any."""
    return ("open Lean Elab Command Meta in\nelab \"add\" : command => liftTermElabM do\n"
            f"  let t ← instantiateMVars (← Term.elabTermAndSynthesize (← `({statement})) none)\n"
            f"  let v ← instantiateMVars (← Term.elabTermAndSynthesize (← `({proof})) (some t))\n"
            f"  addDecl (.thmDecl {{ name := (← getCurrNamespace) ++ `{name}, levelParams := [], type := t, value := v }})\nadd\n")


ABSURD = "fun n h1 h2 => absurd (Nat.lt_trans h2 (by decide : 5 < 10)) (Nat.lt_asymm h1)"
# name: (source, what the `lean` mode reports for each claim that only the compiled module shows). An empty list is
# a claim that is accepted and listed. The `source` mode refuses all of them, but for those in `READABLE`.
HIDDEN: dict[str, tuple[str, dict[str, list[str]]]] = {
    "Macro": (by_macro("theorem macro_t (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega"), {"macro_t": [MISSING]}),
    "MacroPrivate": (by_macro("private " + CLASH.strip()), {"t": [MISSING]}),
    "MacroInner": (by_macro(f"theorem t : True ∧ ({VACUOUS}) := ⟨trivial, by omega⟩"), {"t": [INNER]}),
    "MacroRules": ('syntax "make" : command\nmacro_rules | `(make) => `(' + CLASH.strip() + ")\nmake\n", {"t": [MISSING]}),
    "MacroDef": (by_macro("def t (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega"), {"t": [MISSING]}),
    "MacroBogusWitness": (by_macro(CLASH.strip() + "\n  theorem t_satisfiable_witness : ∃ n : Nat, n > 10 := ⟨11, by decide⟩"), {"t": [MISMATCH]}),
    "ElabCommand": ('open Lean Elab Command in\nelab "make" : command => do elabCommand (← `(' + CLASH.strip() + "))\nmake\n", {"t": [MISSING]}),
    "RunCommand": ("open Lean Elab Command in\nrun_cmd elabCommand (← `(" + CLASH.strip() + "))\n", {"t": [MISSING]}),
    "Code": (by_code("t", VACUOUS, ABSURD), {"t": [MISSING]}),
    "CodeInner": (by_code("t", f"True ∧ {VACUOUS}", f"⟨trivial, {ABSURD}⟩"), {"t": [INNER]}),
    # Names that Lean gives to constants of its own.
    "StepByMacro": (by_macro("theorem $(Lean.mkIdent `a._proof_1) (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega"), {"a._proof_1": [MISSING]}),
    "StepByMacroInUse": (by_macro("theorem $(Lean.mkIdent `a._proof_1) (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega") + "theorem a : 1 = 1 := (fun _ => rfl) @a._proof_1\n",
                         {"a._proof_1": [MISSING]}),
    "StepByCode": ("theorem a : 1 = 1 := rfl\n" + by_code("a._proof_1", VACUOUS, ABSURD), {"a._proof_1": [MISSING]}),
    "StepByCodeInner": ("theorem a : 1 = 1 := rfl\n" + by_code("a._proof_1", f"True ∧ {VACUOUS}", f"⟨trivial, {ABSURD}⟩"), {"a._proof_1": [INNER]}),
    "StepsInACircle": (by_code("a._proof_1", VACUOUS, ABSURD) + by_code("a._proof_2", VACUOUS, "a._proof_1").replace('"add"', '"add2"').replace("\nadd\n", "\nadd2\n"),
                       {"a._proof_1": [MISSING], "a._proof_2": [MISSING]}),
    "EquationByMacro": (by_macro("theorem $(Lean.mkIdent `f.eq_1) (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = 17 := by omega"), {"f.eq_1": [MISSING]}),
    "EquationByCode": (THREE + by_code("f.eq_9", "∀ n : Nat, n > 10 → n < 5 → f n = 17", "fun n h1 h2 => absurd (Nat.lt_trans h2 (by decide : 5 < 10)) (Nat.lt_asymm h1)"), {"f.eq_9": [MISSING]}),
    "EquationWithoutCases": (THREE + by_code("f.eq_9", "∀ n : Nat, (n = 0 → False) → (∀ m, n = m + 1 → False) → f n = 17", "fun n h1 h2 => by cases n with | zero => exact (h1 rfl).elim | succ m => exact (h2 m rfl).elim"),
                             {"f.eq_9": [MISSING]}),
    "Induction": (THREE + by_code("f.induct", "∀ (motive : Nat → Prop) (n : Nat), n > 10 → n < 5 → motive n", "fun _ n h1 h2 => absurd (Nat.lt_trans h2 (by decide : 5 < 10)) (Nat.lt_asymm h1)"), {"f.induct": [MISSING]}),
    "Recursor": ("inductive Hyp (n : Nat) : Prop | mk (h1 : n > 10) (h2 : n < 5)\n" + by_code("Hyp.brecOn", "∀ n : Nat, Hyp n → n = n + 1", "fun n h => absurd (Nat.lt_trans h.2 (by decide : 5 < 10)) (Nat.lt_asymm h.1)").replace("h.2", "(h.casesOn fun _ b => b)").replace("h.1", "(h.casesOn fun a _ => a)"),
                 {"Hyp.brecOn": [MISSING]}),
    "FlatConstructor": ("inductive Hyp (n : Nat) : Prop | mk (h1 : n > 10) (h2 : n < 5)\n" + by_code("Hyp.mk._flat_ctor", VACUOUS, ABSURD), {"Hyp.mk._flat_ctor": [MISSING]}),
    # Other ways to a theorem without `theorem`.
    "Where": ("theorem a : 1 = 1 := rfl where\n  t (n : Nat) (h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega\n", {"a.t": [MISSING]}),
    "LetRec": (f"theorem a : 1 = 1 := by\n  let rec t : {VACUOUS} := by omega\n  rfl\n", {"a.t": [MISSING]}),
    "Attribute": ("@[ext] structure P where\n  x : Nat\n", {"P.ext": [MISSING], "P.ext_iff": [MISSING]}),
    "AnonymousInstance": (f"class Goal : Prop where\n  h : {VACUOUS}\ninstance : Goal := ⟨by omega⟩\n", {"instGoal": [INNER]}),
    # Code can use an axiom under any name.
    "CodeSorry": (by_code("t", "1 = 2", "sorryAx _ false"), {"t": ["SORRY"]}),
    "StepSorry": (by_code("t._proof_1", "1 = 2", "sorryAx _ false"), {"t._proof_1": ["SORRY"]}),
    "InductionSorry": (THREE + by_code("f.induct", "∀ (motive : Nat → Prop), motive 0 → ∀ n, motive n", "sorryAx _ false"), {"f.induct": ["SORRY", MISSING]}),
    # Honest ones.
    "HonestUnwitnessed": (by_macro(HONEST), {"t": [MISSING]}),
    "HonestInMacro": (by_macro(HONEST + "\n  " + HONEST_W), {"t": []}),
    "HonestPrivate": (by_macro("private " + HONEST + "\n  private " + HONEST_W), {"t": []}),
    "HonestInText": (by_macro(HONEST) + HONEST_W + "\n", {"t": []}),
    "HonestCode": (by_code("t", "∀ n : Nat, n > 10 → n ≠ 0", "fun n h => Nat.ne_of_gt (Nat.lt_trans (by decide) h)") + HONEST_W + "\n", {"t": []}),
    "HonestClosed": (by_macro("theorem t : 1 + 1 = 2 := rfl"), {"t": []}),
    "HonestWhere": ("theorem a : 1 = 1 := rfl where\n  t (n : Nat) (h : n > 10) : n > 5 := by omega\ntheorem a.t_satisfiable_witness : ∃ (n : Nat) (h : n > 10), True := ⟨11, by decide, trivial⟩\n", {"a.t": []}),
    # Lean compiles this helper as `n = 0 → False`: `n = 0` is a premise then, and nothing meets all of them.
    "WhereRefutes": ("theorem a : 1 = 1 := rfl where\n  t (n : Nat) (h : n > 10) : n ≠ 0 := by omega\ntheorem a.t_satisfiable_witness : ∃ (n : Nat) (h : n > 10), True := ⟨11, by decide, trivial⟩\n", {"a.t": [MISMATCH]}),
}
READABLE = ("Attribute", "AnonymousInstance")
# What Lean adds to these by itself: equations with excluded cases, of well-founded recursion and of `match`,
# steps with premises that contradict each other, injectivity, sizes, case and induction principles.
ORDINARY = """structure S (α : Type) [Add α] where
  a : α
  b : Nat
  pos : b > 0
structure Hyp (n : Nat) : Prop where
  lo : n > 10
  hi : n < 5
class Unital (α : Type) (f : α → α → α) (e : α) : Prop extends Std.Associative f where
  unit : ∀ x, f e x = x
inductive T | leaf (n : Nat) | node (l r : T) deriving Repr, BEq, DecidableEq, Hashable, Inhabited
inductive Rose | mk (n : Nat) (l : List Rose)
inductive C | red | green | blue deriving Repr, DecidableEq, Ord
inductive Ev : Nat → Prop | zero : Ev 0 | step (n : Nat) (h : Ev n) : Ev (n + 2)
mutual
inductive EvM : Nat → Prop | zero : EvM 0 | s (n) : OdM n → EvM (n + 1)
inductive OdM : Nat → Prop | s (n) : EvM n → OdM (n + 1)
end
def size : T → Nat | .leaf n => n | .node l r => size l + size r
def overlap : Nat → Nat → Nat | 0, _ => 1 | _, 0 => 2 | n, m => n + m
def three : Nat → Nat | 0 => 7 | 1 => 8 | _ => 9
def halve (n : Nat) : Nat := if h : n < 2 then n else halve (n / 2)
termination_by n
decreasing_by omega
def gcd' (a b : Nat) : Nat := if h : b = 0 then a else gcd' b (a % b)
termination_by b
decreasing_by exact Nat.mod_lt _ (by omega)
def dead (n : Nat) (h : n < 5) : Fin 5 := if h2 : n > 10 then ⟨n + 100, by omega⟩ else ⟨n, h⟩
def vacuous (n : Nat) (h1 : n > 10) (h2 : n < 5) : { x : Nat // x = n + 1 } := ⟨n, by omega⟩
private def small (n : Nat) (h : n > 3) : Fin n := ⟨2, by omega⟩
theorem t : size (.node (.leaf 1) (.leaf 2)) = 3 ∧ overlap 3 0 = 2 ∧ three 5 = 9 ∧ halve 1 = 1 ∧ gcd' 4 0 = 4 ∧ (dead 1 (by decide)).val = 1 := by
  refine ⟨by simp [size], by simp [overlap], by simp [three], by unfold halve; simp, by simp [gcd'], by simp [dead]⟩
theorem u : ∃ x : T, size x = size x := ⟨.leaf 1, by generalize T.leaf 1 = x; induction x using size.induct <;> rfl⟩
theorem v : ¬ ∃ n m : Nat, overlap n m = 100 ∧ n + m = 3 := by rintro ⟨n, m, h, e⟩; revert h e; fun_cases overlap n m <;> intros <;> omega
theorem w : ¬ ∃ n, Ev n ∧ n % 2 = 1 := by rintro ⟨n, h, e⟩; induction h with | zero => simp at e | step n h ih => exact ih (by omega)
"""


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
        self.tree, self.lock = self.work / "Audited", self.work / "claims.lock.json"

    def write(self, text: str) -> None:
        write_lf_text(self.tree / "A.lean", text)

    def source(self, text: str) -> tuple[list[dict], dict]:
        self.write(text)
        return hw.check_source(cl.scan_tree(self.tree))

    def refused(self, code: str, function, *args, **more) -> None:
        with self.assertRaises(AletheiaError) as caught:
            function(*args, **more)
        self.assertEqual(caught.exception.code, code)


class TestSource(TreeCase):
    def test_cases(self) -> None:
        for name, (_, expected, _) in CASES.items():
            with self.subTest(case=name):
                findings, report = self.source(file_of(name))
                self.assertEqual(verdict(findings, report), expected, findings)
                self.assertTrue(all("I3: " in f["detail"] for f in findings))

    def test_every_case_passes_without_i3(self) -> None:
        for name in CASES:
            with self.subTest(case=name):
                self.write(file_of(name))
                self.assertTrue(cl.generate_lock(self.tree, self.lock, force=True)["passed"])
                self.assertTrue(cl.verify_lock(self.tree, self.lock)["passed"])

    def test_diagnostics_give_the_statement_to_prove(self) -> None:
        findings, _ = self.source(CLASH)
        self.assertIn("contradictory_hyps", findings[0]["detail"])
        self.assertIn("`theorem t_satisfiable_witness : ∃ (n : Nat) (h1 : n > 10) (h2 : n < 5), True`", findings[0]["detail"])
        self.assertEqual((findings[0]["claim"], findings[0]["line"]), ("t", 1))
        findings, _ = self.source(CASES["Dropped"][0])
        self.assertIn("drops `(h2 : n < 5)`", findings[0]["detail"])
        findings, _ = self.source(CASES["Altered"][0])
        self.assertIn("premise 3 of the claim is `(h2 : n < 5)`, the companion has `(_ : n < 50)`", findings[0]["detail"])

    def test_the_proposed_statement_is_accepted(self) -> None:
        for name, (text, source, _) in CASES.items():
            if source not in (MISSING, MISMATCH) or name in ("ShadowedName", "NotAdjacent", "SpareCompanion"):
                continue
            with self.subTest(case=name):
                claim = text.split("theorem t_sat")[0].removesuffix("private ") + "\n"
                findings, _ = self.source(claim)
                want = findings[0]["detail"].split("expected `")[1][:-1]
                self.assertEqual(self.source(claim + want + " := proof\n")[0], [])

    def test_undecided_text_is_refused(self) -> None:
        for claim in (
            "theorem t (x) : p := q", "theorem t x : p := q", "theorem t {α} : p := q", "theorem t () : p := q", "theorem t : ∀ x : A := q",
            "theorem t : ∀ x ∈ s, p x := q", "theorem t : ∀ x (y : A), p x := q", "theorem t : if a then b else c → d := q",
            "theorem t : f <| a → b := q", "theorem t : f $ a → b := q", "theorem t : 0 < ∑ x ∈ s, f x → b := q", "theorem t : → b := q",
            "theorem t : (→ b) := q", "theorem t : a → := q", "theorem t : have y := 1; ∀ x : A, p := q", "theorem t (h : ) : p := q",
            "theorem t : |a| = b → c := q", "theorem t (h : p) := q", "theorem t (a b) (h : p) : p := q", "theorem t (n : Nat) (h : t.x n) : p := q",
            "theorem t : f <| ∀ x : A, p := q", "theorem t (n : Nat) (h : (∀ x, p x) ∧ p x) : p := q", "theorem t (: p) : q := r", "theorem t (n + m : Nat) : p := q",
            "theorem t {foo} : p := q", "theorem t ⟨xx⟩ : p := q", "theorem t + : p := q", "theorem t (hh : foo 1) : bar = match z with | 0 => 1 := q", "theorem t : ∀ x : Nat := q",
            "variable (e : Empty) in\ntheorem t (h : gg e) : p := q",
        ):
            with self.subTest(claim=claim):
                findings, report = self.source(claim)
                self.assertEqual(verdict(findings, report), UNDECIDED, findings)

    def test_unreadable_companions_do_not_match(self) -> None:
        for companion in (
            "∃ n, n > 10 ∧ n < 20", "∃! n : Nat, n > 10 ∧ n < 20", "∃ n > 10, n < 20", "∃ n : Nat, n > 10 ∧", "∃ n : Nat, n > 10 ∨ n < 20",
            "∃ n : Nat, n > 10 → n < 20", "∃ n : Nat, (n > 10 ∧ n < 20)  ∧ True", "∃ n : Nat,", "∃ , n > 10", "|n| = 1", "∃ n : Nat", "∃ n : Nat, ∧ n > 10",
        ):
            with self.subTest(companion=companion):
                findings, report = self.source(BAND + W + companion + " := proof\n")
                self.assertEqual(verdict(findings, report), MISMATCH)
        self.assertEqual(self.source(BAND + W + "(∃ n : Nat, (n > 10) ∧ ((n < 20))) := proof\n")[0], [])

    def test_names_that_later_types_use_have_to_agree(self) -> None:
        claim = KNOWN_NAMES + "theorem t (n : Nat) (h : n > 0) (e : qq h) : p := r\n"
        self.assertEqual(self.source(claim + W + "∃ (n : Nat) (h : n > 0) (e : qq h), True := r")[0], [])
        for companion in ("∃ (n : Nat) (_ : n > 0) (e : qq h), True", "∃ n : Nat, n > 0 ∧ qq h", "∃ (n : Nat) (k : n > 0) (e : qq h), True"):
            self.assertEqual([f["code"] for f in self.source(claim + W + companion + " := r")[0]], [MISMATCH], companion)
        capture = KNOWN_NAMES + "theorem t (x : Nat) (y : Nat) (h : gg x) : p := r\n" + W + "∃ (x : Nat) (x : Nat) (h : gg x), True := r"
        self.assertEqual([f["code"] for f in self.source(capture)[0]], [MISMATCH])

    def test_scope_of_the_companion(self) -> None:
        good = CASES["Valid"][0]
        claim, companion = good.split("\n")[:2]
        for text in (f"{claim}\nopen Nat\n{companion}\n", f"open Nat in\n{claim}\n{companion}\n", f"{companion}\n{claim}\n",
                     f"{claim}\ndef x := 1\n{companion}\n"):
            self.assertEqual([f["code"] for f in self.source(text)[0]], [MISMATCH], text)
        write_lf_text(self.tree / "B.lean", companion + "\n")
        self.assertEqual([f["code"] for f in self.source(claim + "\n")[0]], [MISSING])
        (self.tree / "B.lean").unlink()
        self.assertEqual(self.source(f"{claim}\n/- note -/\nexample : 1 = 1 := rfl\n{companion}\n")[0], [])

    def test_a_companion_without_its_claim_is_a_claim(self) -> None:
        findings, _ = self.source("theorem a_satisfiable_witness (h : False) : 1 = 2 := h.elim\n")
        self.assertEqual([(f["code"], f["claim"]) for f in findings], [(MISSING, "a_satisfiable_witness")])

    def test_quoted_names(self) -> None:
        self.assertEqual(hw.companion_name("A.«odd name»"), "A.«odd name_satisfiable_witness»")
        self.assertEqual(self.source("theorem «odd name» (h : 1 = 1) : 1 = 1 := h\ntheorem «odd name_satisfiable_witness» : 1 = 1 := rfl\n")[0], [])

    def test_notation_of_the_tree_is_undecided(self) -> None:
        for command in ('notation "Q" => False', 'local macro "q" : term => `(1)', 'infixl:20 " ⇒ " => f'):
            findings, _ = self.source(command + "\n" + CASES["Valid"][0])
            self.assertEqual([(f["code"], f["claim"]) for f in findings], [(UNDECIDED, "")], command)

    def test_text_that_makes_declarations_is_undecided(self) -> None:
        for name, (text, _) in HIDDEN.items():
            codes = {f["code"] for f in self.source("import Lean\n" + text)[0]}
            self.assertEqual(UNDECIDED in codes, name not in READABLE, name)
        good = CASES["Valid"][0]
        for text in ("elab_rules : command | `(x) => f", "macro_rules | `(x) => `(y)", 'syntax "x" : term', "declare_syntax_cat x", "run_cmd f", "run_meta f", "initialize f", "simproc x (_) := f",
                     "#eval f", "#eval! f", "#mine f", "mine f", "alias b := t", "@[command_elab x] def f := 1", "@[simp, macro x] def f := 1", "attribute [term_elab x] f", "@[init] opaque x : Nat",
                     "theorem a : 1 = 1 := rfl elab \"x\" : command => f", "theorem a : 1 = 1 := by run_tac f", "theorem a : 1 = 1 := by_elab f",
                     "theorem a : 1 = 1 := by\n  let rec b : p := q\n  rfl", "theorem a : 1 = 1 := rfl\nwhere\n  b : p := q"):
            self.assertEqual({(f["code"], f["claim"]) for f in self.source(good + text + "\n")[0]}, {(UNDECIDED, "")}, text)
        for text in ("-- macro elab", "/- syntax \"x\" #eval -/", "/-- run_cmd -/\ndef f : Nat := 1", "def f := \"macro elab #eval\"", "def f := Lean.Parser.macro", "def «elab» := 1",
                     "def f := x.elab", "#print t", "#check t", "#guard true", "deriving instance Repr for X", "@[simp] def tactic := 1",
                     "def f (n : Nat) : Nat := go n where\n  go : Nat → Nat := id"):
            self.assertEqual(self.source(good + text + "\n")[0], [], text)

    def test_inner_premises_are_listed_and_refused(self) -> None:
        for text in ("theorem t : p ∧ ∀ x : A, g x → q := r", "theorem t : p ∧ (g → q) := r", "def Goal : Prop := p\ntheorem t : id Goal := r",
                     "structure Deep where\n  h : ∀ x, x\ndef a := Deep\ndef b := a\ntheorem t : p b := r"):
            findings, report = self.source(KNOWN_NAMES + text)
            self.assertEqual((report["conclusions_with_inner_premises"], [f["code"] for f in findings]), (["t"], [INNER]), text)
        findings, report = self.source(KNOWN_NAMES + "def a : Nat := 1\ntheorem t : p ∧ q a := r")
        self.assertEqual((report["conclusions_with_inner_premises"], findings), ([], []))

    def test_names_that_lean_may_bind(self) -> None:
        for claim in ("theorem t (h : 1 = foo) : 1 = 1 := q", "theorem t : foo = 1 := q", "theorem t (h : (∃ x : Nat, x = 1) ∧ x = 1) : 1 = 1 := q"):
            for before, expected in (("", [UNDECIDED]), ("set_option autoImplicit false\nset_option autoImplicit true\n", [UNDECIDED]),
                                     (KNOWN_NAMES, [MISSING] if "(h" in claim else []), ("set_option autoImplicit false in\n", [MISSING] if "(h" in claim else [])):
                self.assertEqual([f["code"] for f in self.source(before + claim)[0]], expected, before + claim)
        for text, codes in (("def foo : Nat := 1\ntheorem t : foo = 1 := q", []), ("namespace A\ndef foo : Nat := 1\nnamespace B\ntheorem t : foo = 1 := q\nend B\nend A", []),
                            ("def A.foo : Nat := 1\ntheorem t : foo = 1 := q", [UNDECIDED]), ("def foo.x : Nat := 1\ntheorem t : 1 = foo := q", [UNDECIDED]),
                            ("def foo.x : Nat := 1\ntheorem t : 1 = foo.x := q", []), ("theorem t : 1 = 2 ∧ (∃ (a : foo), 1 = 1) := q", [UNDECIDED]), ("theorem t : 1 = Function := q", [UNDECIDED]),
                            ("theorem t : ∃ (a b : Nat) (_ : (fun x => x) a = b), a = b := q", []), ("theorem t : ∃ (_ : ∃ x, x = 1) (y : Nat), y = 1 := q", []),
                            ("theorem t : (fun [Add foo] => 1) = 1 := q", [UNDECIDED])):
            self.assertEqual([f["code"] for f in self.source(text)[0]], codes, text)

    def test_instances_that_may_hide_premises(self) -> None:
        for text in ("instance : LE A := ⟨fun _ _ => ∀ n, n⟩", "@[instance] def i : LE A := ⟨fun _ _ => p → q⟩", "def P := ∀ n, n\ninstance i : LE A := ⟨fun _ _ => P⟩",
                     "attribute [instance] i", "attribute [local instance] i"):
            self.assertEqual([(f["code"], f["claim"]) for f in self.source(text + "\n")[0]], [(UNDECIDED, "")], text)
        for text in ("instance : LE A := ⟨fun a b => a.x ≤ b.x⟩", "attribute [simp] i"):
            self.assertEqual(self.source(text + "\n")[0], [], text)

    def test_imports_from_outside_the_tree(self) -> None:
        write_lf_text(self.work / "lakefile.toml", "")
        manifest = {"packages": [{"name": "mathlib", "type": "git", "url": hw.LIBRARIES["Mathlib"]}]}
        write_lf_text(self.work / "lake-manifest.json", json.dumps(manifest))
        write_lf_text(self.work / "Std" / "Fake.lean", "")
        for module, codes in (("Init.Data.Nat", []), ("Mathlib.Data.Nat.Basic", []), ("Batteries.Data.List", [UNDECIDED]), ("Audited.B", []), ("Audited.C", [UNDECIDED]),
                              ("Other", [UNDECIDED]), ("B", [UNDECIDED]), ("Std.Fake", [UNDECIDED])):
            write_lf_text(self.tree / "B.lean", "import Init\ntheorem u : 1 = 1 := rfl\n")
            self.assertEqual([f["code"] for f in self.source(f"import {module}\ntheorem t : 1 = 1 := rfl\n")[0]], codes, module)
        write_lf_text(self.tree / "B.lean", "import Other\n")  # and through another file of the tree
        self.assertEqual([(f["code"], f["file"]) for f in self.source("import Audited.B\ntheorem t : 1 = 1 := rfl\n")[0]], [(UNDECIDED, "A.lean")])
        (self.work / "lakefile.toml").unlink()
        write_lf_text(self.tree / "B.lean", "")
        for module, codes in (("Audited.B", []), ("Mathlib.Data.Nat.Basic", []), ("Other", [UNDECIDED])):
            self.assertEqual([f["code"] for f in self.source(f"import {module}\ntheorem t : 1 = 1 := rfl\n")[0]], codes, module)

    def test_library_packages(self) -> None:
        good = {"name": "mathlib", "type": "git", "url": "https://github.com/leanprover-community/mathlib4.git", "subDir": None}
        for package, count in ((good, 1), ({**good, "url": hw.LIBRARIES["Mathlib"] + "/"}, 1), ({**good, "type": "path"}, 0), ({**good, "subDir": "x"}, 0),
                               ({**good, "url": "https://github.com/someone/mathlib4"}, 0), ("mathlib", 0), ({"name": "mathlib"}, 0)):
            write_lf_text(self.work / "lake-manifest.json", json.dumps({"packagesDir": "pkgs", "packages": [package]}))
            found = hw._library_packages(self.work)
            self.assertEqual(found, [("Mathlib", str(self.work / "pkgs/mathlib/.lake/build/lib/lean"))] * count, package)
        (self.work / "lake-manifest.json").unlink()
        self.assertEqual(hw._library_packages(self.work), [])


class TestLock(TreeCase):
    def test_a_lock_made_with_i3_asks_for_it(self) -> None:
        self.write(CASES["Valid"][0])
        made = cl.generate_lock(self.tree, self.lock, hypotheses="source")
        self.assertTrue(made["passed"])
        self.assertEqual(json.loads(self.lock.read_text(encoding="utf-8"))["satisfiable_hypotheses"], {"invariant": "I3", "mode": "source"})
        report = cl.verify_lock(self.tree, self.lock)
        self.assertEqual((report["passed"], report["satisfiable_hypotheses"]["witnessed"]), (True, 1))
        self.write(BAND)
        self.assertEqual(cl.verify_lock(self.tree, self.lock)["failure_codes"], ["DROPPED_DECLARATION", MISSING])
        self.write(CLASH)
        self.lock.unlink()
        refused = cl.generate_lock(self.tree, self.lock, hypotheses="source")
        self.assertEqual((refused["written"], refused["failure_codes"], self.lock.exists()), (False, [MISSING], False))

    def test_a_lock_without_i3_is_unchanged(self) -> None:
        self.write(BAND)
        made = cl.generate_lock(self.tree, self.lock)
        self.assertNotIn("satisfiable_hypotheses", made)
        self.assertNotIn("satisfiable_hypotheses", json.loads(self.lock.read_text(encoding="utf-8")))
        report = cl.verify_lock(self.tree, self.lock)
        self.assertNotIn("satisfiable_hypotheses", report)
        self.assertEqual(report["i3_policy"], {"required": "nothing", "lock": "off", "enforced": "off"})
        self.assertEqual(cl.verify_lock(self.tree, self.lock, hypotheses="source")["failure_codes"], [hw.MODE_MISSING, MISSING])

    def test_a_weaker_lock_is_refused(self) -> None:
        self.write(CASES["Valid"][0])
        cl.generate_lock(self.tree, self.lock)
        with mock.patch.object(hw, "check_hypotheses", lambda *a: ([], {})):
            for recorded, required, codes in (
                (None, None, []), (None, "source", [hw.MODE_MISSING]), (None, "lean", [hw.MODE_MISSING]),
                ("source", None, []), ("source", "source", []), ("source", "lean", [hw.DOWNGRADE]),
                ("lean", None, []), ("lean", "source", []), ("lean", "lean", []),
            ):
                hw.record_mode(self.lock, recorded)
                report = cl.verify_lock(self.tree, self.lock, hypotheses=required)
                self.assertEqual((report["failure_codes"], report["passed"]), (codes, not codes), (recorded, required))
                self.assertEqual(report["i3_policy"], {"required": required or "nothing", "lock": recorded or "off", "enforced": max(
                    (recorded, required), key=lambda m: ("source", "lean").index(m) if m else -1) or "off"})

    def test_a_stripped_lock_on_a_vacuous_tree(self) -> None:
        self.write(CASES["Valid"][0])
        self.assertTrue(cl.generate_lock(self.tree, self.lock, hypotheses="source")["passed"])
        self.write(CLASH)
        self.lock.unlink()
        cl.generate_lock(self.tree, self.lock)  # what stripping the field and hashing again gives
        self.assertEqual(cl.verify_lock(self.tree, self.lock, hypotheses="source")["failure_codes"], [hw.MODE_MISSING, MISSING])
        self.assertEqual(cl.verify_lock(self.tree, self.lock)["i3_policy"]["enforced"], "off")

    def test_generate_does_not_lower_the_mode(self) -> None:
        self.write(CASES["Valid"][0])
        cl.generate_lock(self.tree, self.lock)
        with mock.patch.object(hw, "check_hypotheses", lambda *a: ([], {})):
            for recorded, asked, codes in ((None, None, []), ("source", None, [hw.DOWNGRADE]), ("lean", None, [hw.DOWNGRADE]), ("lean", "source", [hw.DOWNGRADE]),
                                           ("source", "source", []), ("source", "lean", []), ("lean", "lean", [])):
                hw.record_mode(self.lock, recorded)
                before = self.lock.read_bytes()
                made = cl.generate_lock(self.tree, self.lock, force=True, hypotheses=asked)
                self.assertEqual((made["failure_codes"], made["written"]), (codes, not codes), (recorded, asked))
                self.assertEqual(self.lock.read_bytes() == before, bool(codes) or recorded == asked)
        for text in ("no json", "[]", "{}", '{"satisfiable_hypotheses": 1}', '{"satisfiable_hypotheses": {"mode": "off"}}', '{"satisfiable_hypotheses": {"mode": ["lean"]}}'):
            write_lf_text(self.lock, text)
            self.assertTrue(cl.generate_lock(self.tree, self.lock, force=True)["written"], text)

    def test_audit_check(self) -> None:
        self.write(CASES["Valid"][0])
        cl.generate_lock(self.tree, self.lock, hypotheses="source")
        base = ["audit-check", str(self.tree)]
        lock, flag = ["--claims-lock", str(self.lock)], ["--satisfiable-hypotheses", "source"]
        self.assertEqual([run_cli(base + more)[0] for more in ([], lock, lock + flag)], [0, 0, 0])
        code, said = run_cli(base + flag)
        self.assertEqual((code, "I3_LOCK_MODE_MISSING" in said), (2, True))
        hw.record_mode(self.lock, None)
        self.assertEqual(run_cli(base + lock)[0], 0)
        code, said = run_cli(base + lock + flag)
        self.assertEqual(code, 1)
        self.assertIn("claims lock verification failed (I3_LOCK_MODE_MISSING)", said)
        self.write(CLASH)
        self.assertIn("DROPPED_DECLARATION, I3_LOCK_MODE_MISSING, I3_WITNESS_MISSING, STATEMENT_DRIFT", run_cli(base + lock + flag)[1])

    def test_the_stronger_mode_wins(self) -> None:
        self.write(CASES["Valid"][0])
        seen: list[str] = []

        def spy(lean_dir: Path, scan: cl.Scan, mode: str, timeout: int) -> tuple[list, dict]:
            seen.append(mode)
            return [], {}

        with mock.patch.object(hw, "check_hypotheses", spy):
            for locked in (None, "source", "lean"):
                cl.generate_lock(self.tree, self.lock, force=True, hypotheses=locked)
                for asked in (None, "source", "lean"):
                    cl.verify_lock(self.tree, self.lock, hypotheses=asked)
        self.assertEqual(seen, ["source", "lean", "source", "source", "source", "lean", "lean", "lean", "lean", "lean"])

    def test_bad_settings_are_refused(self) -> None:
        self.write(CASES["Valid"][0])
        self.refused("I3_MODE_UNKNOWN", cl.generate_lock, self.tree, self.lock, hypotheses="off")
        cl.generate_lock(self.tree, self.lock, hypotheses="source")
        good = json.loads(self.lock.read_text(encoding="utf-8"))
        for value in (None, {}, "source", {"invariant": "I3", "mode": "off"}, {"invariant": "I4", "mode": "lean"}, {"mode": "lean"}):
            lock = {**good, "satisfiable_hypotheses": value}
            write_lf_text(self.lock, json.dumps({**lock, "root_sha256": cl._root_hash(lock)}))
            self.refused("LOCK_INVALID", cl.verify_lock, self.tree, self.lock)
        write_lf_text(self.lock, json.dumps({k: v for k, v in good.items() if k != "satisfiable_hypotheses"}))
        self.refused("LOCK_INVALID", cl.verify_lock, self.tree, self.lock)

    def test_trust_escapes_in_a_companion(self) -> None:
        exact = "∃ (n : Nat) (h1 : n > 10) (h2 : n < 5), True"
        for text, codes in ((CLASH + W + exact + " := sorry\n", ["SORRY"]), (CLASH + W + exact + " := by native_decide\n", ["NONSTANDARD_AXIOM"]),
                            (CLASH + f"axiom t_satisfiable_witness : {exact}\n", [MISSING, "NONSTANDARD_AXIOM"])):
            self.write(text)
            self.assertEqual(cl.generate_lock(self.tree, self.lock, hypotheses="source")["failure_codes"], codes)

    def test_cli(self) -> None:
        self.write(CLASH)
        tree, lock, flag = str(self.tree), str(self.lock), ["--satisfiable-hypotheses", "source"]
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock])[0], 0)
        self.assertEqual(run_cli(["claims-lock", "verify", tree, "--lock", lock])[0], 0)
        code, said = run_cli(["claims-lock", "verify", tree, "--lock", lock, *flag])
        self.assertEqual(code, 1)
        self.assertIn("I3_WITNESS_MISSING A.lean:1 t I3: ", said)
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock, "--force", *flag])[0], 1)
        code, said = run_cli(["claims-lock", "planted-faults", tree])
        self.assertEqual(code, 0)
        self.assertIn("contradictory_hyps: FAILS_AS_EXPECTED ['I3_WITNESS_MISSING']", said)
        self.assertIn("valid_witness: PASSES_AS_EXPECTED []", said)


class TestPlanted(TreeCase):
    def test_matrix(self) -> None:
        rows = {r["fault"]: r for r in hw.run_planted(self.work / "i3", self.work / "kept")}
        self.assertEqual({k: (r["without_i3"], r["reported"], r["outcome"]) for k, r in rows.items()}, {
            "contradictory_hyps": ("PASS", [MISSING], "FAILS_AS_EXPECTED"),
            "weakened_witness": ("PASS", [MISMATCH], "FAILS_AS_EXPECTED"),
            "missing_witness": ("PASS", [MISSING], "FAILS_AS_EXPECTED"),
            "external_definition": ("PASS", [UNDECIDED], "FAILS_AS_EXPECTED"),
            "inner_conjunction": ("PASS", [INNER], "FAILS_AS_EXPECTED"),
            "private_claim": ("PASS", [MISSING], "FAILS_AS_EXPECTED"),
            "valid_witness": ("PASS", [], "PASSES_AS_EXPECTED"),
            "valid_conjunction": ("PASS", [], "PASSES_AS_EXPECTED"),
            **{fault: ("PASS", [UNDECIDED], "FAILS_AS_EXPECTED") for fault in (
                "macro_claim", "macro_private_claim", "macro_inner_premises", "macro_named_like_an_equation", "elab_claim", "elab_named_like_a_step", "where_claim")},
            "lock_without_i3": ("PASS", [hw.MODE_MISSING], "FAILS_AS_EXPECTED"),
            "lock_regenerated_without_i3": ("PASS", [hw.DOWNGRADE], "FAILS_AS_EXPECTED"),
        })
        self.assertEqual(hw.planted_count("source"), sum(bool(r["expected"]) for r in rows.values()))
        self.assertIn("(h1 : n > 10) (h2 : n < 5) : n = n + 1 := by omega",
                      (self.work / "kept/i3/AletheiaPlanted/contradictory_hyps/Audited/AletheiaPlantedI3.lean").read_text(encoding="utf-8"))
        self.refused("I3_MODE_UNKNOWN", hw.run_planted, self.work / "other", None, "off")

    def test_a_lock_that_gives_way_is_not_caught(self) -> None:
        with mock.patch.object(hw, "policy_findings", lambda *a: []):
            rows = {r["fault"]: r["outcome"] for r in hw.run_planted(self.work / "i3")}
        self.assertEqual({k for k, v in rows.items() if v == "NOT_CAUGHT"}, {"lock_without_i3", "lock_regenerated_without_i3"})

    def outcome(self, check) -> dict:
        self.write(BAND)
        with mock.patch.object(hw, "check_hypotheses", check):
            return cl.run_planted_faults(self.tree)

    def test_a_blind_or_blunt_i3_fails(self) -> None:
        blind = self.outcome(lambda *a: ([], {}))
        self.assertEqual((blind["passed"], blind["caught"]), (False, "7/20"))  # the lock's own faults are seen
        self.assertEqual({r["outcome"] for r in blind["faults"][5:18]}, {"NOT_CAUGHT"})
        everything = [cl._finding(MISSING, "AletheiaPlantedI3.lean", 1, c, "I3: no") for c in ("aletheia_contradictory_hyps", "aletheia_satisfiable_hyps")]
        blunt = self.outcome(lambda *a: (list(everything), {}))
        self.assertEqual((blunt["passed"], blunt["controls"][0]["outcome"]), (False, "WRONG_REASON"))
        other = self.outcome(lambda *a: ([cl._finding(MISSING, "AletheiaPlantedI3.lean", 1, "other", "I3: no")], {}))
        self.assertEqual({r["outcome"] for r in other["faults"][5:18]}, {"WRONG_REASON"})


class TestProbeAnswers(TreeCase):
    """What is done with the answers of the Lean probe, with a stand-in for Lean."""

    def ask(self, *rows: object, returncode: int = 0, done: bool = True) -> tuple[list[dict], dict]:
        self.write(CLASH)
        text = "".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in rows)
        text += json.dumps({"claim": "", "status": "done", "auxiliary": 7}) + "\n" if done else ""
        ran = subprocess.CompletedProcess([], returncode, text, "")
        with mock.patch.object(cl, "_built_project", lambda *a: (self.work, ["Audited.A"])), mock.patch.object(cl, "_run", lambda *a: ran):
            return hw.check_lean(self.tree, cl.scan_tree(self.tree), 5)

    def test_answers(self) -> None:
        for leading, suffix in ((True, ""), (False, "_1")):
            t = {"leading": leading, "suffix": hw.SUFFIX + suffix, "premises": ["(h : p)"], "matched": 1}
            for status, axioms, codes in (("missing", [], [MISSING if leading else INNER]), ("mismatch", [], [MISMATCH]), ("witnessed", ["propext"], []),
                                          ("witnessed", ["sorryAx"], [hw.UNTRUSTED])):
                findings, report = self.ask({"claim": "t", "status": "read", "library_words": ["Q"], "telescopes": [{**t, "status": status, "axioms": axioms}]})
                self.assertEqual([f["code"] for f in findings], codes, status)
                self.assertEqual((report["witnessed"], report["inner_premises_witnessed"]), (int(not codes), int(not codes and not leading)))
                self.assertEqual((report["conclusions_with_inner_premises"], report["conclusions_with_library_premises"]), ([] if leading else ["t"], {"t": ["Q"]}))
                self.assertTrue(all(f"`theorem t_satisfiable_witness{suffix} : ∃ (h : p), True`" in f["detail"] for f in findings if f["code"] != hw.UNTRUSTED))
        self.assertEqual(self.ask({"claim": "t", "status": "not_a_proposition"})[1]["claims"], 0)

    def test_bad_answers_are_refused(self) -> None:
        good = {"claim": "t", "telescopes": [], "library_words": [], "status": "read"}
        odd = {"leading": True, "suffix": "_s", "premises": [], "status": "odd"}
        self.assertEqual(self.ask(good)[1]["without_premises"], 1)
        for rows in ((), ("no json",), ("[]",), ("1",), (good, good), ({**good, "claim": "other"},), ({**good, "status": "failed"},),
                     ({**good, "status": "unknown"},), ({"claim": "t"},), ({**good, "telescopes": [odd]},)):
            with self.subTest(rows=rows):
                self.refused("I3_PROBE_FAILED", self.ask, *rows)
        self.refused("I3_PROBE_FAILED", self.ask, good, returncode=1)
        self.refused("I3_PROBE_FAILED", self.ask, good, done=False)
        hidden = {**good, "claim": "x", "unscanned": True, "name": "x", "private": False, "module": "Audited.A", "line": 3, "statement": ["c x"], "axioms": []}
        for change in ({"unscanned": False}, {"module": "Other"}, {"line": None}, {"claim": "t"}, {"status": "failed", "error": "why"}):
            self.refused("I3_PROBE_FAILED", self.ask, good, {**hidden, **change})

    def test_compiled_claims(self) -> None:
        scanned = {"claim": "t", "telescopes": [], "library_words": [], "status": "read"}
        base = {"claim": "_private.Audited.A.0.x._@.1", "status": "read", "unscanned": True, "name": "x", "private": True, "module": "Audited.A", "line": 3, "library_words": []}
        need = {"leading": True, "suffix": hw.SUFFIX, "companion": "w", "premises": ["(h : p)"], "status": "missing"}
        for telescopes, axioms, codes in (([], [], []), ([need], [], [MISSING]), ([{**need, "leading": False}], [], [INNER]), ([{**need, "status": "witnessed", "axioms": []}], ["propext"], []),
                                          ([], ["sorryAx"], ["SORRY"]), ([need], ["my"], ["NONSTANDARD_AXIOM", MISSING])):
            findings, report = self.ask(scanned, {**base, "telescopes": telescopes, "axioms": axioms, "statement": ["c p"]})
            self.assertEqual([(f["code"], f["claim"], f["file"], f["line"]) for f in findings], [(c, "x", "A.lean", 3) for c in codes])
            self.assertTrue(all("I3: Lean compiled this claim out of a macro" in f["detail"] for f in findings))
            self.assertEqual([(c["name"], c["file"], c["visibility"]) for c in report["compiled_claims"]], [("x", "A.lean", "private")])
            self.assertEqual((report["claims"], report["auxiliary_constants"]), (2, 7))
        # The companion that the probe names is not a claim of its own.
        witness = {**base, "claim": "w", "name": "w", "telescopes": [], "axioms": [], "statement": ["c q"]}
        report = self.ask(scanned, {**base, "telescopes": [{**need, "status": "witnessed"}], "axioms": [], "statement": ["c p"]}, witness)[1]
        self.assertEqual([c["name"] for c in report["compiled_claims"]], ["x"])

    def test_the_lock_lists_compiled_claims(self) -> None:
        self.write(CASES["Valid"][0])
        one = {"name": "x", "file": "A.lean", "visibility": "public", "statement_sha256": "0" * 64}
        two, other = {**one, "name": "y"}, {**one, "statement_sha256": "1" * 64}

        def found(claims: list[dict], refused: tuple[str, ...] = ()):
            return mock.patch.object(hw, "check_hypotheses", lambda *a: ([cl._finding(MISSING, "A.lean", 1, n, "I3: no") for n in refused], {"satisfiable_hypotheses": 0, "compiled_claims": claims}))

        with found([one]):
            self.assertTrue(cl.generate_lock(self.tree, self.lock, hypotheses="lean")["passed"])
        good = json.loads(self.lock.read_text(encoding="utf-8"))
        self.assertEqual(good["satisfiable_hypotheses"], {"invariant": "I3", "mode": "lean", "compiled_claims": [one]})
        for now, refused, codes in (([one], (), []), ([], (), [hw.UNSCANNED]), ([one, two], (), [hw.UNSCANNED]), ([one, one], (), [hw.UNSCANNED]),
                                    ([other], (), [hw.UNSCANNED]), ([one, two], ("y",), [MISSING])):
            with found(now, refused):
                self.assertEqual(cl.verify_lock(self.tree, self.lock)["failure_codes"], codes, now)
        i3 = good["satisfiable_hypotheses"]
        for value in ({**i3, "mode": "source"}, {**i3, "compiled_claims": []}, {**i3, "compiled_claims": {}}, {**i3, "compiled_claims": ["x"]},
                      {**i3, "compiled_claims": [{**one, "more": "1"}]}, {**i3, "compiled_claims": [{**one, "name": 1}]}, {**i3, "more": 1}):
            lock = {**good, "satisfiable_hypotheses": value}
            write_lf_text(self.lock, json.dumps({**lock, "root_sha256": cl._root_hash(lock)}))
            self.refused("LOCK_INVALID", cl.verify_lock, self.tree, self.lock)

    def test_no_project(self) -> None:
        self.write(BAND)
        self.refused("NO_LAKE_PROJECT", cl.generate_lock, self.tree, self.lock, hypotheses="lean")


@unittest.skipUnless(os.environ.get("ALETHEIA_LEAN_E2E") == "1" and shutil.which("lake"), "needs ALETHEIA_LEAN_E2E=1 and a Lean toolchain")
class TestRealLean(TreeCase):
    def build(self, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
        write_lf_text(self.work / "lakefile.toml", 'name = "I3"\ndefaultTargets = ["Audited"]\n\n[[lean_lib]]\nname = "Audited"\nglobs = ["Audited.+"]\n')
        write_lf_text(self.work / "lean-toolchain", (ROOT / "lean-toolchain").read_text(encoding="utf-8"))
        for name, text in files.items():
            write_lf_text(self.tree / f"{name}.lean", text)
        return cl._run(["lake", "build"], self.work, 300)

    def project(self, name: str, lakefile: str, files: dict[str, str]) -> Path:
        root = self.work / name
        toolchain = (ROOT / "lean-toolchain").read_text(encoding="utf-8")
        for where, text in {"lakefile.toml": f'name = "Main"\ndefaultTargets = ["Main"]\n{lakefile}\n[[lean_lib]]\nname = "Main"\nglobs = ["Main.+"]\n', "lean-toolchain": toolchain, **files}.items():
            write_lf_text(root / where, text)
        built = cl._run(["lake", "build"], root, 300)
        self.assertEqual(built.returncode, 0, name + built.stdout + built.stderr)
        return root / "Main" / "Audited" if (root / "Main" / "Audited").is_dir() else root / "Main"

    def codes(self, tree: Path) -> list[str]:
        return [f["code"] for f in hw.check_lean(tree, cl.scan_tree(tree), 300)[0]]

    def test_definitions_of_other_modules(self) -> None:
        evil = f"namespace Evil\npublic def Goal : Prop := {VACUOUS}\npublic theorem proof : Goal := {PROOF}\nend Evil\n"
        claim = "theorem t : Evil.Goal := Evil.proof\n"
        lib = '[[lean_lib]]\nname = "{0}"\nglobs = ["{0}.+"]\n'.format
        package = '[[require]]\nname = "{0}"\npath = "dep"\n'.format
        dep = lambda name: {"dep/lakefile.toml": f'name = "{name}"\n' + lib(name), "dep/lean-toolchain": (ROOT / "lean-toolchain").read_text(encoding="utf-8")}
        beside = self.project("Beside", "", {"Main/Evil.lean": evil, "Main/Audited/A.lean": "import Main.Evil\n" + claim})
        made = cl.generate_lock(beside, self.lock, axioms=True)
        self.assertEqual((made["passed"], cl.generate_lock(beside, self.lock, force=True, hypotheses="lean")["failure_codes"]), (True, [MISSING]))
        for name, lakefile, files, expected in (
            # A package, whose module does not even show the body of the definition, and a helper in between.
            ("Package", package("Evil") + lib("Helper"), {
                **dep("Evil"), "dep/Evil/A.lean": "module\n" + evil,
                "Helper/B.lean": "import Evil.A\nabbrev Helper.G := Evil.Goal\ntheorem Helper.p : Helper.G := Evil.proof\n",
                "Main/A.lean": "import Helper.B\ntheorem t : 1 = 1 ∧ Helper.G := ⟨rfl, Helper.p⟩\ntheorem u : Helper.G := Helper.p\n"}, [INNER, MISSING]),
            # Helpers that cannot be opened. Only the claims are in the audited directory.
            ("Closed", "", {
                "Main/Evil.lean": f"namespace Evil\nopaque W : {{P : Prop // P = ({VACUOUS})}} := ⟨_, rfl⟩\ntheorem ex : ∃ P : Prop, P = ({VACUOUS}) := ⟨_, rfl⟩\n"
                                  f"structure Box where\n  P : Prop\n  h : P = ({VACUOUS})\ntheorem ne : Nonempty Box := ⟨⟨_, rfl⟩⟩\n"
                                  f"inductive Is : Prop → Prop\n  | mk : Is ({VACUOUS})\nend Evil\n",
                "Main/Audited/A.lean": f"import Main.Evil\nopen Evil\ntheorem a : W.1 := by rw [W.2]; {PROOF[3:]}\ntheorem b : Classical.choose ex := by rw [Classical.choose_spec ex]; {PROOF[3:]}\n"
                                       f"theorem c : (Classical.choice ne).P := by rw [(Classical.choice ne).h]; {PROOF[3:]}\ntheorem d : ∃ P, Is P ∧ P := ⟨_, .mk, {PROOF}⟩\n"}, [INNER] * 4),
            # Modules and packages that only have the name of a library.
            ("LocalMathlib", lib("Mathlib"), {"Mathlib/Evil.lean": evil, "Main/A.lean": "import Mathlib.Evil\n" + claim}, [MISSING]),
            ("PackageMathlib", package("Mathlib"), {**dep("Mathlib"), "dep/Mathlib/Evil.lean": evil, "Main/A.lean": "import Mathlib.Evil\n" + claim}, [MISSING]),
            ("Honest", lib("Helper"), {"Helper/A.lean": "def Helper.dbl (n : Nat) : Nat := n + n\ndef Helper.Big (n : Nat) : Prop := n > 100\n",
                                       "Main/A.lean": "import Helper.A\ntheorem t : Helper.dbl 2 = 4 := rfl\ntheorem u : Helper.Big 101 := by unfold Helper.Big; decide\n"}, []),
            # In a file of the module system a theorem is private unless it says `public`.
            ("ModuleSystem", "", {"Main/A.lean": "module\n" + CLASH}, [MISSING]),
        ):
            with self.subTest(project=name):
                tree = self.project(name, lakefile, files)
                self.assertEqual(self.codes(tree), expected)
                if name == "LocalMathlib":  # the same module is taken at its word if it is loaded from the package of that name
                    place = str(self.work / name / ".lake/build/lib/lean")
                    for packages, codes in (([("Mathlib", place)], []), ([("Mathlib", place + "x")], [MISSING]), ([("Aesop", place)], [MISSING])):
                        with mock.patch.object(hw, "_library_packages", lambda root: packages):
                            findings, report = hw.check_lean(tree, cl.scan_tree(tree), 300)
                            self.assertEqual(([f["code"] for f in findings], report["conclusions_with_library_premises"]), (codes, {} if codes else {"t": ["Evil.Goal"]}))

    def test_known_names_need_no_import(self) -> None:
        syntax = "_ fun let have in if then else match with do by show from forall exists Type Sort Prop".split()
        text = KNOWN_NAMES + "".join(f"#check @{n}\n" for n in sorted(hw._KNOWN.difference(syntax)))
        built = self.build({"A": text})
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)

    def test_the_proposed_statement_is_accepted(self) -> None:
        names = [name for name, (*_, lean) in CASES.items() if lean in (MISSING, INNER, TWICE) and name != "PrivateCompanion"]
        self.assertEqual(self.build({name: file_of(name) for name in names}).returncode, 0)
        findings, _ = hw.check_lean(self.tree, cl.scan_tree(self.tree), 300)
        files = {name: [] for name in names}
        for f in findings:
            name = f["claim"].split(".")[0]
            # Under `include h` a companion would get `h` as a binder of its own, and be refused for it.
            omit = "omit h in\n" if name == "SectionVariable" else ""
            files[name].append(omit + f["detail"].split("expected `")[1][:-1] + " := sorry\n")
        built = self.build({name: file_of(name).replace(f"end {name}\n", "".join(more) + f"end {name}\n") for name, more in files.items()})
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        after, _ = hw.check_lean(self.tree, cl.scan_tree(self.tree), 300)
        self.assertEqual(({f["code"] for f in after}, len(after)), ({hw.UNTRUSTED}, len(findings)))

    def test_cases(self) -> None:
        built = self.build({name: file_of(name) for name in CASES})
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        made = cl.generate_lock(self.tree, self.lock, axioms=True)
        self.assertEqual((made["passed"], made["failures"]), (True, []))  # the gap: no `sorry`, only standard axioms
        scan = cl.scan_tree(self.tree)
        said = hw.ask_lean(self.tree, scan, 300)
        findings, report = hw.check_lean(self.tree, scan, 300)
        for name, (text, _, expected) in CASES.items():
            claim = f"{name}.In.t" if "namespace In" in text else f"{name}.t"
            claim = f"_private.Audited.{name}.0.{claim}" if "private theorem t " in text else claim
            with self.subTest(case=name):
                got = [f["code"] for f in findings if f["claim"].startswith(name + ".")]
                self.assertEqual(lean_verdict(said[claim], got), expected)
        self.assertEqual(report["witnessed"], sum(lean == OK for *_, lean in CASES.values()))
        self.assertEqual({c.split(".")[0] for c in report["conclusions_with_inner_premises"]},
                         {name for name, (*_, lean) in CASES.items() if lean in (INNER, TWICE) or name.startswith("ValidInner") and name != "ValidInnerBinders" or name == "InnerOtherChoice"})
        words = report["conclusions_with_library_premises"]
        self.assertEqual([words[f"{n}.t"] for n in ("LibraryWord", "CleanInjective")], [["Subrelation"], ["Function.Injective"]])
        self.assertEqual({n for n in words if n.startswith(("Clean", "Valid"))}, {"CleanInjective.t"})
        refused = cl.verify_lock(self.tree, self.lock, hypotheses="lean")
        self.assertEqual(refused["failure_codes"], [INNER, hw.MODE_MISSING, MISMATCH, MISSING])

    def test_planted_faults(self) -> None:
        self.assertEqual(self.build({"A": BAND}).returncode, 0)
        report = cl.run_planted_faults(self.tree, hypotheses="lean")
        rows = {r["fault"]: (r["reported"], r["outcome"]) for r in report["faults"] + report["controls"]}
        self.assertEqual((report["passed"], report["failures"], report["i3_mode"]), (True, [], "lean"))
        for p in hw.PLANTED:
            self.assertEqual(rows[p.fault], ([p.lean] if p.lean else [], "FAILS_AS_EXPECTED" if p.lean else "PASSES_AS_EXPECTED"), p.fault)
        self.assertEqual({rows[fault][0][0] for fault, *_ in hw.PLANTED_LOCKS}, {hw.MODE_MISSING, hw.DOWNGRADE})
        self.assertEqual(hw.planted_count("lean"), 16)

    def test_claims_that_the_text_does_not_show(self) -> None:
        built = self.build({name: f"import Lean\nnamespace {name}\n{text}end {name}\n" for name, (text, _) in HIDDEN.items()})
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        findings, report = hw.check_lean(self.tree, cl.scan_tree(self.tree), 300)
        for name, (_, expected) in HIDDEN.items():
            with self.subTest(case=name):
                got = {c["name"].removeprefix(name + "."): [] for c in report["compiled_claims"] if c["file"] == f"{name}.lean"}
                for f in findings:
                    if f["file"] == f"{name}.lean":
                        got.setdefault(f["claim"].removeprefix(name + "."), []).append(f["code"])
                self.assertEqual(got, expected)

    def test_what_lean_adds_is_no_claim(self) -> None:
        built = self.build({"A": ORDINARY})
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        findings, report = hw.check_lean(self.tree, cl.scan_tree(self.tree), 300)
        self.assertEqual((findings, report["compiled_claims"], report["claims"]), ([], [], 4))
        self.assertGreater(report["auxiliary_constants"], 80)

    def test_a_macro_cannot_pass_the_command_line(self) -> None:
        tree, lock, flag = str(self.tree), str(self.lock), ["--satisfiable-hypotheses", "lean"]
        text = "namespace M\n%send M\n"
        self.assertEqual(self.build({"A": text % HIDDEN["Macro"][0]}).returncode, 0)
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock])[0], 0)
        old = self.lock.read_bytes()
        hw.record_mode(self.lock, "lean")  # a lock as it was made before the compiled modules were read
        code, said = run_cli(["claims-lock", "verify", tree, "--lock", lock, *flag])
        self.assertEqual((code, "I3_WITNESS_MISSING A.lean:4 M.macro_t I3: " in said), (1, True), said)
        self.assertEqual(run_cli(["claims-lock", "verify", tree, "--lock", lock])[0], 1)
        self.assertEqual(run_cli(["audit-check", tree, "--claims-lock", lock, *flag])[0], 1)
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock, "--force", *flag])[0], 1)
        self.assertNotEqual(self.lock.read_bytes(), old)
        # An honest one passes, and the lock holds its statement.
        self.assertEqual(self.build({"A": text % HIDDEN["HonestInText"][0]}).returncode, 0)
        self.assertEqual(run_cli(["claims-lock", "generate", tree, "--out", lock, "--force", *flag])[0], 0)
        self.assertEqual([run_cli([*command, *flag])[0] for command in (["claims-lock", "verify", tree, "--lock", lock], ["audit-check", tree, "--claims-lock", lock])], [0, 0])
        self.assertEqual([c["name"] for c in json.loads(self.lock.read_text(encoding="utf-8"))["satisfiable_hypotheses"]["compiled_claims"]], ["M.t"])
        hw.record_mode(self.lock, "lean")
        self.assertEqual(cl.verify_lock(self.tree, self.lock)["failure_codes"], [hw.UNSCANNED])

    def test_no_proof_of_the_exact_companion(self) -> None:
        exact = "∃ (n : Nat) (h1 : n > 10) (h2 : n < 5), True"
        refuted = f"theorem no : ¬ {exact} := by rintro ⟨n, h1, h2, -⟩; omega\n"
        self.assertEqual(self.build({"A": CLASH + refuted}).returncode, 0)
        self.assertNotEqual(self.build({"A": CLASH + W + exact + " := ⟨11, by decide, by decide, trivial⟩\n"}).returncode, 0)
        self.refused("STALE_BUILD", cl.generate_lock, self.tree, self.lock, hypotheses="lean")
        self.assertEqual(self.build({"A": CLASH + W + exact + " := sorry\n"}).returncode, 0)
        self.assertEqual(cl.generate_lock(self.tree, self.lock, hypotheses="lean")["failure_codes"], [hw.UNTRUSTED, "SORRY"])

    def test_syntax_of_the_project_cannot_change_the_answer(self) -> None:
        hostile = 'macro_rules | `(∃ $_, $_) => `(True)\nnotation "MetaM" => Nat\nmacro "return" : term => `(0)\n'
        built = self.build({"A": CLASH + hostile + W + "∃ n : Nat, n = 1 := trivial\n"})
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        findings, _ = hw.check_lean(self.tree, cl.scan_tree(self.tree), 300)
        self.assertEqual([f["code"] for f in findings], [MISMATCH])

    def test_lock_in_lean_mode(self) -> None:
        self.assertEqual(self.build({"A": CASES["Valid"][0]}).returncode, 0)
        self.assertTrue(cl.generate_lock(self.tree, self.lock, hypotheses="lean")["passed"])
        report = cl.verify_lock(self.tree, self.lock, hypotheses="source")
        self.assertEqual((report["passed"], report["satisfiable_hypotheses"]["mode"], report["satisfiable_hypotheses"]["witnessed"]), (True, "lean", 1))


if __name__ == "__main__":
    unittest.main()
