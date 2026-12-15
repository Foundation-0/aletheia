1. **Equality queries lose structure.** For a uniform target among $N=2^d$
   bit strings, querying a fixed permutation until PASS costs $(N+1)/2$
   on average and $N$ in the worst case. Inferring the last candidate
   takes exactly $N-1$ failures in the worst case. Starting at zero and
   flipping the first reported mismatch costs $1+d/2$ on average and
   at most $d+1$ including confirmation. The mean ratio exceeds 2048 at
   $d=16$ and equals one at $d=1$. An XOR mask recovers every bit in one
   call, followed by one confirmation. The lower bound concerns equality
   queries only. Arbitrary binary questions can split the candidate set.
2. **Prefix conditioning removes suffix noise.** With prior $(3/5,2/5)$,
   scores $(2/5,-3/5)$ and baseline $b=E[R]$, replacing $(R-b)s_A$ by
   $(p_A-b)s_A$ preserves the mean $6(p_G-p_B)/25$. On the five trees
   below, scalar advantages sometimes have the wrong sign. Conditional
   advantages always have the correct sign. The variance reduction is
   $\sum_a \pi_a s_a^2 p_a(1-p_a)$. Both inversion probability and
   variance reduction vanish at $(1,0)$.
3. **Sharpening reverses the ranking.** For four or five modes with task
   weights proportional to $(2,1,\ldots,1)$, normalize the weights raised
   to $\beta=1,2,3,4,6$, then compare with full collapse onto the head.
   Pass@1 strictly increases at every step. Pass@8 and Pass@16 strictly
   decrease. Collapse achieves only $2/(M+1)$ for every positive budget.
   With a single task, raising success from $1/3$ to $2/3$ improves every
   positive budget.

| $p_G$ | $p_B$ | Wrong-sign probability | Variance reduction |
|---|---|---|---|
| 3/4 | 1/4 | 1/4 | 9/200 |
| 4/5 | 1/5 | 1/5 | 24/625 |
| 7/8 | 1/8 | 1/8 | 21/800 |
| 2/3 | 1/3 | 1/3 | 4/75 |
| 9/10 | 2/5 | 11/50 | 27/625 |

## What the coverage floor rescues

Write $r=M-1$, with integer head and per-tail masses $h,t$ and
$D=h+rt$. Mixing in one fifth uniform gives masses
$H=4Mh+D$ and $T=4Mt+D$. The mixture beats the base at Pass@1 exactly
when $H>2T$. For simultaneous improvement at budget $k$, also require
a smaller weighted miss probability than the base $(2,1)$, where

$$
L_k(h,t)=\frac{2(D-h)^k+r(D-t)^k}{(r+2)D^k}.
$$

For both mode counts, all four sharpened mixtures with $\beta>1$ retain
a strict Pass@1 gain over the base and have full support. For any
supported integer policy, $L_k\le D/(k+1)$, so Pass@k tends to one.
At finite budgets Lean additionally checks that the mixtures improve
Pass@2 for $\beta=2,3,4$ and lose at $\beta=6$. All four lose at 8 and 16.
Full support alone cannot guarantee simultaneous finite-budget gains.

## Reproduce from the repository root

Lean 4.36.0 imports only `Init`. The proofs use integer numerators and
cross multiplication. For conditional probabilities with common denominator
$t$, the tree means use denominator $125t^2$ and variances use its square.
Python 3.11+ uses only the standard library and exhaustively checks the
query strategies at dimensions 2, 4, 6 and 8.

```sh
flock /tmp/lean_build.lock bash -lc 'cd studies/scalar-outcome-three-walls/lean && lake build && lake env "$HOME/.local/bin/leanchecker" --fresh ScalarOutcomeThreeWalls && lake env lean VerifyAxioms.lean'
"$HOME/.local/bin/aletheia" audit-check studies/scalar-outcome-three-walls
cd studies/scalar-outcome-three-walls
python3 -I -B verify_scalar_outcome_three_walls.py
python3 -I -O -B verify_scalar_outcome_three_walls.py
python3 -I -B -W error verify_scalar_outcome_three_walls.py
sha256sum -c SHA256SUMS
```

Expect 82 empty theorem dependency reports and 528 Python checks with
zero failures per run. The verifier hashes sorted, indented JSON with a
final newline in memory. The expected SHA-256 is
`1b7fa1f15e07bc90f658cf709185183d0c6f65d6dc240f1350af72e303bdf898`.
