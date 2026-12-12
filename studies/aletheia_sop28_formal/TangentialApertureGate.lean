/-
Aletheia SOP-28 / K-12 Formal Verification:
Tangential Aperture, Anti-Tunnel-Vision Concentration Gate, & Law-5 Anti-Smuggling.

Pure-`Init` Lean `4.36.0` formalization with:
  - Zero external packages / zero Mathlib
  - Zero `sorry`, `admit`, `axiom`, `unsafe`, `native_decide`, `grind`, `simp`, `dsimp`, `omega`
  - Literal `[]` axioms across EVERY public theorem (zero `Classical.choice`,
    zero `propext`, zero `Quot.sound`)

Verified invariants:
  1. Domain-Concentration / Herfindahl Gate (`K-12`): Exact natural-number formulation
     across `D >= 3` pillars proving `needsTangentialAperture` fires deterministically
     whenever top-2 domain share exceeds `3/4` (`4 * topTwoSum > 3 * total`),
     normalized Herfindahl `H*` exceeds `1/2` (`2 * D * sumSq > (D + 1) * total^2`),
     or raw Herfindahl `H` exceeds `1/2` (`2 * sumSq > total^2`), and NEVER fires
     on balanced multi-domain portfolios (`D >= 3` equal-weight pillars).
  2. 3-Step Tangential Aperture Soundness (`Law 5` Anti-Smuggling): Formalizes a
     tangential strike `(bareOperator, sourceDomain, targetDomain, killGate)` and
     proves acceptance requires ALL THREE: (a) Stage A->B label-stripped bare operator
     witness, (b) `targetDomain ∉ activeTopTwoDomains`, and (c) explicit falsifiable
     exact-Q or matched-null kill gate (`killGate.falsifiable = true`). Any
     vocabulary-only analogy lacking bare-operator witness or falsifiable kill gate
     is deterministically rejected.
  3. Anti-Tunnel-Vision Escape & Bounded Streak Theorem: Under the `SOP-28` scheduling
     invariant (requiring an accepted orthogonal strike whenever `K-12` fires or at
     least `1` per `5` frontier slots), no domain cluster can monopolize `> 4`
     consecutive frontier dispatches, every `5`-slot window contains `>= 1` accepted
     orthogonal strike, and every active mixed wave (and every portfolio with `>= 2`
     active pillars) maintains strictly positive Rényi-2 / Gini-Simpson orthogonal
     entropy (`sumSq < total^2`).
-/

namespace TangentialApertureGate

/-! ## Part 1: Constructive `Nat` & `Bool` Arithmetic Helpers (Literal `[]` Axioms) -/

private def natLeBool : Nat → Nat → Bool
  | 0, _ => true
  | _ + 1, 0 => false
  | a + 1, b + 1 => natLeBool a b

private def natLtBool (a b : Nat) : Bool :=
  natLeBool (a + 1) b

private def natEqBool : Nat → Nat → Bool
  | 0, 0 => true
  | 0, _ + 1 => false
  | _ + 1, 0 => false
  | a + 1, b + 1 => natEqBool a b

private theorem nat_le_refl_pure (n : Nat) : n ≤ n := Nat.le.refl

private theorem nat_le_trans_pure {a b c : Nat} (h1 : a ≤ b) (h2 : b ≤ c) : a ≤ c := by
  induction h2 with
  | refl => exact h1
  | step _ ih => exact Nat.le.step ih

private theorem nat_zero_le_pure : ∀ n : Nat, 0 ≤ n
  | 0 => Nat.le.refl
  | n + 1 => Nat.le.step (nat_zero_le_pure n)

private theorem nat_succ_le_succ_pure {a b : Nat} (h : a ≤ b) : a + 1 ≤ b + 1 := by
  induction h with
  | refl => exact Nat.le.refl
  | step _ ih => exact Nat.le.step ih

private theorem nat_le_of_succ_le_succ_aux {x y : Nat} (h : x ≤ y) :
    ∀ a b : Nat, x = a + 1 → y = b + 1 → a ≤ b := by
  induction h with
  | refl =>
      intro a b hx hy
      have hab : a = b := congrArg Nat.pred (Eq.trans hx.symm hy)
      rw [hab]
      exact Nat.le.refl
  | @step m h' _ =>
      intro a b hx hy
      have hmb : m = b := congrArg Nat.pred hy
      rw [hx, hmb] at h'
      exact nat_le_trans_pure (Nat.le.step Nat.le.refl) h'

private theorem nat_le_of_succ_le_succ_pure {a b : Nat} (h : a + 1 ≤ b + 1) : a ≤ b :=
  nat_le_of_succ_le_succ_aux h a b rfl rfl

private theorem nat_not_succ_le_zero_aux {x y : Nat} (h : x ≤ y) :
    ∀ a : Nat, x = a + 1 → y = 0 → False := by
  induction h with
  | refl =>
      intro a hx hy
      rw [hx] at hy
      cases hy
  | step _ _ =>
      intro _ _ hy
      cases hy

private theorem nat_not_succ_le_zero_pure {a : Nat} (h : a + 1 ≤ 0) : False :=
  nat_not_succ_le_zero_aux h a rfl rfl

private theorem nat_not_succ_le_self_pure : ∀ n : Nat, ¬ (n + 1 ≤ n)
  | 0, h => nat_not_succ_le_zero_pure h
  | n + 1, h => nat_not_succ_le_self_pure n (nat_le_of_succ_le_succ_pure h)

private theorem nat_zero_add_pure : ∀ a : Nat, 0 + a = a
  | 0 => rfl
  | a + 1 => congrArg Nat.succ (nat_zero_add_pure a)

private theorem nat_succ_add_pure (a : Nat) : ∀ b : Nat, (a + 1) + b = (a + b) + 1
  | 0 => rfl
  | b + 1 => congrArg Nat.succ (nat_succ_add_pure a b)

private theorem nat_add_assoc_pure (a b : Nat) : ∀ c : Nat, (a + b) + c = a + (b + c)
  | 0 => rfl
  | c + 1 => congrArg Nat.succ (nat_add_assoc_pure a b c)

private theorem nat_add_comm_pure (a : Nat) : ∀ b : Nat, a + b = b + a
  | 0 => (nat_zero_add_pure a).symm
  | b + 1 =>
      Eq.trans (congrArg Nat.succ (nat_add_comm_pure a b)) (nat_succ_add_pure b a).symm

private theorem nat_add_le_add_left_pure (k : Nat) {a b : Nat} (h : a ≤ b) : k + a ≤ k + b := by
  induction h with
  | refl => exact Nat.le.refl
  | step _ ih => exact Nat.le.step ih

private theorem nat_add_le_add_right_pure {a b : Nat} (h : a ≤ b) (k : Nat) : a + k ≤ b + k := by
  rw [nat_add_comm_pure a k, nat_add_comm_pure b k]
  exact nat_add_le_add_left_pure k h

private theorem nat_add_le_add_pure {a b c d : Nat} (h1 : a ≤ b) (h2 : c ≤ d) :
    a + c ≤ b + d :=
  nat_le_trans_pure (nat_add_le_add_right_pure h1 c) (nat_add_le_add_left_pure b h2)

private theorem nat_le_add_right_pure (a : Nat) : ∀ b : Nat, a ≤ a + b
  | 0 => Nat.le.refl
  | b + 1 => Nat.le.step (nat_le_add_right_pure a b)

private theorem nat_le_add_left_pure (a b : Nat) : b ≤ a + b := by
  rw [nat_add_comm_pure a b]
  exact nat_le_add_right_pure b a

private theorem nat_zero_mul_pure : ∀ b : Nat, 0 * b = 0
  | 0 => rfl
  | b + 1 => nat_zero_mul_pure b

private theorem nat_succ_mul_pure (a : Nat) : ∀ b : Nat, (a + 1) * b = a * b + b
  | 0 => rfl
  | b + 1 => by
      have ih := nat_succ_mul_pure a b
      change (a + 1) * b + (a + 1) = (a * b + a) + (b + 1)
      rw [ih]
      change ((a * b + b) + a) + 1 = ((a * b + a) + b) + 1
      rw [nat_add_assoc_pure (a * b) b a, nat_add_comm_pure b a, ← nat_add_assoc_pure (a * b) a b]

private theorem nat_one_mul_pure : ∀ a : Nat, 1 * a = a
  | 0 => rfl
  | a + 1 => congrArg Nat.succ (nat_one_mul_pure a)

private theorem nat_mul_comm_pure (a : Nat) : ∀ b : Nat, a * b = b * a
  | 0 => (nat_zero_mul_pure a).symm
  | b + 1 => by
      change a * b + a = (b + 1) * a
      rw [nat_mul_comm_pure a b, nat_succ_mul_pure b a]

private theorem nat_left_distrib_pure (a b : Nat) : ∀ c : Nat, a * (b + c) = a * b + a * c
  | 0 => rfl
  | c + 1 => by
      change a * (b + c) + a = a * b + (a * c + a)
      rw [nat_left_distrib_pure a b c, nat_add_assoc_pure]

