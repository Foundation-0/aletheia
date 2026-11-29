# Evidence file: second reader classification of existing studies

**What this is.** The report of a background reader run on 2026-11-29, saved word for word apart from two mechanical edits: local scratch paths are replaced by `<scratchpad>/` and the checkout prefix is removed from repository paths. It is the output of an AI model, not a reviewed publication.

**Brief.** Second reader. Briefed to classify, from code and data files, how historical material enters each study in the three repositories. It was not told what the first reader expected.

**How to read the sourcing.** The reader was told to tag every claim: a source it opened, a source seen only in a search summary, or recall. Those tags are the reader's own. Claims re-opened and confirmed by the coordinating session are listed in `../README.md` under "What was re-checked". Everything else here is unchecked beyond the reader's own tag.

---

## Scope and method

All three repos were read; nothing in them was modified. READMEs were used only to locate things. Category answers rest on the code and data files cited.

For the deletion test I also ran a scratch check outside the repos: `<scratchpad>/deltest/run_deltest.py`. It loads a certifier's source in memory, swaps about 80 historical name tokens for neutral tokens, runs both versions and compares every integer, boolean and rational leaf of the two certificates. "Anonymized run" below refers to this.

Excluded as out of scope: standard eponyms (Pythagorean, Euler, Newton's method as a label, Descartes' rule, Kepler problem) and the project name `maya-inkling`.

Roots: B = `bayt-al-hikma`, A = `aletheia`, C = `cave-expedition`. File:line references inside an entry are relative to that entry's directory.

## Per-study findings

**1. B/arabic-continuum** (AUDIT-091-V2)
- Input: PRIMARY_DATA. `arabic_continuum_audit.py:1000-1004, 1045-1057`, e.g. `_read_lines(os.path.join(corpus_dir, "tanzil-quran-uthmani.txt"))` and `"openiti_controls/ibn_muqaffa_kalila.txt"`. It reads the Qur'an text, Leeds morphology v0.4, two English translations and five OpenITI texts.
- This happens only with `--live`. The default mode replays `STANDALONE_FIXTURE` counts and "reads no text" (`:7, :108, :1249-1250`). `B/corpora` is absent from the checkout.
- Deletion: no. Names are file-path labels; statistics come from token sequences. Not executed, since the corpora are absent.
- Numbers: (a) `B/fetch_corpora.py:21-135` gives URL, edition, byte size and sha256 per file. The 9 probe roots are author-selected (`B/PREREGISTERED_HYPOTHESES.md:29`).
- Labels: N0 (`ARABIC_CONTINUUM_AUDIT_REPORT.md:11`). FALSIFIED pointwise mirror; EXPLORATORY_INCONCLUSIVE_NOT_SEPARATED boundary inclusio (`arabic_continuum_oracle.py:712, 726`); RETRACTED absolute cohesion ladder (`B/PREREGISTERED_HYPOTHESES.md:18-20`).

**2. B/arabic-lexicon** (AUDIT-094-V2)
- Input: PRIMARY_DATA, the same nine files (`arabic_lexicon_audit.py:927-931, 971-976`).
- Deletion: no (not executed).
- Numbers: (a), plus 15 author-selected roots (`B/PREREGISTERED_HYPOTHESES.md:30`).
- Labels: N0 (`ARABIC_LEXICON_TOPOLOGY_REPORT.md:11`). `"single_corpus_descriptive_morphology"` (`arabic_lexicon_oracle.py:606`). Per-root Holm fails for `wzn` and for Pickthall `Erj` (`B/PREREGISTERED_HYPOTHESES.md:26`).

**3. B/verification/outside-recount**
- Input: PRIMARY_DATA. An independent recount of the same nine texts (`recount2.py`, `recount2b.py`, `nulls2.py` take the corpus directory), plus probes of the two lineage checkers.
- Deletion: no. Numbers: (a).
- Labels: no N label. README "Not run": "The cited editions behind the historical inputs were not checked against the books". `outputs/lineage_probes_Ib.txt` shows "MINE V4: same legal edge with nonsense citation text … certified=True" for both checkers.

