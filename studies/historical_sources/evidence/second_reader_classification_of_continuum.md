> Editor's note. Reader: an AI model given neutral category definitions and not told what to expect. The text below is word for word, except that local folder paths have been shortened to `<scratch>/` and `<local checkout ...>`.

**`REPORT.md` was not written.** The Write tool refused it ("Subagents should return findings as text, not write report files"), so I did not route around that. The 400-word summary comes first; the full report follows it as text. Scripts, logs and patched copies are in `<scratch>/continuum_reader/`. The repository is untouched (`git status` clean, no bytecode).

## Summary (under 400 words)

**Limit that applies throughout:** the repository cites no source for any historical item, so "comes from the historical record" is my background-knowledge judgement, not something the files show.

**Periodic-table verifier — 23 check-bearing parts with a pre-1800 name, plus 4 tool/baseline uses:**

| Category | Parts | Checks (of 82) |
|---|---:|---:|
| PRIMARY DATA | 3 | 12 |
| PROCEDURE COMPARED | 2 | 6 |
| KNOWN RESULT RECHECKED | 7 | 16 |
| NAME ONLY | 9 | 22 |
| OTHER | 2 | 2 |
| No pre-1800 name | n/a | 24 |

- PRIMARY DATA parts are the Rhind 2/17 row, the Antikythera tooth counts and the Śivasūtra list. All are uncited literals in the source; no historical file is read.
- PROCEDURE COMPARED parts are Mādhava's correction terms (against the uncorrected series) and Piṅgala's rank/unrank (against binary expansion).
- Three KNOWN RESULT parts (Sona, Bamana, al-Ṭūsī) use no recorded number; a stricter reading gives 4 KNOWN RESULT and 12 NAME ONLY.

**RENAME:** 91 rules, 840 replacements, plus 43 class names. The verifier did not refuse to run: the AST scan returned 0 and hash pins exist only in CI. 316 numeric/boolean/fraction values compared, **0 differ**; hashes match after mapping back.

**PERTURB (33 runs):**

| Group | Runs | PASS to FAIL | No change |
|---|---:|---:|---:|
| Judged historical | 17 | 17 | 0 |
| Provenance undetermined | 3 | 3 | 0 |
| Judged author-chosen | 13 | 11 | 2 |

All groups fail by the same mechanism: computed values are compared with literals.

**Documents:**
- `README.md:16` says the verifier "does not check the historical attributions attached to each entry".
- Novelty labels: none on `periodic-table-invariants/` or the curvature-triad study; N1 on galactic-shadow; N0 on both expeditions and on the site's double-slit row.

**Disagreements (9 listed):** the main one is `periodic-table-invariants/README.md:39`, "degrading any pillar flips its evidence dict and grade". In 4 runs a check failed with no flag or grade change, in 3 a flag changed without a grade change, and in 15 the table build raised instead.

**Other directories:** `studies/*` has 6 parts (2 KNOWN RESULT, 4 NAME ONLY); both expeditions use eponyms only; `site/index.html` names no pre-1800 person, text or artifact.

**Not determined:** any source for any literal, whether the "Authentic" procedures match their sources, dating of the Sona/Bamana/khipu/Casarabe material, and definitions of N0/N1/N2.

---

# Full report: how pre-1800 material enters the computations in `continuum`

Repository read: `<local checkout of Foundation-0/continuum>` (shallow checkout, one commit `c88b7d5`). Interpreter: Python 3.13.18, always `python3 -I -B`. No web search.

File abbreviations (relative to the repository root):

| Short | File |
|---|---|
| `V` | `periodic-table-invariants/verify_periodic_table_invariants.py` |
| `T` | `periodic-table-invariants/test_periodic_table_invariants.py` |
| `C` | `periodic-table-invariants/periodic_table_certificate.json` |
| `J` | `periodic-table-invariants/periodic_table_of_invariants.json` |
| `PR` | `periodic-table-invariants/README.md` |
| `RR` | `README.md` (root) |
| `W` | `.github/workflows/verify-periodic-table.yml` |

The only dated reference in `V`/`PR` is "Housner (1963)" (`V:1999`, `PR:26`). Judgements resting on my background knowledge are marked **BK**.

## 1. What was run and what was only read

