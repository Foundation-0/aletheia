# Evidence file: advocate rulings on the classification of existing studies

**What this is.** The report of a background reader run on 2026-11-29, saved word for word apart from two mechanical edits: local scratch paths are replaced by `<scratchpad>/` and the checkout prefix is removed from repository paths. It is the output of an AI model of the same family as the first author, not a reviewed publication.

**Brief.** Advocate under Gate 10. Told to take the original authors' side against six findings drawn from the second reader's classification, rebuild the evidence, and rule on each: stands, stands narrowed, or falls. The six findings as put to the advocate are quoted in `../AUDIT_OF_EXISTING_STUDIES.md`.

---

# Advocate report: historical-sources findings F1–F6

**Rulings:** F1 `stands_narrowed`, F2 `stands_narrowed`, F3 `stands_narrowed`, F4 `stands`, F5 `stands`, F6 `stands`. Nothing falls. Every file:line citation of the second reader that I opened was accurate; the narrowing is in three summary sentences that claim more than the report's own body.

Roots: B = `bayt-al-hikma`, A = `aletheia`, C = `cave-expedition`.

### F1 — `stands_narrowed`
- **Rebuild:** my own test on `B/polymath-lineage/bayt_al_hikma_polymath_certifier.py`. A file copy with 98 names, titles and places replaced (400 substitutions) was run in all three R4 modes, comparing every leaf including strings. The unmodified run equals the committed certificate. After mapping tokens back, 0 of 244 leaves differ except `certificate_sha256`. F1 is reproduced for this certifier.
- **Overstated:** "no certificate field". In the raw output 218 of 244 leaf paths are renamed (names are keys), and four label strings and the hash change. The reader executed 7 certifiers; five entries are "not executed".
- **Second functional use of names:** `VARIATION_C_FORBIDDEN_LABELS` (`B/socratic-operator-seminar/socratic_operator_seminar.py:76-94`). Its result is unchanged, but the check means nothing without the names.
- **Authors' side (defence a):** the test removes labels, not historical content. Keeping the names and changing a historical number flips verdicts: reported radius 12,803,337 → 12,803,437 flips `matches_reported_integer_within_1_cubit`; al-Khwarizmi's 39 → 40 flips `type4_flagship_root_3_verified`.
- **Surviving claim:** in the seven certifiers run, consistently renaming historical names changes no integer, boolean or rational value. It does change key names, label strings and hashes, and the outputs do depend on numbers taken from the historical record.

### F2 — `stands_narrowed`
- **Sampled all ten.** Confirmed as described: polymath (b) (`:658-663`, `:819-823`, `:881-887`), veins (b) (`:1049-1051`, author probabilities), s91 (b), cave (b) (`:618-622`, `:667-671`), seminar `KhipuTree` (a binary tree of Int), multimodal (no edition or manuscript cited in plan or report), s102.
- **The count "10" is not robust:**
  - s106 is a prior-art credit: "Archimedes' Hat-Box projection … established prior art (`N0`)" (`A/evidence/track-s106-sphere-denom-pi-formal/README.md:13`). That is a standard eponym, which the reader's own scope rule excludes, and its entry says "Attribution only".
  - The counting rule drops three parts with NAME_ONLY components (s90 "Ibn al-Nafis" divider, classical witnesses, cave-shadows).
  - The atlas K_10 edge list is hand-coded historiography (`s89_heritage_atlas_oracle.py:655`) mixed with analogy (`:636`), the same kind of object as the lineage graphs classed OTHER.
- **Disclosed by the authors:** s91 `README.md:5` "properties of the symmetrisation construction, not data findings"; `:8` "not findings about the texts or certificates".
- **Defence (b):** the files neither support nor refute it. Nothing records how operators were chosen beyond the names and the design statement at s91 `REPORT.md:16`.
- **Surviving claim:** seven substantive parts plus s102 are NAME_ONLY as defined; at least three further parts contain NAME_ONLY components.

### F3 — `stands_narrowed`
- **Both parts rebuilt independently.**
  - s91: my Fraction recomputation matches the certificate (near-cliff 4.117e-2 against 1.951e-5; post-cliff al-Kashi diverges 0.05 → 0.182). The roots are author-chosen.
  - Madhava: `[40/51, 11/14]` encloses π/4, and at n=20 the corrected enclosure is about 1.3 million times narrower than the raw bracket. The verifier passes `--check` in all three modes. The task and inputs are the authors'.
- **Defence (c), partly:** the procedures differ, and the authors report where al-Kashi loses (`REPORT.md:76-77`). In the p=45 witness Newton is also more accurate (about 3e-53 against 6.6e-15 after three steps, my run). "Al-Kashi wins" there rests on operation counts entered as literals (`:646-649`).
- **What F3 leaves out (defence a):**
  - Polymath al-Biruni (`:827-860`, `:902-915`) compares a hypothesised 3-place sexagesimal cosine with exact arithmetic, on a height, dip angle and reported result cited to Ali 1967 and Kennedy 1973. I reproduce 12,803,337.04 at three places against 13,331,728 exact. The authors label it `ARITHMETIC_FIT_HYPOTHESIS_SINGLE_NUMBER`, and report `:84` says "not archival proof".
  - Veins al-Kashi (`:1120-1132`) runs his iteration on his own equation and checks it against his reported digits. I confirm independently that the first nine sexagesimal places of sin 1° match.
  - s91 witness B (`:598-600`) is al-Kashi's own equation, with sin 3° entered as a modern decimal and no Newton comparison.
