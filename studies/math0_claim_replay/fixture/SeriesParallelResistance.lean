/-
SeriesParallelResistance — Pure-`Init` Lean 4.36.0 Effective Resistance on
finite AND-OR proof/circuit trees.

Self-contained: zero external packages, zero floating-point, zero proof
holes, zero compiler-trusted decision procedures. Every theorem below is
kernel-checked from `Init` only.

Representation: a positive rational resistance is an exact `Nat` numerator /
denominator pair (`PosRat`), never normalized by division, so no truncation or
rounding can occur. Order is exact cross-multiplication.

  AND  = series    : R_and = R_a + R_b
  OR   = parallel  : R_or  = (R_a * R_b) / (R_a + R_b)   (harmonic / conductance sum)

Contents:
  Section 1  PosRat exact order (refl / trans / strict-to-nonstrict)
  Section 2  series & parallel exact operators, commutativity, associativity
  Section 3  strict parallel gain, non-strict parallel dominance, strict series gain
  Section 4  monotonicity (Thomson-Rayleigh) for both operators, both arguments
  Section 5  RTree AND-OR trees, effRes, pointwise dominance, effRes_mono
  Section 6  reflected back-pressure / discrete Lyapunov strict propagation
  Section 7  Physarum channel erosion strict descent
-/

namespace SeriesParallelResistance

-- ===========================================================================
-- Section 0: exact positive rational resistances
-- ===========================================================================

/-- A strictly positive rational resistance, as an exact `Nat` fraction.
    No normalization is performed: equality is cross-multiplication (`PosRat.eq`). -/
structure PosRat where
  num : Nat
  den : Nat
  hnum : 0 < num
  hden : 0 < den

namespace PosRat

/-- Exact non-strict order by cross-multiplication (no division). -/
def le (a b : PosRat) : Prop := a.num * b.den ≤ b.num * a.den

/-- Exact strict order by cross-multiplication (no division). -/
def lt (a b : PosRat) : Prop := a.num * b.den < b.num * a.den

/-- Exact rational equivalence: equal cross-products. -/
def eq (a b : PosRat) : Prop := a.num * b.den = b.num * a.den

theorem le_refl (a : PosRat) : le a a := Nat.le_refl _

theorem lt_imp_le {a b : PosRat} (h : lt a b) : le a b := Nat.le_of_lt h

theorem eq_imp_le {a b : PosRat} (h : eq a b) : le a b := Nat.le_of_eq h

theorem eq_symm {a b : PosRat} (h : eq a b) : eq b a := Eq.symm h

/-- Cross-multiplication transitivity: multiply the two hypotheses by the
    missing positive denominators, chain, then cancel the middle denominator. -/
theorem le_trans {a b c : PosRat} (h1 : le a b) (h2 : le b c) : le a c := by
  have h1' : a.num * b.den ≤ b.num * a.den := h1
  have h2' : b.num * c.den ≤ c.num * b.den := h2
  apply Nat.le_of_mul_le_mul_right (c := b.den) _ b.hden
  calc (a.num * c.den) * b.den
      = (a.num * b.den) * c.den := by
        simp only [Nat.mul_comm, Nat.mul_left_comm]
    _ ≤ (b.num * a.den) * c.den := Nat.mul_le_mul h1' (Nat.le_refl _)
    _ = (b.num * c.den) * a.den := by
        simp only [Nat.mul_comm, Nat.mul_left_comm]
    _ ≤ (c.num * b.den) * a.den := Nat.mul_le_mul h2' (Nat.le_refl _)
    _ = (c.num * a.den) * b.den := by
        simp only [Nat.mul_comm, Nat.mul_left_comm]

/-- Equivalent fractions have equal numerators and equal denominators
    up to the same positive scaling, so cross-products agree. -/
theorem eq_of_num_den_eq {a b : PosRat} (hn : a.num = b.num) (hd : a.den = b.den) :
    eq a b := by
  show a.num * b.den = b.num * a.den
  rw [hn, hd]

end PosRat

-- ===========================================================================
-- Section 2: exact series (AND) and parallel (OR) operators
-- ===========================================================================

