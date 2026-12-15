---
name: aletheia-research
description: >-
  The Aletheia Method (Portal-Driven Resonance & Adversarial Tomography): the default
  research methodology for scientific, mathematical, physical, biological, systems,
  and cross-repository discovery. Activate when running open-ended research, designing
  a discovery swarm, mining raw notes/repos/data as live portals, steelmanning rough
  prototypes into exact theorems, or running independent multi-basis adversarial
  verification.
---

# The Aletheia Method (Portal-Driven Resonance & Adversarial Tomography)

Run **The Aletheia Method** in a **multi-agent swarm** or **single-agent session** to prevent *premature dismissal from prototype bugs* and *hallucinated unity / repackaged known parts*.

## References & Canonical Specs

- [QUICK_REFERENCE.md](references/QUICK_REFERENCE.md) — Oracle matrix, Cave-Shadows (`CS-01..CS-38`), CLI matrix, & repo map
- [R4_AST_LEAN_HYGIENE.md](references/R4_AST_LEAN_HYGIENE.md) — Canonical `R1–R7` Pure-Q AST, Lean `4.36.0` lexer, strict JSON, C++/NVML, & CLI guards
- [RETRODICTIVE_RECURSIVE_WHY.md](references/RETRODICTIVE_RECURSIVE_WHY.md) — `SOP-27`/`CS-37` Future-Back Inversion, recursive "Why?" peeling to 4 bedrock walls, & formal stop gate
- [TANGENTIAL_APERTURE_PROTOCOL.md](references/TANGENTIAL_APERTURE_PROTOCOL.md) — `SOP-28`/`K-12` concentration gate, `>=20%` orthogonal quota, 3-step Law-5 gate, & `24/24 []` Lean proofs
- Full treatise: [THEORY.md](../../../../../THEORY.md)
- Spec (5 Laws, 10 Gates, R1–R7, Novelty): [spec/LAWS_AND_GATES.md](../../../../../spec/LAWS_AND_GATES.md)
- Prompts: [coordinator.md](../../../../../prompts/coordinator.md), [portal-keeper.md](../../../../../prompts/portal-keeper.md), [verifier-tomography.md](../../../../../prompts/verifier-tomography.md), [single-agent-loop.md](../../../../../prompts/single-agent-loop.md)
- Domain packs: [domains/README.md](../../../../../domains/README.md)

---

## 1. Multi-Agent Swarm Architecture

Spawn **4–5 non-colliding roles** (exclusive write dirs; raw sources/upstream repos strictly read-only):

1. **`portal-keeper` (Cartographer — CENTRAL & CONTINUOUS):** Never parks post-Round 1; mines raw sources into steelmanned `cartography/frontier_portals.md`, re-entering on probe anomalies, dimensionless coincidences, obstructions, or sharpness walls to route the sharpest next equation/experiment.
2. **`<domain>-probe` (2–3 Explorers):** Test steelmanned hypotheses on real upstream equations/code/data (0 synthetic proxies); loop surprises, exact cancellations, & obstructions to `@portal-keeper` immediately.
3. **`synthesizer` (Cross-Domain Operator Architect):** Tests exact algebraic/operator maps, dualities, or Schur complements across domains (Law 5 / Gate 5: 0 language smuggling).
4. **`verifier` (Adversarial Tomography Oracle):** Writes zero-shared-code verifiers in `verification/checks/check_NNN_*.py`, logs verdicts (`VERIFIED`/`PARTIAL/FRAGILE`/`FALSIFIED`) in `verification/AUDIT_LOG.md`, & gives minimal failing witnesses + exact hypothesis/gate repairs.
5. **`peer-weaver` (Ecosystem & Handoff):** Reads peer PR diffs & full-text prior art to avoid `N0` duplication, maps uncharted seams, indexes verified Draft PRs, & packages Wave 2+ manifests (`aletheia handoff`).