**Run (in scratch copies):**
- Baseline `--check` in the three CI modes: `PASS`, rc 0, identical stdout. Summary mode: `A=15/15 B=12/12 C=19/19 D=8/8`, `OPPOSING_PAIRS=13/13 MODULAR_FLOW=15/15`.
- Baseline test suite `T` in the three modes: rc 0, 0 stdout bytes each.
- SHA-256 of `V` and `T`: `6bfd6a83…606ede` and `d5f46fe6…3997bb`, equal to the pins at `W:44-45`.
- Rename levels A and B in every mode, plus the renamed test suite.
- 33 perturbed copies and an unmodified control.
- `verify_continuum_triad.py --check` (`PASS`) and `galactic_shadow_verifier.py --check` (rc 0, offline, no Lean).

**Read only:** all scripts in both `expedition-*` directories, the Lean file, site JavaScript and Node tests, the two study test files, all workflows.

The verifier opens only its own two `.py` sources and the two JSON files (`V:2723`, `V:2981-2983`, `V:3164-3165`). No part reads bytes of a historical text from a file.

## 2. Classification: `periodic-table-invariants/`

Each check is `1 if <computed> == <literal> else 0` inside one of six tuples (`V:1531-1549`, `V:1598-1613`, `V:1777-1799`, `V:1862-1873`, `V:2034-2050`, `V:2149-2167`); there are 82.

### 2.1 Parts that carry checks

