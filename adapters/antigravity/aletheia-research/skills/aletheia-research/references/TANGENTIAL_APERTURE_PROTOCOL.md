# Tangential Aperture & Anti-Tunnel-Vision Protocol (`SOP-28` / `CS-38` / `K-12`)

Canonical operational specification for **The Aletheia Method** `SOP-28` (`LPI-49`): a formally verified anti-tunnel-vision mechanism that continuously monitors domain concentration across active research queues and frontier waves, enforces a mandatory orthogonal-aperture quota, and gates every cross-domain tangential strike against **Law 5** vocabulary smuggling.

---

## 1. Motivation: Avoiding Local-Cluster Monoculture Without Diluting Rigor

High-velocity discovery swarms naturally gravitate toward whatever cluster yielded the last three breakthroughs (for example, quantization + kernel engineering or a single sub-branch of pure mathematics). Left unchecked, two failure modes follow:

1. **Tunnel-Vision Concentration (`CS-38a`):** Over-investing `> 75%` of active slots inside the top-2 domain cluster misses high-leverage transfers waiting in adjacent fields (physics, optical metrology, connectomics, classical corpora, dynamical systems, coding theory, control, and economics) where the *exact same* bare operator unlocks an open bottleneck or exposes a hidden obstruction.
2. **Undisciplined Metaphor Tourism (`CS-38b`):** Conversely, forcing cross-domain breadth via loose vocabulary analogies (*"X sounds like Y"*) without stripping domain nouns or attaching an exact falsifier violates **Law 5** (zero smuggling) and **Law 4** (honest scope).

**`SOP-28`** closes both failure modes simultaneously: **`K-12`** detects concentration mathematically, the **`>= 20%` orthogonal quota** (`>= 1` per `5` frontier slots) prevents any cluster from monopolizing `> 4` consecutive dispatches, and the **3-Step Bare-Form Tangential Transfer Gate** admits only non-smuggled, strictly orthogonal, falsifiable strikes.

---

## 2. Exact `K-12` Domain-Concentration & Herfindahl Monitor

Implemented in `scripts/epistemic_health_check.py` (`check_k12_tangential_aperture`, exact `fractions.Fraction` arithmetic, zero float thresholds) across $D = 5$ canonical orthogonal pillar clusters:

1. `ML/Quant/Kernels`
2. `Pure Math/Geometry/Lean`
3. `Physics/Materials/Metrology`
4. `Biology/Connectomics/History`
5. `Commercial/Systems/Tooling`

Given active pillar counts $c_1, \dots, c_D \in \mathbb{N}$ parsed from open rows (`QUEUED` / `IN_PROGRESS` / `READY`) of `cartography/EXPERIMENTATION_QUEUE.md` plus the latest `5` numbered frontier wave dispatches (`scratch/BRIEF_ASTRA_B*.md`), let $T = \sum_{i=1}^D c_i$, $S = \sum_{i=1}^D c_i^2$, and $M_2 = c_{(1)} + c_{(2)}$ (sum of the two largest pillar counts). Define:

- **Top-2 Domain Share:** $s_2 = \dfrac{M_2}{T}$, firing whenever $s_2 > \dfrac{3}{4} \iff 4 M_2 > 3 T$ (`> 75%`).
- **Raw Herfindahl Index:** $H = \sum_{i=1}^D p_i^2 = \dfrac{S}{T^2}$, firing whenever $H > \dfrac{1}{2} \iff 2 S > T^2$.
- **Normalized Herfindahl Index ($D \ge 2$):** $H^* = \dfrac{H - 1/D}{1 - 1/D} = \dfrac{D S - T^2}{(D - 1) T^2}$, firing whenever $H^* > \dfrac{1}{2} \iff 2 D S > (D + 1) T^2$ (algebraically $H^* > 1/2 \implies H > 1/2$).
- **Orthogonal Strike Presence:** $O = T - M_2$ active items strictly outside the active top-2 cluster, firing whenever $O = 0$.

Whenever any condition fires on a non-empty portfolio, `epistemic_health_check.py` emits **`K-12 WARN: TUNNEL_VISION_ALERT`** listing the exact rational shares and the lowest-populated orthogonal pillars to target next; on balanced multi-domain portfolios ($D \ge 3$ equal-weight pillars), `needsTangentialAperture = false` provably (`K-12 PASS`).

---

## 3. Mandatory `>= 20%` Orthogonal-Aperture Quota & Bounded-Streak Scheduling

