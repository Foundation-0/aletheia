# Breakthrough Auto-Peel (`SOP-27` / `LPI-108`) & PDF Layout Gate (`SOP-26` / `LPI-105`)

This page covers the plugin's two automated gates. Both ship in this bundle:

- `hooks.json` → `aletheia-breakthrough-autopeel`
- `scripts/breakthrough_autopeel_check.py` (tests: `tests/test_breakthrough_autopeel.py`)
- `scripts/pdf_layout_audit.py`

Paths below are relative to the installed plugin directory.

---

## 1. Zero-Void Target-Repo Persistence (`LPI-103`, Mandatory)

> **Rule:** Do not leave `SOP-27` future-back unlocks, peeled design principles or falsifiable roadmaps only in `scratch/` logs or local `cartography/` ledgers. Unlocks that never reach their target repository get lost between sessions and fresh clones.

When `SOP-27` produces buildable unlocks for an active repository:

1. **Commit `docs/FUTURE_BACK_UNLOCKS.md` in the target repo.** Open a feature-branch PR that records the distilled unlocks, falsifiers and bedrock stop boundaries. Write it in plain prose with no internal IDs or host paths, and pass `aletheia audit-check --safety-scan --include-host-hygiene`.
2. **Post a linked summary on the repo's `SOP-15` Breakthrough Tracker issue**, with the PR link, so later contributors see the unlocks.
3. **Mirror into `cartography/UNLOCK_FRONTIER.md`:** the PR URL, commit SHA and tracker comment URL.

---

## 2. Automated Breakthrough Auto-Peel (`SOP-27` hook + `K-15`)

> **Rule:** Nobody should have to ask for a Why-Peel. Every newly landed `N1`/`N2`/`B2+` breakthrough starts `SOP-27` automatically.

- **Detector:** `scripts/breakthrough_autopeel_check.py` scans the scratch root (`$ALETHEIA_AUTOPEEL_ROOT`, default `Projects/expedition/scratch` under the home directory; depth `<= 3`; last `72h`) for `*_receipt.txt`, `*_CERT.json`, `*_REPORT.md` and `FULL_PAPER_DOSSIER.md`. A file counts as a breakthrough if it carries `VERDICT=N1|N2` (or JSON `"verdict": "N1..."`), `N1 exact`, `N1 candidate`, `PROMOTE_TO_STAGE2` or `TIER=B2..B4`, or if it has `STATUS=PASS` together with `CERT_SHA256=` or `TOP_PURE_INIT_LEAN_TARGETS=`. Packaging, PR, PDF and audit receipts are skipped: any file whose content has `PR_URL=`, or whose path contains a packaging token (`pr_receipt`, `sop26_`, `persist_`, `pdf_layout`, `audit_`, …). The cluster is the first directory under the root, or the receipt stem for files directly in the root.
- **Cleared when:** the cluster directory holds a `*WHY_PEEL*.md` or `COMPANION_AND_KMS_ANALYSIS.md` file, a Why-Peel treatise in the root names the cluster, or the cluster is marked peeled in the state file (`$ALETHEIA_AUTOPEEL_STATE`, default `.cache/aletheia-state/autopeel_state.json` under the home directory) with `--mark-peeled <cluster_id> --treatise <path>`.
- **Hook (`aletheia-breakthrough-autopeel`):**
  - `PostToolUse` (`run_command|write_file`) adds newly written breakthroughs to `pending` and always returns `{}`, because the PostToolUse contract cannot inject messages.
  - `PreInvocation` sends one `[ALETHEIA AUTO-SOP27 TRIGGER] ...` `injectSteps` system message. It names at most 3 clusters; the rest go out on the next call.
  - **Each breakthrough fires once.** Every `(cluster_id, artifact_sha256[:12])` key is recorded in `alerted` and never fires again. A rewritten artifact with a new SHA fires once more.
  - Workers and subagents get no message and do not use up the alert.
  - Any error, malformed stdin, or a scan over the `1.2 s` budget returns a silent `{}`.
- **On trigger:** run the `SOP-27` L0→L5 peel, `LPI-95` U-1..U-5 neighbor excavation and an exact-Q verifier. Write `SOP27_WHY_PEEL_<topic>.md` into the cluster directory, then persist `docs/FUTURE_BACK_UNLOCKS.md` in the **target repo** (§1). A treatise left only in scratch does not count.
- **Backlog:** `python3 -I -B scripts/breakthrough_autopeel_check.py --scan [--json] [--strict]`. `--strict` exits `1` while anything is unpeeled.
- **`K-15` (`unpeeled_breakthroughs`)**, where an epistemic health checker is installed, is advisory only. It reports `PASS` when nothing is unpeeled and `WARN` otherwise, never `ALERT`. It also passes if the detector script is missing.

---

## 3. Pre-Upload PDF Layout & Running-Head Gate (Mandatory for `B3`/`B4`)

> **Failure this guards against:** default `amsart` without `geometry` narrows `\textwidth` to `360pt` (`0.586` span, `126.7pt` margins). Leaving out `\title[short]{Full Title}` lets a long title push odd-page running heads past the `612pt` Letter edge. One preprint shipped a `133.87pt` overfull head ending at `x=614.54pt` and 28 edge-bleed boxes.

Before any arXiv or other public preprint upload or republish, all three gates must pass:

1. **Deterministic layout audit:** run `python3 -I -B scripts/pdf_layout_audit.py <pdf> --tex <tex> --log <log> --json`. It needs `pdftotext` (poppler) and Ghostscript (`gs`), plus `pdftoppm` for `--render-dir`. Exit codes: `0` pass, `1` gate failure, `2` tool or usage error. JSON output is identical across `-I -B`, `-I -O -B` and `-I -B -W error`. It passes only with `0` edge-bleed boxes, a column span `>= 0.68` (target `>= 0.72`), left/right margins `>= --min-margin-pt`, no overfull boxes above `--max-overfull-pt`, and `0` undefined refs or citations.
2. **150 dpi visual check:** render the title page, odd and even running-head pages, wide tables and figures, and the final page at 150 dpi. Check for even `~1in` margins, no clipped glyphs at the right edge, readable tables, and running heads that fit.
3. **LaTeX source hygiene:** set explicit `geometry` margins (`margin=1in` or `1.1in`), always give `\title[Short Running Head]{Full Title}`, load `microtype` and `xurl`, and fix every `Overfull \hbox` warning before upload.
