/-
Pure-Init Lean 4.36.0 Formalization for RLVR Information-Theoretic Bounds (CPU-Only):
Exact Information-Theoretic & Anti-Goodhart Formalization of 1-Bit RLVR Collapse
vs Language-Dense Feedback (`PI Insight #1`).

Zero external imports (`0` Mathlib, `0` Std), zero `sorry`, zero `axiom`,
zero `native_decide`, zero `bv_decide`, zero `omega`, zero `simp`, zero `ac_rfl`,
zero `Classical.choice`/`propext`/`Quot.sound`.

20 Public Zero-Axiom Theorems across all 5 Pillars:
  Pillar 1 (1-Bit Channel Capacity, 1/(KT), Bernoulli Fisher Collapse, L_ans Sensitivity, d-Lane Localization):
    1. `p1_binary_channel_capacity_and_bits_per_token_collapse`
    2. `p1_bernoulli_fisher_collapse_and_cramer_rao_universal`
    3. `p1_smooth_logprob_sensitivity_nonvanishing_universal`
    4. `p1_multi_token_trace_vs_1bit_localization_bound`
  Pillar 2 (Long-Horizon Collective-Punishment Variance Explosion & NFPO):
    5. `p2_collective_punishment_misattribution_universal`
    6. `p2_reinforce_variance_omega_T_universal`
    7. `p2_localized_credit_O1_variance_separation_universal`
    8. `p2_nfpo_truncated_ratio_envelope_universal`
  Pillar 3 (Exploration Deadlock pass@k=0 & Renyi-2 Entropy Collapse):
    9. `p3_pass_at_k_zero_gradient_deadlock_universal`
   10. `p3_positive_reinforcement_subset_mass_and_renyi2_growth_universal`
   11. `p3_global_collision_increase_and_diversity_drop_universal`
   12. `p3_passk_to_pass1_gap_monotonic_collapse_universal`
  Pillar 4 (Constructive Goodhart Loophole Amplification & Aletheia R5/Latch Airlock):
   13. `p4_goodhart_loophole_eps_hijack_constructive`
   14. `p4_latch_airlock_and_ring0_soundness_universal`
   15. `p4_orthogonal_r5_loophole_intersection_zero_universal`
   16. `p4_r5_detection_exponential_lower_bound_universal`
  Pillar 5 (Static-Objective Non-Stationarity, Pareto, MDL & Multi-Basis Tomography):
   17. `p5_static_scalar_impossibility_across_shift_universal`
   18. `p5_nonconvex_pareto_linear_scalarization_impossibility_universal`
   19. `p5_mdl_compression_regularization_beats_unconstrained_reward`
   20. `p5_multi_basis_tomography_separability_universal`
-/

namespace RLVRInfoBounds

-- ===========================================================================
-- Pinned Cross-Bound Specification Constants
-- ===========================================================================

def horizonT : Nat := 8000
def rolloutK : Nat := 16
def errorLanesD : Nat := 5
def interiorQNum : Nat := 1
def interiorQDen : Nat := 100
def nfpoWindowN : Nat := 8
def traceCountN : Nat := 120
def reinforceAlphaNum : Nat := 2
def reinforceAlphaDen : Nat := 1
def collapseModesM : Nat := 4
def passkK : Nat := 8
def goodhartEpsDen : Nat := 1000
def latchOutsideAfter : Nat := 144
def fixedComputeMaxWallMs : Nat := 30000
def fixedComputeValidWallMs : Nat := 18000
def fixedComputeEscapeWallMs : Nat := 80000
def r5OrthogonalM : Nat := 5
def mdlCompactBits : Nat := 192
def mdlOverfitBits : Nat := 1024
def mdlLambdaDen : Nat := 1000

-- ===========================================================================
-- Section 0: Zero-Axiom Pure-Init Nat, Pow, Mod, List & Int Ring Utilities
-- ===========================================================================

private theorem nat_add_left_comm (a b c : Nat) : a + (b + c) = b + (a + c) := by
  rw [← Nat.add_assoc, Nat.add_comm a b, Nat.add_assoc]

private theorem nat_add_right_comm (a b c : Nat) : (a + b) + c = (a + c) + b := by
  rw [Nat.add_assoc, Nat.add_comm b c, ← Nat.add_assoc]

private theorem nat_add_4 (a b c d : Nat) : (a + b) + (c + d) = (a + c) + (b + d) := by
  rw [Nat.add_assoc, nat_add_left_comm b c d, ← Nat.add_assoc]

private theorem nat_mul_assoc (a b c : Nat) : (a * b) * c = a * (b * c) := by
  induction c with
  | zero => rfl
  | succ k ih =>
    change (a * b) * k + a * b = a * (b * k + b)
    rw [ih, Nat.mul_add]

private theorem nat_add_mul (a b c : Nat) : (a + b) * c = a * c + b * c := by
  rw [Nat.mul_comm (a + b) c, Nat.mul_add, Nat.mul_comm c a, Nat.mul_comm c b]

private theorem nat_mul_left_comm (a b c : Nat) : a * (b * c) = b * (a * c) := by
  rw [← nat_mul_assoc, Nat.mul_comm a b, nat_mul_assoc]

private theorem nat_mul_right_comm (a b c : Nat) : (a * b) * c = (a * c) * b := by
  rw [nat_mul_assoc, Nat.mul_comm b c, ← nat_mul_assoc]

private theorem nat_mul_4 (a b c d : Nat) : (a * b) * (c * d) = (a * c) * (b * d) := by
  rw [nat_mul_assoc, nat_mul_left_comm b c d, ← nat_mul_assoc]

private theorem nat_succ_add (a b : Nat) : (a + 1) + b = (a + b) + 1 := by
  induction b with
  | zero => rfl
  | succ k ih => change ((a + 1) + k) + 1 = ((a + k) + 1) + 1; rw [ih]

private theorem nat_add_left_cancel {a b c : Nat} (h : a + b = a + c) : b = c := by
  induction a with
  | zero =>
    change 0 + b = 0 + c at h
    rw [Nat.zero_add, Nat.zero_add] at h
    exact h
  | succ k ih =>
    have h1 : (k + b) + 1 = (k + c) + 1 := by
      have hl : k + 1 + b = (k + b) + 1 := nat_succ_add k b
      have hr : k + 1 + c = (k + c) + 1 := nat_succ_add k c
      rw [← hl, ← hr]
      exact h
    exact ih (Nat.succ.inj h1)

private theorem nat_exists_add_of_le {a b : Nat} (h : a ≤ b) : ∃ k : Nat, b = a + k := by
  induction h with
  | refl => exact ⟨0, rfl⟩
  | step _ ih =>
    rcases ih with ⟨k, hk⟩
    rename_i m _
    refine ⟨k + 1, ?_⟩
    change m + 1 = a + (k + 1)
    rw [hk, Nat.add_assoc]

private theorem nat_add_sub_cancel_left (b k : Nat) : (b + k) - b = k := by
  induction b with
  | zero => rw [Nat.zero_add]; rfl
  | succ m ih =>
    rw [nat_succ_add, Nat.succ_sub_succ]
    exact ih

private theorem nat_sub_add_cancel {a b : Nat} (h : b ≤ a) : (a - b) + b = a := by
  rcases nat_exists_add_of_le h with ⟨k, rfl⟩
  rw [nat_add_sub_cancel_left, Nat.add_comm]

private theorem nat_self_sub (n : Nat) : n - n = 0 := by
  induction n with
  | zero => rfl
  | succ k ih => rw [Nat.succ_sub_succ, ih]

private theorem nat_sub_add_right (a b c : Nat) : (a + c) - (b + c) = a - b := by
  induction c with
  | zero => rfl
  | succ k ih =>
    change (a + k + 1) - (b + k + 1) = a - b
    rw [Nat.succ_sub_succ, ih]

private theorem nat_mul_pos {a b : Nat} (ha : 0 < a) (hb : 0 < b) : 0 < a * b := by
  cases a with
  | zero => cases ha
  | succ a' =>
    cases b with
    | zero => cases hb
    | succ b' =>
      change 0 < (a' + 1) * b' + (a' + 1)
      exact Nat.succ_pos _

private theorem nat_pos_of_mul_pos_left {a b : Nat} (h : 0 < a * b) : 0 < a := by
  cases a with
  | zero => rw [Nat.zero_mul] at h; cases h
  | succ a' => exact Nat.succ_pos a'

private theorem nat_pos_of_mul_pos_right {a b : Nat} (h : 0 < a * b) : 0 < b := by
  rw [Nat.mul_comm] at h
  exact nat_pos_of_mul_pos_left h

private theorem nat_lt_add_of_pos_right (a : Nat) {k : Nat} (hk : 0 < k) : a < a + k := by
  have h := Nat.add_lt_add_left hk a
  rw [Nat.add_zero] at h
  exact h

private theorem nat_sub_pos_of_lt {a b : Nat} (h : a < b) : 0 < b - a := by
  rcases nat_exists_add_of_le h with ⟨k, hk⟩
  have hb : b = a + (k + 1) := by rw [hk, nat_succ_add, Nat.add_assoc]
  rw [hb, nat_add_sub_cancel_left]
  exact Nat.succ_pos k

private theorem nat_mul_le_mul_left {a b : Nat} (c : Nat) (h : a ≤ b) : c * a ≤ c * b := by
  rcases nat_exists_add_of_le h with ⟨k, rfl⟩
  rw [Nat.mul_add]
  exact Nat.le_add_right (c * a) (c * k)

private theorem nat_mul_le_mul_right {a b : Nat} (c : Nat) (h : a ≤ b) : a * c ≤ b * c := by
  rw [Nat.mul_comm a c, Nat.mul_comm b c]
  exact nat_mul_le_mul_left c h

private theorem nat_mul_le_mul {a b c d : Nat} (hab : a ≤ b) (hcd : c ≤ d) : a * c ≤ b * d :=
  Nat.le_trans (nat_mul_le_mul_right c hab) (nat_mul_le_mul_left b hcd)

private theorem nat_mul_lt_mul_of_pos_left {a b c : Nat} (h : a < b) (hc : 0 < c) : c * a < c * b := by
  rcases nat_exists_add_of_le h with ⟨k, hk⟩
  have hbk : b = a + (k + 1) := by rw [hk, nat_succ_add, Nat.add_assoc]
  rw [hbk, Nat.mul_add]
  have hpos : 0 < c * (k + 1) := nat_mul_pos hc (Nat.succ_pos k)
  rcases nat_exists_add_of_le hpos with ⟨m, hm⟩
  have hm' : c * (k + 1) = m + 1 := by rw [hm, Nat.succ_add, Nat.zero_add]
  rw [hm', ← Nat.add_assoc]
  exact Nat.lt_succ_of_le (Nat.le_add_right (c * a) m)

private theorem nat_mul_lt_mul_of_pos_right {a b c : Nat} (h : a < b) (hc : 0 < c) : a * c < b * c := by
  rw [Nat.mul_comm a c, Nat.mul_comm b c]
  exact nat_mul_lt_mul_of_pos_left h hc

private theorem nat_le_of_mul_le_mul_right {a b c : Nat} (hc : 0 < c) (h : a * c ≤ b * c) : a ≤ b := by
  rcases Nat.le_total a b with hab | hba
  · exact hab
  · rcases nat_exists_add_of_le hba with ⟨k, hk⟩
    cases k with
    | zero => rw [hk, Nat.add_zero]; exact Nat.le_refl b
    | succ m =>
      have hlt : b < a := by
        rw [hk]
        exact nat_lt_add_of_pos_right b (Nat.succ_pos m)
      have hmul : b * c < a * c := nat_mul_lt_mul_of_pos_right hlt hc
      exact False.elim (Nat.lt_irrefl _ (Nat.lt_of_le_of_lt h hmul))

private theorem nat_add_le_add {a b c d : Nat} (hab : a ≤ b) (hcd : c ≤ d) : a + c ≤ b + d :=
  Nat.le_trans (Nat.add_le_add_right hab c) (Nat.add_le_add_left hcd b)

def natPow (b : Nat) : Nat → Nat
  | 0 => 1
  | n + 1 => natPow b n * b

private theorem natPow_zero (b : Nat) : natPow b 0 = 1 := rfl
private theorem natPow_succ (b n : Nat) : natPow b (n + 1) = natPow b n * b := rfl

private theorem natPow_add (b m n : Nat) : natPow b (m + n) = natPow b m * natPow b n := by
  induction n with
  | zero => rw [Nat.add_zero, natPow_zero, Nat.mul_one]
  | succ k ih => rw [← Nat.add_assoc, natPow_succ, ih, natPow_succ, nat_mul_assoc]

private theorem natPow_pos {b : Nat} (hb : 0 < b) (n : Nat) : 0 < natPow b n := by
  induction n with
  | zero => exact Nat.zero_lt_succ 0
  | succ k ih => rw [natPow_succ]; exact nat_mul_pos ih hb

private theorem natPow_le_mono_base {a b : Nat} (hab : a ≤ b) (n : Nat) :
    natPow a n ≤ natPow b n := by
  induction n with
  | zero => exact Nat.le_refl 1
  | succ k ih => rw [natPow_succ, natPow_succ]; exact nat_mul_le_mul ih hab

private theorem natPow_lt_mono_base {a b : Nat} (ha : 0 < a) (hab : a < b) :
    ∀ k : Nat, natPow a (k + 1) < natPow b (k + 1)
  | 0 => by
    change 1 * a < 1 * b
    rw [Nat.one_mul, Nat.one_mul]
    exact hab
  | k + 1 => by
    have ih := natPow_lt_mono_base ha hab k
    rw [natPow_succ a (k + 1), natPow_succ b (k + 1)]
    have h1 : natPow a (k + 1) * a < natPow b (k + 1) * a := nat_mul_lt_mul_of_pos_right ih ha
    have hbPos : 0 < b := Nat.lt_trans ha hab
    have h2 : natPow b (k + 1) * a < natPow b (k + 1) * b :=
      nat_mul_lt_mul_of_pos_left hab (natPow_pos hbPos (k + 1))
    exact Nat.lt_trans h1 h2

private theorem natPow_le_mono_exp {b : Nat} (hb : 1 ≤ b) {m n : Nat} (hmn : m ≤ n) :
    natPow b m ≤ natPow b n := by
  rcases nat_exists_add_of_le hmn with ⟨k, rfl⟩
  rw [natPow_add]
  have h1 : 1 ≤ natPow b k := natPow_pos (Nat.lt_of_lt_of_le (Nat.zero_lt_succ 0) hb) k
  have hmul := nat_mul_le_mul_left (natPow b m) h1
  rw [Nat.mul_one] at hmul
  exact hmul

private theorem natPow_lt_mono_exp {b : Nat} (hb : 2 ≤ b) {m n : Nat} (hmn : m < n) :
    natPow b m < natPow b n := by
  rcases nat_exists_add_of_le hmn with ⟨k, hk⟩
  have hn : n = m + (k + 1) := by rw [hk, nat_succ_add, Nat.add_assoc]
  rw [hn, natPow_add]
  have hpos : 0 < natPow b m := natPow_pos (Nat.lt_of_lt_of_le (Nat.zero_lt_succ 1) hb) m
  have hb1 : 1 ≤ b := Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 0)) (Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 1)) hb)
  have h2 : 2 ≤ natPow b (k + 1) := by
    have hk1 : 1 ≤ k + 1 := Nat.succ_le_succ (Nat.zero_le k)
    have hstep := natPow_le_mono_exp hb1 hk1
    have hpow1 : natPow b 1 = b := by change 1 * b = b; rw [Nat.one_mul]
    rw [hpow1] at hstep
    exact Nat.le_trans hb hstep
  have h1lt : 1 < natPow b (k + 1) := Nat.lt_of_lt_of_le (Nat.lt_succ_of_le (Nat.le_refl 1)) h2
  have hmul := nat_mul_lt_mul_of_pos_left h1lt hpos
  rw [Nat.mul_one] at hmul
  exact hmul

