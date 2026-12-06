# AGENTS.md

Aletheia is a zero-dependency Python >= 3.11 CLI and library (`python3 -m aletheia`) of fail-closed
verifiers ("gates") for research claims, plus the method text it installs into other repositories
(`adapters/`, `prompts/`, `domains/`, `spec/`). CI enforces the tests under `-I -B`, `-I -O -B` and
`-I -B -W error`, `audit-check` hygiene and mutation testing of selected modules; reproduce with
`python3 -I -B tests/run_all.py`.

## Layout

- `aletheia/<module>.py`: one gate or tool per module; `aletheia/cli.py` wires the subcommands.
- `tests/test_<module>*.py`: `unittest` suites that fail through a `_req(cond, msg)` helper.
- `spec/LAWS_AND_GATES.md`: the normative spec. Tests parse it, so change it only together with a
  CHANGELOG entry and a test.
- `evidence/<track>/`: self-contained study tracks with their own tests and certificates.

## Judgment calls CI cannot make

- Fail closed: reject empty, malformed or wrongly typed input with a coded error, and make sure that
  deleting evidence can never turn a reject into an accept.
- Pair every new rule with a must-fail control next to its must-pass case.
- Prefer exact arithmetic (`int`, `Fraction`) to float tolerances on trust paths.
- Say exactly what a check covers and no more; default novelty claims to `N0`; keep `Draft PR` and
  `uncompiled_source` labels honest.
- Before dismissing a failing idea, separate prototype friction from the idea and test the strongest
  repaired version.
- Record user-visible changes under `## [Unreleased]` in `CHANGELOG.md`.
- Never merge to a default branch; open Draft PRs. Disclose AI authorship in PRs, issues and reviews.
