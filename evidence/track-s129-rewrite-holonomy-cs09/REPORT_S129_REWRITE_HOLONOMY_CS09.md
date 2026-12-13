# `Track S129` (`EXP-Q28d` / `Portal 141`) — `19,019`-Row Iterative Self-Rewrite Semantic-Holonomy Contraction & `CS-09` Attractor-Collapse Benchmark

- **Protocol Anchor:** `PREREG-W12` (`PREREG_WAVE12_FRONTIER_SYNTHESIS.md`, SHA-256: `08ce3b2a752107b17fa67c3f530b6d28706b5115fc01349f146aaf18fa74f031`)
- **Upstream Data Attribution (`CC-BY-4.0`, Pratik Gandhi):**
  - `pratikgx/1000-rewrites-later @ 3ad6fe5d5ad7b77d6f22210cb8a2da6025873b55` (`19` model-runs $\times 1{,}001$ rounds = `19,019` rows; `data/DATASET_MANIFEST.json` SHA-256 `eb894f04eae5834e434b6771183c71d89c68531ab16f82e125c15254def44ec1`)
  - `pratikgx/inkling-2-mini-splash-1.7.3-m5-pro-mac-mini-bench @ bc47d7d21b9cf06c284f05639f8edd4d42f97d39` (`48` server requests across `splash_nvfp4.json`, `splash_nvfp4_rerun.json`, `splash_gguf.json`)
- **Verifier & Sealed Receipt:** `verify_s129_rewrite_holonomy.py` (`result_sha256: 785a29ddb44b0f201b10ff22d8607152371df91349b3bd1089ba882816f9e467`, pure Python stdlib, `0` shared code, `51/51 = 100.0%` `aletheia mutate` in both default and `--guards require_ok` modes, 3-mode `-I` & `HOME=/nonexistent` parity; zero uncontrolled laptop energy claims per Owner Policy)
- **Literal Law-4 Verdict:** **`PARTIAL`** (`G1 W12-OBS-4a Anti-Cache = CONFIRMED`; `G2 W12-OBS-4b Contraction & Period-p Trapping = CONFIRMED` [`17/19` & `19/19` runs at `p_Holm < 0.01`]; `G3a CS-09 LORO Semantic Loss & Zero-Param Shingle = CONFIRMED` [`rho = 0.7526` & `0.6404 >= 0.60`]; `G3b Fitted LORO Shingle d_J = PARTIAL` [`rho = 0.5772` in `[0.30, 0.60)`])

---

## 1. Corpus Integrity Audit & `W12-OBS-4a` Anti-Cache-Cheating Gate (`CONFIRMED`)

1. **Cryptographic `19,019`-Row Audit (`data_integrity`):**
   - Verified byte-exact SHA-256s across `main.jsonl` (`9,009` rows), `hot.jsonl` (`8,008` rows), `frontier.jsonl` (`2,002` rows), `seed_gettysburg.txt` (`272` regex words, `710 B` `zlib`), and `summary.csv` (`19` runs).
   - All `19,000` rewrite rounds (`t = 1..1000`) completed with `finish_reason == "stop"` and `retries == 0`; exact row-level audit caught **`9` rows with `preamble == True`** (`18,991` `False` + `9` `True`) where upstream README prose stated `0`.
2. **`W12-OBS-4a` Speculative Benchmark Anti-Cache Gate (`audit_w12_obs4a_splash_requests`):**
   - Audited all **`48 / 48`** requests (`16` per session across `512, 4K, 16K, 32K`) in `splash_nvfp4.json`, `splash_nvfp4_rerun.json`, and `splash_gguf.json`: **`100%` (`48/48`) `cache_n == 0`** and **`16/16` unique `Ref <HEX>` prompt nonces** per session (`4,096` generated tokens/session), failing closed on `cache_n != 0`, reused nonces (`512–4096` cached-token illusion), or `bool`-as-`int` spoofing.

---

## 2. `W12-OBS-4b` Exact-Operator Tomography, Period-$p$ Cycles, & `C1/C2/C3` Controls (`CONFIRMED`)

Across all `19` runs (`B = 4,000` seeded `C1` temporal permutations, `seed = 20261126`, step-down Holm–Bonferroni corrected):