| # | Part (entry) | Where | Category | Justification | Numbers judged historical | Numbers chosen or derived by the authors | Caveat |
|---|---|---|---|---|---|---|---|
| 1 | Al-Fārābī "53-TET" inequality (PT-01) | `V:1452-1467`, check `V:1533` | **OTHER** | A ratio is plugged into `12^53 != 2^7 * 11^53`, tested by `gcd`, two residues mod 11 and equality of the gap with a 57-digit literal (`V:1456-1463`); the inequality is not a statement from a source. | `12/11` (**BK**, moderate confidence) | `53`, `2^7`, the pinned gap | Files do not say why 53 and 7 go with this author. |
| 2 | Mercator's comma (PT-01) | `V:1468-1469`, check `V:1534` | **KNOWN RESULT RECHECKED** | Confirms `3^53 / 2^84 > 1`. | `3^53`, `2^84` (**BK**) | none | |
| 3 | Zu Chongzhi 355/113 against 22/7 (PT-02) | `V:1471-1475`, helpers `V:497-525`, checks `V:1535-1537` | **KNOWN RESULT RECHECKED** | Recomputes `[3;7,15,1] = 355/113`, its closeness to pi relative to 22/7 (floor 4740) and the first better fraction 52163/16604. | `355/113`, `22/7` (**BK**) | CF form `(3,7,15,1)`; bounds `114`, `16604`; pins; Machin parameters `V:471-475`, `V:481` | `22/7` is in a variable named `arch_hi` (`V:1473`). |
| 4 | Rhind 2/17 row against greedy (PT-03) | `V:1477-1488`, greedy `V:528-538`, checks `V:1538-1539` | **PRIMARY DATA** | Three recorded denominators are a literal tuple whose sum is checked against 2/17 and whose maximum is compared with a computed greedy decomposition. | `(12, 51, 68)`, `2/17` (**BK**) | greedy pin `(9, 153)` | One row of three integers, uncited. |
| 5 | "Egyptian" 5/21 against greedy (PT-03) | `V:1489-1499`, checks `V:1540-1541` | **NAME ONLY** | Same computation on `(6, 14)`, labelled "non-`2/n` Egyptian" (`PR:15`) with no source. | none identified | `(6, 14)`, `5/21`, pin `(5, 27, 945)` | PRIMARY DATA if `(6, 14)` is a recorded decomposition; undetermined. |
| 6 | Antikythera gear trains and Metonic/Saros beat (PT-04) | beat `V:1501-1502`, check `V:1542`; trains `V:2118-2123`, helper `V:937-945`, checks `V:2158-2161` | **PRIMARY DATA** | Ten tooth counts are literal pairs multiplied into train ratios and compared with period ratios. | tooth counts `64,38,48,24,127,32` and `64,38,53,96,27,223`; `254, 223, 239, 235, 19` (**BK**: modern reconstruction values, some inferred) | pins `254/19`, `235/19`, `477/4237`, `9*53` | No reconstruction cited. |
| 7 | Qin Jiushao non-coprime CRT (PT-05) | `V:900-934`, use `V:2080-2100`, `V:2112-2116`, checks `V:2151-2152`, `V:2157` | **NAME ONLY** | An iterative pairwise-merge CRT with extended Euclid, labelled "Qin Jiushao Dayan" (`V:916`), run on 37,960 residues. | none | residues `(125, 300, 81)`, target `12345` | |
| 8 | Maya multi-clock moduli (PT-05) | `V:2081`, `V:2102-2108`, checks `V:2153-2155` | **KNOWN RESULT RECHECKED** | Recomputes `lcm(260, 365, 584) = 37960` and the pairwise gcds and lcms. | `260`, `365`, `584` (**BK**) | derived `37960, 18980, 2920, 1460, 5, 73, 4` | |
| 9 | Dresden 11960/405 (PT-05) | `V:2109-2110`, check `V:2156` | **OTHER** | Two numbers are reduced to lowest terms (`2392/81`) and used nowhere else. | `11960`, `405` (**BK**) | none | |
| 10 | Kerala / Mādhava correction terms (PT-06) | helpers `V:541-583`, use `V:1504-1529`, checks `V:1543-1547` | **PROCEDURE COMPARED** | The series with end-corrections R1, R2, R3 is evaluated at n = 50 and its error compared with the uncorrected partial sum (`V:1516-1519`). | coefficients at `V:556`, `V:561`, `V:566` (**BK**) | range `2..50`, `n = 50`, right-hand sides `V:1510-1514`, pins | Comparator is the uncorrected series, named "Leibniz" (`V:542`), itself pre-1800 and not a present-day method. |
| 11 | Al-Bīrūnī Nandana (PT-07) | `V:1552-1553`, helper `V:596-603`, checks `V:1600-1602` | **KNOWN RESULT RECHECKED** | Computes `x/(1-x)` for `x = 215989/216000`, multiplies by `130411/200`, and checks against literals. | both fractions (**BK**: I computed they equal sexagesimal `0;59,59,49` and `652;3,18`, and the product equals `12,803,337;2,9.27`) | the "14 bits" reading; pins | |
| 12 | Al-Kāshī "chord wall" (PT-07) | `V:606-610`, `V:1554-1555`, checks `V:1603-1604` | **NAME ONLY** | Evaluates the same bit-loss function at `x = 1 - 2^-(2k+2)` for `k = 25, 26`. | none | `k`, the exponent, pins `51`, `53` | |
| 13 | Al-Bīrūnī *Istīʿāb* stereographic (PT-08) | `V:620-632`, `V:693-797`, `V:1560-1581`, checks `V:1608-1610` | **NAME ONLY** | Rational stereographic and Cayley maps are checked by 19 polynomial identities and five test points. | none | test points `V:1564-1570` | |
| 14 | Pāṇini Śivasūtra decoding, Tucker C3, bit costs (PT-09) | data `V:156-173`, `V:175-220`; helpers `V:848-897`; checks `V:1627-1664`, `V:1781-1783`; `V:2133-2147`, `V:2164-2165` | **PRIMARY DATA** | A 14-row literal tuple of phoneme lists and markers is flattened to 43 slots, and 43 named classes are decoded as slices of it. | the 14 rows and their order; the selection of 43 classes (**BK**) | ASCII transliteration; the 43 expected sizes (derivable); bit-cost model | The 43/43 check compares set sizes only (`V:1635`). |
| 15 | Piṅgala *naṣṭa* / *uddiṣṭa* (PT-10) | `V:800-827`, `V:1666-1673`, check `V:1784` | **PROCEDURE COMPARED** | Two procedures labelled "Authentic Pingala Chandasastra" (`V:801`, `V:818`) are run on 510 cases and compared with each other and with the binary expansion of `k - 1` (`V:1671-1672`). | none (procedure only; **BK**: matches the rule in secondary literature) | range `n = 1..8`, pin `510` | Comparator is an unnamed expression. |
| 16 | Bamana tableau (PT-10) | `V:1693-1722`, checks `V:1787-1788` | **KNOWN RESULT RECHECKED** | XOR-derived figures are built for all 65,536 words and the parity of `wr ^ wl` confirmed even, plus agreement with the parity-check rows. | none | figure-to-row mapping `V:1712-1720` | Runner-up NAME ONLY. No recorded tableau; the comment calls it an "F_2 parity-conservation identity" (`V:1693-1694`). |
| 17 | Chokwe Sona mirror curves (PT-11) | `V:1021-1072`, `V:1616-1625`, checks `V:1779-1780` | **KNOWN RESULT RECHECKED** | A reflecting-path loop counter on an `m x n` grid is compared with `gcd(m, n)` for 576 sizes. | none | range `1..24`, wall positions, pins | Runner-up NAME ONLY. No recorded drawing. |
| 18 | Andean khipu tree-sum (PT-12) | `V:1149-1160`, `V:1760-1775`, check `V:1797` | **NAME ONLY** | A seven-node literal tree is checked for parent = sum of children; a copy with one changed leaf is checked to fail. | none identified | all seven values | |
| 19 | Casarabe `C_{2,6}` graph (PT-12) | `V:1108-1124`, `V:1127-1146`, `V:1738-1758`, checks `V:1794-1796` | **NAME ONLY** | A hub with two rings of six is generated by loops and compared with literal edges, degrees, Betti number and cut connectivity. | none identified | 13 vertices, 24 edges, layout | |
| 20 | Ibn al-Nafīs Schur complement (PT-13) | `V:1163-1180`, `V:1802-1816`, checks `V:1864-1866` | **NAME ONLY** | A Schur complement of two literal 3 x 3 matrices is compared with literal determinants. | none | `17/50`, `4/25`, `2`, `9/25` | |
| 21 | Al-Ṭūsī couple (PT-15) | `V:1951-1977`, checks `V:2036-2037` | **KNOWN RESULT RECHECKED** | The average of two counter-rotating rotations is checked to be `cos * I` at one angle; one 3 x 3 product gives `288/3125`. | none | angle `(4/5, 3/5)`, product formula `V:1966` | Runner-up NAME ONLY. One angle. |
| 22 | Dougong hysteresis (PT-16) | `V:1992-1997`, checks `V:2040-2041` | **NAME ONLY** | An elastoplastic loop-area formula is evaluated on three literals. | none | `12`, `4`, `3/2` | "Yingzao Fashi" appears only in `PR:26`. |
| 23 | Machu Picchu rocking block (PT-16) | `V:1999-2004`, checks `V:2042-2044` | **NAME ONLY** | A 1963 rocking formula is evaluated at `b/h = 1/3`. | none | `1/3` | |

