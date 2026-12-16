# Incremental $\mathbb{Z}$-Sets, `0hq/mean` CoC Differential Kernel, `-4/3` `TB-SDA` Counterterm & `LDLT`/`BF16`/Freivalds Exact Verification Gates

Self-contained, zero-dependency Python (`int` / `fractions.Fraction`) exact verification gate suite (`0` floats, `0` `ast.Div`, `0` `ast.Pow`, `0` bare `assert`, `20/20` adversarial R5 controls).

## Four Exact Verification Gates

1. **Incremental $\mathbb{Z}$-Set `delta_distinct`, Lineage & Foreign-Key Containment:**
   - Exact Abelian group laws, bilinear equijoin, linear filter/projection, `distinct` nonlinearity, naive negative-weight phantom bug (`-1 -> +1`) vs retraction-safe `delta_distinct`, signed `i64` wrap separation vs unbounded integers, negative-cycle period-2 oscillation vs stratified DAG convergence, `120` mixed Insert/Update/Delete/Modify transactions proving incremental == batch equivalence with acyclic derivation lineage, and `>= 9/10` FK containment (`9/10` pass vs `4/5` reject) plus dense `1..N` surrogate-ID ambiguity detection.
2. **`0hq/mean` CoC Differential Kernel & Exact Rational/Welford Merge:**
   - Clean-room 8-op Calculus of Constructions (`CoC`) kernel certifying `220` distinct AST pairs (`proved = 106`, `not_proved = 114`, `inconclusive = 0`), rejecting `Type : Type` and open-scope axiom smuggling, and verifying de Bruijn shift/substitution round-trips under a binder.
   - Exact $\mathbb{Q}$ weighted-mean associativity, shift-invariant variance decomposition, Chan parallel Welford merge, Euclidean carry conservation vs truncating integer division (`2 != 3`), checked `i64` overflow rejection, and 53-bit IEEE-754 binary64 catastrophic cancellation separation (`exact = 6` vs `naive_bin64 = 0`).
3. **`-4/3` `TB-SDA` Shared-Basis Cutoff Counterterm Audit:**
   - Exact additive and multiplicative cancellation of bare `O(g^4)` `+4/3` shared-basis truncation drift via the `-4/3` counterterm, exact telescoping UV sum $\sum_{j=1}^{16} \frac{4}{3j(j+1)} = 64/51$ with residual `-4/51`, and universal `>= 2/3` omission obstruction floor.
4. **Exact `LDLT` SPD Guard, `BF16` Residual Stagnation & `GF(2^61 - 1)` Freivalds:**
   - Exact rational `LDLT` SPD guard separating `H_exact` (`det = 1795/65536`) from IEEE-754 RNE `BF16`-rounded indefinite `H_bf16` (`det = -1/4096`), catching `BF16` associative swamping (`64`), separating exact 2-step CG (`r_final_sq = 0`) from 10-step `BF16` silent stagnation (`reported = 2153/262144 < 1/100` vs `true = 93433/4096 > 3 ||q||^2`), and verifying `GF(2^61 - 1)` Freivalds clean pass and single-entry bit-flip detection.

## Reproducing All Checks

```bash
cd studies/zset_coc_tbsda_audits

# 1. Exact pure-Q verification and disk parity across all 3 isolated modes
PYTHONDONTWRITEBYTECODE=1 python3 -I -B verify_zset_coc_tbsda.py --check > /tmp/zct_b.json
PYTHONDONTWRITEBYTECODE=1 python3 -I -O -B verify_zset_coc_tbsda.py --check > /tmp/zct_ob.json
PYTHONDONTWRITEBYTECODE=1 python3 -I -B -W error verify_zset_coc_tbsda.py --check > /tmp/zct_we.json
cmp -s /tmp/zct_b.json /tmp/zct_ob.json && cmp -s /tmp/zct_b.json /tmp/zct_we.json

# 2. Adversarial R5 and boundary unit suite
PYTHONDONTWRITEBYTECODE=1 python3 -I -B test_zset_coc_tbsda_r5.py
```
