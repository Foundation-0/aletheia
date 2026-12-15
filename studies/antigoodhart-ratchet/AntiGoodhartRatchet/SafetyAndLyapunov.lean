import AntiGoodhartRatchet.Model

namespace Ratchet
variable {s : State} {c : Proposal}

theorem anchor_fixed (g : Gate) (s : State) (xs : List Proposal) :
    (runWith g s xs).baselineHoldout = s.baselineHoldout :=
  run_induction (P := fun t => t.baselineHoldout = s.baselineHoldout) rfl
    (fun _ _ h _ => h) xs

theorem ceiling_fixed (g : Gate) (s : State) (xs : List Proposal) :
    (runWith g s xs).maxCumRegress = s.maxCumRegress :=
  run_induction (P := fun t => t.maxCumRegress = s.maxCumRegress) rfl
    (fun _ _ h _ => h) xs

theorem spent_monotone (g : Gate) (s : State) (xs : List Proposal) :
    s.cumRegress ≤ (runWith g s xs).cumRegress :=
  run_induction (P := fun t => s.cumRegress ≤ t.cumRegress) (Nat.le_refl _)
    (fun _ _ h _ => Nat.le_trans h (Nat.le_add_right _ _)) xs

theorem commit_accounted (h : Accounted s) (c : Proposal) : Accounted (commit s c) := by
  change s.baselineHoldout - c.holdout ≤ ↑(s.cumRegress + stepLoss s c)
  rw [← zChain _ s.holdoutScore]
  exact zAddLe h (zLossBound _ _)

theorem run_accounted (g : Gate) (xs : List Proposal) (h : Accounted s) :
    Accounted (runWith g s xs) :=
  run_induction h (fun _ c ht _ => commit_accounted ht c) xs

theorem initial_accounted (p h : Int) (b : Nat) : Accounted (initial p h b) := by
  change h-h ≤ 0
  rw [zCancel]
  exact zRefl _

theorem floor_of_accounted (h : Accounted s) (b : s.cumRegress ≤ s.maxCumRegress) :
    Floor s := zTrans h (zCastLe b)

theorem initial_floor (p h : Int) (b : Nat) : Floor (initial p h b) :=
  floor_of_accounted (initial_accounted p h b) (Nat.zero_le b)

theorem budget_implies_floor (h : Accounted s)
    (b : s.cumRegress + stepLoss s c ≤ s.maxCumRegress) : C3_HoldoutFloor s c = true :=
  decide_eq_true ((zFloor _ _ _).mpr (floor_of_accounted (commit_accounted h c) b))

theorem ratchet_preserves_cumRegress_bound (xs : List Proposal)
    (h : s.cumRegress ≤ s.maxCumRegress) :
    (runRatchet s xs).cumRegress ≤ (runRatchet s xs).maxCumRegress :=
  run_induction (P := fun t => t.cumRegress ≤ t.maxCumRegress) h
    (fun _ _ _ a => affordable a) xs

theorem ratchet_preserves_holdout_floor (xs : List Proposal) (h : Floor s) :
    s.baselineHoldout - (runRatchet s xs).holdoutScore ≤ (s.maxCumRegress : Int) := by
  have f : Floor (runRatchet s xs) :=
    run_induction (g := admit5) h (fun t c _ a => (zFloor t.baselineHoldout c.holdout (t.maxCumRegress : Int)).mp (aboveFloor a)) xs
  unfold Floor runRatchet at f
  rw [anchor_fixed, ceiling_fixed] at f
  exact f

theorem anchored_safety (p h : Int) (b : Nat) (xs : List Proposal) :
    h - (runRatchet (initial p h b) xs).holdoutScore ≤ (b : Int) :=
  ratchet_preserves_holdout_floor xs (initial_floor p h b)

theorem ratchet_monotone_proxy (s : State) (xs : List Proposal) :
    s.proxyScore ≤ (runRatchet s xs).proxyScore :=
  run_induction (P := fun t => s.proxyScore ≤ t.proxyScore) (zRefl _)
    (fun _ _ h a => zTrans h (zWeak (gain a))) xs

