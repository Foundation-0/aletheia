# Four resistance claims from Math0

Does the evidence for “strictly lowers” still fit if someone supplies a proof
of “never increases”? Both theorems are present in the same valid Lean file.
Checking the file digest alone leaves this substitution undetected.

Each comparison holds for all positive rational resistances `a` and `b`.
The [ledger](claims.json) records the original docstring,
theorem header, qualified name and SHA-256 of the declaration through its
final newline.

| Claim ID | Expected comparison | Math0 witness |
| --- | --- | --- |
| `parallel_left` | ab/(a+b) < a | [parallel_lt_left](fixture/SeriesParallelResistance.lean#L142-L149) |
| `parallel_right` | ab/(a+b) < b | [parallel_lt_right](fixture/SeriesParallelResistance.lean#L151-L159) |
| `series_left` | a < a+b | [series_gt_left](fixture/SeriesParallelResistance.lean#L169-L179) |
| `series_right` | b < a+b | [series_gt_right](fixture/SeriesParallelResistance.lean#L181-L191) |

## Reproduce from the Aletheia checkout

The first two commands use Python 3.11+ and the standard library. The last
requires an absolute path to the `bin` directory of a trusted Lean 4.36.0
distribution containing `lean` and `leanchecker`. No command fetches data.

```sh
python3 -I -B studies/math0_claim_replay/replay.py
python3 -I -B tests/test_math0_claim_replay.py
python3 -I -B studies/math0_claim_replay/replay.py --lean-bin /absolute/path/to/lean-4.36.0-linux/bin
```

Use `--claims FILE` or `--source FILE` to check another copy against the
same pins. Exit 0 means every **requested** check succeeded. The JSON reports
the two outcomes separately.

- **Static binding** requires exactly the four rows and their fields. The
  adapter checks the whole file against its own pin before reading fixed
  line ranges. A changed helper, swapped theorem, weaker statement, or
  changed wording fails even if the claimant updates their hashes. The
  default result has `kernel_replay: "not_run"`.
- **Kernel replay** compiles the checked source bytes and the pinned
  [challenge](Math0Replay.lean) in an empty temporary directory. The
  challenge restates each inequality as cross-products of natural numbers
  and applies the named witness directly. Lean must refuse both
  `series_gt_left` and [parallel_le_left](fixture/SeriesParallelResistance.lean#L161-L163)
  at the strict parallel type. Both controls also have to type-check at
  their own types. Each of the four new theorems must report exactly
  `[propext]`. Finally `leanchecker --fresh --verbose Math0Replay` replays
  the module and its imports in a fresh Lean kernel environment. Any
  missing tool, timeout, error or unexpected report fails the requested run.

The comparison formulas were written separately from Math0's operators.
Replay uses Lean's own kernel and trusts the selected installation. The
English pairing is a frozen interpretation. `prose_entailment` stays
`not_assessed` even after successful replay. This is an author-run check,
with no claim of external review or independent acceptance.

## Source and scope

The fixture is a byte-for-byte copy of
[SeriesParallelResistance.lean at Math0 f194310](https://github.com/Foundation-0/math0/blob/f19431067fd71efa4540faccb4a250ad9f1cebfe/packages/series-parallel-resistance-lean/SeriesParallelResistance.lean)
with its [MIT license](fixture/LICENSE). Credit goes to the
SeriesParallelResistance Formalization Authors. This adapter covers only
these four comparisons. It leaves Aletheia's CLI and general manifest
and statement checkers unchanged.
