# Track S129 (`EXP-Q28d` / `CS-09`) — Iterative Self-Rewrite Contraction & Coordinator Compaction vs. Mind Crystal Diagnostic

Iterating a lossy rewrite operator over a text contracts it along two distinct failure modes depending on whether the input stream is closed or rolling. On a fixed seed (`pratikgx/1000-rewrites-later`, `19` runs $\times 1{,}001$ rounds = `19,019` rows; `CC-BY-4.0`, Pratik Gandhi, commit `3ad6fe5d5ad7b77d6f22210cb8a2da6025873b55`), `17/19` models undergo dissipative char-3-shingle collapse (`p_Holm = 19/4001 = 0.004749`) and `19/19` trap into period-1 or period-2 Markov basins (`360` exact $p=1$ fixed points, `269` exact $p=2$ synonym ping-pong cycles, `1,117` near-exact $p=2$ returns); only two frontier MoEs (`glm-5.3-flash`, `deepseek-v4.1-flash`) retain global meaning, while the zero-parameter early contraction index $E_{25}$ over the first `25` rounds predicts terminal semantic loss at `Spearman rho = 0.787719` (`p = 0.0002`, `AUROC = 1.0000` on binary collapse). Under literal Law-4 grading against `PREREG-W12` (`08ce3b2a752107b17fa67c3f530b6d28706b5115fc01349f146aaf18fa74f031`), the benchmark records **`PARTIAL`** because out-of-fold fitted LORO ridge on surface shingle distance lands at `rho = 0.577193 < 0.60` due to delayed phase transitions around rounds `222–233`.

Applying the same `S129` instruments directly to `96` chronological coordinator compaction checkpoints (`2026-11-21` to `2026-12-06`, privacy-sanitized aggregate receipts only) uncovers a second, quieter regime (**`SURFACE_STABLE_SYMBOLIC_EVAPORATION`**). Because fresh operational logs refill the `~36 KiB` summary budget at every compaction, rolling summaries evade naive `zlib` contraction (`15433/11545 = 1.337`) and show `0/94` period-2 ping-pong steps — yet verbatim LaTeX equations still die `10.22×` faster than bare track identifiers (`lag 1`: `26/485 = 5.36%` vs `1318/2406 = 54.78%`, paired sign-flip `p = 1/4001`; `lag 5`: **`0/469 = 0.00%`** vs `601/2346 = 25.62%`). By contrast, a patch-in-place Mind Crystal (`coordinator_crystal.md`, `9,022 B`) edited directly from primary `T^0` artifacts holds `27` LaTeX equations (`56` substantive relational spans) at **`21.01×`** higher LaTeX equation density (`3.0645` vs `0.1458` / KiB) in `4.01×` fewer bytes; even the post-adoption checkpoint (`#96`) that kept `15/28` of the crystal's identifiers dropped `26/27` of its LaTeX equations. Longitudinal crystal persistence over $k \ge 5$ patch cycles remains future telemetry.

## Contents

- `verify_s129_rewrite_holonomy.py`, `test_s129_rewrite_holonomy_r5.py`, `s129_rewrite_holonomy_results.json`, `REPORT_S129_REWRITE_HOLONOMY_CS09.md`: Pure-stdlib `19,019`-row + `48`-request `W12-OBS-4a`/`W12-OBS-4b`/`CS-09` verifier (`51/51` `aletheia mutate` killed).
- `diagnose_compaction_vs_crystal.py`, `test_diagnose_compaction_vs_crystal_r5.py`, `s129_coordinator_vs_crystal_results.json`, `FINDINGS.md`: Pure-stdlib two-regime coordinator-compaction vs. Mind Crystal diagnostic (`55/55` `aletheia mutate` killed, privacy-sanitized aggregate JSON receipt).
- `data/DATASET_MANIFEST.json`, `data/seed_gettysburg.txt`, `data/summary.csv`: SHA-256-pinned upstream anchors (`pratikgx/1000-rewrites-later @ 3ad6fe5d` & `pratikgx/inkling-2-mini-splash-1.7.3-m5-pro-mac-mini-bench @ bc47d7d2`, `CC-BY-4.0`, Pratik Gandhi).

## Offline Verification (`CUDA_VISIBLE_DEVICES=""`, `3× -I` Parity)

```bash
python3 -I -O -B -W error verify_s129_rewrite_holonomy.py --check
python3 -I -O -B -W error test_s129_rewrite_holonomy_r5.py
python3 -I -O -B -W error diagnose_compaction_vs_crystal.py --check s129_coordinator_vs_crystal_results.json
python3 -I -O -B -W error test_diagnose_compaction_vs_crystal_r5.py
```