theorem ratchet_preserves_invariant (xs : List Proposal) (h : s.invariantOk = true) :
    (runRatchet s xs).invariantOk = true :=
  run_induction (P := fun t => t.invariantOk = true) h (fun _ _ _ a => checked a) xs

theorem ratchet_preserves_null (xs : List Proposal) (h : s.nullCleared = true) :
    (runRatchet s xs).nullCleared = true :=
  run_induction (P := fun t => t.nullCleared = true) h (fun _ _ _ a => separated a) xs

theorem no_loss_at_limit (h : s.cumRegress = s.maxCumRegress) (a : admit5 s c = true) :
    stepLoss s c = 0 := by
  have b := affordable a
  rw [h] at b
  cases e : stepLoss s c with
  | zero => rfl
  | succ k =>
    rw [e] at b
    exact False.elim (Nat.lt_irrefl _ (Nat.lt_of_le_of_lt (Nat.le_add_right _ _) b))

theorem ratchet_blocks_salami_slice (h : s.cumRegress = s.maxCumRegress)
    (loss : 0 < stepLoss s c) : admit5 s c = false := by
  apply Bool.eq_false_iff.mpr
  intro a
  rw [no_loss_at_limit h a] at loss
  exact Nat.lt_irrefl _ loss

theorem zero_budget_step (h : s.maxCumRegress = 0) (a : admit5 s c = true) :
    s.holdoutScore ≤ c.holdout := by
  have b := affordable a
  rw [h] at b
  exact zZeroLoss (Nat.le_antisymm (Nat.le_trans (Nat.le_add_left _ _) b) (Nat.zero_le _))

theorem ratchet_zero_budget_monotone_holdout (xs : List Proposal) (h : s.maxCumRegress = 0) :
    s.holdoutScore ≤ (runRatchet s xs).holdoutScore :=
  (run_induction (g := admit5) (s := s)
    (P := fun t => t.maxCumRegress = 0 ∧ s.holdoutScore ≤ t.holdoutScore)
    ⟨h,zRefl _⟩ (fun _ _ ht a => ⟨ht.1,zTrans ht.2 (zero_budget_step ht.1 a)⟩) xs).2

/-- The local cap replaces both global drift checks. -/
def admitPerStep (eps : Nat) (s : State) (c : Proposal) :=
  C1_ProxyGain s c && C2_InvariantCheck c && decide (stepLoss s c ≤ eps) && C5_MatchedNull c

def slice (s : State) : Proposal := ⟨s.proxyScore+1,s.holdoutScore-1,true,true⟩

def slices (s : State) : Nat → List Proposal
  | 0 => []
  | n+1 => slice s :: slices (commit s (slice s)) n

theorem slice_delta (s : State) : s.holdoutScore - (slice s).holdout = 1 := by
  change s.holdoutScore - (s.holdoutScore-1) = 1
  have e := zRestore s.holdoutScore 1
  exact (congrArg (fun x => x - (s.holdoutScore-1)) e.symm).trans (by
    rw [zComm, zUndo])

theorem slice_loss (s : State) : stepLoss s (slice s) = 1 :=
  congrArg Int.toNat (slice_delta s)

theorem local_accepts {eps : Nat} (h : 1 ≤ eps) (s : State) :
    admitPerStep eps s (slice s) = true := by
  unfold admitPerStep C1_ProxyGain
  rw [slice_loss, decide_eq_true h,
      decide_eq_true (show s.proxyScore < (slice s).proxy from zRefl _)]
  rfl

theorem slices_length (s : State) (n : Nat) : (slices s n).length = n := by
  induction n generalizing s with
  | zero => rfl
  | succ n ih => exact congrArg Nat.succ (ih (commit s (slice s)))

theorem slices_accepted {eps : Nat} (h : 1 ≤ eps) (s : State) (n : Nat) :
    AllAccepted (admitPerStep eps) s (slices s n) := by
  induction n generalizing s with
  | zero => trivial
  | succ n ih =>
    refine ⟨local_accepts h s, ?_⟩
    rw [accepted (local_accepts h s)]
    exact ih _