/-- AND / series: `R_a + R_b`, exact common-denominator addition. -/
def series (a b : PosRat) : PosRat where
  num := a.num * b.den + b.num * a.den
  den := a.den * b.den
  hnum := Nat.add_pos_left (Nat.mul_pos a.hnum b.hden) _
  hden := Nat.mul_pos a.hden b.hden

/-- OR / parallel: `(R_a * R_b) / (R_a + R_b)`. The individual denominators
    cancel exactly, leaving a single `Nat` numerator and a single `Nat`
    denominator with no division anywhere. -/
def parallel (a b : PosRat) : PosRat where
  num := a.num * b.num
  den := a.num * b.den + b.num * a.den
  hnum := Nat.mul_pos a.hnum b.hnum
  hden := Nat.add_pos_left (Nat.mul_pos a.hnum b.hden) _

theorem series_comm (a b : PosRat) : PosRat.eq (series a b) (series b a) := by
  apply PosRat.eq_of_num_den_eq
  · show a.num * b.den + b.num * a.den = b.num * a.den + a.num * b.den
    simp only [Nat.add_comm]
  · show a.den * b.den = b.den * a.den
    simp only [Nat.mul_comm]

theorem parallel_comm (a b : PosRat) : PosRat.eq (parallel a b) (parallel b a) := by
  apply PosRat.eq_of_num_den_eq
  · show a.num * b.num = b.num * a.num
    simp only [Nat.mul_comm]
  · show a.num * b.den + b.num * a.den = b.num * a.den + a.num * b.den
    simp only [Nat.add_comm]

theorem series_assoc (a b c : PosRat) :
    PosRat.eq (series (series a b) c) (series a (series b c)) := by
  apply PosRat.eq_of_num_den_eq
  · show (a.num * b.den + b.num * a.den) * c.den + c.num * (a.den * b.den) =
      a.num * (b.den * c.den) + (b.num * c.den + c.num * b.den) * a.den
    simp only [Nat.mul_add, Nat.add_assoc, Nat.add_comm,
      Nat.mul_comm, Nat.mul_left_comm]
  · show (a.den * b.den) * c.den = a.den * (b.den * c.den)
    simp only [Nat.mul_assoc]

theorem parallel_assoc (a b c : PosRat) :
    PosRat.eq (parallel (parallel a b) c) (parallel a (parallel b c)) := by
  apply PosRat.eq_of_num_den_eq
  · show (a.num * b.num) * c.num = a.num * (b.num * c.num)
    simp only [Nat.mul_assoc]
  · show (a.num * b.num) * c.den + c.num * (a.num * b.den + b.num * a.den) =
      a.num * (b.num * c.den + c.num * b.den) + (b.num * c.num) * a.den
    simp only [Nat.mul_add, Nat.add_comm, Nat.add_left_comm,
      Nat.mul_comm, Nat.mul_left_comm]

-- ===========================================================================
-- Section 3: strict parallel gain / dominance, strict series gain
-- ===========================================================================

/-- Adding an OR-branch STRICTLY lowers effective resistance (left view). -/
theorem parallel_lt_left (a b : PosRat) : PosRat.lt (parallel a b) a := by
  show (a.num * b.num) * a.den < a.num * (a.num * b.den + b.num * a.den)
  have e : a.num * (a.num * b.den + b.num * a.den) =
      (a.num * a.num) * b.den + (a.num * b.num) * a.den := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  rw [e]
  exact Nat.lt_add_of_pos_left (Nat.mul_pos (Nat.mul_pos a.hnum a.hnum) b.hden)

/-- Adding an OR-branch STRICTLY lowers effective resistance (right view). -/
theorem parallel_lt_right (a b : PosRat) : PosRat.lt (parallel a b) b := by
  show (a.num * b.num) * b.den < b.num * (a.num * b.den + b.num * a.den)
  have e : b.num * (a.num * b.den + b.num * a.den) =
      (b.num * b.num) * a.den + (a.num * b.num) * b.den := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm,
      Nat.add_comm]
  rw [e]
  exact Nat.lt_add_of_pos_left (Nat.mul_pos (Nat.mul_pos b.hnum b.hnum) a.hden)