- **Caveat:** "The cited editions behind the historical inputs were not checked against the books" (`B/verification/outside-recount/README.md:76`).
- **Surviving claim:** only two parts compare a historical algorithm head to head with a present-day one, both on author-constructed inputs. Two further parts run a historical computation on numbers from the historical record, through cited modern editions, and check it against that record.

### F4 — `stands`
- **Labels confirmed:** N0 (`ARABIC_CONTINUUM_AUDIT_REPORT.md:11`, `ARABIC_LEXICON_TOPOLOGY_REPORT.md:11`); N1 with `n2_claims_count: 0` (`s92_raw_arabic_mesh_oracle.py:794-795`); N1 (s100 `README.md:12`); no label in outside-recount.
- **Authors' side:** the bytes are hash-pinned and the results are about the language of the texts, which is what those studies claim. They retracted or falsified their own hypotheses.
- **Qualifier:** the five parts cover two corpora (nine files three times, once by the outside reviewer; twelve treatise files twice). No corpus is in the checkout, so default runs replay stored counts.

### F5 — `stands`
- **Confirmed:** B `README.md:16` "honest ceiling `N1` (`0` `N2` claims)". `C/verification/outside/OUTSIDE_AUDIT.md:55-56` gives 017 "`N2`, medium confidence" and 009 "strong `N1`, candidate `N2`". `AUDIT_LOG.md` rows 18 and 26 cite no pre-1800 source. A grep for historical names in `AUDIT_LOG.md`, `OUTSIDE_AUDIT.md` and the C README returns nothing.
- **One unresolved tag:** `C/cartography/UNIFIED_OPERATOR_ATLAS.md:101` puts "`N1`/`N2`" on a block naming Girih and the Book of Kells (`:105`), and the tracks are absent. The reader's table says "undetermined"; F5's sentence should say so too.
- **Authors' side:** the cave historical-operators report (`:42`) shows Pingala's recursion reproduces the H_8 matrix used in 017 and 019, labelled N1. The dependence runs from that study to the audits, not the reverse.

### F6 — `stands`
- **Numbers confirmed** in `certificates/ablation_scorecard_certificate.json`; parity is defined at `verify_ablation_scorecard.py:439-445`.
- **Credit to the authors:** they built the label-stripped control themselves and disclosed the confounds (`README.md:44`, "not overclaimed"). Their "refuting persona theater" (`README.md:42`) over-reads one session as much as the opposite claim would.
- **A+ is the only arm passing every structural gate**, but the certificate attributes C+'s failure to seat targeting (`verify_ablation_scorecard.py:497`, `:503`), not to labels.
- **Limit on what it tests:** the C+ cards keep the historically derived operators under neutral titles ("Rational tail accelerators O(1/n^7)", "exhaustive q<=16603", "Hierarchical tree-sum checksums"), and no arm lacks them. The experiment bears on names and personas only. My wider scan of `arm_c_plus.json` for about 35 further historical terms found none.

### Errors in the second reader's report
1. s106 is counted NAME_ONLY against its own eponym exclusion and its own "Attribution only" note.
2. The s91 parameter citation (`:578-579, :611-612, :623-624`) omits witness B (`:598-600`), the one witness that is al-Kashi's own problem.
3. The atlas mesh is classed NAME_ONLY while like-for-like lineage graphs are OTHER.
4. The F1 summary says "certificate field"; the body compared only integer, boolean and rational leaves.

Not an error: "0 identical operator strings (17 vs 18)" holds for the non-chair seats; the chair card is identical in both arms.

### Not checked
- Anonymized runs of the other six certifiers, and the `--live` corpus modes (corpora absent).
- s92 and s100 captures (dataset not public), and all Lean builds.
- The seminar keyword score 7/13 → 6/11, the `provenance_map.json` interposition discrepancy, and the 22 "N2" tokens in turn text.
- s91's "random edge labellings" claim.
- The fold proof documents (not in C) and `rulings.json` itself (I used the index and `OUTSIDE_AUDIT.md`).
- The classical-witnesses and cave-shadows files.
- Any historical number against a printed edition. That Madhava's terms, al-Kashi's digits and al-Khazini's gravities match the usual attributions is from memory only.
- `README.md` and `REGISTRY.md` appeared in `A/studies/historical_sources/` during my run; I did not read them.

Scratch scripts, nothing written under `<checkout>`:
- `<scratchpad>/advocate/deltest_advocate.py`
- `<scratchpad>/advocate/rebuild.py`
