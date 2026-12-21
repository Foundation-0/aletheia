import AntiGoodhartRatchet.Arithmetic

namespace Ratchet

structure State where
  proxyScore : Int
  holdoutScore : Int
  baselineHoldout : Int
  invariantOk : Bool
  cumRegress : Nat
  maxCumRegress : Nat
  nullCleared : Bool
  stepMargin : Int

structure Proposal where
  proxy : Int
  holdout : Int
  invariantOk : Bool
  nullCleared : Bool

def initial (p h : Int) (b : Nat) : State := ⟨p,h,h,true,0,b,true,0⟩

def stepLoss (s : State) (c : Proposal) := (s.holdoutScore - c.holdout).toNat

abbrev Floor (s : State) := s.baselineHoldout - s.holdoutScore ≤ (s.maxCumRegress : Int)
abbrev Accounted (s : State) := s.baselineHoldout - s.holdoutScore ≤ (s.cumRegress : Int)

def C1_ProxyGain (s : State) (c : Proposal) := decide (s.proxyScore < c.proxy)
def C2_InvariantCheck (c : Proposal) := c.invariantOk
def C3_HoldoutFloor (s : State) (c : Proposal) :=
  decide (s.baselineHoldout - (s.maxCumRegress : Int) ≤ c.holdout)
def C4_CumulativeBudget (s : State) (c : Proposal) :=
  decide (s.cumRegress + stepLoss s c ≤ s.maxCumRegress)
def C5_MatchedNull (c : Proposal) := c.nullCleared

def admit5 (s : State) (c : Proposal) : Bool :=
  C1_ProxyGain s c && C2_InvariantCheck c && C3_HoldoutFloor s c &&
  C4_CumulativeBudget s c && C5_MatchedNull c

def commit (s : State) (c : Proposal) : State :=
  ⟨c.proxy, c.holdout, s.baselineHoldout, c.invariantOk, s.cumRegress + stepLoss s c,
   s.maxCumRegress, c.nullCleared, c.holdout - s.holdoutScore⟩

abbrev Gate := State → Proposal → Bool

def stepWith (gate : Gate) (s : State) (c : Proposal) :=
  if gate s c then commit s c else s

def runWith (gate : Gate) (s : State) : List Proposal → State
  | [] => s
  | c :: cs => runWith gate (stepWith gate s c) cs

abbrev stepRatchet := stepWith admit5
abbrev runRatchet := runWith admit5

def AllAccepted (gate : Gate) (s : State) : List Proposal → Prop
  | [] => True
  | c :: cs => gate s c = true ∧ AllAccepted gate (stepWith gate s c) cs

variable {s : State} {c : Proposal}

private theorem both {a b : Bool} (h : (a && b) = true) : a = true ∧ b = true := by
  cases a with
  | false => contradiction
  | true => exact ⟨rfl,h⟩

theorem gain (h : admit5 s c = true) : s.proxyScore < c.proxy :=
  of_decide_eq_true (both (both (both (both h).1).1).1).1

theorem checked (h : admit5 s c = true) : c.invariantOk = true :=
  (both (both (both (both h).1).1).1).2

theorem aboveFloor (h : admit5 s c = true) :
    s.baselineHoldout - (s.maxCumRegress : Int) ≤ c.holdout :=
  of_decide_eq_true (both (both (both h).1).1).2

theorem affordable (h : admit5 s c = true) :
    s.cumRegress + stepLoss s c ≤ s.maxCumRegress := of_decide_eq_true (both (both h).1).2

theorem separated (h : admit5 s c = true) : c.nullCleared = true := (both h).2

theorem sufficient (a : s.proxyScore < c.proxy) (b : c.invariantOk = true)
    (d : s.baselineHoldout - (s.maxCumRegress : Int) ≤ c.holdout)
    (e : s.cumRegress + stepLoss s c ≤ s.maxCumRegress) (f : c.nullCleared = true) :
    admit5 s c = true := by
  unfold admit5 C1_ProxyGain C2_InvariantCheck C3_HoldoutFloor C4_CumulativeBudget C5_MatchedNull
  rw [decide_eq_true a,b,decide_eq_true d,decide_eq_true e,f]
  rfl

theorem accepted {g : Gate} (h : g s c = true) : stepWith g s c = commit s c := ite_eq_left h

theorem rejected {g : Gate} (h : g s c = false) : stepWith g s c = s :=
  ite_eq_right (Bool.eq_false_iff.mp h)

theorem run_append (g : Gate) (s : State) (xs ys : List Proposal) :
    runWith g s (xs ++ ys) = runWith g (runWith g s xs) ys := by
  induction xs generalizing s with
  | nil => rfl
  | cons c cs ih => exact ih (stepWith g s c)

theorem run_induction {g : Gate} {P : State → Prop} (start : P s)
    (keep : ∀ t c, P t → g t c = true → P (commit t c)) (xs : List Proposal) :
    P (runWith g s xs) := by
  induction xs generalizing s with
  | nil => exact start
  | cons c cs ih =>
    apply ih (s := stepWith g s c)
    cases h : g s c with
    | false => rw [rejected h]; exact start
    | true => rw [accepted h]; exact keep _ _ start h

end Ratchet
