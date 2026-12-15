# FRONTIER_ROUTING_GATE_SOP11C — Frontier-Only Gemini Discipline (`SOP-11c` / `K-14`)

## Permanent Rule

Frontier Gemini intelligence is reserved for frontier science and discovery. Do **not** spawn frontier Gemini workers (`invoke_subagent` with omitted/`inherit`/`pro` model, or frontier `swarm add` such as `neon`/`carbon`/`pro`) for mechanical rote work: packaging, Palomar form sheets, copy-paste submission preparation, SHA checks, PR review nits, issue filing, backports, module ports, YAML/JSON/README/workflow boilerplate, file moves/renames/syncs, PDF uploads, preflight CI chore loops, conflict fixes, or erratum packaging.

Route that work to free/unlimited external coding peers through `scripts/ext_worker_run.py`. Frontier Gemini remains appropriate for novel theorems, open problems/conjectures, falsification, counterexample discovery, SOP-27 layer peeling, cross-domain braids, obstruction theorems, new lower bounds, novel proofs, architecture design, physical mechanisms, and spectral-gap discovery.

## Mechanical Rote-Work Recipes

Run from the Aletheia plugin root or use the absolute plugin path. Replace `<TASK>` with the exact mechanical brief and keep receipts in the expedition `scratch/` directory.

```bash
python3 -I -B scripts/ext_worker_run.py --cli devin --model swe-2-1 --prompt '<TASK>' --log scratch/LOG_DEVIN_ROTE.log --receipt scratch/RECEIPT_DEVIN_ROTE.json
```

Free interchangeable lanes:

```bash
python3 -I -B scripts/ext_worker_run.py --cli muse --model muse-ember-1.1 --prompt '<TASK>' --log scratch/LOG_MUSE_ROTE.log --receipt scratch/RECEIPT_MUSE_ROTE.json
python3 -I -B scripts/ext_worker_run.py --cli opencode --model opencode/muse-ember-1.1-free --prompt '<TASK>' --log scratch/LOG_OPENCODE_ROTE.log --receipt scratch/RECEIPT_OPENCODE_ROTE.json
python3 -I -B scripts/ext_worker_run.py --cli hermes --model tencent/hy4-flash:free --prompt '<TASK>' --log scratch/LOG_HERMES_ROTE.log --receipt scratch/RECEIPT_HERMES_ROTE.json
```

For panel selection, use:

```bash
python3 -I -B scripts/select_pareto_model.py --task rote_packaging --count 3
python3 -I -B scripts/select_pareto_model.py --task mechanical_ops --count 3
```

`mechanical_ops` canonically aliases to `rote_packaging`. The route is locked to fast/free P1 coding peers (`devin/swe-2-1`, `muse/ember-1.1`, `opencode/subq-savant-1.4-free`, `hermes/hy4-flash-free`) and explicitly excludes P2/frontier models even if `--frontier` is passed.

## Deterministic Gate

`hooks/frontier_routing_pre.py` is wired in `hooks.json` as enabled block `aletheia-frontier-routing-guard` with `PreToolUse` matcher `invoke_subagent|swarm` and command `python3 -I -B ./hooks/frontier_routing_pre.py`.

The hook:

1. ignores explicit non-frontier spawns (`flash`, `flash_lite`, hydrogen/non-Gemini/external lanes, `image-generator`, and `kaizen-core`);
2. classifies `Role`+`Prompt` or `name`+`brief` with transparent deterministic rote/frontier regexes;
3. allows immediately when `[FRONTIER_SCIENCE]` or `[FRONTIER_DISCOVERY]` is present;
4. denies rote-only frontier spawns with a concrete `ext_worker_run.py` replacement command;
5. always emits explicit JSON (`{"decision":"allow"}` or `{"decision":"deny","reason":"..."}`) and fails open on malformed input or internal errors.

Use `[FRONTIER_SCIENCE]` only when the prompt names a genuinely novel scientific hypothesis, falsifier, obstruction, or discovery objective — never as a boilerplate bypass.

## Health Audit

`K-14` (`frontier_routing_discipline`) in `scripts/epistemic_health_check.py` verifies that the hook exists, is enabled with matcher `invoke_subagent|swarm`, and that `select_pareto_model.py` exposes the strict `rote_packaging`/`mechanical_ops` free-P1 route. Expected live status: `HEALTHY`, `0` alerts.
