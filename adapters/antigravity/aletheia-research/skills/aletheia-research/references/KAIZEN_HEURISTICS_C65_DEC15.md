# Cycle-65 Discovery Heuristics (`KH-01` – `KH-04`)

Canonical reference codifying four empirical discovery and falsification heuristics crystallized across Dec 14–15, 2026 formalization, AlphaXiv Pulse 9, and Palomar inbound-portal waves. Stored in plugin `references/` (keeping `rules/AGENTS.md` untouched below its `24,000 B` cap) and indexed alongside `KAIZEN_CHANGELOG.md`.

---

## 1. `KH-01` — 2-Point Gauge Differencing

**Principle:** Before building an elaborate global model or hunting for an overarching closed form, evaluate the exact object at **two structurally adjacent gauge points** (two boundary specializations, two parameter values, two sibling sequences, or two consecutive moduli) and take their exact ratio, difference, or logarithmic derivative. Gauge artifacts (normalization constants, convention-dependent prefactors, base-dependent scalings) cancel identically on the first subtraction, exposing the bare physical or arithmetic invariant immediately.

**When to apply:**
- Comparing two sibling OEIS sequences, two parameter families ($r=1$ vs. $r=2$, $m=1$ vs. $m=2$), or two formalization branches whose conventions differ by an unknown prefactor.
- Scanning inbound certified problem banks (e.g., Palomar / OEIS / arXiv) where a single raw sequence obscures a universal structural law.

**Verified witnesses (Dec 14–15, 2026):**
- **All-$r$ Fuss–Catalan Burgers–Quasimodular (`Foundation-0/math0#112`):** Differencing the exact $r=1$ Catalan (`A355350`) and $r=2$ ternary (`A355360`) Burgers/quasimodular towers isolated the universal $r$-gauge factor $(r+1)$ and revealed the exact all-$r$ exponential Weierstrass–Padic Master Formula $H(z) = \exp\!\bigl(\sum_{k\ge 1} \frac{c_k}{k} z^k\bigr)$ in `AllRFussCatalan/WeierstrassPadic.lean` (`107/107` Pure-`Init` theorems, `[propext]`).
- **Palomar Inbound Portal Wave (`Portals 655–662`):** Evaluating unproved Bala $u_m(n), v_m(n)$ modulo $p^{3r}$ (`Portal 659`) and comparing $s=1,2$ against $s\ge 3$ immediately separated universal congruences from the sharp $s\in\{1,2\}$ wall without speculative fitting.

**Operational guard:** Always compute the two-point difference in exact arithmetic (`int` / `fractions.Fraction` / Lean `Nat`/`Int`/`Rat`), never in floating-point approximations where cancellation noise masquerades as structure.

---

## 2. `KH-02` — Anti-Numerology $k+1 \dots k+3$ Escalation

**Principle:** Never declare a pattern, law, congruence, or prime-divisibility rule at the highest degree $k$ where it was discovered or fitted. Immediately escalate exact computation to **$k+1, k+2, k+3$** — specifically crossing the first **structural threshold** (next composite index, next cusp-form weight, next dimension/codimension jump, or next prime modulus). Genuine theorems survive threshold crossings cleanly; numerological coincidences shatter immediately at $k+1$ or at the first composite/cusp boundary.

**When to apply:**
- After discovering any closed form, divisibility rule, sign pattern, or sharp bound verified on small cases $1 \dots k$.
- Before investing Lean formalization effort or publishing an empirical claim as a general law.

**Verified witnesses (Dec 14–15, 2026):**
- **Cube-completion & cusp-form onset (`math0#112`):** Escalating past $k=5$ into $k=6$ forced the exact cube-completion identity; escalating past $k=11$ into $k=12 \to 13$ crossed the Ramanujan $\Delta$ cusp-form threshold where weight-$12$ Eisenstein space is no longer 1-dimensional, proving why the exact all-primes $p \ge 5$ congruence holds modulo $p^2$ rather than collapsing trivially.
- **Prime vs. composite falsifier (`math0#112`):** Escalating Weierstrass–Padic $a_E(p)$ beyond $p \in \{5,7,11\}$ into $p \in \{13,17,19\}$ confirmed the exact Clausen–von Staudt $p$-adic valuation $v_p(c_{\mathrm{main}}) = 0$ (e.g., $a_E(13) = 231/54525952$) while simultaneously falsifying naive extension to odd composites $k \in \{15, 21\}$.
- **Sharp parameter walls (`Portal 659`):** Pushing Bala's modulus test from $s \in \{1,2\}$ up to $s \in \{3,4,5\}$ exposed the exact sharp wall at $s \in \{1,2\}$, preventing a false general conjecture.

**Operational guard:** Every proposed universal claim must pass at least three escalated exact tests ($k+1, k+2, k+3$) plus at least one deliberate **boundary-crossing adversary** (composite, cusp weight, or non-generic dimension) before entering a theorem statement.

---

## 3. `KH-03` — Covariant Inversion