private theorem nat_right_distrib_pure (a b c : Nat) : (a + b) * c = a * c + b * c := by
  rw [nat_mul_comm_pure (a + b) c, nat_left_distrib_pure c a b,
      nat_mul_comm_pure c a, nat_mul_comm_pure c b]

private theorem nat_mul_assoc_pure (a b : Nat) : ∀ c : Nat, (a * b) * c = a * (b * c)
  | 0 => rfl
  | c + 1 => by
      change (a * b) * c + a * b = a * (b * c + b)
      rw [nat_mul_assoc_pure a b c, nat_left_distrib_pure a (b * c) b]

private theorem nat_mul_le_mul_left_pure (k : Nat) {a b : Nat} (h : a ≤ b) : k * a ≤ k * b := by
  induction h with
  | refl => exact Nat.le.refl
  | step _ ih => exact nat_le_trans_pure ih (nat_le_add_right_pure _ k)

private theorem nat_mul_le_mul_right_pure {a b : Nat} (h : a ≤ b) (k : Nat) : a * k ≤ b * k := by
  rw [nat_mul_comm_pure a k, nat_mul_comm_pure b k]
  exact nat_mul_le_mul_left_pure k h

private theorem nat_mul_pos_pure {a b : Nat} (ha : 1 ≤ a) (hb : 1 ≤ b) : 1 ≤ a * b := by
  have h1 : 1 * b ≤ a * b := nat_mul_le_mul_right_pure ha b
  rw [nat_one_mul_pure] at h1
  exact nat_le_trans_pure hb h1

private theorem nat_sq_add_pure (a b : Nat) :
    (a + b) * (a + b) = a * a + b * b + 2 * (a * b) := by
  rw [nat_right_distrib_pure a b (a + b),
      nat_left_distrib_pure a a b,
      nat_left_distrib_pure b a b,
      nat_mul_comm_pure b a]
  have h2ab : a * b + a * b = 2 * (a * b) := by
    rw [nat_succ_mul_pure 1 (a * b), nat_one_mul_pure]
  rw [← h2ab]
  rw [nat_add_assoc_pure (a * a) (a * b) (a * b + b * b)]
  rw [nat_add_comm_pure (a * b) (b * b)]
  rw [← nat_add_assoc_pure (a * b) (b * b) (a * b)]
  rw [nat_add_comm_pure (a * b) (b * b)]
  rw [nat_add_assoc_pure (b * b) (a * b) (a * b)]
  rw [← nat_add_assoc_pure (a * a) (b * b) (a * b + a * b)]

private theorem natLeBool_true_iff : ∀ a b : Nat, natLeBool a b = true ↔ a ≤ b
  | 0, b => ⟨fun _ => nat_zero_le_pure b, fun _ => rfl⟩
  | a + 1, 0 => ⟨(fun h => by cases h), fun h => False.elim (nat_not_succ_le_zero_pure h)⟩
  | a + 1, b + 1 => by
      constructor
      · intro h
        exact nat_succ_le_succ_pure ((natLeBool_true_iff a b).mp h)
      · intro h
        exact (natLeBool_true_iff a b).mpr (nat_le_of_succ_le_succ_pure h)

private theorem natLeBool_false_iff : ∀ a b : Nat, natLeBool a b = false ↔ b + 1 ≤ a
  | 0, _ => ⟨(fun h => by cases h), fun h => False.elim (nat_not_succ_le_zero_pure h)⟩
  | a + 1, 0 => ⟨fun _ => nat_succ_le_succ_pure (nat_zero_le_pure a), fun _ => rfl⟩
  | a + 1, b + 1 => by
      constructor
      · intro h
        exact nat_succ_le_succ_pure ((natLeBool_false_iff a b).mp h)
      · intro h
        exact (natLeBool_false_iff a b).mpr (nat_le_of_succ_le_succ_pure h)

private theorem natLtBool_true_iff (a b : Nat) : natLtBool a b = true ↔ a + 1 ≤ b :=
  natLeBool_true_iff (a + 1) b

private theorem natLtBool_false_iff (a b : Nat) : natLtBool a b = false ↔ b ≤ a := by
  constructor
  · intro h
    exact nat_le_of_succ_le_succ_pure ((natLeBool_false_iff (a + 1) b).mp h)
  · intro h
    exact (natLeBool_false_iff (a + 1) b).mpr (nat_succ_le_succ_pure h)

private theorem natEqBool_true_iff : ∀ a b : Nat, natEqBool a b = true ↔ a = b
  | 0, 0 => ⟨fun _ => rfl, fun _ => rfl⟩
  | 0, _ + 1 => ⟨(fun h => by cases h), (fun h => by cases h)⟩
  | _ + 1, 0 => ⟨(fun h => by cases h), (fun h => by cases h)⟩
  | a + 1, b + 1 => by
      constructor
      · intro h
        exact congrArg Nat.succ ((natEqBool_true_iff a b).mp h)
      · intro h
        have hab : a = b := congrArg Nat.pred h
        rw [hab]
        exact (natEqBool_true_iff b b).mpr rfl

private theorem natEqBool_refl : ∀ a : Nat, natEqBool a a = true
  | 0 => rfl
  | a + 1 => natEqBool_refl a

private theorem natEqBool_false_iff (a b : Nat) : natEqBool a b = false ↔ a ≠ b := by
  constructor
  · intro hf heq
    rw [heq, natEqBool_refl] at hf
    cases hf
  · intro hne
    cases h : natEqBool a b with
    | false => rfl
    | true => exact False.elim (hne ((natEqBool_true_iff a b).mp h))

private theorem bool_or_true_iff (x y : Bool) : (x || y) = true ↔ x = true ∨ y = true := by
  cases x <;> cases y <;> constructor <;> intro h
  · cases h
  · cases h with | inl h1 => cases h1 | inr h2 => cases h2
  · exact Or.inr rfl
  · rfl
  · exact Or.inl rfl
  · rfl
  · exact Or.inl rfl
  · rfl

private theorem bool_or_false_iff (x y : Bool) : (x || y) = false ↔ x = false ∧ y = false := by
  cases x <;> cases y <;> constructor <;> intro h
  · exact ⟨rfl, rfl⟩
  · rfl
  · cases h
  · cases h.2
  · cases h
  · cases h.1
  · cases h
  · cases h.1

private theorem nat_mul_lt_cancel_left_pure {k a b : Nat}
    (h : k * a + 1 ≤ k * b) : a + 1 ≤ b := by
  cases hcmp : natLtBool a b with
  | true => exact (natLtBool_true_iff a b).mp hcmp
  | false =>
      have hba : b ≤ a := (natLtBool_false_iff a b).mp hcmp
      have hmul : k * b ≤ k * a := nat_mul_le_mul_left_pure k hba
      have hbad : k * a + 1 ≤ k * a := nat_le_trans_pure h hmul
      exact False.elim (nat_not_succ_le_self_pure (k * a) hbad)

private theorem nat_list_mem_filter_pure {α : Type} (p : α → Bool) :
    ∀ (xs : List α) (x : α), x ∈ xs.filter p → x ∈ xs ∧ p x = true
  | [], _, h => by cases h
  | a :: as, x, h => by
      unfold List.filter at h
      cases hp : p a with
      | true =>
          rw [hp] at h
          cases h with
          | head => exact ⟨List.Mem.head as, hp⟩
          | tail _ htail =>
              rcases nat_list_mem_filter_pure p as x htail with ⟨hmem, hpx⟩
              exact ⟨List.Mem.tail a hmem, hpx⟩
      | false =>
          rw [hp] at h
          rcases nat_list_mem_filter_pure p as x h with ⟨hmem, hpx⟩
          exact ⟨List.Mem.tail a hmem, hpx⟩

/-! ## Part 2: Domain-Concentration / Herfindahl Gate (`K-12`) -/

/-- Total active dispatches across all domain pillars. -/
def totalCount : List Nat → Nat
  | [] => 0
  | c :: cs => c + totalCount cs

/-- Sum of squared pillar counts `∑ c_i^2` (exact numerator of Herfindahl index `H = sumSq / T^2`). -/
def sumSq : List Nat → Nat
  | [] => 0
  | c :: cs => c * c + sumSq cs

/-- Count of domain pillars with strictly positive (`>= 1`) active work. -/
def countPositive : List Nat → Nat
  | [] => 0
  | 0 :: cs => countPositive cs
  | (_ + 1) :: cs => countPositive cs + 1

/-- Linear pass tracking the largest and second-largest pillar counts `(m1, m2)`. -/
def topTwoPairAux : Nat → Nat → List Nat → Nat × Nat
  | m1, m2, [] => (m1, m2)
  | m1, m2, c :: cs =>
      match natLeBool m1 c with
      | true => topTwoPairAux c m1 cs
      | false =>
          match natLeBool m2 c with
          | true => topTwoPairAux m1 c cs
          | false => topTwoPairAux m1 m2 cs

/-- Exact sum of the top-2 domain pillar counts. -/
def topTwoSum (cs : List Nat) : Nat :=
  let p := topTwoPairAux 0 0 cs
  p.1 + p.2

/-- Exact rational test `topTwoSum / total > 3 / 4` (`4 * topTwoSum > 3 * total`). -/
def topTwoExceedsThreeQuarters (cs : List Nat) : Bool :=
  natLtBool (3 * totalCount cs) (4 * topTwoSum cs)

