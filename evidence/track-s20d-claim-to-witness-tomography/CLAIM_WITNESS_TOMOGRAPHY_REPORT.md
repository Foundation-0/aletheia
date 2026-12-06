# Track S20d: Exact Tomography of the Shared AI Blind Spot & Executable Claim-to-Witness Binding Operator (`aletheia v2.1`)

- **Track ID:** `track-s20d-claim-to-witness-tomography`
- **Oracle Class:** `exact+empirical-corpus` (pure-$\mathbb{Z}/\mathbb{Q}$ exact verification arithmetic & binding checks over the frozen `AUDIT-118A` baseline + `6` live external review records from `Moissanite-Labs/siliquant`)
- **Novelty Tier:** `N1` (empirical shared-nullspace tomography over `11` AI verifier families + drop-in executable 3-pillar binding operator for `aletheia v2.1`)
- **Pinned Certificate (`claim_witness_certificate.json`):**
  - File SHA-256: `9a975b934524c4c7425fb39af70a1876973dc2fa17cf1d8ec380cc571e4c959b`
  - `payload_sha256`: `ee5d84ac802f7fd3400a04239bb50ad7c55836703357f50152e024528107abbc`
  - `certificate_sha256`: `a97b28d3b0b65b5ea0b14caf10f6308d7d435469ff20f87dde7f718b0e3fec20`

---

## 1. Executive Summary

Across `336` multi-continent verification runs spanning **`11` AI verifier families** (`AUDIT-118A`, `track-s19a-torus-activity-tomography/TORUS_ACTIVITY_REPORT.md`), internal verifiers, blinded air-gapped reviewers, and cross-continent Zone-B sweeps (`DeepSeek v4.1 Flash`, `Muse Code`, `GLM 5.3`, `Claude Code`, `GPT-6 Luna`) achieved `8/8` coverage of internal algebraic, mutation, boundary, and Zone-B API defects (`SIG-01..SIG-08`; max single-family coverage `3/8 = 37.50%`, `5/8 = 62.50%` exclusive to one family).

Yet **`6` live pull requests** on `Moissanite-Labs/siliquant` (`#24`, `#26`, `#28`, `#31`, `#35`, `#36`) cleared internal verification, isolated `-I` parity, R5 adversarial tests, and GitHub CodeQL checks — only to receive `REQUEST_CHANGES` from independent external reviewer `@orda-aska` with **`15` blocking findings** total (`4 + 4 + 2 + 2 + 2 + 1`). All `6` escapes fell inside the **shared AI verifier nullspace** $\bigcap_{k=1}^{11} \ker(P_k)$: none involved a broken algebraic identity, crash, or type error inside the isolated verifier; every single one sat on the **claim-to-witness semantic boundary** where prose numbers, provenance labels, upstream spec edge cases, or verifier predicates failed to bind to the underlying artifact.

This track delivers:
1. **Exact Pure-$\mathbb{Z}/\mathbb{Q}$ Blind-Spot Tomography** over the `14`-signature combined corpus (`8` `AUDIT-118A` orthogonal internal/Zone-B signatures + `6` live `@orda-aska` shared-nullspace escapes):
   - Pre-$P_{\mathrm{CTW}}$ corpus recall across all `11` AI families: **`8/14 = 4/7` (`57.14%`)**; shared-nullspace escape share: **`6/14 = 3/7` (`42.86%`)** (`0/6` caught pre-PR).
   - Post-$P_{\mathrm{CTW}}$ live executable evaluation: **`6/6` (`100.0%`)** real `@orda-aska` escape reproductions caught, **`6/6` (`100.0%`)** clean remediated positive controls passed (**`0/6` false positives**), raising in-sample corpus recall from **`4/7` to `1`** (**`+3/7 = +42.86 pp`**).
2. **Executable Drop-In Operator (`claim_witness_checker.py` + `claim_witness_audit.py`)** with full `aletheia v2.1` Zone-B hardening (`MAX_JSON_DEPTH = 64`, `MAX_JSON_BYTES = 2_000_000`, `MAX_INT_BITS = 2048`, `MAX_INT_DIGITS = 620`, zero floats on trust paths, zero bare `assert`s, strict `type()` checks, unpaired UTF-16 surrogate checks on dict keys and values, ASCII-hex64 pre-check before `hmac.compare_digest`, symlink/NUL/CRLF path guards) across **3 orthogonal executable pillars**:
   - **Pillar 1 — Quantitative Prose-to-Artifact Binding** (catches **`4/6 = 2/3`**: `ESC-24, ESC-26, ESC-28, ESC-35`)
   - **Pillar 2 — Operator, Spec & Attribution Provenance Typing** (catches **`4/6 = 2/3`**: `ESC-26, ESC-31, ESC-35, ESC-36`)
   - **Pillar 3 — Semantic Destruction Sensitivity Gate (Law 2b Anti-Hollow Witness)** (catches **`2/6 = 1/3`**: `ESC-24, ESC-28`; strictly required whenever prose numbers match but the witness verifier itself is hollow)
