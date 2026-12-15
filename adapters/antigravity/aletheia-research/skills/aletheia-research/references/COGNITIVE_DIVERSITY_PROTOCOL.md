# Global Cognitive & Geographic Multi-Lineage Diversity Protocol (`SOP-26` / `K-13` / `LPI-55`)

Canonical operational specification for **The Aletheia Method** `K-13` (`LPI-55`): a formally verified anti-echo-chamber and frontier-budget discipline protocol that routes across all 9 external CLIs and 4 distinct cognitive/geographic model lineages, defaults FREE high-Pareto peers (`muse-ember-1.1`, `opencode/subq-savant-1.4-free` 4M context) for engineering and cross-org weaving, calibrates `codex/gpt-6.3-astra` strictly across four effort tiers (`medium < high < xhigh < ultra`), and enforces cross-lineage independent verification.

---

## 1. Motivation: Breaking Mono-Lineage Echo Chambers & Preserving Frontier Reserve

Unchecked multi-agent swarms drift toward a single comfortable model family (for example, routing 85%+ of external runs to `codex/gpt-6.3-astra` even for routine PR hygiene or corpus weaving). That creates two correlated failure modes:

1. **Cognitive & Geographic Echo Chamber (`K-13a`):** Models trained under one geographic research culture, curriculum, and RLHF alignment lineage share correlated blind spots, proof-search heuristics, and subtle failure patterns. True **Adversarial Multi-Basis Tomography (Law 3)** requires independent perspectives across distinct training traditions (North American, European, East Asian, and dedicated 4M long-context synthesis).
2. **Frontier Quota Exhaustion & `ultra` Overuse (`K-13b`):** Burning top-tier `gpt-6.3-astra` (and especially `ultra` effort) on routine engineering, scaffolds, PR hygiene, or long-context weaving starves genuine open frontier problems while leaving FREE high-Pareto standouts (`muse-ember-1.1` across 4 CLIs and 4M-context `opencode/subq-savant-1.4-free`) idle.

**`K-13`** solves both simultaneously via `data/model_pareto_db.json`, `scripts/select_pareto_model.py`, fail-open `scripts/epistemic_health_check.py`, and the Pure-`Init` Lean 4 proof artifact `studies/aletheia_k13_cognitive_diversity/CognitiveDiversityGate.lean`.

---

## 2. Four Canonical Global Cognitive & Geographic Lineages

Every active peer in `data/model_pareto_db.json` (`33` models) carries an explicit `"lineage"` tag across four distinct epistemic bases:

| Lineage Tag | Canonical Peers & CLI Routes | Distinct Epistemic Role |
| :--- | :--- | :--- |
| **`europe`** | `vibe/mistral-large-4-0` | European perspective — mathematical physics, systems architecture, clean algebraic framing, independent adversarial review. |
| **`east_asia`** | `qwen/qwen4-max` (ONLY via `qwen` CLI), `deepseek-v4-pro`, `deepseek-v4.1-flash`, `glm-5.3`, `hy4`, `mimo-v2.6`, `solar-mini4.5` | East Asian frontier math, theorem proving, combinatorial/exact-$\mathbb{Q}$ optimization, high-throughput workhorse auditing. |
| **`north_america`** | `codex/gpt-6.3-astra` (tiered reserve), `muse/ember-1.1` (FREE `<= 2026-12-15` across `muse`, `opencode`, `commandcode`, `hermes`), `muse/wonder-full-1.0`, `devin/fusion`, `devin/swe-2-1`, `claude/*` (strictly non-RL `H4`), `gemini-4-*` | Fast FREE Pareto engineering (`muse-ember-1.1`), deep weight-space/kernel engineering (`devin/fusion`), frontier math/physics reserve (`gpt-6.3-astra`), non-RL UI/FV/prose (`claude`). |
| **`long_context_4m`** | `opencode/subq-savant-1.4-free` (`4,000,000` ctx, FREE) | `#1` default for `cross_org_convergence`, `mega_context_weave`, and `corpus_braiding` — whole-repo/multi-org convergence weaving without chunk-amnesia. |

### Pareto Default Routing Rules (`scripts/select_pareto_model.py`)

