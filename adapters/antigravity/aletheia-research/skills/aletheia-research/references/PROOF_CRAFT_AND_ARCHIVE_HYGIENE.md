# Proof Craft & Archive Hygiene

Four habits for pure-mathematics proof work and for the archive that holds it. Each names the move, the failure it prevents and the cheapest exact check that catches a violation. All checks are deterministic and fit inside `V0` (mechanical checks only); `V1` (one short light read) and `V2` (full blinded audit) are reserved for what the escalation rule below sends there.

## Tactic 1 — Conserved defect & equality-cycle collapse

When a constraint acts with delay or slides along a strip, a window or a transfer state, the naive state space grows with the horizon and every larger instance looks like new evidence. Look instead for an integer defect that each transition changes by a nonnegative amount and that vanishes exactly at equality. The extremal configurations are then the zero-cost cycles, and the bound follows from how much defect each non-cycle segment is forced to pay. Conservation around faces (a curl-free assignment that integrates) often makes a second, smaller representation available at the first finite cut; demand an inverse map, or an inequality in each needed direction, before trusting it.

Track the strict-inequality branch separately. The equality case (every transition zero-cost) and the strict case (some block of a different length, or some positive-cost step) usually need different arguments, and lumping them hides the branch where the proof actually breaks. Tag every lemma with the branch it covers.

- **Before enlarging a finite search:** write down the integer statistic that must vanish at equality, then move the threshold one unit in each direction.
- **Deletion question:** which defect counts survive removing a complete period or phase, and does the removal preserve *every* prefix checkpoint?
- **Check:** recompute the defect exactly on the extremal witnesses and on one perturbation either side of the threshold.

## Tactic 2 — Pre-analytic support splitting & deletion-resistant slack

Settle the combinatorics before any analytic or asymptotic estimate: which supports coincide, which facets are active, where support equality permits splitting into independent pieces and where excess permits deletion. Frequently only the strict case is left for the analytic step (a log-form or convexity argument), and the estimate can be spent entirely on that missing implication. Treat a normalisation issue (rescaling, properisation, the choice of representative) as separate from the underlying assertion and pay for it separately.

Carry explicit positive slack in every witness. A construction attaining the bound with a stated margin survives deleting a small set, moving a boundary point or rounding; one that is tight everywhere collapses under the first perturbation and the bound goes with it.

- **Check:** delete one element and perturb one boundary parameter of the witness, recompute exactly, and confirm the inequality holds with the stated margin.

## Tactic 3 — Uniform-direction isolation & priced variance (the symmetry trap)

For a quadratic or linear functional over a symmetric family, split along the constant vector and its orthogonal complement first. The mean term is often exactly a Rayleigh quotient at the constant vector (a normalised sum over pairs, for instance), so its first and second moments can be computed exactly and used without importing a general theorem wholesale. Then price what was discarded: the Cauchy–Schwarz loss or spectral remainder on the complement, with its sign. Name the basis, the normalisation, the discarded directions and every sign that could flip.

Extremisers need not be symmetric. Probe equality and a nonsymmetric input together, early: a directed instance outside the self-adjoint class, a signed instance where positivity disappears, a sequence with internal zero blocks, repeated columns that allow cancellation. The obstruction usually lives on the face where an averaging or positivity assumption fails, and no amount of further enumeration over symmetric or positive examples rescues a universal statement that one such instance breaks.

- **Sharpness:** any coefficient called sharp needs a witness attaining it.
- **Stop rule:** once an exact counterexample breaks the universal statement, stop that exact conjecture; reopen only with an explicitly changed hypothesis or observable.
- **Check:** one nonsymmetric countertest per inequality, executed in exact arithmetic.

## Tactic 4 — Negative-test preservation & provenance-clean archiving

When a sufficient criterion fails, keep the failure. Archive the exact obstruction (the smallest witness, the degree or index where it breaks) beside the proof as an executable countertest that runs in the same suite as the positive checks. A failed sufficient test can coexist with a true positive statement; the archive has to show both, so that the next attempt does not re-try the dead route. Narrow the positive claim to what was proved and leave the unrestricted statement marked open.

Provenance belongs to the first source-matched theorem statement, its date and its commit. Refreshes, branch merges, CI updates, catalogue edits and mechanical moves are not new results. A proof file that is byte-identical across branches is one mathematical landing, however many commits carry it.

- **Count separately:** original statements, generalisations, proofs of prior results, retractions or withdrawals, code-only changes and migrations. A prior-art match moves an entry out of the new-results count; record the boundary that was actually gained.
- **Check:** first-add commit of the proof file (`git log --follow --diff-filter=A`), a SHA-256 of its content and the negative tests passing in the same run as the positive ones.

## Pre-flight checklist

| # | Item | Tier |
|---|---|---|
| 1 | Equality statistic written down; threshold moved one unit each way and recomputed. | `V0` |
| 2 | Equality and strict branches listed separately; every lemma tagged with its branch. | `V0` |
| 3 | Support equalities and active facets resolved before any analytic estimate; normalisation paid for separately. | `V0` |
| 4 | Witness slack stated numerically; one deletion and one boundary perturbation recomputed. | `V0` |
| 5 | Uniform direction isolated; discarded variance priced with its sign. | `V0` |
| 6 | At least one nonsymmetric countertest executed; every "sharp" coefficient has an attaining witness. | `V0` |
| 7 | Failed sufficient tests archived as executable countertests with the exact obstruction. | `V0` |
| 8 | First-statement commit and date recorded apart from refreshes and merges; content hash attached. | `V0` |

**Escalation.** Move to `V1` only when an item above cannot be settled mechanically and a genuine mathematical ambiguity remains. Move to `V2` only when the result crosses into a public paper or a flagship claim. No checklist item triggers an extra audit on its own.