3. **Honest Law-4 Residual Blind-Spot Lower Bound:** Explicitly distinguishes **in-sample closure (`14/14`)** over observed escape classes from universal soundness, enumerating four irreducible blind-spot classes that no declarative binding operator alone can eliminate.

---

## 2. Anatomy of All `6` Live Shared-Nullspace Escapes (`Moissanite-Labs/siliquant`)

Every row below is pinned to the exact reviewed head SHA and live `@orda-aska` review (`15` blocking findings total):

| Escape ID | PR & Reviewed Head SHA | Blocking Findings | Shared-Nullspace Failure Mode | Catching Pillar(s) | Exact Executed Evidence in `P_CTW` |
| :--- | :--- | ---: | :--- | :--- | :--- |
| **`ESC-24`** | `Moissanite-Labs/siliquant#24` (`28ca241a124a`) | `4` | `F24-1`: prorated `7.5` vs `8` allocated scale slots (`4504/1024 = 4.3984375` vs `4512/1024 = 4.40625 bpw`); `F24-2`: `check_048` ignores `p3` & unpinned self-hash (`layer_joins = {}` passes); `F24-3`: permutation null feasibility; `F24-4`: `--write-cert` overwrites | **Pillar 1 + Pillar 3** | `delta_bpw = -1/128`; `allocated_scale_slots = 8`; Pillar 3 flags `HOLLOW_WITNESS_VERIFIER` (`2/2` re-signed destructions survive) |
| **`ESC-26`** | `Moissanite-Labs/siliquant#26` (`7eb484d7d527`) | `4` | `F26-1`: `rounds = ahead + behind` drops ties (`M_8(7) = 251/36 < 20`); `F26-2`: `ieee_rounding_step` F16 max `32` vs `16`, cross-format nearest cell, absent cell; `F26-3`: `len(strip()) >= 16` admits `"a" + " "*14 + "b"` (`2` non-ws chars); `F26-4`: unstated independence for exact FWER | **Pillar 1 + Pillar 2** | `non_whitespace_chars = 2 < 16` (`PROSE_INVARIANT_MISMATCH`); `5` missing upstream spec/assumption clauses (`INCOMPLETE_SPEC_EQUIVALENCE`) |
| **`ESC-28`** | `Moissanite-Labs/siliquant#28` (`5b680534e134`) | `2` | `F28-1`: `verify_quantum_fault_witness` checks shape/count only, admitting `[{"arbitrary": "not-a-circuit-fault"}]`; `F28-2`: prose claims T-matrix orders `101..359` vs certificate `count=34, 9..197` | **Pillar 1 + Pillar 3** | `claimed = [34, 101, 359]` vs `artifact = [34, 9, 197]` (`PROSE_RANGE_MISMATCH`); Pillar 3 flags `HOLLOW_WITNESS_VERIFIER` (`1/1` arbitrary fault survives) |
| **`ESC-31`** | `Moissanite-Labs/siliquant#31` (`2881c1664c56`) | `2` | `F31-1`: rational SiLU-like & `h/(1+mean(h^2))` surrogates overclaimed as exact `SiLU`/`RMSNorm` without RMS-like grad coverage; `F31-2`: distributional equivariance overclaimed as deterministic causal impossibility | **Pillar 2** | Fires all `4` typed violations: `SURROGATE_OVERCLAIMED_AS_EXACT`, `OPERATOR_IDENTITY_MISMATCH`, `UNVERIFIED_GRADIENT_COVERAGE`, `DISTRIBUTIONAL_OVERCLAIMED_AS_CAUSAL` |
| **`ESC-35`** | `Moissanite-Labs/siliquant#35` (`48756aafaca4`) | `2` | `F35-1`: omitted hot C decoder tables (`recip`, `even_c8`) underreport `E8^4 m=48 fast` (`21,994 B` vs `34,050 B`, flipping `32 KiB` L1 fit to `False`) and `Z32 compact` (`70,780 B` vs `183,676 B`); `F35-2`: research ctypes harness overclaimed as ready packed-file codec | **Pillar 1 + Pillar 2** | `omitted_hot_bytes = 12056` (`actual_fits_cache = False` vs `32768 B`) & `112896` (`Z32`); `DELIVERY_SCOPE_OVERCLAIM` (`rank 3 > rank 2`) |
| **`ESC-36`** | `Moissanite-Labs/siliquant#36` (`23d8f5122c03`) | `1` | `F36-1`: Qwen2.5 `KL = 0.020817` measured on standard `E_8` (`EBG32:b136s8`) attributed to `E_8_Had`, whose real-weight quality run had not executed | **Pillar 2** | `CROSS_EXPERIMENT_ATTRIBUTION_SMUGGLING` (`claimed_subject = E8_Had`, `measured_subject = E8_standard_EBG32_b136s8`, `executed = False`) |