/-- Adding an OR-branch NEVER increases effective resistance (left view). -/
theorem parallel_le_left (a b : PosRat) : PosRat.le (parallel a b) a :=
  PosRat.lt_imp_le (parallel_lt_left a b)

/-- Adding an OR-branch NEVER increases effective resistance (right view). -/
theorem parallel_le_right (a b : PosRat) : PosRat.le (parallel a b) b :=
  PosRat.lt_imp_le (parallel_lt_right a b)

/-- Adding an AND-subgoal STRICTLY raises effective resistance (left view). -/
theorem series_gt_left (a b : PosRat) : PosRat.lt a (series a b) := by
  show a.num * (a.den * b.den) < (a.num * b.den + b.num * a.den) * a.den
  have e : (a.num * b.den + b.num * a.den) * a.den =
      (a.num * b.den) * a.den + (b.num * a.den) * a.den := by
    simp only [Nat.add_mul]
  rw [e]
  have e2 : a.num * (a.den * b.den) = (a.num * b.den) * a.den := by
    simp only [Nat.mul_comm, Nat.mul_left_comm]
  rw [e2]
  exact Nat.lt_add_of_pos_right (Nat.mul_pos (Nat.mul_pos b.hnum a.hden) a.hden)

/-- Adding an AND-subgoal STRICTLY raises effective resistance (right view). -/
theorem series_gt_right (a b : PosRat) : PosRat.lt b (series a b) := by
  show b.num * (a.den * b.den) < (a.num * b.den + b.num * a.den) * b.den
  have e : (a.num * b.den + b.num * a.den) * b.den =
      (a.num * b.den) * b.den + (b.num * a.den) * b.den := by
    simp only [Nat.add_mul]
  rw [e]
  have e2 : b.num * (a.den * b.den) = (b.num * a.den) * b.den := by
    simp only [Nat.mul_comm, Nat.mul_left_comm]
  rw [e2]
  exact Nat.lt_add_of_pos_left (Nat.mul_pos (Nat.mul_pos a.hnum b.hden) b.hden)

-- ===========================================================================
-- Section 4: Thomson-Rayleigh monotonicity of both operators
-- ===========================================================================

