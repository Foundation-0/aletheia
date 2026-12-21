/-!
# Vocabulary of the release gate

Two ledgers are kept apart. The logical ledger lists the axioms that a
theorem's proof term depends on. The execution ledger lists declarations whose
compiled behaviour is not the behaviour of their kernel definition, together
with code that runs when a module is imported.

Everything here is a finite enumeration or a record of such values, so every
function in `Policy` is computable and every closed instance reduces by `rfl`.
-/

namespace DualTrustGate

-- The generated `injEq` lemmas are proved with `propext`. No proof here
-- needs them, so they are not generated.
set_option genInjectivity false

/-- Result of a gate. Severity increases from `passed` to `failed`. -/
inductive Outcome where
  | passed
  | inconclusive
  | failed
  deriving Repr

/-- Axioms that can appear in the logical ledger. -/
inductive LogicalAxiom where
  | propext
  | quotSound
  | classicalChoice
  | sorryAxiom
  | customAxiom
  deriving Repr

/-- Axiom policies, from most to least restrictive. -/
inductive AxiomPolicy where
  /-- No axioms at all. -/
  | pureInit
  /-- `propext`, `Quot.sound` and `Classical.choice`. -/
  | standardLean
  /-- The three standard axioms and one reviewed project axiom. -/
  | custom
  deriving Repr

/-- Entries of the execution ledger. -/
inductive ExecBoundary where
  /-- `@[implemented_by]` with an arbitrary replacement. -/
  | implementedBy
  /-- `@[extern]` foreign function. -/
  | externDecl
  /-- `unsafe` declaration. -/
  | unsafeDecl
  /-- `partial def`, opaque to the kernel. -/
  | partialDecl
  /-- `initialize` or `builtin_initialize` code that runs on import. -/
  | initHook
  /-- A compiler-generated constructor-index implementation whose shape was
  checked against the inductive type it indexes. -/
  | ctorIdxImplShapeVerified
  deriving Repr

/-- Environment in which the proof was replayed. -/
inductive ReplayView where
  /-- Every declaration, private ones included. -/
  | privateView
  /-- Only the exported declarations of each module. -/
  | exportedView
  deriving Repr

inductive BuildStatus where
  | clean
  | buildError
  /-- The full build or replay ran out of time or memory. -/
  | timeoutOom
  deriving Repr

inductive ReplayResult where
  | notRun
  | accepted (view : ReplayView)
  | rejected (view : ReplayView)
  deriving Repr

/-- Result of scanning for import-time code before any module is imported. -/
inductive InitScan where
  | notRun
  | clean
  | hookFound
  deriving Repr

/-- Independent checks whose absence a profile may or may not tolerate. -/
inductive Check where
  | freshChecker
  | independentKernel
  | lintClean
  | reproducibleBuild
  deriving Repr

inductive CheckStatus where
  | ok
  | bad
  | missing
  deriving Repr

/-- Verification level chosen by the risk of the claim. -/
inductive RiskTier where
  | v0Mech
  | v1Light
  | v2Full
  deriving Repr

/-- Which independent checks must be present. -/
structure CheckSet where
  freshChecker : Bool
  independentKernel : Bool
  lintClean : Bool
  reproducibleBuild : Bool
  deriving Repr

/-- Status reported for each independent check. -/
structure CheckResults where
  freshChecker : CheckStatus
  independentKernel : CheckStatus
  lintClean : CheckStatus
  reproducibleBuild : CheckStatus
  deriving Repr

/-- Execution boundaries a profile may tolerate. The other four kinds are
never tolerated; there is no field that could enable them. -/
structure ExecAllow where
  partialDecl : Bool
  ctorIdxImpl : Bool
  deriving Repr

structure ReleaseProfile where
  required : CheckSet
  axiomPolicy : AxiomPolicy
  exec : ExecAllow
  /-- Accept a completed exported-view replay when the full build or replay
  ran out of time or memory. -/
  exportedFallback : Bool
  deriving Repr

/-- Deterministic observations collected for one artefact. -/
structure Evidence where
  build : BuildStatus
  axiomLedger : List LogicalAxiom
  /-- The axiom closure was computed for every exported theorem. -/
  axiomAuditComplete : Bool
  boundaryLedger : List ExecBoundary
  /-- Every declaration in the import closure was scanned. -/
  boundaryScanComplete : Bool
  initScan : InitScan
  preSpecDigest : Option Nat
  postSpecDigest : Option Nat
  replay : ReplayResult
  checks : CheckResults

def CheckSet.req (s : CheckSet) : Check → Bool
  | .freshChecker => s.freshChecker
  | .independentKernel => s.independentKernel
  | .lintClean => s.lintClean
  | .reproducibleBuild => s.reproducibleBuild

def CheckResults.get (r : CheckResults) : Check → CheckStatus
  | .freshChecker => r.freshChecker
  | .independentKernel => r.independentKernel
  | .lintClean => r.lintClean
  | .reproducibleBuild => r.reproducibleBuild

/-- `sorryAxiom` is never permitted. -/
def AxiomPolicy.permits : AxiomPolicy → LogicalAxiom → Bool
  | .pureInit, _ => false
  | .standardLean, .propext => true
  | .standardLean, .quotSound => true
  | .standardLean, .classicalChoice => true
  | .standardLean, .sorryAxiom => false
  | .standardLean, .customAxiom => false
  | .custom, .propext => true
  | .custom, .quotSound => true
  | .custom, .classicalChoice => true
  | .custom, .sorryAxiom => false
  | .custom, .customAxiom => true

/-- Only `partial` and shape-verified constructor-index implementations can be
admitted, and only when the profile says so. -/
def ExecAllow.admits (x : ExecAllow) : ExecBoundary → Bool
  | .implementedBy => false
  | .externDecl => false
  | .unsafeDecl => false
  | .initHook => false
  | .partialDecl => x.partialDecl
  | .ctorIdxImplShapeVerified => x.ctorIdxImpl

end DualTrustGate