---

## 3. Orthogonal Complementarity: `AUDIT-118A` (`11` AI Families) vs. $P_{\mathrm{CTW}}$

| Metric | Exact Value ($\mathbb{Z}/\mathbb{Q}$) | Decimal | Source / Evidence |
| :--- | :--- | ---: | :--- |
| AI Verifier Families (`AUDIT-118A`) | `11` | `11` | `track-s19a-torus-activity-tomography/TORUS_ACTIVITY_REPORT.md:133-143` |
| `AUDIT-118A` Orthogonal Internal/Zone-B Signatures (`SIG-01..08`) | `8` | `8` | `5/8` (`62.50%`) single-family exclusive; max single family `3/8` (`37.50%`) |
| Observed Shared-Nullspace Escapes (`ESC-24, 26, 28, 31, 35, 36`) | `6` | `6` | `0/6` caught pre-PR across internal + Zone-B pipeline; `15` blocking findings |
| Combined Historical Signature Corpus | `14` | `14` | `8` internal/Zone-B + `6` claim-to-witness escapes |
| **Pre-$P_{\mathrm{CTW}}$ Corpus Recall ($\bigcup_{k=1}^{11} \mathrm{im}(P_k)$)** | **`4/7`** (`8/14`) | **`57.14%`** | Shared nullspace $\left|\bigcap_k \ker(P_k)\right| = 3/7$ (`42.86%`) |
| **$P_{\mathrm{CTW}}$ Escape Catch Rate (Live Negative Controls)** | **`1`** (`6/6`) | **`100.00%`** | `ESC-24, ESC-26, ESC-28, ESC-31, ESC-35, ESC-36` all rejected |
| **$P_{\mathrm{CTW}}$ Clean Control Specificity (Live Positive Controls)** | **`1`** (`6/6`) | **`100.00%`** | `POS-24, POS-26, POS-28, POS-31, POS-35, POS-36` all passed (`0/6` FP) |
| **Post-$P_{\mathrm{CTW}}$ In-Sample Corpus Recall** | **`1`** (`14/14`) | **`100.00%`** | Exact gain **`+3/7`** (**`+42.86 pp`**) over `11`-family AI baseline |
| Pillar 1 / Pillar 2 / Pillar 3 Escape Shares | `2/3` / `2/3` / `1/3` | `66.7%` / `66.7%` / `33.3%` | `4/6` / `4/6` / `2/6`; Pillar 3 is uniquely necessary for hollow-witness checks |

---

## 4. Executable 3-Pillar Architecture (`aletheia v2.1` Integration)

1. **`verify_prose_artifact_bindings(bindings)` (Pillar 1):**
   - `slot_packing_bpw`: computes exact integer-ceiling scale slots `(n_values + scale_group_size - 1) // scale_group_size` and exact $\mathbb{Q}$ bitrate `actual_bpw`, failing closed with `PROSE_BPW_ARITHMETIC_MISMATCH` and exact `delta_bpw` whenever prose prorates partial groups.
   - `integer_range_binding`: enforces exact `(count, min, max)` identity between prose and pinned certificate JSON (`PROSE_COUNT_MISMATCH`, `PROSE_RANGE_MISMATCH`).
   - `c_allocation_table`: sums `hot_read=True` allocations against claimed hot working-set bytes (`C_HOT_FOOTPRINT_MISMATCH`) and verifies qualitative cache-budget claims `actual_hot_bytes <= claimed_cache_limit_bytes` (`CACHE_FIT_CLAIM_MISMATCH`).
   - `prose_invariant_binding`: evaluates concrete boundary probes against the stated prose invariant (e.g., `min_non_whitespace_chars`) and rejects code-vs-prose divergence (`PROSE_INVARIANT_MISMATCH`).
