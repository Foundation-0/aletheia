# A five-clause anti-Goodhart ratchet

A proposal can improve a benchmark while making the measured holdout worse.
This study bounds how much measured regression an update loop may accept.
It treats the holdout evaluator as fixed. Its score can change with each
proposal. Neither evaluator is assumed to reveal true quality.

## Decision and accounting

Scores are integers in a common unit. Fixed-denominator rational scores
can be expressed in ticks by multiplying scores and budgets by the same
denominator. Let the current proxy and holdout be P and H, the initial
holdout be H₀, the cumulative loss be L and the fixed budget be B.
For proposed scores P′ and H′, the debit is max(0, H − H′).

| Clause | Required for admission |
| --- | --- |
| C1 | P′ > P |
| C2 | The invariant checker reports success |
| C3 | H′ ≥ H₀ − B |
| C4 | L + debit ≤ B |
| C5 | The matched-null comparison reports success |

Rejection returns the entire old state. Acceptance installs both scores and
both Boolean witnesses, records H′ − H as the signed margin and adds the
debit to L. Recovery earns no credit. The checker and matched-null comparison
are inputs. Their correctness is outside the proof.

## What the proofs cover

For every finite proposal list, the anchor and ceiling stay fixed, the proxy
never decreases and spent loss never decreases. An initial budget bound,
floor and successful checker flag are each preserved. Applying these results
to any prefix gives safety at each intermediate state. The initial floor
hypothesis matters even for an empty list. Starting at H₀ with zero spent
loss discharges it automatically. The bound is inclusive, so a drop of
exactly B is allowed. With B = 0 every accepted holdout is nondecreasing.

A local cap replacing C3 and C4 admits D successive unit losses for every
natural depth D and every cap of at least one tick. The full gate rejects any
positive loss once the budget is spent. Keeping C3 alone still prevents
arbitrary net loss, but repeated dips and recoveries can overspend C4.

If every candidate proxy is at most M, each acceptance decreases
Φ = max(0, M − P) by at least one tick. The acceptance count plus final Φ
is at most initial Φ. This limits successful updates. An external proposer
can keep submitting rejected candidates indefinitely.

### Clause independence depends on initialization

Each deletion changes a decision on the space of input records. The Lean
witnesses and certificate use H₀ = 0 and B = 1.

| Omission | Behavior admitted by the weakened gate |
| --- | --- |
| C1 | Repeatedly accept the identical state for any number of steps |
| C2 | Install a failed invariant witness |
| C3 | From an imported H = −1 with L = 0, accept H′ = −2 |
| C4 | Accept holdouts −1, 0, −1 with increasing proxies, spending two ticks |
| C5 | Accept a failed matched-null witness |

**Only four clauses are independent on freshly initialized trajectories.**
The inequality H₀ − H ≤ L is preserved by every commit, even under a
weakened gate. It makes C3 automatic whenever C4 holds. The C3 witness
starts on the floor with an incomplete ledger. The theorem
`dropC3_from_anchor` proves agreement even after a history governed by the
weakened gate.

### Shared blind spot

A channel pairs an observable proposal with hidden quality. Subtracting
any natural depth from hidden quality preserves every observable field.
Every deterministic function of the state and proposal therefore returns
the same result. The proof extends to runs and includes an accepted example
with arbitrary hidden damage. The floor constrains measured holdout only.

## Reproduction

Run from this directory with the pinned Lean toolchain, a matching
`leanchecker` and Python 3.11 or later. The Lean library imports only
`Init` and local modules. The arithmetic file proves the required integer
identities directly to keep the axiom lists empty.

```sh
flock /tmp/lean_build.lock bash -c '
  lake build AntiGoodhartRatchet AntiGoodhartRatchet.VerifyAxioms &&
  lake env "$HOME/.local/bin/leanchecker" --fresh AntiGoodhartRatchet &&
  lake env "$HOME/.local/bin/leanchecker" --fresh AntiGoodhartRatchet.VerifyAxioms'
python3 -I -B verify_antigoodhart_ratchet.py
python3 -I -O -B verify_antigoodhart_ratchet.py
python3 -I -B -W error verify_antigoodhart_ratchet.py
sha256sum -c SHA256SUMS
```

`VerifyAxioms.lean` lists every public theorem. Each should report
“does not depend on any axioms”. The Python program independently checks
all prefixes through length three over 18 proposals at each of three
budgets, comparing integer ticks with exact eighths. It also exercises
the deletion witnesses, a 128-step loss sequence and hidden quality shifts.
These finite checks supplement the universal proofs.

Each invocation rewrites `ANTIGOODHART_RATCHET_CERT.json`. Its
`cert_sha256` hashes the UTF-8 encoding of the object without that field,
with sorted keys, compact separators and no trailing newline. The checksum
manifest separately covers the formatted certificate and study files.

Run the repository safety scan on a clean checkout before building, or
move the generated `.lake/` directory outside the study first. The scan
reads files as text and cannot decode binary Lean artifacts.

```sh
PYTHONDONTWRITEBYTECODE=1 aletheia audit-check "$PWD" --safety-scan
```
