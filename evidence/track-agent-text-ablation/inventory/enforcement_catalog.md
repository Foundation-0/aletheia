# Enforcement catalog (what code/CI already does)

## CLI subcommands and flags (introspected from aletheia.cli.build_parser)

- `audit-check`:
  flags: --allow-no-nanoda --allow-project-import --allow-symlinks --audit-log --comparator-config --data-commit --include-host-hygiene --json --lean-audit --no-isolated --outside-rulings --pinned-manifest --plan-commit --prereg-check --receipt --safety-max-file-bytes --safety-scan --scripts --strict-ancestors --strict-novelty --strict-unseeded --timeout
- `calculus`:
  flags: --eval --json --list --self-test
- `diagnose`:
  flags: --board --fail-on-warning --json --portals-path
- `gate-v2`:
  flags: --json --self-test
- `handoff`:
  flags: --domain --force --init-template --json --source-repo
- `init`:
  flags: --domain --force --json
- `install`:
  flags: --dest --dry-run --force --json --source --target
- `mde`:
  flags: --demo --json --manifest --verify-dag
- `mutate`:
  flags: --add-cwd --guards --json --max-mutants --no-boundaries --test-cmd --timeout --work-root --workers
- `ratchet`:
  flags: --demo --json --verify-ledger
- `research-verify`:
  flags: --check --json --primary-docs --repo-root --self-test
- `safety-scan`:
  flags: --include-host-hygiene --json --max-file-bytes
- `twin-check`:
  flags: --aletheia-root --cave-root --contract --json

## CI steps (.github/workflows/*.yml step names)

- aletheia-ci.yml: Install aletheia-method (zero external dependencies)
- aletheia-ci.yml: Run full CLI test & R5 mutation suite across all 3 isolated R4 modes
- aletheia-ci.yml: Run worked resonance cycle demo across all 3 isolated R4 modes
- aletheia-ci.yml: Self-audit repository with aletheia audit-check (R1-R4 + worked demo)
- aletheia-ci.yml: Run R5 AST refusal-site mutation test via CLI
- aletheia-ci.yml: R5 mutation test of aletheia/gates_v2.py, every site (CONTRIBUTING.md R5 bar)
- aletheia-ci.yml: R5 mutation test of aletheia/safety.py, every site (CONTRIBUTING.md R5 bar)
- aletheia-ci.yml: R5 mutation test of aletheia/supervision_airlock.py, every site (CONTRIBUTING.md R5 bar)
- aletheia-ci.yml: R5 mutation test of aletheia/ratchet.py, every site (CONTRIBUTING.md R5 bar)
- aletheia-ci.yml: R5 mutation test of aletheia/research_dag.py, every site (CONTRIBUTING.md R5 bar)
- aletheia-ci.yml: Verify portable compute handoff template, v1.1 ratchet/mde demos, research-verify & dry-run installers
- aletheia-ci.yml: Check out the twin repo (Foundation-0/cave-expedition)
- aletheia-ci.yml: Install aletheia-method (zero external dependencies)
- aletheia-ci.yml: Machine-check the claims the two repos make about each other
- aletheia-ci.yml: Cache Lean 4.36.0 toolchain
- aletheia-ci.yml: Install Lean 4.36.0 from SHA-256-verified official release
- aletheia-ci.yml: Add Lean 4.36.0 to PATH and verify toolchain version
- aletheia-ci.yml: Run every evidence-track test in the three R4 modes and re-check every certificate

## audit-check (run on the whole repo in CI) enforces

`aletheia audit-check <path>`: Automated R1-R4 hygiene & Gate 1-9 verification checker
(R5 is `aletheia mutate`; R6/R7 not automated by this command).

Checks:
  1. Hygiene & R1-R4 static checks:
     - Zero CRLF line endings across text/code files
     - Zero __pycache__ directories or .pyc/.pyo files
     - Zero personal home-directory path leaks or credential tokens
     - Zero bare `assert` statements in Python files (AST-scanned, R4 parity!)
     - Unseeded module-level `random.*` / `np.random.*` calls flagged as Gate 1 warnings
     - Strict JSON parsing (zero duplicate keys, zero NaN/Infinity) on every .json file
  2. R4 3-mode isolated execution (`-I -B`, `-I -O -B`, `-I -B -W error`) on `--scripts`,
     verifying exit code 0 and bit-identical stdout SHA-256 across all 3 modes!
  3. `AUDIT_LOG.md` ledger validation (verdicts, oracle classes, novelty tags, Gate 9 prior-art
     citation check on N2 rows) and `aletheia.audit_receipt.v1` JSON receipt validation.
     A `VERIFIED` `N2` row that lists no `G10` and that no `--outside-rulings` file
     (`outside_observer.rulings.v1`) names gets novelty status `NOT_SHOWN`
     (warning, or error under `--strict-novelty`).