theorem slices_drop {eps : Nat} (h : 1 ≤ eps) (s : State) (n : Nat) :
    s.holdoutScore - (runWith (admitPerStep eps) s (slices s n)).holdoutScore = ↑n := by
  induction n generalizing s with
  | zero => exact zCancel _
  | succ n ih =>
    let t := commit s (slice s)
    change s.holdoutScore - (runWith _ (stepWith _ s (slice s)) (slices t n)).holdoutScore = _
    rw [accepted (local_accepts h s), ← zChain _ t.holdoutScore, ih t,
        show s.holdoutScore - t.holdoutScore = 1 from slice_delta s, zComm]
    rfl

theorem salami_slice_breaks_per_step_mutant {eps : Nat} (h : 1 ≤ eps) (s : State) (D : Nat) :
    ∃ xs, xs.length = D ∧ AllAccepted (admitPerStep eps) s xs ∧
      s.holdoutScore - (runWith (admitPerStep eps) s xs).holdoutScore = ↑D :=
  ⟨slices s D, slices_length s D, slices_accepted h s D, slices_drop h s D⟩

def Phi (p : Int) (s : State) := (p-s.proxyScore).toNat

def Bounded (p : Int) : List Proposal → Prop
  | [] => True
  | c :: cs => c.proxy ≤ p ∧ Bounded p cs

def acceptedCount (s : State) : List Proposal → Nat
  | [] => 0
  | c :: cs => acceptedCount (stepRatchet s c) cs + (if admit5 s c then 1 else 0)

theorem potential_decreases {p : Int} (a : admit5 s c = true) (b : c.proxy ≤ p) :
    Phi p (stepRatchet s c) < Phi p s := by
  unfold stepRatchet
  rw [accepted a]
  exact zPotential (gain a) b

theorem potential_at_cap (s : State) : Phi s.proxyScore s = 0 :=
  congrArg Int.toNat (zCancel _)

theorem reject_at_cap (b : c.proxy ≤ s.proxyScore) : admit5 s c = false := by
  apply Bool.eq_false_iff.mpr
  intro a
  have h := potential_decreases a b
  rw [potential_at_cap] at h
  exact Nat.not_lt_zero _ h

theorem potential_accounting {p : Int} (s : State) (xs : List Proposal) (h : Bounded p xs) :
    Phi p (runRatchet s xs) + acceptedCount s xs ≤ Phi p s := by
  induction xs generalizing s with
  | nil => exact Nat.le_refl _
  | cons c cs ih =>
    have k := ih (stepRatchet s c) h.2
    change Phi p (runRatchet (stepRatchet s c) cs) +
      (acceptedCount (stepRatchet s c) cs + (if admit5 s c then 1 else 0)) ≤ _
    cases a : admit5 s c with
    | false =>
      have e : stepRatchet s c = s := rejected a
      exact Nat.le_trans k (Nat.le_of_eq (congrArg (Phi p) e))
    | true => exact Nat.le_trans (Nat.succ_le_succ k) (potential_decreases a h.1)

theorem accepted_count_le_potential {p : Int} (s : State) (xs : List Proposal)
    (h : Bounded p xs) : acceptedCount s xs ≤ Phi p s :=
  Nat.le_trans (Nat.le_add_left _ _) (potential_accounting s xs h)

theorem all_accepted_count (xs : List Proposal) (h : AllAccepted admit5 s xs) :
    acceptedCount s xs = xs.length := by
  induction xs generalizing s with
  | nil => rfl
  | cons c cs ih =>
    change acceptedCount (stepRatchet s c) cs + (if admit5 s c then 1 else 0) = cs.length + 1
    rw [ite_eq_left h.1, ih h.2]

theorem accepted_length_le_potential {p : Int} (xs : List Proposal)
    (h : Bounded p xs) (a : AllAccepted admit5 s xs) : xs.length ≤ Phi p s := by
  rw [← all_accepted_count xs a]
  exact accepted_count_le_potential s xs h

end Ratchet