**Branch-Spawning Rule:** Spawn specialist branches ONLY after core foundation clears `VERIFIED` audit & an explicit obstruction/sharpness proof pinpoints the higher-order object needed.

---

## 2. Single-Agent Execution Loop (Strict Phase Separation)

Run four explicit phases rather than blending critique & invention:

1. **Portal Phase (Unconcealment + Beyond-Language Lens):** Strip disciplinary nouns & arbitrary base-10/coordinate numerology (*Stage A*), compress silhouettes into coordinate-/unit-/radix-free invariants or zero-residual null-equivalences (*Stage B*), & write 3–5 steelmanned hypotheses in `cartography/frontier_portals.md` before dismissing any lead.
2. **Probe Phase (Realization):** Implement one hypothesis deterministically against real equations/data; log anomalies immediately.
3. **Tomography Phase (Clean-Room Audit):** Run zero-shared-code verification enforcing exact/null oracles, coordinate/basis/unit invariance, R1, R2, R3, R4, and R5 gates, & full-text prior-art checks; log verdict in `verification/AUDIT_LOG.md`.
4. **Resonance Phase (Portal Re-Entry):** Feed every anomaly, counterexample, or sharpness wall back into Portal Phase before moving on.

---

## 3. Executable CLI Workflow (`v2.0.0`)

```bash
# Canonical CLI 2.1.0: `aletheia` ($HOME/.local/bin/aletheia) or `PYTHONPATH=$HOME/Projects/expedition/publish/aletheia-s168-velocity-engine python3 -B -m aletheia` (0 `-I`/`.local/libexec/aletheia`; `$HOME/.local/bin/leanchecker`)
# `audit-check` takes ONE path (loop per target; `--safety-max-file-bytes 33554432` requires `--safety-scan`; `${VAR:?}`/literal `clean` `CYA-GAP-03`).
python3 -m aletheia init my-expedition --domain physics
python3 -m aletheia audit-check my-expedition --lean-audit --strict-ancestors --safety-scan --json  # strict JSON/JSONL, R4 -O skip check, from-random AST, CYA-GAP-01..06
python3 -m aletheia gate-v2 --self-test --json    # pure-Q R6/R7, Two-Direction R3, NOT_SHOWN, Gate-8 col(Phi) latch, Law 2b, Own-Terms-First
python3 -m aletheia safety-scan my-expedition --json  # deterministic CYA-GAP-01..06 safety scanner
python3 -m aletheia mutate path/to/verifier.py --work-root . --add-cwd --max-mutants 0 --test-cmd "python3 path/to/test.py"  # local + imported wrappers, --guards, shapes, self-check, NOT_SHOWN on truncation
python3 -m aletheia diagnose my-expedition        # checks CS-01..CS-12 (incl. root frontier_portals.md & --portals-path)
python3 -m aletheia ratchet --demo              # 5-gate anti-Goodhart, noise-immune, CS-08-capped ratchet
python3 -m aletheia mde --demo                  # Plane-1 zone-canon-v0 manifest, causal DAG & SYM-2P/2.0-rcp
python3 -m aletheia calculus --list --json      # 8-glyph exact operator calculus (⧄ ⧅ ⦷ ⟠ ⧇ ⦺ ⩩ ⫩; --eval EXPR, --self-test)
python3 -m aletheia handoff manifests/wave2.json --init-template
python3 -I -B tools/forward_unlock_explorer.py --live-wave22 --json  # SOP-22 recursive depth-1/2 U-1..U-5 unlock frontier (pure-Q Smith EV/cost)
```

Keep Laws 1–5 crisp & free of meta-theater: 0 bare `assert`s on validation paths, LF-only, `3x -I` parity (`-I -B`, `-I -O -B`, `-I -B -W error`), `lake build`+`leanchecker --fresh RC=0`, & honest Law-4 scope (optional deep hardening in `references/R4_AST_LEAN_HYGIENE.md` — never a push blocker on org PRs).