2. **`verify_provenance_claims(claims)` (Pillar 2):**
   - `operator_equivalence`: enforces strict `{exact_operator, surrogate_operator}` provenance, operator identity, gradient coverage, and distributional-vs-causal separation.
   - `metric_attribution`: enforces `{same_experiment_measurement, cross_experiment_anchor, unmeasured_hypothesis}` provenance, blocking cross-experiment metric smuggling whenever `measured_subject != claimed_subject` or `experiment_executed_for_claimed_subject is False`.
   - `spec_completeness`: rejects `claimed_exact_spec_equivalence=True` whenever any required upstream spec or statistical-assumption clause is missing.
   - `delivery_scope`: enforces strict monotonic scope tiers (`research_prototype < ctypes_benchmark_harness < packed_file_integration < production_deployment`).
3. **`run_semantic_destruction_gate(verifier_fn, valid_witness, perturbations)` (Pillar 3, Law 2b):**
   - First verifies `verifier_fn` strictly accepts a deep copy of `valid_witness` (returning exact `bool` `True`; rejecting trivial always-false verifiers with `VALID_WITNESS_REJECTED`).
   - Then applies deterministic semantic destructions (`empty_mapping_field`, `replace_list_with_arbitrary_dict`, `drop_required_field`, `corrupt_pinned_hash`, `invert_numeric_claim`) with optional self-hash re-signing (`resign_hash_field`), failing closed with `HOLLOW_WITNESS_VERIFIER` if ANY semantically destroyed witness still passes.

---

## 5. Honest Law-4 Residual Blind-Spot Lower Bound

**In-sample `14/14` closure does NOT imply a zero universal blind spot.** Four irreducible classes remain outside any declarative claim-to-witness checker and still require independent code reading, domain expertise, or external execution:

1. **Unextracted Prose Claims:** Any prose statement omitted from the structured binding manifest escapes `P_CTW` until automated markdown/C-AST extraction binds every numeric table and claim automatically.
2. **Undiscovered Upstream Spec Edge Cases:** `spec_completeness` enforces every *declared* upstream clause (e.g., F16 max half-inward gap, tied rounds), but discovering an undocumented upstream edge case still requires reading the upstream reference source directly.
3. **External-World & Real-Model Runs Without Raw Artifacts:** `P_CTW` catches misattributed cross-experiment metrics, but cannot independently verify unrecorded hardware trials or real-weight LLM evaluations whose raw outputs are absent.
4. **Novel Mathematical or Statistical Counterexamples:** Unanticipated dependence counterexamples or domain feasibility boundaries (such as hypergeometric bounds `max(0, k + M - N) <= hits <= min(k, M)` in `F24-3`) must be identified before they can be encoded as invariants.

---

## 6. Verification Receipts & Exact Reproduction Commands

All verification runs executed cleanly with zero `__pycache__`, zero bare `assert`s, zero floats on trust paths, and zero personal path leaks:

- **3-Mode R4 `-I` Parity (`-I -B`, `-I -O -B`, `-I -B -W error`) plus `PYTHONHASHSEED=42 -I -B` hash-seed check:**
  - `claim_witness_audit.py --standalone --json` bit-identical across all 3 R4 modes plus `PYTHONHASHSEED=42`: `9a975b934524c4c7425fb39af70a1876973dc2fa17cf1d8ec380cc571e4c959b`
  - `claim_witness_audit.py --check claim_witness_certificate.json`: `OK` across all 3 R4 modes plus `PYTHONHASHSEED=42`
  - `test_claim_witness_r5.py`: **`8/8` (`OK`)** across all 3 R4 modes plus `PYTHONHASHSEED=42` (zero bare asserts)
- **Live `aletheia v2.0.0 mutate --max-mutants 0 --work-root . --add-cwd` (`-I -O -B -W error`):**
  - `claim_witness_checker.py`: **`78 / 78` (`100.0%`) KILLED**, `0` survived, `truncated=False`
  - `claim_witness_audit.py`: **`7 / 7` (`100.0%`) KILLED**, `0` survived, `truncated=False`
  - Combined: **`85 / 85` (`100.0%`) KILLED**
- **Exhaustive AST `BoolOp` (`and` <-> `or`) Sweep (`-I -O -B -W error`):**
  - `claim_witness_checker.py`: **`25 / 25` (`100.0%`) KILLED**, `0` survived
  - `claim_witness_audit.py`: **`0 / 0`** (`0` `BoolOp` nodes, `0` survived)
- **`aletheia v2.0.0 audit-check . --strict-ancestors --safety-scan --scripts claim_witness_audit.py test_claim_witness_r5.py`:** `PASS` (`0` findings, `0` leaks, `0` CRLF, `0` bare asserts)

```bash
cd track-s20d-claim-to-witness-tomography
python3 -I -B claim_witness_audit.py --standalone --json | diff -u claim_witness_certificate.json -
python3 -I -O -B -W error claim_witness_audit.py --check claim_witness_certificate.json
python3 -I -O -B -W error test_claim_witness_r5.py -v
```