### 2.2 Pre-1800 names used as tools or baselines

| Name | Where | Category | Role |
|---|---|---|---|
| Machin's arctangent formula | `V:452-483` | OTHER (tool) | Rational bracket for pi used by parts 3 and 10; not compared with an independent value (`T:343-346`). |
| "Fibonacci-Sylvester" greedy | `V:528-538` | OTHER (baseline) | Comparator in parts 4 and 5. |
| "Madhava-Leibniz" partial sum | `V:541-551` | OTHER (baseline) | Comparator in part 10. |
| Extended Euclidean algorithm | `V:900-912` | NAME ONLY | Modular inverse in the CRT solver. |

"Diophantine" appears only as an adjective (`V:125`, `V:134`, `V:1451`).

### 2.3 All 82 checks by category

| Check group | PRIMARY | PROCEDURE | KNOWN | NAME ONLY | OTHER | No pre-1800 name |
|---|---:|---:|---:|---:|---:|---:|
| Class A, 15 | 3 | 5 | 4 | 2 | 1 | 0 |
| Class B, 12 | 0 | 0 | 3 | 5 | 0 | 4 |
| Class C, 19 | 3 | 1 | 4 | 4 | 0 | 7 |
| Class D, 8 | 0 | 0 | 0 | 3 | 0 | 5 |
| Opposing pairs, 13 | 0 | 0 | 2 | 5 | 0 | 6 |
| Modular flow, 15 | 6 | 0 | 3 | 3 | 1 | 2 |
| **Total 82** | **12** | **6** | **16** | **22** | **2** | **24** |

The 24 unnamed checks are at `V:1605-1607`, `V:1611`, `V:1785-1786`, `V:1789-1793`, `V:1867-1871`, `V:2038-2039`, `V:2045-2048`, `V:2162-2163`. Fifteen of 16 entries carry a historical or traditional name in `tradition`; PT-14 does not (`J:381`).

## 3. Other directories