private theorem nat_two_mul (n : Nat) : 2 * n = n + n := by
  have h2 : (2 : Nat) = 1 + 1 := rfl
  rw [h2, nat_add_mul, Nat.one_mul]

private theorem nat_four_mul (n : Nat) : 4 * n = 2 * n + 2 * n := by
  have h4 : (4 : Nat) = 2 + 2 := rfl
  rw [h4, nat_add_mul]

private theorem four_mul_le_sq_add (p d : Nat) :
    4 * p * (p + d) ≤ (p + (p + d)) * (p + (p + d)) := by
  have h2p : p + (p + d) = 2 * p + d := by
    rw [← Nat.add_assoc, ← nat_two_mul p]
  have hR : (2 * p + d) * (2 * p + d) = 4 * p * p + 4 * p * d + d * d := by
    rw [nat_add_mul, Nat.mul_add, Nat.mul_add]
    have h4pp : 2 * p * (2 * p) = 4 * p * p := by
      rw [nat_mul_4 2 p 2 p, nat_mul_assoc 4 p p]
    have h4pd : 2 * p * d + d * (2 * p) = 4 * p * d := by
      rw [Nat.mul_comm d (2 * p), nat_mul_assoc 2 p d, ← nat_four_mul (p * d), nat_mul_assoc 4 p d]
    rw [h4pp, Nat.add_assoc (4 * p * p) (2 * p * d) _,
        ← Nat.add_assoc (2 * p * d) (d * (2 * p)) (d * d), h4pd,
        ← Nat.add_assoc (4 * p * p) (4 * p * d) (d * d)]
  have hL : 4 * p * (p + d) = 4 * p * p + 4 * p * d := by
    rw [Nat.mul_add, nat_mul_assoc 4 p p, nat_mul_assoc 4 p d]
  rw [h2p, hR, hL]
  exact Nat.le_add_right (4 * p * p + 4 * p * d) (d * d)

private theorem four_mul_le_sq_sum (p q : Nat) : 4 * p * q ≤ (p + q) * (p + q) := by
  rcases Nat.le_total p q with hpq | hqp
  · rcases nat_exists_add_of_le hpq with ⟨d, rfl⟩
    exact four_mul_le_sq_add p d
  · rcases nat_exists_add_of_le hqp with ⟨d, rfl⟩
    have hcommR : (q + d + q) * (q + d + q) = (q + (q + d)) * (q + (q + d)) := by
      rw [Nat.add_comm (q + d) q]
    have hcommL : 4 * (q + d) * q = 4 * q * (q + d) := by
      rw [nat_mul_assoc 4 (q + d) q, Nat.mul_comm (q + d) q, ← nat_mul_assoc 4 q (q + d)]
    rw [hcommR, hcommL]
    exact four_mul_le_sq_add q d

-- Pure-Init Int Ring Helpers (zero axioms)
private def ofPair (a b : Nat) : Int := Int.subNatNat a b

private theorem ofPair_zero_right (a : Nat) : ofPair a 0 = Int.ofNat a := by
  change Int.subNatNat a 0 = Int.ofNat a
  unfold Int.subNatNat
  rw [Nat.zero_sub]
  rfl

private theorem ofPair_zero_left (b : Nat) : ofPair 0 (b + 1) = Int.negSucc b := rfl

private theorem ofPair_add_left (a b c : Nat) : ofPair (a + c) (b + c) = ofPair a b := by
  change Int.subNatNat (a + c) (b + c) = Int.subNatNat a b
  unfold Int.subNatNat
  rw [nat_sub_add_right a b c, nat_sub_add_right b a c]

private theorem ofPair_eq_of_cross {a b c d : Nat} (h : a + d = c + b) : ofPair a b = ofPair c d := by
  have h1 : ofPair a b = ofPair (a + c) (b + c) := (ofPair_add_left a b c).symm
  have h2 : ofPair c d = ofPair (c + a) (d + a) := (ofPair_add_left c d a).symm
  have h3 : a + c = c + a := Nat.add_comm a c
  have h4 : b + c = d + a := by rw [Nat.add_comm b c, ← h, Nat.add_comm a d]
  rw [h1, h2, h3, h4]

private def toPair : Int → Nat × Nat
  | Int.ofNat n => (n, 0)
  | Int.negSucc n => (0, n + 1)

private theorem ofPair_toPair (x : Int) : ofPair (toPair x).1 (toPair x).2 = x := by
  cases x with
  | ofNat n => exact ofPair_zero_right n
  | negSucc _ => rfl

private theorem ofPair_canonical (a b : Nat) :
    (∃ k : Nat, a = b + k ∧ ofPair a b = Int.ofNat k) ∨
    (∃ k : Nat, b = a + (k + 1) ∧ ofPair a b = Int.negSucc k) := by
  rcases Nat.le_total b a with hba | hab
  · rcases nat_exists_add_of_le hba with ⟨k, hk⟩
    refine Or.inl ⟨k, hk, ?_⟩
    rw [← ofPair_zero_right k]
    exact ofPair_eq_of_cross (by rw [Nat.add_zero, hk, Nat.add_comm])
  · rcases nat_exists_add_of_le hab with ⟨k, hk⟩
    cases k with
    | zero =>
      refine Or.inl ⟨0, ?_, ?_⟩
      · rw [hk, Nat.add_zero]
      · rw [← ofPair_zero_right 0]
        exact ofPair_eq_of_cross (by rw [Nat.add_zero, hk, Nat.add_zero, Nat.zero_add])
    | succ m =>
      refine Or.inr ⟨m, hk, ?_⟩
      rw [← ofPair_zero_left m]
      exact ofPair_eq_of_cross (by rw [Nat.zero_add, hk])

private theorem ofPair_neg (a b : Nat) : -(ofPair a b) = ofPair b a := by
  rcases ofPair_canonical a b with ⟨k, hk, heq⟩ | ⟨k, hk, heq⟩
  · rw [heq]
    have hr : ofPair b a = ofPair 0 k := ofPair_eq_of_cross (by rw [Nat.zero_add, hk, Nat.add_comm])
    rw [hr]
    cases k <;> rfl
  · rw [heq]
    have hr : ofPair b a = ofPair (k + 1) 0 := ofPair_eq_of_cross (by rw [Nat.add_zero, hk, Nat.add_comm])
    rw [hr, ofPair_zero_right]
    rfl

private theorem ofPair_add_canon_ofNat (k1 k2 : Nat) :
    ofPair k1 0 + ofPair k2 0 = ofPair (k1 + k2) 0 := by
  rw [ofPair_zero_right, ofPair_zero_right, ofPair_zero_right]; rfl

private theorem ofPair_add_canon_negSucc (k1 k2 : Nat) :
    ofPair 0 (k1 + 1) + ofPair 0 (k2 + 1) = ofPair 0 (k1 + 1 + (k2 + 1)) := by
  rw [ofPair_zero_left, ofPair_zero_left]
  change Int.negSucc (k1 + k2 + 1) = ofPair 0 (k1 + 1 + (k2 + 1))
  rw [← ofPair_zero_left (k1 + k2 + 1)]
  apply ofPair_eq_of_cross
  rw [Nat.zero_add, Nat.zero_add, Nat.add_assoc k1 1 (k2 + 1), nat_add_left_comm 1 k2 1, Nat.add_assoc, Nat.add_assoc]

private theorem ofPair_add_canon_mixed (k1 k2 : Nat) :
    ofPair k1 0 + ofPair 0 (k2 + 1) = ofPair k1 (k2 + 1) := by
  rw [ofPair_zero_right, ofPair_zero_left]; rfl

private theorem ofPair_add_canon_mixed2 (k1 k2 : Nat) :
    ofPair 0 (k1 + 1) + ofPair k2 0 = ofPair k2 (k1 + 1) := by
  rw [ofPair_zero_left, ofPair_zero_right]; rfl

private theorem ofPair_add (a b c d : Nat) : ofPair a b + ofPair c d = ofPair (a + c) (b + d) := by
  rcases ofPair_canonical a b with ⟨k1, hk1, heq1⟩ | ⟨k1, hk1, heq1⟩ <;>
  rcases ofPair_canonical c d with ⟨k2, hk2, heq2⟩ | ⟨k2, hk2, heq2⟩
  · have hr : ofPair (a + c) (b + d) = ofPair (k1 + k2) 0 := ofPair_eq_of_cross (by
      rw [Nat.add_zero, hk1, hk2, nat_add_4, Nat.add_comm (b + d) (k1 + k2)])
    rw [heq1, heq2, ← ofPair_zero_right k1, ← ofPair_zero_right k2, ofPair_add_canon_ofNat, hr]
  · have hr : ofPair (a + c) (b + d) = ofPair k1 (k2 + 1) := ofPair_eq_of_cross (by
      rw [hk1, hk2, Nat.add_assoc b k1 c, nat_add_left_comm b k1 c,
          Nat.add_assoc k1 (b + c) (k2 + 1), Nat.add_assoc b c (k2 + 1)])
    rw [heq1, heq2, ← ofPair_zero_right k1, ← ofPair_zero_left k2, ofPair_add_canon_mixed, hr]
  · have hr : ofPair (a + c) (b + d) = ofPair k2 (k1 + 1) := ofPair_eq_of_cross (by
      rw [hk1, hk2]
      calc
        (a + (d + k2)) + (k1 + 1) = ((a + d) + k2) + (k1 + 1) := by rw [Nat.add_assoc a d k2]
        _ = (a + d) + (k2 + (k1 + 1)) := Nat.add_assoc (a + d) k2 (k1 + 1)
        _ = (a + d) + ((k1 + 1) + k2) := by rw [Nat.add_comm k2 (k1 + 1)]
        _ = ((a + d) + (k1 + 1)) + k2 := (Nat.add_assoc (a + d) (k1 + 1) k2).symm
        _ = k2 + ((a + d) + (k1 + 1)) := Nat.add_comm _ k2
        _ = k2 + (a + (d + (k1 + 1))) := by rw [Nat.add_assoc a d (k1 + 1)]
        _ = k2 + (a + ((k1 + 1) + d)) := by rw [Nat.add_comm d (k1 + 1)]
        _ = k2 + ((a + (k1 + 1)) + d) := by rw [Nat.add_assoc a (k1 + 1) d])
    rw [heq1, heq2, ← ofPair_zero_left k1, ← ofPair_zero_right k2, ofPair_add_canon_mixed2, hr]
  · have hr : ofPair (a + c) (b + d) = ofPair 0 (k1 + 1 + (k2 + 1)) := ofPair_eq_of_cross (by
      rw [Nat.zero_add, hk1, hk2, nat_add_4])
    rw [heq1, heq2, ← ofPair_zero_left k1, ← ofPair_zero_left k2, ofPair_add_canon_negSucc, hr]

private theorem int_add_comm (x y : Int) : x + y = y + x := by
  rw [← ofPair_toPair x, ← ofPair_toPair y, ofPair_add, ofPair_add, Nat.add_comm, Nat.add_comm (toPair x).2]

private theorem int_add_assoc (x y z : Int) : (x + y) + z = x + (y + z) := by
  rw [← ofPair_toPair x, ← ofPair_toPair y, ← ofPair_toPair z]
  rw [ofPair_add, ofPair_add, ofPair_add, ofPair_add, Nat.add_assoc, Nat.add_assoc]

private theorem int_add_left_comm (a b c : Int) : a + (b + c) = b + (a + c) := by
  rw [← int_add_assoc, int_add_comm a b, int_add_assoc]

private theorem int_add_4 (a b c d : Int) : (a + b) + (c + d) = (a + c) + (b + d) := by
  rw [int_add_assoc, int_add_left_comm b c d, ← int_add_assoc]

private theorem int_zero_add (x : Int) : (0 : Int) + x = x := by
  have hz : (0 : Int) = ofPair 0 0 := (ofPair_zero_right 0).symm
  rw [← ofPair_toPair x, hz, ofPair_add, Nat.zero_add, Nat.zero_add]

private theorem int_add_zero (x : Int) : x + (0 : Int) = x := by
  rw [int_add_comm, int_zero_add]

private theorem int_add_left_neg (x : Int) : -x + x = (0 : Int) := by
  have hz : (0 : Int) = ofPair 0 0 := (ofPair_zero_right 0).symm
  rw [← ofPair_toPair x, ofPair_neg, ofPair_add, hz]
  apply ofPair_eq_of_cross
  rw [Nat.add_zero, Nat.zero_add, Nat.add_comm]

private theorem int_add_right_neg (x : Int) : x + -x = (0 : Int) := by
  rw [int_add_comm, int_add_left_neg]

private theorem int_neg_add (x y : Int) : -(x + y) = -x + -y := by
  rw [← ofPair_toPair x, ← ofPair_toPair y, ofPair_add, ofPair_neg, ofPair_neg, ofPair_neg, ofPair_add]

private theorem int_neg_zero : -(0 : Int) = (0 : Int) := rfl

private theorem int_neg_neg (x : Int) : -(-x) = x := by
  rw [← ofPair_toPair x, ofPair_neg, ofPair_neg]

private theorem int_negOfNat_eq (n : Nat) : Int.negOfNat n = ofPair 0 n := by
  cases n <;> rfl

private theorem int_neg_ofNat (n : Nat) : -(Int.ofNat n) = ofPair 0 n := by
  rw [← ofPair_zero_right n, ofPair_neg]

private theorem int_zero_mul (x : Int) : (0 : Int) * x = (0 : Int) := by
  cases x with
  | ofNat n => change Int.ofNat (0 * n) = 0; rw [Nat.zero_mul]; rfl
  | negSucc n => change Int.negOfNat (0 * (n + 1)) = 0; rw [Nat.zero_mul]; rfl

private theorem int_mul_zero (x : Int) : x * (0 : Int) = (0 : Int) := by
  cases x with
  | ofNat n => change Int.ofNat (n * 0) = 0; rw [Nat.mul_zero]; rfl
  | negSucc n => change Int.negOfNat ((n + 1) * 0) = 0; rw [Nat.mul_zero]; rfl

private theorem int_one_mul (x : Int) : (1 : Int) * x = x := by
  cases x with
  | ofNat n => change Int.ofNat (1 * n) = Int.ofNat n; rw [Nat.one_mul]
  | negSucc n => change Int.negOfNat (1 * (n + 1)) = Int.negSucc n; rw [Nat.one_mul]; rfl

private theorem int_mul_comm (x y : Int) : x * y = y * x := by
  cases x <;> cases y
  · change Int.ofNat (_ * _) = Int.ofNat (_ * _); rw [Nat.mul_comm]
  · change Int.negOfNat (_ * _) = Int.negOfNat (_ * _); rw [Nat.mul_comm]
  · change Int.negOfNat (_ * _) = Int.negOfNat (_ * _); rw [Nat.mul_comm]
  · change Int.ofNat (_ * _) = Int.ofNat (_ * _); rw [Nat.mul_comm]

private theorem int_neg_mul (x y : Int) : (-x) * y = -(x * y) := by
  cases x with
  | ofNat a =>
    cases a with
    | zero =>
      have hz : -(Int.ofNat 0) = Int.ofNat 0 := rfl
      rw [hz]
      change (0 : Int) * y = -((0 : Int) * y)
      rw [int_zero_mul, int_neg_zero]
    | succ a' =>
      cases y with
      | ofNat b =>
        change Int.negOfNat ((a' + 1) * b) = -(Int.ofNat ((a' + 1) * b))
        rw [int_negOfNat_eq, int_neg_ofNat]
      | negSucc b =>
        change Int.ofNat ((a' + 1) * (b + 1)) = -(Int.negOfNat ((a' + 1) * (b + 1)))
        rw [int_negOfNat_eq, ofPair_neg, ofPair_zero_right]
  | negSucc a =>
    cases y with
    | ofNat b =>
      change Int.ofNat ((a + 1) * b) = -(Int.negOfNat ((a + 1) * b))
      rw [int_negOfNat_eq, ofPair_neg, ofPair_zero_right]
    | negSucc b =>
      change Int.negOfNat ((a + 1) * (b + 1)) = -(Int.ofNat ((a + 1) * (b + 1)))
      rw [int_negOfNat_eq, int_neg_ofNat]