**4. B/polymath-lineage** (AUDIT-092R2), file `bayt_al_hikma_polymath_certifier.py`
- (a) KNOWN_RESULT_RECHECKED:
  - al-Biruni Nandana: `:827 h_biruni = Fraction(652_055, 1_000)`, `:839 cos34_sex_digits = (59, 59, 49, 26, 9)`, `:860 biruni_reported = 12_803_337`.
  - Thabit rule n=2,3,4 (`:523`), x²+10x=39 (`:771-776`), Alhazen quartic at A=(2,0), B=(0,3) (`:615`), Tusi couple (`:870-878`).
- (b) NAME_ONLY:
  - "Ibn Rushd witness" is a quadratic through 3 points (`:658-663`).
  - "al-Jazari valve" is e←(1−μ)e (`:881-887`).
  - "al-Kindi" is an L1 distance of 4 author frequencies (`:819-823`).
  - Laurent/Schur numerator (`:784-793`).
- (c) OTHER: lineage graph of 13 nodes and 14 edges with hard-coded years and edition strings (`:70-384`), checked by chronology rules (`:984-1005`).
- Deletion: no. Anonymized run: 364 substitutions, 223 leaves identical.
- Numbers: Biruni values are (b), cited at `:903-904` (Ali 1967, Kennedy 1973). The rest are (c) or standard. Citation fields are checked only for key set and ASCII (`:425-432`).
- Labels: N0 (`:1150`). `"ARITHMETIC_FIT_HYPOTHESIS_SINGLE_NUMBER"` (`:906`). `"encoding_consistency_only": True` (`:1029`).

**5. B/veins-and-branches** (AUDIT-095R), file `bayt_al_hikma_veins_certifier.py`
- (a) KNOWN_RESULT_RECHECKED:
  - Ibn al-Shatir, Copernicus and Ptolemy parameters (`:999-1012`, e.g. `r1_sh = Fraction(6 * 60 + 35, 60)`).
  - al-Kashi digits `kashi_1427_sex_digits = [1, 2, 49, 43, 11, 14, 44, 16, 26, 17]` (`:1128`, also `:1138`), compared with recomputed brackets.
  - Brahmagupta 39/60/52/25 (`:897`), chakravala D=61 (`:921`), Archimedes 96-gon (`:934-937`).
  - al-Farabi ratios measured against 100-cent buckets (`:1221-1249`). This compares interval ratios with the 12-TET grid; no procedure is run on a task, so it is not classed as HISTORICAL_PROCEDURE_COMPARED.
- (b) NAME_ONLY: al-Ghazali / Ibn Rushd 2×2 causal model with author probabilities (`:1049-1058`).
- (c) OTHER: lineage of 23 nodes and 28 edges.
- Deletion: no. Anonymized run: 505 substitutions, 209 leaves identical.
- Numbers: (b) for Shatir, Copernicus and Kashi values; editions are named only in the report (`BAYT_AL_HIKMA_VEINS_AND_BRANCHES_REPORT.md:43, :60`). Otherwise (c) or standard.
- Labels: N0 (`:1620`). Report `:43`: the transmission route "remains an open topic".

**6. B/heritage-corpus-atlas**, file `s89_heritage_atlas_oracle.py`
- (a) OTHER: a census of a dataset of historical texts. The default run opens no corpus file. File, byte and word counts are literal tables (`:167-219`) and 20 anchor hashes are literals (`:340-571`). An optional `--verify-corpus` hashes on-disk files (`:1190-1237`). The dataset is not in the repo.
- (b) KNOWN_RESULT_RECHECKED: witnesses (`:575-590`) and Lean identities, e.g. `kashi_cubic_difference_factorization (x y : Int) : x*x*x - y*y*y = (x - y)*(x*x + x*y + y*y)` (`ClassicalHeritageAtlas.lean:678`).
- (c) NAME_ONLY: K_10 mesh. 45 edges are author-classed into weights 4/2/1 (`:619-673`), and Laplacian quantities follow from those weights.
- Deletion: no. Anonymized run: 438 substitutions, 451 leaves identical.
- Numbers: (a) as pins only: `DATASET_REPO_ID = "hozifa1/islamic-scientific-heritage"` plus commit and inventory sha (`:42-46`). `A/evidence/track-s91-transhistorical-k26-convergence/REPORT.md:88` calls this dataset "non-public at review time". Mesh classes and witnesses are (c).
- Labels: `"max_novelty_class": "N1"` (`:970`).