Every frontier dispatch wave MUST obey the `SOP-28` scheduling invariant:

- **Immediate `K-12` Escape:** Whenever `K-12` fires (`TUNNEL_VISION_ALERT`), the next frontier slot MUST be an accepted orthogonal tangential strike outside the active top-2 cluster, resetting the consecutive cluster-monopoly streak to `0`.
- **Mandatory `>= 20%` (`>= 1` in `5`) Wave Quota:** Even when `K-12` is quiet, no active top-2 domain cluster may monopolize **`> 4` consecutive frontier dispatches**. At least `1` of every `5` consecutive frontier slots MUST be an accepted orthogonal tangential strike.
- **Strictly Positive Orthogonal Entropy:** Every mixed active wave ($c \ge 1$ core and $o \ge 1$ accepted orthogonal strikes) maintains strictly positive exact Rényi-2 / Gini-Simpson orthogonal diversity $1 - \frac{c^2 + o^2}{(c + o)^2} = \frac{2 c o}{(c + o)^2} > 0$.

---

## 4. The 3-Step Bare-Form Tangential Transfer Gate (`Law 5` Anti-Smuggling)

A candidate tangential strike `(bareOperator, sourceDomain, targetDomain, killGate)` is **ACCEPTED** if and only if ALL THREE gates hold simultaneously:

1. **Step 1 — Label-Stripped Bare Operator (`Stage A -> Stage B`):** Disciplinary nouns, coordinate choices, and surface metaphors are stripped (`labelStripped = true`), exposing a concrete coordinate-, unit-, and radix-free invariant, duality, obstruction, or algorithmic operator (`hasExactInvariant = true`).
2. **Step 2 — Strictly Orthogonal Target Domain:** `targetDomain ∉ activeTopTwoDomains` (`targetDomain ≠ top1 ∧ targetDomain ≠ top2`). Repackaging the same operator inside the already-saturated cluster does not satisfy the tangential aperture quota.
3. **Step 3 — Falsifiable Exact-$\mathbb{Q}$ or Matched-Null Kill Gate:** The strike carries an explicit falsifiable pass/fail criterion (`killGate.falsifiable = true`) verified via an independent exact-$\mathbb{Q}$ / Lean certificate or matched out-of-sample / quotient-safe null (`killGate.hasExactQOrMatchedNull = true`).

Any vocabulary-only analogy missing a Stage A->B bare-operator witness, targeting the saturated top-2 cluster, or lacking a falsifiable kill gate is **deterministically rejected** (`acceptTangentialStrike = false`).

### Live Proof-of-Concept Tangential Strikes (`LPI-49`)

- **Quantum Spin-Chain Gaps × Split-Gauge Riesz Duality (`B31`):** Transfers slack-targeted local gauge-split relaxation (`R_split`) and $S^3$ harmonic Riesz duality ($E_2(\sqrt{5}-2) = 68$) from spherical covering geometry into 1D frustration-free quantum spin-chain spectral-gap inequalities (Knabe / Gosset–Mozgunov) in `Foundation-0/point-charges`, gated by exact-$\mathbb{Q}$ SOS/dual certificates or minimal sharpness obstructions.
- **Optical Modulo-ADC Phase Unwrapping × Crease-Free Hinged $SO(3)$ (`B32`):** Transfers sparse-plus-low-rank modulo decomposition ($Y = Z + G + E \pmod{2\pi}$) with bivariate robust jet recovery and 2-chart Cayley–Rodrigues + Gram-SDP $SO(3)$ hinging into physical interferometric metrology and multi-mirror alignment in `aska-physical/optifab`, gated against Itoh/Poisson/median baselines under up to `25%` dead/spiked/clustered pixels and matched scrambled-phase nulls.

---

## 5. Adjacent-Discipline Serendipity Sweeps

Alongside the 5 core pillars, `@kaizen-core`, `@portal-keeper`, and frontier waves run periodic **adjacent-discipline serendipity sweeps** whenever `K-12` warns or a new bare operator clears Stage B, actively scanning:

- **Physics & Condensed Matter:** Frustration-free Hamiltonians, spectral gaps, Brillouin stability, coarse-graining lumpability, non-equilibrium steady states, and optical wave propagation.
- **Biology & Connectomics:** Real structural connectomes (e.g., Janelia MaleCNS Drosophila graphs), Dale's-law recurrent stability, dual-timescale endocrine/neural control, and bio-molecular folding/transport invariants.
- **Metrology, Optics & Precision Manufacturing:** Interferometric phase unwrapping, $SO(3)$ multi-mirror alignment, vector-CAD tolerance geometry, and exact-$\mathbb{Q}$ cost/BOM invariance.
- **Classical & Historical Corpora (`SOP-16`):** Primary mathematical/astronomical/geometric manuscripts (`Foundation-0/bayt-al-hikma`, classical heritage corpora) tested strictly `Own-Terms-First`.
- **Dynamical Systems & Geometry:** Geodesic retractions, $\mathrm{CAT}(0)$ flag spaces, discrete Hodge/curl decompositions, and bifurcation/crease obstructions.
- **Coding, Information & Lattice Theory:** Sphere coverings/packings, finite-field codes, Boolean Fourier sparsity, deterministic Cayley expanders, and zero-distortion vs. rate-distortion limits.
- **Control Theory & Economics:** Control barrier functions, Koopman observers, exact-$\mathbb{Q}$ market-clearing LP/LCP pricing, and Smith-rule `EV/cost` scheduling.

---

## 6. Formal Verification Inventory (`TangentialApertureGate.lean`)

Verified in Pure-`Init` Lean `4.36.0` (`studies/aletheia_sop28_formal/TangentialApertureGate.lean`, zero Mathlib, zero `sorry`/`admit`/`axiom`/`unsafe`/`native_decide`/`grind`/`simp`/`dsimp`/`omega`, **`24/24` literal `[]` axioms**, `lake build` `4/4` jobs, `leanchecker --fresh RC=0`, paired with clean-room exact-$\mathbb{Q}$/exhaustive verifier `verify_tangential_aperture_formal.py`):

| Group | Public Theorems (`24/24` Literal `[]` Axioms) | Verified Invariant |
| :--- | :--- | :--- |
| **K-12 Concentration Gate (9)** | `sop28_k12_fires_on_top_two_exceeding_three_quarters`, `sop28_k12_fires_on_norm_herfindahl_exceeding_half`, `sop28_k12_fires_on_raw_herfindahl_exceeding_half`, `sop28_norm_herfindahl_implies_raw_herfindahl`, `sop28_k12_exact_iff`, `sop28_k12_silent_on_balanced_portfolio`, `sop28_k12_fires_on_monopoly_portfolio`, `sop28_k12_fires_on_two_domain_duopoly`, `sop28_two_active_pillars_positive_portfolio_entropy` | Exact firing on `top2 > 3/4`, `H* > 1/2`, `H > 1/2`; `H* > 1/2 -> H > 1/2`; silent (`false`) on all balanced $D \ge 3$ portfolios; fires on all monopolies & duopolies; `sumSq < total^2` whenever $\ge 2$ pillars active. |
| **3-Step Law-5 Gate (8)** | `sop28_accept_iff_three_gates`, `sop28_reject_vocabulary_only_smuggling`, `sop28_reject_missing_bare_invariant`, `sop28_reject_tunnel_vision_top1`, `sop28_reject_tunnel_vision_top2`, `sop28_reject_unfalsifiable_kill_gate`, `sop28_reject_missing_exact_q_or_null`, `sop28_filter_strikes_all_sound` | Exact `↔` 3-gate acceptance; deterministic rejection of unstripped vocabulary analogies, missing bare invariants, saturated top-2 targets, and unfalsifiable/non-null kill gates; wave-filter soundness. |
| **Escape & Entropy (6)** | `sop28_k12_alert_forces_orthogonal_strike`, `sop28_step_preserves_streak_bound`, `sop28_schedule_bounded_streak`, `sop28_five_consecutive_slots_must_escape`, `sop28_five_slot_wave_positive_orthogonal_count`, `sop28_mixed_wave_strictly_positive_orthogonal_entropy` | `K-12` alert forces immediate orthogonal strike + streak reset `0`; monopoly streak `<= 4` forever; every 5 consecutive slots contain `>= 1` accepted orthogonal strike; mixed waves satisfy $c^2 + o^2 < N^2$. |
| **Non-Vacuity Witness (1)** | `sop28_b31_b32_tangential_wave_witness` | Live 5-slot wave witnessing `[8,2,0,0,0]` alert vs. `[2,2,2,2,2]` silent, `smugglingStrike` rejection, `B31`/`B32` acceptance, valid `SOP-28` schedule, streak `0 <= 4`, and orthogonal entropy `13 < 25`. |
