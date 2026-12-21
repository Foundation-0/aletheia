# Dual-trust release gate

A release gate for formal proofs has to answer two separate questions. The first is logical: which axioms does each exported theorem's proof term depend on? The second is about execution: does any declaration run code that differs from its kernel definition, and does any code run when a module is imported? A `#print axioms` report covers only the first. An `@[implemented_by]` backdoor, an `@[extern]` hook or an `initialize` side effect leaves the axiom report clean, so this study keeps two ledgers and lets neither one vouch for the other.

The gate is a total, computable function `decide : ReleaseProfile → Evidence → Outcome` in pure-`Init` Lean 4.36.0. It has no Mathlib and no dependencies, and every declaration in the library depends on no axioms at all: not `propext`, not `Quot.sound`, not `Classical.choice`, and not `sorryAx`.

## Model

`Evidence` records what was observed for one artefact: build status, the axiom ledger and whether it covered every exported theorem, the execution-boundary ledger and whether it covered the whole import closure, a pre-import scan for `initialize` hooks, statement digests taken before and after the build, the kernel replay result and the view it ran in, and the status of four independent checks (fresh checker, independent kernel, lint, reproducible build).

`decide` is the meet of seven gates under `Outcome.combine`, which takes the more severe of `passed < inconclusive < failed`. A gate returns `failed` only on an observed violation and `inconclusive` only when the evidence it needs is missing. Because `failed` absorbs, a clean result on one ledger cannot cancel a violation on the other.

Three risk tiers select a profile:

| Tier | Axioms | `partial` | Exported-view fallback | Required checks |
|---|---|---|---|---|
| `v0Mech` | standard three | admitted | allowed | none |
| `v1Light` | standard three | rejected | allowed | fresh checker, lint |
| `v2Full` | none (Pure-`Init`) | rejected | not allowed | all four |

`implemented_by`, `extern`, `unsafe` and `initialize` hooks are rejected at every tier; no profile has a field that could admit them. The only compiler-provided implementation a profile may admit is a constructor-index implementation whose shape was checked against its inductive type.

## Results

137 theorems in `DualTrustGate/Theorems.lean` and `DualTrustGate/RedTeam.lean`, all axiom-free. The main ones:

- `passed_iff`, `failed_iff`: exact characterisations of the two decisive outcomes in terms of the evidence, with no reference to the gate decomposition.
- `sorry_always_fails`, `init_hook_always_fails`, `unverified_implementedBy_fails`, `extern_always_fails`, `unsafe_always_fails`, `spec_mismatch_always_fails`: each attack class fails under every profile.
- `clean_axioms_never_mask_boundary`, `clean_boundaries_never_mask_axiom`: the ledgers are independent in both directions, whatever policy governs the other one.
- `exported_fallback_never_waives_axiom`, `exported_fallback_never_waives_boundary`, `exported_fallback_never_waives_digest`, `fallback_never_waives_failure`: the timeout fallback can turn `inconclusive` into `passed`, but it never hides a failure.
- `decide_mono`, `tier_mono_passed`, `tier_mono_failed`, `v2_passed_passes_all_tiers`: a stricter profile never gives a better outcome. Passing at `v2Full` implies passing everywhere, and failing at `v0Mech` implies failing everywhere.
- `add_axiom_mono`, `add_boundary_mono`: recording another ledger entry never improves the outcome.
- `cascade_append`, `cascade_comm`, `cascade_passed_iff`, `cascade_escalate`: a chain of artefacts is order-independent and passes only if every link passes.
- `redteam_matrix`, `redteam_rejected_at_target`: 24 fixtures, each with its expected outcome at all three tiers, and none passes at the tier it targets.

`Outcome.combine` and the other matches are fully enumerated. In Lean 4.36.0, a wildcard that covers the constructors left over after an earlier specific pattern makes the match compiler use `propext`, and so do the generated `injEq` lemmas, which are switched off with `genInjectivity false`. `DualTrustGate/Audit.lean` lists every theorem with `#print axioms` and then walks every declaration of the `DualTrustGate` modules, auxiliary ones included, raising an error if any depends on an axiom. Its output is pinned in `axiom_audit.log`.

`verify_dual_trust_gate.py` is a standalone reference implementation using only the Python standard library. It ports the gates once and encodes `passed_iff`/`failed_iff` a second time, then compares the two over every axiom subset × every boundary subset × completeness flags (16,384 evidence values), and over every build × replay × init scan × digest pair × check vector (262,440 evidence values), at every tier. On top of that it checks the `combine`/`le` lattice laws, each gate's characterisation lemmas, tier and ledger monotonicity, `decide_mono` across all 972 stricter pairs in a 72-profile family, the cascade laws, and the red-team table. That table is parsed from `RedTeam.lean` and has to match row by row. The run makes 1,714,747 checks with no failures, and the certificate is byte-identical under `-B`, `-O -B` and `-W error`.

## Reproducing

```bash
cd studies/dual-trust-release-gate
lake build                                   # 0 warnings
lake env leanchecker --fresh DualTrustGate   # exit 0
lake env lean DualTrustGate/Audit.lean | diff - axiom_audit.log
python3 -I -B verify_dual_trust_gate.py      # VERDICT=PASS
sha256sum -c SHA256SUMS
```

## Layout

| File | Contents |
|---|---|
| `DualTrustGate/Types.lean` | Outcomes, ledgers, evidence, profiles, permission tables |
| `DualTrustGate/Policy.lean` | The seven gates, `decide`, `Stricter`, risk tiers, `cascade` |
| `DualTrustGate/Theorems.lean` | Lattice laws, gate characterisations, attack and monotonicity theorems |
| `DualTrustGate/RedTeam.lean` | Baseline, 24 fixtures, named attack theorems |
| `DualTrustGate/Audit.lean` | Axiom audit (imports `Lean`, not part of the library) |
| `axiom_audit.log` | Expected audit output |
| `verify_dual_trust_gate.py` | Independent reference verifier |
| `dual_trust_gate_certificate.json` | Verifier certificate |