**7. B/heritage-exact-operators**, duplicated at **A/evidence/track-s90-heritage-exact-operators-lean4** (the oracles differ in 28 lines, all label strings)
- Input: KNOWN_RESULT_RECHECKED plus NAME_ONLY. No dataset bytes are read. `HERITAGE_SOURCES` (`s90_heritage_operators_oracle.py:47-158`) is a list of path/size/sha literals copied into the certificate (`:707`), and the oracle opens no file.
- Engines:
  - Tusi t-grid (`:274`).
  - al-Kashi iteration `xl = (sin3_lo + 4 * xl * xl * xl) / 3` (`:369`).
  - Khayyam cubics (`:441-447`).
  - Thabit n ∈ {2,3,4,7} (`:614`).
  - al-Khazini specific gravities 19.05/10.30/8.66/7.74 as literals (`:643-645`). `REPORT.md:167` attributes them to the dataset catalog file, which the code does not open.
  - "Ibn al-Nafis" conductance divider (`:664-678`): NAME_ONLY.
- Deletion: no. Anonymized run: 268 substitutions, 385 leaves identical.
- Numbers: (c).
- Labels: N1 (`:702`).

**8. B/raw-arabic-scientific-mesh**, duplicated at **A/evidence/track-s92-raw-arabic-scientific-mesh** (identical anchor JSON; the oracles differ in 12 label lines)
- Input: PRIMARY_DATA through a frozen derived file. `s92_raw_arabic_capture.py:341-342 raw_bytes = path.read_bytes()` over 12 treatise files (`TREATISE_SPECS`, from `:111`) and 12 bilingual catalogs.
- The capture needs an external `--heritage-root`. The committed oracle reads only `s92_raw_arabic_anchor.json`, which holds counts (`s92_raw_arabic_mesh_oracle.py:861-871`).
- Deletion: no. Names are treatise labels; discipline tags drive the within/cross statistics. Not executed, because the anchor is hash-pinned.
- Numbers: (a) path and sha256 per treatise in the anchor. The A copy's `README.md:13` says the texts were "captured offline from a local non-public checkout". The 8 thematic roots are author-selected.
- Labels: N1 (oracle `:794`).
  - B `REPORT.md:113`: `j_b_r` "honest falsification".
  - B `REPORT.md:81`: the discipline-permutation test does not cross 0.05 after Holm.
  - B `REPORT.md:52`: one file "contains modern Arabic editorial commentary".
- The two copies disagree on one claim. A `REPORT.md:82` reads "Significance Claim Retracted" for the cross-treatise lift reversal. B `REPORT.md:80` still presents it as "`4/4` rejected at Holm".

**9. B/studies/exact-classical-harmonic-optical-contraction-witnesses**, file `classical_witnesses_oracle.py`
- Input: KNOWN_RESULT_RECHECKED: al-Farabi ratios (`:183-197`); al-Biruni `h_cubits = Fraction(652_055, 1_000)` and `reported = 12_803_337` (`:518-522`); Kashi; Thabit.
- Also NAME_ONLY: GRIN propagator and Hadamard codes under the Ibn al-Haytham pillar; "Ibn Sina 3×3" is the product of two 3-item lists (`:863-866`).
- Corpus hashes are "provenance pins only" (`:44-48`).
- Deletion: no. Anonymized run: 304 substitutions, 140 leaves identical.
- Numbers: (c). The Biruni values carry no citation in this file.
- Labels: `"N0_prior_art_N1_unified_pure_q_certification"` (`:940`). `"EXACT_SCOPE_OBSTRUCTION"` is a hard-coded disposition that the validator requires (`:855, :899-900`).