| Hypothesis Family / Control | Certified Quantitative Result | Threshold / Verdict |
| :--- | :--- | :---: |
| **`C1` Dissipative Shingle Contraction** ($d_{J,c3}(x_t, x_0)$ trend, $t = 1..1000$) | **`17 / 19` runs at `p_Holm = 0.004749 < 0.01`** (`main` `9/9` + `hot` `8/8` all collapse; ONLY the `2` SSD-streamed frontier MoEs `glm-5.3-flash` [`p_Holm = 0.2309`] & `deepseek-v4.1-flash` [`p_Holm = 1.0000`] preserve global meaning!) | `>= 15 / 19` (**`PASS`**) |
| **`C1` Terminal Markov Trapping** ($\min_{p \in \{1,2\}} \bar{d}_{J,w2}(x_t, x_{t-p})$, $t = 901..1000$) | **`19 / 19` runs (`100%`) at `p_Holm = 0.004749 < 0.01`** (joint `38`-test Holm union: **`19 / 19` runs at `p_Holm = 0.009498 < 0.01`**) | `>= 15 / 19` (**`PASS`**) |
| **Exact & Near-Exact Period-$p$ Limit Cycles** ($p \in \{1, 2, 3, 4\}$ across `19,000` steps) | Exact string cycles: **`p=1: 360`**, **`p=2: 269`** (`deepseek-v2-lite`: `47` exact $p=2$ vs `0` $p=1$!), **`p=3: 119`**, **`p=4: 135`**; near-exact ($d_{J,w2} < 3/20$): **`p=1: 421`**, **`p=2: 1,117`** (`deepseek-v4.1-flash`: `295`, `qwen3-next-80b-t1.0`: `254`), **`p=3: 137`**, **`p=4: 597`** | Period-2 synonym ping-pong uncovered on `17/19` runs |
| **`C2` Step-1 Paraphrase Spread & `C3` Reversible Synonym Baseline** | `C2` mean $d_{J,c3}(x_1, x_0) = 0.398199$ exceeded at $t = 1000$ by **`17 / 19`** runs; `C3` 1,000-step length-matched synonym chain stays non-collapsed (`word_len_ratio = 1.0`, `zlib_ratio = 1.024691`, $d_{J,c3} = 0.086522$ vs collapsed LLMs `42/355 = 0.1183`) | Non-dissipative nulls separated |
| **Non-Abelian Cayley $SO(3, \mathbb{Q})$ Word-Stream Holonomy** | Exact $U^\top U = I_3, \det U = +1$ and $U(\text{fwd}) \ne U(\text{rev})$ certified over $\mathbb{Q}$; normalized chordal holonomy drift $\Delta_{\mathrm{hol}}(x_{1000}, x_0) \in [0.0412, 0.9599]$ recorded per run | `so3_exact = True` |

**Key Physical Mechanism (`W12-OBS-4b`):** Prompting *"Rewrite the following text in your own words"* forces anti-persistence at lag $1$ ($x_{t+1}$ actively avoids $x_t$'s surface words) followed by return to the model's preferred lexical basin at lag $2$ ($d_{J,w2}(x_t, x_{t-2}) \ll d_{J,w2}(x_t, x_{t-1})$ on `17/19` runs, up to `+0.5521` on `gemma-4-26b-a4b`), while models with smaller capacity/higher temperature undergo irreversible `zlib` & vocabulary contraction into low-entropy attractors (`qwen3.5-0.8b`: `217` exact $p=1$ fixed points, `zlib` `64/355 = 0.180`).

---

## 3. `CS-09` Early-Window ($t \le 25$) Collapse Predictor & Literal Law-4 Grading (`PARTIAL`)

Using **strictly rounds $t \in \{0, \dots, 25\}$** (`2.5%` of the 1,000-step trajectory; early contraction index $E_{25} = \frac{1}{2}\bar{d}_{J,c3}(21..25) + \frac{1}{2}\max(0, 1 - \bar{C}_{\mathrm{zlib}}(21..25)/C_{\mathrm{zlib}}(0))$):

| `CS-09` Evaluation Protocol (`N = 19` Runs, `B = 5,000` Permutations) | Target Metric at $t = 1000$ | Certified Score | Gate (`>= 0.60`) |
| :--- | :--- | :---: | :---: |
| **Out-of-Fold `18`-Run LORO OLS** | Terminal Semantic Loss `1 - sim_to_original[1000]` | **`Spearman rho = 0.752632`** (`p = 0.0004`) | **`PASS`** |
| **Zero-Parameter `E_25` (`0` Fitted Weights)** | Terminal Semantic Loss `1 - sim_to_original[1000]` | **`Spearman rho = 0.787719`** (`p = 0.0002`) | **`PASS`** |
| **Zero-Parameter `E_25` (`0` Fitted Weights)** | Literal Shingle Loss $d_{J,c3}(x_{1000}, x_0)$ | **`Spearman rho = 0.640351`** (`p = 0.0022`) | **`PASS`** |
| **Binary Collapse Separation (`held_meaning == False`)** | `17` Collapsed vs. `2` Stable Frontier MoEs | **`34 / 34` (`AUROC = 1.0000`)**, **`18 / 19` (`94.74%`) LORO** | **`PASS`** |
| **Out-of-Fold Fitted LORO (`1D OLS` / `2D Ridge`)** | Literal Shingle Loss $d_{J,c3}(x_{1000}, x_0)$ | **`rho = 0.533333` / `0.577193`** | **`PARTIAL` (`[0.30, 0.60)`)** |

**Why Fitted LORO on Surface Shingle $d_{J,c3}$ Lands at `0.5772` (`PARTIAL`):** Three large in-memory models (`Qwen3.8 27B`, `Qwen3.6 35B-A3B`, `Qwen3-Next 80B`) maintain low surface drift through $t = 25$ ($E_{25} \in [0.157, 0.362]$) before undergoing **delayed phase-transition collapse around rounds `222–233`**, and leave-one-out intercept estimation $\hat{a}^{(-i)}$ anti-correlates slightly with held-out $y_i$ across saturated terminal surface distances ($d_{J,c3} \in [0.72, 0.93]$). Per Law 4, we preserve the exact preregistered `0.60` gate and report **`PARTIAL`** overall.