- **Long-Context / Cross-Org Convergence Weaving (`cross_org_convergence`, `mega_context_weave`, `corpus_braiding`):** Ranks FREE `opencode/subq-savant-1.4-free` (`4M` context, `long_context_4m`) `#1` automatically, paired with a cross-lineage peer (`east_asia` or `europe`).
- **Fast Lightweight Engineering (`fast_engineering`, `pr_hygiene`, `scaffold_and_bench`, `routine_review`):** Ranks FREE `muse-ember-1.1` (`<= 2026-12-15`) `#1` automatically, paired with a cross-lineage peer (`east_asia` / `europe`).
- **Structural Cross-Lineage Triangulation:** When selecting panels (`--count >= 2`), `_sort_key` prioritizes distinct `"lineage"` BEFORE raw score tie-breaking inside the same tier and quality band, ensuring 2-slot and 3-slot panels triangulate across North America, Europe, East Asia, and 4M synthesis.
- **Frontier Reserve Lock (`frontier_reserve_only: true`):** `codex/gpt-6.3-astra` and `codex/gpt-6.3-astra-ultra` are excluded from all non-frontier, maintenance, PR hygiene, and corpus-weaving tasks.

---

## 3. Tiered `gpt-6.3-astra` Effort Calibration (`medium < high < xhigh < ultra`)

Every `gpt-6.3-astra` routing recommendation explicitly outputs `recommended_effort` and canonical launcher argument `gpt-6.3-astra#<tier>` (parsed natively by `scripts/ext_worker_run.py`):

| Effort Tier | Rank | Policy Scope | Default Eligible? |
| :--- | :---: | :--- | :---: |
| **`medium`** | `0` | Solid reasoning, coding, and verification tasks where Astra adds clear value over lightweight peers (`medium_reasoning`, `code_verify`). | Yes |
| **`high`** | `1` | **Default tier** for most strong math, physics, and kernel/engineering tasks routed to Astra (`hard_kernel_breakthrough`, `frontier_design`, `frontier_review`). | **Yes (Default)** |
| **`xhigh`** | `2` | Deep/complex research, multi-module Lean proofs, and hard cross-pillar synthesis (`frontier_open_problem`, `novel_proof`, `lean_proof`). | Yes |
| **`ultra`** | `3` | **Explicit reserve tier ONLY** for the hardest edge-case frontier challenges. **NEVER** selected by default; requires explicit `--effort-tier ultra`. | **No (`false`)** |

### Exact `ultra`-Budget Cap Invariant

Let $A \in \mathbb{N}$ be trailing total `gpt-6.3-astra` runs and $U \in \mathbb{N}$ be trailing `ultra`-tier runs. Unless explicitly frontier-flagged (`explicitFrontierFlagged = true`), the unflagged budget cap requires:

$$3 U \le A \quad \Longleftrightarrow \quad \frac{U}{A} \le \frac{1}{3} \quad (\text{for } A \ge 1).$$

Any non-`ultra` Astra run ($A \mapsto A + 1$) and any `3:1` batch ($(A, U) \mapsto (A + 3, U + 1)$) inductively preserves the cap; unflagged overuse ($3 U > A$) deterministically triggers `ASTRA_ULTRA_OVERUSE_WARN`.

---

## 4. Exact `K-13` Rational Equations & Fail-Open Advisory Telemetry

Implemented identically in `scripts/select_pareto_model.py --audit-recent-peers <scratch_dir>` and `scripts/epistemic_health_check.py` (`check_k13_cognitive_diversity`, exact `fractions.Fraction`, `O_NOFOLLOW` bounded 4 KiB reads over trailing `scratch/LOG_*` files):

Given trailing run counts $c_1, \dots, c_k \in \mathbb{N}$ across lineages with total $T = \sum_{i} c_i$ and squared sum $S = \sum_{i} c_i^2$:

- **Lineage Herfindahl Index:** $H_{\mathrm{lin}} = \dfrac{S}{T^2}$, violating `K-13` whenever $H_{\mathrm{lin}} > \dfrac{1}{2} \iff 2 S > T^2$.
- **Single-Region Share:** $\max_i \dfrac{c_i}{T}$, violating `K-13` whenever $\exists i,\, 2 c_i > T$ (`> 50%`).
- **Balanced Multi-Region Triangulation Guarantee:** Whenever every lineage carries share $\le \dfrac{1}{2}$ ($2 c_i \le T$), $H_{\mathrm{lin}} \le \dfrac{1}{2}$ holds unconditionally. Moreover, whenever $T \ge 1$ and $\ge 3$ lineages lie in the balanced band $\left[\dfrac{1}{6}, \dfrac{1}{2}\right]$ ($T \le 6 c_i \land 2 c_i \le T$), then provably:
  1. `activeLineages >= 3` (anti-monoculture),
  2. $H_{\mathrm{lin}} < \dfrac{1}{2}$ strictly ($2 S + 1 \le T^2$), and
  3. `k13Violation = false`.
