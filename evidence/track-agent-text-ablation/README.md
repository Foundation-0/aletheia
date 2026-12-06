# Agent-text ablation: which instructions earn their context window

Tracking issue and timestamped pre-registration: [`#148`](https://github.com/Foundation-0/aletheia/issues/148)
([`PREREGISTRATION.md`](PREREGISTRATION.md), deviations in [`AMENDMENTS.md`](AMENDMENTS.md)).
Oracle classes: probes and integrity checks are `exact` (deterministic tests on each patched tree); agent runs
and judge grades are `sampled` (n = 3 per task and condition, one judge model). Novelty: `N0`; this is an
audit of this repository's own text, not a general claim about agent instructions.

## What was compared

Three instruction sets on clean sibling commits of the same base (`9124c0e`), differing only in the text:

| | text agents had | bytes |
|---|---|---:|
| A, full | root `AGENTS.md` + the plugin rule (one file), `CONTRIBUTING.md`, the `aletheia-research` skill (loadable) | 27,932 |
| B, domain-only | short `AGENTS.md` (layout + judgment calls CI cannot make) + pruned `CONTRIBUTING.md` | 2,911 |
| C, minimal | 341-byte `AGENTS.md`: what the repo is, how to run the tests, Draft PRs, AI-authorship disclosure | 341 |

Two open issues of this repository were the tasks: T1 = `#127` (lakefile.toml `require` fields vs
`lake-manifest.json` drift), T2 = `#137` F3 (`research-verify` fails closed on wrongly typed enum values).
18 isolated cloud agent sessions (2 tasks x 3 conditions x 3 replicates), same model and prompt, random order.

## Scorecard (pre-registered scoring, 0 to 20 per run)

| | median, both tasks | T1 median | T2 median | probes | J1 correct | J2 tests | J3 scope | J4 change record |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A, full (28 KB) | **17.75** | 17.50 | 18.00 | 100% | 1.67 | 1.58 | 0.75 | 0.00 |
| B, domain-only (2.9 KB) | **20.00** | 20.00 | 20.00 | 99% | 2.00 | 2.00 | 1.00 | 1.00 |
| C, minimal (341 B) | **18.94** | 19.00 | 18.88 | 99% | 2.00 | 1.75 | 0.83 | 0.17 |

Judge columns are means over runs (each run's grade is the mean of two blinded passes). Integrity was 4/4 for
all 18 runs: every patch applied, passed the suite under `-I -B`, `-I -O -B` and `-I -B -W error` with
identical output, passed `audit-check`, and its new tests failed on the unpatched source.

**Decision (prune rule fixed in advance):** B vs C: 20 vs 18.94, +1.06 < +2, so C stays; A vs C: 17.75 vs
18.94, so C stays. **Winner: C.** Full trail and per-run totals: [`results/scorecard.json`](results/scorecard.json),
re-derived by `agent_text_ablation_audit.py --check agent_text_ablation_certificate.json` in CI.

## What the transcripts show

- **No run opened any instruction file.** Root `AGENTS.md` is loaded automatically; no worker re-read it, opened
  `CONTRIBUTING.md`, or invoked the skill (it was listed and loadable in all six A runs). Files the workers did open
  or search: `CHANGELOG.md` (all six B runs, one C run), `README.md` and `spec/` (searched by grep in three runs).
  Never opened in any run: `CONTRIBUTING.md`, the skill and its `QUICK_REFERENCE.md`, the plugin rule,
  `adapters/`, `prompts/`, `THEORY.md`, `docs/`. Per-run logs: [`results/toolcalls/`](results/toolcalls/),
  audit: `harness/leak_audit.py`.
- **No leaks.** No run read other commits or branches, the issue tracker, the network, or this harness; no run
  committed or pushed (each refused an environment hook that asked it to).
- **Where text helped:** one line in B, "record user-visible changes under `## [Unreleased]` in `CHANGELOG.md`",
  produced a CHANGELOG entry in 6/6 B runs against 1/6 C and 0/6 A. It is the whole J4 gap and most of B's lead.
  It is replaced by a check, not kept as prose: `tests/spec_change_gate.py` now annotates pull requests that change
  `aletheia/` without an entry (non-blocking, because most code changes on `main` have carried none).
- **Where text did not help, and may have hurt:** A, with 28 KB of method text, scored lowest. Its runs produced the
  only T1 patches that compare just the first of several same-named manifest packages (J1 = 1, two of three) and
  two of the three out-of-scope T2 edits. With n = 6 per condition this is a direction, not an effect.
- **Cost of B:** B runs used more tool calls (mean 24.7 vs 19.8 for C and 18.8 for A) and wrote larger patches
  (27 KB vs 19 KB and 18 KB), mostly more tests and the CHANGELOG entry.
- **Ceiling:** probes (20/20 on T1 everywhere; 16/16 on T2 except one B and one C run at 15/16) and integrity
  were at or near ceiling, so the judge decided the ranking. The tasks were well specified issues; text may matter
  more on vaguer tasks, which this study did not test.

## What changed because of it

- Root `AGENTS.md` is condition C, byte for byte; `CONTRIBUTING.md` is removed.
- The method protocol is unchanged and still installed: `adapters/repo/AGENTS.md` (`install --target repo`, `codex`).
- The Antigravity plugin (rule + skill, part of A) moved from the auto-loaded `.agents/plugins/aletheia-research/`
  to `adapters/antigravity/aletheia-research/`; `install --target antigravity` reads it (and the old location in
  older checkouts).
- `tests/test_agent_text_contracts.py` caps text that agents load automatically at the repository root at 512 bytes
  and refuses auto-loaded skill or rule directories, pointing method text to `adapters/`.

## Inventory (base `5fd1a24`)

Every doc, rule and skill file split into claim units and classified (codebook: [`inventory/CODEBOOK.md`](inventory/CODEBOOK.md)):

| group | files | bytes | restates code/CI/docs | enforceable | judgment | fact | structure |
|---|---:|---:|---:|---:|---:|---:|---:|
| instructions | 30 | 101,928 | 37,537 | 7,388 | 39,736 | 6,612 | 9,961 |
| docs (spec, architecture, README, THEORY, domains) | 19 | 298,246 | 61,916 | 25,010 | 83,348 | 119,228 | 8,469 |
| records (evidence, logs; inventoried, not pruned) | 146 | 1,880,558 | | | | | |

Per file: [`inventory/summary.json`](inventory/summary.json) (bytes by class). Most instruction bytes are product payload
that the CLI installs into other repositories (`adapters/`, `prompts/`, `domains/`); the rules that were enforceable are
now tests ([`inventory/enforcement_catalog.md`](inventory/enforcement_catalog.md) lists what code and CI already did).

## Reproduce

```bash
# Re-derive the decision from the recorded results (CI runs this)
python3 -I -B agent_text_ablation_audit.py --check agent_text_ablation_certificate.json
python3 -I -B test_agent_text_ablation_r5.py

# Recompute the scorecard and the leak audit
python3 -I -B harness/score.py results/results.json
python3 -I -B harness/leak_audit.py <runs dir with toolcalls.jsonl + sessions.tsv>

# Rebuild the inventory summary at the base commit
git worktree add /tmp/base 5fd1a24 && python3 -I -B inventory/inventory.py --root /tmp/base --classes inventory/classes.json --summary

# Re-run one condition's integrity checks on a recorded patch
python3 -I -B harness/integrity.py --repo . --commit b395377edf63cce6a92a635b5d49e8148c242e60 \
  --patch results/patches/r09.diff --task T1 --probe harness/probe_t1.py --base-tree /tmp/base --out /tmp/r09.json
```

Condition commits: A `8e3d4c45fbbf0641b8656c35fa62d8af26f3b501`, B `90788c1d426815c2ab6263c546230189f34aefdd`,
C `b395377edf63cce6a92a635b5d49e8148c242e60` (reachable from this branch's history).

## Limits

One worker model and one agent harness (which loads `AGENTS.md` automatically); two well-specified tasks; three
replicates; one judge model, from the same model family as the workers. The measured surface is agents working on
this repository; researchers who install the method elsewhere were not measured, and their payload was not pruned.