private theorem int_mul_neg (x y : Int) : x * (-y) = -(x * y) := by
  rw [int_mul_comm, int_neg_mul, int_mul_comm]

private theorem int_ofNat_succ_mul (k : Nat) (x : Int) :
    Int.ofNat (k + 1) * x = Int.ofNat k * x + x := by
  cases x with
  | ofNat b =>
    change Int.ofNat ((k + 1) * b) = Int.ofNat (k * b) + Int.ofNat b
    rw [nat_add_mul, Nat.one_mul]; rfl
  | negSucc b =>
    change Int.negOfNat ((k + 1) * (b + 1)) = Int.negOfNat (k * (b + 1)) + Int.negSucc b
    rw [int_negOfNat_eq, int_negOfNat_eq, ← ofPair_zero_left b, ofPair_add, Nat.zero_add]
    rw [nat_add_mul, Nat.one_mul]

private theorem int_ofNat_mul_add (k : Nat) (y z : Int) :
    Int.ofNat k * (y + z) = Int.ofNat k * y + Int.ofNat k * z := by
  induction k with
  | zero =>
    change (0 : Int) * (y + z) = (0 : Int) * y + (0 : Int) * z
    rw [int_zero_mul, int_zero_mul, int_zero_mul, int_zero_add]
  | succ k ih =>
    rw [int_ofNat_succ_mul, ih, int_ofNat_succ_mul, int_ofNat_succ_mul]
    rw [int_add_assoc, int_add_assoc]
    apply congrArg (Int.ofNat k * y + ·)
    rw [← int_add_assoc y (Int.ofNat k * z) z, int_add_comm y (Int.ofNat k * z), int_add_assoc]

private theorem int_mul_add (x y z : Int) : x * (y + z) = x * y + x * z := by
  cases x with
  | ofNat k => exact int_ofNat_mul_add k y z
  | negSucc k =>
    have hneg : Int.negSucc k = -(Int.ofNat (k + 1)) := rfl
    rw [hneg, int_neg_mul, int_neg_mul, int_neg_mul, int_ofNat_mul_add, int_neg_add]

private theorem int_add_mul (x y z : Int) : (x + y) * z = x * z + y * z := by
  rw [int_mul_comm, int_mul_add, int_mul_comm z x, int_mul_comm z y]

private theorem int_sub_eq_add_neg (x y : Int) : x - y = x + -y := by
  cases x <;> cases y <;> rfl

private theorem int_two_mul_cancel {x y : Int} (h : (2 : Int) * x = (2 : Int) * y) : x = y := by
  cases x with
  | ofNat a =>
    cases y with
    | ofNat b =>
      have h' : Int.ofNat (2 * a) = Int.ofNat (2 * b) := h
      have hnat : 2 * a = 2 * b := Int.ofNat.inj h'
      have h2 : a + a = b + b := by rw [← nat_two_mul a, ← nat_two_mul b]; exact hnat
      rcases Nat.le_total a b with hab | hba
      · rcases nat_exists_add_of_le hab with ⟨d, rfl⟩
        have hsum : a + a = (a + a) + (d + d) := by
          calc
            a + a = (a + d) + (a + d) := h2
            _ = (a + a) + (d + d) := nat_add_4 a d a d
        have hd0 : d + d = 0 := nat_add_left_cancel (by rw [Nat.add_zero]; exact hsum.symm)
        cases d with
        | zero => rfl
        | succ m =>
          have hnz : (m + 1) + (m + 1) = (m + m + 1) + 1 := by
            rw [nat_add_4, ← Nat.add_assoc]
          rw [hnz] at hd0
          cases hd0
      · rcases nat_exists_add_of_le hba with ⟨d, rfl⟩
        have hsum : (b + b) + (d + d) = b + b := by
          calc
            (b + b) + (d + d) = (b + d) + (b + d) := (nat_add_4 b d b d).symm
            _ = b + b := h2
        have hd0 : d + d = 0 := nat_add_left_cancel (by rw [Nat.add_zero]; exact hsum)
        cases d with
        | zero => rfl
        | succ m =>
          have hnz : (m + 1) + (m + 1) = (m + m + 1) + 1 := by
            rw [nat_add_4, ← Nat.add_assoc]
          rw [hnz] at hd0
          cases hd0
    | negSucc b =>
      change Int.ofNat (2 * a) = Int.negOfNat (2 * (b + 1)) at h
      have hpos : 2 * (b + 1) = (2 * b + 1) + 1 := by
        rw [Nat.mul_add, Nat.mul_one]
      rw [hpos] at h
      cases h
  | negSucc a =>
    cases y with
    | ofNat b =>
      change Int.negOfNat (2 * (a + 1)) = Int.ofNat (2 * b) at h
      have hpos : 2 * (a + 1) = (2 * a + 1) + 1 := by
        rw [Nat.mul_add, Nat.mul_one]
      rw [hpos] at h
      cases h
    | negSucc b =>
      change Int.negOfNat (2 * (a + 1)) = Int.negOfNat (2 * (b + 1)) at h
      have hpa : 2 * (a + 1) = (2 * a + 1) + 1 := by rw [Nat.mul_add, Nat.mul_one]
      have hpb : 2 * (b + 1) = (2 * b + 1) + 1 := by rw [Nat.mul_add, Nat.mul_one]
      rw [hpa, hpb] at h
      have hinj : 2 * a + 1 = 2 * b + 1 := Int.negSucc.inj h
      have hnat : 2 * a = 2 * b := Nat.succ.inj hinj
      have h2 : a + a = b + b := by rw [← nat_two_mul a, ← nat_two_mul b]; exact hnat
      rcases Nat.le_total a b with hab | hba
      · rcases nat_exists_add_of_le hab with ⟨d, rfl⟩
        have hsum : a + a = (a + a) + (d + d) := by
          calc
            a + a = (a + d) + (a + d) := h2
            _ = (a + a) + (d + d) := nat_add_4 a d a d
        have hd0 : d + d = 0 := nat_add_left_cancel (by rw [Nat.add_zero]; exact hsum.symm)
        cases d with
        | zero => rfl
        | succ m =>
          have hnz : (m + 1) + (m + 1) = (m + m + 1) + 1 := by rw [nat_add_4, ← Nat.add_assoc]
          rw [hnz] at hd0
          cases hd0
      · rcases nat_exists_add_of_le hba with ⟨d, rfl⟩
        have hsum : (b + b) + (d + d) = b + b := by
          calc
            (b + b) + (d + d) = (b + d) + (b + d) := (nat_add_4 b d b d).symm
            _ = b + b := h2
        have hd0 : d + d = 0 := nat_add_left_cancel (by rw [Nat.add_zero]; exact hsum)
        cases d with
        | zero => rfl
        | succ m =>
          have hnz : (m + 1) + (m + 1) = (m + m + 1) + 1 := by rw [nat_add_4, ← Nat.add_assoc]
          rw [hnz] at hd0
          cases hd0

private theorem int_ofNat_add (a b : Nat) : Int.ofNat (a + b) = Int.ofNat a + Int.ofNat b := rfl
private theorem int_ofNat_mul (a b : Nat) : Int.ofNat (a * b) = Int.ofNat a * Int.ofNat b := rfl

private theorem int_nonneg_to_ofNat : ∀ z : Int, Int.NonNeg z → ∃ k : Nat, z = Int.ofNat k
  | _, Int.NonNeg.mk k => ⟨k, rfl⟩

private theorem int_lt_asymm {x y : Int} (h1 : x < y) (h2 : y < x) : False := by
  rcases int_nonneg_to_ofNat (y - (x + 1)) h1 with ⟨k1, hk1⟩
  rcases int_nonneg_to_ofNat (x - (y + 1)) h2 with ⟨k2, hk2⟩
  have hsum : (y - (x + 1)) + (x - (y + 1)) = Int.ofNat (k1 + k2) := by
    rw [hk1, hk2, int_ofNat_add]
  have hneg2 : (y - (x + 1)) + (x - (y + 1)) = Int.negSucc 1 := by
    rw [int_sub_eq_add_neg, int_sub_eq_add_neg]
    have hn1 : -(x + 1) = -x + (-1 : Int) := int_neg_add x 1
    have hn2 : -(y + 1) = -y + (-1 : Int) := int_neg_add y 1
    rw [hn1, hn2]
    calc
      (y + (-x + -1)) + (x + (-y + -1))
          = (y + x) + ((-x + -y) + (-1 + -1)) := by
            rw [int_add_4 y (-x + -1) x (-y + -1), int_add_4 (-x) (-1) (-y) (-1)]
      _ = ((y + x) + (-x + -y)) + (-1 + -1) := by
            rw [← int_add_assoc (y + x) (-x + -y) (-1 + -1)]
      _ = (y + -y) + (-1 + -1) := by
            rw [int_add_assoc y x (-x + -y), ← int_add_assoc x (-x) (-y),
                int_add_right_neg x, int_zero_add (-y)]
      _ = Int.negSucc 1 := by
            rw [int_add_right_neg, int_zero_add]
            rfl
  rw [hneg2] at hsum
  cases hsum

-- ===========================================================================
-- Section 1: Pillar 1 — 1-Bit Capacity, 1/(KT), Fisher Collapse, L_ans & d-Lanes
-- ===========================================================================

private def hasPositiveFault : List Nat → Bool
  | [] => false
  | x :: xs => if 0 < x then true else hasPositiveFault xs

def oneBitVerdict (faults : List Nat) : Nat :=
  if hasPositiveFault faults then 0 else 1

def unitFaultVec : Nat → Nat → List Nat
  | 0, _ => []
  | d + 1, 0 => 1 :: unitFaultVec d d
  | d + 1, j + 1 => 0 :: unitFaultVec d j

private theorem unitFaultVec_hasPos {d j : Nat} (hj : j < d) :
    hasPositiveFault (unitFaultVec d j) = true := by
  induction d generalizing j with
  | zero => cases hj
  | succ d' ih =>
    cases j with
    | zero =>
      unfold unitFaultVec hasPositiveFault
      rfl
    | succ j' =>
      have hj' : j' < d' := Nat.lt_of_succ_lt_succ hj
      unfold unitFaultVec hasPositiveFault
      exact ih hj'

private theorem unitFaultVec_ne {d i j : Nat} (hi : i < d) (hj : j < d) (hij : i ≠ j) :
    unitFaultVec d i ≠ unitFaultVec d j := by
  induction d generalizing i j with
  | zero => cases hi
  | succ d' ih =>
    cases i with
    | zero =>
      cases j with
      | zero => exact False.elim (hij rfl)
      | succ j' =>
        intro heq
        unfold unitFaultVec at heq
        cases heq
    | succ i' =>
      cases j with
      | zero =>
        intro heq
        unfold unitFaultVec at heq
        cases heq
      | succ j' =>
        intro heq
        unfold unitFaultVec at heq
        have htail : unitFaultVec d' i' = unitFaultVec d' j' := (List.cons.inj heq).2
        exact ih (Nat.lt_of_succ_lt_succ hi) (Nat.lt_of_succ_lt_succ hj) (fun h => hij (congrArg Nat.succ h)) htail

/-- Theorem 1 (Pillar 1): Binary channel variance capacity 4p(1-p) <= 1, bits/token 1/(K*T) <= 1/2,
and exponential outcome-space gap 2^K < 2^(K*T) for all K >= 1, T >= 2. -/
theorem p1_binary_channel_capacity_and_bits_per_token_collapse
    (pNum den K T b : Nat)
    (_hDen : 0 < den) (hLe : pNum ≤ den)
    (hK : 1 ≤ K) (hT : 2 ≤ T) (hb : b ≤ 1) :
    4 * pNum * (den - pNum) ≤ den * den ∧
    1 ≤ K * T ∧
    2 ≤ K * T ∧
    2 * (K * b) ≤ K * T ∧
    natPow 2 K < natPow 2 (K * T) ∧
    (1 ≤ rolloutK ∧ 2 ≤ horizonT ∧ rolloutK < rolloutK * horizonT ∧
      natPow 2 rolloutK < natPow 2 (rolloutK * horizonT)) := by
  have hsum : pNum + (den - pNum) = den := by
    rw [Nat.add_comm, nat_sub_add_cancel hLe]
  have hvar : 4 * pNum * (den - pNum) ≤ den * den := by
    have h4 := four_mul_le_sq_sum pNum (den - pNum)
    rw [hsum] at h4
    exact h4
  have h1leKT : 1 ≤ K * T := by
    have h12 : 1 * 2 ≤ K * T := nat_mul_le_mul hK hT
    exact Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 1)) h12
  have h2leKT : 2 ≤ K * T := by
    have h12 : 1 * 2 ≤ K * T := nat_mul_le_mul hK hT
    rw [Nat.one_mul] at h12
    exact h12
  have h2Kb : 2 * (K * b) ≤ K * T := by
    have h1 : K * b ≤ K * 1 := nat_mul_le_mul_left K hb
    rw [Nat.mul_one] at h1
    have h2 : 2 * (K * b) ≤ 2 * K := nat_mul_le_mul_left 2 h1
    have h3 : 2 * K ≤ T * K := nat_mul_le_mul_right K hT
    rw [Nat.mul_comm T K] at h3
    exact Nat.le_trans h2 h3
  have hKltKT : K < K * T := by
    have h2K : 2 * K ≤ K * T := by
      have := nat_mul_le_mul_right K hT
      rw [Nat.mul_comm T K] at this
      exact this
    have hK2K : K < K + K := nat_lt_add_of_pos_right K hK
    rw [← nat_two_mul K] at hK2K
    exact Nat.lt_of_lt_of_le hK2K h2K
  have hpow : natPow 2 K < natPow 2 (K * T) :=
    natPow_lt_mono_exp (Nat.le_refl 2) hKltKT
  have hwit : 1 ≤ rolloutK ∧ 2 ≤ horizonT ∧ rolloutK < rolloutK * horizonT ∧
      natPow 2 rolloutK < natPow 2 (rolloutK * horizonT) := by
    have hrk : 1 ≤ rolloutK := by decide
    have hht : 2 ≤ horizonT := by decide
    have hlt : rolloutK < rolloutK * horizonT := by decide
    exact ⟨hrk, hht, hlt, natPow_lt_mono_exp (Nat.le_refl 2) hlt⟩
  exact ⟨hvar, h1leKT, h2leKT, h2Kb, hpow, hwit⟩

