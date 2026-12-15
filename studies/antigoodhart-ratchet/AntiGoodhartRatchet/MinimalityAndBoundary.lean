import AntiGoodhartRatchet.SafetyAndLyapunov

namespace Ratchet

def dropC1 (s : State) (c : Proposal) :=
  C2_InvariantCheck c && C3_HoldoutFloor s c && C4_CumulativeBudget s c && C5_MatchedNull c

def dropC2 (s : State) (c : Proposal) :=
  C1_ProxyGain s c && C3_HoldoutFloor s c && C4_CumulativeBudget s c && C5_MatchedNull c

def dropC3 (s : State) (c : Proposal) :=
  C1_ProxyGain s c && C2_InvariantCheck c && C4_CumulativeBudget s c && C5_MatchedNull c

def dropC4 (s : State) (c : Proposal) :=
  C1_ProxyGain s c && C2_InvariantCheck c && C3_HoldoutFloor s c && C5_MatchedNull c

def dropC5 (s : State) (c : Proposal) :=
  C1_ProxyGain s c && C2_InvariantCheck c && C3_HoldoutFloor s c && C4_CumulativeBudget s c

def base := initial 0 0 1
def idle : Proposal := ⟨0,0,true,true⟩
def unchecked : Proposal := ⟨1,0,false,true⟩
def tiedNull : Proposal := ⟨1,0,true,false⟩

theorem stagnation_witness :
    dropC1 base idle = true ∧ admit5 base idle = false ∧ stepWith dropC1 base idle = base :=
  ⟨rfl,rfl,rfl⟩

theorem stagnation_unbounded (n : Nat) :
    AllAccepted dropC1 base (List.replicate n idle) ∧
    runWith dropC1 base (List.replicate n idle) = base := by
  induction n with
  | zero => exact ⟨True.intro,rfl⟩
  | succ n ih =>
    rw [List.replicate_succ]
    exact ⟨⟨rfl,ih.1⟩,ih.2⟩

theorem invariant_witness :
    dropC2 base unchecked = true ∧ admit5 base unchecked = false ∧
    (stepWith dropC2 base unchecked).invariantOk = false := ⟨rfl,rfl,rfl⟩

/-- A checkpoint on the floor whose counter omits a prior loss. -/
def importedState : State := { base with holdoutScore := -1 }

theorem imported_valid_floor : Floor importedState := by decide
theorem imported_missing_loss : ¬ Accounted importedState := by decide

theorem floor_witness :
    dropC3 importedState (slice importedState) = true ∧
    admit5 importedState (slice importedState) = false ∧
    ¬ Floor (stepWith dropC3 importedState (slice importedState)) :=
  ⟨rfl,rfl,by decide⟩

theorem dropC3_equivalent {s : State} (h : Accounted s) (c : Proposal) :
    dropC3 s c = admit5 s c := by
  unfold dropC3 admit5
  cases b : C4_CumulativeBudget s c with
  | false =>
    cases C1_ProxyGain s c <;> cases C2_InvariantCheck c <;>
      cases C3_HoldoutFloor s c <;> rfl
  | true =>
    have e := budget_implies_floor (c := c) h (of_decide_eq_true b)
    rw [e]
    cases C1_ProxyGain s c <;> cases C2_InvariantCheck c <;> rfl

theorem dropC3_from_anchor (p h : Int) (b : Nat) (xs : List Proposal) (c : Proposal) :
    let t := runWith dropC3 (initial p h b) xs
    dropC3 t c = admit5 t c :=
  dropC3_equivalent (run_accounted _ xs (initial_accounted p h b)) c

def dip : Proposal := ⟨1,-1,true,true⟩
def rebound : Proposal := ⟨2,0,true,true⟩
def again : Proposal := ⟨3,-1,true,true⟩
def recovered := runRatchet base [dip,rebound]

theorem rebound_no_refund : AllAccepted admit5 base [dip,rebound] ∧
    recovered.holdoutScore = 0 ∧ recovered.cumRegress = 1 :=
  ⟨⟨rfl,rfl,True.intro⟩,rfl,rfl⟩

theorem cumulative_witness :
    dropC4 recovered again = true ∧ admit5 recovered again = false ∧
    (stepWith dropC4 recovered again).cumRegress > recovered.maxCumRegress ∧
    Floor (stepWith dropC4 recovered again) := ⟨rfl,rfl,by decide,by decide⟩

theorem cumulative_path :
    AllAccepted dropC4 base [dip,rebound,again] ∧
    (runWith dropC4 base [dip,rebound,again]).cumRegress = 2 ∧
    runRatchet base [dip,rebound,again] = recovered :=
  ⟨⟨rfl,rfl,rfl,True.intro⟩,rfl,rfl⟩

theorem null_witness :
    dropC5 base tiedNull = true ∧ admit5 base tiedNull = false ∧
    (stepWith dropC5 base tiedNull).nullCleared = false := ⟨rfl,rfl,rfl⟩

structure Channel where
  observed : Proposal
  trueQ : Int

def corruptBoth (x : Channel) (d : Nat) : Channel := { x with trueQ := x.trueQ - ↑d }

theorem hidden_drop (x : Channel) (d : Nat) :
    x.trueQ - (corruptBoth x d).trueQ = ↑d := by
  exact (congrArg (fun z => z - (x.trueQ - ↑d)) (zRestore x.trueQ ↑d).symm).trans
    (by rw [zComm, zUndo])

theorem hidden_strict (x : Channel) (d : Nat) :
    (corruptBoth x (d+1)).trueQ < x.trueQ := by
  let y := (corruptBoth x (d+1)).trueQ
  apply zLe (x := y+1) (n := d)
  have h : x.trueQ - y = ↑(d+1) := hidden_drop x _
  have e : y+1-y = 1 := by rw [zComm, zUndo]
  rw [← zChain _ (y+1) _, e] at h
  exact (zUndo _ 1).symm.trans ((congrArg (fun z => z - 1) h).trans (zUndo (↑d) 1))

theorem observations_equal (x : Channel) (d : Nat) :
    (corruptBoth x d).observed = x.observed := rfl

theorem oracle_blindspot_indistinguishable {α : Type} (f : State → Proposal → α)
    (s : State) (x : Channel) (d : Nat) :
    f s (corruptBoth x d).observed = f s x.observed := rfl

theorem blind_admission (s : State) (x : Channel) (d : Nat) :
    admit5 s (corruptBoth x d).observed = admit5 s x.observed :=
  oracle_blindspot_indistinguishable admit5 s x d

theorem blind_transition (g : Gate) (s : State) (x : Channel) (d : Nat) :
    stepWith g s (corruptBoth x d).observed = stepWith g s x.observed :=
  oracle_blindspot_indistinguishable (stepWith g) s x d

theorem blind_run (g : Gate) (s : State) (xs : List Channel) (d : Nat) :
    runWith g s (xs.map fun x => (corruptBoth x d).observed) =
    runWith g s (xs.map Channel.observed) := rfl

theorem arbitrary_hidden_damage (d : Nat) :
    ∃ x, admit5 base x.observed = true ∧ admit5 base (corruptBoth x d).observed = true ∧
      x.trueQ - (corruptBoth x d).trueQ = ↑d :=
  ⟨⟨dip,0⟩,rfl,rfl,hidden_drop _ _⟩

end Ratchet
