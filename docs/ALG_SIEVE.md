# Algebraic fingerprint matching

Compare polynomials, symmetric matrices and integer sequences with a deterministic permutation test. A high score indicates shared features. Check the underlying invariants before interpreting a hit as an identity, a common origin or a mathematical equivalence.

## Run

```sh
aletheia alg-sieve --compile-only
aletheia alg-sieve --self-test --asan
aletheia alg-sieve --input tests/fixtures/alg_sieve.json --json-out result.json \
  --perms 10000 --seed 42 --alpha 0.05
```

The wrapper needs Python 3.11+ and a C11 compiler with signed 128-bit integers and checked arithmetic builtins. Set `CC` to select the compiler. The source, command and flags determine a SHA-256 cache key under `$XDG_CACHE_HOME/aletheia/bin` (default `~/.cache/aletheia/bin`). Sanitizer builds require the address and undefined behavior runtimes.

```python
from aletheia.alg_sieve import run_sieve

result = run_sieve("tests/fixtures/alg_sieve.json")
print(result["pairs_by_score"][0])
```

The API also accepts a dictionary. The CLI prints the packet when no output path is supplied and the Holm counts when a path is supplied. The native executable accepts two positional paths or `--input` and `--json-out`, plus the same numeric options. Use `--version` or `--self-test` separately. Defaults are 10,000 permutations, seed 42 and alpha 0.05.

## Packets

[The schema](../schemas/alg_sieve_v1.schema.json) describes both directions. Provide 1-64 objects per side under `source_objects` and `target_objects`. Legacy inputs can use `historical_objects` and `modern_objects` together. IDs must be unique per side and use ASCII letters, digits, underscores, dots or hyphens. The optional fields `domain`, `scholar_or_domain`, `century_ce`, `description`, `source_file` and `source_lines` do not affect scoring.

| Kind | Signed 64-bit integer data |
| --- | --- |
| `poly` | `coeffs` in ascending powers, degree 1-12 with nonzero last coefficient |
| `sym_matrix` | `dim` from 1 to 8 and exactly `dim²` flat row-major `entries` with exact symmetry |
| `sequence` | 4-128 consecutive `terms` |

The native parser accepts UTF-8 JSON under 1 MiB with integer numbers only. Duplicate keys, malformed data and overflow in essential exact calculations fail the run. The engine retries overflowing intermediate products for up to two polynomial elimination steps before reducing to signed 128-bit coefficients. Each `aletheia.alg_sieve_result.v1` packet lists fingerprints by side and all `source_id`, `target_id` pairs in descending score order. Ties retain input order.

## Read a fingerprint

Matrices use the Faddeev-LeVerrier characteristic polynomial with a Cayley-Hamilton check. Primitive polynomial remainders give the squarefree quotient and Sturm root counts. Twelve finite-field factorizations supply Frobenius cycle types.

* For degrees through four, `discriminant` uses checked integer arithmetic. Overflow sets `disc_overflow`. Unavailable values and square tests are null. A repeated root proves zero at any degree. Only positive perfect squares qualify. For an irreducible cubic over the rationals a square distinguishes the cyclic group from the symmetric group.
* `ramified_primes` lists primes through 97 with a leading coefficient drop or a common factor with the derivative after reduction. This polynomial-level screen can include primes from scaling or the index of an order. For example, the fixture's two cyclic cubics have discriminants 49 and 81 and prime lists [7] and [3].
* `deg_gcd` and `deg_sqfree_quot` describe repetition. Rational splitting of the repeated part uses modular lifting and exact divisibility. Null indicates no repeated part, no usable prime or arithmetic limits. For a cubic with a double and a simple root, `root_ratio` gives simple divided by double in lowest terms. A zero double root sets `double_root_zero` and leaves the ratio null. Different ratios suppress the affine match class and set `affine_collapsed_cusp` when affine equivalence holds.
* Sequence fingerprints include integer difference orders through eight and Berlekamp-Massey degrees modulo 101, 103, 107, 109, 113 and 127. For 2, 3, 5 and 7 the profile records the first positive vanishing difference order and shortest period verified over every available overlap with at least two cycles. A missing witness gives −1. Finite samples cannot establish an infinite recurrence.

## Scores and inference

Exact slot matches earn integer points. In addition to degree, repetition, real roots, cycle types, difference orders and recurrence degrees, the score awards 8 for equal known square status on simple-root polynomials, up to 24 for the floored scaled Jaccard overlap of their prime sets (zero for empty union), 24 for matching cusp ratios, and 8 per matching positive period or positive modular order. Repeated polynomials receive no credit for universal ramification.

SplitMix64 seeds xoshiro256**. Each draw permutes each target feature independently, either across all targets or separately within spectral and sequence groups. Each tail probability uses (draws scoring at least the observed score + 1) / (B + 1). Holm adjustment covers every pair separately for each null model. Decisions use exact fractions before six-place display rounding. A small adjusted probability can coexist with different prime lists or a failed affine test. Compare both null models and the match class.
