# Tangential Aperture & Anti-Tunnel-Vision Protocol (`SOP-28` / `K-12`)

Operational specification for **The Aletheia Method** `SOP-28` (`K-12`): a formally verified anti-tunnel-vision mechanism that measures domain concentration across active research queues and frontier waves, enforces a mandatory orthogonal-aperture quota, and gates every cross-domain strike against **Law 5** vocabulary smuggling.

---

## 1. Motivation: Escaping Cluster Monoculture Without Metaphor Tourism

High-velocity discovery workflows naturally concentrate around whichever domain cluster yielded the most recent breakthroughs. Without structural damping, two symmetric failure modes emerge:

1. **Tunnel-Vision Concentration:** Allocating more than `3/4` (`75%`) of active slots inside the top-2 domain cluster hides high-leverage transfers sitting in adjacent fields (physics, metrology, connectomics, classical corpora, dynamical systems, coding theory, control, and economics) where the *exact same* bare operator solves an open bottleneck or exposes a sharp obstruction.
2. **Vocabulary-Only Smuggling:** Forcing cross-domain breadth via loose analogies without stripping disciplinary labels or attaching a falsifiable kill gate violates **Law 5** (zero smuggling) and **Law 4** (honest scope).

`SOP-28` couples three mechanical invariants so breadth and rigor reinforce each other:

1. **`K-12` Exact-$\mathbb{Q}$ Concentration Monitor** (`aletheia/tangential_aperture.py`),
2. **Mandatory `>= 20%` Orthogonal-Aperture Quota** (`>= 1` orthogonal strike per `5` frontier slots, `<= 4` consecutive same-cluster dispatches), and
3. **The 3-Step Bare-Form Tangential Transfer Gate** (`Stage A -> B` bare operator witness + strict target orthogonality + falsifiable exact-$\mathbb{Q}$ or matched-null kill gate).

---

## 2. Exact `K-12` Domain-Concentration & Herfindahl Monitor

Across $D \ge 3$ canonical orthogonal domain pillars (default $D = 5$: `ML/Quant/Kernels`, `Pure Math/Geometry/Lean`, `Physics/Materials/Metrology`, `Biology/Connectomics/History`, `Commercial/Systems/Tooling`), let active slot counts be $c_1, \dots, c_D \in \mathbb{N}$ with $T = \sum_{i=1}^D c_i$, $S = \sum_{i=1}^D c_i^2$, and $M_2 = c_{(1)} + c_{(2)}$ (sum of the two largest pillar counts). Using exact integer/rational (`fractions.Fraction`) arithmetic:

- **Top-2 Domain Share:** $s_2 = M_2 / T$; fires when $4 M_2 > 3 T$ ($s_2 > 3/4$).
- **Raw Herfindahl Index:** $H = \sum_i p_i^2 = S / T^2$; fires when $2 S > T^2$ ($H > 1/2$).
- **Normalized Herfindahl Index ($D \ge 2$):** $H^* = \frac{H - 1/D}{1 - 1/D} = \frac{D S - T^2}{(D - 1) T^2}$; fires when $2 D S > (D + 1) T^2$ ($H^* > 1/2$, which algebraically implies $H > 1/2$).
- **Orthogonal Strike Presence:** $O = T - M_2$ active items strictly outside the top-2 cluster; fires when $O = 0$.

When any trigger fires on a non-empty portfolio, `evaluate_concentration` emits `WARN` with `alert_code = "TUNNEL_VISION_ALERT"` and ranks the under-explored orthogonal pillars to target next. On any balanced multi-domain portfolio ($D \ge 3$ equal-weight pillars), `needs_tangential_aperture` is provably `False` (`PASS`).

---

## 3. Mandatory `>= 20%` Orthogonal Quota & Bounded Streak Scheduling

Under the `SOP-28` scheduling invariant (`verify_wave_schedule`):

- **Immediate `K-12` Escape:** Whenever `k12_alert = True`, the next frontier slot must dispatch an accepted orthogonal strike outside the active top-2 cluster, resetting the cluster monopoly streak to `0`.
- **Bounded Monopoly Streak (`<= 4`):** Even when `K-12` is quiet, no active top-2 domain cluster may monopolize more than `4` consecutive frontier dispatches; every `5`-slot window must contain at least `1` accepted orthogonal strike (`>= 20%` orthogonal quota).
- **Positive Orthogonal Entropy:** Every mixed active wave ($c \ge 1$ core and $o \ge 1$ accepted orthogonal strikes) maintains strictly positive exact Rényi-2 / Gini-Simpson orthogonal diversity $1 - \frac{c^2 + o^2}{(c + o)^2} = \frac{2 c o}{(c + o)^2} > 0$.

---

## 4. The 3-Step Bare-Form Tangential Transfer Gate (`Law 5` Anti-Smuggling)

A candidate tangential strike `(bare_operator, source_domain, target_domain, kill_gate)` passes `validate_tangential_strike` if and only if ALL THREE conditions hold:

1. **Label-Stripped Bare Operator (`Stage A -> Stage B`):** `bare_operator.label_stripped == True` and `bare_operator.has_exact_invariant == True`.
2. **Strictly Orthogonal Target Domain:** `target_domain ∉ active_top_two`.
3. **Falsifiable Exact-$\mathbb{Q}$ or Matched-Null Kill Gate:** `kill_gate.falsifiable == True` and `kill_gate.has_exact_q_or_matched_null == True`.

Any vocabulary-only analogy lacking a stripped bare-operator witness, targeting the saturated top-2 cluster, or missing a falsifiable exact-$\mathbb{Q}$/matched-null kill gate is rejected deterministically.

### Worked Cross-Domain Transfers

- **Quantum Spin-Chain Spectral Gaps × Spherical Riesz Duality:** Transferring slack-targeted local gauge-split relaxation and harmonic Riesz energy duality from spherical covering geometry into 1D frustration-free local Hamiltonian spectral-gap inequalities, gated by exact-$\mathbb{Q}$ sum-of-squares certificates or minimal dual obstructions.
- **Optical Modulo-ADC Phase Unwrapping × Hinged $SO(3)$ Alignment:** Transferring sparse-plus-low-rank modulo decomposition ($Y = Z + G + E \pmod{2\pi}$) with robust bivariate jet recovery and 2-chart Cayley–Rodrigues + Gram-SDP $SO(3)$ hinging into interferometric metrology and multi-mirror alignment under dead/spiked/clustered pixels and matched scrambled-phase nulls.

---

## 5. Adjacent-Discipline Serendipity Sweeps

Whenever `K-12` triggers or a new bare operator clears Stage B, periodic serendipity sweeps scan adjacent disciplines alongside the core pillars: condensed matter & statistical physics, structural connectomics & biology, optical metrology & precision manufacturing, classical & historical mathematical corpora (strictly Own-Terms-First), dynamical systems & geometry, coding & lattice theory, and control theory & exact market-clearing economics.

---

## 6. Machine-Checked Lean 4 Formalization (`TangentialApertureGate.lean`)

`studies/aletheia_sop28_formal/TangentialApertureGate.lean` proves **24 public theorems** in Pure-`Init` Lean `4.36.0` with **zero Mathlib**, **zero `sorry`/`admit`/`axiom`/`unsafe`/`native_decide`/`grind`/`simp`/`dsimp`/`omega`**, **literal `[]` axioms across all 24 theorems**, `lake build` `RC=0`, and `leanchecker --fresh RC=0`, paired with clean-room exact-$\mathbb{Q}$ / exhaustive verifier `studies/aletheia_sop28_formal/verify_tangential_aperture_formal.py`.
