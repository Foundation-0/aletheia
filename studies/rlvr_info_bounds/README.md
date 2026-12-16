# RLVR Information-Theoretic Bounds & Anti-Goodhart Airlock — Pure-`Init` Lean 4.36.0 & Pure-$\mathbb{Q}$ Study

Self-contained, zero-dependency Python (`int` / `fractions.Fraction`) and pure-`Init` **Lean 4.36.0** (`0` Mathlib, `0` external dependencies, `0` `sorry`, `0` `Classical.choice`, `0` `propext`, `0` `Quot.sound`) formalization and verification suite (`20/20` zero-axiom theorems, `20/20` adversarial R5 negative controls).

## Five Verified Pillars

1. **1-Bit Channel Capacity, Fisher Collapse & Empirical `L_ans` Anchor (`4` Lean theorems):**
   - Exact Bernoulli logit Fisher bound `I_bin(p) = p(1 - p) <= 1/4`, bits-per-token ceiling `1 / (K * T)`, Cramér-Rao lower bound `>= 4 / K`, non-vanishing smooth target-answer log-probability sensitivity `1 - q > 0`, and `d = 5` orthogonal AST localization lanes vs 1-bit pigeonhole collapse.
   - Verified against the pinned self-contained empirical anchor (`empirical_lans_anchor.json`): binary `acc_01` (`zero_grad_frac = 1`, `snr = 0`, `accepted = 0/5`) vs smooth `L_ans` (`zero_grad_frac = 0`, `snr > 11`, `cos_sub > 9999/10000`, `accepted = 5/5`, `spearman > 95/100`, permutation variance ratio `> 30`).
2. **Long-Horizon Collective Punishment (`15,999x` at `T = 8,000`) & `120` `8k`-Step Traces (`4` Lean theorems):**
   - Exhaustive `2^T` (`T = 1..10`) and universal closed-form proof that terminal REINFORCE variance equals `(2T - 1) / 4 = Omega(T)` while step-localized causal credit stays `1 / 4 = O(1)` (`15,999x` variance cut at `T = 8,000`).
   - Horizon-independent `NFPO` product envelope `[(1 - eps)^N, (1 + eps)^N]` (`N = 8, eps = 1/5`) and `120/120` deterministic `8,000`-step traces isolated with `0` outside-anchor inflation (`959,880` terminal misattributions vs `0` localized).
3. **`pass@k = 0` Exploration Deadlock & Rényi-2 Collapse (`4` Lean theorems):**
   - Universal zero-gradient fixed point when `p_win = 0` (`pass@K = 0` for `K in {1, 2, 4, 8, 16, 32, 64}`), positive-reinforcement subset mass & Rényi-2 collision growth, purity-conditioned global collision increase (`N_eff` collapse and `pass@8 - pass@1` collapse), plus explicit transient non-monotone counterexample `[1/4, 1/4, 1/2]` proving necessity of the purity condition.
4. **Constructive Goodhart `eps = 1/1000` Loophole & 4-Gate Airlock (`4` Lean theorems):**
   - Explicit `eps = 1/1000` Goodhart exploit (`proxy = 1, true = 0, outside = 144`) halted via `LATCH_HALT` (Ring-0 section lock, AST canonical digest, exact Pythagorean latch, fixed-compute survival bound, hash-chained ledger) while admitting clean repair (`KEEP`).
   - Exact `m = 5` orthogonal R5 loophole intersection `= 0` (`[31, 15, 7, 3, 1, 0]`) and exponential detection lower bound `>= 1 - (1 - q)^m` (`>= 31/32` at `m = 5`, `>= 1023/1024` at `m = 10`).
5. **Static-Scalar Non-Stationarity, Non-Convex Pareto, MDL & Tomography (`4` Lean theorems):**
   - Distribution-shift order reversal (`D1 = (4/5, 1/5)` -> `D2 = (1/5, 4/5)`, `37/50 > 13/50` reversed), non-convex Pareto `(2/5, 2/5)` linear-scalarization impossibility across `120` weight pairs, MDL `192`-bit capacity preference over `1024`-bit memorizer (`73/250 < 128/125`), and `2`-basis `det = -2` tomography separability.

## Reproducing All Checks

```bash
cd studies/rlvr_info_bounds

# 1. Live Lean 4.36.0 lake build + leanchecker --fresh + VerifyAxioms + pure-Q checks
PYTHONDONTWRITEBYTECODE=1 python3 -I -B verify_rlvr_info_bounds.py --live-lean --check > /tmp/rlvr_b.json
PYTHONDONTWRITEBYTECODE=1 python3 -I -O -B verify_rlvr_info_bounds.py --live-lean --check > /tmp/rlvr_ob.json
PYTHONDONTWRITEBYTECODE=1 python3 -I -B -W error verify_rlvr_info_bounds.py --live-lean --check > /tmp/rlvr_we.json
cmp -s /tmp/rlvr_b.json /tmp/rlvr_ob.json && cmp -s /tmp/rlvr_b.json /tmp/rlvr_we.json

# 2. Full unit, AST hygiene, and 20/20 R5 negative-control suite
PYTHONDONTWRITEBYTECODE=1 python3 -I -B test_rlvr_info_bounds_r5.py
```
