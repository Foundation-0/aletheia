# Transitive definitions for `claims-lock`

## Overview

A source-text lock notices when the text of a claim changes. It cannot notice when the claim keeps its text but changes meaning. For example, `theorem three_small : small 3` stays the same while `small` is edited in a dependency, in an instance, in a notation, or in the toolchain.

This prototype closes that gap. It asks Lean for every constant a statement reaches, prints each one in its elaborated form, and hashes them. If today's hashes differ from the recorded ones, the lock names which definition moved. A theorem contributes only its statement, so proofs can change freely. Bound-variable names, comments and unused definitions do not matter.

It does not say whether a proof is valid. Kernel replay stays a separate gate, and the last row of the table below shows why.

An optional second check runs `con-leche --compare` between a challenge file and a solution file. It catches edits the digest lock would also catch, and it has two traps, handled below.

Equivalence is structural, not definitional. `Base.step + 3` and `3 + Base.step` count as different although they compute the same number. To accept such a change, regenerate the lock.

## Results

Fifteen cases on a three-module project, Lean 4.37.0. The text-lock column is the `claims-lock` of the open pull request that adds it (#171).

| Case | Text lock | Digest lock | `con-leche --compare` |
|---|---|---|---|
| unchanged; new proof; renamed bound variable; comment; unused definition changed | accepts | accepts | accepts |
| helper value; helper two modules down; instance; structure field dropped | accepts | refuses | refuses |
| notation changed | accepts | refuses | refuses |
| helper replaced by an equal one | accepts | refuses | refuses |
| claim weakened to `True` | refuses | refuses | refuses |
| `sorry` or axiom in a dependency | accepts (run without `--axioms`) | refuses | refuses |
| proof the kernel never checked | refuses (the planted code sits in the scanned file) | accepts | refuses |

Two traps in `con-leche --compare`, both reproduced by the test:

1. Exit status 0 can mean nothing was compared. A challenge that carries its own proofs is accepted even when definitions differ. `compare_verdict` requires the line "justified by the solution" for every claim.
2. A shared import hides an edit. If challenge and solution import the same changed file, they agree. Only the digest lock remembers the old definition.

## Technical receipts

Files:

- `TransitiveDigest.lean`: walks the constants a statement reaches (`import Lean` only).
- `claims_lock_transitive.py`: hashing, comparison and verdicts. Standard library only.
- `test_claims_lock_transitive.py`: the planted-fault test.

Run (needs a Lean 4.37 or later toolchain that ships `con-leche`):

```
python3 -I -B test_claims_lock_transitive.py --lean-bin <toolchain>/bin [--claims-lock-src <checkout with claims_lock.py>]
```

`--claims-lock-src` is optional. With it, each case also goes through the text lock, which fills the first column.

Results at submission: all 15 cases give the table above, plus five tamper and trap checks (self-proving challenge, shared edited import, edited digest, removed claim, changed schema). The run passes in `-I -B`, `-I -O -B` and `-I -B -W error` with byte-identical output, 12 to 15 s each, no bare `assert`. Lock root `cb7d1dbcb8a93487309ea4b496863643ea476c195706f4e9808ab7becab3412b`. Receipt `cdcbbf20ffa205142192e6241c30226d8bf6de33eb5d13cce101793b74125817`.

Scale: one Mathlib statement (`riemannZeta_one_sub`, Lean 4.33.1) reached 4,980 constants, taking 15 s to export and 1.6 s to hash. For Mathlib projects, one digest per external module is the recommended next step. The prototype does not do this yet.

Limits:

- The digest trusts Lean's reader for `.olean` files and trusts that they were built from the sources. CI should build from clean.
- A Lean upgrade may change core definitions, so the lock must be regenerated then.
- It pins what a definition is, not whether it is the right one. Sanity theorems address that.
- Compiler-only attributes such as `implemented_by` and reducibility hints are not hashed, because the kernel does not read them.

Planned integration, not in this PR: `claims-lock generate --transitive`, `verify --transitive` and `verify --challenge FILE`, reusing the findings and error types of `claims_lock.py`, with the 15 cases in CI.

Sources: `elliotglazer/diophantine-z-q` (challenge files and the `con-leche --compare` step; no licence file at its root, so cited and no code taken); `anthropics/crypto-notes` `tools/lean` (elaborated-term hashing).
