# Palomar Pre-Submission Editorial & Transparency Checklist (`PE-01` – `PE-04`)

Canonical operational reference distilled from Palomar Registry Submissions #1 (`barba-dyadic`, minted; `Foundation-0/ground0#53@984ac250`) and #2 (`all-r-fcq`, 3 blocking editorial fixes repaired in `Foundation-0/math0@bb2f250e`). Stored in plugin `references/` alongside `KAIZEN_HEURISTICS_C65_DEC15.md` and `BREAKTHROUGH_CASCADE_PROTOCOL.md` (keeping `rules/AGENTS.md` untouched under its `24,000 B` cap).

---

## 1. Why Mechanical Preflight Alone Is Insufficient

Passing `PalomarRegistry/PalomarSubmission` mechanical CI (`Lean 4.36.0` kernel + `con-ron --verified` + `nanoda_bin`, `0` warnings, `0` errors) guarantees **kernel soundness**, NOT **prose-to-theorem fidelity**. Palomar editorial review independently audits every sentence in `formalization.yaml`, `README.md`, and `Challenge.lean` against the exact Lean types and prior literature. Every blocking finding and warning across Submissions #1 and #2 falls into four deterministic pre-submission gates (`PE-01`–`PE-04`).

---

## 2. The Four Mandatory Pre-Submission Gates (`PE-01` – `PE-04`)

### `PE-01` — Quantifier & Algebra Scope Exactness
- **Rule:** Never summarize a file as "bounded weight" or "finite-dimensional" if ANY audited theorem quantifies over an unbounded, completed, or arbitrary ambient object (e.g., arbitrary coefficient maps in $\mathbb{Q}\llbracket E_2, E_4, E_6\rrbracket$).
- **Witness (`Sub #2`, Blocking #1):** `all-r-fcq` stated every element had bounded weight, whereas the derivation theorem quantified over arbitrary formal series in $\mathbb{Q}\llbracket E_2, E_4, E_6\rrbracket$ (including unbounded weight support).
- **Check:** For every theorem in `comparator.json`, list its outermost universal quantifiers and verify that `formalization.yaml` and `README.md` explicitly distinguish completed/unbounded statements from bounded-weight / finite polynomial theorems.

### `PE-02` — Operation & Projection Name Disambiguation (Small-Value Spot Check)
- **Rule:** Never equate two mathematical operations in prose (e.g., "formal weight-zero projection" vs. "constant term at $q=0$ after Eisenstein evaluation") without evaluating BOTH operations explicitly on at least one concrete small parameter tuple.
- **Witness (`Sub #2`, Blocking #2):** At $r=0, k=3$, the Eisenstein $q$-series constant term is $C_3(0) = 1$, whereas `QPoly.weightProj 0` evaluates to $\frac{25}{24} \neq 1$.
- **Check:** For every named evaluation/projection in the README, compute its exact rational value at the first non-trivial index ($k=3$ or $n=2$) and verify the prose names the exact Lean definition (`weightProj` vs. constant-term evaluation).

### `PE-03` — Boundary-Case & Hypothesis-Instantiation Audit
- **Rule:** Every prose claim of the form *"holds for all $k \ge k_0$"* or *"instance of theorem $T$ at parameter $q=q_0$"* MUST be instantiated explicitly at the **lowest boundary index** ($k=k_0$ or $q=q_0$) to confirm all hypotheses hold and conclusions are non-vacuous.
- **Witnesses:**
  - **`Sub #2` (Blocking #3):** Claimed a single rational root of multiplicity $k-3$ for all $k \ge 3$. At $k=3$, the formula $\beta_3(r)^{3-3}/0! = 1$ is a nonzero constant with **no root**; the formula holds for $k \ge 3$ while the multiplicity-$(k-3)$ root conclusion holds strictly for **$k \ge 4$**.
  - **`Sub #1` (`barba-dyadic`, Warning #2):** Described `sharp_12` as an instance of `design_realizes` at $q=2$. At $q=2$, `design_realizes` requires length-2 sign rows with inner product $-1$, which is impossible because every inner product of length-2 $\{\pm 1\}$ vectors lies in $\{-2, 0, +2\}$ (even). `sharp_12` must be described as a separate certified witness while `design_realizes` applies only when its input hypotheses hold.

### `PE-04` — Prior-Art Construction Provenance & Transparent Named AI Disclosure
- **Prior-Art Provenance Rule:** Never relegate a classical construction that directly yields the realized objects to passive "background" if deleting a column or specializing parameters recovers the claimed realization. Explicitly state how each theorem relates to prior constructions (e.g., Brouwer 1983 Barba matrices vs. new completion and rigidity theorems) and record substantive source relationships cleanly in `formalization.yaml`.
- **Transparent Named AI Disclosure Rule:** Never credit an "unnamed agent" in `automation` metadata or `README.md`. Explicitly name the material AI model families used (where known, e.g., `Gemini`, `Codex/GPT`, `Mistral/Vibe`, `Qwen`) and specify their concrete roles (developing mathematical arguments, writing Lean proofs, auditing/verifying results) alongside the human author(s) (Leiden human-only authorship rule).

---

## 3. Operational Packaging & Throughput Rules (`LPI-83` + `SOP-11c`)

| Control | Requirement |
|---|---|
| **Concurrency Cap** | Strictly **`<= 2`** active Palomar submissions in flight simultaneously before opening new submission slots. |
| **Artifact Layout** | Store all packaging manifests and copy-paste form sheets in `palomar-submissions/`; keep submission `Notes` to **1 concise paragraph**. |
| **Auditability Cap** | Keep `Challenge.lean` pure-`Init`, `<= 300` lines / `<= 32 KiB`, repo-wide `<= 10K` lines, `module`-clean, `Apache-2.0` / `MIT`, and 100% GREEN across Lean `4.36.0` + `con-ron --verified` + `nanoda_bin`. |
| **Mechanical Routing (`SOP-11c`)** | Route YAML/README polish, form-sheet generation, and packaging hygiene to free/unlimited external peers via `scripts/ext_worker_run.py` (`0` frontier Gemini tokens); reserve frontier models for mathematical discovery and blinded editorial verification. |
| **Zero-Leak Hygiene** | `aletheia audit-check --safety-scan PASS` (`0` leaks, `0` `/home/` paths, `0` internal IDs `EXP-*`/`Track S*`/`SOP-*`/`LPI-*`, `PRIV=0`), and `yaml.safe_load` PASS on every `formalization.yaml`. |