**10. B/socratic-operator-seminar**
- (a) OTHER: names enter as seat titles and card text for dialogue seats, e.g. `"Abu Rayhan al-Biruni (973-1048)"` (`socratic_operator_seminar.py:1262`, through `:1311`), and in `dossiers/variation_a_plus_scholars_chaired.json`. Transcripts hold seat-authored turns with executable code that a referee runs. Scoring calls any non-`SEAT-0` seat "historical" by seat id (`:1165-1168`).
- (b) NAME_ONLY: `KhipuTree` is a binary tree of Int leaves, and the theorem is root sum = leaf sum (`lean_pilot1_theorems/S150Pilot1Theorems/Topic2ValveKhipu.lean:237-263`). `verify_pilot1_theorems.py` contains no historical names.
- Deletion: yes for one number, no for the rest.
  - The self-test `score_q` is a matched-keyword fraction over keywords that include "khipu" and "maya" (`:235, :1081-1083`). Removing the historical keywords and "Maya" from the probe text changes 7/13 to 6/11, with rank unchanged (run in memory).
  - Referee verdicts, DAG counts and ablation metrics do not use names.
  - Whether names change what seats write: see the label-strip section.
- Numbers: (c). The code that produced the turns is not in the tree; routes are anonymized (`ablation_transcripts/provenance_map.json`).
- Labels: N1 (`B/README.md:14, :16`); the seminar certificates carry no novelty field. Turn texts carry their own N0/N1/N2 notes (22 "N2" tokens in `arm_c_plus.json`).

**11. A/studies/multimodal_historical_interposition**
- Input: NAME_ONLY for all 7 hypotheses. The data are the authors' 65-minute laptop sensor capture, reduced to `open_room_interposition_results.json`. Raw data and capture code are not in the tree.
- Names are JSON keys: `b1.get("qin_maya_crt_beat_witnesses")` (`verify_multimodal_interposition.py:723`), `"khipu_tree_checksum"` (`:784`), `"panini_c1p_live_replay"` (`:801`).
- Four hypotheses set the named operator against an alternative on the same data: A1 Cayley vs Euclidean distance; B2 53-step vs 12-step grid; B3 "Dougong" Coulomb vs viscous fit; C2 hysteresis vs bang-bang. No historical source is cited or read for those operators and the analysis code is absent, so these are not classed as HISTORICAL_PROCEDURE_COMPARED.
- Deletion: no. Verdicts derive from numeric fields (`:987-1081`). Not executed, because the file is hash-pinned.
- Numbers: (c), the authors' own measurement.
- Labels: no N label (grep for N0/N1/N2/novelty found nothing). `README.md:3`: "2 CONFIRMED, 4 PARTIAL, 1 FALSIFIED". FALSIFIED is H20-B2 (53-TET vs 12-TET, p = 0.759). PARTIAL are A1, A2, B3, C2. The plan was "committed post-acquisition, not a pre-data timestamped registration" (`README.md:9`).

**12. A/evidence/track-s91-transhistorical-k26-convergence**, file `s91_transhistorical_k26_oracle.py`
- (a) HISTORICAL_PROCEDURE_COMPARED: `_kashi_step: return (q + x * x * x) / p` (`:567-568`) against `_newton_cubic_step` (`:571-573`) and a degree-3 expansion (`:594`) on the same cubics. Recorded outcomes:
  - Kashi's 2 steps beat the degree-3 polynomial at p=45.
  - `newton_beats_kashi_by_1000x` at x*=9/10 (`:666`).
  - `kashi_strictly_diverges` at x*=6/5 (`:676`).
- (b) NAME_ONLY:
  - "Tusi operator" is (M+Mᵀ)/2 on 300 CircularEP matrices (`:472-473`).
  - "Banu Musa" relay on an author ripple (`:701-703`).
  - "Galen vs Nafis" 4-node graphs (`:711-722`).
  - K_26 with author-assigned edge classes (`:90-140`); its 10 classical nodes are sha pins, with no bytes read (`:60-87`).
