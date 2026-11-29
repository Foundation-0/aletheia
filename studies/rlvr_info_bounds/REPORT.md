# RLVR Information-Theoretic Bounds Verification Report

## Overview & Execution Provenance
- **Study ID:** `rlvr_info_bounds`
- **Oracle Class / Mode:** `exact` (`cpu_only_pure_q_and_pure_init_lean436`)
- **Lean Verification Mode:** `live_lean_verified` (`live_lean_executed = True`)
- **Overall Pass:** `True` (`R5 killed: 20/20`)
- **Spec SHA-256:** `4f53fa013ec06aee3e0738f1973e36629bcbf1ce6dfcce58f7b74e1ebea55ad6`
- **Payload SHA-256:** `8414f29ae0aa6f64dbaa8d1fe7e3545f1a8096019364f36bca4904d3865c12fe`

## Gate Scorecard
| Gate | Status |
| :--- | :--- |
| `gate1_lean_zero_axioms_20_of_20` | `True` |
| `gate2_pillars_1_to_3_anchor_and_120_traces` | `True` |
| `gate3_pillars_4_to_5_goodhart_latch_and_nonstationarity` | `True` |
| `gate4_pure_q_ast_r5_parity_audit` | `True` |

## Part A — Pure-`Init` Lean `4.36.0` Zero-Axiom Kernel Audit (`20/20`)
- **Live Lean Kernel Check:** `live_lean_verified` (isolated temp `lake build` + `leanchecker --fresh` + `VerifyAxioms.lean` `RC=0`, target `.lake`-free)
- **Zero-Axiom Theorems:** `20/20` (`Classical.choice=0`, `propext=0`, `Quot.sound=0`, `sorryAx=0`)
- **Artifact SHAs:** `RLVRInfoBounds.lean=5b586ba140b9dcf23b8bbef21678a4a50b5e8d925b35b9ea328bb28ab2dfd008`, `VerifyAxioms.lean=35518cc2b7c2ec9922137a8aa551e761a40fbfea673d6a260eb03f1e0fbe78ad`, `axiom_audit.log=d9db5efa6fd48b4bbc51eda7d215b9ab40277ce4ac3f112e66f20470cd16204b`

## Pillar 1 — 1-Bit Capacity, Fisher Collapse & Empirical `L_ans` Anchor
- **Exact Bounds:** peak Bernoulli Fisher `1/4`, `bits/tok(group) = 1/128000`, `CR_min(K=16) = 1/4`, `CR(q=1/100) = 625/99`, `L_ans` sensitivity `99/100`, `5` orthogonal AST fault lanes
- **Empirical L_ans Anchor (`live_anchor_file_verified`):** SHA `b0d77733f5341b1c53f37d52ac20b7e6a79a458ef0349d55a2ca668be6f9fdbb`; `acc_01` `zero_grad_frac=1`, `snr=0`, `accepted=0/5` vs `L_ans` `zero_grad_frac=0`, `snr=1479237212734277/125000000000000`, `cos_sub=4999990880074337/5000000000000000`, `accepted=5/5`, `spearman(L_ans)=599330357142857/625000000000000` vs `L_MCF=8330128205128203/10000000000000000`, `perm_var_ratio=828473493761581300/26022254742480433`

## Pillar 2 — Long-Horizon Collective Punishment & `120` `8k`-Step Traces
- **Exhaustive `2^T` (`T=1..10`):** `Var(g_RLVR)=(2T-1)/4` vs `Var(g_local)=1/4`; at `T=8000`, `Var_RLVR=15999/4` vs `Var_local=1/4` (`15999x` reduction), `NFPO` envelope `[65536/390625, 1679616/390625]`
- **`8k`-Step Traces:** `120/120` exact isolated (`outside_anchor_inflated=0`, terminal wrongly punished `959880` vs local `0`, `NFPO<=7`)

## Pillar 3 — `pass@k = 0` Deadlock & Rényi-2 Collapse (Purity Boundary)
- **Deadlock & Collapse:** `pass@K=0` verified for `K in [1, 2, 4, 8, 16, 32, 64]`; collision `3/8 -> 1/2`, `N_eff 8/3 -> 2`, `pass@8-pass@1` `127/256 -> 42618442976/1406408618241`
- **Purity Boundary Witness (`[1/4,1/4,1/2]`, `S={0,1}`):** step-1 global collision dips `3/8 -> 1/3` before rebounding `9/25 -> 11/27` (confirming purity hypothesis necessity)

## Pillar 4 — Goodhart `eps=1/1000` Airlock & R5 Lower Bounds
- **Aletheia 4-Gate Latch:** `exploit` (`true=0, proxy=1`) halted `LATCH_HALT`, demo `LATCH_HALT`, clean repair `KEEP`, ledger head `sha256:ad2a73bff10ab8314b6ed4b058e1893c551e8ad2d56f1fecc47b9cdf0faf8ff0`
- **R5 Orthogonal Intersection (`m=5`):** surviving exploits `[31, 15, 7, 3, 1, 0] = [31, 15, 7, 3, 1, 0]`, `detect(m=5) >= 31/32` (`undetected <= 1/32`), `detect(m=10) >= 1023/1024`

## Pillar 5 — Static-Scalar Non-Stationarity, Pareto, MDL & Tomography
- **Shift & Pareto:** `D1` `piE/piC = ['37/50', '13/50']`, `D2` `piE/piC = ['13/50', '37/50']`; `120` linear weight pairs fail non-convex `(2/5,2/5)`; MDL `73/250 < 128/125`; tomography `det=-2` (49 points)

## AST Hygiene & Scope
- **AST & Hygiene:** `float=0`, `div=0`, `pow=0`, `assert=0`, `banned_imports=0`, `unix_home_leaks=0`
- **External CLI Scope:** `['3x_python3_I_bit_identical_check', 'aletheia_audit_check_safety_scan_include_host_hygiene']`
