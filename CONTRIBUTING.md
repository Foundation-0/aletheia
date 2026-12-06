# Contributing to Aletheia

Contributions welcome: domain packs (`domains/`), verifiers and tooling (`aletheia/`, `tests/`),
platform adapters (`adapters/`), case studies and outside audits (`evidence/`), worked demos
(`examples/`).

CI checks what a machine can check: the test suite in three interpreter modes, `audit-check`
hygiene, mutation tests, the spec-change gate, and lints that keep the docs in step with the CLI.
A reviewer checks the rest:

- **Spec changes:** link the issue or `AUDIT-xxx` entry that states the gap, the counterexample and
  the proposed wording.
- **Pull request description:** the files changed and why; the oracle class (`exact`, `sampled`,
  `anchor` or `reference_replay`) of any new check or case study; the command that reproduces it.
- **Review and authorship:** a PR touching `aletheia/`, `spec/` or `schemas/` gets an independent
  reviewer; say who verified and who merged. Disclose AI authorship and include reproducible commands.
- **Evidence:** report misses (`FALSIFIED`, `PARTIAL/FRAGILE`) as well as wins; never overwrite or
  delete files in `evidence/outside/`.
- **Provenance:** tag uncompiled proofs `uncompiled_source`; default novelty to `N0` until a
  mechanism-first, full-text prior-art check supports more.
