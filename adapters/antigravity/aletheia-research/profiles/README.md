# Persistent Worker Profiles & Stateless Context-Flush Architecture

Universal role-profile library and deterministic brief compiler for the `aletheia-research` Antigravity plugin. Designed around verified Antigravity customization primitives to keep orchestrators thin (`SOP-20`) and worker RAM disposable (`SOP-17`).

## 1. Verified Antigravity Primitives (Runtime Constraints)

- **Native plugin components:** `skills/<name>/SKILL.md`, `rules/AGENTS.md` (plus `rules/*.md`), `hooks.json`, `agents/<name>.md`, and `mcp_config.json`.
- **Subagent & swarm execution:**
  - `agents/<name>.md` registers custom main/subagents (`agy --agent <name>`, `/agents`, `invoke_subagent`).
  - `define_subagent` creates transient session-only subagents.
  - `swarm{action:"add", name, brief, ...}` spawns a fresh zero-context worker conversation on the shared board; `brief` is public and is everything the new worker receives besides loaded workspace/global rules and plugins.
  - `swarm{action:"kill", name}` permanently deletes a worker (and any `share`/`branch` working copy — always land outputs on disk first). Respawning a fresh worker after `kill` provides an instant zero-token RAM flush.
- **Lifecycle hook scope (`hooks.json`):**
  - Antigravity hooks fire on six events: session-start, `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, and `Stop`.
  - There is **no** `SubagentStart`, **no** `PreCompact`, and **no** `role` field in hook stdin metadata (`conversationId`, `workspacePaths`, `transcriptPath`, `artifactDirectoryPath`, `modelName`, `lastUserInput`, `hookEventName`, `cwd`).
  - Furthermore, static safety auditing (`CYA-GAP-02`) flags unconditional session-start auto-execution hooks. Accordingly, `aletheia-research` keeps its existing `PreInvocation` post-compaction re-anchor hook unchanged and attaches role profiles deterministically at spawn time via `scripts/worker_profile_loader.py` (with an optional `--format hook-json` mode emitting `injectSteps` for explicit `PreInvocation` wrappers).
- **Rule budgets:** Always-on rules are capped at `24,000` bytes per file and share a `20,000`-token aggregate budget. Keeping role profiles out of global `always_on` rules prevents unnecessary token overhead on unrelated sessions.

## 2. Three-Layer Memory Model (2 Persistent Tiers + Disposable RAM)

| Layer | Storage & Mutability | Size Cap | Purpose |
|---|---|---|---|
| **Tier 1: Immutable Base Profile** | `profiles/<role>.md` (plugin-bundled, read-only, prefix-pinned) | ~35–50 lines | Role identity, exclusive boundaries, verification/hygiene invariants, flush protocol. Zero timestamps or host-specific paths. |
| **Tier 2: Bounded Rolling State Card** | Workspace-local file (e.g. `.aletheia/state_cards/<role>.md`) | `<= 40` lines AND `<= 4096` bytes (fail-closed) | Distilled cross-flush continuity: active target, pinned artifact paths + SHA-256 digests, verified verdicts/blockers, exact next step. |
| **Tier 3: Disposable Context RAM** | Ephemeral worker conversation history | Unbounded per turn; flushed on finish/idle | Raw file reads, grep traces, compiler logs, and trial edits. Wiped (`E_ram -> 0`) via `swarm kill` once outputs and state card are saved on disk. |

## 3. Flush/Reset Lifecycle & Prompt-Cache Economics

1. **Prefix-Cache Stability:** `scripts/worker_profile_loader.py` places **Tier 1 (Immutable Role Profile)** at byte `0` of the generated brief, followed by **Tier 2 (Bounded State Card)**, followed by the **Task Delta**. Across turns `1..T` of a worker's execution, the immutable Tier 1 prefix remains byte-identical so prompt prefix caching stays hit (`c_hit` rather than `c_miss`). Where provider KV prefix caching matches shared system+role prefixes across back-to-back spawns within the cache TTL, warm prefix reuse applies without carrying stale conversational clutter.
2. **Exact Cost Comparison (`CS-26` / `SOP-20`):** Let $L$ be accumulated worker context tokens, $L_{\text{sys}}$ the base system/tool overhead, $P_{\text{role}}$ the base profile tokens, $S_{\text{card}}$ the bounded state card tokens, $\Delta_{\text{task}}$ the task delta, $S_{\text{comp}}$ a compaction summary, and $c_{\text{miss}} > c_{\text{hit}}$ the uncached/cached input token prices:
   - **Cold reactivation after TTL:** $C_{\text{cold}}(L) = c_{\text{miss}} L$.
   - **Compaction:** $C_{\text{compact}} = c_{\text{hit}} L + c_{\text{out}} S_{\text{comp}} + c_{\text{miss}}(L_{\text{sys}} + S_{\text{comp}})$, plus recursive summary degradation.
   - **Stateless flush + respawn:** $C_{\text{flush}} = c_{\text{miss}}(L_{\text{sys}} + P_{\text{role}} + S_{\text{card}} + \Delta_{\text{task}})$.
   Whenever accumulated scratch satisfies $L > P_{\text{role}} + S_{\text{card}} + \Delta_{\text{task}}$ (typically $100\text{K}$–$300\text{K}$ vs. $1\text{K}$–$2\text{K}$), flushing via `kill` + fresh `add` cuts reactivation cost by an order of magnitude while eliminating stale-assumption drift and compaction tax.
3. **Fail-Closed State-Card Cap:** `worker_profile_loader.py` enforces `<= 40` lines and `<= 4096` bytes before emitting any brief or hook JSON. Oversized, CRLF, symlinked, or BiDi/control-contaminated cards fail closed instead of silently re-bloating future spawns.

## 4. Shipped Profiles & CLI Usage

- `thin-worker` — Context-absorbing reads, edits, sweeps, and test runs (`SOP-20`)
- `engineer` — C++/CUDA/Python engineering remediation, SASS/parity gating, & repo porting (`SOP-11`, `SOP-14`, `SOP-17`, `SOP-20`)
- `corpus-compiler` — Secret-scrubbed Rule-8 `aletheia-corpus` archival compiler (`SOP-8`, `SOP-17`, `SOP-20`)
- `council-router` — Active external-CLI peer collaboration & multi-arch council router (`SOP-11`, 9 CLIs / 14+ families)
- `verifier` — Independent zero-shared-code adversarial tomography oracle (`Laws 1–5`, `R1–R7`)
- `cartographer` — Portal-keeper, recursive link/portfolio excavator & Turn-0 interposer (`SOP-9/10/16/18/19/23`)
- `scout` — Read-only Turn-0 portal & `SOP-22` `U-1..U-5` / `SOP-23` excavator (`SOP-9/10/16/18/19/22/23`)
- `shipper` — Build-in-Public PR-first org publisher, HF release (`SOP-13`), zero-drop `UPSTREAM_PR_QUEUE` (`SOP-23`) & `apros` gate (`SOP-11b/13/14/15/23/24`)
- `probe` — First-principles domain experiment and formal proof builder
- `kaizen-core` — **Persistent Long-Lived Hyperspheric Recursive Kaizen & Epistemic Synthesizer** (`gemini-4-neon-xhigh`, `SOP-16/17/19/21/22/23`, Torus-Knot + `Caelis` $S^{d-1}$ loop, 5-slot Hot-Cache Mind Crystals `cartography/crystals/*.md`, `epistemic_health_check.py` `K-07..K-10` + `crystal_formula_check.py`; parks on `swarm_wait`, NEVER self-terminates)
- `kaizen-optimizer` — Autonomous mechanical rolling-window Kaizen lint helper (`SOP-21` / `K-01..K-06`)
- `kaizen-weaver` — Legacy stateless fallback alias superseded by persistent `kaizen-core` (`SOP-17`/`SOP-21`)

```bash
python3 -I -B scripts/worker_profile_loader.py --list
python3 -I -B scripts/worker_profile_loader.py --role thin-worker --task "Audit module X and report <=8-line receipt."
python3 -I -B scripts/worker_profile_loader.py --role verifier --state-card .aletheia/state_cards/verifier.md --format hook-json
python3 -I -B scripts/worker_profile_loader.py --self-test
```
