# aletheia-hygiene — mechanical context-hygiene enforcement

Deterministic, stdlib-only hooks (`python3 -I -B`, ~22 ms median) driven by
`hooks/hygiene_policy.json`. Wired in the plugin-root `hooks.json` as the named hook
`aletheia-context-hygiene` (the existing `aletheia-post-compaction-reanchor` hook is unchanged).

| Event | Matcher | Script | Role |
| --- | --- | --- | --- |
| `PreToolUse` | `read_file`, `run_command`, `search_web`, `read_board` | `context_hygiene_pre.py` | H1/H2/H3/RB/H4 gates |
| `PostToolUse` | `read_file`, `run_command`, `read_board` | `context_hygiene_post.py` | byte accountant + watermarks |
| `PreInvocation` | — | `context_hygiene_reset.py` | turn/compaction reset, ping delivery |

## Antigravity contract facts (from `agy-customizations/docs/hooks.md`, live-verified 2026-12-01)
* Deny = `{"decision":"deny","reason":"[HYGIENE-… BLOCKED] …"}`. agy prints
  `tool call denied by pre-tool hook: <reason>`, so `reason` must NEVER be empty.
* Pass-through = explicit `{"decision": <pretool_passthrough_decision>}` (policy knob, default
  `"allow"` — matches this host's TURBO/EAGER preset; use `"ask"`/`"force_ask"` on stricter hosts).
  agy rejects `{}` / unknown decisions as a BLANK deny, so a decision is ALWAYS emitted.
* There is no `UserPromptSubmit` event: turns reset in `PreInvocation` on new `USER_INPUT`,
  non-SDK `SYSTEM_MESSAGE` wakeups, `swarm_wait`, turn-ending `PLANNER_RESPONSE`,
  `initialNumSteps`/`invocationNum` loop boundaries, changed `lastUserInput`, or `>= 30s`
  idle TTL (a `UserPromptSubmit` event, if ever sent, also resets).
* `PostToolUse` gets no tool output and cannot add context: bytes come from
  `<brain>/.system_generated/steps/<stepIdx>/output.txt`, and threshold pings are queued for the
  next `PreInvocation` `systemMessage` (1 line, only when crossing 75% code/symbolic turn / 100 KB / 160 KB session).
* Compaction = new `CHECKPOINT` transcript step → `session_bytes = 0`.

## Scope (coordinator-only strictness)
`transcriptPath = <BRAIN_ROOT>/<id>/.system_generated/logs/transcript.jsonl`, first match wins:
1. `ALETHEIA_HYGIENE_ROLE=coordinator|worker|root` in the agy environment (operator override).
2. **worker**: `<BRAIN_ROOT>/*/.system_generated/subagents/<conversationId>.json` exists.
3. **coordinator**: own `swarm/swarm.json` `swarm_id == conversationId`, or `swarm/members.json`
   lists `{"role":"coordinator","conversation_id":<id>}`.
4. **root** (un-swarmed session): not enforced unless `scope.enforce_on_unswarmed_root`.

H1/H2/H3/read_board apply to the coordinator only; H4 (No-Claude-on-ML) applies to every role.

## Gates (3-Tier Content-Type Incoming-Context Guard — Kaizen #66)
Protection gates coordinator incoming context **by content type** with autonomous wakeup turn reset (ZERO tool-call count caps; orchestration tools `swarm`, `write_file`, `update_steps`, `send_message`, `read_board`, `reanchor_receipt.py`, and quick metadata verbs never block):
* **Tier 1 — Prose & Board (`read_board`, `.md`/`.rst`/`.org` reports/receipts/briefs, plain `.txt`)**: **UNLIMITED** (`0` byte cap; never blocked by H1/H2/H3/RB; zero `/compact` nags — native AGY auto-compaction re-anchors from `coordinator_crystal.md` + `PI_IDEAS_LEDGER.md`).
* **Tier 2 — Code (`.py`, `.c`, `.h`, `.cu`, `.cpp`, `.lean`, `.rs`, `.ts`, `.js`, `.sh`, `.toml`, `.yaml`, `git diff`, source inspection)**: **Moderate cap** (`<= 12,288 B` / `12 KiB` single-call, `<= 24,576 B` / `24 KiB` per turn/wakeup).
* **Tier 3 — Symbolic / Machine Metadata / Raw Dumps (`.json`, `.jsonl`, `.csv`, `.tsv`, `.log`, `SHA256SUMS`, `members.json`, `transcript*.jsonl`, `steps/*/output.txt`, hex/hash/AST/SASS/trace/tabular dumps, `jq`/`xxd`/`cuobjdump`)**: **Strictest cap** (`<= 3,072 B` / `3 KiB` single-call, `<= 6,144 B` / `6 KiB` per turn/wakeup).
* **H2** deny `search_web`, `curl/wget/lynx/hf/huggingface-cli`, `gh api|pr view|repo view|issue view|search`,
  multi-line `python3 -c`, raw/unbounded code (`> 12 KiB`) or symbolic (`> 3 KiB`) dumps, unbounded `git diff`/`show`/`log`,
  and worker CLIs streaming stdout into context (`bash -c`, `eval`, `$(...)`, backticks, heredocs and line continuations analyzed).
  Never blocked/counted: `ext_worker_run.py`, `reanchor_receipt.py`, `host_resource_guard.py --status`,
  worker CLIs redirected to a log, `hyprctl grim aletheion-* pgrep pkill ps sha256sum wc stat file`,
  `systemctl --user`, `nvidia-smi --query-gpu=...`, and all `write_file`/`swarm`/`update_steps`/`send_message`/`read_board`.
* **H3** resets `code_bytes` (`<= 24,576 B`) and `sym_bytes` (`<= 6,144 B`) per autonomous wakeup / assistant turn / `>= 30s` idle TTL so swarm loops never deadlock.
* **H4** `claude` prompt launches (direct, `bash -c`, stdin, `$(cat PROMPT)`, `ext_worker_run.py --cli claude`)
  are denied when the prompt matches ML/RL/quant/inference/post-training/LoRA/ES/architecture terms;
  unresolvable prompt sources fail closed. Opt-out for genuine systems work: a line
  `ALETHEIA-SCOPE: systems|ui|pure-lean` in the prompt (or `ext_worker_run.py --scope`).

## State & failure policy
`$HOME/.cache/aletheia-hygiene/<conversationId>.json` (0700 dir, `flock`, `O_NOFOLLOW`, temp + `os.replace`).
The core's code object is marshal-cached there too (`-B` keeps the plugin tree `__pycache__`-free).
Verified violations fail closed; only an unexpected internal crash fails open (explicit `allow`
for PreToolUse, `{}` for PostToolUse/PreInvocation), logged to `hook_errors.log` and surfaced once
as a `[HYGIENE-WARN]` system message. A self-contained bootstrap guard in each hook also catches
import/load-time crashes (e.g. a half-written core mid-edit) so they can never yield a blank deny.

## Helpers
* `scripts/ext_worker_run.py --cli qwen|claude|vibe|muse|opencode|hermes|commandcode|devin|codex --prompt P --log L
  [--receipt R] [--expect F ...] [--cwd D] [--timeout 1200] [--scope ...] [--dry-run]` — <=18 L / <=1,800 B summary.
* `scripts/reanchor_receipt.py` — <=22 L / <=160 cols / <3,200 B Turn-1 re-anchor.
* Tests: `python3 -I -B -m unittest discover -s tests -p 'test_context_hygiene.py'` (also `-O`, `-W error`).