| Directory | Material | Category | Evidence |
|---|---|---|---|
| `studies/curvature-triad-and-transform-crossover/` | "Haytham-Khayyam hyperbolic cosine +5/16" | NAME ONLY | Name in `STUDY_REPORT.md:7` only; code is `Fraction(3, 4) * Fraction(5, 12)` and a sign test (`exact_triad_witnesses.py:375-378`). |
| same | Euler characteristic of five polyhedra | KNOWN RESULT RECHECKED | `V - E + F == 2` on five literal triples, one labelled "Maraldi" (`exact_triad_witnesses.py:601-609`). |
| same | "Kepler/Lindblad cube-square brackets" | NAME ONLY | Integer cube-root brackets of `((m-1)/m)^2`; no observed radius (`exact_triad_witnesses.py:624-643`). |
| same | "Laplace 1:2:4 residual", "Galilean" | KNOWN RESULT RECHECKED | `4 - 3*2 + 2*1 == 0` and a phase sum of three literals (`exact_triad_witnesses.py:645-647`); no ephemeris. |
| `studies/galactic-shadow-duality/` | "Al-Kashi exact Q (u = 0)" | NAME ONLY | Label on `9^S < 10^S` (`galactic_shadow_verifier.py:2529-2532`, `GalacticShadow.lean:132-140`, `README.md:25`, `REPORT.md:15`). |
| same | "Newton descent" integer root | NAME ONLY | Helper (`galactic_shadow_verifier.py:285-293`). |
| `expedition-synthesis/` | "Pythagorean", "Euclidean", "Euler-Poincaré" | NAME ONLY | `two_loop_omitted_variable.py:119-122`; `portal78_homotopy_bregman_bridge.py:30-31`, `:442-449`; `tropical_quotient_sheaf_bridge.py:815-816`, `:831`. |
| `expedition-double-slit-continuum/` | "Pythagorean 3-4-5", "Laplace", "Zeno" | NAME ONLY | `double_slit_continuum_observer.py:554`, `:565-566`, `:574`, `:721`; `DOUBLE_SLIT_PRIOR_ART.md:26`. Earliest dated source is 1927 (`DOUBLE_SLIT_PRIOR_ART.md:42`). |
| `site/index.html` | none | n/a | Section 5 is headed "A periodic table of invariants" (`:134`) but shows a ten-row sensor-channel table (`:135`), not PT-01..PT-16. |

## 4. Test 1: RENAME

**Replaced:** 51 entity groups (people, texts, places, artifact classes, transliterated terms; the seven tradition labels count as one group) through 91 ordered regex rules, 840 replacements across `V` and `T`. Also the 43 class names at `V:176-220` and their lookups at `V:1638-1640`. Tokens are case-distinct so the mapping is reversible. Changed lines: 480 in `V`, 77 in `T`. Level B additionally replaced all 42 phoneme and 14 marker symbols.

**Did it refuse to run?** No.
- The AST scan (`V:2713-2975`) returned 0 for both renamed files.
- No source-hash pin exists in the code; pins are only in CI (`W:32-45`), which I did not run. The renamed `V` hashes to `99055bbf…7460f857`, so that step would not match.
- Summary mode: all six groups full, rc 0.
- `--check` against the original JSON exited 2 with `error='class_a_name30_checks_total'`. This is a `KeyError` from looking up a renamed key in the original file, not a computation failure.
- `--write` to an empty directory then `--check` on it: `PASS`.
- Renamed test suite against renamed artifacts: rc 0, 0 stdout bytes.

**Workaround:** none beyond using `--json` and `--periodic-table-json` instead of the byte comparison.

**Comparison after mapping tokens back:**

| Leaf kind | Certificate | Table | Total | Differ |
|---|---:|---:|---:|---:|
| Integers | 104 | 83 | 187 | 0 |
| Booleans | 8 | 69 | 77 | 0 |
| Fraction or integer strings | 37 | 15 | 52 | 0 |
| **Total** | **149** | **167** | **316** | **0** |
| Other text leaves | 4 | 136 | 140 | 0 |
| Numbers embedded in text | 3 | 268 | 271 | 0 |

The three SHA-256 fields differ, as expected. After mapping back, the recomputed `result_sha256` values equal the originals (`34593b6e…`, `d6f8c023…`). Level B gave the same result and the same output hash as level A: no phoneme or marker symbol appears in either JSON document.

## 5. Test 2: PERTURB

One literal changed per run, names kept. Summary mode and `--check` mode returned the same rc and message in every run. "Table build raised" means `Entry must satisfy at least one verified structural evidence criterion` (`V:2222`).

### 5.1 Judged historical (17 runs, 8 entries)

