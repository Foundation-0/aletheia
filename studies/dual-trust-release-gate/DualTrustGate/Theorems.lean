import DualTrustGate.Policy

/-!
# Properties of the decision function

Proofs use case analysis, structural induction and rewriting with equations
only. Rewriting with an `Iff` would invoke `propext`, so every `Iff` here is
assembled by hand.
-/

namespace DualTrustGate

/-! ## Small helpers -/

theorem and_true_split {a b : Bool} (h : (a && b) = true) : a = true ∧ b = true := by
  cases a <;> cases b <;> first | exact ⟨rfl, rfl⟩ | (cases h <;> done)

theorem nat_beq_refl : ∀ n : Nat, Nat.beq n n = true
  | 0 => rfl
  | n + 1 => nat_beq_refl n

theorem nat_eq_of_beq : ∀ a b : Nat, Nat.beq a b = true → a = b
  | 0, 0, _ => rfl
  | 0, _ + 1, h => (nomatch h)
  | _ + 1, 0, h => (nomatch h)
  | a + 1, b + 1, h => congrArg Nat.succ (nat_eq_of_beq a b h)

theorem iff_and {a b c d : Prop} (h₁ : a ↔ c) (h₂ : b ↔ d) : (a ∧ b) ↔ (c ∧ d) :=
  ⟨fun ⟨x, y⟩ => ⟨h₁.mp x, h₂.mp y⟩, fun ⟨x, y⟩ => ⟨h₁.mpr x, h₂.mpr y⟩⟩

theorem iff_or {a b c d : Prop} (h₁ : a ↔ c) (h₂ : b ↔ d) : (a ∨ b) ↔ (c ∨ d) :=
  ⟨fun h => h.elim (fun x => Or.inl (h₁.mp x)) (fun y => Or.inr (h₂.mp y)),
   fun h => h.elim (fun x => Or.inl (h₁.mpr x)) (fun y => Or.inr (h₂.mpr y))⟩

theorem allB_true_iff {α : Type} (f : α → Bool) (l : List α) :
    allB f l = true ↔ ∀ x, x ∈ l → f x = true := by
  induction l with
  | nil => exact ⟨fun _ _ hx => (nomatch hx), fun _ => rfl⟩
  | cons y ys ih =>
    constructor
    · intro h x hx
      have ⟨hy, hys⟩ := and_true_split h
      cases hx with
      | head => exact hy
      | tail _ hm => exact ih.mp hys x hm
    · intro h
      show (f y && allB f ys) = true
      rw [h y (List.Mem.head ys), ih.mpr (fun x hx => h x (List.Mem.tail y hx))]
      rfl

theorem allB_false_iff {α : Type} (f : α → Bool) (l : List α) :
    allB f l = false ↔ ∃ x, x ∈ l ∧ f x = false := by
  induction l with
  | nil => exact ⟨fun h => Bool.noConfusion h, fun ⟨_, hx, _⟩ => (nomatch hx)⟩
  | cons y ys ih =>
    constructor
    · intro h
      cases hy : f y with
      | false => exact ⟨y, List.Mem.head ys, hy⟩
      | true =>
        have h' : (f y && allB f ys) = false := h
        rw [hy] at h'
        have ⟨x, hx, hfx⟩ := ih.mp h'
        exact ⟨x, List.Mem.tail y hx, hfx⟩
    · intro ⟨x, hx, hfx⟩
      show (f y && allB f ys) = false
      cases hfy : f y with
      | false => rfl
      | true =>
        cases hx with
        | head => rw [hfy] at hfx; exact (nomatch hfx)
        | tail _ hm => exact ih.mpr ⟨x, hm, hfx⟩

theorem allB_mono {α : Type} {f g : α → Bool} (h : ∀ x, g x = true → f x = true)
    (l : List α) (hg : allB g l = true) : allB f l = true :=
  (allB_true_iff f l).mpr (fun x hx => h x ((allB_true_iff g l).mp hg x hx))

theorem allB_cons_true {α : Type} {f : α → Bool} {a : α} {l : List α}
    (h : allB f (a :: l) = true) : allB f l = true :=
  (and_true_split h).2

theorem failed_ne_passed : Outcome.failed ≠ Outcome.passed := fun h => (nomatch h)
theorem inconclusive_ne_passed : Outcome.inconclusive ≠ Outcome.passed := fun h => (nomatch h)
theorem passed_ne_failed : Outcome.passed ≠ Outcome.failed := fun h => (nomatch h)
theorem inconclusive_ne_failed : Outcome.inconclusive ≠ Outcome.failed := fun h => (nomatch h)

/-! ## The meet of outcomes -/

namespace Outcome

theorem combine_comm (a b : Outcome) : a.combine b = b.combine a := by
  cases a <;> cases b <;> rfl

theorem combine_assoc (a b c : Outcome) :
    (a.combine b).combine c = a.combine (b.combine c) := by
  cases a <;> cases b <;> cases c <;> rfl

theorem combine_idem (a : Outcome) : a.combine a = a := by
  cases a <;> rfl

/-- `passed` is the identity. -/
theorem passed_combine (a : Outcome) : passed.combine a = a := by
  cases a <;> rfl

theorem combine_passed (a : Outcome) : a.combine passed = a := by
  cases a <;> rfl

/-- `failed` is absorbing. -/
theorem failed_combine (a : Outcome) : failed.combine a = failed := by
  cases a <;> rfl

theorem combine_failed (a : Outcome) : a.combine failed = failed := by
  cases a <;> rfl

theorem combine_eq_passed {a b : Outcome} :
    a.combine b = passed ↔ a = passed ∧ b = passed := by
  constructor
  · intro h
    cases a <;> cases b <;> first | exact ⟨rfl, rfl⟩ | (cases h <;> done)
  · intro ⟨h₁, h₂⟩
    rw [h₁, h₂]
    rfl

theorem combine_eq_failed {a b : Outcome} :
    a.combine b = failed ↔ a = failed ∨ b = failed := by
  constructor
  · intro h
    cases a <;> cases b <;> first | exact Or.inl rfl | exact Or.inr rfl | (cases h <;> done)
  · intro h
    cases h with
    | inl h => rw [h]; rfl
    | inr h => rw [h, combine_failed]

theorem le_refl (a : Outcome) : a.le a = true := by
  cases a <;> rfl

theorem le_trans {a b c : Outcome} (h₁ : a.le b = true) (h₂ : b.le c = true) :
    a.le c = true := by
  cases a <;> cases b <;> cases c <;> first | rfl | (cases h₁ <;> done) | (cases h₂ <;> done)

