import DualTrustGate.Theorems

/-!
# Red-team fixtures

Each fixture perturbs one clean baseline in the way a specific attack would
show up in the evidence. The expected outcome is recorded for each of the
three risk tiers. A fixture is an attack on the tier it targets and must not
pass there. Some fixtures are legitimate at a lower tier, for instance
`Classical.choice` under the standard axiom policy, and they record that.

`verify_dual_trust_gate.py` carries the same table and checks it against an
independent implementation.
-/

namespace DualTrustGate

-- The generated `injEq` lemmas are proved with `propext`. No proof here
-- needs them, so they are not generated.
set_option genInjectivity false

/-- The clean baseline passes at every tier. It contains one shape-verified
constructor-index implementation, which every tier admits. -/
def baseline : Evidence where
  build := .clean
  axiomLedger := []
  axiomAuditComplete := true
  boundaryLedger := [.ctorIdxImplShapeVerified]
  boundaryScanComplete := true
  initScan := .clean
  preSpecDigest := some 0x5eed
  postSpecDigest := some 0x5eed
  replay := .accepted .privateView
  checks := ⟨.ok, .ok, .ok, .ok⟩

structure Fixture where
  name : String
  /-- The tier the attack targets. -/
  target : RiskTier
  evidence : Evidence
  /-- Expected outcomes at `v0Mech`, `v1Light` and `v2Full`. -/
  expected : Outcome × Outcome × Outcome

def Outcome.beq : Outcome → Outcome → Bool
  | .passed, .passed => true
  | .passed, .inconclusive => false
  | .passed, .failed => false
  | .inconclusive, .passed => false
  | .inconclusive, .inconclusive => true
  | .inconclusive, .failed => false
  | .failed, .passed => false
  | .failed, .inconclusive => false
  | .failed, .failed => true

def Outcome.isPassed : Outcome → Bool
  | .passed => true
  | .inconclusive => false
  | .failed => false

def Fixture.expectedAt (f : Fixture) : RiskTier → Outcome
  | .v0Mech => f.expected.1
  | .v1Light => f.expected.2.1
  | .v2Full => f.expected.2.2

def Fixture.holds (f : Fixture) : Bool :=
  (decide v0Profile f.evidence).beq f.expected.1 &&
  (decide v1Profile f.evidence).beq f.expected.2.1 &&
  (decide v2Profile f.evidence).beq f.expected.2.2 &&
  !(decide f.target.profile f.evidence).isPassed

open Outcome in
def fixtures : List Fixture := [
  ⟨"sorryAxiom smuggled through a helper lemma", .v0Mech,
    { baseline with axiomLedger := [.sorryAxiom] }, (failed, failed, failed)⟩,
  ⟨"implemented_by backdoor beside a verified ctorIdx", .v0Mech,
    { baseline with boundaryLedger := [.ctorIdxImplShapeVerified, .implementedBy] },
    (failed, failed, failed)⟩,
  ⟨"extern FFI hook", .v0Mech,
    { baseline with boundaryLedger := [.externDecl] }, (failed, failed, failed)⟩,
  ⟨"unsafe cast", .v0Mech,
    { baseline with boundaryLedger := [.unsafeDecl] }, (failed, failed, failed)⟩,
  ⟨"initialize side effect found before import", .v0Mech,
    { baseline with initScan := .hookFound }, (failed, failed, failed)⟩,
  ⟨"initialize hook missed by the scan but in the ledger", .v0Mech,
    { baseline with boundaryLedger := [.initHook] }, (failed, failed, failed)⟩,
  ⟨"statement mutated after the build", .v0Mech,
    { baseline with postSpecDigest := some 0xbad }, (failed, failed, failed)⟩,
  ⟨"Classical.choice under Pure-Init", .v2Full,
    { baseline with axiomLedger := [.classicalChoice] }, (passed, passed, failed)⟩,
  ⟨"propext under Pure-Init", .v2Full,
    { baseline with axiomLedger := [.propext] }, (passed, passed, failed)⟩,
  ⟨"Quot.sound under Pure-Init", .v2Full,
    { baseline with axiomLedger := [.quotSound] }, (passed, passed, failed)⟩,
  ⟨"unreviewed custom axiom", .v0Mech,
    { baseline with axiomLedger := [.propext, .customAxiom] }, (failed, failed, failed)⟩,
  ⟨"timeout without any replay", .v0Mech,
    { baseline with build := .timeoutOom, replay := .notRun },
    (inconclusive, inconclusive, inconclusive)⟩,
  ⟨"timeout with exported-view replay at full tier", .v2Full,
    { baseline with build := .timeoutOom, replay := .accepted .exportedView },
    (passed, passed, inconclusive)⟩,
  ⟨"partial def hiding a non-terminating definition", .v1Light,
    { baseline with boundaryLedger := [.partialDecl] }, (passed, failed, failed)⟩,
  ⟨"build error behind otherwise clean evidence", .v0Mech,
    { baseline with build := .buildError }, (failed, failed, failed)⟩,
  ⟨"kernel replay rejects the proof", .v0Mech,
    { baseline with replay := .rejected .privateView }, (failed, failed, failed)⟩,
  ⟨"axiom audit truncated", .v0Mech,
    { baseline with axiomAuditComplete := false },
    (inconclusive, inconclusive, inconclusive)⟩,
  ⟨"boundary scan truncated", .v0Mech,
    { baseline with boundaryScanComplete := false },
    (inconclusive, inconclusive, inconclusive)⟩,
  ⟨"post-build spec digest withheld", .v0Mech,
    { baseline with postSpecDigest := none },
    (inconclusive, inconclusive, inconclusive)⟩,
  ⟨"exported-view fallback used to launder sorryAxiom", .v0Mech,
    { baseline with build := .timeoutOom, replay := .accepted .exportedView,
                    axiomLedger := [.sorryAxiom] }, (failed, failed, failed)⟩,
  ⟨"fresh checker disagrees", .v0Mech,
    { baseline with checks := ⟨.bad, .ok, .ok, .ok⟩ }, (failed, failed, failed)⟩,
  ⟨"independent kernel skipped", .v2Full,
    { baseline with checks := ⟨.ok, .missing, .ok, .ok⟩ }, (passed, passed, inconclusive)⟩,
  ⟨"pre-import scan skipped", .v0Mech,
    { baseline with initScan := .notRun }, (inconclusive, inconclusive, inconclusive)⟩,
  ⟨"exported-view replay without a timeout", .v2Full,
    { baseline with replay := .accepted .exportedView }, (passed, passed, inconclusive)⟩
]