| ID | Entry | Change (line in `V`) | Checks failed | Flag / grade | Verdict |
|---|---|---|---|---|---|
| H01 | PT-01 | `12/11` to `13/11` (1453, 1460) | 1 | `PROVABLE_OBSTRUCTION` to `EXACT_SHARED_OPERATOR` | FAIL |
| H02 | PT-01 | `2^84` to `2^85` (1468) | 1 | same grade change | FAIL |
| H03 | PT-02 | CF `(3,7,15,1)` to `(3,7,16,1)` (1472) | 3 (floor 17, beater 688/219) | table build raised | FAIL |
| H04 | PT-02 | `22/7` to `23/7` (1473) | 1 (floor 540258) | table build raised | FAIL |
| H05 | PT-03 | Rhind `68` to `69` (1478) | 1 (sum no longer 2/17) | `PROVABLE_OBSTRUCTION` to `EXACT_SHARED_OPERATOR` | FAIL |
| H06 | PT-04 | tooth `127` to `128` (2119) | 3 (Metonic 256/19) | table build raised | FAIL |
| H07 | PT-04 | tooth `53` to `54` (2121) | 2 | none | FAIL |
| H08 | PT-04 | `239` to `240` in beat (1502) | 1 (beat 242) | table build raised | FAIL |
| H09 | PT-04 | `239` to `240` in Saros product (2123) | 1 | none | FAIL |
| H10 | PT-05 | `584` to `585` (9 code sites, 4 comment/string sites) | pillars raised `Inconsistent non-coprime CRT congruences` (`V:927`) | n/a | FAIL |
| H11 | PT-05 | Dresden `11960` to `11961` (2109, 2110) | 1 (443/15) | none | FAIL |
| H12 | PT-06 | R3 coefficient `5` to `6` (566) | 3 (telescoping 0/49, speed-up 10006, enclosure) | table build raised | FAIL |
| H13 | PT-06 | R1 coefficient `4` to `5` (556) | 2 | table build raised | FAIL |
| H14 | PT-07 | `215989` to `215990` (1552) | 2 | table build raised | FAIL |
| H15 | PT-07 | `130411` to `130412` (1553) | 1 | none | FAIL |
| H16 | PT-09 | sūtra 5: swap `y`, `v` (163) | 1 (36/43) | flag changed, grade unchanged | FAIL |
| H17 | PT-09 | sūtra 14: drop repeated `h` (172) | 3 (39/43, Tucker 0 to 2, ratio 903/341) | table build raised | FAIL |

Totals: 17 of 17 FAIL. Grade changed in 3, flag only in 1, neither in 4, table build raised in 8, pillars raised in 1.

### 5.2 Provenance undetermined (3 runs)

| ID | Entry | Change | Checks failed | Flag / grade | Verdict |
|---|---|---|---|---|---|
| U01 | PT-03 | `(6,14)` to `(6,15)` (1489) | 1 | grade changed | FAIL |
| U02 | PT-01 | exponent `53` to `52` (1453, 1454) | 1 | grade changed | FAIL |
| U03 | PT-09 | remove class `cay` (208) | 2 | flag only | FAIL |

### 5.3 Judged author-chosen (13 runs)

| ID | Entry | Change | Checks failed | Flag / grade | Verdict |
|---|---|---|---|---|---|
| A01 | PT-05 | target `12345` to `12346` (2082, 2083) | 1 | `EXACT_ISOMORPHISM` to `EXACT_SHARED_OPERATOR` | FAIL |
| A02 | PT-07 | `k = 25` to `24` (1554) | 1 | table build raised | FAIL |
| A03 | PT-16 | `3/2` to `5/3` (1993) | 2 | table build raised | FAIL |
| A04 | PT-16 | `b/h` `1/3` to `1/4` (2000) | 3 | table build raised | FAIL |
| A05 | PT-13 | `9/25` to `8/25` (1808, 1810) | 2 | flag only | FAIL |
| A06 | PT-11 | sweep `[1,24]^2` to `[1,25]^2` (1618, 1619) | 1 (625 of 625 agree; literal is 576) | table build raised | FAIL |
| A07 | PT-02 | scan lower bound `114` to `115` (1475) | 0 | none | **PASS, byte-identical** |
| A08 | PT-12 | khipu leaf `20` to `19` (1763) | 1 | table build raised | FAIL |
| A09 | PT-06 | `n = 50` to `49` (1516) | 2 | table build raised | FAIL |
| A10 | tool | Machin term pairs `7` to `8` (481) | 0 | none | **PASS, byte-identical** |
| A11 | PT-15 | angle `(4/5,3/5)` to `(3/5,4/5)` (1952) | 1 | table build raised | FAIL |
| A12 | PT-10 | sweep `n = 1..8` to `1..9` (1668) | 1 (1022 of 1022 agree; literal is 510) | `EXACT_ISOMORPHISM` to `EXACT_SHARED_OPERATOR` | FAIL |
| A13 | PT-02 | scan upper bound `16604` to `16603` (1475) | pillars raised `No fraction closer to pi found in range` (`V:525`) | n/a | FAIL |