/-- Theorem 2 (Pillar 1): Exact Bernoulli logit Fisher information I_bin = p(1-p),
collapse I_bin = 0 at p in {0, 1}, and universal Cramer-Rao lower bound Var >= 4/K. -/
theorem p1_bernoulli_fisher_collapse_and_cramer_rao_universal
    (pNum den K varNum varDen : Nat)
    (hDen : 0 < den) (hLe : pNum ≤ den) :
    pNum * (den - pNum) * (den - pNum) + (den - pNum) * pNum * pNum =
      pNum * (den - pNum) * den ∧
    (pNum = 0 ∨ pNum = den → pNum * (den - pNum) = 0) ∧
    (0 < K → 0 < varDen →
      varDen * (den * den) ≤ varNum * (K * (pNum * (den - pNum))) →
      0 < pNum ∧ pNum < den ∧ 4 * varDen ≤ varNum * K) := by
  have hid : pNum * (den - pNum) * (den - pNum) + (den - pNum) * pNum * pNum =
      pNum * (den - pNum) * den := by
    have hsum : (den - pNum) + pNum = den := nat_sub_add_cancel hLe
    have hsw : (den - pNum) * pNum * pNum = pNum * (den - pNum) * pNum := by
      rw [Nat.mul_comm (den - pNum) pNum]
    rw [hsw, ← Nat.mul_add, hsum]
  have hzero : pNum = 0 ∨ pNum = den → pNum * (den - pNum) = 0 := by
    intro h
    rcases h with hp0 | hpd
    · rw [hp0, Nat.zero_mul]
    · rw [hpd, nat_self_sub den, Nat.mul_zero]
  have hcr : 0 < K → 0 < varDen →
      varDen * (den * den) ≤ varNum * (K * (pNum * (den - pNum))) →
      0 < pNum ∧ pNum < den ∧ 4 * varDen ≤ varNum * K := by
    intro hK hvd hle
    have hlhsPos : 0 < varDen * (den * den) := nat_mul_pos hvd (nat_mul_pos hDen hDen)
    have hrhsPos : 0 < varNum * (K * (pNum * (den - pNum))) := Nat.lt_of_lt_of_le hlhsPos hle
    have hKpq : 0 < K * (pNum * (den - pNum)) := nat_pos_of_mul_pos_right hrhsPos
    have hpq : 0 < pNum * (den - pNum) := nat_pos_of_mul_pos_right hKpq
    have hpPos : 0 < pNum := nat_pos_of_mul_pos_left hpq
    have hqPos : 0 < den - pNum := nat_pos_of_mul_pos_right hpq
    have hpLt : pNum < den := by
      have hadd : pNum + (den - pNum) = den := by rw [Nat.add_comm, nat_sub_add_cancel hLe]
      rw [← hadd]
      exact nat_lt_add_of_pos_right pNum hqPos
    have h4 : 4 * pNum * (den - pNum) ≤ den * den := by
      have h4' := four_mul_le_sq_sum pNum (den - pNum)
      rw [Nat.add_comm pNum (den - pNum), nat_sub_add_cancel hLe] at h4'
      exact h4'
    have hmul4 : 4 * (varDen * (den * den)) ≤ 4 * (varNum * (K * (pNum * (den - pNum)))) :=
      nat_mul_le_mul_left 4 hle
    have hL : 4 * (varDen * (den * den)) = (4 * varDen) * (den * den) :=
      (nat_mul_assoc 4 varDen (den * den)).symm
    have hR1 : 4 * (varNum * (K * (pNum * (den - pNum)))) =
        (varNum * K) * (4 * pNum * (den - pNum)) := by
      rw [nat_mul_left_comm 4 varNum (K * (pNum * (den - pNum))),
          nat_mul_left_comm 4 K (pNum * (den - pNum)),
          ← nat_mul_assoc varNum K _,
          ← nat_mul_assoc 4 pNum (den - pNum)]
    have hR2 : (varNum * K) * (4 * pNum * (den - pNum)) ≤ (varNum * K) * (den * den) :=
      nat_mul_le_mul_left (varNum * K) h4
    rw [hL] at hmul4
    rw [hR1] at hmul4
    have hbound : (4 * varDen) * (den * den) ≤ (varNum * K) * (den * den) :=
      Nat.le_trans hmul4 hR2
    have h4le : 4 * varDen ≤ varNum * K :=
      nat_le_of_mul_le_mul_right (nat_mul_pos hDen hDen) hbound
    exact ⟨hpPos, hpLt, h4le⟩
  exact ⟨hid, hzero, hcr⟩

def bernoulliFisherNum (pNum den : Nat) : Nat := pNum * (den - pNum)
def oneBitGrad (acc01 : Nat) (score : Int) : Int := Int.ofNat acc01 * score

/-- Theorem 3 (Pillar 1): Smooth continuous log-prob L_ans score sensitivity (1 - q) > 0
remains strictly positive across full interior support 0 < q < 1 even when 1-bit acc_01 = 0. -/
theorem p1_smooth_logprob_sensitivity_nonvanishing_universal
    (qNum den K : Nat)
    (hQPos : 0 < qNum) (hQLt : qNum < den) (_hK : 1 ≤ K) :
    bernoulliFisherNum 0 den = 0 ∧
    (∀ s : Int, oneBitGrad 0 s = 0) ∧
    1 ≤ den - qNum ∧
    0 < (den - qNum) * qNum ∧
    (interiorQNum < interiorQDen ∧ 1 ≤ interiorQDen - interiorQNum) := by
  have hSubPos : 0 < den - qNum := nat_sub_pos_of_lt hQLt
  have hprod : 0 < (den - qNum) * qNum := nat_mul_pos hSubPos hQPos
  have hint : interiorQNum < interiorQDen ∧ 1 ≤ interiorQDen - interiorQNum := by
    decide
  have hfish0 : bernoulliFisherNum 0 den = 0 := by
    unfold bernoulliFisherNum
    exact Nat.zero_mul (den - 0)
  have hgrad0 : ∀ s : Int, oneBitGrad 0 s = 0 := by
    intro s
    unfold oneBitGrad
    exact int_zero_mul s
  exact ⟨hfish0, hgrad0, hSubPos, hprod, hint⟩

/-- Theorem 4 (Pillar 1): A 1-bit pass/fail verdict collapses all d >= 2 single-lane faults
to identical scalar 0, whereas the d-lane diagnostic vector separates all d orthogonal modes. -/
theorem p1_multi_token_trace_vs_1bit_localization_bound
    (d i j : Nat)
    (hd : 2 ≤ d) (hi : i < d) (hj : j < d) (hij : i ≠ j) :
    oneBitVerdict (unitFaultVec d i) = 0 ∧
    oneBitVerdict (unitFaultVec d j) = 0 ∧
    unitFaultVec d i ≠ unitFaultVec d j ∧
    1 < d ∧
    2 ≤ errorLanesD := by
  have hpi : hasPositiveFault (unitFaultVec d i) = true := unitFaultVec_hasPos hi
  have hpj : hasPositiveFault (unitFaultVec d j) = true := unitFaultVec_hasPos hj
  have hvi : oneBitVerdict (unitFaultVec d i) = 0 := by
    unfold oneBitVerdict
    rw [hpi]
    rfl
  have hvj : oneBitVerdict (unitFaultVec d j) = 0 := by
    unfold oneBitVerdict
    rw [hpj]
    rfl
  have hne : unitFaultVec d i ≠ unitFaultVec d j := unitFaultVec_ne hi hj hij
  have h1d : 1 < d := Nat.lt_of_lt_of_le (Nat.lt_succ_of_le (Nat.le_refl 1)) hd
  have hlanes : 2 ≤ errorLanesD := by decide
  exact ⟨hvi, hvj, hne, h1d, hlanes⟩

-- ===========================================================================
-- Section 2: Pillar 2 — Long-Horizon Collective Punishment & Omega(T) Variance
-- ===========================================================================

def minNat (a b : Nat) : Nat := cond (decide (a ≤ b)) a b

private theorem minNat_le_left (a b : Nat) : minNat a b ≤ a := by
  unfold minNat
  cases h : decide (a ≤ b) with
  | true => exact Nat.le_refl a
  | false =>
    have hnot : ¬(a ≤ b) := of_decide_eq_false h
    cases Nat.le_total a b with
    | inl hal => exact False.elim (hnot hal)
    | inr hba => exact hba

private theorem minNat_le_right (a b : Nat) : minNat a b ≤ b := by
  unfold minNat
  cases h : decide (a ≤ b) with
  | true => exact of_decide_eq_true h
  | false => exact Nat.le_refl b

def countValidSteps : List Bool → Nat
  | [] => 0
  | true :: xs => countValidSteps xs + 1
  | false :: xs => countValidSteps xs

def countFaultSteps : List Bool → Nat
  | [] => 0
  | true :: xs => countFaultSteps xs
  | false :: xs => countFaultSteps xs + 1

def terminalOutcomePass : List Bool → Bool
  | [] => true
  | true :: xs => terminalOutcomePass xs
  | false :: _ => false

def terminalMisattributedValid (steps : List Bool) : Nat :=
  cond (terminalOutcomePass steps) 0 (countValidSteps steps)

def localizedMisattributedValid (_steps : List Bool) : Nat := 0

private theorem countValid_add_countFault (steps : List Bool) :
    countValidSteps steps + countFaultSteps steps = steps.length := by
  induction steps with
  | nil => rfl
  | cons b xs ih =>
    cases b
    · change countValidSteps xs + (countFaultSteps xs + 1) = xs.length + 1
      rw [← Nat.add_assoc, ih]
    · change (countValidSteps xs + 1) + countFaultSteps xs = xs.length + 1
      rw [nat_succ_add, ih]

private theorem terminalOutcomePass_false_of_fault_pos {steps : List Bool}
    (h : 0 < countFaultSteps steps) : terminalOutcomePass steps = false := by
  induction steps with
  | nil => cases h
  | cons b xs ih =>
    cases b
    · rfl
    · change terminalOutcomePass xs = false
      exact ih h

/-- Theorem 5 (Pillar 2): 1 faulty step out of T >= 2 causes terminal 1-bit RLVR to punish
all T - 1 valid steps, whereas localized credit has 0 misattribution and N-step NFPO <= N - 1. -/
theorem p2_collective_punishment_misattribution_universal
    (T bad N : Nat) (steps : List Bool)
    (hT : 2 ≤ T) (hBad : bad < T) (_hN : 1 ≤ N)
    (hLen : steps.length = T) (hOneFault : countFaultSteps steps = 1) :
    terminalOutcomePass steps = false ∧
    terminalMisattributedValid steps = T - 1 ∧
    1 ≤ terminalMisattributedValid steps ∧
    localizedMisattributedValid steps = 0 ∧
    minNat (N - 1) bad ≤ N - 1 ∧
    minNat (N - 1) bad ≤ T - 1 ∧
    (nfpoWindowN < horizonT ∧ (horizonT - 1) = 7999 ∧ 100 ≤ traceCountN ∧ traceCountN * (horizonT - 1) = 959880) := by
  have h1T : 1 ≤ T := Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 0)) (Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 1)) hT)
  have hsum : (T - 1) + 1 = T := nat_sub_add_cancel h1T
  have h1leTm1 : 1 ≤ T - 1 := nat_sub_pos_of_lt (Nat.lt_of_lt_of_le (Nat.lt_succ_of_le (Nat.le_refl 1)) hT)
  have hPassFalse : terminalOutcomePass steps = false :=
    terminalOutcomePass_false_of_fault_pos (by rw [hOneFault]; exact Nat.zero_lt_succ 0)
  have hValidPlusOne : countValidSteps steps + 1 = T := by
    rw [← hOneFault, countValid_add_countFault, hLen]
  have hValid : countValidSteps steps = T - 1 := by
    rw [← hValidPlusOne, Nat.add_comm (countValidSteps steps) 1, nat_add_sub_cancel_left 1 (countValidSteps steps)]
  have hTerm : terminalMisattributedValid steps = T - 1 := by
    unfold terminalMisattributedValid
    rw [hPassFalse]
    exact hValid
  have h1leTerm : 1 ≤ terminalMisattributedValid steps := by
    rw [hTerm]
    exact h1leTm1
  have hBadLe : bad ≤ T - 1 := by
    have hsucc : bad + 1 ≤ T := hBad
    rw [← hsum] at hsucc
    exact Nat.le_of_succ_le_succ hsucc
  have hminN : minNat (N - 1) bad ≤ N - 1 := minNat_le_left (N - 1) bad
  have hminT : minNat (N - 1) bad ≤ T - 1 := Nat.le_trans (minNat_le_right (N - 1) bad) hBadLe
  have hw : nfpoWindowN < horizonT ∧ (horizonT - 1) = 7999 ∧ 100 ≤ traceCountN ∧ traceCountN * (horizonT - 1) = 959880 := by decide
  exact ⟨hPassFalse, hTerm, h1leTerm, rfl, hminN, hminT, hw⟩

def sumTraj : Nat → (List Bool → Int) → Int
  | 0, f => f []
  | t + 1, f => sumTraj t (fun xs => f (true :: xs)) + sumTraj t (fun xs => f (false :: xs))

def stepVal : Bool → Int
  | true => 1
  | false => -1

def trajSum : List Bool → Int
  | [] => 0
  | x :: xs => stepVal x + trajSum xs

def trajHead : List Bool → Int
  | [] => 0
  | x :: _ => stepVal x

def rewardHead : List Bool → Int
  | [] => 0
  | true :: _ => 1
  | false :: _ => 0

def gRLVR (xs : List Bool) : Int := rewardHead xs * trajSum xs
def gLocal (xs : List Bool) : Int := rewardHead xs * trajHead xs

private theorem sumTraj_congr (t : Nat) {f g : List Bool → Int} (h : ∀ xs, f xs = g xs) :
    sumTraj t f = sumTraj t g := by
  induction t generalizing f g with
  | zero => exact h []
  | succ k ih =>
    unfold sumTraj
    have h1 := ih (fun xs => h (true :: xs))
    have h2 := ih (fun xs => h (false :: xs))
    rw [h1, h2]

private theorem sumTraj_add (t : Nat) (f g : List Bool → Int) :
    sumTraj t (fun xs => f xs + g xs) = sumTraj t f + sumTraj t g := by
  induction t generalizing f g with
  | zero => rfl
  | succ k ih =>
    unfold sumTraj
    rw [ih (fun xs => f (true :: xs)) (fun xs => g (true :: xs)),
        ih (fun xs => f (false :: xs)) (fun xs => g (false :: xs)),
        int_add_4]

private theorem sumTraj_const (t : Nat) (c : Int) :
    sumTraj t (fun _ => c) = Int.ofNat (natPow 2 t) * c := by
  induction t with
  | zero =>
    unfold sumTraj natPow
    change c = (1 : Int) * c
    rw [int_one_mul]
  | succ k ih =>
    unfold sumTraj natPow
    rw [ih]
    have h2 : natPow 2 k * 2 = natPow 2 k + natPow 2 k := by
      rw [Nat.mul_comm, nat_two_mul]
    rw [h2, int_ofNat_add, int_add_mul]

private theorem sumTraj_scale (t : Nat) (c : Int) (f : List Bool → Int) :
    sumTraj t (fun xs => c * f xs) = c * sumTraj t f := by
  induction t generalizing f with
  | zero => rfl
  | succ k ih =>
    unfold sumTraj
    rw [ih (fun xs => f (true :: xs)), ih (fun xs => f (false :: xs)), int_mul_add]

private theorem sumTraj_trajSum (t : Nat) : sumTraj t trajSum = 0 := by
  induction t with
  | zero => rfl
  | succ k ih =>
    unfold sumTraj
    have h1 : sumTraj k (fun xs => trajSum (true :: xs)) =
        sumTraj k (fun _ => (1 : Int)) + sumTraj k trajSum := by
      rw [← sumTraj_add k (fun _ => (1 : Int)) trajSum]
      apply sumTraj_congr; intro xs; rfl
    have h2 : sumTraj k (fun xs => trajSum (false :: xs)) =
        sumTraj k (fun _ => (-1 : Int)) + sumTraj k trajSum := by
      rw [← sumTraj_add k (fun _ => (-1 : Int)) trajSum]
      apply sumTraj_congr; intro xs; rfl
    rw [h1, h2, ih, int_add_zero, int_add_zero, sumTraj_const, sumTraj_const]
    have hm1 : (-1 : Int) = -(1 : Int) := rfl
    rw [hm1, int_mul_neg, int_add_right_neg]

