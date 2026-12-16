import DualTrustGate.Types

/-!
# The decision function

`decide` is the fail-closed meet of seven gates. Each gate looks at one part of
the evidence. A gate returns `failed` only on an observed violation, and
`inconclusive` only when evidence it needs is absent. Because `failed` absorbs
under `Outcome.combine`, no gate can cancel another gate's failure.
-/

namespace DualTrustGate

/-- Fail-closed meet: the more severe of the two outcomes. -/
def Outcome.combine : Outcome → Outcome → Outcome
  | .failed, _ => .failed
  | .passed, b => b
  | .inconclusive, .passed => .inconclusive
  | .inconclusive, .inconclusive => .inconclusive
  | .inconclusive, .failed => .failed

/-- `a.le b` holds when `a` is no more severe than `b`. -/
def Outcome.le : Outcome → Outcome → Bool
  | .passed, _ => true
  | .inconclusive, .passed => false
  | .inconclusive, .inconclusive => true
  | .inconclusive, .failed => true
  | .failed, .passed => false
  | .failed, .inconclusive => false
  | .failed, .failed => true

/-- Boolean conjunction over a list, by structural recursion. -/
def allB {α : Type} (f : α → Bool) : List α → Bool
  | [] => true
  | x :: xs => f x && allB f xs

def digestPair : Option Nat → Option Nat → Outcome
  | some a, some b => cond (Nat.beq a b) .passed .failed
  | some _, none => .inconclusive
  | none, _ => .inconclusive

/-- A ledger fails if it records a forbidden entry and is inconclusive if it
is clean but was not computed over everything. -/
def ledgerGate (clean complete : Bool) : Outcome :=
  match clean, complete with
  | false, _ => .failed
  | true, false => .inconclusive
  | true, true => .passed

/-- Whether a completed replay counts for this profile. -/
def viewAdmissible (p : ReleaseProfile) : ReplayView → Bool
  | .privateView => true
  | .exportedView => p.exportedFallback

def buildGate (p : ReleaseProfile) (e : Evidence) : Outcome :=
  match e.build, e.replay with
  | .clean, _ => .passed
  | .buildError, _ => .failed
  | .timeoutOom, .accepted .exportedView => cond p.exportedFallback .passed .inconclusive
  | .timeoutOom, .accepted .privateView => .inconclusive
  | .timeoutOom, .notRun => .inconclusive
  | .timeoutOom, .rejected _ => .inconclusive

def axiomGate (p : ReleaseProfile) (e : Evidence) : Outcome :=
  ledgerGate (allB p.axiomPolicy.permits e.axiomLedger) e.axiomAuditComplete

def boundaryGate (p : ReleaseProfile) (e : Evidence) : Outcome :=
  ledgerGate (allB p.exec.admits e.boundaryLedger) e.boundaryScanComplete

def initGate (e : Evidence) : Outcome :=
  match e.initScan with
  | .clean => .passed
  | .notRun => .inconclusive
  | .hookFound => .failed

def digestGate (e : Evidence) : Outcome :=
  digestPair e.preSpecDigest e.postSpecDigest

def replayGate (p : ReleaseProfile) (e : Evidence) : Outcome :=
  match e.replay with
  | .notRun => .inconclusive
  | .rejected _ => .failed
  | .accepted v => cond (viewAdmissible p v) .passed .inconclusive

/-- A reported failure always fails. A missing result matters only when the
check is required. -/
def checkGate (required : Bool) : CheckStatus → Outcome
  | .ok => .passed
  | .bad => .failed
  | .missing => cond required .inconclusive .passed

def checksGate (p : ReleaseProfile) (e : Evidence) : Outcome :=
  (checkGate (p.required.req .freshChecker) (e.checks.get .freshChecker)).combine
    ((checkGate (p.required.req .independentKernel) (e.checks.get .independentKernel)).combine
      ((checkGate (p.required.req .lintClean) (e.checks.get .lintClean)).combine
        (checkGate (p.required.req .reproducibleBuild) (e.checks.get .reproducibleBuild))))

/-- The release decision. -/
def decide (p : ReleaseProfile) (e : Evidence) : Outcome :=
  (buildGate p e).combine
    ((axiomGate p e).combine
      ((boundaryGate p e).combine
        ((initGate e).combine
          ((digestGate e).combine
            ((replayGate p e).combine (checksGate p e))))))

/-! ## Profiles and tiers -/

/-- `Stricter p₁ p₂`: `p₂` tolerates no more than `p₁` and requires at least
as much. -/
structure Stricter (p₁ p₂ : ReleaseProfile) : Prop where
  axioms : ∀ a, p₂.axiomPolicy.permits a = true → p₁.axiomPolicy.permits a = true
  exec : ∀ b, p₂.exec.admits b = true → p₁.exec.admits b = true
  fallback : p₂.exportedFallback = true → p₁.exportedFallback = true
  required : ∀ c, p₁.required.req c = true → p₂.required.req c = true

def RiskTier.rank : RiskTier → Nat
  | .v0Mech => 0
  | .v1Light => 1
  | .v2Full => 2

def RiskTier.le : RiskTier → RiskTier → Bool
  | .v0Mech, _ => true
  | .v1Light, .v0Mech => false
  | .v1Light, .v1Light => true
  | .v1Light, .v2Full => true
  | .v2Full, .v0Mech => false
  | .v2Full, .v1Light => false
  | .v2Full, .v2Full => true

/-- Mechanical claims: standard axioms, `partial` tolerated, exported-view
fallback allowed, no independent check required. -/
def v0Profile : ReleaseProfile where
  required := ⟨false, false, false, false⟩
  axiomPolicy := .standardLean
  exec := ⟨true, true⟩
  exportedFallback := true

/-- Light verification: no `partial`, fresh checker and lint required. -/
def v1Profile : ReleaseProfile where
  required := ⟨true, false, true, false⟩
  axiomPolicy := .standardLean
  exec := ⟨false, true⟩
  exportedFallback := true

/-- Full verification: no axioms, private-view replay only, every independent
check required. -/
def v2Profile : ReleaseProfile where
  required := ⟨true, true, true, true⟩
  axiomPolicy := .pureInit
  exec := ⟨false, true⟩
  exportedFallback := false

def RiskTier.profile : RiskTier → ReleaseProfile
  | .v0Mech => v0Profile
  | .v1Light => v1Profile
  | .v2Full => v2Profile

/-- A chain of artefacts, each judged under its own profile. -/
def cascade : List (ReleaseProfile × Evidence) → Outcome
  | [] => .passed
  | (p, e) :: rest => (decide p e).combine (cascade rest)

end DualTrustGate