/-- Exact rational test for raw Herfindahl `H = sumSq / T^2 > 1 / 2` (`2 * sumSq > T^2`). -/
def herfindahlExceedsHalf (cs : List Nat) : Bool :=
  natLtBool (totalCount cs * totalCount cs) (2 * sumSq cs)

/-- Exact rational test for normalized Herfindahl `H* = (D*H - 1)/(D - 1) > 1 / 2`,
    algebraically equivalent for `D >= 2` to `2 * D * sumSq > (D + 1) * T^2`. -/
def normHerfindahlExceedsHalf (cs : List Nat) : Bool :=
  natLtBool ((cs.length + 1) * (totalCount cs * totalCount cs)) (2 * cs.length * sumSq cs)

/-- Canonical `K-12` aperture trigger: fires whenever top-2 domain share exceeds `3/4`,
    normalized Herfindahl `H*` exceeds `1/2`, or raw Herfindahl `H` exceeds `1/2`. -/
def needsTangentialAperture (cs : List Nat) : Bool :=
  topTwoExceedsThreeQuarters cs || normHerfindahlExceedsHalf cs || herfindahlExceedsHalf cs

/-- Balanced uniform portfolio with `D` pillars each having `k` active slots. -/
def uniformPortfolio : Nat → Nat → List Nat
  | 0, _ => []
  | d + 1, k => k :: uniformPortfolio d k

/-- One-domain monopoly portfolio across `zeros + 1` pillars (`[t, 0, ..., 0]`). -/
def monopolyPortfolio (zeros : Nat) (t : Nat) : List Nat :=
  t :: uniformPortfolio zeros 0

/-- Two-domain duopoly portfolio across `zeros + 2` pillars (`[t1, t2, 0, ..., 0]`). -/
def duopolyPortfolio (zeros : Nat) (t1 t2 : Nat) : List Nat :=
  t1 :: t2 :: uniformPortfolio zeros 0

private theorem uniformPortfolio_length (k : Nat) :
    ∀ d : Nat, (uniformPortfolio d k).length = d
  | 0 => rfl
  | d + 1 => congrArg Nat.succ (uniformPortfolio_length k d)

private theorem uniformPortfolio_total (k : Nat) :
    ∀ d : Nat, totalCount (uniformPortfolio d k) = d * k
  | 0 => (nat_zero_mul_pure k).symm
  | d + 1 => by
      change k + totalCount (uniformPortfolio d k) = (d + 1) * k
      rw [uniformPortfolio_total k d, nat_succ_mul_pure d k, nat_add_comm_pure]

private theorem uniformPortfolio_sumSq (k : Nat) :
    ∀ d : Nat, sumSq (uniformPortfolio d k) = d * (k * k)
  | 0 => (nat_zero_mul_pure (k * k)).symm
  | d + 1 => by
      change k * k + sumSq (uniformPortfolio d k) = (d + 1) * (k * k)
      rw [uniformPortfolio_sumSq k d, nat_succ_mul_pure d (k * k), nat_add_comm_pure]

private theorem topTwoPairAux_const_le (k : Nat) :
    ∀ d m1 m2 : Nat, m1 ≤ k → m2 ≤ k →
      (topTwoPairAux m1 m2 (uniformPortfolio d k)).1 ≤ k ∧
      (topTwoPairAux m1 m2 (uniformPortfolio d k)).2 ≤ k
  | 0, _, _, hm1, hm2 => ⟨hm1, hm2⟩
  | d + 1, m1, m2, hm1, hm2 => by
      unfold uniformPortfolio topTwoPairAux
      have hle : natLeBool m1 k = true := (natLeBool_true_iff m1 k).mpr hm1
      rw [hle]
      exact topTwoPairAux_const_le k d k m1 (nat_le_refl_pure k) hm1

private theorem uniformPortfolio_topTwoSum_le (d k : Nat) :
    topTwoSum (uniformPortfolio d k) ≤ 2 * k := by
  unfold topTwoSum
  rcases topTwoPairAux_const_le k d 0 0 (nat_zero_le_pure k) (nat_zero_le_pure k) with ⟨h1, h2⟩
  have hsum : (topTwoPairAux 0 0 (uniformPortfolio d k)).1 +
              (topTwoPairAux 0 0 (uniformPortfolio d k)).2 ≤ k + k :=
    nat_add_le_add_pure h1 h2
  have h2k : k + k = 2 * k := by
    rw [nat_succ_mul_pure 1 k, nat_one_mul_pure]
  rw [h2k] at hsum
  exact hsum