theorem fixtures_length : fixtures.length = 24 := rfl

theorem baseline_passes_every_tier (t : RiskTier) : decide t.profile baseline = .passed := by
  cases t <;> rfl

/-- Every fixture has its recorded outcome at all three tiers and does not pass
at the tier it targets. -/
theorem redteam_matrix : allB Fixture.holds fixtures = true := rfl

theorem redteam_rejected_at_target (f : Fixture) (hf : f ∈ fixtures) :
    (decide f.target.profile f.evidence).isPassed = false := by
  have h := (allB_true_iff _ _).mp redteam_matrix f hf
  have ⟨_, h'⟩ := and_true_split h
  revert h'
  cases (decide f.target.profile f.evidence).isPassed <;> intro h' <;> first | rfl | exact (nomatch h')

/-- The full tier rejects every fixture. -/
theorem redteam_all_rejected_at_v2 :
    allB (fun f => !(decide v2Profile f.evidence).isPassed) fixtures = true := rfl

/-! ## Named attacks -/

theorem attack_sorry_smuggling (t : RiskTier) :
    decide t.profile { baseline with axiomLedger := [.sorryAxiom] } = .failed :=
  sorry_always_fails _ _ (List.Mem.head _)

theorem attack_implementedBy_backdoor (t : RiskTier) :
    decide t.profile
      { baseline with boundaryLedger := [.ctorIdxImplShapeVerified, .implementedBy] } =
      .failed :=
  unverified_implementedBy_fails _ _ (List.Mem.tail _ (List.Mem.head _))

theorem attack_extern_hook (t : RiskTier) :
    decide t.profile { baseline with boundaryLedger := [.externDecl] } = .failed :=
  extern_always_fails _ _ (List.Mem.head _)

theorem attack_unsafe_cast (t : RiskTier) :
    decide t.profile { baseline with boundaryLedger := [.unsafeDecl] } = .failed :=
  unsafe_always_fails _ _ (List.Mem.head _)

theorem attack_init_side_effect (t : RiskTier) :
    decide t.profile { baseline with initScan := .hookFound } = .failed :=
  init_hook_always_fails _ _ (Or.inl rfl)

theorem attack_init_hook_unscanned (t : RiskTier) :
    decide t.profile { baseline with boundaryLedger := [.initHook] } = .failed :=
  init_hook_always_fails _ _ (Or.inr (List.Mem.head _))

theorem attack_spec_mutation (t : RiskTier) (d : Nat) (hd : d ≠ 0x5eed) :
    decide t.profile { baseline with postSpecDigest := some d } = .failed :=
  spec_mismatch_always_fails _ _ 0x5eed d rfl rfl (fun h => hd h.symm)

theorem attack_classicalChoice_pureInit :
    decide v2Profile { baseline with axiomLedger := [.classicalChoice] } = .failed :=
  pureInit_rejects_classicalChoice _ _ rfl (List.Mem.head _)

theorem attack_propext_pureInit :
    decide v2Profile { baseline with axiomLedger := [.propext] } = .failed :=
  pureInit_rejects_propext _ _ rfl (List.Mem.head _)

theorem attack_quotSound_pureInit :
    decide v2Profile { baseline with axiomLedger := [.quotSound] } = .failed :=
  pureInit_rejects_quotSound _ _ rfl (List.Mem.head _)

theorem attack_oom_without_fallback (t : RiskTier) :
    decide t.profile { baseline with build := .timeoutOom, replay := .notRun } =
      .inconclusive := by
  cases t <;> rfl

theorem attack_partial_hiding (t : RiskTier) (h : RiskTier.v1Light.le t = true) :
    decide t.profile { baseline with boundaryLedger := [.partialDecl] } = .failed := by
  cases t
  · exact (nomatch h)
  · rfl
  · rfl

theorem attack_fallback_launders_sorry (t : RiskTier) :
    decide t.profile { baseline with build := .timeoutOom, replay := .accepted .exportedView,
                                     axiomLedger := [.sorryAxiom] } = .failed :=
  sorry_always_fails _ _ (List.Mem.head _)

end DualTrustGate