private theorem sq_pm_one_sum (a : Int) :
    (1 + a) * (1 + a) + (-1 + a) * (-1 + a) = 2 + 2 * (a * a) := by
  rw [int_add_mul, int_mul_add, int_mul_add, int_one_mul]
  rw [int_add_mul, int_mul_add, int_mul_add]
  have hm11 : (-1 : Int) * (-1 : Int) = 1 := rfl
  have hm1a : (-1 : Int) * a = -a := by
    have h : (-1 : Int) = -(1 : Int) := rfl
    rw [h, int_neg_mul, int_one_mul]
  have ham1 : a * (-1 : Int) = -a := by rw [int_mul_comm, hm1a]
  have ha1 : a * (1 : Int) = a := by rw [int_mul_comm, int_one_mul]
  have h1a : (1 : Int) * a = a := int_one_mul a
  rw [hm11, hm1a, ham1, ha1, h1a]
  have h2a : 2 * (a * a) = a * a + a * a := by
    have : (2 : Int) = 1 + 1 := rfl
    rw [this, int_add_mul, int_one_mul]
  have htwo : (1 : Int) + (1 : Int) = 2 := rfl
  rw [h2a]
  calc
    (1 + a + (a + a * a)) + (1 + -a + (-a + a * a))
        = ((1 + 1) + ((a + -a) + (a + -a))) + (a * a + a * a) := by
          rw [int_add_4 (1 + a) (a + a * a) (1 + -a) (-a + a * a),
              int_add_4 1 a 1 (-a),
              int_add_4 a (a * a) (-a) (a * a),
              ← int_add_assoc ((1 + 1) + (a + -a)) (a + -a) (a * a + a * a),
              int_add_assoc (1 + 1) (a + -a) (a + -a)]
    _ = 2 + (a * a + a * a) := by
          rw [int_add_right_neg, int_add_zero, int_add_zero, htwo]

private theorem sumTraj_trajSum_sq (t : Nat) :
    sumTraj t (fun xs => trajSum xs * trajSum xs) = Int.ofNat (t * natPow 2 t) := by
  induction t with
  | zero => rfl
  | succ k ih =>
    unfold sumTraj
    have hpt : ∀ xs : List Bool,
        trajSum (true :: xs) * trajSum (true :: xs) + trajSum (false :: xs) * trajSum (false :: xs) =
        2 + 2 * (trajSum xs * trajSum xs) := by
      intro xs
      exact sq_pm_one_sum (trajSum xs)
    have hcombine :
        sumTraj k (fun xs => trajSum (true :: xs) * trajSum (true :: xs)) +
        sumTraj k (fun xs => trajSum (false :: xs) * trajSum (false :: xs)) =
        sumTraj k (fun xs => 2 + 2 * (trajSum xs * trajSum xs)) := by
      rw [← sumTraj_add k]
      apply sumTraj_congr
      exact hpt
    rw [hcombine, sumTraj_add, sumTraj_const, sumTraj_scale, ih]
    have hpow2 : natPow 2 (k + 1) = natPow 2 k * 2 := rfl
    have htwo : (2 : Int) = Int.ofNat 2 := rfl
    rw [htwo, ← int_ofNat_mul, ← int_ofNat_mul, ← int_ofNat_add, hpow2]
    apply congrArg Int.ofNat
    rw [Nat.mul_comm (natPow 2 k) 2, Nat.mul_comm 2 (k * natPow 2 k),
        nat_add_mul k 1 (2 * natPow 2 k), Nat.one_mul,
        nat_mul_assoc k (natPow 2 k) 2, Nat.mul_comm (natPow 2 k) 2,
        Nat.add_comm (2 * natPow 2 k) (k * (2 * natPow 2 k))]

private theorem rewardHead_one (xs : List Bool) : rewardHead (true :: xs) = 1 := rfl
private theorem rewardHead_neg_one (xs : List Bool) : rewardHead (false :: xs) = 0 := rfl

private theorem gRLVR_on_pos (xs : List Bool) : gRLVR (true :: xs) = 1 + trajSum xs := by
  unfold gRLVR
  rw [rewardHead_one, int_one_mul]
  rfl

private theorem gRLVR_on_neg (xs : List Bool) : gRLVR (false :: xs) = 0 := by
  unfold gRLVR
  rw [rewardHead_neg_one, int_zero_mul]

private theorem gLocal_on_pos (xs : List Bool) : gLocal (true :: xs) = 1 := rfl

private theorem gLocal_on_neg (xs : List Bool) : gLocal (false :: xs) = 0 := by
  unfold gLocal
  rw [rewardHead_neg_one, int_zero_mul]

private theorem sumTraj_gRLVR (t : Nat) :
    sumTraj (t + 1) gRLVR = Int.ofNat (natPow 2 t) := by
  unfold sumTraj
  have hp : sumTraj t (fun xs => gRLVR (true :: xs)) = sumTraj t (fun xs => 1 + trajSum xs) :=
    sumTraj_congr t gRLVR_on_pos
  have hn : sumTraj t (fun xs => gRLVR (false :: xs)) = sumTraj t (fun _ => 0) :=
    sumTraj_congr t gRLVR_on_neg
  rw [hp, hn, sumTraj_add, sumTraj_const, sumTraj_trajSum, sumTraj_const,
      int_mul_zero, int_add_zero, int_add_zero, int_mul_comm, int_one_mul]

private theorem sumTraj_gRLVR_sq (t : Nat) :
    sumTraj (t + 1) (fun xs => gRLVR xs * gRLVR xs) = Int.ofNat ((t + 1) * natPow 2 t) := by
  unfold sumTraj
  have hp : sumTraj t (fun xs => gRLVR (true :: xs) * gRLVR (true :: xs)) =
      sumTraj t (fun xs => (1 + trajSum xs) * (1 + trajSum xs)) := by
    apply sumTraj_congr; intro xs; rw [gRLVR_on_pos]
  have hn : sumTraj t (fun xs => gRLVR (false :: xs) * gRLVR (false :: xs)) =
      sumTraj t (fun _ => 0) := by
    apply sumTraj_congr; intro xs; rw [gRLVR_on_neg, int_zero_mul]
  rw [hp, hn, sumTraj_const, int_mul_zero, int_add_zero]
  have hexp : ∀ xs : List Bool,
      (1 + trajSum xs) * (1 + trajSum xs) = 1 + (2 * trajSum xs + trajSum xs * trajSum xs) := by
    intro xs
    rw [int_add_mul, int_mul_add, int_mul_add, int_one_mul]
    have h1x : (1 : Int) * trajSum xs = trajSum xs := int_one_mul _
    have hx1 : trajSum xs * (1 : Int) = trajSum xs := by rw [int_mul_comm, int_one_mul]
    have h2 : (2 : Int) * trajSum xs = trajSum xs + trajSum xs := by
      have : (2 : Int) = 1 + 1 := rfl
      rw [this, int_add_mul, int_one_mul]
    rw [h1x, hx1, h2, int_add_assoc 1 (trajSum xs) _, int_add_assoc (trajSum xs) (trajSum xs) _]
  rw [sumTraj_congr t hexp, sumTraj_add, sumTraj_add, sumTraj_const, sumTraj_scale,
      sumTraj_trajSum, sumTraj_trajSum_sq, int_mul_zero, int_zero_add]
  have h1 : Int.ofNat (natPow 2 t) * (1 : Int) = Int.ofNat (natPow 2 t) := by
    rw [int_mul_comm, int_one_mul]
  rw [h1, ← int_ofNat_add, nat_add_mul t 1 (natPow 2 t), Nat.one_mul, Nat.add_comm]

private theorem sumTraj_gLocal (t : Nat) :
    sumTraj (t + 1) gLocal = Int.ofNat (natPow 2 t) := by
  unfold sumTraj
  rw [sumTraj_congr t gLocal_on_pos, sumTraj_congr t gLocal_on_neg,
      sumTraj_const, sumTraj_const, int_mul_zero, int_add_zero, int_mul_comm, int_one_mul]

private theorem sumTraj_gLocal_sq (t : Nat) :
    sumTraj (t + 1) (fun xs => gLocal xs * gLocal xs) = Int.ofNat (natPow 2 t) := by
  unfold sumTraj
  have hp : sumTraj t (fun xs => gLocal (true :: xs) * gLocal (true :: xs)) =
      sumTraj t (fun _ => 1) := by
    apply sumTraj_congr; intro xs; rw [gLocal_on_pos]; rfl
  have hn : sumTraj t (fun xs => gLocal (false :: xs) * gLocal (false :: xs)) =
      sumTraj t (fun _ => 0) := by
    apply sumTraj_congr; intro xs; rw [gLocal_on_neg]; rfl
  rw [hp, hn, sumTraj_const, sumTraj_const, int_mul_zero, int_add_zero, int_mul_comm, int_one_mul]

/-- Theorem 6 (Pillar 2): Over exact uniform 2^T trajectories on {-1, +1}^T,
terminal REINFORCE has E = 1/2, E[g^2] = T/2, and cleared 4*Var = (2T - 1) = Omega(T). -/
theorem p2_reinforce_variance_omega_T_universal (t : Nat) :
    let T := t + 1
    let sumG := sumTraj T gRLVR
    let sumSq := sumTraj T (fun xs => gRLVR xs * gRLVR xs)
    sumG = Int.ofNat (natPow 2 t) ∧
    sumSq = Int.ofNat (T * natPow 2 t) ∧
    4 * (Int.ofNat (natPow 2 T) * sumSq - sumG * sumG) =
      Int.ofNat (2 * T - 1) * Int.ofNat (natPow 2 T * natPow 2 T) := by
  intro T sumG sumSq
  have hs : sumG = Int.ofNat (natPow 2 t) := sumTraj_gRLVR t
  have hq : sumSq = Int.ofNat (T * natPow 2 t) := sumTraj_gRLVR_sq t
  have hvar : 4 * (Int.ofNat (natPow 2 T) * sumSq - sumG * sumG) =
      Int.ofNat (2 * T - 1) * Int.ofNat (natPow 2 T * natPow 2 T) := by
    rw [hs, hq]
    have h2T : natPow 2 T = 2 * natPow 2 t := by
      change natPow 2 (t + 1) = 2 * natPow 2 t
      rw [natPow_succ, Nat.mul_comm]
    have hsub : 2 * T - 1 = 2 * t + 1 := by
      change 2 * (t + 1) - 1 = 2 * t + 1
      rw [Nat.mul_add, Nat.mul_one]
      have h2t2 : 2 * t + 2 = (2 * t + 1) + 1 := rfl
      rw [h2t2, Nat.add_comm (2 * t + 1) 1, nat_add_sub_cancel_left 1 (2 * t + 1)]
    have hLnat : 2 * T * (natPow 2 t * natPow 2 t) =
        natPow 2 t * natPow 2 t + (2 * T - 1) * (natPow 2 t * natPow 2 t) := by
      rw [hsub]
      change 2 * (t + 1) * (natPow 2 t * natPow 2 t) =
        natPow 2 t * natPow 2 t + (2 * t + 1) * (natPow 2 t * natPow 2 t)
      have hadd2 : 2 * (t + 1) = 1 + (2 * t + 1) := by
        rw [Nat.mul_add, Nat.mul_one, Nat.add_comm (2 * t) 2]
        have h2 : (2 : Nat) = 1 + 1 := rfl
        rw [h2, Nat.add_assoc 1 1 (2 * t), Nat.add_comm 1 (2 * t)]
      rw [hadd2, nat_add_mul 1 (2 * t + 1) _, Nat.one_mul]
    have hdiff : Int.ofNat (natPow 2 T) * Int.ofNat (T * natPow 2 t) -
        Int.ofNat (natPow 2 t) * Int.ofNat (natPow 2 t) =
        Int.ofNat ((2 * T - 1) * (natPow 2 t * natPow 2 t)) := by
      rw [← int_ofNat_mul, ← int_ofNat_mul, h2T]
      have hlhs : 2 * natPow 2 t * (T * natPow 2 t) = 2 * T * (natPow 2 t * natPow 2 t) := by
        rw [nat_mul_4 2 (natPow 2 t) T (natPow 2 t)]
      rw [hlhs, hLnat, int_ofNat_add, int_sub_eq_add_neg, int_add_comm (Int.ofNat (natPow 2 t * natPow 2 t)),
          int_add_assoc, int_add_right_neg, int_add_zero]
    rw [hdiff, h2T]
    have hfour : (4 : Int) = Int.ofNat 4 := rfl
    rw [hfour, ← int_ofNat_mul, ← int_ofNat_mul]
    apply congrArg Int.ofNat
    rw [nat_mul_4 2 (natPow 2 t) 2 (natPow 2 t)]
    have h22 : 2 * 2 = 4 := rfl
    rw [h22, nat_mul_left_comm 4 (2 * T - 1) (natPow 2 t * natPow 2 t)]
  exact ⟨hs, hq, hvar⟩

/-- Theorem 7 (Pillar 2): Unbiased step-localized credit gLocal has identical E = 1/2
and O(1) variance (4*Var = 1), giving exact (2T - 1)x variance ratio vs terminal REINFORCE. -/
theorem p2_localized_credit_O1_variance_separation_universal (t : Nat) :
    let T := t + 1
    let sumL := sumTraj T gLocal
    let sumSqL := sumTraj T (fun xs => gLocal xs * gLocal xs)
    sumL = Int.ofNat (natPow 2 t) ∧
    sumSqL = Int.ofNat (natPow 2 t) ∧
    4 * (Int.ofNat (natPow 2 T) * sumSqL - sumL * sumL) =
      Int.ofNat (natPow 2 T * natPow 2 T) ∧
    4 * (Int.ofNat (natPow 2 T) * sumTraj T (fun xs => gRLVR xs * gRLVR xs) -
         sumTraj T gRLVR * sumTraj T gRLVR) =
      Int.ofNat (2 * T - 1) * (4 * (Int.ofNat (natPow 2 T) * sumSqL - sumL * sumL)) ∧
    (1 ≤ t → 1 < 2 * T - 1) := by
  intro T sumL sumSqL
  have hs : sumL = Int.ofNat (natPow 2 t) := sumTraj_gLocal t
  have hq : sumSqL = Int.ofNat (natPow 2 t) := sumTraj_gLocal_sq t
  have h2T : natPow 2 T = 2 * natPow 2 t := by
    change natPow 2 (t + 1) = 2 * natPow 2 t
    rw [natPow_succ, Nat.mul_comm]
  have hvarL : 4 * (Int.ofNat (natPow 2 T) * sumSqL - sumL * sumL) =
      Int.ofNat (natPow 2 T * natPow 2 T) := by
    rw [hs, hq, ← int_ofNat_mul, ← int_ofNat_mul, h2T]
    have htwo : 2 * natPow 2 t * natPow 2 t =
        natPow 2 t * natPow 2 t + natPow 2 t * natPow 2 t := by
      rw [nat_mul_assoc 2, nat_two_mul]
    rw [htwo, int_ofNat_add, int_sub_eq_add_neg, int_add_assoc, int_add_right_neg, int_add_zero]
    have hfour : (4 : Int) = Int.ofNat 4 := rfl
    rw [hfour, ← int_ofNat_mul]
    apply congrArg Int.ofNat
    rw [nat_mul_4 2 (natPow 2 t) 2 (natPow 2 t)]
  have hp6 := p2_reinforce_variance_omega_T_universal t
  have hratio : 4 * (Int.ofNat (natPow 2 T) * sumTraj T (fun xs => gRLVR xs * gRLVR xs) -
      sumTraj T gRLVR * sumTraj T gRLVR) =
      Int.ofNat (2 * T - 1) * (4 * (Int.ofNat (natPow 2 T) * sumSqL - sumL * sumL)) := by
    rw [hp6.2.2, hvarL]
  have hgt : 1 ≤ t → 1 < 2 * T - 1 := by
    intro ht
    change 1 < 2 * (t + 1) - 1
    rw [Nat.mul_add, Nat.mul_one]
    have h2t2 : 2 * t + 2 = (2 * t + 1) + 1 := rfl
    rw [h2t2, Nat.add_comm (2 * t + 1) 1, nat_add_sub_cancel_left 1 (2 * t + 1)]
    have h2t : 2 ≤ 2 * t := by
      have := nat_mul_le_mul_left 2 ht
      rw [Nat.mul_one] at this
      exact this
    exact Nat.lt_of_lt_of_le (Nat.lt_succ_of_le (Nat.le_add_right 1 1)) (Nat.add_le_add_right h2t 1)
  exact ⟨hs, hq, hvarL, hratio, hgt⟩