- Deletion: no. Anonymized run on oracle plus anchor keys: 324 substitutions, 295 leaves identical.
- Numbers: (c), including the cubic parameters (`:578-579, :611-612, :623-624`).
- Labels: N1 (`:1083`). `README.md:5`: "properties of the symmetrisation construction, not data findings", and PI on T "worse on 39/39 complex cases". `README.md:8`: "not findings about the texts or certificates".

**13. A/evidence/track-s100-tokenpage-abios-scry-and-m1max-handoff** (one sub-pillar)
- Input: PRIMARY_DATA. It tokenizes the same 12 treatise files (`s100_live_tokenizer_capture.py:473-474`).
- Deletion: no. Numbers: (a), per-file sha; the dataset path is local (`:62`). Labels: N1 (`README.md:12`).

**14. Incidental mentions in A**
- `A/evidence/track-s102-drosophila-malecns-connectome/s102_malecns_connectome_oracle.py:61`: Lean name `al_tusi_pythagorean_frobenius_2x2`. NAME_ONLY.
- `A/evidence/track-s106-sphere-denom-pi-formal`: "Archimedes Hat-Box" in a `prior_art` list. Attribution only.
- `A/evidence/track-s107-hypersphere-transformer` and `A/evidence/track-s108-tokenizer-looping-bridge`: the preregistrations name "S92 Classical Arabic" as an evaluation domain. s107 `README.md:7` says it "was omitted". s108 `README.md:9` says the `arabic` domain "is bayt-al-hikma markdown/JSON + Lean sources, not Classical Arabic". OTHER (named, not read).
- `A/aletheia/portal_interpose.py:98, :165`: a keyword index containing names. This is a tool, not a study.

**15. C/symbiosis/historical-operators**, file `verify_historical_operators.py`
- (a) HISTORICAL_PROCEDURE_COMPARED: Madhava corrections `r2 = Fraction(n_even, 4 * n_even * n_even + 1)` and `r3 = Fraction(n_even * n_even + 1, 4 * (n_even ** 3) + 5 * n_even)` (`:1160-1161`), against the raw Leibniz bracket (`:1158-1159`) and the repo's own two-moment bound, on one rank-certification task (`:1247-1293`). The comparator is the uncorrected series. No source is cited.
- (b) NAME_ONLY:
  - "Petra Siq" is a 7-node path with conductance 2 and unit shunts (`:618-622`).
  - "Roman Gier" is n parallel two-edge paths (`:628-639`).
  - "Ibn al-Nafis" is a 3×3 covariance of 1/4 and 9/100 (`:667-671`).
  - al-Farabi 53-step Farkas test (`:1172-1197`).
  - 355/113 as a box endpoint (`:1199-1205`).
- (c) KNOWN_RESULT_RECHECKED: Pingala nasta recursion generating H_8 (`:814-831`); Sona nullity = gcd; "Biruni" rational meridian (`:910-921`).
- Deletion: no. Anonymized run: 337 substitutions, 72 leaves identical.
- Numbers: (c), "constructed and verified directly in memory" (`README.md`). The 8 provenance digests are literals (`:81-106`).
- Labels: three N1 `novelty_class` strings (`:779, :1063, :1299`). No FALSIFIED or PARTIAL labels. No ledger row or outside ruling names this directory (grep).

**16. C/studies/natural-pattern-cave-shadows** (historical part only)
- Input: KNOWN_RESULT_RECHECKED plus NAME_ONLY. `exact_operators.py:515-541` (al-Farabi ratios), `:543-557` ("Ibn al-Haytham" quartic and aberration), `:863-866` (Ibn Sina grid, al-Kindi 2^k). Same content as entry 9.
- The rest of the study uses model weights, bioacoustics and chemosensory sets.
- Deletion: no (not executed). Numbers: (c).
- Labels: no N label. `"EXACT_BOUNDARY_OBSTRUCTION"` (`:898`). `STUDY_REPORT.md` §6 marks the empirical figures "recorded", not replayed.