### 5.4 Common to all groups

Every run in which a serialized or checked value changed ended in FAIL. The mechanism is the same: checks compare with literals (`V:1531-1549` and the other five tuples), the validator compares again (`V:3014-3103`), and evidence flags are comparisons with literals (`V:2280-2443`). The two no-effect runs changed parameters that altered no computed value.

## 6. What the documents say about the historical attributions

- `RR:16`: "**Not verified by the code:** the verifier checks only the exact arithmetic. It does not check the historical attributions attached to each entry, and it makes no empirical, physical, or power/energy claims. Nothing is fetched over the network, and there are no external dependencies."
- `PR:3`: "…organizing cross-civilizational and modern mathematical structures by shared operator morphology rather than disciplinary labels."
- `PR:5`: "…**zero unbound external provenance hashes**…"
- `PR:39`: "Contains **`16` self-contained entries (`PT-01`..`PT-16`)** backed by **`82 / 82` in-module exact pure-$\mathbb{Q}/\mathbb{Z}$ checks** … with **zero unbound external digests**."
- `V:156`: "# Authentic 14 Sivasutras: (sutra_id, marker_id, phonemes)"
- `V:175`: "# Canonical 43 Paninian pratyaharas: …"
- `V:801`: "Authentic Pingala Chandasastra (nasta): 1-based rank k -> n-bit (0=guru, 1=laghu)."
- `V:818`: "Authentic Pingala Chandasastra (uddista): n-bit meter -> 1-based rank k."
- `V:2243`: every entry is emitted with `"verification_scope": "IN_MODULE_EXACT"` beside a free-text `"tradition"` field (`V:2239`).

Nothing else addresses the attributions. `site/index.html` does not mention the 16 entries.

## 7. Novelty labels the repository gives

| Location | Label | Text |
|---|---|---|
| `periodic-table-invariants/` (all five files) | **none** | `N1`/`N2` there are marker ids (`V:157-190`, `T:411`); `N0` is a polynomial name (`V:699`). |
| `studies/curvature-triad-and-transform-crossover/` | **none** | |
| `studies/galactic-shadow-duality/REPORT.md:6` | N1 | "**`N1`** (rigorous synthesis, exact mechanization, hardened verification, and quantitative audit correction built atop `N0` literature and existing `Foundation-0` primitives)" |
| `studies/galactic-shadow-duality/REPORT.md:22-26` | N0, N0, N0 / Prior Repo, N1, "N2 (None claimed)" | Layer table |
| `studies/galactic-shadow-duality/README.md:6`; `galactic_shadow_verifier.py:2801`; `s174_stage2_certificate.json:553` | N1 | `"novelty_classification": "N1"` |
| `expedition-synthesis/SYNTHESIS_REPORT.md:4` | N0 | "Novelty labels in this tree are **`N0`**: no mechanism-first record in two neighbouring fields is shipped here." |
| `expedition-synthesis/SYNTHESIS_REPORT.md:27, 44, 54, 65, 85, 97, 125, 126` | N0 | "labelled `N0`" per instrument |
| `expedition-synthesis/SYNTHESIS_REPORT.md:99` | N2 | refers to another party's work |
| `expedition-double-slit-continuum/DOUBLE_SLIT_CONTINUUM_REPORT.md:7` | N0 | "labelled **`N0`** in this tree…" |
| `expedition-double-slit-continuum/DOUBLE_SLIT_CONTINUUM_REPORT.md:38` | N0 | "…explicitly credited as `N0` prior art… No classical complementarity inequality, Sorkin definition, no-signaling theorem, or looped-trajectory effect is claimed as `N2`." |
| `expedition-double-slit-continuum/DOUBLE_SLIT_PRIOR_ART.md:38` | N0 | "Every row below is strictly **`N0` (established physics/mathematics)**…" |
| `expedition-double-slit-continuum/DOUBLE_SLIT_PRIOR_ART.md:28` | N2 | refers to another repository |
| `double_slit_continuum_certificate.json:2`; `double_slit_continuum_observer.py:41`, `:1122` | N0 | `"honest_novelty_claim": "N0"` |
| `site/index.html:180` | N0 | "Labelled N0; prior art fenced off by name." |