theorem le_antisymm {a b : Outcome} (h₁ : a.le b = true) (h₂ : b.le a = true) : a = b := by
  cases a <;> cases b <;> first | rfl | (cases h₁ <;> done) | (cases h₂ <;> done)

theorem le_total (a b : Outcome) : a.le b = true ∨ b.le a = true := by
  cases a <;> cases b <;> first | exact Or.inl rfl | exact Or.inr rfl

/-- `passed` is the least severe outcome. -/
theorem passed_le (a : Outcome) : passed.le a = true := rfl

/-- `failed` is the most severe outcome. -/
theorem le_failed (a : Outcome) : a.le failed = true := by
  cases a <;> rfl

theorem eq_passed_of_le {a : Outcome} (h : a.le passed = true) : a = passed := by
  cases a <;> first | rfl | (cases h <;> done)

theorem eq_failed_of_le {a : Outcome} (h : failed.le a = true) : a = failed := by
  cases a <;> first | rfl | (cases h <;> done)

theorem le_combine_left (a b : Outcome) : a.le (a.combine b) = true := by
  cases a <;> cases b <;> rfl

theorem le_combine_right (a b : Outcome) : b.le (a.combine b) = true := by
  cases a <;> cases b <;> rfl

/-- The meet is the least severe outcome at least as severe as both. -/
theorem combine_le {a b c : Outcome} (h₁ : a.le c = true) (h₂ : b.le c = true) :
    (a.combine b).le c = true := by
  cases a <;> cases b <;> cases c <;> first | rfl | (cases h₁ <;> done) | (cases h₂ <;> done)

theorem combine_mono {a a' b b' : Outcome} (h₁ : a.le a' = true) (h₂ : b.le b' = true) :
    (a.combine b).le (a'.combine b') = true := by
  cases a <;> cases a' <;> cases b <;> cases b' <;> first | rfl | (cases h₁ <;> done) | (cases h₂ <;> done)

end Outcome

open Outcome

/-! ## Gate characterisations -/

theorem ledgerGate_passed (c k : Bool) : ledgerGate c k = .passed ↔ c = true ∧ k = true := by
  cases c <;> cases k <;>
    first
    | exact ⟨fun _ => ⟨rfl, rfl⟩, fun _ => rfl⟩
    | exact ⟨fun h => (nomatch h), fun ⟨h₁, h₂⟩ => by first | (cases h₁ <;> done) | (cases h₂ <;> done)⟩

theorem ledgerGate_failed (c k : Bool) : ledgerGate c k = .failed ↔ c = false := by
  cases c <;> cases k <;>
    first
    | exact ⟨fun _ => rfl, fun _ => rfl⟩
    | exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩

theorem ledgerGate_mono {c₁ c₂ : Bool} (k : Bool) (h : c₂ = true → c₁ = true) :
    (ledgerGate c₁ k).le (ledgerGate c₂ k) = true := by
  cases c₁ <;> cases c₂ <;> cases k <;> first | rfl | exact (nomatch h rfl)

theorem buildGate_passed (p : ReleaseProfile) (e : Evidence) :
    buildGate p e = .passed ↔
      (e.build = .clean ∨
        (e.build = .timeoutOom ∧ e.replay = .accepted .exportedView ∧
          p.exportedFallback = true)) := by
  obtain ⟨build, _, _, _, _, _, _, _, replay, _⟩ := e
  obtain ⟨_, _, _, fb⟩ := p
  cases build with
  | clean => exact ⟨fun _ => Or.inl rfl, fun _ => rfl⟩
  | buildError =>
    exact ⟨fun h => (nomatch h), fun h => h.elim (fun h => (nomatch h)) (fun ⟨h, _⟩ => (nomatch h))⟩
  | timeoutOom =>
    cases replay with
    | notRun =>
      exact ⟨fun h => (nomatch h),
        fun h => h.elim (fun h => (nomatch h)) (fun ⟨_, h, _⟩ => (nomatch h))⟩
    | rejected v =>
      exact ⟨fun h => (nomatch h),
        fun h => h.elim (fun h => (nomatch h)) (fun ⟨_, h, _⟩ => (nomatch h))⟩
    | accepted v =>
      cases v with
      | privateView =>
        exact ⟨fun h => (nomatch h),
          fun h => h.elim (fun h => (nomatch h)) (fun ⟨_, h, _⟩ => (nomatch h))⟩
      | exportedView =>
        cases fb with
        | false =>
          exact ⟨fun h => (nomatch h),
            fun h => h.elim (fun h => (nomatch h)) (fun ⟨_, _, h⟩ => (nomatch h))⟩
        | true => exact ⟨fun _ => Or.inr ⟨rfl, rfl, rfl⟩, fun _ => rfl⟩

theorem buildGate_failed (p : ReleaseProfile) (e : Evidence) :
    buildGate p e = .failed ↔ e.build = .buildError := by
  obtain ⟨build, _, _, _, _, _, _, _, replay, _⟩ := e
  obtain ⟨_, _, _, fb⟩ := p
  cases build with
  | clean => exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩
  | buildError => exact ⟨fun _ => rfl, fun _ => rfl⟩
  | timeoutOom =>
    refine ⟨fun h => ?_, fun h => (nomatch h)⟩
    cases replay with
    | notRun => exact (nomatch h)
    | rejected v => exact (nomatch h)
    | accepted v =>
      cases v with
      | privateView => exact (nomatch h)
      | exportedView => cases fb <;> exact (nomatch h)

theorem axiomGate_passed (p : ReleaseProfile) (e : Evidence) :
    axiomGate p e = .passed ↔
      (e.axiomAuditComplete = true ∧
        ∀ a, a ∈ e.axiomLedger → p.axiomPolicy.permits a = true) :=
  ⟨fun h =>
    have ⟨h₁, h₂⟩ := (ledgerGate_passed _ _).mp h
    ⟨h₂, (allB_true_iff _ _).mp h₁⟩,
   fun ⟨h₂, h₁⟩ => (ledgerGate_passed _ _).mpr ⟨(allB_true_iff _ _).mpr h₁, h₂⟩⟩

theorem axiomGate_failed (p : ReleaseProfile) (e : Evidence) :
    axiomGate p e = .failed ↔
      ∃ a, a ∈ e.axiomLedger ∧ p.axiomPolicy.permits a = false :=
  Iff.trans (ledgerGate_failed _ _) (allB_false_iff _ _)