**Principle:** When a forward map $x \mapsto y = F(x)$ produces tangled recurrences, coupled nonlinearities, or ill-conditioned Jacobians, do **not** attack the forward equations by brute force. Invert into the **covariant coordinate** where the governing operator diagonalizes, linearizes, or factorizes (Lagrange inversion, logarithmic/exponential straightening, spectral/free deconvolution, or Jacobian pre-inversion), solve the trivialized problem there, and transport exact certificates back to the original coordinates.

**When to apply:**
- Nonlinear tree/catalan/Burgers recurrences whose raw coefficients obscure multiplicative or $p$-adic structure.
- High-dimensional normalization, conditioning, or spectral estimation layers where raw coordinates mix scale and curvature.
- Inverse problems in free probability, optimization, or operator algebras where forward convolutions couple modes.

**Verified witnesses (Dec 14–15, 2026):**
- **Lagrange–Burgers & Weierstrass logarithmic straightening (`math0#112`):** Passing through the Lagrange–Burgers flow $\mathcal{L}_r$ and the covariant logarithmic map $L(z) = \log H(z)$ turned a nonlinear Fuss–Catalan recursion into an explicit termwise $p$-adic series (`WeierstrassPadic.lean`) whose Clausen–von Staudt residues prove the $\bmod\,p^2$ congruence for all primes $p \ge 5$ in pure `Init`.
- **Tangent-RMSNorm Jacobian pre-inversion (`LPI` Riemannian/geometry waves):** Pre-inverting the tangent-projection Jacobian before stepping eliminates scale-curvature coupling rather than compensating with ad-hoc step-size heuristics.
- **Free deconvolution (`Portal 651`):** Inverting into the $R$/$S$-transform covariant domain decouples additive and multiplicative non-commutative noise before recovering spectral invariants.

**Operational guard:** Whenever a proof or derivation stalls past two algebraic manipulations, explicitly ask: *"Under what exact invertible transform $T$ is the operator diagonal, additive, or constant?"* Verify the inverse identity $T^{-1}(T(x)) = x$ symbolically/formally before trusting downstream consequences.

---

## 4. `KH-04` — Errata-as-Portals

**Principle:** Treat every discrepancy — a broken primality claim, a failing lemma in a freshly posted preprint, a single counterexample bit, or a stale merge-conflict marker on a public branch — **not** as an embarrassing annoyance to quietly patch over, but as a **high-signal discovery portal**. An erratum pinpoints the exact seam where intuition diverged from truth; investigating *why* the mistake happened reliably yields a repaired theorem, a sharper boundary, or a clean standalone result.

**When to apply:**
- Whenever an independent exact-`int` / Lean / CI oracle disagrees with a narrative claim (ours or an external paper's).
- Whenever a repository audit, link check, or diff inspection uncovers a stray artifact or silent mismatch.

**Verified witnesses (Dec 14–15, 2026):**
- **Composite primality erratum (`Cycle 64 -> math0#112@c4fb241e -> 98cc62ad`):** An independent integer-factorization oracle caught that $109967 = 11 \times 13 \times 769$ and $32539 = 13 \times 2503$ were composite rather than prime in an early prose summary. Rather than patching quietly, tracing the factor $13$ linked cleanly back to the exact weight-$12$ / $p=13$ arithmetic verified in `WeierstrassPadic.lean`, and all upstream receipts and trackers were corrected with zero drift.
- **Live preprint counterexample & exact repair (`Portal 652`, `arXiv:2608.18892` Corollary 1.4):** Running an immediate `Law-3` exact-`int` check on Corollary 1.4 produced an explicit counterexample ($b_6(144) = 792577 \equiv 1 \pmod 3 \neq 0$) and immediately revealed the exact repaired identity $2^{dp-1} = \frac{1}{2}(p+1)^p$, converting a reading pass into a verifiable mathematical result.
- **Repository conflict-marker catch (`Cycle 63` `ground0` audit):** Auditing `main@5c05b8c8` surfaced unmerged `<<<<<<< HEAD` markers in public READMEs while confirming `PR #52@5865e3bf` was `MERGEABLE/CLEAN` (`0` markers), turning a routine status check into an actionable merge-hygiene gate.

**Operational guard:** Log every caught erratum with its **exact minimal witness** (prime factorization, counterexample integer, or exact file:line), verify the repair independently, and check whether the underlying structural obstruction opens a new queueable theorem or permanent lint rule.

---

## 5. Fast Checklist Before Promoting Any Empirical Claim

| Gate | Heuristic | Required Exact Witness |
|---|---|---|
| **G1** | `KH-01` 2-Point Gauge Differencing | Exact rational/integer ratio or difference across 2 adjacent gauge points cancels conventions. |
| **G2** | `KH-02` Anti-Numerology Escalation | Survives $k+1, k+2, k+3$ AND at least 1 threshold adversary (composite, cusp weight, or dimension jump). |
| **G3** | `KH-03` Covariant Inversion | Explicit invertible transform $T$ linearizes/diagonalizes the operator with verified $T^{-1}\circ T = \mathrm{id}$. |
| **G4** | `KH-04` Errata-as-Portals | Any oracle discrepancy is captured as a minimal witness, root-caused, repaired, and promoted to a regression guard. |