**17. C/cartography/UNIFIED_OPERATOR_ATLAS.md**
- An index document naming Girih (`:43, :105`), "Kirchhoff/Leonardo network operators" (`:57`), Book of Kells (`:105`), and a Mozart track in the manifest.
- Category, deletion test and number sources: undetermined. `UNIFIED_OPERATOR_ATLAS_MANIFEST.json` pins only certificate digests. Tracks S33/S36/S40 and `cartography/verify_unified_atlas.py` are in none of the three repos (searched with `find`).
- Labels: spines tagged N0, with N1/N2 for mappings (`:52, :101`).

**18. C/symbiosis/track-s46-von-neumann-closure-energy-obstructions** (incidental)
- `von_neumann_closure_oracle.py:256-257`: `pi_lo = Fraction(333, 106)`, `pi_hi = Fraction(355, 113)`. Named "Archimedes/Zu Chongzhi enclosure" only in the report (`VON_NEUMANN_CLOSURE_REPORT.md:11`). NAME_ONLY.

## Label-strip evidence

**Seminar arm `Arm_C_plus`** (`B/socratic-operator-seminar`)
- What was compared: `Arm_A_plus` (variation `scholars`, seats titled with persons) against `Arm_C_plus` (variation `operators`, seats OP-1 to OP-6). Both are chaired, with 7 seats. Each is one 21-turn session on the single topic `TOPIC-1-CONTINUUM` (`verify_ablation_scorecard.py:42-98`).
- What "label-stripped" means: each Arm C turn must contain none of 17 lowercase substrings (`socratic_operator_seminar.py:76-94, :613-617`; applied at `verify_ablation_scorecard.py:290-291`). I confirmed that `arm_c_plus.json` contains none.
- Numbers, from `certificates/ablation_scorecard_certificate.json`:

| Metric | Arm_A_plus | Arm_C_plus |
|---|---|---|
| PASS | 16/21 | 18/21 |
| Counterexamples | 5 | 3 |
| Cross-seat compositions | 9 | 9 |
| Interpositions | 15 | 12 |
| h2m | 2 | 2 |
| m2h | 3 | 0 |
| Round-3 PASS | 6/7 | 5/7 |
| Bidirectional gate | PASS | FAIL |

- The contrast block gives `pass_rate_delta_q: -2/21` and `label_strip_parity_confirmed: true`. That boolean is defined as: strip check passed, equal cross-seat counts, and C pass count ≥ A pass count (`verify_ablation_scorecard.py:439-445`).
- Verdict fields: `overall_structural_winner: Arm_A_plus`; C's failure is recorded as `M2H_ZERO_NO_R2_OR_R3_PEER_TARGETED_SEAT0`.
- Sample size: one session per arm, one topic, no significance test.
- Confounds the study discloses (`README.md:44`; `fallback_sensitivity_disclosure`):
  - Routing fallbacks were 22/63 across the three multi-seat ablation arms (9/21 in C) against 2/21 in the single-seat arm.
  - `raw_pass_rate_confounded_by_routing_and_single_topic: true`.
  - A+ was recorded before the provenance logger, so it has no routing covariates.
  - m2h was left to "stochastic target selection".
- Visible in the files but not listed as a confound:
  - The A+ and C+ dossiers share 0 identical operator strings (17 vs 18), and seats are regrouped by operator family. The arms therefore differ in card content as well as names.
  - `provenance_map.json` records 4 interpositions for B+ and C+ where the scorecard reports 12.

**Track s91**: `README.md:8` and `REPORT.md:33` say the K_26 flags "reproduce under random edge labellings". No script or output for that check is in the track (grep for random/shuffle/label in its `.py` files).

No other study contains a label-removal experiment.

## Summary table