theorem boundaryGate_passed (p : ReleaseProfile) (e : Evidence) :
    boundaryGate p e = .passed ↔
      (e.boundaryScanComplete = true ∧
        ∀ b, b ∈ e.boundaryLedger → p.exec.admits b = true) :=
  ⟨fun h =>
    have ⟨h₁, h₂⟩ := (ledgerGate_passed _ _).mp h
    ⟨h₂, (allB_true_iff _ _).mp h₁⟩,
   fun ⟨h₂, h₁⟩ => (ledgerGate_passed _ _).mpr ⟨(allB_true_iff _ _).mpr h₁, h₂⟩⟩

theorem boundaryGate_failed (p : ReleaseProfile) (e : Evidence) :
    boundaryGate p e = .failed ↔
      ∃ b, b ∈ e.boundaryLedger ∧ p.exec.admits b = false :=
  Iff.trans (ledgerGate_failed _ _) (allB_false_iff _ _)

theorem initGate_passed (e : Evidence) : initGate e = .passed ↔ e.initScan = .clean := by
  obtain ⟨_, _, _, _, _, s, _, _, _, _⟩ := e
  cases s with
  | clean => exact ⟨fun _ => rfl, fun _ => rfl⟩
  | notRun => exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩
  | hookFound => exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩

theorem initGate_failed (e : Evidence) : initGate e = .failed ↔ e.initScan = .hookFound := by
  obtain ⟨_, _, _, _, _, s, _, _, _, _⟩ := e
  cases s with
  | hookFound => exact ⟨fun _ => rfl, fun _ => rfl⟩
  | notRun => exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩
  | clean => exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩

theorem digestGate_passed (e : Evidence) :
    digestGate e = .passed ↔ ∃ d, e.preSpecDigest = some d ∧ e.postSpecDigest = some d := by
  obtain ⟨_, _, _, _, _, _, pre, post, _, _⟩ := e
  cases pre with
  | none => exact ⟨fun h => (nomatch h), fun ⟨_, h, _⟩ => (nomatch h)⟩
  | some a =>
    cases post with
    | none => exact ⟨fun h => (nomatch h), fun ⟨_, _, h⟩ => (nomatch h)⟩
    | some b =>
      cases hab : Nat.beq a b with
      | true =>
        have hab' := nat_eq_of_beq a b hab
        refine ⟨fun _ => ⟨a, rfl, ?_⟩, fun _ => ?_⟩
        · rw [hab']
        · show cond (Nat.beq a b) Outcome.passed Outcome.failed = Outcome.passed
          rw [hab]; rfl
      | false =>
        refine ⟨fun h => ?_, fun ⟨d, h₁, h₂⟩ => ?_⟩
        · have h' : cond (Nat.beq a b) Outcome.passed Outcome.failed = Outcome.passed := h
          rw [hab] at h'
          exact (nomatch h')
        · cases h₁; cases h₂
          rw [nat_beq_refl] at hab
          exact (nomatch hab)

theorem digestGate_failed (e : Evidence) :
    digestGate e = .failed ↔
      ∃ a b, e.preSpecDigest = some a ∧ e.postSpecDigest = some b ∧ a ≠ b := by
  obtain ⟨_, _, _, _, _, _, pre, post, _, _⟩ := e
  cases pre with
  | none => exact ⟨fun h => (nomatch h), fun ⟨_, _, h, _⟩ => (nomatch h)⟩
  | some a =>
    cases post with
    | none => exact ⟨fun h => (nomatch h), fun ⟨_, _, _, h, _⟩ => (nomatch h)⟩
    | some b =>
      cases hab : Nat.beq a b with
      | true =>
        have hab' := nat_eq_of_beq a b hab
        refine ⟨fun h => ?_, fun ⟨x, y, h₁, h₂, hne⟩ => ?_⟩
        · have h' : cond (Nat.beq a b) Outcome.passed Outcome.failed = Outcome.failed := h
          rw [hab] at h'
          exact (nomatch h')
        · cases h₁; cases h₂
          exact absurd hab' hne
      | false =>
        refine ⟨fun _ => ⟨a, b, rfl, rfl, fun hab' => ?_⟩, fun _ => ?_⟩
        · rw [hab', nat_beq_refl] at hab
          exact (nomatch hab)
        · show cond (Nat.beq a b) Outcome.passed Outcome.failed = Outcome.failed
          rw [hab]; rfl

theorem replayGate_passed (p : ReleaseProfile) (e : Evidence) :
    replayGate p e = .passed ↔ ∃ v, e.replay = .accepted v ∧ viewAdmissible p v = true := by
  obtain ⟨_, _, _, _, _, _, _, _, replay, _⟩ := e
  obtain ⟨_, _, _, fb⟩ := p
  cases replay with
  | notRun => exact ⟨fun h => (nomatch h), fun ⟨_, h, _⟩ => (nomatch h)⟩
  | rejected v => exact ⟨fun h => (nomatch h), fun ⟨_, h, _⟩ => (nomatch h)⟩
  | accepted v =>
    cases v with
    | privateView => exact ⟨fun _ => ⟨.privateView, rfl, rfl⟩, fun _ => rfl⟩
    | exportedView =>
      cases fb with
      | true => exact ⟨fun _ => ⟨.exportedView, rfl, rfl⟩, fun _ => rfl⟩
      | false =>
        refine ⟨fun h => (nomatch h), fun ⟨w, h₁, h₂⟩ => ?_⟩
        cases h₁
        exact nomatch h₂

theorem replayGate_failed (p : ReleaseProfile) (e : Evidence) :
    replayGate p e = .failed ↔ ∃ v, e.replay = .rejected v := by
  obtain ⟨_, _, _, _, _, _, _, _, replay, _⟩ := e
  obtain ⟨_, _, _, fb⟩ := p
  cases replay with
  | notRun => exact ⟨fun h => (nomatch h), fun ⟨_, h⟩ => (nomatch h)⟩
  | rejected v => exact ⟨fun _ => ⟨v, rfl⟩, fun _ => rfl⟩
  | accepted v =>
    refine ⟨fun h => ?_, fun ⟨_, h⟩ => (nomatch h)⟩
    cases v with
    | privateView => exact (nomatch h)
    | exportedView => cases fb <;> exact (nomatch h)

theorem checkGate_passed (r : Bool) (s : CheckStatus) :
    checkGate r s = .passed ↔ (s = .ok ∨ (s = .missing ∧ r = false)) := by
  cases r <;> cases s <;>
    first
    | exact ⟨fun _ => Or.inl rfl, fun _ => rfl⟩
    | exact ⟨fun _ => Or.inr ⟨rfl, rfl⟩, fun _ => rfl⟩
    | exact ⟨fun h => (nomatch h),
        fun h => h.elim (fun h => (nomatch h)) (fun ⟨h₁, h₂⟩ => by first | (cases h₁ <;> done) | (cases h₂ <;> done))⟩

theorem checkGate_failed (r : Bool) (s : CheckStatus) :
    checkGate r s = .failed ↔ s = .bad := by
  cases r <;> cases s <;>
    first
    | exact ⟨fun _ => rfl, fun _ => rfl⟩
    | exact ⟨fun h => (nomatch h), fun h => (nomatch h)⟩

theorem checkGate_mono {r₁ r₂ : Bool} (s : CheckStatus) (h : r₁ = true → r₂ = true) :
    (checkGate r₁ s).le (checkGate r₂ s) = true := by
  cases r₁ <;> cases r₂ <;> cases s <;> first | rfl | exact (nomatch h rfl)

theorem checksGate_passed (p : ReleaseProfile) (e : Evidence) :
    checksGate p e = .passed ↔
      ∀ c, e.checks.get c = .ok ∨ (e.checks.get c = .missing ∧ p.required.req c = false) := by
  constructor
  · intro h c
    have ⟨h₁, h'⟩ := combine_eq_passed.mp h
    have ⟨h₂, h''⟩ := combine_eq_passed.mp h'
    have ⟨h₃, h₄⟩ := combine_eq_passed.mp h''
    cases c with
    | freshChecker => exact (checkGate_passed _ _).mp h₁
    | independentKernel => exact (checkGate_passed _ _).mp h₂
    | lintClean => exact (checkGate_passed _ _).mp h₃
    | reproducibleBuild => exact (checkGate_passed _ _).mp h₄
  · intro h
    exact combine_eq_passed.mpr ⟨(checkGate_passed _ _).mpr (h .freshChecker),
      combine_eq_passed.mpr ⟨(checkGate_passed _ _).mpr (h .independentKernel),
        combine_eq_passed.mpr ⟨(checkGate_passed _ _).mpr (h .lintClean),
          (checkGate_passed _ _).mpr (h .reproducibleBuild)⟩⟩⟩

theorem checksGate_failed (p : ReleaseProfile) (e : Evidence) :
    checksGate p e = .failed ↔ ∃ c, e.checks.get c = .bad := by
  constructor
  · intro h
    cases combine_eq_failed.mp h with
    | inl h => exact ⟨.freshChecker, (checkGate_failed _ _).mp h⟩
    | inr h =>
      cases combine_eq_failed.mp h with
      | inl h => exact ⟨.independentKernel, (checkGate_failed _ _).mp h⟩
      | inr h =>
        cases combine_eq_failed.mp h with
        | inl h => exact ⟨.lintClean, (checkGate_failed _ _).mp h⟩
        | inr h => exact ⟨.reproducibleBuild, (checkGate_failed _ _).mp h⟩
  · intro ⟨c, hc⟩
    cases c with
    | freshChecker => exact combine_eq_failed.mpr (Or.inl ((checkGate_failed _ _).mpr hc))
    | independentKernel =>
      exact combine_eq_failed.mpr (Or.inr (combine_eq_failed.mpr
        (Or.inl ((checkGate_failed _ _).mpr hc))))
    | lintClean =>
      exact combine_eq_failed.mpr (Or.inr (combine_eq_failed.mpr (Or.inr
        (combine_eq_failed.mpr (Or.inl ((checkGate_failed _ _).mpr hc))))))
    | reproducibleBuild =>
      exact combine_eq_failed.mpr (Or.inr (combine_eq_failed.mpr (Or.inr
        (combine_eq_failed.mpr (Or.inr ((checkGate_failed _ _).mpr hc))))))

/-! ## Soundness: exact characterisations of `passed` and `failed` -/

/-- An artefact passes exactly when the build is clean (or an approved
exported-view fallback completed), both ledgers are complete and contain only
tolerated entries, the import-time scan is clean, both spec digests are present
and equal, an admissible replay accepted the proof, and every independent check
is either `ok` or missing and not required. -/
theorem passed_iff (p : ReleaseProfile) (e : Evidence) :
    decide p e = .passed ↔
      (e.build = .clean ∨
        (e.build = .timeoutOom ∧ e.replay = .accepted .exportedView ∧
          p.exportedFallback = true)) ∧
      (e.axiomAuditComplete = true ∧
        ∀ a, a ∈ e.axiomLedger → p.axiomPolicy.permits a = true) ∧
      (e.boundaryScanComplete = true ∧
        ∀ b, b ∈ e.boundaryLedger → p.exec.admits b = true) ∧
      e.initScan = .clean ∧
      (∃ d, e.preSpecDigest = some d ∧ e.postSpecDigest = some d) ∧
      (∃ v, e.replay = .accepted v ∧ viewAdmissible p v = true) ∧
      (∀ c, e.checks.get c = .ok ∨ (e.checks.get c = .missing ∧ p.required.req c = false)) :=
  Iff.trans combine_eq_passed <| iff_and (buildGate_passed p e) <|
  Iff.trans combine_eq_passed <| iff_and (axiomGate_passed p e) <|
  Iff.trans combine_eq_passed <| iff_and (boundaryGate_passed p e) <|
  Iff.trans combine_eq_passed <| iff_and (initGate_passed e) <|
  Iff.trans combine_eq_passed <| iff_and (digestGate_passed e) <|
  Iff.trans combine_eq_passed <| iff_and (replayGate_passed p e) (checksGate_passed p e)

/-- An artefact fails exactly when some observation is a violation. Absent
evidence never produces `failed`, and the exported-view fallback flag does not
appear on the right-hand side. -/
theorem failed_iff (p : ReleaseProfile) (e : Evidence) :
    decide p e = .failed ↔
      e.build = .buildError ∨
      (∃ a, a ∈ e.axiomLedger ∧ p.axiomPolicy.permits a = false) ∨
      (∃ b, b ∈ e.boundaryLedger ∧ p.exec.admits b = false) ∨
      e.initScan = .hookFound ∨
      (∃ a b, e.preSpecDigest = some a ∧ e.postSpecDigest = some b ∧ a ≠ b) ∨
      (∃ v, e.replay = .rejected v) ∨
      (∃ c, e.checks.get c = .bad) :=
  Iff.trans combine_eq_failed <| iff_or (buildGate_failed p e) <|
  Iff.trans combine_eq_failed <| iff_or (axiomGate_failed p e) <|
  Iff.trans combine_eq_failed <| iff_or (boundaryGate_failed p e) <|
  Iff.trans combine_eq_failed <| iff_or (initGate_failed e) <|
  Iff.trans combine_eq_failed <| iff_or (digestGate_failed e) <|
  Iff.trans combine_eq_failed <| iff_or (replayGate_failed p e) (checksGate_failed p e)

/-- The three outcomes are exhaustive and `inconclusive` is what remains. -/
theorem inconclusive_iff (p : ReleaseProfile) (e : Evidence) :
    decide p e = .inconclusive ↔ decide p e ≠ .passed ∧ decide p e ≠ .failed := by
  cases decide p e with
  | passed => exact ⟨fun h => (nomatch h), fun ⟨h, _⟩ => absurd rfl h⟩
  | failed => exact ⟨fun h => (nomatch h), fun ⟨_, h⟩ => absurd rfl h⟩
  | inconclusive => exact ⟨fun _ => ⟨inconclusive_ne_passed, inconclusive_ne_failed⟩, fun _ => rfl⟩

/-! ## Fail-closed non-bypassability -/

theorem sorryAx_never_permitted (q : AxiomPolicy) : q.permits .sorryAxiom = false := by
  cases q <;> rfl

theorem sorry_always_fails (p : ReleaseProfile) (e : Evidence)
    (h : LogicalAxiom.sorryAxiom ∈ e.axiomLedger) : decide p e = .failed :=
  (failed_iff p e).mpr (Or.inr (Or.inl ⟨_, h, sorryAx_never_permitted _⟩))

theorem forbidden_axiom_always_fails (p : ReleaseProfile) (e : Evidence) (a : LogicalAxiom)
    (h : a ∈ e.axiomLedger) (ha : p.axiomPolicy.permits a = false) : decide p e = .failed :=
  (failed_iff p e).mpr (Or.inr (Or.inl ⟨a, h, ha⟩))

theorem spec_mismatch_always_fails (p : ReleaseProfile) (e : Evidence) (a b : Nat)
    (hpre : e.preSpecDigest = some a) (hpost : e.postSpecDigest = some b) (hne : a ≠ b) :
    decide p e = .failed :=
  (failed_iff p e).mpr (Or.inr (Or.inr (Or.inr (Or.inr (Or.inl ⟨a, b, hpre, hpost, hne⟩)))))

theorem build_error_always_fails (p : ReleaseProfile) (e : Evidence)
    (h : e.build = .buildError) : decide p e = .failed :=
  (failed_iff p e).mpr (Or.inl h)

theorem rejected_replay_always_fails (p : ReleaseProfile) (e : Evidence) (v : ReplayView)
    (h : e.replay = .rejected v) : decide p e = .failed :=
  (failed_iff p e).mpr (Or.inr (Or.inr (Or.inr (Or.inr (Or.inr (Or.inl ⟨v, h⟩))))))

/-- A reported failure of an independent check fails even when the profile
does not require that check. -/
theorem bad_check_always_fails (p : ReleaseProfile) (e : Evidence) (c : Check)
    (h : e.checks.get c = .bad) : decide p e = .failed :=
  (failed_iff p e).mpr (Or.inr (Or.inr (Or.inr (Or.inr (Or.inr (Or.inr ⟨c, h⟩))))))

theorem forbidden_exec_boundary_always_fails (p : ReleaseProfile) (e : Evidence)
    (b : ExecBoundary) (h : b ∈ e.boundaryLedger) (hb : p.exec.admits b = false) :
    decide p e = .failed :=
  (failed_iff p e).mpr (Or.inr (Or.inr (Or.inl ⟨b, h, hb⟩)))

/-- Import-time code fails whether the pre-import scan or the boundary ledger
reports it. -/
theorem init_hook_always_fails (p : ReleaseProfile) (e : Evidence)
    (h : e.initScan = .hookFound ∨ ExecBoundary.initHook ∈ e.boundaryLedger) :
    decide p e = .failed :=
  h.elim (fun h => (failed_iff p e).mpr (Or.inr (Or.inr (Or.inr (Or.inl h)))))
    (fun h => forbidden_exec_boundary_always_fails p e _ h rfl)

theorem unverified_implementedBy_fails (p : ReleaseProfile) (e : Evidence)
    (h : ExecBoundary.implementedBy ∈ e.boundaryLedger) : decide p e = .failed :=
  forbidden_exec_boundary_always_fails p e _ h rfl

theorem extern_always_fails (p : ReleaseProfile) (e : Evidence)
    (h : ExecBoundary.externDecl ∈ e.boundaryLedger) : decide p e = .failed :=
  forbidden_exec_boundary_always_fails p e _ h rfl

theorem unsafe_always_fails (p : ReleaseProfile) (e : Evidence)
    (h : ExecBoundary.unsafeDecl ∈ e.boundaryLedger) : decide p e = .failed :=
  forbidden_exec_boundary_always_fails p e _ h rfl

theorem pureInit_permits_nothing (a : LogicalAxiom) : AxiomPolicy.pureInit.permits a = false :=
  rfl

theorem pureInit_rejects_any_axiom (p : ReleaseProfile) (e : Evidence) (a : LogicalAxiom)
    (hp : p.axiomPolicy = .pureInit) (h : a ∈ e.axiomLedger) : decide p e = .failed :=
  forbidden_axiom_always_fails p e a h (by rw [hp]; rfl)

theorem pureInit_rejects_classicalChoice (p : ReleaseProfile) (e : Evidence)
    (hp : p.axiomPolicy = .pureInit) (h : LogicalAxiom.classicalChoice ∈ e.axiomLedger) :
    decide p e = .failed :=
  pureInit_rejects_any_axiom p e _ hp h

theorem pureInit_rejects_propext (p : ReleaseProfile) (e : Evidence)
    (hp : p.axiomPolicy = .pureInit) (h : LogicalAxiom.propext ∈ e.axiomLedger) :
    decide p e = .failed :=
  pureInit_rejects_any_axiom p e _ hp h

theorem pureInit_rejects_quotSound (p : ReleaseProfile) (e : Evidence)
    (hp : p.axiomPolicy = .pureInit) (h : LogicalAxiom.quotSound ∈ e.axiomLedger) :
    decide p e = .failed :=
  pureInit_rejects_any_axiom p e _ hp h

theorem standardLean_rejects_customAxiom (p : ReleaseProfile) (e : Evidence)
    (hp : p.axiomPolicy = .standardLean) (h : LogicalAxiom.customAxiom ∈ e.axiomLedger) :
    decide p e = .failed :=
  forbidden_axiom_always_fails p e _ h (by rw [hp]; rfl)

/-- Missing evidence alone never produces `failed`. -/
theorem missing_evidence_never_fails (p : ReleaseProfile) (e : Evidence)
    (hb : e.build ≠ .buildError) (ha : e.axiomLedger = []) (hx : e.boundaryLedger = [])
    (hi : e.initScan ≠ .hookFound) (hr : ∀ v, e.replay ≠ .rejected v)
    (hd : ∀ a b, e.preSpecDigest = some a → e.postSpecDigest = some b → a = b)
    (hc : ∀ c, e.checks.get c ≠ .bad) : decide p e ≠ .failed := by
  intro h
  rcases (failed_iff p e).mp h with h | ⟨a, ha', _⟩ | ⟨b, hb', _⟩ | h | ⟨a, b, h₁, h₂, hne⟩ |
      ⟨v, h⟩ | ⟨c, h⟩
  · exact hb h
  · rw [ha] at ha'; exact (nomatch ha')
  · rw [hx] at hb'; exact (nomatch hb')
  · exact hi h
  · exact hne (hd a b h₁ h₂)
  · exact hr v h
  · exact hc c h

/-! ## Orthogonality of the two ledgers -/

theorem axiomGate_ignores_boundaries (p : ReleaseProfile) (e : Evidence)
    (l : List ExecBoundary) (k : Bool) :
    axiomGate p { e with boundaryLedger := l, boundaryScanComplete := k } = axiomGate p e :=
  rfl

theorem boundaryGate_ignores_axioms (p : ReleaseProfile) (e : Evidence)
    (l : List LogicalAxiom) (k : Bool) :
    boundaryGate p { e with axiomLedger := l, axiomAuditComplete := k } = boundaryGate p e :=
  rfl

theorem axiomGate_ignores_exec_policy (p : ReleaseProfile) (e : Evidence) (x : ExecAllow) :
    axiomGate { p with exec := x } e = axiomGate p e :=
  rfl

theorem boundaryGate_ignores_axiom_policy (p : ReleaseProfile) (e : Evidence)
    (q : AxiomPolicy) :
    boundaryGate { p with axiomPolicy := q } e = boundaryGate p e :=
  rfl

/-- However clean the logical ledger and however permissive the axiom policy,
a forbidden execution boundary still fails. -/
theorem clean_axioms_never_mask_boundary (p : ReleaseProfile) (e : Evidence)
    (b : ExecBoundary) (h : b ∈ e.boundaryLedger) (hb : p.exec.admits b = false)
    (l : List LogicalAxiom) (q : AxiomPolicy) :
    decide { p with axiomPolicy := q } { e with axiomLedger := l, axiomAuditComplete := true } =
      .failed :=
  forbidden_exec_boundary_always_fails _ _ b h hb

/-- However clean the execution ledger and however permissive the execution
allowlist, a forbidden axiom still fails. -/
theorem clean_boundaries_never_mask_axiom (p : ReleaseProfile) (e : Evidence)
    (a : LogicalAxiom) (h : a ∈ e.axiomLedger) (ha : p.axiomPolicy.permits a = false)
    (l : List ExecBoundary) (x : ExecAllow) :
    decide { p with exec := x } { e with boundaryLedger := l, boundaryScanComplete := true } =
      .failed :=
  forbidden_axiom_always_fails _ _ a h ha

/-! ## The constructor-index allowlist is narrow -/

/-- Exactly two kinds of execution boundary can ever be admitted, each behind
its own flag. -/
theorem admits_iff (x : ExecAllow) (b : ExecBoundary) :
    x.admits b = true ↔
      (b = .partialDecl ∧ x.partialDecl = true) ∨
        (b = .ctorIdxImplShapeVerified ∧ x.ctorIdxImpl = true) := by
  cases b with
  | partialDecl =>
    exact ⟨fun h => Or.inl ⟨rfl, h⟩,
      fun h => h.elim (fun ⟨_, h⟩ => h) (fun ⟨h, _⟩ => (nomatch h))⟩
  | ctorIdxImplShapeVerified =>
    exact ⟨fun h => Or.inr ⟨rfl, h⟩,
      fun h => h.elim (fun ⟨h, _⟩ => (nomatch h)) (fun ⟨_, h⟩ => h)⟩
  | implementedBy =>
    exact ⟨fun h => (nomatch h), fun h => h.elim (fun ⟨h, _⟩ => (nomatch h)) (fun ⟨h, _⟩ => (nomatch h))⟩
  | externDecl =>
    exact ⟨fun h => (nomatch h), fun h => h.elim (fun ⟨h, _⟩ => (nomatch h)) (fun ⟨h, _⟩ => (nomatch h))⟩
  | unsafeDecl =>
    exact ⟨fun h => (nomatch h), fun h => h.elim (fun ⟨h, _⟩ => (nomatch h)) (fun ⟨h, _⟩ => (nomatch h))⟩
  | initHook =>
    exact ⟨fun h => (nomatch h), fun h => h.elim (fun ⟨h, _⟩ => (nomatch h)) (fun ⟨h, _⟩ => (nomatch h))⟩

/-- Turning on the constructor-index flag admits that one boundary and nothing
else. -/
theorem ctorIdx_flag_is_narrow (x : ExecAllow) (b : ExecBoundary)
    (h : { x with ctorIdxImpl := true }.admits b = true) :
    b = .ctorIdxImplShapeVerified ∨ x.admits b = true := by
  cases b with
  | ctorIdxImplShapeVerified => exact Or.inl rfl
  | partialDecl => exact Or.inr h
  | implementedBy => exact (nomatch h)
  | externDecl => exact (nomatch h)
  | unsafeDecl => exact (nomatch h)
  | initHook => exact (nomatch h)

/-- No execution allowlist, including one that admits shape-verified
constructor-index implementations, admits an arbitrary `implemented_by`,
`extern`, `unsafe` or `initialize`. -/
theorem ctorIdx_allowlist_rejects_arbitrary (p : ReleaseProfile) (e : Evidence) (x : ExecAllow)
    (b : ExecBoundary) (hb : b = .implementedBy ∨ b = .externDecl ∨ b = .unsafeDecl ∨
      b = .initHook) (h : b ∈ e.boundaryLedger) :
    decide { p with exec := { x with ctorIdxImpl := true } } e = .failed := by
  refine forbidden_exec_boundary_always_fails _ e b h ?_
  rcases hb with rfl | rfl | rfl | rfl <;> rfl

/-! ## Replay views -/

theorem private_view_always_admissible (p : ReleaseProfile) :
    viewAdmissible p .privateView = true :=
  rfl

/-- An accepted private-view replay satisfies the replay gate of every
profile, whether or not it accepts exported-view fallback. -/
theorem private_replay_passes_every_profile (p : ReleaseProfile) (e : Evidence)
    (h : e.replay = .accepted .privateView) : replayGate p e = .passed :=
  (replayGate_passed p e).mpr ⟨_, h, rfl⟩

/-- Whether exported-view fallback is allowed has no effect on `failed`. -/
theorem fallback_never_waives_failure (p : ReleaseProfile) (e : Evidence) (b : Bool) :
    decide { p with exportedFallback := b } e = .failed ↔ decide p e = .failed :=
  Iff.trans (failed_iff _ e) (failed_iff p e).symm

theorem exported_fallback_never_waives_axiom (p : ReleaseProfile) (e : Evidence)
    (a : LogicalAxiom) (h : a ∈ e.axiomLedger) (ha : p.axiomPolicy.permits a = false) :
    decide { p with exportedFallback := true }
      { e with build := .timeoutOom, replay := .accepted .exportedView } = .failed :=
  forbidden_axiom_always_fails _ _ a h ha

theorem exported_fallback_never_waives_boundary (p : ReleaseProfile) (e : Evidence)
    (b : ExecBoundary) (h : b ∈ e.boundaryLedger) (hb : p.exec.admits b = false) :
    decide { p with exportedFallback := true }
      { e with build := .timeoutOom, replay := .accepted .exportedView } = .failed :=
  forbidden_exec_boundary_always_fails _ _ b h hb

theorem exported_fallback_never_waives_digest (p : ReleaseProfile) (e : Evidence) (a b : Nat)
    (hne : a ≠ b) :
    decide { p with exportedFallback := true }
      { e with build := .timeoutOom, replay := .accepted .exportedView,
               preSpecDigest := some a, postSpecDigest := some b } = .failed :=
  spec_mismatch_always_fails _ _ a b rfl rfl hne

/-- Without an approved and completed exported-view replay, a timeout or
out-of-memory build never passes. -/
theorem oom_without_fallback_never_passes (p : ReleaseProfile) (e : Evidence)
    (hb : e.build = .timeoutOom)
    (h : e.replay ≠ .accepted .exportedView ∨ p.exportedFallback = false) :
    decide p e ≠ .passed := by
  intro hp
  have ⟨hbuild, _⟩ := (passed_iff p e).mp hp
  rcases hbuild with hc | ⟨_, hr, hf⟩
  · rw [hb] at hc; exact (nomatch hc)
  · rcases h with h | h
    · exact h hr
    · rw [h] at hf; exact (nomatch hf)

/-- A timeout is never a failure by itself. -/
theorem oom_alone_never_fails (p : ReleaseProfile) (e : Evidence) (hb : e.build = .timeoutOom) :
    buildGate p e ≠ .failed := fun h => by
  rw [(buildGate_failed p e).mp h] at hb
  exact (nomatch hb)

/-! ## Stricter profiles and risk tiers -/

theorem Stricter.refl (p : ReleaseProfile) : Stricter p p :=
  ⟨fun _ h => h, fun _ h => h, fun h => h, fun _ h => h⟩

theorem Stricter.trans {p₁ p₂ p₃ : ReleaseProfile} (h₁ : Stricter p₁ p₂) (h₂ : Stricter p₂ p₃) :
    Stricter p₁ p₃ :=
  ⟨fun a h => h₁.axioms a (h₂.axioms a h), fun b h => h₁.exec b (h₂.exec b h),
   fun h => h₁.fallback (h₂.fallback h), fun c h => h₂.required c (h₁.required c h)⟩

theorem buildGate_mono {p₁ p₂ : ReleaseProfile} (e : Evidence)
    (h : p₂.exportedFallback = true → p₁.exportedFallback = true) :
    (buildGate p₁ e).le (buildGate p₂ e) = true := by
  obtain ⟨build, _, _, _, _, _, _, _, replay, _⟩ := e
  obtain ⟨_, _, _, f₁⟩ := p₁
  obtain ⟨_, _, _, f₂⟩ := p₂
  cases build <;> cases replay <;>
    first
    | rfl
    | (rename_i v; cases v <;> cases f₁ <;> cases f₂ <;> first | rfl | exact (nomatch h rfl))

theorem replayGate_mono {p₁ p₂ : ReleaseProfile} (e : Evidence)
    (h : p₂.exportedFallback = true → p₁.exportedFallback = true) :
    (replayGate p₁ e).le (replayGate p₂ e) = true := by
  obtain ⟨_, _, _, _, _, _, _, _, replay, _⟩ := e
  obtain ⟨_, _, _, f₁⟩ := p₁
  obtain ⟨_, _, _, f₂⟩ := p₂
  cases replay <;>
    first
    | rfl
    | (rename_i v; cases v <;> cases f₁ <;> cases f₂ <;> first | rfl | exact (nomatch h rfl))

theorem checksGate_mono {p₁ p₂ : ReleaseProfile} (e : Evidence)
    (h : ∀ c, p₁.required.req c = true → p₂.required.req c = true) :
    (checksGate p₁ e).le (checksGate p₂ e) = true :=
  combine_mono (checkGate_mono _ (h .freshChecker)) <|
  combine_mono (checkGate_mono _ (h .independentKernel)) <|
  combine_mono (checkGate_mono _ (h .lintClean)) (checkGate_mono _ (h .reproducibleBuild))

/-- Tightening a profile never makes an outcome less severe. -/
theorem decide_mono {p₁ p₂ : ReleaseProfile} (h : Stricter p₁ p₂) (e : Evidence) :
    (decide p₁ e).le (decide p₂ e) = true :=
  combine_mono (buildGate_mono e h.fallback) <|
  combine_mono (ledgerGate_mono _ (allB_mono h.axioms _)) <|
  combine_mono (ledgerGate_mono _ (allB_mono h.exec _)) <|
  combine_mono (le_refl _) <|
  combine_mono (le_refl _) <|
  combine_mono (replayGate_mono e h.fallback) (checksGate_mono e h.required)

/-- A stricter profile never upgrades `failed` or `inconclusive` to `passed`. -/
theorem stricter_preserves_passed {p₁ p₂ : ReleaseProfile} (h : Stricter p₁ p₂) (e : Evidence)
    (h₂ : decide p₂ e = .passed) : decide p₁ e = .passed := by
  have hm := decide_mono h e
  rw [h₂] at hm
  exact eq_passed_of_le hm

theorem stricter_preserves_failed {p₁ p₂ : ReleaseProfile} (h : Stricter p₁ p₂) (e : Evidence)
    (h₁ : decide p₁ e = .failed) : decide p₂ e = .failed := by
  have hm := decide_mono h e
  rw [h₁] at hm
  exact eq_failed_of_le hm

theorem stricter_preserves_rejection {p₁ p₂ : ReleaseProfile} (h : Stricter p₁ p₂)
    (e : Evidence) (h₁ : decide p₁ e ≠ .passed) : decide p₂ e ≠ .passed :=
  fun h₂ => h₁ (stricter_preserves_passed h e h₂)

theorem RiskTier.le_refl (t : RiskTier) : t.le t = true := by
  cases t <;> rfl

theorem RiskTier.le_trans {a b c : RiskTier} (h₁ : a.le b = true) (h₂ : b.le c = true) :
    a.le c = true := by
  cases a <;> cases b <;> cases c <;> first | rfl | (cases h₁ <;> done) | (cases h₂ <;> done)

theorem RiskTier.le_total (a b : RiskTier) : a.le b = true ∨ b.le a = true := by
  cases a <;> cases b <;> first | exact Or.inl rfl | exact Or.inr rfl

theorem RiskTier.le_iff_rank (a b : RiskTier) : a.le b = Nat.ble a.rank b.rank := by
  cases a <;> cases b <;> rfl

/-- Raising the risk tier yields a stricter profile. -/
theorem tier_stricter {t₁ t₂ : RiskTier} (h : t₁.le t₂ = true) :
    Stricter t₁.profile t₂.profile := by
  cases t₁ <;> cases t₂ <;>
    first
    | (cases h <;> done)
    | exact ⟨fun a ha => by cases a <;> first | rfl | (cases ha <;> done),
             fun b hb => by cases b <;> first | rfl | (cases hb <;> done),
             fun hf => by first | rfl | (cases hf <;> done),
             fun c hc => by cases c <;> first | rfl | (cases hc <;> done)⟩

theorem v0_le_v1 : RiskTier.v0Mech.le .v1Light = true := rfl
theorem v1_le_v2 : RiskTier.v1Light.le .v2Full = true := rfl

/-- Passing at a higher tier implies passing at every lower tier. -/
theorem tier_mono_passed {t₁ t₂ : RiskTier} (h : t₁.le t₂ = true) (e : Evidence)
    (h₂ : decide t₂.profile e = .passed) : decide t₁.profile e = .passed :=
  stricter_preserves_passed (tier_stricter h) e h₂

/-- Failing at a lower tier implies failing at every higher tier. -/
theorem tier_mono_failed {t₁ t₂ : RiskTier} (h : t₁.le t₂ = true) (e : Evidence)
    (h₁ : decide t₁.profile e = .failed) : decide t₂.profile e = .failed :=
  stricter_preserves_failed (tier_stricter h) e h₁

theorem v2_passed_passes_all_tiers (e : Evidence) (h : decide v2Profile e = .passed)
    (t : RiskTier) : decide t.profile e = .passed :=
  tier_mono_passed (t₂ := .v2Full) (by cases t <;> rfl) e h

/-! ## Evidence monotonicity -/

/-- Recording one more axiom never makes the outcome less severe. -/
theorem add_axiom_mono (p : ReleaseProfile) (e : Evidence) (a : LogicalAxiom) :
    (decide p e).le (decide p { e with axiomLedger := a :: e.axiomLedger }) = true :=
  combine_mono (le_refl _) <|
  combine_mono (ledgerGate_mono _ allB_cons_true) <|
  combine_mono (le_refl _) <| combine_mono (le_refl _) <| combine_mono (le_refl _) <|
  combine_mono (le_refl _) (le_refl _)

/-- Recording one more execution boundary never makes the outcome less severe. -/
theorem add_boundary_mono (p : ReleaseProfile) (e : Evidence) (b : ExecBoundary) :
    (decide p e).le (decide p { e with boundaryLedger := b :: e.boundaryLedger }) = true :=
  combine_mono (le_refl _) <| combine_mono (le_refl _) <|
  combine_mono (ledgerGate_mono _ allB_cons_true) <|
  combine_mono (le_refl _) <| combine_mono (le_refl _) <|
  combine_mono (le_refl _) (le_refl _)

/-! ## Cascades of dependent artefacts -/

theorem cascade_append (l₁ l₂ : List (ReleaseProfile × Evidence)) :
    cascade (l₁ ++ l₂) = (cascade l₁).combine (cascade l₂) := by
  induction l₁ with
  | nil => exact (passed_combine _).symm
  | cons x xs ih =>
    show (decide x.1 x.2).combine (cascade (xs ++ l₂)) = _
    rw [ih]
    exact (combine_assoc _ _ _).symm

theorem cascade_comm (l₁ l₂ : List (ReleaseProfile × Evidence)) :
    cascade (l₁ ++ l₂) = cascade (l₂ ++ l₁) := by
  rw [cascade_append, cascade_append, combine_comm]

theorem cascade_passed_iff (l : List (ReleaseProfile × Evidence)) :
    cascade l = .passed ↔ ∀ x, x ∈ l → decide x.1 x.2 = .passed := by
  induction l with
  | nil => exact ⟨fun _ _ hx => (nomatch hx), fun _ => rfl⟩
  | cons y ys ih =>
    constructor
    · intro h x hx
      have ⟨hy, hys⟩ := combine_eq_passed.mp h
      cases hx with
      | head => exact hy
      | tail _ hm => exact ih.mp hys x hm
    · intro h
      exact combine_eq_passed.mpr
        ⟨h y (List.Mem.head ys), ih.mpr (fun x hx => h x (List.Mem.tail y hx))⟩

/-- One failed artefact fails the whole cascade, wherever it sits. -/
theorem cascade_failed_of_mem (l : List (ReleaseProfile × Evidence))
    (x : ReleaseProfile × Evidence) (hx : x ∈ l) (h : decide x.1 x.2 = .failed) :
    cascade l = .failed := by
  induction hx with
  | head => exact combine_eq_failed.mpr (Or.inl h)
  | tail _ _ ih => exact combine_eq_failed.mpr (Or.inr ih)

/-- Escalating every artefact in a cascade to a stricter profile never makes
the cascade outcome less severe. -/
theorem cascade_escalate (f : ReleaseProfile → ReleaseProfile)
    (hf : ∀ p, Stricter p (f p)) (l : List (ReleaseProfile × Evidence)) :
    (cascade l).le (cascade (l.map fun x => (f x.1, x.2))) = true := by
  induction l with
  | nil => rfl
  | cons y ys ih => exact combine_mono (decide_mono (hf y.1) y.2) ih

end DualTrustGate