## 8. Document against code or data

1. **`PR:39`: "degrading any pillar flips its evidence dict and grade".** In H07, H09, H11, H15 a check failed with no flag or grade change. In H16, U03, A05 a flag changed and the grade did not. In 15 runs the table build raised instead. The evidence tuples use only a subset of pillar outputs (`V:2303-2308`, `V:2309-2320`, `V:2327-2341`).
2. **`"in_module_verified_entries"` is not a tally.** It is assigned from the entry count (`V:2997`) and then required to equal 16 (`V:3109`); `C:214` holds that copy.
3. **PT-03's operator string says "Min-Max-Denom Unit-Fraction Decomposition"** (`V:2470`, `J:57`). The code checks the sum and that the maximum is below the greedy one (`V:1480-1499`). I found no search over decompositions.
4. **`PR:17` "`43/43` *pratyāhāra* `C1P` decoding"; `PR:32` "Zero-Defect Minimal Partition", "zero false inclusions".** The check compares set sizes with literals (`V:1635`). Contiguity holds by construction (`V:880`). There is no independent membership list and no minimality test (`T:407-411`).
5. **`PR:33` says four Antikythera values are "computed via `gear_train_ratio`".** Two are (`V:2119`, `V:2121`); the other two are differences (`V:2120`, `V:2122`).
6. **`PR:16` reports "R = 28167341479/2200 cubits".** It is computed and checked (`V:1553`, `V:1602`) but is in neither JSON file (`C:38-46`); the unit appears only in `PR`.
7. **`STUDY_REPORT.md:7` names "Haytham-Khayyam".** No `.py` or `.json` file in that study contains either name (`exact_triad_witnesses.py:375`).
8. **Document against document:** `site/index.html:151` says "each independently audited" and `:171` defines "Exact" as checked "with an independent verifier"; `expedition-synthesis/SYNTHESIS_REPORT.md:4` says "Those are self-checks, not an independent recomputation."
9. **`RR:6-10` lists three paths** and omits `studies/` and both `expedition-*` directories.

No printed number in `PR`, `C` or `J` differs from what the code computes: `--check` passes byte for byte.

## 9. Not determinable from the files

1. Any source for any historical literal. Specifically: the edition behind `V:158-173`; the basis for "canonical 43" (**BK**: I read the list as 41 commonly cited classes plus `ra` and `cay`; counts in the literature vary); whether `(6, 14)` is a recorded decomposition; which reconstruction the tooth counts follow; the source of the two al-Bīrūnī fractions; why `53` and `2^7` go with al-Fārābī; whether the khipu numbers, Casarabe layout, Dougong parameters or `b/h = 1/3` correspond to any measured object.
2. Whether the "Authentic" procedures match their sources, and whether the tableau at `V:1698-1709` is the practice it is named after.
3. Why Ibn al-Nafīs, al-Kāshī and the *Istīʿāb* are attached to their computations.
4. Whether the Sona, Bamana, khipu and Casarabe material is pre-1800.
5. Definitions of N0, N1, N2 beyond inline glosses; "Law 4" and "Aletheia" point outside this repository.
6. Whether the missing novelty label on `periodic-table-invariants/` is deliberate.
7. History of the attributions: the checkout is shallow.
8. CI results: workflows not run; one interpreter version of the three in `W:20`.
9. The Lean proofs: not run.
10. The expedition scripts and site tests: read, not run.

## 10. Files in the scratch folder

| File | Content |
|---|---|
| `rename_tool.py`, `renameA/`, `renameB/` | Rename rules, renamed sources, reverse maps, outputs |
| `compare_rename.py` | Leaf-by-leaf comparison after mapping back |
| `perturb_driver.py`, `perturb_runner.py`, `perturb/` | 33 perturbed copies and the control |
| `perturb_log.txt`, `perturb_results.json` | Full perturbation output |
| `sub_checks.py` | Probe for the enclosure sub-checks in H12, H13, A09 |
| `orig/pti/`, `studies_copy/` | Unmodified copies used for baselines |