| path | category (per part) | deletion_test | numbers_source | own_label |
|---|---|---|---|---|
| B/arabic-continuum | PRIMARY_DATA | no (not run) | (a); roots (c) | N0; 1 FALSIFIED, 1 INCONCLUSIVE, 1 RETRACTED |
| B/arabic-lexicon | PRIMARY_DATA | no (not run) | (a); roots (c) | N0; per-root partial |
| B/verification/outside-recount | PRIMARY_DATA | no | (a) | none |
| B/polymath-lineage | (a) KNOWN_RESULT_RECHECKED; (b) NAME_ONLY; (c) OTHER | no (run) | (b) Biruni; else (c) | N0; ARITHMETIC_FIT_HYPOTHESIS |
| B/veins-and-branches | (a) KNOWN_RESULT_RECHECKED; (b) NAME_ONLY; (c) OTHER | no (run) | (b) Shatir/Kashi; else (c) | N0 |
| B/heritage-corpus-atlas | (a) OTHER; (b) KNOWN_RESULT_RECHECKED; (c) NAME_ONLY | no (run) | pins (a), not read by default; else (c) | N1 |
| B/heritage-exact-operators = A/evidence/track-s90-heritage-exact-operators-lean4 | KNOWN_RESULT_RECHECKED; NAME_ONLY | no (run) | (c); pins not read | N1 |
| B/raw-arabic-scientific-mesh = A/evidence/track-s92-raw-arabic-scientific-mesh | PRIMARY_DATA (via frozen anchor) | no (not run) | (a), dataset non-public | N1; one claim retracted in A copy only |
| B/studies/exact-classical-harmonic-optical-contraction-witnesses | KNOWN_RESULT_RECHECKED; NAME_ONLY | no (run) | (c) | N0/N1 |
| B/socratic-operator-seminar | (a) OTHER; (b) NAME_ONLY | yes for one keyword score; no otherwise | (c) | N1 |
| A/studies/multimodal_historical_interposition | NAME_ONLY | no (not run) | (c), own sensors | no N; 2 CONFIRMED / 4 PARTIAL / 1 FALSIFIED |
| A/evidence/track-s91-transhistorical-k26-convergence | (a) HISTORICAL_PROCEDURE_COMPARED; (b) NAME_ONLY | no (run) | (c) | N1 |
| A/evidence/track-s100-tokenpage-abios-scry-and-m1max-handoff (sub-pillar) | PRIMARY_DATA | no | (a) | N1 |
| A incidental: s102, s106 | NAME_ONLY | no | n/a | n/a |
| A incidental: s107, s108 | OTHER (named, not read) | no | n/a | n/a |
| C/symbiosis/historical-operators | (a) HISTORICAL_PROCEDURE_COMPARED; (b) NAME_ONLY; (c) KNOWN_RESULT_RECHECKED | no (run) | (c) | N1 ×3 |
| C/studies/natural-pattern-cave-shadows (historical part) | KNOWN_RESULT_RECHECKED; NAME_ONLY | no (not run) | (c) | none |
| C/cartography/UNIFIED_OPERATOR_ATLAS.md | undetermined | undetermined | undetermined | N0/N1/N2 tags |
| C/symbiosis/track-s46-von-neumann-closure-energy-obstructions (incidental) | NAME_ONLY | no | standard constant | n/a |

## Counts

Parts are counted as listed in the table. The two duplicated packages are counted once, and a row listing two categories without part letters is counted under the first.

| Category | Count | Where |
|---|---|---|
| PRIMARY_DATA | 5 | arabic-continuum, arabic-lexicon, outside-recount, raw-arabic mesh, s100 sub-pillar |
| HISTORICAL_PROCEDURE_COMPARED | 2 | s91 al-Kashi vs Newton; cave Madhava vs raw Leibniz |
| KNOWN_RESULT_RECHECKED | 7 | polymath (a), veins (a), atlas (b), heritage-exact-operators, classical witnesses, cave historical-operators (c), cave-shadows |
| NAME_ONLY | 10 | polymath (b), veins (b), atlas (c), seminar (b), multimodal, s91 (b), cave historical-operators (b), plus incidental s102, s106, s46 |
| OTHER | 6 | two lineage graphs, corpus census, seminar personas, s107, s108 |
| Undetermined | 1 | unified operator atlas |