private theorem topTwoPairAux_zeros_le (m1 m2 : Nat) (hge : m2 ≤ m1) :
    ∀ d : Nat, topTwoPairAux m1 m2 (uniformPortfolio d 0) = (m1, m2)
  | 0 => rfl
  | d + 1 => by
      unfold uniformPortfolio topTwoPairAux
      cases m1 with
      | zero =>
          cases m2 with
          | zero => exact topTwoPairAux_zeros_le 0 0 (nat_le_refl_pure 0) d
          | succ m2' => exact False.elim (nat_not_succ_le_zero_pure hge)
      | succ m1' =>
          cases m2 with
          | zero => exact topTwoPairAux_zeros_le (m1' + 1) 0 (nat_zero_le_pure (m1' + 1)) d
          | succ m2' => exact topTwoPairAux_zeros_le (m1' + 1) (m2' + 1) hge d

private theorem sumSq_le_total_sq : ∀ cs : List Nat, sumSq cs ≤ totalCount cs * totalCount cs
  | [] => Nat.le.refl
  | c :: cs => by
      unfold sumSq totalCount
      rw [nat_sq_add_pure c (totalCount cs)]
      have ih : sumSq cs ≤ totalCount cs * totalCount cs := sumSq_le_total_sq cs
      have h1 : c * c + sumSq cs ≤ c * c + totalCount cs * totalCount cs :=
        nat_add_le_add_left_pure (c * c) ih
      exact nat_le_trans_pure h1 (nat_le_add_right_pure _ (2 * (c * totalCount cs)))

private theorem totalCount_pos_of_countPositive :
    ∀ cs : List Nat, 1 ≤ countPositive cs → 1 ≤ totalCount cs
  | [], h => False.elim (nat_not_succ_le_zero_pure h)
  | 0 :: cs, h => by
      unfold countPositive at h
      unfold totalCount
      rw [nat_zero_add_pure]
      exact totalCount_pos_of_countPositive cs h
  | (c + 1) :: cs, _ => by
      unfold totalCount
      exact nat_le_trans_pure (nat_succ_le_succ_pure (nat_zero_le_pure c))
        (nat_le_add_right_pure (c + 1) (totalCount cs))

/-- Firing theorem 1: whenever top-2 domain share strictly exceeds `3/4`
    (`3 * total < 4 * topTwoSum`), `K-12` fires deterministically. -/
theorem sop28_k12_fires_on_top_two_exceeding_three_quarters (cs : List Nat)
    (h : 3 * totalCount cs + 1 ≤ 4 * topTwoSum cs) :
    needsTangentialAperture cs = true := by
  unfold needsTangentialAperture
  have ht : topTwoExceedsThreeQuarters cs = true :=
    (natLtBool_true_iff (3 * totalCount cs) (4 * topTwoSum cs)).mpr h
  rw [ht]
  rfl

/-- Firing theorem 2: whenever normalized Herfindahl `H*` strictly exceeds `1/2`
    (`(D + 1) * T^2 < 2 * D * sumSq`), `K-12` fires deterministically. -/
theorem sop28_k12_fires_on_norm_herfindahl_exceeding_half (cs : List Nat)
    (h : (cs.length + 1) * (totalCount cs * totalCount cs) + 1 ≤ 2 * cs.length * sumSq cs) :
    needsTangentialAperture cs = true := by
  unfold needsTangentialAperture
  have hn : normHerfindahlExceedsHalf cs = true :=
    (natLtBool_true_iff ((cs.length + 1) * (totalCount cs * totalCount cs))
      (2 * cs.length * sumSq cs)).mpr h
  rw [hn]
  cases topTwoExceedsThreeQuarters cs <;> cases herfindahlExceedsHalf cs <;> rfl

/-- Firing theorem 3: whenever raw Herfindahl `H` strictly exceeds `1/2`
    (`T^2 < 2 * sumSq`), `K-12` fires deterministically. -/
theorem sop28_k12_fires_on_raw_herfindahl_exceeding_half (cs : List Nat)
    (h : totalCount cs * totalCount cs + 1 ≤ 2 * sumSq cs) :
    needsTangentialAperture cs = true := by
  unfold needsTangentialAperture
  have hh : herfindahlExceedsHalf cs = true :=
    (natLtBool_true_iff (totalCount cs * totalCount cs) (2 * sumSq cs)).mpr h
  rw [hh]
  cases topTwoExceedsThreeQuarters cs <;> cases normHerfindahlExceedsHalf cs <;> rfl

/-- Algebraic hierarchy: for ANY portfolio `cs`, normalized Herfindahl
    `H* > 1/2` strictly implies raw Herfindahl `H > 1/2`. -/
theorem sop28_norm_herfindahl_implies_raw_herfindahl (cs : List Nat)
    (hnorm : normHerfindahlExceedsHalf cs = true) :
    herfindahlExceedsHalf cs = true := by
  have h1 : (cs.length + 1) * (totalCount cs * totalCount cs) + 1 ≤ 2 * cs.length * sumSq cs :=
    (natLtBool_true_iff _ _).mp hnorm
  have hle : cs.length * (totalCount cs * totalCount cs) ≤
      (cs.length + 1) * (totalCount cs * totalCount cs) :=
    nat_mul_le_mul_right_pure (Nat.le.step Nat.le.refl) (totalCount cs * totalCount cs)
  have h2 : cs.length * (totalCount cs * totalCount cs) + 1 ≤ 2 * cs.length * sumSq cs :=
    nat_le_trans_pure (nat_succ_le_succ_pure hle) h1
  have hrhs : 2 * cs.length * sumSq cs = cs.length * (2 * sumSq cs) := by
    rw [nat_mul_comm_pure 2 cs.length, nat_mul_assoc_pure cs.length 2 (sumSq cs)]
  rw [hrhs] at h2
  have h3 : totalCount cs * totalCount cs + 1 ≤ 2 * sumSq cs :=
    nat_mul_lt_cancel_left_pure h2
  exact (natLtBool_true_iff (totalCount cs * totalCount cs) (2 * sumSq cs)).mpr h3

/-- Exact propositional characterization of the `K-12` aperture trigger. -/
theorem sop28_k12_exact_iff (cs : List Nat) :
    needsTangentialAperture cs = true ↔
      (3 * totalCount cs + 1 ≤ 4 * topTwoSum cs ∨
       (cs.length + 1) * (totalCount cs * totalCount cs) + 1 ≤ 2 * cs.length * sumSq cs ∨
       totalCount cs * totalCount cs + 1 ≤ 2 * sumSq cs) := by
  unfold needsTangentialAperture topTwoExceedsThreeQuarters normHerfindahlExceedsHalf
    herfindahlExceedsHalf
  constructor
  · intro h
    cases (bool_or_true_iff _ _).mp h with
    | inl h12 =>
        cases (bool_or_true_iff _ _).mp h12 with
        | inl h1 => exact Or.inl ((natLtBool_true_iff _ _).mp h1)
        | inr h2 => exact Or.inr (Or.inl ((natLtBool_true_iff _ _).mp h2))
    | inr h3 => exact Or.inr (Or.inr ((natLtBool_true_iff _ _).mp h3))
  · intro h
    cases h with
    | inl h1 =>
        have b1 := (natLtBool_true_iff _ _).mpr h1
        rw [b1]; rfl
    | inr h23 =>
        cases h23 with
        | inl h2 =>
            have b2 := (natLtBool_true_iff _ _).mpr h2
            rw [b2]
            cases natLtBool (3 * totalCount cs) (4 * topTwoSum cs) <;>
            cases natLtBool (totalCount cs * totalCount cs) (2 * sumSq cs) <;> rfl
        | inr h3 =>
            have b3 := (natLtBool_true_iff _ _).mpr h3
            rw [b3]
            cases natLtBool (3 * totalCount cs) (4 * topTwoSum cs) <;>
            cases natLtBool ((cs.length + 1) * (totalCount cs * totalCount cs))
              (2 * cs.length * sumSq cs) <;> rfl

/-- Balanced-portfolio non-firing theorem: on ANY balanced multi-domain portfolio
    with `D >= 3` equal-weight pillars (`[k, k, ..., k]`), `needsTangentialAperture = false`. -/
theorem sop28_k12_silent_on_balanced_portfolio (d k : Nat) (hd : 3 ≤ d) :
    needsTangentialAperture (uniformPortfolio d k) = false := by
  unfold needsTangentialAperture
  have hlen : (uniformPortfolio d k).length = d := uniformPortfolio_length k d
  have htot : totalCount (uniformPortfolio d k) = d * k := uniformPortfolio_total k d
  have hsq : sumSq (uniformPortfolio d k) = d * (k * k) := uniformPortfolio_sumSq k d
  -- (1) Top-2 share <= 2/3 <= 3/4: 4 * topTwoSum <= 8 * k <= 9 * k <= 3 * d * k
  have htop_false : topTwoExceedsThreeQuarters (uniformPortfolio d k) = false := by
    unfold topTwoExceedsThreeQuarters
    rw [htot]
    have h1 : 4 * topTwoSum (uniformPortfolio d k) ≤ 4 * (2 * k) :=
      nat_mul_le_mul_left_pure 4 (uniformPortfolio_topTwoSum_le d k)
    have h42 : 4 * (2 * k) = 8 * k := by
      rw [← nat_mul_assoc_pure 4 2 k]
    have h89 : 8 * k ≤ 9 * k := nat_mul_le_mul_right_pure (Nat.le.step Nat.le.refl) k
    have h93d : 9 * k ≤ 3 * (d * k) := by
      have h33 : 9 * k = 3 * (3 * k) := by rw [← nat_mul_assoc_pure 3 3 k]
      rw [h33]
      exact nat_mul_le_mul_left_pure 3 (nat_mul_le_mul_right_pure hd k)
    rw [h42] at h1
    exact (natLtBool_false_iff _ _).mpr (nat_le_trans_pure h1 (nat_le_trans_pure h89 h93d))
  -- (2) Raw Herfindahl H = 1/d <= 1/3 <= 1/2: 2 * d * k^2 <= d^2 * k^2
  have hraw_le : 2 * sumSq (uniformPortfolio d k) ≤
      totalCount (uniformPortfolio d k) * totalCount (uniformPortfolio d k) := by
    rw [hsq, htot]
    have hdk2 : (d * k) * (d * k) = (d * d) * (k * k) := by
      rw [nat_mul_assoc_pure d k (d * k),
          ← nat_mul_assoc_pure k d k,
          nat_mul_comm_pure k d,
          nat_mul_assoc_pure d k k,
          ← nat_mul_assoc_pure d d (k * k)]
    rw [hdk2, ← nat_mul_assoc_pure 2 d (k * k)]
    have h2d : 2 ≤ d := nat_le_trans_pure (Nat.le.step Nat.le.refl) hd
    have h2dd : 2 * d ≤ d * d := nat_mul_le_mul_right_pure h2d d
    exact nat_mul_le_mul_right_pure h2dd (k * k)
  have hraw_false : herfindahlExceedsHalf (uniformPortfolio d k) = false :=
    (natLtBool_false_iff _ _).mpr hraw_le
  -- (3) Normalized Herfindahl H* = 0 <= 1/2: 2 * d * (d * k^2) <= (d + 1) * (d * k)^2
  have hnorm_false : normHerfindahlExceedsHalf (uniformPortfolio d k) = false := by
    unfold normHerfindahlExceedsHalf
    rw [hlen, hsq, htot]
    have hdk2 : (d * k) * (d * k) = (d * d) * (k * k) := by
      rw [nat_mul_assoc_pure d k (d * k),
          ← nat_mul_assoc_pure k d k,
          nat_mul_comm_pure k d,
          nat_mul_assoc_pure d k k,
          ← nat_mul_assoc_pure d d (k * k)]
    have hlhs : 2 * d * (d * (k * k)) = 2 * ((d * d) * (k * k)) := by
      rw [nat_mul_assoc_pure 2 d (d * (k * k)),
          ← nat_mul_assoc_pure d d (k * k)]
    rw [hdk2, hlhs]
    have h2dp1 : 2 ≤ d + 1 :=
      nat_le_trans_pure (Nat.le.step Nat.le.refl) (nat_le_trans_pure hd (Nat.le.step Nat.le.refl))
    exact (natLtBool_false_iff _ _).mpr (nat_mul_le_mul_right_pure h2dp1 ((d * d) * (k * k)))
  rw [htop_false, hnorm_false, hraw_false]
  rfl

/-- Single-domain monopoly theorem: across any `D = zeros + 1 >= 3` pillars with `t >= 1`
    slots concentrated in one domain, top-2 share, normalized Herfindahl, and `K-12` ALL fire. -/
theorem sop28_k12_fires_on_monopoly_portfolio (zeros t : Nat) (hz : 2 ≤ zeros) (ht : 1 ≤ t) :
    needsTangentialAperture (monopolyPortfolio zeros t) = true ∧
    topTwoExceedsThreeQuarters (monopolyPortfolio zeros t) = true ∧
    normHerfindahlExceedsHalf (monopolyPortfolio zeros t) = true := by
  have htot : totalCount (monopolyPortfolio zeros t) = t := by
    unfold monopolyPortfolio totalCount
    rw [uniformPortfolio_total 0 zeros]
    rfl
  have hsq : sumSq (monopolyPortfolio zeros t) = t * t := by
    unfold monopolyPortfolio sumSq
    rw [uniformPortfolio_sumSq 0 zeros]
    rfl
  have hlen : (monopolyPortfolio zeros t).length = zeros + 1 := by
    unfold monopolyPortfolio
    exact congrArg Nat.succ (uniformPortfolio_length 0 zeros)
  have htop_eq : topTwoSum (monopolyPortfolio zeros t) = t := by
    unfold monopolyPortfolio topTwoSum topTwoPairAux
    have h0t : natLeBool 0 t = true := rfl
    rw [h0t]
    rw [topTwoPairAux_zeros_le t 0 (nat_zero_le_pure t) zeros]
    rfl
  have htop_true : topTwoExceedsThreeQuarters (monopolyPortfolio zeros t) = true := by
    unfold topTwoExceedsThreeQuarters
    rw [htot, htop_eq]
    have h4t : 4 * t = 3 * t + t := nat_succ_mul_pure 3 t
    rw [h4t]
    exact (natLtBool_true_iff (3 * t) (3 * t + t)).mpr (nat_add_le_add_left_pure (3 * t) ht)
  have hnorm_true : normHerfindahlExceedsHalf (monopolyPortfolio zeros t) = true := by
    unfold normHerfindahlExceedsHalf
    rw [hlen, htot, hsq]
    have htt_pos : 1 ≤ t * t := nat_mul_pos_pure ht ht
    have hcoef : (zeros + 1) + 1 + 1 ≤ 2 * (zeros + 1) := by
      have h2z : 2 * (zeros + 1) = (zeros + 1) + (zeros + 1) := by
        rw [nat_succ_mul_pure 1 (zeros + 1), nat_one_mul_pure]
      rw [h2z]
      have h2z' : 2 ≤ zeros + 1 := nat_le_trans_pure hz (Nat.le.step Nat.le.refl)
      rw [nat_add_assoc_pure (zeros + 1) 1 1]
      exact nat_add_le_add_left_pure (zeros + 1) h2z'
    have hmul : ((zeros + 1) + 1 + 1) * (t * t) ≤ (2 * (zeros + 1)) * (t * t) :=
      nat_mul_le_mul_right_pure hcoef (t * t)
    have hstep : ((zeros + 1) + 1) * (t * t) + 1 ≤ ((zeros + 1) + 1 + 1) * (t * t) := by
      rw [nat_succ_mul_pure ((zeros + 1) + 1) (t * t)]
      exact nat_add_le_add_left_pure (((zeros + 1) + 1) * (t * t)) htt_pos
    exact (natLtBool_true_iff _ _).mpr (nat_le_trans_pure hstep hmul)
  have hk12 : needsTangentialAperture (monopolyPortfolio zeros t) = true := by
    unfold needsTangentialAperture
    rw [htop_true]
    rfl
  exact ⟨hk12, htop_true, hnorm_true⟩

/-- Two-domain duopoly theorem: across `D = zeros + 2 >= 3` pillars, concentrating all
    `t1 + t2 >= 1` active slots inside just two pillars (`[t1, t2, 0, ...]`) ALWAYS
    trips `topTwoExceedsThreeQuarters` and `needsTangentialAperture`. -/
theorem sop28_k12_fires_on_two_domain_duopoly (zeros t1 t2 : Nat) (hpos : 1 ≤ t1 + t2) :
    topTwoExceedsThreeQuarters (duopolyPortfolio zeros t1 t2) = true ∧
    needsTangentialAperture (duopolyPortfolio zeros t1 t2) = true := by
  have htot : totalCount (duopolyPortfolio zeros t1 t2) = t1 + t2 := by
    change t1 + (t2 + totalCount (uniformPortfolio zeros 0)) = t1 + t2
    rw [uniformPortfolio_total 0 zeros]
    rfl
  have htop_eq : topTwoSum (duopolyPortfolio zeros t1 t2) = t1 + t2 := by
    change (let p := topTwoPairAux t1 0 (t2 :: uniformPortfolio zeros 0); p.1 + p.2) = t1 + t2
    unfold topTwoPairAux
    cases hcmp : natLeBool t1 t2 with
    | true =>
        have hle : t1 ≤ t2 := (natLeBool_true_iff t1 t2).mp hcmp
        rw [topTwoPairAux_zeros_le t2 t1 hle zeros]
        exact nat_add_comm_pure t2 t1
    | false =>
        have hgt : t2 + 1 ≤ t1 := (natLeBool_false_iff t1 t2).mp hcmp
        have hle : t2 ≤ t1 := nat_le_trans_pure (Nat.le.step Nat.le.refl) hgt
        have h0 : natLeBool 0 t2 = true := rfl
        rw [h0, topTwoPairAux_zeros_le t1 t2 hle zeros]
  have htop_true : topTwoExceedsThreeQuarters (duopolyPortfolio zeros t1 t2) = true := by
    unfold topTwoExceedsThreeQuarters
    rw [htot, htop_eq]
    have h4 : 4 * (t1 + t2) = 3 * (t1 + t2) + (t1 + t2) := nat_succ_mul_pure 3 (t1 + t2)
    rw [h4]
    exact (natLtBool_true_iff _ _).mpr (nat_add_le_add_left_pure (3 * (t1 + t2)) hpos)
  have hk12 : needsTangentialAperture (duopolyPortfolio zeros t1 t2) = true := by
    unfold needsTangentialAperture
    rw [htop_true]
    rfl
  exact ⟨htop_true, hk12⟩

/-- Universal portfolio diversity theorem: whenever a portfolio has strictly positive
    activity across `>= 2` distinct domain pillars, its exact Rényi-2 / Gini-Simpson
    diversity `1 - H = (T^2 - sumSq) / T^2` is strictly positive (`sumSq < T^2`). -/
theorem sop28_two_active_pillars_positive_portfolio_entropy :
    ∀ cs : List Nat, 2 ≤ countPositive cs → sumSq cs + 1 ≤ totalCount cs * totalCount cs
  | [], h => False.elim (nat_not_succ_le_zero_pure h)
  | 0 :: cs, h => by
      unfold countPositive at h
      unfold sumSq totalCount
      rw [nat_zero_add_pure, nat_zero_add_pure]
      exact sop28_two_active_pillars_positive_portfolio_entropy cs h
  | (c + 1) :: cs, h => by
      unfold countPositive at h
      have hrest_pos : 1 ≤ countPositive cs := nat_le_of_succ_le_succ_pure h
      have htot_rest : 1 ≤ totalCount cs := totalCount_pos_of_countPositive cs hrest_pos
      unfold sumSq totalCount
      rw [nat_sq_add_pure (c + 1) (totalCount cs)]
      have hsq_le : sumSq cs ≤ totalCount cs * totalCount cs := sumSq_le_total_sq cs
      have hbase : (c + 1) * (c + 1) + sumSq cs ≤
          (c + 1) * (c + 1) + totalCount cs * totalCount cs :=
        nat_add_le_add_left_pure ((c + 1) * (c + 1)) hsq_le
      have hc_pos : 1 ≤ c + 1 := nat_succ_le_succ_pure (nat_zero_le_pure c)
      have hprod_pos : 1 ≤ (c + 1) * totalCount cs := nat_mul_pos_pure hc_pos htot_rest
      have h2prod_pos : 1 ≤ 2 * ((c + 1) * totalCount cs) :=
        nat_mul_pos_pure (Nat.le.step Nat.le.refl) hprod_pos
      have hstep : ((c + 1) * (c + 1) + sumSq cs) + 1 ≤
          ((c + 1) * (c + 1) + totalCount cs * totalCount cs) + 2 * ((c + 1) * totalCount cs) :=
        nat_add_le_add_pure hbase h2prod_pos
      exact hstep

/-! ## Part 3: 3-Step Tangential Aperture Soundness (`Law 5` Anti-Smuggling) -/

/-- Stage A->B bare-operator witness: disciplinary vocabulary stripped down to an exact
    coordinate-, unit-, and radix-free invariant or operator map. -/
structure BareOperator where
  id : Nat
  labelStripped : Bool
  hasExactInvariant : Bool
  deriving Repr, DecidableEq

/-- Explicit falsifiable kill gate accompanying a tangential strike. -/
structure KillGate where
  id : Nat
  falsifiable : Bool
  hasExactQOrMatchedNull : Bool
  hasPreregHash : Bool
  deriving Repr, DecidableEq

/-- A candidate tangential strike transferring a bare operator from `sourceDomain` to
    an orthogonal `targetDomain` under an explicit falsifiable `killGate`. -/
structure TangentialStrike where
  bareOperator : BareOperator
  sourceDomain : Nat
  targetDomain : Nat
  killGate : KillGate
  deriving Repr, DecidableEq

/-- The current top-2 active domain cluster (the tunnel-vision cluster to step outside of). -/
structure ActiveCluster where
  top1 : Nat
  top2 : Nat
  deriving Repr, DecidableEq

/-- Checks whether domain `d` belongs to the active top-2 tunnel-vision cluster. -/
def ActiveCluster.contains (c : ActiveCluster) (d : Nat) : Bool :=
  natEqBool d c.top1 || natEqBool d c.top2

/-- Decidable 3-step `SOP-28` tangential strike acceptance gate:
    Requires ALL THREE:
    (a) Stage A->B label-stripped bare operator witness (`labelStripped && hasExactInvariant`),
    (b) strict orthogonality (`targetDomain ∉ {top1, top2}`),
    (c) explicit falsifiable exact-Q or matched-null kill gate (`falsifiable && hasExactQOrMatchedNull`). -/
def acceptTangentialStrike (cluster : ActiveCluster) (s : TangentialStrike) : Bool :=
  match s.bareOperator.labelStripped with
  | false => false
  | true =>
      match s.bareOperator.hasExactInvariant with
      | false => false
      | true =>
          match cluster.contains s.targetDomain with
          | true => false
          | false =>
              match s.killGate.falsifiable with
              | false => false
              | true => s.killGate.hasExactQOrMatchedNull

/-- Propositional Law-5 + Orthogonality + Falsifiability acceptance invariant. -/
def StrikeAccepted (cluster : ActiveCluster) (s : TangentialStrike) : Prop :=
  s.bareOperator.labelStripped = true ∧
  s.bareOperator.hasExactInvariant = true ∧
  s.targetDomain ≠ cluster.top1 ∧
  s.targetDomain ≠ cluster.top2 ∧
  s.killGate.falsifiable = true ∧
  s.killGate.hasExactQOrMatchedNull = true

/-- Filter retaining ONLY valid, non-smuggled, strictly orthogonal, falsifiable strikes. -/
def filterAcceptedStrikes (cluster : ActiveCluster) (strikes : List TangentialStrike) :
    List TangentialStrike :=
  strikes.filter (acceptTangentialStrike cluster)

/-- Exact characterization of 3-step tangential strike acceptance. -/
theorem sop28_accept_iff_three_gates (cluster : ActiveCluster) (s : TangentialStrike) :
    acceptTangentialStrike cluster s = true ↔ StrikeAccepted cluster s := by
  unfold acceptTangentialStrike StrikeAccepted ActiveCluster.contains
  constructor
  · intro h
    cases hls : s.bareOperator.labelStripped with
    | false => rw [hls] at h; cases h
    | true =>
        rw [hls] at h
        cases hinv : s.bareOperator.hasExactInvariant with
        | false => rw [hinv] at h; cases h
        | true =>
            rw [hinv] at h
            cases hmem : (natEqBool s.targetDomain cluster.top1 ||
                          natEqBool s.targetDomain cluster.top2) with
            | true => rw [hmem] at h; cases h
            | false =>
                rw [hmem] at h
                rcases (bool_or_false_iff _ _).mp hmem with ⟨hne1b, hne2b⟩
                have hne1 : s.targetDomain ≠ cluster.top1 := (natEqBool_false_iff _ _).mp hne1b
                have hne2 : s.targetDomain ≠ cluster.top2 := (natEqBool_false_iff _ _).mp hne2b
                cases hfal : s.killGate.falsifiable with
                | false => rw [hfal] at h; cases h
                | true =>
                    rw [hfal] at h
                    exact ⟨rfl, rfl, hne1, hne2, rfl, h⟩
  · rintro ⟨hls, hinv, hne1, hne2, hfal, hqn⟩
    have hne1b : natEqBool s.targetDomain cluster.top1 = false :=
      (natEqBool_false_iff _ _).mpr hne1
    have hne2b : natEqBool s.targetDomain cluster.top2 = false :=
      (natEqBool_false_iff _ _).mpr hne2
    rw [hls, hinv, hne1b, hne2b]
    change (match s.killGate.falsifiable with | false => false | true => s.killGate.hasExactQOrMatchedNull) = true
    rw [hfal, hqn]

/-- Law-5 anti-smuggling theorem 1: any vocabulary-only analogy without Stage-A label
    stripping is deterministically rejected. -/
theorem sop28_reject_vocabulary_only_smuggling (cluster : ActiveCluster) (s : TangentialStrike)
    (hunstripped : s.bareOperator.labelStripped = false) :
    acceptTangentialStrike cluster s = false := by
  unfold acceptTangentialStrike
  rw [hunstripped]

/-- Law-5 anti-smuggling theorem 2: any analogy lacking a Stage-B bare exact invariant
    witness is deterministically rejected. -/
theorem sop28_reject_missing_bare_invariant (cluster : ActiveCluster) (s : TangentialStrike)
    (hnoinv : s.bareOperator.hasExactInvariant = false) :
    acceptTangentialStrike cluster s = false := by
  unfold acceptTangentialStrike
  cases s.bareOperator.labelStripped with
  | false => rfl
  | true => rw [hnoinv]

/-- Anti-tunnel-vision rejection 1: any strike targeting `cluster.top1` is rejected. -/
theorem sop28_reject_tunnel_vision_top1 (cluster : ActiveCluster) (s : TangentialStrike)
    (htop1 : s.targetDomain = cluster.top1) :
    acceptTangentialStrike cluster s = false := by
  unfold acceptTangentialStrike ActiveCluster.contains
  cases s.bareOperator.labelStripped with
  | false => rfl
  | true =>
      cases s.bareOperator.hasExactInvariant with
      | false => rfl
      | true =>
          rw [htop1, natEqBool_refl]
          rfl

/-- Anti-tunnel-vision rejection 2: any strike targeting `cluster.top2` is rejected. -/
theorem sop28_reject_tunnel_vision_top2 (cluster : ActiveCluster) (s : TangentialStrike)
    (htop2 : s.targetDomain = cluster.top2) :
    acceptTangentialStrike cluster s = false := by
  unfold acceptTangentialStrike ActiveCluster.contains
  cases s.bareOperator.labelStripped with
  | false => rfl
  | true =>
      cases s.bareOperator.hasExactInvariant with
      | false => rfl
      | true =>
          rw [htop2, natEqBool_refl]
          cases natEqBool cluster.top2 cluster.top1 <;> rfl

/-- Falsifiability rejection 1: any strike whose kill gate is unfalsifiable is rejected. -/
theorem sop28_reject_unfalsifiable_kill_gate (cluster : ActiveCluster) (s : TangentialStrike)
    (hunfal : s.killGate.falsifiable = false) :
    acceptTangentialStrike cluster s = false := by
  unfold acceptTangentialStrike
  cases s.bareOperator.labelStripped with
  | false => rfl
  | true =>
      cases s.bareOperator.hasExactInvariant with
      | false => rfl
      | true =>
          cases cluster.contains s.targetDomain with
          | true => rfl
          | false => rw [hunfal]

/-- Falsifiability rejection 2: any strike lacking an exact-Q or matched-null kill gate
    is deterministically rejected. -/
theorem sop28_reject_missing_exact_q_or_null (cluster : ActiveCluster) (s : TangentialStrike)
    (hnoqn : s.killGate.hasExactQOrMatchedNull = false) :
    acceptTangentialStrike cluster s = false := by
  unfold acceptTangentialStrike
  cases s.bareOperator.labelStripped with
  | false => rfl
  | true =>
      cases s.bareOperator.hasExactInvariant with
      | false => rfl
      | true =>
          cases cluster.contains s.targetDomain with
          | true => rfl
          | false =>
              cases s.killGate.falsifiable with
              | false => rfl
              | true => exact hnoqn

/-- Zero-smuggling wave filter theorem: every strike surviving `filterAcceptedStrikes`
    satisfies ALL THREE gates (`StrikeAccepted`). -/
theorem sop28_filter_strikes_all_sound (cluster : ActiveCluster)
    (strikes : List TangentialStrike) (s : TangentialStrike)
    (hmem : s ∈ filterAcceptedStrikes cluster strikes) :
    StrikeAccepted cluster s := by
  unfold filterAcceptedStrikes at hmem
  rcases nat_list_mem_filter_pure (acceptTangentialStrike cluster) strikes s hmem with ⟨_, hacc⟩
  exact (sop28_accept_iff_three_gates cluster s).mp hacc

/-! ## Part 4: Anti-Tunnel-Vision Escape, Bounded Streak (`<= 4`), & Orthogonal Entropy -/

/-- A single frontier dispatch slot: either core cluster work or a tangential strike. -/
inductive DispatchSlot where
  | ClusterCore (domain : Nat)
  | OrthogonalStrike (strike : TangentialStrike)
  deriving Repr, DecidableEq

/-- True iff `slot` is an accepted, non-smuggled, strictly orthogonal tangential strike. -/
def DispatchSlot.isAcceptedOrthogonal (cluster : ActiveCluster) : DispatchSlot → Bool
  | .ClusterCore _ => false
  | .OrthogonalStrike s => acceptTangentialStrike cluster s

/-- Count of accepted orthogonal tangential strikes in a frontier wave. -/
def countOrthogonal (cluster : ActiveCluster) : List (Bool × DispatchSlot) → Nat
  | [] => 0
  | (_, slot) :: rest =>
      match slot.isAcceptedOrthogonal cluster with
      | true => countOrthogonal cluster rest + 1
      | false => countOrthogonal cluster rest

/-- Count of non-orthogonal (core cluster) dispatches in a frontier wave. -/
def countCore (cluster : ActiveCluster) : List (Bool × DispatchSlot) → Nat
  | [] => 0
  | (_, slot) :: rest =>
      match slot.isAcceptedOrthogonal cluster with
      | true => countCore cluster rest
      | false => countCore cluster rest + 1

private theorem countCore_add_countOrthogonal (cluster : ActiveCluster) :
    ∀ wave : List (Bool × DispatchSlot),
      countCore cluster wave + countOrthogonal cluster wave = wave.length
  | [] => rfl
  | (_, slot) :: rest => by
      unfold countCore countOrthogonal List.length
      cases slot.isAcceptedOrthogonal cluster with
      | true => exact congrArg Nat.succ (countCore_add_countOrthogonal cluster rest)
      | false =>
          rw [nat_succ_add_pure]
          exact congrArg Nat.succ (countCore_add_countOrthogonal cluster rest)

/-- One legal `SOP-28` scheduler transition from consecutive monopoly streak `streak`
    to `nextStreak` under `K-12` alert flag `k12Alert`:
    - Either dispatch an accepted orthogonal tangential strike (resetting `nextStreak = 0`),
    - Or dispatch core work ONLY when `k12Alert = false` AND `streak + 1 ≤ 4` (`streak ≤ 3`),
      incrementing `nextStreak = streak + 1`. -/
def ValidSop28Step (cluster : ActiveCluster) (k12Alert : Bool) (streak : Nat)
    (slot : DispatchSlot) (nextStreak : Nat) : Prop :=
  (slot.isAcceptedOrthogonal cluster = true ∧ nextStreak = 0) ∨
  (k12Alert = false ∧ streak + 1 ≤ 4 ∧
   slot.isAcceptedOrthogonal cluster = false ∧ nextStreak = streak + 1)

/-- Deterministic streak update corresponding to a `SOP-28` dispatch step. -/
def updateStreak (cluster : ActiveCluster) (streak : Nat) (slot : DispatchSlot) : Nat :=
  match slot.isAcceptedOrthogonal cluster with
  | true => 0
  | false => streak + 1

/-- Inductive validity predicate for a multi-slot frontier wave under `SOP-28`. -/
inductive ValidSop28Schedule (cluster : ActiveCluster) :
    Nat → List (Bool × DispatchSlot) → Prop where
  | nil (streak : Nat) (hb : streak ≤ 4) : ValidSop28Schedule cluster streak []
  | cons {streak : Nat} {k12Alert : Bool} {slot : DispatchSlot}
      {rest : List (Bool × DispatchSlot)}
      (hstep : ValidSop28Step cluster k12Alert streak slot (updateStreak cluster streak slot))
      (htail : ValidSop28Schedule cluster (updateStreak cluster streak slot) rest) :
      ValidSop28Schedule cluster streak ((k12Alert, slot) :: rest)

/-- Final consecutive monopoly streak after running `wave` from initial `streak`. -/
def finalStreak (cluster : ActiveCluster) : Nat → List (Bool × DispatchSlot) → Nat
  | streak, [] => streak
  | streak, (_, slot) :: rest => finalStreak cluster (updateStreak cluster streak slot) rest

/-- Immediate `K-12` escape theorem: whenever `K-12` fires (`k12Alert = true`),
    the `SOP-28` scheduler MUST dispatch an accepted orthogonal strike and reset streak to `0`. -/
theorem sop28_k12_alert_forces_orthogonal_strike (cluster : ActiveCluster)
    (streak nextStreak : Nat) (slot : DispatchSlot)
    (hstep : ValidSop28Step cluster true streak slot nextStreak) :
    slot.isAcceptedOrthogonal cluster = true ∧ nextStreak = 0 := by
  cases hstep with
  | inl hortho => exact hortho
  | inr hcore => cases hcore.1

/-- Single-step bounded streak invariant: `streak ≤ 4` is preserved across every legal step. -/
theorem sop28_step_preserves_streak_bound (cluster : ActiveCluster)
    (k12Alert : Bool) (streak nextStreak : Nat) (slot : DispatchSlot)
    (hstep : ValidSop28Step cluster k12Alert streak slot nextStreak) :
    nextStreak ≤ 4 := by
  cases hstep with
  | inl hortho =>
      rw [hortho.2]
      exact nat_zero_le_pure 4
  | inr hcore =>
      rw [hcore.2.2.2]
      exact hcore.2.1

/-- Multi-step bounded streak theorem: across ANY `ValidSop28Schedule`, the monopoly streak
    never exceeds `4` at completion (and by induction at every prefix). -/
theorem sop28_schedule_bounded_streak (cluster : ActiveCluster)
    {streak : Nat} {wave : List (Bool × DispatchSlot)}
    (hsched : ValidSop28Schedule cluster streak wave) :
    finalStreak cluster streak wave ≤ 4 := by
  induction hsched with
  | nil _ hb => exact hb
  | cons _ _ ih => exact ih

/-- Anti-tunnel-vision escape theorem (`1`-in-`5` quota): in ANY `5` consecutive frontier
    slots under `ValidSop28Schedule` (starting from ANY `streak`), at least ONE slot MUST
    be an accepted orthogonal tangential strike — no domain cluster can monopolize `> 4`
    consecutive frontier dispatches! -/
theorem sop28_five_consecutive_slots_must_escape (cluster : ActiveCluster)
    (streak : Nat) (e0 e1 e2 e3 e4 : Bool × DispatchSlot)
    (rest : List (Bool × DispatchSlot))
    (hsched : ValidSop28Schedule cluster streak (e0 :: e1 :: e2 :: e3 :: e4 :: rest)) :
    e0.2.isAcceptedOrthogonal cluster = true ∨
    e1.2.isAcceptedOrthogonal cluster = true ∨
    e2.2.isAcceptedOrthogonal cluster = true ∨
    e3.2.isAcceptedOrthogonal cluster = true ∨
    e4.2.isAcceptedOrthogonal cluster = true := by
  rcases e0 with ⟨k0, s0⟩
  rcases e1 with ⟨k1, s1⟩
  rcases e2 with ⟨k2, s2⟩
  rcases e3 with ⟨k3, s3⟩
  rcases e4 with ⟨k4, s4⟩
  cases hsched with
  | cons hs0 ht0 =>
      cases hs0 with
      | inl ho0 => exact Or.inl ho0.1
      | inr hc0 =>
          have hu0 : updateStreak cluster streak s0 = streak + 1 := hc0.2.2.2
          rw [hu0] at ht0
          cases ht0 with
          | cons hs1 ht1 =>
              cases hs1 with
              | inl ho1 => exact Or.inr (Or.inl ho1.1)
              | inr hc1 =>
                  have hu1 : updateStreak cluster (streak + 1) s1 = streak + 2 := hc1.2.2.2
                  rw [hu1] at ht1
                  cases ht1 with
                  | cons hs2 ht2 =>
                      cases hs2 with
                      | inl ho2 => exact Or.inr (Or.inr (Or.inl ho2.1))
                      | inr hc2 =>
                          have hu2 : updateStreak cluster (streak + 2) s2 = streak + 3 :=
                            hc2.2.2.2
                          rw [hu2] at ht2
                          cases ht2 with
                          | cons hs3 ht3 =>
                              cases hs3 with
                              | inl ho3 => exact Or.inr (Or.inr (Or.inr (Or.inl ho3.1)))
                              | inr hc3 =>
                                  have hu3 : updateStreak cluster (streak + 3) s3 = streak + 4 :=
                                    hc3.2.2.2
                                  rw [hu3] at ht3
                                  cases ht3 with
                                  | cons hs4 _ =>
                                      cases hs4 with
                                      | inl ho4 =>
                                          exact Or.inr (Or.inr (Or.inr (Or.inr ho4.1)))
                                      | inr hc4 =>
                                          have hbad : (streak + 4) + 1 ≤ 4 := hc4.2.1
                                          have h4le : 4 + 1 ≤ (streak + 4) + 1 :=
                                            nat_succ_le_succ_pure (nat_le_add_left_pure streak 4)
                                          have himp : 4 + 1 ≤ 4 := nat_le_trans_pure h4le hbad
                                          exact False.elim (nat_not_succ_le_self_pure 4 himp)

/-- Five-slot wave orthogonal count theorem: any `SOP-28` wave of `>= 5` slots contains
    at least `1` accepted orthogonal tangential strike. -/
theorem sop28_five_slot_wave_positive_orthogonal_count (cluster : ActiveCluster)
    (streak : Nat) (e0 e1 e2 e3 e4 : Bool × DispatchSlot)
    (rest : List (Bool × DispatchSlot))
    (hsched : ValidSop28Schedule cluster streak (e0 :: e1 :: e2 :: e3 :: e4 :: rest)) :
    1 ≤ countOrthogonal cluster (e0 :: e1 :: e2 :: e3 :: e4 :: rest) := by
  have hesc := sop28_five_consecutive_slots_must_escape cluster streak e0 e1 e2 e3 e4 rest hsched
  have h1_of_step : ∀ (a : Bool × DispatchSlot) (xs : List (Bool × DispatchSlot)),
      1 ≤ countOrthogonal cluster xs → 1 ≤ countOrthogonal cluster (a :: xs) := by
    intro a xs hxs
    unfold countOrthogonal
    cases a.2.isAcceptedOrthogonal cluster with
    | true => exact Nat.le.step hxs
    | false => exact hxs
  have h1_here : ∀ (a : Bool × DispatchSlot) (xs : List (Bool × DispatchSlot)),
      a.2.isAcceptedOrthogonal cluster = true → 1 ≤ countOrthogonal cluster (a :: xs) := by
    intro a xs ha
    unfold countOrthogonal
    rw [ha]
    exact nat_succ_le_succ_pure (nat_zero_le_pure (countOrthogonal cluster xs))
  cases hesc with
  | inl h0 => exact h1_here e0 _ h0
  | inr h1234 =>
      cases h1234 with
      | inl h1 => exact h1_of_step e0 _ (h1_here e1 _ h1)
      | inr h234 =>
          cases h234 with
          | inl h2 => exact h1_of_step e0 _ (h1_of_step e1 _ (h1_here e2 _ h2))
          | inr h34 =>
              cases h34 with
              | inl h3 =>
                  exact h1_of_step e0 _ (h1_of_step e1 _ (h1_of_step e2 _ (h1_here e3 _ h3)))
              | inr h4 =>
                  exact h1_of_step e0 _
                    (h1_of_step e1 _ (h1_of_step e2 _ (h1_of_step e3 _ (h1_here e4 _ h4))))

/-- Strictly positive orthogonal entropy theorem: any active wave mixing `>= 1` core
    dispatch and `>= 1` accepted orthogonal strike has strictly positive exact
    Rényi-2 / Gini-Simpson orthogonal entropy `1 - (c^2 + o^2)/N^2 = 2co/N^2 > 0`
    (equivalently `c^2 + o^2 < N^2`). -/
theorem sop28_mixed_wave_strictly_positive_orthogonal_entropy (cluster : ActiveCluster)
    (wave : List (Bool × DispatchSlot))
    (hc : 1 ≤ countCore cluster wave)
    (ho : 1 ≤ countOrthogonal cluster wave) :
    countCore cluster wave * countCore cluster wave +
    countOrthogonal cluster wave * countOrthogonal cluster wave + 1 ≤
    wave.length * wave.length := by
  have hsum : countCore cluster wave + countOrthogonal cluster wave = wave.length :=
    countCore_add_countOrthogonal cluster wave
  rw [← hsum, nat_sq_add_pure (countCore cluster wave) (countOrthogonal cluster wave)]
  have hco : 1 ≤ countCore cluster wave * countOrthogonal cluster wave := nat_mul_pos_pure hc ho
  have h2co : 1 ≤ 2 * (countCore cluster wave * countOrthogonal cluster wave) :=
    nat_mul_pos_pure (Nat.le.step Nat.le.refl) hco
  exact nat_add_le_add_left_pure _ h2co

/-! ## Part 5: Constructive Non-Vacuity Witness (Worked Two-Strike Tangential Wave) -/

/-- Canonical 5-pillar domain IDs:
    `0` = ML/Quant/Kernels, `1` = Pure Math/Geometry/Lean,
    `2` = Physics/Materials/Metrology, `3` = Biology/Connectomics/History,
    `4` = Commercial/Systems/Tooling. -/
def canonicalCluster : ActiveCluster := { top1 := 0, top2 := 1 }

/-- Worked orthogonal strike 1: Split-Gauge Riesz Duality -> 1D Quantum Spin-Chain Gaps. -/
def spinChainStrike : TangentialStrike :=
  { bareOperator := { id := 31, labelStripped := true, hasExactInvariant := true }
    sourceDomain := 1
    targetDomain := 2
    killGate := { id := 31, falsifiable := true, hasExactQOrMatchedNull := true, hasPreregHash := true } }

/-- Worked orthogonal strike 2: Modulo-ADC Phase Unwrapping & Hinged `SO(3)` Optical Alignment. -/
def opticalPhaseStrike : TangentialStrike :=
  { bareOperator := { id := 32, labelStripped := true, hasExactInvariant := true }
    sourceDomain := 1
    targetDomain := 2
    killGate := { id := 32, falsifiable := true, hasExactQOrMatchedNull := true, hasPreregHash := true } }

/-- Rejected Law-5 vocabulary-only smuggling strike (no Stage-A stripping, no falsifiable gate). -/
def smugglingStrike : TangentialStrike :=
  { bareOperator := { id := 999, labelStripped := false, hasExactInvariant := false }
    sourceDomain := 0
    targetDomain := 3
    killGate := { id := 999, falsifiable := false, hasExactQOrMatchedNull := false, hasPreregHash := false } }

/-- Concentrated tunnel-vision portfolio `[8, 2, 0, 0, 0]` (`top2 = 10/10`, `H = 68/100`, `H* = 60/100`). -/
def tunnelVisionPortfolio : List Nat := [8, 2, 0, 0, 0]

/-- Balanced 5-pillar portfolio `[2, 2, 2, 2, 2]` (`top2 = 2/5`, `H = 1/5`, `H* = 0`). -/
def balancedFivePillarPortfolio : List Nat := [2, 2, 2, 2, 2]

/-- Canonical 5-slot frontier wave combining 3 core dispatches with `spinChainStrike` and `opticalPhaseStrike` orthogonal strikes. -/
def canonicalTangentialWave : List (Bool × DispatchSlot) :=
  [ (false, DispatchSlot.ClusterCore 0)
  , (false, DispatchSlot.ClusterCore 1)
  , (true,  DispatchSlot.OrthogonalStrike spinChainStrike)
  , (false, DispatchSlot.ClusterCore 0)
  , (false, DispatchSlot.OrthogonalStrike opticalPhaseStrike) ]

/-- Constructive non-vacuity witness uniting all three `SOP-28` / `K-12` pillars:
    1. Tunnel-vision `[8, 2, 0, 0, 0]` triggers `needsTangentialAperture = true`, while
       balanced `[2, 2, 2, 2, 2]` stays silent (`false`).
    2. `spinChainStrike` and `opticalPhaseStrike` pass the 3-step gate (`true`), while `smugglingStrike` is rejected (`false`).
    3. `canonicalTangentialWave` satisfies `ValidSop28Schedule`, resets streak to `0 <= 4`,
       contains `2` accepted orthogonal strikes (`>= 1`), and achieves strictly positive
       orthogonal entropy (`3^2 + 2^2 = 13 < 25 = 5^2`). -/
theorem sop28_tangential_wave_witness :
    needsTangentialAperture tunnelVisionPortfolio = true ∧
    needsTangentialAperture balancedFivePillarPortfolio = false ∧
    acceptTangentialStrike canonicalCluster spinChainStrike = true ∧
    acceptTangentialStrike canonicalCluster opticalPhaseStrike = true ∧
    acceptTangentialStrike canonicalCluster smugglingStrike = false ∧
    ValidSop28Schedule canonicalCluster 0 canonicalTangentialWave ∧
    finalStreak canonicalCluster 0 canonicalTangentialWave = 0 ∧
    countOrthogonal canonicalCluster canonicalTangentialWave = 2 ∧
    countCore canonicalCluster canonicalTangentialWave * countCore canonicalCluster canonicalTangentialWave +
    countOrthogonal canonicalCluster canonicalTangentialWave *
      countOrthogonal canonicalCluster canonicalTangentialWave + 1 ≤
    canonicalTangentialWave.length * canonicalTangentialWave.length := by
  have hs0 : ValidSop28Step canonicalCluster false 0 (DispatchSlot.ClusterCore 0) 1 :=
    Or.inr ⟨rfl, Nat.le.step (Nat.le.step (Nat.le.step Nat.le.refl)), rfl, rfl⟩
  have hs1 : ValidSop28Step canonicalCluster false 1 (DispatchSlot.ClusterCore 1) 2 :=
    Or.inr ⟨rfl, Nat.le.step (Nat.le.step Nat.le.refl), rfl, rfl⟩
  have hs2 : ValidSop28Step canonicalCluster true 2 (DispatchSlot.OrthogonalStrike spinChainStrike) 0 :=
    Or.inl ⟨rfl, rfl⟩
  have hs3 : ValidSop28Step canonicalCluster false 0 (DispatchSlot.ClusterCore 0) 1 :=
    Or.inr ⟨rfl, Nat.le.step (Nat.le.step (Nat.le.step Nat.le.refl)), rfl, rfl⟩
  have hs4 : ValidSop28Step canonicalCluster false 1 (DispatchSlot.OrthogonalStrike opticalPhaseStrike) 0 :=
    Or.inl ⟨rfl, rfl⟩
  have hsched : ValidSop28Schedule canonicalCluster 0 canonicalTangentialWave :=
    ValidSop28Schedule.cons hs0
      (ValidSop28Schedule.cons hs1
        (ValidSop28Schedule.cons hs2
          (ValidSop28Schedule.cons hs3
            (ValidSop28Schedule.cons hs4
              (ValidSop28Schedule.nil 0 (nat_zero_le_pure 4))))))
  have hent :
      countCore canonicalCluster canonicalTangentialWave *
        countCore canonicalCluster canonicalTangentialWave +
      countOrthogonal canonicalCluster canonicalTangentialWave *
        countOrthogonal canonicalCluster canonicalTangentialWave + 1 ≤
      canonicalTangentialWave.length * canonicalTangentialWave.length :=
    sop28_mixed_wave_strictly_positive_orthogonal_entropy canonicalCluster canonicalTangentialWave
      (Nat.le.step (Nat.le.step Nat.le.refl)) (Nat.le.step Nat.le.refl)
  exact ⟨rfl, rfl, rfl, rfl, rfl, hsched, rfl, rfl, hent⟩

end TangentialApertureGate