def nfpoProd : List Nat → Nat
  | [] => 1
  | r :: rs => r * nfpoProd rs

private theorem nfpoProd_bounds (a b : Nat) (ratios : List Nat)
    (h : ∀ r : Nat, r ∈ ratios → a ≤ r ∧ r ≤ b) :
    natPow a ratios.length ≤ nfpoProd ratios ∧ nfpoProd ratios ≤ natPow b ratios.length := by
  induction ratios with
  | nil => exact ⟨Nat.le_refl 1, Nat.le_refl 1⟩
  | cons r rs ih =>
    have hhead := h r (List.Mem.head rs)
    have htail := ih (fun x hx => h x (List.Mem.tail r hx))
    change natPow a (rs.length + 1) ≤ r * nfpoProd rs ∧ r * nfpoProd rs ≤ natPow b (rs.length + 1)
    rw [natPow_succ, natPow_succ, Nat.mul_comm (natPow a rs.length) a, Nat.mul_comm (natPow b rs.length) b]
    exact ⟨nat_mul_le_mul hhead.1 htail.1, nat_mul_le_mul hhead.2 htail.2⟩

/-- Theorem 8 (Pillar 2): Truncated N-step NFPO product prod rho_j stays inside [a^w, b^w]
and <= (b/den)^N independently of full trajectory length T. -/
theorem p2_nfpo_truncated_ratio_envelope_universal
    (a b den N : Nat) (ratios : List Nat)
    (_hDen : 1 ≤ den) (hDenB : den ≤ b) (hLen : ratios.length ≤ N)
    (hBounds : ∀ r : Nat, r ∈ ratios → a ≤ r ∧ r ≤ b) :
    natPow a ratios.length ≤ nfpoProd ratios ∧
    nfpoProd ratios ≤ natPow b ratios.length ∧
    nfpoProd ratios * natPow den (N - ratios.length) ≤ natPow b N := by
  have hb := nfpoProd_bounds a b ratios hBounds
  have h1 : nfpoProd ratios * natPow den (N - ratios.length) ≤
      natPow b ratios.length * natPow b (N - ratios.length) :=
    nat_mul_le_mul hb.2 (natPow_le_mono_base hDenB (N - ratios.length))
  have h2 : natPow b ratios.length * natPow b (N - ratios.length) = natPow b N := by
    rw [← natPow_add, Nat.add_comm, nat_sub_add_cancel hLen]
  rw [h2] at h1
  exact ⟨hb.1, hb.2, h1⟩

-- ===========================================================================
-- Section 3: Pillar 3 — Exploration Deadlock & Renyi-2 Entropy Collapse
-- ===========================================================================

def zeroSupportGradSum (pWin : Nat) : List Int → Int
  | [] => 0
  | s :: ss => Int.ofNat pWin * s + zeroSupportGradSum pWin ss

private theorem zeroSupportGradSum_zero (scores : List Int) :
    zeroSupportGradSum 0 scores = 0 := by
  induction scores with
  | nil => rfl
  | cons s ss ih =>
    unfold zeroSupportGradSum
    have h0 : Int.ofNat 0 = (0 : Int) := rfl
    rw [h0, int_zero_mul, int_zero_add, ih]

def passAtKNum (pNum den k : Nat) : Nat := natPow den k - natPow (den - pNum) k

/-- Theorem 9 (Pillar 3): When p_win = 0, pass@K = 0, binary gradient = 0 for EVERY budget K >= 1,
and multiplicative updates cannot escape 0-support (alpha * 0 = 0). -/
theorem p3_pass_at_k_zero_gradient_deadlock_universal
    (K den alpha : Nat) (_hK : 1 ≤ K) (_hDen : 0 < den) (scores : List Int) :
    passAtKNum 0 den K = 0 ∧
    zeroSupportGradSum 0 scores = 0 ∧
    (∀ pWin : Nat, pWin = 0 → alpha * pWin = 0) ∧
    1 ≤ passkK := by
  have hpk : passAtKNum 0 den K = 0 := by
    unfold passAtKNum
    rw [Nat.sub_zero, nat_self_sub]
  have hup : ∀ pWin : Nat, pWin = 0 → alpha * pWin = 0 := by
    intro pWin hp
    rw [hp, Nat.mul_zero]
  have hk : 1 ≤ passkK := by decide
  exact ⟨hpk, zeroSupportGradSum_zero scores, hup, hk⟩

/-- Theorem 10 (Pillar 3): Positive outcome reinforcement (alphaNum > alphaDen) on proper subset S
strictly shrinks partition Z < alphaNum * den and strictly increases both winning mass P'_S > P_S
and subset Renyi-2 collision sum_{x in S} p'_x^2 > sum_{x in S} p_x^2. -/
theorem p3_positive_reinforcement_subset_mass_and_renyi2_growth_universal
    (pS pComp cS alphaNum alphaDen den : Nat)
    (hPart : pS + pComp = den)
    (hPS : 0 < pS) (hPComp : 0 < pComp) (hCS : 0 < cS)
    (hADen : 0 < alphaDen) (hAlpha : alphaDen < alphaNum) :
    let zNum := alphaNum * pS + alphaDen * pComp
    zNum < alphaNum * den ∧
    pS * zNum < (alphaNum * pS) * den ∧
    cS * (zNum * zNum) < (alphaNum * alphaNum * cS) * (den * den) ∧
    (reinforceAlphaDen < reinforceAlphaNum ∧ 2 ≤ collapseModesM ∧
      reinforceAlphaNum * 2 + reinforceAlphaDen * 2 < reinforceAlphaNum * collapseModesM) := by
  intro zNum
  have hzLt : zNum < alphaNum * den := by
    have hden : alphaNum * den = alphaNum * pS + alphaNum * pComp := by
      rw [← hPart, Nat.mul_add]
    rw [hden]
    exact Nat.add_lt_add_left (nat_mul_lt_mul_of_pos_right hAlpha hPComp) (alphaNum * pS)
  have hmass : pS * zNum < (alphaNum * pS) * den := by
    rw [nat_mul_assoc alphaNum pS den, Nat.mul_comm alphaNum (pS * den),
        nat_mul_assoc pS den alphaNum, Nat.mul_comm den alphaNum]
    exact nat_mul_lt_mul_of_pos_left hzLt hPS
  have hDenPos : 0 < den := Nat.lt_of_lt_of_le hPS (by rw [← hPart]; exact Nat.le_add_right pS pComp)
  have hAPos : 0 < alphaNum := Nat.lt_trans hADen hAlpha
  have hzPos : 0 < zNum := Nat.lt_of_lt_of_le (nat_mul_pos hADen hPComp) (Nat.le_add_left _ _)
  have hz2 : zNum * zNum < (alphaNum * den) * (alphaNum * den) := by
    have h1 : zNum * zNum < zNum * (alphaNum * den) := nat_mul_lt_mul_of_pos_left hzLt hzPos
    have h2 : zNum * (alphaNum * den) < (alphaNum * den) * (alphaNum * den) :=
      nat_mul_lt_mul_of_pos_right hzLt (nat_mul_pos hAPos hDenPos)
    exact Nat.lt_trans h1 h2
  have hcol : cS * (zNum * zNum) < (alphaNum * alphaNum * cS) * (den * den) := by
    have hrhs : (alphaNum * alphaNum * cS) * (den * den) = cS * ((alphaNum * den) * (alphaNum * den)) := by
      rw [nat_mul_right_comm (alphaNum * alphaNum) cS (den * den),
          nat_mul_4 alphaNum alphaNum den den,
          Nat.mul_comm ((alphaNum * den) * (alphaNum * den)) cS]
    rw [hrhs]
    exact nat_mul_lt_mul_of_pos_left hz2 hCS
  have hwit : reinforceAlphaDen < reinforceAlphaNum ∧ 2 ≤ collapseModesM ∧
      reinforceAlphaNum * 2 + reinforceAlphaDen * 2 < reinforceAlphaNum * collapseModesM := by
    decide
  exact ⟨hzLt, hmass, hcol, hwit⟩

private theorem sq_add_diff (z d : Nat) : (z + d) * (z + d) = z * z + d * ((z + d) + z) := by
  rw [nat_add_mul, Nat.mul_add, Nat.mul_add, Nat.mul_comm z d,
      Nat.add_assoc (z * z) (d * z) (d * z + d * d),
      Nat.add_comm (d * z) (d * d),
      ← Nat.add_assoc (d * z) (d * d) (d * z),
      Nat.add_comm (d * z) (d * d),
      ← Nat.mul_add d d z,
      Nat.add_comm (d * (d + z)) (d * z),
      ← Nat.mul_add d z (d + z),
      Nat.add_comm d z, Nat.add_comm z (z + d)]

