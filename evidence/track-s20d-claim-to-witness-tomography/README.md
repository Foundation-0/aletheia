# Track S20d — Exact Tomography of the Shared AI Verifier Blind Spot & Executable Claim-to-Witness Binding (`P_CTW`)

Across `336` verification runs spanning `11` AI verifier families (`AUDIT-118A`), automated checks covered `8/8` internal algebraic, mutation, boundary, and Zone-B API defect signatures (`SIG-01..08`), with `5/8` exclusive to a single family. Yet `6` live pull requests on `Moissanite-Labs/siliquant` (`#24`, `#26`, `#28`, `#31`, `#35`, `#36`) cleared internal verifiers, isolated `-I` parity, R5 suites, and CodeQL, only to draw `15` blocking findings from external human reviewer `@orda-aska`. None of the six escapes broke an identity inside an isolated verifier; every one lived on the claim-to-witness semantic boundary, where prose bitrates, certificate ranges, hot C table footprints, operator provenance, or hollow witness predicates drifted away from the underlying artifact — placing all six inside the shared nullspace $\bigcap_{k=1}^{11} \ker(P_k)$ (`8/14 = 4/7` pre-operator corpus recall, `6/14 = 3/7` blind spot).

This evidence study records the exact pure-$\mathbb{Z}/\mathbb{Q}$ tomography over all `14` signatures and the standalone `3`-pillar reference verifier (`claim_witness_checker.py`, `claim_witness_audit.py`, `test_claim_witness_r5.py`, `85/85 = 100.0%` `aletheia mutate` killed, `25/25` AST `BoolOp` killed) whose production CLI module is integrated at [`aletheia/claim_witness.py`](../../aletheia/claim_witness.py). Evaluated on concrete reproductions of all `6` live `@orda-aska` escapes and `6` remediated positive controls, `P_CTW` catches `6/6` escapes with `0/6` false positives (raising in-sample recall from `4/7` to `14/14`). Per Law 4, Section 5 of [`CLAIM_WITNESS_TOMOGRAPHY_REPORT.md`](CLAIM_WITNESS_TOMOGRAPHY_REPORT.md) marks the boundary explicitly: in-sample closure over observed escape modes is not universal soundness, and four residual blind-spot classes (unextracted prose claims, undiscovered upstream spec edge cases, unrecorded external runs, and novel mathematical counterexamples) remain outside any declarative binding gate.

## Contents

- `CLAIM_WITNESS_TOMOGRAPHY_REPORT.md`: Full `14`-signature tomography, anatomy of `ESC-24, 26, 28, 31, 35, 36`, orthogonal pillar breakdown, and Law-4 residual blind-spot lower bound.
- `claim_witness_checker.py` & `claim_witness_audit.py`: Pure-stdlib exact-$\mathbb{Z}/\mathbb{Q}$ `3`-pillar binding checker and certificate auditor (`0` floats on trust paths, `0` bare `assert`s, full Zone-B strict I/O hardening).
- `claim_witness_certificate.json`: Sealed canonical certificate (`payload_sha256: ee5d84ac802f7fd3400a04239bb50ad7c55836703357f50152e024528107abbc`, `certificate_sha256: a97b28d3b0b65b5ea0b14caf10f6308d7d435469ff20f87dde7f718b0e3fec20`).
- `test_claim_witness_r5.py`: Assertion-free R5 negative-control & mutation-killing test suite (`8/8 OK` across `3× -I`).

## Offline Verification (`3× -I` Parity)

```bash
python3 -I -B claim_witness_audit.py --standalone --json | diff -u claim_witness_certificate.json -
python3 -I -O -B -W error claim_witness_audit.py --check claim_witness_certificate.json
python3 -I -O -B -W error test_claim_witness_r5.py -v
```
