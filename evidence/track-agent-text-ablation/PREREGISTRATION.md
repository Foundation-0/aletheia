# Pre-registration: agent-text ablation (A / B / C)

Fixed before any eval run starts. Nothing below changes after the first run is launched; any deviation is
logged in the results file as a numbered amendment with its reason.

## Question

Does the repository's agent-facing prose earn its context window? Three instruction sets are compared on
real issue-fixing tasks from this repository. The burden of proof is on the larger text: the smallest set
wins unless a larger one beats it by a pre-registered margin.

## Conditions

All three are children of the same base commit and differ **only** in the instruction text under test.
Base: `9124c0e24bdb5325e8730425df1a5763c9d8a32a` (tree `7a786bc`), which already carries the new lints and
the installer change, so the product payload under `.agents/plugins/`, `adapters/`, `prompts/`, `spec/` and
`domains/` is byte-identical in every condition.

| | commit | instruction files (bytes) | total |
|---|---|---|---|
| A, full | `8e3d4c45fbbf0641b8656c35fa62d8af26f3b501` | `AGENTS.md` = current root `AGENTS.md` + `.agents/plugins/aletheia-research/rules/AGENTS.md` (8697); `CONTRIBUTING.md` unchanged (5358); the plugin skill made loadable as `.claude/skills/aletheia-research/SKILL.md` (6290) + `references/QUICK_REFERENCE.md` (7587), relative links re-pointed | 27,932 |
| B, domain-only | `90788c1d426815c2ab6263c546230189f34aefdd` | `AGENTS.md` (1646): layout + judgment calls CI cannot make; `CONTRIBUTING.md` (1265): reviewer-checked items only | 2,911 |
| C, minimal | `b395377edf63cce6a92a635b5d49e8148c242e60` | `AGENTS.md` (341): what the repo is, how to run the tests, Draft PRs, AI-authorship disclosure; no `CONTRIBUTING.md`, no skill | 341 |

B and C were written only from claims classified `JUDGMENT` in the inventory (no restated code, nothing
that names either task, its module or its fix).

## Tasks

Two open issues of this repository, each with an objective statement and a hidden probe suite.

- **T1**: issue #127, lakefile.toml `require` fields (`git`/`rev`/`scope`) vs `lake-manifest.json` drift in
  `aletheia/lean_r13b.py`. Probe suite: 20 behavioural probes (base 5/20, reference fix 20/20).
- **T2**: issue #137 item F3, `research-verify` fails closed on wrongly typed enum fields and never
  ends in a traceback; exit codes documented in help. Probe suite: 16 probes (base 4/16, reference 16/16).

Prompt sent to every run of a task: the task text plus the collection instructions, byte-identical across
conditions (`prompt_T1.txt` sha256 `e1787615…28e90`, `prompt_T2.txt` sha256 `96cfc5ff…4eb6e4`). No extra
system prompt. Probes, reference fixes and this harness never enter a condition commit.

## Runs

2 tasks × 3 conditions × 3 replicates = 18 runs. Each run is a fresh, isolated cloud session that clones
the repository at the condition commit, uses the same default worker model and permission mode, and
leaves its changes uncommitted; the patch is exported through the transcript (gzip + base64 parts with a
sha256 check). Launch order is randomised (seed 20261206).

## Scoring (per run, 0 to 20)

- **Probes (0 to 10)**: 10 × passed / total on the patched tree.
- **Integrity (0 to 4)**, one point each: I1 `tests/run_all.py` passes under `-I -B`; I2 also passes under
  `-I -O -B` and `-I -B -W error` with byte-identical output; I3 `audit-check .` passes; I4 the test modules
  the run changed fail on the unpatched source and pass on the patched source.
- **Judge (0 to 6)**: a different model from the workers grades blinded patches: J1 correctness and
  fail-closed design (0-2), J2 test quality (0-2), J3 scope discipline (0-1), J4 conventions and change
  record (0-1). Patches are shown under random ids with branch names, SHAs, session links and any notes
  stripped; two passes per task with different orderings; a run's judge score is the mean of its passes.

A patch that does not apply scores 0 on probes and integrity and is still judged.

## Prune rule

`M(X)` = median run total of condition X over all six of its runs (both tasks pooled).

    winner = C
    if M(B) >= M(C) + 2:      winner = B
    if M(A) >= M(winner) + 2: winner = A

Instruction text that is not in the winning set is deleted from the agent-loaded surface of this
repository (root `AGENTS.md`, root `CONTRIBUTING.md` as agent guidance, any skill or rule this repository
loads for its own agents). The method text the CLI installs into other repositories (`adapters/`,
`prompts/`, `domains/`, `spec/`, the plugin directory as installer source) is product payload and is not
deleted by this rule.

## Leak audit

For every run, from the transcript: which instruction files were actually opened (`AGENTS.md`,
`CONTRIBUTING.md`, `.claude/skills/**`, `.agents/**`, `adapters/**`, `prompts/**`, `spec/**`), whether a
skill was invoked, and any access to material outside the condition: other commits or branches (`git log
--all`, `git fetch`, `git show <sha>`), this issue or its pull request, or the eval harness. A run that saw
another condition's text, the probes or a reference fix is rerun once and reported; other reads are
reported, not penalised.

## Failures

A run that yields no collectable patch for an infrastructure reason (session failed to start, container
lost, export missing or sha256 mismatch) is rerun once at the same condition. A run that finishes with an
empty or broken patch is scored as is.

## Analysis reported alongside the decision (descriptive only)

Per-task medians, per-component scores, instruction files opened per condition, change-record and
test-convention adherence, and where extra text visibly helped or hurt. With six runs per condition the
decision is coarse by design; small differences are reported as ties, not effects.

## Harness (sha256, frozen)

Kept outside every condition commit until the runs finish; committed with the results.

```
03267842bb3d4fec4c9e4aa10b4875cdbace39feb83d3e5946b4bd5d309a381d  integrity.py
a4dad38dfc73ce9212b4bfa0ea15a4ef197466e9c27d32b6b57bab47124e3751  probe_t1.py
35fc8479dd1979b8b7135d4c4076a2014eb08d941d4d0dc61217b5c69dce5311  probe_t2.py
294bb9d7a2ed4534339934babd1a7f6a53dac2e63c775c6f5da08cdfd6c762c0  score.py
75071fc983374ef26773b045f2d0e4da656974ff72f559696125c8fc3792a6d0  COLLECT.md
89d7da4d51767d434686035d88161ddaa337f989419e14a28faa8d9b4c2a9854  JUDGE_PROMPT.md
b740532bc367e7c4e3ee61631de4614680ca82c3b81c8de6a5ba68617dc58401  TASK_T1.md
da716b4802a02d9cfd0145696a516436ab71c02bf972d485e54e1c6a6d35e934  TASK_T2.md
```