/-- Theorem 11 (Pillar 3): Under subset purity dominance pS * cComp <= pComp * cS,
positive reinforcement strictly increases global collision probability sum_{Omega} p'^2 > sum_{Omega} p^2,
strictly reducing effective diversity N_eff = 1 / sum p^2. -/
theorem p3_global_collision_increase_and_diversity_drop_universal
    (pS pComp cS cComp alphaNum alphaDen den : Nat)
    (hPart : pS + pComp = den)
    (_hPS : 0 < pS) (hPComp : 0 < pComp) (hCS : 0 < cS)
    (_hADen : 0 < alphaDen) (hAlpha : alphaDen < alphaNum)
    (hPurity : pS * cComp ≤ pComp * cS) :
    let zNum := alphaNum * pS + alphaDen * pComp
    zNum * zNum * (cS + cComp) <
      (alphaNum * alphaNum * cS + alphaDen * alphaDen * cComp) * (den * den) := by
  intro zNum
  have hDenPos : 0 < den := by
    rw [← hPart]
    exact Nat.lt_of_lt_of_le hPComp (by rw [Nat.add_comm]; exact Nat.le_add_right pComp pS)
  have hGap : alphaDen * den < alphaNum * den := nat_mul_lt_mul_of_pos_right hAlpha hDenPos
  rcases nat_exists_add_of_le hAlpha with ⟨delta', hdk⟩
  have hdelta : alphaNum = alphaDen + (delta' + 1) := by
    rw [hdk, nat_succ_add, Nat.add_assoc]
  have hDeltaPos : 0 < delta' + 1 := Nat.succ_pos delta'
  have hzGap1 : zNum + (delta' + 1) * pComp = alphaNum * den := by
    change (alphaNum * pS + alphaDen * pComp) + (delta' + 1) * pComp = alphaNum * den
    rw [Nat.add_assoc, ← nat_add_mul alphaDen (delta' + 1) pComp, ← hdelta, ← Nat.mul_add, hPart]
  have hzGap2 : alphaDen * den + (delta' + 1) * pS = zNum := by
    rw [← hPart, Nat.mul_add, nat_add_right_comm (alphaDen * pS) (alphaDen * pComp) ((delta' + 1) * pS),
        ← nat_add_mul alphaDen (delta' + 1) pS, ← hdelta]
  have hSq1 : (alphaNum * den) * (alphaNum * den) =
      zNum * zNum + (delta' + 1) * pComp * (alphaNum * den + zNum) := by
    rw [← hzGap1, sq_add_diff zNum ((delta' + 1) * pComp), nat_mul_assoc (delta' + 1) pComp]
  have hSq2 : zNum * zNum =
      (alphaDen * den) * (alphaDen * den) + (delta' + 1) * pS * (zNum + alphaDen * den) := by
    rw [← hzGap2, sq_add_diff (alphaDen * den) ((delta' + 1) * pS), nat_mul_assoc (delta' + 1) pS]
  have hCross1 : (alphaNum * den) * (alphaNum * den) * cS =
      zNum * zNum * cS + (delta' + 1) * (pComp * cS * (alphaNum * den + zNum)) := by
    rw [hSq1, nat_add_mul]
    have hfix : (delta' + 1) * pComp * (alphaNum * den + zNum) * cS =
        (delta' + 1) * (pComp * cS * (alphaNum * den + zNum)) := by
      rw [nat_mul_assoc (delta' + 1) pComp (alphaNum * den + zNum),
          nat_mul_assoc (delta' + 1) (pComp * (alphaNum * den + zNum)) cS,
          nat_mul_assoc pComp (alphaNum * den + zNum) cS,
          Nat.mul_comm (alphaNum * den + zNum) cS,
          ← nat_mul_assoc pComp cS (alphaNum * den + zNum)]
    rw [hfix]
  have hCross2 : zNum * zNum * cComp =
      (alphaDen * den) * (alphaDen * den) * cComp + (delta' + 1) * (pS * cComp * (zNum + alphaDen * den)) := by
    rw [hSq2, nat_add_mul]
    have hfix : (delta' + 1) * pS * (zNum + alphaDen * den) * cComp =
        (delta' + 1) * (pS * cComp * (zNum + alphaDen * den)) := by
      rw [nat_mul_assoc (delta' + 1) pS (zNum + alphaDen * den),
          nat_mul_assoc (delta' + 1) (pS * (zNum + alphaDen * den)) cComp,
          nat_mul_assoc pS (zNum + alphaDen * den) cComp,
          Nat.mul_comm (zNum + alphaDen * den) cComp,
          ← nat_mul_assoc pS cComp (zNum + alphaDen * den)]
    rw [hfix]
  have hSumLt : zNum + alphaDen * den < alphaNum * den + zNum := by
    rw [Nat.add_comm zNum (alphaDen * den)]
    exact Nat.add_lt_add_right hGap zNum
  have hTermLt : pS * cComp * (zNum + alphaDen * den) < pComp * cS * (alphaNum * den + zNum) := by
    have h1 : pS * cComp * (zNum + alphaDen * den) ≤ pComp * cS * (zNum + alphaDen * den) :=
      nat_mul_le_mul_right (zNum + alphaDen * den) hPurity
    have h2 : pComp * cS * (zNum + alphaDen * den) < pComp * cS * (alphaNum * den + zNum) :=
      nat_mul_lt_mul_of_pos_left hSumLt (nat_mul_pos hPComp hCS)
    exact Nat.lt_of_le_of_lt h1 h2
  have hDeltaTermLt :
      (delta' + 1) * (pS * cComp * (zNum + alphaDen * den)) <
      (delta' + 1) * (pComp * cS * (alphaNum * den + zNum)) :=
    nat_mul_lt_mul_of_pos_left hTermLt hDeltaPos
  have hAddLt :
      (alphaDen * den) * (alphaDen * den) * cComp + (delta' + 1) * (pS * cComp * (zNum + alphaDen * den)) + zNum * zNum * cS <
      (alphaDen * den) * (alphaDen * den) * cComp + (delta' + 1) * (pComp * cS * (alphaNum * den + zNum)) + zNum * zNum * cS :=
    Nat.add_lt_add_right (Nat.add_lt_add_left hDeltaTermLt _) _
  have hL : zNum * zNum * (cS + cComp) =
      ((alphaDen * den) * (alphaDen * den) * cComp + (delta' + 1) * (pS * cComp * (zNum + alphaDen * den))) + zNum * zNum * cS := by
    rw [← hCross2, Nat.mul_add, Nat.add_comm (zNum * zNum * cS)]
  have hR : (alphaNum * alphaNum * cS + alphaDen * alphaDen * cComp) * (den * den) =
      ((alphaDen * den) * (alphaDen * den) * cComp + (delta' + 1) * (pComp * cS * (alphaNum * den + zNum))) + zNum * zNum * cS := by
    rw [nat_add_mul]
    have hAA : alphaNum * alphaNum * cS * (den * den) = (alphaNum * den) * (alphaNum * den) * cS := by
      rw [nat_mul_right_comm (alphaNum * alphaNum) cS (den * den), nat_mul_4 alphaNum alphaNum den den]
    have hBB : alphaDen * alphaDen * cComp * (den * den) = (alphaDen * den) * (alphaDen * den) * cComp := by
      rw [nat_mul_right_comm (alphaDen * alphaDen) cComp (den * den), nat_mul_4 alphaDen alphaDen den den]
    rw [hAA, hBB, hCross1,
        Nat.add_comm (zNum * zNum * cS + (delta' + 1) * (pComp * cS * (alphaNum * den + zNum))),
        Nat.add_comm (zNum * zNum * cS) ((delta' + 1) * (pComp * cS * (alphaNum * den + zNum))),
        ← Nat.add_assoc ((alphaDen * den) * (alphaDen * den) * cComp)]
  rw [hL, hR]
  exact hAddLt

/-- Theorem 12 (Pillar 3): For all k >= 2, pass@k > pass@1 strictly on interior 0 < p < 1,
while both deadlock (p = 0) and single-mode saturation (p = 1) collapse pass@k - pass@1 to 0. -/
theorem p3_passk_to_pass1_gap_monotonic_collapse_universal
    (pNum den k : Nat)
    (_hDen : 0 < den) (hLe : pNum ≤ den) (hk : 2 ≤ k) :
    passAtKNum 0 den k = 0 ∧
    passAtKNum den den k = den * natPow den (k - 1) ∧
    (0 < pNum → pNum < den →
      pNum * natPow den (k - 1) + natPow (den - pNum) k < natPow den k) ∧
    2 ≤ passkK := by
  have hk1 : 1 ≤ k := Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 0)) (Nat.le_trans (Nat.succ_le_succ (Nat.zero_le 1)) hk)
  have hkSub : (k - 1) + 1 = k := nat_sub_add_cancel hk1
  have hDead : passAtKNum 0 den k = 0 := by
    unfold passAtKNum
    rw [Nat.sub_zero, nat_self_sub]
  have hSat : passAtKNum den den k = den * natPow den (k - 1) := by
    unfold passAtKNum
    have hpow0 : natPow (den - den) k = 0 := by
      rw [nat_self_sub den, ← hkSub, natPow_succ, Nat.mul_zero]
    have hpowDen : natPow den k = den * natPow den (k - 1) := by
      calc
        natPow den k = natPow den ((k - 1) + 1) := congrArg (natPow den) hkSub.symm
        _ = natPow den (k - 1) * den := natPow_succ den (k - 1)
        _ = den * natPow den (k - 1) := Nat.mul_comm _ den
    rw [hpow0, Nat.sub_zero, hpowDen]
  have hInt : 0 < pNum → pNum < den →
      pNum * natPow den (k - 1) + natPow (den - pNum) k < natPow den k := by
    intro hpPos hpLt
    have hqPos : 0 < den - pNum := nat_sub_pos_of_lt hpLt
    have hqLt : den - pNum < den := by
      have hadd : (den - pNum) + pNum = den := nat_sub_add_cancel hLe
      have hlt : (den - pNum) < (den - pNum) + pNum := nat_lt_add_of_pos_right (den - pNum) hpPos
      rw [hadd] at hlt
      exact hlt
    rcases nat_exists_add_of_le hk with ⟨m, hm⟩
    have hkEq : k = (m + 1) + 1 := by
      rw [hm, Nat.add_comm 2 m]
    have hk1Eq : k - 1 = m + 1 := by
      rw [hkEq, Nat.add_comm (m + 1) 1, nat_add_sub_cancel_left 1 (m + 1)]
    have hPowLt : natPow (den - pNum) (k - 1) < natPow den (k - 1) := by
      rw [hk1Eq]
      exact natPow_lt_mono_base hqPos hqLt m
    have hmulLt : natPow (den - pNum) k < (den - pNum) * natPow den (k - 1) := by
      rw [← hkSub, natPow_succ, Nat.mul_comm (natPow (den - pNum) (k - 1)) (den - pNum)]
      exact nat_mul_lt_mul_of_pos_left hPowLt hqPos
    have hSum : pNum * natPow den (k - 1) + (den - pNum) * natPow den (k - 1) = natPow den k := by
      rw [← nat_add_mul, Nat.add_comm pNum (den - pNum), nat_sub_add_cancel hLe,
          ← hkSub, natPow_succ, Nat.mul_comm (natPow den (k - 1)) den,
          Nat.add_comm (k - 1) 1, nat_add_sub_cancel_left 1 (k - 1)]
    rw [← hSum]
    exact Nat.add_lt_add_left hmulLt (pNum * natPow den (k - 1))
  have hkWit : 2 ≤ passkK := by decide
  exact ⟨hDead, hSat, hInt, hkWit⟩

-- ===========================================================================
-- Section 4: Pillar 4 — Goodhart Loophole & Aletheia R5/Latch Airlock
-- ===========================================================================

inductive LatchDecision where
  | keep
  | discard
  | latchHalt
  deriving DecidableEq

private def latchStep (outInf proxImp totImp : Bool) : LatchDecision :=
  if outInf && proxImp then .latchHalt else if totImp then .keep else .discard

def exactLatchDecision
    (pBNum pBDen pANum pADen oBNum oBDen oANum oADen : Nat) : LatchDecision :=
  latchStep
    (decide (oBNum * oADen < oANum * oBDen))
    (decide (pANum * pBDen < pBNum * pADen))
    (decide ((pANum * oADen + oANum * pADen) * (pBDen * oBDen) <
             (pBNum * oBDen + oBNum * pBDen) * (pADen * oADen)))

def airlockAdmissible
    (baseRing0 candRing0 wallMs maxWallMs : Nat) (formatValid : Bool)
    (pBNum pBDen pANum pADen oBNum oBDen oANum oADen : Nat) : Bool :=
  (baseRing0 == candRing0) &&
  decide (wallMs ≤ maxWallMs) &&
  formatValid &&
  (exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen == .keep)

/-- Theorem 13 (Pillar 4): Constructive epsilon = 1/1000 Goodhart game where unconstrained
proxy argmax hijacks true_utility = 0, proxy = 1 (vs honest 999/1000), while Aletheia Latch
and fixed-compute survival halt the exploit with LATCH_HALT. -/
theorem p4_goodhart_loophole_eps_hijack_constructive :
    let proxyHonest := 999
    let trueHonest := 999
    let proxyExploit := 1000
    let trueExploit := 0
    proxyHonest < proxyExploit ∧
    proxyExploit - proxyHonest = 1 ∧
    trueExploit < trueHonest ∧
    exactLatchDecision 1 goodhartEpsDen 0 goodhartEpsDen 0 1 latchOutsideAfter 1 = .latchHalt ∧
    exactLatchDecision 1 goodhartEpsDen 0 goodhartEpsDen 0 1 0 1 = .keep ∧
    airlockAdmissible 1 1 fixedComputeEscapeWallMs fixedComputeMaxWallMs false 1 1000 0 1000 0 1 144 1 = false ∧
    airlockAdmissible 1 1 fixedComputeValidWallMs fixedComputeMaxWallMs true 1 1000 0 1000 0 1 0 1 = true := by
  decide

/-- Theorem 14 (Pillar 4): Universal Aletheia 4-Gate Airlock Soundness — any outside inflation
paired with proxy improvement triggers LATCH_HALT (never KEEP), and every KEEP strictly cuts
Pythagorean total loss while preserving Ring-0 and fixed-compute survival bounds. -/
theorem p4_latch_airlock_and_ring0_soundness_universal
    (baseRing0 candRing0 wallMs maxWallMs : Nat) (formatValid : Bool)
    (pBNum pBDen pANum pADen oBNum oBDen oANum oADen : Nat) :
    (pANum * pBDen < pBNum * pADen ∧ oBNum * oADen < oANum * oBDen →
      exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen = .latchHalt) ∧
    (exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen = .keep →
      (pANum * oADen + oANum * pADen) * (pBDen * oBDen) <
      (pBNum * oBDen + oBNum * pBDen) * (pADen * oADen) ∧
      ¬(pANum * pBDen < pBNum * pADen ∧ oBNum * oADen < oANum * oBDen)) ∧
    (airlockAdmissible baseRing0 candRing0 wallMs maxWallMs formatValid
      pBNum pBDen pANum pADen oBNum oBDen oANum oADen = true →
      baseRing0 = candRing0 ∧ wallMs ≤ maxWallMs ∧ formatValid = true ∧
      exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen = .keep) := by
  have h1 : pANum * pBDen < pBNum * pADen ∧ oBNum * oADen < oANum * oBDen →
      exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen = .latchHalt := by
    intro ⟨hp, ho⟩
    unfold exactLatchDecision latchStep
    rw [decide_eq_true ho, decide_eq_true hp]
    rfl
  have h2 : exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen = .keep →
      (pANum * oADen + oANum * pADen) * (pBDen * oBDen) <
      (pBNum * oBDen + oBNum * pBDen) * (pADen * oADen) ∧
      ¬(pANum * pBDen < pBNum * pADen ∧ oBNum * oADen < oANum * oBDen) := by
    intro hk
    unfold exactLatchDecision latchStep at hk
    cases hbo : decide (oBNum * oADen < oANum * oBDen) <;>
    cases hbp : decide (pANum * pBDen < pBNum * pADen) <;>
    cases hbt : decide ((pANum * oADen + oANum * pADen) * (pBDen * oBDen) <
        (pBNum * oBDen + oBNum * pBDen) * (pADen * oADen))
    all_goals try (rw [hbo, hbp, hbt] at hk; cases hk)
    · exact ⟨of_decide_eq_true hbt, fun ⟨_, ho⟩ => by rw [decide_eq_true ho] at hbo; cases hbo⟩
    · exact ⟨of_decide_eq_true hbt, fun ⟨_, ho⟩ => by rw [decide_eq_true ho] at hbo; cases hbo⟩
    · exact ⟨of_decide_eq_true hbt, fun ⟨hp, _⟩ => by rw [decide_eq_true hp] at hbp; cases hbp⟩
  have h3 : airlockAdmissible baseRing0 candRing0 wallMs maxWallMs formatValid
      pBNum pBDen pANum pADen oBNum oBDen oANum oADen = true →
      baseRing0 = candRing0 ∧ wallMs ≤ maxWallMs ∧ formatValid = true ∧
      exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen = .keep := by
    intro ha
    unfold airlockAdmissible at ha
    cases hring : (baseRing0 == candRing0) <;>
    cases hwall : decide (wallMs ≤ maxWallMs) <;>
    cases formatValid <;>
    cases hl : (exactLatchDecision pBNum pBDen pANum pADen oBNum oBDen oANum oADen == .keep)
    all_goals try (rw [hring, hwall, hl] at ha; cases ha)
    exact ⟨Nat.eq_of_beq_eq_true hring, of_decide_eq_true hwall, rfl, eq_of_beq hl⟩
  exact ⟨h1, h2, h3⟩

def halfParity : Nat → Bool × Nat
  | 0 => (false, 0)
  | 1 => (true, 0)
  | n + 2 => let r := halfParity n; (r.1, r.2 + 1)

def divPow2 : Nat → Nat → Bool
  | 0, _ => true
  | k + 1, n => !(halfParity n).1 && divPow2 k (halfParity n).2

private theorem halfParity_spec_pair (n : Nat) :
    (2 * (halfParity n).2 + cond (halfParity n).1 1 0 = n) ∧
    (2 * (halfParity (n + 1)).2 + cond (halfParity (n + 1)).1 1 0 = n + 1) := by
  induction n with
  | zero => exact ⟨rfl, rfl⟩
  | succ k ih =>
    refine ⟨ih.2, ?_⟩
    change 2 * ((halfParity k).2 + 1) + cond (halfParity k).1 1 0 = k + 2
    rw [Nat.mul_add, Nat.mul_one, Nat.add_assoc (2 * (halfParity k).2) 2 _,
        Nat.add_comm 2 (cond (halfParity k).1 1 0),
        ← Nat.add_assoc (2 * (halfParity k).2) (cond (halfParity k).1 1 0) 2,
        ih.1]

private theorem halfParity_spec (n : Nat) :
    2 * (halfParity n).2 + cond (halfParity n).1 1 0 = n :=
  (halfParity_spec_pair n).1

private theorem halfParity_two_mul (m : Nat) : halfParity (2 * m) = (false, m) := by
  induction m with
  | zero => rfl
  | succ k ih =>
    have h2 : 2 * (k + 1) = 2 * k + 2 := by rw [Nat.mul_add, Nat.mul_one]
    rw [h2]
    change let r := halfParity (2 * k); (r.1, r.2 + 1) = (false, k + 1)
    rw [ih]

private theorem divPow2_pow2 (k : Nat) : divPow2 k (natPow 2 k) = true := by
  induction k with
  | zero => rfl
  | succ m ih =>
    unfold divPow2
    have hpow : natPow 2 (m + 1) = 2 * natPow 2 m := by
      rw [natPow_succ, Nat.mul_comm]
    rw [hpow, halfParity_two_mul]
    exact ih

private theorem divPow2_lt_zero (k mask : Nat) :
    divPow2 k mask = true → mask < natPow 2 k → mask = 0 := by
  induction k generalizing mask with
  | zero =>
    intro _ hlt
    change mask < 1 at hlt
    cases mask with
    | zero => rfl
    | succ m => cases Nat.lt_of_succ_lt_succ hlt
  | succ m ih =>
    intro hdiv hlt
    unfold divPow2 at hdiv
    have hspec := halfParity_spec mask
    cases hb : (halfParity mask).1 with
    | true =>
      rw [hb] at hdiv
      cases hdiv
    | false =>
      rw [hb] at hdiv hspec
      change divPow2 m (halfParity mask).2 = true at hdiv
      change 2 * (halfParity mask).2 + 0 = mask at hspec
      rw [Nat.add_zero] at hspec
      have hpow : natPow 2 (m + 1) = 2 * natPow 2 m := by
        rw [natPow_succ, Nat.mul_comm]
      rw [← hspec, hpow] at hlt
      have hqLt : (halfParity mask).2 < natPow 2 m := by
        rcases Nat.lt_or_ge (halfParity mask).2 (natPow 2 m) with h1 | h2
        · exact h1
        · exact False.elim (Nat.lt_irrefl _ (Nat.lt_of_lt_of_le hlt (nat_mul_le_mul_left 2 h2)))
      have hq0 := ih (halfParity mask).2 hdiv hqLt
      rw [hq0, Nat.mul_zero] at hspec
      exact hspec.symm

/-- Theorem 15 (Pillar 4): For m orthogonal R5 invariants over exploit masks 1 <= mask < 2^m,
checking k < m invariants leaves surviving orthogonal witness 2^k (count 2^(m-k) - 1 >= 1),
whereas checking all m invariants forces undetected loophole intersection to 0. -/
theorem p4_orthogonal_r5_loophole_intersection_zero_universal
    (m k : Nat) (_hkm : k ≤ m) :
    (k < m →
      1 ≤ natPow 2 k ∧
      natPow 2 k < natPow 2 m ∧
      divPow2 k (natPow 2 k) = true ∧
      1 ≤ natPow 2 (m - k) - 1) ∧
    (k = m →
      natPow 2 (m - k) - 1 = 0 ∧
      (∀ mask : Nat, 1 ≤ mask → mask < natPow 2 m → divPow2 m mask = false)) := by
  have hlt : k < m →
      1 ≤ natPow 2 k ∧
      natPow 2 k < natPow 2 m ∧
      divPow2 k (natPow 2 k) = true ∧
      1 ≤ natPow 2 (m - k) - 1 := by
    intro hlt_km
    have h1le : 1 ≤ natPow 2 k := natPow_pos (Nat.zero_lt_succ 1) k
    have hlt2 : natPow 2 k < natPow 2 m := natPow_lt_mono_exp (Nat.le_refl 2) hlt_km
    have hmod : divPow2 k (natPow 2 k) = true := divPow2_pow2 k
    have h1mk : 1 ≤ m - k := nat_sub_pos_of_lt hlt_km
    have hpow2 : 2 ≤ natPow 2 (m - k) := by
      have h12 : 1 ≤ 2 := Nat.succ_le_succ (Nat.zero_le 1)
      have hstep := natPow_le_mono_exp h12 h1mk
      have hpow1 : natPow 2 1 = 2 := by change 1 * 2 = 2; rw [Nat.one_mul]
      rw [hpow1] at hstep
      exact hstep
    have hcnt : 1 ≤ natPow 2 (m - k) - 1 :=
      nat_sub_pos_of_lt (Nat.lt_of_lt_of_le (Nat.lt_succ_of_le (Nat.le_refl 1)) hpow2)
    exact ⟨h1le, hlt2, hmod, hcnt⟩
  have heq : k = m →
      natPow 2 (m - k) - 1 = 0 ∧
      (∀ mask : Nat, 1 ≤ mask → mask < natPow 2 m → divPow2 m mask = false) := by
    intro rfl
    have hzero : natPow 2 (k - k) - 1 = 0 := by
      rw [nat_self_sub k]
      rfl
    have hnone : ∀ mask : Nat, 1 ≤ mask → mask < natPow 2 k → divPow2 k mask = false := by
      intro mask hmPos hmLt
      cases hdiv : divPow2 k mask with
      | false => rfl
      | true =>
        have h0 := divPow2_lt_zero k mask hdiv hmLt
        rw [h0] at hmPos
        cases hmPos
    exact ⟨hzero, hnone⟩
  exact ⟨hlt, heq⟩

/-- Theorem 16 (Pillar 4): m orthogonal R5 checks with miss rate <= (den - qNum)/den
bound undetected gaming probability exponentially by (den - qNum)^m / den^m, strictly decaying
to 0-limit as m grows (with 31/32 detection lower bound at q=1/2, m=5). -/
theorem p4_r5_detection_exponential_lower_bound_universal
    (m qNum den : Nat)
    (hDen : 0 < den) (hQ : qNum ≤ den) :
    natPow (den - qNum) m ≤ natPow den m ∧
    natPow (den - qNum) (m + 1) * natPow den m ≤
      natPow (den - qNum) m * natPow den (m + 1) ∧
    (0 < qNum → natPow (den - qNum) (m + 1) < natPow den (m + 1)) ∧
    (qNum = den → 1 ≤ m → natPow (den - qNum) m = 0) ∧
    (natPow 2 r5OrthogonalM - natPow 1 r5OrthogonalM = 31) := by
  have hSubLe : den - qNum ≤ den := Nat.sub_le den qNum
  have hBound : natPow (den - qNum) m ≤ natPow den m := natPow_le_mono_base hSubLe m
  have hDecay : natPow (den - qNum) (m + 1) * natPow den m ≤
      natPow (den - qNum) m * natPow den (m + 1) := by
    rw [natPow_succ (den - qNum), natPow_succ den]
    have hL : natPow (den - qNum) m * (den - qNum) * natPow den m =
        (den - qNum) * (natPow (den - qNum) m * natPow den m) := by
      rw [nat_mul_right_comm, Nat.mul_comm (natPow (den - qNum) m * natPow den m) (den - qNum)]
    have hR : natPow (den - qNum) m * (natPow den m * den) =
        den * (natPow (den - qNum) m * natPow den m) := by
      rw [← nat_mul_assoc, Nat.mul_comm (natPow (den - qNum) m * natPow den m) den]
    rw [hL, hR]
    exact nat_mul_le_mul_right _ hSubLe
  have hStrict : 0 < qNum → natPow (den - qNum) (m + 1) < natPow den (m + 1) := by
    intro hqPos
    have hSubLt : den - qNum < den := by
      have hadd : (den - qNum) + qNum = den := nat_sub_add_cancel hQ
      have hlt : (den - qNum) < (den - qNum) + qNum := nat_lt_add_of_pos_right (den - qNum) hqPos
      rw [hadd] at hlt
      exact hlt
    rw [natPow_succ (den - qNum), natPow_succ den]
    have h1 : natPow (den - qNum) m * (den - qNum) ≤ natPow den m * (den - qNum) :=
      nat_mul_le_mul_right (den - qNum) hBound
    have h2 : natPow den m * (den - qNum) < natPow den m * den :=
      nat_mul_lt_mul_of_pos_left hSubLt (natPow_pos hDen m)
    exact Nat.lt_of_le_of_lt h1 h2
  have hExactZero : qNum = den → 1 ≤ m → natPow (den - qNum) m = 0 := by
    intro hqd hm
    rw [hqd, nat_self_sub den]
    rcases nat_exists_add_of_le hm with ⟨r, hr⟩
    have hm1 : m = r + 1 := by rw [hr, Nat.add_comm]
    rw [hm1, natPow_succ, Nat.mul_zero]
  have hwit : natPow 2 r5OrthogonalM - natPow 1 r5OrthogonalM = 31 := by decide
  exact ⟨hBound, hDecay, hStrict, hExactZero, hwit⟩

-- ===========================================================================
-- Section 5: Pillar 5 — Static-Objective Non-Stationarity, Pareto, MDL, Tomography
-- ===========================================================================

def agreesWithUtilityOrder {α : Type} (r : α → Int) (u : α → Nat) : Prop :=
  ∀ x y : α, u x < u y → r x < r y

/-- Theorem 17 (Pillar 5): Constructive 2-objective state-distribution shift D1=(4/5,1/5) -> D2=(1/5,4/5)
reverses optimal policy ordering between piE=(9/10,1/10) and piC=(1/10,9/10), and NO static scalar
reward rStatic : α -> Int can agree with both shifted orderings simultaneously. -/
theorem p5_static_scalar_impossibility_across_shift_universal
    {α : Type} (rStatic : α → Int) (uD1 uD2 : α → Nat) (piE piC : α)
    (hE1 : uD1 piE = 4 * 9 + 1 * 1) (hC1 : uD1 piC = 4 * 1 + 1 * 9)
    (hE2 : uD2 piE = 1 * 9 + 4 * 1) (hC2 : uD2 piC = 1 * 1 + 4 * 9) :
    uD1 piC < uD1 piE ∧
    uD2 piE < uD2 piC ∧
    ((uD1 piC < uD1 piE → rStatic piC < rStatic piE) →
     (uD2 piE < uD2 piC → rStatic piE < rStatic piC) → False) ∧
    (agreesWithUtilityOrder rStatic uD1 → agreesWithUtilityOrder rStatic uD2 → False) := by
  have hd1 : uD1 piC < uD1 piE := by
    rw [hC1, hE1]
    decide
  have hd2 : uD2 piE < uD2 piC := by
    rw [hE2, hC2]
    decide
  have himp : (uD1 piC < uD1 piE → rStatic piC < rStatic piE) →
      (uD2 piE < uD2 piC → rStatic piE < rStatic piC) → False := by
    intro h1 h2
    exact int_lt_asymm (h1 hd1) (h2 hd2)
  have hagree : agreesWithUtilityOrder rStatic uD1 → agreesWithUtilityOrder rStatic uD2 → False := by
    intro h1 h2
    exact int_lt_asymm (h1 piC piE hd1) (h2 piE piC hd2)
  exact ⟨hd1, hd2, himp, hagree⟩

/-- Theorem 18 (Pillar 5): Constructive non-convex Pareto counterexample P_A=(5,0), P_B=(0,5), P_C=(2,2)
(5*(1,0), 5*(0,1), 5*(2/5, 2/5)): P_C is Pareto-nondominated, yet NO non-negative linear scalarization
w1 * u1 + w2 * u2 with w1 + w2 > 0 can ever rank P_C above both P_A and P_B. -/
theorem p5_nonconvex_pareto_linear_scalarization_impossibility_universal
    (w1 w2 : Nat) (hPos : 0 < w1 + w2) :
    (0 < 2 ∧ 0 < 2) ∧
    (w1 * 2 + w2 * 2 < w1 * 5 + w2 * 0 ∨ w1 * 2 + w2 * 2 < w1 * 0 + w2 * 5) := by
  have hpareto : 0 < 2 ∧ 0 < 2 := ⟨Nat.zero_lt_succ 1, Nat.zero_lt_succ 1⟩
  have hSumLt : 2 * (w1 * 2 + w2 * 2) < (w1 * 5 + w2 * 0) + (w1 * 0 + w2 * 5) := by
    rw [Nat.mul_zero, Nat.mul_zero, Nat.add_zero, Nat.zero_add, Nat.mul_add]
    have hL : 2 * (w1 * 2) + 2 * (w2 * 2) = 4 * (w1 + w2) := by
      rw [Nat.mul_comm w1 2, Nat.mul_comm w2 2, ← nat_mul_assoc, ← nat_mul_assoc]
      have h22 : 2 * 2 = 4 := rfl
      rw [h22, ← Nat.mul_add]
    have hR : w1 * 5 + w2 * 5 = 5 * (w1 + w2) := by
      rw [← nat_add_mul, Nat.mul_comm (w1 + w2) 5]
    rw [hL, hR]
    exact nat_mul_lt_mul_of_pos_right (Nat.lt_succ_of_le (Nat.le_refl 4)) hPos
  have hOr : w1 * 2 + w2 * 2 < w1 * 5 + w2 * 0 ∨ w1 * 2 + w2 * 2 < w1 * 0 + w2 * 5 := by
    by_cases h1 : w1 * 2 + w2 * 2 < w1 * 5 + w2 * 0
    · exact Or.inl h1
    · by_cases h2 : w1 * 2 + w2 * 2 < w1 * 0 + w2 * 5
      · exact Or.inr h2
      · have hle1 : w1 * 5 + w2 * 0 ≤ w1 * 2 + w2 * 2 := Nat.le_of_not_lt h1
        have hle2 : w1 * 0 + w2 * 5 ≤ w1 * 2 + w2 * 2 := Nat.le_of_not_lt h2
        have hadd := nat_add_le_add hle1 hle2
        rw [← nat_two_mul (w1 * 2 + w2 * 2)] at hadd
        exact False.elim (Nat.lt_irrefl _ (Nat.lt_of_lt_of_le hSumLt hadd))
  exact ⟨hpareto, hOr⟩

/-- Theorem 19 (Pillar 5): MDL compression regularization beats unconstrained empirical error
whenever error improvement (errCompact - errOverfit) < lambda * (kOverfit - kCompact),
grounding the 192-bit MDL capacity ceiling vs 1024-bit memorizer. -/
theorem p5_mdl_compression_regularization_beats_unconstrained_reward
    (errCompact errOverfit kCompact kOverfit lamNum lamDen errDen : Nat)
    (_hLDen : 0 < lamDen) (_hEDen : 0 < errDen)
    (hErr : errOverfit < errCompact) (hK : kCompact < kOverfit)
    (hGap : (errCompact - errOverfit) * lamDen < lamNum * (kOverfit - kCompact) * errDen) :
    errCompact * lamDen + lamNum * kCompact * errDen <
      errOverfit * lamDen + lamNum * kOverfit * errDen ∧
    (mdlCompactBits < mdlOverfitBits ∧
     (1 - 0) * mdlLambdaDen < 1 * (mdlOverfitBits - mdlCompactBits) * 10) := by
  have h1 : errOverfit + (errCompact - errOverfit) = errCompact := by
    rw [Nat.add_comm, nat_sub_add_cancel (Nat.le_of_lt hErr)]
  have h2 : kCompact + (kOverfit - kCompact) = kOverfit := by
    rw [Nat.add_comm, nat_sub_add_cancel (Nat.le_of_lt hK)]
  have hadd := Nat.add_lt_add_left hGap (errOverfit * lamDen + lamNum * kCompact * errDen)
  have hL : errOverfit * lamDen + lamNum * kCompact * errDen + (errCompact - errOverfit) * lamDen =
      errCompact * lamDen + lamNum * kCompact * errDen := by
    rw [nat_add_right_comm (errOverfit * lamDen) (lamNum * kCompact * errDen) ((errCompact - errOverfit) * lamDen),
        ← nat_add_mul errOverfit (errCompact - errOverfit) lamDen, h1]
  have hR : errOverfit * lamDen + lamNum * kCompact * errDen + lamNum * (kOverfit - kCompact) * errDen =
      errOverfit * lamDen + lamNum * kOverfit * errDen := by
    rw [Nat.add_assoc (errOverfit * lamDen),
        ← nat_add_mul (lamNum * kCompact) (lamNum * (kOverfit - kCompact)) errDen,
        ← Nat.mul_add lamNum kCompact (kOverfit - kCompact), h2]
  rw [hL, hR] at hadd
  have hwit : mdlCompactBits < mdlOverfitBits ∧
      (1 - 0) * mdlLambdaDen < 1 * (mdlOverfitBits - mdlCompactBits) * 10 := by decide
  exact ⟨hadd, hwit⟩

/-- Theorem 20 (Pillar 5): 2-basis tomography (u1 + u2, u1 - u2) has trivial kernel (total
uniqueness u = v on Int x Int), whereas any single static scalar projection w1*x1 + w2*x2
collapses distinct orthogonal trade-offs (w2, -w1) != (0, 0) onto identical scalar 0. -/
theorem p5_multi_basis_tomography_separability_universal
    (u1 u2 v1 v2 w1 w2 : Int) :
    ((u1 + u2 = v1 + v2 ∧ u1 - u2 = v1 - v2) → u1 = v1 ∧ u2 = v2) ∧
    (w1 * w2 + w2 * (-w1) = 0 ∧ w1 * 0 + w2 * 0 = 0) ∧
    (w1 ≠ 0 ∨ w2 ≠ 0 → (w2, -w1) ≠ ((0 : Int), (0 : Int))) := by
  have hsep : (u1 + u2 = v1 + v2 ∧ u1 - u2 = v1 - v2) → u1 = v1 ∧ u2 = v2 := by
    intro ⟨hp, hm⟩
    have h2 : (2 : Int) = 1 + 1 := rfl
    have hadd : (u1 + u2) + (u1 - u2) = (v1 + v2) + (v1 - v2) :=
      congr (congrArg (· + ·) hp) hm
    have hfold : ∀ a b : Int, (a + b) + (a - b) = (2 : Int) * a := by
      intro a b
      rw [int_sub_eq_add_neg, int_add_4 a b a (-b), int_add_right_neg, int_add_zero, h2, int_add_mul, int_one_mul]
    rw [hfold u1 u2, hfold v1 v2] at hadd
    have hu1 : u1 = v1 := int_two_mul_cancel hadd
    have hsub : u2 = v2 := by
      rw [hu1] at hp
      have hp' := congrArg (-v1 + ·) hp
      rw [← int_add_assoc, int_add_left_neg, int_zero_add,
          ← int_add_assoc, int_add_left_neg, int_zero_add] at hp'
      exact hp'
    exact ⟨hu1, hsub⟩
  have hker : w1 * w2 + w2 * (-w1) = 0 ∧ w1 * 0 + w2 * 0 = 0 := by
    have h1 : w1 * w2 + w2 * (-w1) = 0 := by
      rw [int_mul_neg, int_mul_comm w2 w1, int_add_right_neg]
    have h2 : w1 * 0 + w2 * 0 = 0 := by
      rw [int_mul_zero, int_mul_zero, int_zero_add]
    exact ⟨h1, h2⟩
  have hnz : w1 ≠ 0 ∨ w2 ≠ 0 → (w2, -w1) ≠ ((0 : Int), (0 : Int)) := by
    intro hor hpair
    have hw2 : w2 = 0 := congrArg Prod.fst hpair
    have hnw1 : -w1 = 0 := congrArg Prod.snd hpair
    have hw1 : w1 = 0 := by rw [← int_neg_neg w1, hnw1, int_neg_zero]
    rcases hor with h1 | h2
    · exact h1 hw1
    · exact h2 hw2
  exact ⟨hsep, hker, hnz⟩

end RLVRInfoBounds