## Existing tests that bind prose to code (test name: first docstring line)

- test_aletheia_cli.py: Comprehensive pure-stdlib test suite for the `aletheia` CLI & package.
- test_atlas_retraction_gate.py: Tests and independent BFS oracle parity for atlas_retraction_gate.
- test_audit_walk_fail_closed.py: Fail-closed file-walk tests for `aletheia audit-check`.
- test_calculus_diagnose_mde_r5.py: Regression and mutation-hardening tests for bounded depth & ASCII digits in
- test_constructive_gate.py: Unit tests and adversarial must-fail controls for aletheia.constructive_gate.
- test_continual_toroid_flow_r5.py: R1-R5 Regression & Security Suite for `aletheia.flow_audit`
- test_cs27_cs29_hardening_r5.py: Comprehensive R1-R5 unit test suite for Track S166 (`EXP-Q48`, `EXP-Q49`, `EXP-Q46b`):
- test_cs32_upstream_reciprocity_r5.py: R1-R5 unit test suite for `aletheia.upstream_reciprocity` (CS-32 / SOP-23):
- test_data_rights.py: Regression tests for the data-rights reconciliation of `CS-04` (Substitution Shadow).
- test_external_evidence.py: Every cave-expedition check script this repository cites must have a row in
- test_gates_v2_r5.py: R5 adversarial & mutation-killing test suite for aletheia/gates_v2.py.
- test_installer_ci.py: Regression tests for the CI workflow that `aletheia install --target repo` writes.
- test_lean_and_gates_hardening.py: Regression and mutation-killing tests for Lean 4 scanner hardening,
- test_lean_r13b_r5.py: R5 adversarial & mutation-killing test suite for Aletheia R13b Lean 4.36.0 trust-boundary
- test_mutator_parallel_workers_r5.py: R5 regression and mutation-hardening tests for opt-in parallel `--workers N`
- test_mutator_shapes_r5.py: Regression and mutation-hardening tests for refusal-shape discovery and mutation
- test_outside_rulings_novelty.py: Novelty status of VERIFIED N2 ledger rows in `aletheia audit-check`.
- test_pinned_manifest_history.py: STALE versus UNKNOWN classification of `audit-check --pinned-manifest` hash mismatches.
- test_psd_cert_r5.py: Unit and domain-valid adversarial must-fail test suite for exact PSD & RAMSEY_DUAL_V1 certification.
- test_research_dag.py: R1-R7 Adversarial & Boundary Test Suite for `aletheia.research_dag` and `aletheia research-verify`.
- test_safety_evasions_r5.py: Regression & boundary test suite for aletheia/safety.py hardening (Foundation-0/aletheia#13).
- test_safety_r5.py: R5 adversarial & mutation-killing test suite for aletheia/safety.py (CYA-GAP-01..06).
- test_so_d_geodesic_retraction.py: Pure-stdlib integration verification for the SO(d) Cayley geodesic retraction study.
- test_spec_count_binding.py: Count binding: agent-facing text must state the gate and contract counts that
- test_spec_s6_clauses.py: Regression tests for `Foundation-0/aletheia#11`:
- test_study_multimodal_historical_interposition.py: R5 Fail-Closed Test Suite for the Multimodal Historical Interposition Study.
- test_supervision_airlock_r5.py: Assertion-free R5 adversarial & mutation-killing test suite for aletheia/supervision_airlock.py.
- test_symlink_hardening.py: Symlink hardening tests for scaffold and installer write paths.
- test_tracks_s121_s124_s127.py: Pure-stdlib R4/R5 verification harness for Wave-11-15 verified studies
- test_twin_check.py: Pure-stdlib tests for `aletheia twin-check` (machine-checked coupling with cave-expedition).
- test_v21_claim_witness.py: Assertion-free R5 adversarial test suite for `aletheia.claim_witness`.
- test_v21_magnetic_field.py: Assertion-Free R5 Unit, Zone-B Adversarial & Mutation-Isolation Suite for `aletheia.magnetic_field_v21`.
- test_v21_zone_b_fuzzer.py: R5 Mutation-Hardened Adversarial Test Suite for `aletheia.zone_b_fuzzer`.