theorem series_mono {a a' b b' : PosRat} (ha : PosRat.le a a') (hb : PosRat.le b b') :
    PosRat.le (series a b) (series a' b') := by
  have ha' : a.num * a'.den ≤ a'.num * a.den := ha
  have hb' : b.num * b'.den ≤ b'.num * b.den := hb
  show (a.num * b.den + b.num * a.den) * (a'.den * b'.den) ≤
      (a'.num * b'.den + b'.num * a'.den) * (a.den * b.den)
  have e1 : (a.num * b.den + b.num * a.den) * (a'.den * b'.den) =
      (a.num * a'.den) * (b.den * b'.den) + (b.num * b'.den) * (a.den * a'.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  have e2 : (a'.num * b'.den + b'.num * a'.den) * (a.den * b.den) =
      (a'.num * a.den) * (b.den * b'.den) + (b'.num * b.den) * (a.den * a'.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  rw [e1, e2]
  exact Nat.add_le_add (Nat.mul_le_mul ha' (Nat.le_refl _)) (Nat.mul_le_mul hb' (Nat.le_refl _))

theorem parallel_mono {a a' b b' : PosRat} (ha : PosRat.le a a') (hb : PosRat.le b b') :
    PosRat.le (parallel a b) (parallel a' b') := by
  have ha' : a.num * a'.den ≤ a'.num * a.den := ha
  have hb' : b.num * b'.den ≤ b'.num * b.den := hb
  show (a.num * b.num) * (a'.num * b'.den + b'.num * a'.den) ≤
      (a'.num * b'.num) * (a.num * b.den + b.num * a.den)
  have e1 : (a.num * b.num) * (a'.num * b'.den + b'.num * a'.den) =
      (a.num * a'.num) * (b.num * b'.den) + (b.num * b'.num) * (a.num * a'.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  have e2 : (a'.num * b'.num) * (a.num * b.den + b.num * a.den) =
      (a.num * a'.num) * (b'.num * b.den) + (b.num * b'.num) * (a'.num * a.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  rw [e1, e2]
  exact Nat.add_le_add (Nat.mul_le_mul (Nat.le_refl _) hb') (Nat.mul_le_mul (Nat.le_refl _) ha')

theorem series_strict_mono_left {a a' : PosRat} (b : PosRat) (h : PosRat.lt a a') :
    PosRat.lt (series a b) (series a' b) := by
  have h' : a.num * a'.den < a'.num * a.den := h
  show (a.num * b.den + b.num * a.den) * (a'.den * b.den) <
      (a'.num * b.den + b.num * a'.den) * (a.den * b.den)
  have e1 : (a.num * b.den + b.num * a.den) * (a'.den * b.den) =
      (a.num * a'.den) * (b.den * b.den) + (b.num * a.den) * (a'.den * b.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  have e2 : (a'.num * b.den + b.num * a'.den) * (a.den * b.den) =
      (a'.num * a.den) * (b.den * b.den) + (b.num * a'.den) * (a.den * b.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  rw [e1, e2]
  apply Nat.add_lt_add_of_lt_of_le (Nat.mul_lt_mul_of_pos_right h' (Nat.mul_pos b.hden b.hden))
  apply Nat.le_of_eq
  simp only [Nat.mul_comm, Nat.mul_left_comm]

theorem series_strict_mono_right (a : PosRat) {b b' : PosRat} (h : PosRat.lt b b') :
    PosRat.lt (series a b) (series a b') := by
  have h' : b.num * b'.den < b'.num * b.den := h
  show (a.num * b.den + b.num * a.den) * (a.den * b'.den) <
      (a.num * b'.den + b'.num * a.den) * (a.den * b.den)
  have e1 : (a.num * b.den + b.num * a.den) * (a.den * b'.den) =
      (a.num * a.den) * (b.den * b'.den) + (b.num * b'.den) * (a.den * a.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm,
      Nat.add_comm]
  have e2 : (a.num * b'.den + b'.num * a.den) * (a.den * b.den) =
      (a.num * a.den) * (b.den * b'.den) + (b'.num * b.den) * (a.den * a.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm,
      Nat.add_comm]
  rw [e1, e2]
  apply Nat.add_lt_add_of_le_of_lt (Nat.le_refl _)
  exact Nat.mul_lt_mul_of_pos_right h' (Nat.mul_pos a.hden a.hden)

theorem parallel_strict_mono_left {a a' : PosRat} (b : PosRat) (h : PosRat.lt a a') :
    PosRat.lt (parallel a b) (parallel a' b) := by
  have h' : a.num * a'.den < a'.num * a.den := h
  show (a.num * b.num) * (a'.num * b.den + b.num * a'.den) <
      (a'.num * b.num) * (a.num * b.den + b.num * a.den)
  have e1 : (a.num * b.num) * (a'.num * b.den + b.num * a'.den) =
      (a.num * a'.num) * (b.num * b.den) + (b.num * b.num) * (a.num * a'.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  have e2 : (a'.num * b.num) * (a.num * b.den + b.num * a.den) =
      (a.num * a'.num) * (b.num * b.den) + (b.num * b.num) * (a'.num * a.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  rw [e1, e2]
  apply Nat.add_lt_add_of_le_of_lt (Nat.le_refl _)
  exact Nat.mul_lt_mul_of_pos_left h' (Nat.mul_pos b.hnum b.hnum)

theorem parallel_strict_mono_right (a : PosRat) {b b' : PosRat} (h : PosRat.lt b b') :
    PosRat.lt (parallel a b) (parallel a b') := by
  have h' : b.num * b'.den < b'.num * b.den := h
  show (a.num * b.num) * (a.num * b'.den + b'.num * a.den) <
      (a.num * b'.num) * (a.num * b.den + b.num * a.den)
  have e1 : (a.num * b.num) * (a.num * b'.den + b'.num * a.den) =
      (a.num * a.num) * (b.num * b'.den) + (b.num * b'.num) * (a.num * a.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm]
  have e2 : (a.num * b'.num) * (a.num * b.den + b.num * a.den) =
      (a.num * a.num) * (b'.num * b.den) + (b.num * b'.num) * (a.num * a.den) := by
    simp only [Nat.mul_add, Nat.mul_comm, Nat.mul_left_comm,
      Nat.add_comm]
  rw [e1, e2]
  apply Nat.add_lt_add_of_lt_of_le
  · exact Nat.mul_lt_mul_of_pos_left h' (Nat.mul_pos a.hnum a.hnum)
  · exact Nat.le_refl _

-- ===========================================================================
-- Section 5: finite AND-OR trees and exact effective resistance
-- ===========================================================================

/-- Finite AND-OR proof/circuit tree. `andNode` is series, `orNode` is parallel. -/
inductive RTree
  | leaf (r : PosRat)
  | andNode (l r : RTree)
  | orNode (l r : RTree)

/-- Exact effective resistance of a finite AND-OR tree. -/
def effRes : RTree → PosRat
  | .leaf r => r
  | .andNode l r => series (effRes l) (effRes r)
  | .orNode l r => parallel (effRes l) (effRes r)

/-- Pointwise resistance dominance on the SAME topology (leaf-wise `PosRat.le`). -/
inductive treeLe : RTree → RTree → Prop
  | leaf {r s : PosRat} : PosRat.le r s → treeLe (.leaf r) (.leaf s)
  | andNode {l₁ r₁ l₂ r₂ : RTree} :
      treeLe l₁ l₂ → treeLe r₁ r₂ → treeLe (.andNode l₁ r₁) (.andNode l₂ r₂)
  | orNode {l₁ r₁ l₂ r₂ : RTree} :
      treeLe l₁ l₂ → treeLe r₁ r₂ → treeLe (.orNode l₁ r₁) (.orNode l₂ r₂)

/-- **Thomson-Rayleigh monotonicity on arbitrary finite AND-OR trees.**
    Raising every leaf resistance (same topology) never lowers `effRes`. -/
theorem effRes_mono {t1 t2 : RTree} (h : treeLe t1 t2) :
    PosRat.le (effRes t1) (effRes t2) := by
  induction h with
  | leaf h => exact h
  | andNode _ _ ihl ihr => exact series_mono ihl ihr
  | orNode _ _ ihl ihr => exact parallel_mono ihl ihr

-- ===========================================================================
-- Section 6: reflected back-pressure / discrete Lyapunov strict propagation
-- ===========================================================================

/-- `treeStrictRaise t t'`: `t'` has the same topology as `t`, every leaf is
    `≥`, and at least one leaf is strictly `>`. This is a reflected
    back-pressure wave raised anywhere in the tree. -/
inductive treeStrictRaise : RTree → RTree → Prop
  | leaf {r r' : PosRat} : PosRat.lt r r' → treeStrictRaise (.leaf r) (.leaf r')
  | andLeft {l l' r : RTree} :
      treeStrictRaise l l' → treeStrictRaise (.andNode l r) (.andNode l' r)
  | andRight {l r r' : RTree} :
      treeStrictRaise r r' → treeStrictRaise (.andNode l r) (.andNode l r')
  | orLeft {l l' r : RTree} :
      treeStrictRaise l l' → treeStrictRaise (.orNode l r) (.orNode l' r)
  | orRight {l r r' : RTree} :
      treeStrictRaise r r' → treeStrictRaise (.orNode l r) (.orNode l r')

/-- **Zero silent saturation:** a strict back-pressure raise on ANY leaf of a
    finite AND-OR tree strictly raises the root effective resistance. -/
theorem effRes_strict_raise {t t' : RTree} (h : treeStrictRaise t t') :
    PosRat.lt (effRes t) (effRes t') := by
  induction h with
  | leaf h => exact h
  | andLeft _ ih => exact series_strict_mono_left _ ih
  | andRight _ ih => exact series_strict_mono_right _ ih
  | orLeft _ ih => exact parallel_strict_mono_left _ ih
  | orRight _ ih => exact parallel_strict_mono_right _ ih

/-- Raising resistance along the left child of an `andNode` STRICTLY raises
    the node's effective resistance. -/
theorem backpressure_strict_and (l l' r : RTree) (h : treeStrictRaise l l') :
    PosRat.lt (effRes (.andNode l r)) (effRes (.andNode l' r)) :=
  series_strict_mono_left (effRes r) (effRes_strict_raise h)

/-- Raising resistance along the right child of an `andNode` STRICTLY raises
    the node's effective resistance. -/
theorem backpressure_strict_and_right (l r r' : RTree) (h : treeStrictRaise r r') :
    PosRat.lt (effRes (.andNode l r)) (effRes (.andNode l r')) :=
  series_strict_mono_right (effRes l) (effRes_strict_raise h)

/-- **Discrete Lyapunov / reflected back-pressure on OR:** raising resistance
    along the left child of an `orNode` STRICTLY raises the node's effective
    resistance — an OR junction never silently saturates. -/
theorem backpressure_lyapunov_or (l l' r : RTree) (h : treeStrictRaise l l') :
    PosRat.lt (effRes (.orNode l r)) (effRes (.orNode l' r)) :=
  parallel_strict_mono_left (effRes r) (effRes_strict_raise h)

/-- Raising resistance along the right child of an `orNode` STRICTLY raises
    the node's effective resistance. -/
theorem backpressure_lyapunov_or_right (l r r' : RTree) (h : treeStrictRaise r r') :
    PosRat.lt (effRes (.orNode l r)) (effRes (.orNode l r')) :=
  parallel_strict_mono_right (effRes l) (effRes_strict_raise h)

-- ===========================================================================
-- Section 7: adding a parallel channel, and Physarum erosion descent
-- ===========================================================================

/-- `AddOrBranch t t'`: `t'` is `t` with one extra parallel (OR) channel of
    positive resistance inserted at ANY subgoal. -/
inductive AddOrBranch : RTree → RTree → Prop
  | here (t : RTree) (c : PosRat) : AddOrBranch t (.orNode t (.leaf c))
  | andLeft {l l' r : RTree} :
      AddOrBranch l l' → AddOrBranch (.andNode l r) (.andNode l' r)
  | andRight {l r r' : RTree} :
      AddOrBranch r r' → AddOrBranch (.andNode l r) (.andNode l r')
  | orLeft {l l' r : RTree} :
      AddOrBranch l l' → AddOrBranch (.orNode l r) (.orNode l' r)
  | orRight {l r r' : RTree} :
      AddOrBranch r r' → AddOrBranch (.orNode l r) (.orNode l r')

/-- Adding a new parallel channel to ANY subgoal STRICTLY lowers the root
    effective resistance. -/
theorem add_or_branch_strict_drop {t t' : RTree} (h : AddOrBranch t t') :
    PosRat.lt (effRes t') (effRes t) := by
  induction h with
  | here t c => exact parallel_lt_left (effRes t) c
  | andLeft _ ih => exact series_strict_mono_left _ ih
  | andRight _ ih => exact series_strict_mono_right _ ih
  | orLeft _ ih => exact parallel_strict_mono_left _ ih
  | orRight _ ih => exact parallel_strict_mono_right _ ih

/-- `treeStrictDrop t' t`: `t'` is `t` with at least one leaf resistance
    strictly eroded (and no leaf raised), i.e. `t` is a strict raise of `t'`. -/
def treeStrictDrop (t' t : RTree) : Prop := treeStrictRaise t' t

/-- **Physarum erosion strict Lyapunov descent:** strictly reducing a leaf's
    resistance (channel erosion `r' < r`) strictly lowers `effRes` on ANY
    finite AND-OR tree. -/
theorem physarum_erosion_strict_drop {t' t : RTree} (h : treeStrictDrop t' t) :
    PosRat.lt (effRes t') (effRes t) :=
  effRes_strict_raise h

/-- A single eroded leaf is a valid `treeStrictDrop` witness. -/
theorem leaf_erosion_drop (r' r : PosRat) (h : PosRat.lt r' r) :
    treeStrictDrop (.leaf r') (.leaf r) :=
  treeStrictRaise.leaf h

end SeriesParallelResistance