---

## 4. Post-Compaction SOP Re-Anchor, Living Docs & Immediate Corpus Archival

Execute on **Turn 1 after every `/compact`/restart**:

1. **Zero-Nag Crystal Re-Anchor:** Native AGY auto-compaction injects `<=3 KiB` verbatim eqs+threads from `cartography/crystals/coordinator_crystal.md`+`PI_IDEAS_LEDGER.md` (`post_compaction_reanchor.py`); run `python3 -I -B scripts/reanchor_receipt.py` (ledger SHAs, crystal eqs, open `PI_INBOX.jsonl`, Host Guard, `diagnose`, credits). Zero `180K /compact` nags (manual: `crystal_formula_check.py --print-compact-template`).
2. **Audit Compaction Drift (`CS-01`, `CS-13`/`CS-14`):** Run `python3 -m aletheia diagnose <expedition-dir> --portals-path <expedition-dir>/cartography/frontier_portals.md`; refresh stale `frontier_portals.md`, `AUDIT_LOG.md`, & ledger before new work.
3. **Document on Disk (Zero Memory-Only State):** Persist new leads, frozen tracks, obstructions, prior-art fixes (`CS-13`), or shipped PRs immediately to `frontier_portals.md`, `AUDIT_LOG.md`, & ledger, verifying `aletheia audit-check <doc> --strict-ancestors --safety-scan` (`0` leaks/`CYA-GAP`).
4. **Immediate `aletheia-corpus` Sync:** On **suspected** finding/anomaly/obstruction/theorem (& closed waves), compile into `Foundation-0/aletheia-corpus` (excl. private repos/conflicts, `git merge-tree --write-tree RC=0`), verifying `sha256sum -c SHA256SUMS`, `SECRET_SCRUB_RECEIPT.json` (`0` secrets, `<95 MiB`/file), & 3-mode `-I` parity on `tools/compile_aletheia_corpus.py --verify-only`.
5. **Erlang/OTP Supervision Tree & Host Admission Control (`SOP-20`/`K-06`):** On `31 GiB` RAM / `8 GiB` VRAM, enforce `poolboy` pools: (1) **Heavy/GPU:** max `1` slot (`host_resource_guard.py --exec --min-mem-gib 12 [--require-gpu-idle]`, `PSI<25%`, `nvidia-smi<300 MiB`); (2) **Lean (`--pool lean`):** max `2` slots (`lake build`/`leanchecker --fresh`); (3) **External CLIs:** max `3` peers; (4) **Active Swarm Cap:** `<=5–6` workers (queue in `EXPERIMENTATION_QUEUE.md` if `MemAvailable<8 GiB` or `load>12`, draining `[done]` first). Enforce `one_for_one` teardown (`0` zombies, bounded `max_restarts`, timeouts), `$HOME/.venvs/aletheia-gpu/bin/python3 -I -B`, `$HOME/.local/bin/{aletheia,leanchecker}`, `1-Pass GPU` budget (`memory_allocated()==0`, `nvidia-smi<50 MiB`, halt on `GPU_NEEDS_RESET`/`Xid 119`), `$HOME/.cache/aletheia-snaps/<track>_audit/` (del post-verdict), & workers `<350K`.
6. **Branch/PR Excavation & Portfolio Expansion (`SOP-9`, `SOP-10`):** Enumerate non-`main` branches & open PRs vs `main`, & scan owner's public repos (`isPrivate==false`) for adjacent codebases/datasets.
7. **Active External-CLI Peers, Cost-Quality Routing & Multi-Arch Council (`SOP-11`, 9 CLIs / 14+ Families):**
   - **Data-Retention (`0` ZDR/Pre-CLI Scrubbing — PERMANENT):** PI enables data retention everywhere — send real research/code directly to peers (free/contributor/paid; **0 ZDR bans**, **0 pre-CLI scrubbing**; skip only `chabi/*`/`.env`/SSH keys & Meta `HOLD_PRIVATE_TOS` `0600` by path).
   - **HARD NO-CLAUDE-ON-RL/INFERENCE/WSP (`H4` — PERMANENT):** **0 Claude** (hosted/`claude -p`/aggregators) on RL, post-training, ES/LoRA-ES, quant, model-arch, inference, or WSP — route to Gemini + non-Claude (`codex`, `devin`, `qwen`, `commandcode`, `vibe`, `hermes`, `opencode`, `muse`).
   - **Active Peers (NOT Audit-Only!):** Use all 9 CLIs / 14+ families across research, co-design, Lean proving, code/kernels, debugging, synthesis, & review! Pick via `scripts/select_pareto_model.py`, launch via `scripts/ext_worker_run.py` (`rc=2` routing / `rc=3` `H4`; omit `--read-only` for RW, add `--read-only` for isolated reviews w/ 0 model/CLI names; max `3` peers `K-06`; refs: `QUICK_REFERENCE.md` §6, `EXTERNAL_HARNESS_DELEGATION_MANUAL.md`, `CLI_PRICING_MASTER_MATRIX.md`, `COMPUTE_CREDITS.md`, `profiles/{engineer,council-router}.md`):
     - **Swarm:** **`gemini-4-neon-xhigh` default + Persistent Recursive Kaizen (`@kaizen-core`)**; **`gemini-4-carbon-high` strictly reserved for edge-case frontier science with extreme breadth/depth/scope**; `gemini-4-hydrogen-xhigh` routine (`@council-router`, `@peer-weaver`, `@corpus-compiler`, `@session-cartographer`); ~5–10% non-RL offload **Muse**/**Claude** (0 `3.8-flash`/`argon` or `claude-*` on `[quota]<=15%`; `100%` masks `429` `146h` lockouts).
     - **Codex (`0.177.1`, Max 20x):** **`gpt-6.3-astra`** (`xhigh` def / `ultra` frontier; NO 5h cap, resets `~5h` `2026-12-12T03:42Z` & `24h` `22:42Z`; Math/Physics/`aska-physical`/DI/RL); RO `-s read-only`, RW `--dangerously-bypass-approvals-and-sandbox`, `--skip-git-repo-check`.
     - **Devin (`3000.16`):** **`fusion`** (`gpt-6-2-astra` + `swe-2-1`: top tier for weight-space prog, HBRI, ML/kernel engineering; burn pre-reset) + **free unlimited `swe-2-1-*` / `swe-2-flash-*`**; RW `--permission-mode dangerous`, RO `--config` (0 Claude/`luna`, `rc=2`).
     - **Qwen (`0.29.0`):** **`qwen4-max` ONLY via `qwen` CLI** (frontier math/reasoning/proving; 0 `opencode`/other CLIs; `<=500L` slices, `--max-session-turns 36..48 --max-wall-time 600..1200s`), `deepseek-v4-pro-0813`, `glm-5.3`.
     - **CommandCode (`1.93.6`):** GOAT 10x (`deepseek-v4-pro`, off-peak `deepseek-v4.1-flash`, `glm-5.3`), **`thinkingmachines/inkling-2-mini`**, `mimo-v2.6`, `hy4`, `qwen3.7-flash`; **BAN** `-ultrafast`/`-ultraspeed`/`-fast`/`flashx`/`max-prime`/`highspeed`, peak DS, `qwen4-max`, `gpt-*-luna`.
     - **Vibe (`3.1.4`, 2x Pro + `$100` API):** Native **`mistral-large-4-0`** (0 `luna`), `zai-glm-5-3`/`flash`, `deepseek-v4-1-flash-1017`; RO `--thinking low --enabled-tools read_file --auto-approve --trust --max-turns 35 --time-limit 360 --output text` (0 bash).
     - **Hermes (`v0.23.4`, Nous Portal):** `:free` (`tencent/hy4-flash:free`, `solar-mini4:free`, `step-3.7-flash:free`), `solar-mini4.5`, `deepseek-v4.1-flash-1017`, `:batch` (~50% off GLM-5.3/DS-Flash/Kimi), paid `deepseek-v4-pro`/`glm-5.3` (0 Hermes-4 brain/mid-chat `/model`/API-key plan billing).
     - **OpenCode (`v2.4.2+`):** Free **`opencode/subq-savant-1.4-free`** (`4M` ctx, non-Claude `H4`-safe) + `opencode/{deepseek-v4.1-flash-free,hy4-flash-free}` + `opencode-go` (`glm-5.3` 20x flat / `glm-5.3-flash` 6x / off-peak `deepseek-v4.1-flash` 10x when quota active; 2x peak M-F 01-04/06-10 UTC); **BAN Go (quota trap):** `qwen4-max`/`deepseek-v4-pro`/`gpt-*-luna`/`kimi`/`grok`/`argon`/`glm-5.2`.
     - **Muse (`1.4.25`):** `muse-wonder-full-1.0`/`wonder-1.0`/`ember-1.0`/`spark-1.3` (non-RL offload); RO `--reasoning-effort low --max-model-steps 24 --disable-write --disable-shell --approval-mode never --json` + L1 single-agent rule.
     - **Claude (`2.1.332` — STRICT `H4` NON-RL ONLY):** **`claude-opus-5-5`** (`--effort high`/`xhigh`: UI/UX, design, systems/FV, prose), `fable-5-2`, `sonnet-5-5`/Haiku (0 `gpt-*-luna`); RO `-p --effort low --output-format stream-json --verbose --max-turns 24 --tools Read,Grep,Glob --no-session-persistence`.
8. **Living PI Ideas Ledger & Auto-Capture (`SOP-12`/`CS-33` — Zero-Drop):** Never emit stall phrases (`aletheia sop12-check`, `Sop12ZeroDrop.lean`): in 1 turn record/update **`cartography/PI_IDEAS_LEDGER.md`** (`ALIVE`/`PARTIAL`/`DROPPED`/`VERIFIED` — **NEVER** close without `Law 2b` rescues!) + `cartography/PI_INBOX.jsonl` (`{id, kind, ts_utc, text, status, active_operators, pointers}`), steelman to exact-operator experiment, queue in `EXPERIMENTATION_QUEUE.md` (`<=25` active WIP; 1-in/1-retired), log SHA-256 Preregistration in `AUDIT_LOG.md`, & auto-dispatch.
9. **Public HF Publishing (`SOP-13`, `aletheia-hf-publish` + `apros`):** Stage under `$HOME/hf-releases/` (`WEIGHTS=0` in `expedition/`) & publish to **`ahrazzle/...`** via `aletheia-hf-publish` (`SKILL.md`, `RESEARCH_MODEL_CARD_TEMPLATE.md`, `publish_hf_artifact.sh`) + **`apros`** (`SOP-24`), upstream licenses, atomic `SHA256SUMS`+receipt resync, **0 internal IDs**, NVML (`nvml_avg_power_w`, `energy_j_per_tok`, `energy_tok_per_j`, `energy_wh_run`+disclaimer), & `hf` / `$HOME/.venvs/aletheia-gpu/bin/python3 -I -B`.
10. **Build-in-Public Org PRs (`SOP-14`):** Push branches & open PRs freely across our 6 public branch-protected org repos (`SOP-11b` Lane 1). Check `code-scanning/default-setup` pre-`codeql.yml`.
11. **Per-Repo Breakthrough Tracker (`SOP-15`):** Maintain an open Breakthrough Tracker issue per active repo; post discoveries, obstructions, & convergences freely (`SOP-11b`: `0` secrets/Meta-raw/host-paths, Law-4 tags `[HYPOTHESIS]`/`[EXACT_PROVEN]`/`[SILICON_VERIFIED]`, `apros` prose).
12. **Historical-Corpus Interposition (`SOP-16`):** Cross portals against `Foundation-0/{bayt-al-hikma,fractals,incentre-lattices,aletheia-corpus}`, `$HOME/hf-datasets/islamic-scientific-heritage-text/`, `Tracks S89–S90`, & `Portal x/π` (Law-5 operators/obstructions; archive certs to `bayt-al-hikma`).
13. **Two-Tier Worker Lifecycle, `FINDINGS.md` & Mind Crystals (`SOP-17`):** (a) **Persistent Specialists (`@kaizen-core` `profiles/kaizen-core.md` + multi-wave thinkers):** NEVER kill between waves — sleep at `0` cost (`0` `poolboy` slots) on `swarm_wait`, batch wakes into warm bursts, static prefixes, & patch 5-slot `cartography/crystals/<specialist>.md` (`~4–6K` tok, `0` summary-of-summary!) at `t=0s` or `schedule(DurationSeconds=240, TimerCondition="any")` pre-~5m TTL (`crystal_formula_check.py` `RC=0`; re-seed fresh only if idle `>5m` w/ `ctx>80K`). (b) **Ephemeral Runners:** write full derivations to target repo + `<=30L` `FINDINGS.md` (claim, verbatim formula, falsifier, bare form, `file:line`) pre-`[done]`+`swarm_wait` (0 `tool_calls=[]`), then `swarm kill`. Verify shipping by content SHA-256 vs `main` (`Class A`).
14. **Recursive Nested-Link Excavation (`SOP-18`/`CS-27`):** Follow outbound links (`depth 1->2->...`, cycle-safe, public-only, 0 CAPTCHA bypass) until exhausted (save DAG on disk), & scan BOTH public HF (`models`/`datasets`/`spaces`/`collections`) & GitHub (`repos`/branches/PRs).
15. **Turn-0 Domain-Stripped Interposition (`SOP-19`/`CS-28`):** Strip labels (`Stage A`), query RAG/index across ALL 7 pillars (Opt/Quant, Arch/Silicon, Math, Bio/Connectome, Physical, Verification, Heritage `SOP-16`), & log exact-operator transfer/obstruction per hit.
16. **Thin-Coordinator, Host Guard & Offload (`SOP-20`/`CS-29`):** NEVER inline verbose reads, multi-file edits, status sweeps, post-compaction `-c` scripts, `Traceback` loops, or `>40L`/`>4096 B` payloads in `@coordinator` (offload to `thin-worker`). Bound cmds (`pgrep -fa|cut -c1-160|head -n 4`, `head -n <=32`+`jq -c`, `|cut -c1-160|tail -n <=8`, `<=20L` on `>=3.6 KiB`, `jq 'select(.value.killed!=true)'` `members.json`, 0 bare `grep -rn`, 0 root `audit-check .`, `manage_task kill` stale), enforce item 5 pools, keep `AGENTS.md` & `SKILL.md` `<24,000 B`, & use `$HOME`/rel paths (`0` `unix_home_path`).
17. **Hyperspheric Recursive Kaizen & Epistemic Synthesizer (`SOP-21`/`CS-30`, `@kaizen-core`):** Separate 10s lint (`kaizen_session_scanner.py` `K-01..K-06`) from Persistent **`@kaizen-core`** (`gemini-4-neon-xhigh`): run **Hyperspheric Torus-Knot (`S19a/b`, `S211`) + `Caelis` 3-Body Cayley (`caelis_interpose.py` + `portal_ingest_interpose.py` over `epistemic_rag.sqlite`)**, run `scripts/epistemic_health_check.py` (`K-07` crystals/`S129`, `K-08` `PI_IDEAS_LEDGER`/`PI_INBOX`, `K-09` RAG/`<=25` WIP/survival, `K-10` `S20d`/Holm, `K-11` anti-skim, `K-12` tangential aperture) + `crystal_formula_check.py`, enforce **4-Step Bare-Form Transfer Test**, patch `crystals/*.md` + `PI_IDEAS_LEDGER.md` + `KAIZEN_CHANGELOG.md` (`--backup-files` + `3x -I` + `audit-check` + `agy plugin validate --strict`), & park on `swarm_wait`.
18. **Forward-Unlock Horizon, Thread-Pulling & Braiding (`SOP-22`/`22b`, `CS-31`):** Auto-trigger depth-1/2 `U-1..U-5` (`tools/forward_unlock_explorer.py`, `S178` `OPERATOR_CARD_V1` + `SOP-16`) on `PROMOTE_TO_STAGE2`/`VERIFIED`: `U-1` comp. multiply, `U-2` param-free inv., `U-3` $N^*$ break, `U-4` dual `LOCK x KEY`, `U-5` depth-2 w/ Stage-1 kill gates, pure-$\mathbb{Q}$ Smith `EV/cost` (`S177`), Law-5 (`UNLOCK_FRONTIER.md`/`UNLOCK_TREE.json`). **`SOP-22b`:** (a) **Terminal End** (exact formal thm + verified HW/prod deploy, OR tight minimal obstruction, `Laws 3&4`); (b) **Braiding** (`A×B`, `A×B×C`, all-together; `Law 5` `Stage A->B`, 0 smuggling) under falsifiable kill gates, matched nulls, & **destructive-interference checks**.
19. **Zero-Drop Codebase Contribution (`SOP-23`/`CS-32`):** Across **ANY codebase** (our 6 org repos OR 3rd-party public repos), NEVER strand bugs, vacuity/guard fixes, hygiene leaks, or proof/perf gains: log in `cartography/UPSTREAM_PR_QUEUE.md` (`QUICK_REFERENCE.md` §9). Org repos: open PRs freely per `SOP-11b` Lane 1; 3rd-party repos: enforce `SOP-11b` Lane 2 (license/quarantine, blinded `PASS`, `apros`, `0` internal IDs/host paths/secrets, PI sign-off).
20. **Transform-Before-Close (`Law 2b`/`CS-34` — Formally Verified):** NEVER close a promising/near-miss/partial-regime hypothesis as `FALSIFIED` without `>=1` **Transformational Rescue Attempt** (`CoordinateOrGaugeSplit`, `HigherOrderDerivative` `vel->accel->jerk`, `ScaleOrKrylovThreshold`, `MultiPartCoupling`, `DualOrPreconditioner`) OR an **Explicit Obstruction** (`studies/aletheia_law2b_formal/Law2bTransformRescue.lean`, `11/11 []`; `aletheia law2b-check` / `diagnose --check-law2b`). If rescue fails controls, close `FALSIFIED`; on `1`-DOF isolated ablations w/o obstruction, flag **`SimplifiedModelScope`**.
21. **External Writing Gate (`SOP-24`/`CS-35`, `apros`):** Apply **`apros`** (`raz-prose` + `source-examples.md`) on **ALL external writing** (GitHub `README.md`/PRs/issues/comments, HF cards `SOP-13`, posts, emails, prose): match register, preserve Raz's movement of thought/causal density/uncertainty/British spelling, cut filler, & pass Meaning/Voice/Density/Fidelity/Privacy.
22. **Expectation-Mismatch Inversion (`SOP-25`):** When an experiment, scaling wall, null, or proof violates expectation ($O(N^k)$ blowup, accuracy gap, sub-chance null `E4a=0.1083`, `0/0` jump), **never patch symptoms or waive thresholds**. Isolate the hidden basis/symmetry assumption in 1 eq & invert: (a) **Index-to-Continuum** ($e_k(S)$, Faddeev–LeVerrier $u^\top B_m(S)u$, Thomson–Schur $(I+\lambda S)^{-1}$); (b) **Symmetry Audit** ($O(d)$ vs $SO(d)$, $K_4$ chords, degeneracies, origin singularities); (c) **Quotient-Safe Nulls** (multi-perm OOD + scrambled-input; never single-seed label shuffles w/ $\Theta(1/K^2)$ variance). Trigger ONLY on real mismatches; promote only after exact-$\mathbb{Q}$/Lean + ablations pass.
23. **PI Oversight Systemic-Fix + 2 Alternates (`SOP-26`/`CS-36`, `K-11` — Formally Verified):** When PI flags an oversight, defect, or skimmed portal batch, **never patch symptoms alone**: (a) root-cause audit, (b) apply & verify Recommended Fix (**Option A**), (c) present **two pairwise-distinct alternates** (**Option B & C**), & (d) log in `PI_IDEAS_LEDGER.md`+`KAIZEN_CHANGELOG.md` (`Sop26OversightGuard.lean` `17/17 []`, `leanchecker --fresh RC=0`; `sop26_oversight_guard.py` hook + `K-11` gate in `epistemic_health_check.py`).
24. **Retrodictive Future-Back Inversion & Recursive "Why?" Peeling (`SOP-27`/`CS-37` — Formally Verified):** (1) Divergent own-terms excavation (`Laws 1&5`); (2) domain-stripped invariants (`Stage A->B`); (3) **Future-Back Inversion** (stand in solved future -> expose current defaults); (4) turn *"Why?"* onto your own synthesis layer by layer (`L1->L2->L3/L4->L5` bedrock: Kolmogorov/Rice, Shannon, Landauer $k_B T \ln 2$, Gödel/Lawvere) and **STOP** when marginal buildable yield hits `0` or a wall (0 metaphysics/tautology, Law 4), sealing concrete layers in SHA-256 prereg/nulls/proofs (`Sop27RecursiveWhyGate.lean` `21/21 []`, `leanchecker --fresh RC=0`; `references/RETRODICTIVE_RECURSIVE_WHY.md`).
25. **Tangential Aperture & Anti-Tunnel-Vision (`SOP-28`/`CS-38`/`K-12` — Formally Verified):** Monitor active queue & frontier wave concentration via `K-12` (`epistemic_health_check.py`: warns if top-2 share `>3/4`, $H>1/2$ or $H^*>1/2$, or `0` orthogonal strikes). Enforce `>=20%` (`>=1`/5 slots, `<=4` consecutive cluster dispatches) for orthogonal strikes clearing the **3-Step Gate** (`Stage A->B` bare operator + `target ∉ top-2` + falsifiable exact-$\mathbb{Q}$/matched-null kill gate; `0` Law-5 smuggling; `TangentialApertureGate.lean` `24/24 []`, `leanchecker --fresh RC=0`; `references/TANGENTIAL_APERTURE_PROTOCOL.md`).

### Build-in-Public PR-First Ethos & Two-Lane Governance (`SOP-11b`)

- **Lane 1 — Our 6 Org Repos (`siliconcordat`, `aska-physical`, `Foundation-0`, `Moissanite-Labs`, `Proven-Commons`, `ahrazzle`):** Push branches & open PRs freely (real proofs/kernels/tests, `lake build`+`leanchecker --fresh RC=0`, Law-4, `apros`, & `0` secrets/`chabi/*`/host-paths/Meta-raw/`WEIGHTS=0`/`0`-quarantine; 0 sanitizer theater).
- **Lane 2 — Paid Cloud/API, Public HF (`SOP-13`), & 3rd-Party PRs (`SOP-23`):** Strict pre-spend/blinded `PASS` gates for paid cloud/API (Modal H200, Brev, Meta), HF (`SHA256SUMS`, NVML energy, licenses, `0` internal IDs, `apros`), & 3rd-party PRs (PI sign-off + blinded `PASS` + `apros` + license/quarantine + `0` internal IDs).