- **Cross-Lineage Independent Review Soundness:** An independent verification panel `(authorLineage, reviewers)` is sound **if and only if** the combined set `(authorLineage :: reviewers)` spans `>= 2` distinct lineages; empty panels and homogeneous same-lineage self-reviews are deterministically rejected.
- **Fail-Open CI Contract:** In `epistemic_health_check.py`, `K-13` emits **ONLY** `"PASS"` or `"WARN"` (`advisory_only: true`) — **NEVER** `"ALERT"` — so historical Codex-heavy logs emit actionable guidance (`COGNITIVE_ECHO_CHAMBER_WARN` / `ASTRA_ULTRA_OVERUSE_WARN` + missing bench perspectives) without crashing CI or raising `alert_count`.

---

## 5. Formal Verification Inventory (`CognitiveDiversityGate.lean`)

Verified in Pure-`Init` Lean `4.36.0` (`$HOME/Projects/expedition/studies/aletheia_k13_cognitive_diversity/CognitiveDiversityGate.lean`, `prelude` + narrow `Init` imports ONLY [`Init.Data.Nat.Basic`, `Init.Data.List.Basic`, `Init.NotationExtra`], zero Mathlib, zero `sorry`/`admit`/`axiom`/`unsafe`/`native_decide`/`grind`/`simp`/`dsimp`/`omega`, **`27/27` literal `[]` axioms**, `lake build` `4/4` jobs, `leanchecker --fresh CognitiveDiversityGate RC=0` at **`148,064 KiB` / `144.6 MiB < 250 MiB` RSS**, paired with clean-room exact-$\mathbb{Q}$ oracle `verify_cognitive_diversity_formal.py` checking `3,643` finite-domain states across `3x -I/-O/-W`):

| Group | Public Theorems (`27/27` Literal `[]` Axioms) | Verified Invariant |
| :--- | :--- | :--- |
| **Lineage Equality (2)** | `lineageEq_true_iff`, `lineageEq_false_iff` | Explicit 16-case decidable equality soundness across all 4 geographic/cognitive lineages with zero axioms. |
| **Monoculture Violation (5)** | `k13_monoculture_herfindahl_eq_one`, `k13_monoculture_herfindahl_exceeds_half`, `k13_monoculture_violates_gate`, `k13_any_geographic_monoculture_violates_gate`, `k13_violation_exact_iff` | Any single-lineage monoculture (`n >= 1`) has exact $H_{\mathrm{lin}} = 1 > 1/2$, `activeLineages = 1`, and `k13Violation = true`; exact `↔` gate characterization. |
| **Balanced Triangulation (4)** | `k13_all_at_most_half_implies_herfindahl_le_half`, `k13_balanced_triangulation_anti_monoculture`, `k13_balanced_triangulation_strict_herfindahl_lt_half`, `k13_balanced_triangulation_passes_gate` | All shares `<= 1/2` implies $H_{\mathrm{lin}} \le 1/2$; `>= 3` lineages in `[1/6, 1/2]` guarantees `activeLineages >= 3`, strict $H_{\mathrm{lin}} < 1/2$, and `k13Violation = false`. |
| **Cross-Lineage Review (5)** | `k13_empty_review_rejected`, `k13_same_lineage_review_rejected`, `k13_cross_lineage_review_iff_ge_two_distinct`, `k13_distinct_reviewer_sound`, `k13_three_region_bench_always_sound` | Empty and homogeneous same-lineage reviews rejected; exact `↔` soundness iff `>= 2` distinct lineages; any 3-region bench (`NA`/`EU`/`EA`) sound for every author. |
| **Effort & `ultra` Cap (10)** | `k13_effort_tier_strict_ordering`, `k13_effort_tier_lt_trans`, `k13_effort_tier_lt_irrefl`, `k13_default_effort_never_ultra`, `k13_ultra_budget_cap_exact_iff`, `k13_ultra_budget_cap_rejects_overuse`, `k13_ultra_budget_cap_zero_ultra_ok`, `k13_ultra_budget_cap_preserved_by_standard_run`, `k13_ultra_budget_cap_preserved_by_three_to_one_batch`, `k13_ultra_budget_cap_explicit_frontier_allows` | Strict `medium < high < xhigh < ultra` chain; `isDefaultAllowed ultra = false`; exact `3 * ultraRuns <= astraRuns` cap, overuse rejection, standard/`3:1` inductive preservation, explicit frontier override. |
| **Non-Vacuity Witness (1)** | `k13_lpi55_global_diversity_witness` | Concrete instantiation contrasting `[27,0,0,0]` / `[29,1,1,1]` violations vs. `[2,2,2,1]` passing (`H_lin = 13/49 < 1/2`, `activeLineages = 4`), cross- vs. same-lineage reviews, and `ultra` cap boundary (`6` vs `5` for `u = 2`). |
