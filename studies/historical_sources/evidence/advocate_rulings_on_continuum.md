> Editor's note. Reader: an AI model asked to argue the authors' side and then rule on each finding. The text below is word for word, except that local folder paths have been shortened to `<scratch>/` and `<local checkout ...>`.

# Advocate's report: `continuum`

Abbreviations: V, T, PR = `verify_periodic_table_invariants.py`, `test_periodic_table_invariants.py`, `README.md` in `periodic-table-invariants/`; RR = root `README.md`; W = `.github/workflows/verify-periodic-table.yml`; SI = `site/index.html`; SR = `expedition-synthesis/SYNTHESIS_REPORT.md`. **BK** marks my background knowledge, which the files do not show.

## Ran and read

**Ran** (scratch copies; repository untouched, `git status` clean):
- Baseline `--check` PASS, test suite rc 0, script hashes equal to W:44-45.
- A rename test of my own: 51 name stems, 820 replacements across V and T.
- 20 of the reader's perturbations (12 historical, 7 author-chosen, U03), instrumented to show which of the 82 checks fail and which evidence flags move.
- An all-leaves probe: each of 145 pillar-output leaves mutated singly, table rebuilt.
- A re-pin probe, side arithmetic, and an AST count of check forms.

**Read only:** SI, SR, both studies, the expedition files, the workflows, and the reader's report and raw results (its 33-run tallies recount correctly).

Scripts: `<scratch>/continuum_advocate/scripts/rename_test.py`, `<scratch>/continuum_advocate/scripts/perturb.py`, `<scratch>/continuum_advocate/scripts/degrade_all.py`, `<scratch>/continuum_advocate/scripts/side_checks.py`. Log: `<scratch>/continuum_advocate/perturb/log_all.txt`.

## F1: STANDS

Ran: 316 values (187 integers, 77 booleans, 52 fraction strings) compared after mapping tokens back; 0 differ. The 140 text leaves also match. The renamed verifier passes `--write` then `--check`, and the renamed test suite exits 0.

What the test does not show:
1. **Which parts are name-only.** The Rhind row (V:1478) and the tooth counts (V:2119-2121) survive renaming exactly as the Dougong parameters (V:1993) do. Identifiers and comments are never inputs, so a fully cited program would also score 0.
2. **That the output is name-free.** Before mapping back, 122 of 459 leaf paths and 27 text values differ, every hash differs, `--check` against the committed JSON exits 2, and the CI pins (W:44-45) would not match.
3. **Whether any attribution is correct.**

## F2: counts STAND; "same mechanism" STANDS NARROWED

Ran: H02, H05, H06, H07 and H09 to H16 all exit 2. A03, A04, A05, A06, A08 exit 2. A07 and A10 pass byte-identically.

**Does load-bearing mean the history contributes?** Not by itself. I changed the Dougong ratio to 5/3 and updated its stored results at four sites (V:2040, V:2041, V:2442, V:3083). All 82 checks pass, and `--write` then `--check` prints PASS. An unhistorical number is verified just as well.

**Is it no different in kind?** Here the reader overstates.
- By AST count, 69 of 82 checks have the form `computed == inline literal`. Thirteen do not (V:1533, 1534, 1538, 1540, 1546, 1783, 1794, 1867, 2157, and V:1871, 2036, 2039, 2161).
- In 7 of my 12 historical reruns, a failing check has no stored result on either side:
  - H02: V:1469, `3^53 > 2^84`.
  - H05: V:1483, the row sums to 2/17.
  - H06, H07, H09: V:2161, the gear-derived rate equals the period-derived rate (my side run gives 56165/4237 both ways).
  - H12, H13: V:1520-1529, enclosure against the Machin bracket. In H12 the speed-up falls from 27,872,151,775 to 10,006.
- These cannot be re-pinned; a second input would have to change. H10 fails inside the solver (V:927), also without a pin.
- The author-chosen failures are stored-result pins (V:2040-2044, V:1865-1866). In A06, 625 of 625 grids still agree and only the pin 576 fails. A08 is the exception: a sum inside an invented tree (V:1760-1766).

So history contributes only where two literals the authors did not choose must agree. The verdict path cannot tell that from a pin, and no file shows that either side comes from a record (F4).

**Required wording:** "In both groups a failure is a disagreement between literals in the source. In 7 of 12 historical runs re-run, the disagreement is between two inputs, not between an input and its stored result. The test cannot distinguish these."

## F3: eight parts STAND, one NARROWED; 19 checks, not 22

Strongest case first, then why it holds or fails.

- **Egyptian 5/21 (V:1489-1499): STANDS.** The comparator is a pre-1800 procedure (BK) that is actually run (V:1490; labelled "Fibonacci-Sylvester" at V:529). My side run shows `(6, 14)` is the only two-term decomposition of 5/21, so it is forced, not chosen. Forced is not recorded, though, and PR:15 itself says "non-`2/n`".
- **Qin Jiushao CRT (V:915-934): NARROWED.** Non-coprime moduli with refusal of inconsistent systems is Qin's problem class (BK). But V:901 calls the inverse "Extended Euclidean", the merge (V:922-933) is the textbook form, and nothing is compared, so the name is name-only. The three checks are not number-free: they run on the Maya moduli (V:2083, V:2098, V:2114), which the reader judges historical, and my H10 rerun fails inside this solver.
- **al-Kāshī wall (V:606-610): STANDS.** Chord doubling is his method (BK), but none is run. Bit loss is `2k+1` for every k from 1 to 40 (side run), k = 25 and 26 straddle 53 bits, and the entry is titled "Float64 Zoom Cliff" (V:2525).
- **Istīʿāb maps (V:620-632): STANDS.** Stereographic projection is that treatise's subject (BK), and V:1579-1581 compares it with the Cayley map. The formulas are standard and the points author-chosen (V:1564-1570).
- **Khipu (V:1760-1775): STANDS.** Summation hierarchies are documented on khipus (BK). The tree is invented.
- **Casarabe (V:1108-1124): STANDS.** Hub and rings echo published site plans (BK). "Canonical" (V:1108) names no site or count.
- **Ibn al-Nafīs (V:1802-1816): STANDS.** I found no case. The name appears at V:41 and V:2617 only.
- **Dougong (V:1992-1997): STANDS.** 3/2 equals the *Yingzao Fashi* timber-section ratio (BK). Here it multiplies a yield displacement (V:1994), V:1992 does not name dougong, and the re-pin probe passes with 5/3.
- **Machu Picchu (V:1999-2004): STANDS.** "Housner (1963)" is the module's one dated reference. It dates the formula, not the block; `1/3` is unsourced.

**"Three more could be NAME ONLY":** fair for al-Ṭūsī (one angle, V:1952). Overstated for Sona and Bamana, where the tradition's own construction (BK) is executed exhaustively (V:1021-1072 on 576 grids; V:1698-1711 on 65,536 tableaux).

## F4: STANDS; conceded in substance, not in full

Ran: searches of the whole repository for edition, museum and publication tokens and for years. In V, T, PR and both JSON files the only author-year reference is "Housner (1963)" (V:1999, PR:26). Other citations are to post-1900 literature (for example `expedition-double-slit-continuum/DOUBLE_SLIT_PRIOR_ART.md:42-52`). The three literals sit uncited at V:158-173, V:1478 and V:2119-2121. All three match the values I know (BK), so uncited does not mean wrong.

The repository's own words:
- RR:16: "the verifier checks only the exact arithmetic. It does not check the historical attributions attached to each entry".
- PR:5: "zero unbound external provenance hashes"; PR:39: "zero unbound external digests".
- Every entry is scoped `IN_MODULE_EXACT` (V:2243), and T:977 rejects `CITED_ONLY`.

So it concedes non-verification. It does not say the attributions are unsourced, PR carries no such disclaimer, and comments still say "Authentic" (V:156, V:801, V:818) and "Canonical" (V:175, V:1108).

## F5: STANDS NARROWED

Ran: H07, H09, H11 and H15 each exit 2 with 0 of 16 evidence dicts changed (failing checks V:2160-2161, V:2161, V:2156, V:1602). H16, U03 and A05 each lose one flag with the grade unchanged.

**The authors' reading:** "pillar" means a live pillar output that an entry's evidence reads. T:560-638 tests exactly that: 11 hand-set outputs, giving 9 grade flips and 2 fail-closed refusals. My probe in that style, over all 145 output leaves:

| Outcome of mutating one leaf | Leaves |
|---|---:|
| Evidence and grade changed | 25 |
| Evidence changed, build refused (V:2222) | 64 |
| Flag changed, grade unchanged | 3 |
| Nothing changed | 53 |

Of the 92 mutations that moved a flag, 89 also moved the grade or stopped the build. On the literal reading the figure is 89 of 145. The reader's four no-change runs touch outputs no evidence tuple reads (V:2303-2308, V:2309-2320, V:2327-2341), so only the three flag-only runs contradict the authors' reading. Every run still exits 2 through the counter checks (V:3024, V:3031, V:3058, V:3092). The fault is in the sentence, not the verifier.

**Required wording:** four runs contradict PR:39 read literally; three contradict it as the authors' own test reads it.

## F6: STANDS

Ran: searches. In the periodic-table directory `N1` and `N2` are marker ids (V:157-190, T:411) and `N0` is a polynomial name (V:699). The curvature-triad directory has no hit. Labels elsewhere: `studies/galactic-shadow-duality/REPORT.md:6` (N1), SR:4 (N0), `expedition-double-slit-continuum/DOUBLE_SLIT_CONTINUUM_REPORT.md:7` (N0), SI:180 (N0, one row). For the authors: no file requires a label on every part, and "Law 4" is named (`studies/galactic-shadow-duality/REPORT.md:6`) but never defined here.

## F7: STANDS NARROWED

Read only. Six of the seven instruments at SI:157-163 carry the audit ids listed in SR:4.
- **SI:151 against SR:4: different things.** SR records an audit history (SR:67 "Closed BOTH `AUDIT-007` adversarial vulnerabilities"; SR:152-153 "re-audit"; SR:134 commands "for `@verifier`"). SR:4 describes what the pass mark consists of. There is no contradiction, but the tree holds ids, not audit records, so "independently" cannot be checked.
- **SI:171 against SR:4: a real conflict.** The same six instruments are graded "Verified, exact" at SI:179. "Verifier" in this repository means a script (RR:8), and `expedition-synthesis/` has none beyond a guard test that imports the instruments (`expedition-synthesis/test_synthesis_guards.py:14-17`). The two reconcile only if "independent verifier" means another party re-running the same script.

## Errors in the reader's report

1. Section 2 says each check is `computed == literal`. That is true of 69 of 82. **Narrows F2.**
2. Section 2.1 row 7 says the Qin part uses no historical number; its checks use the row-8 moduli. **Narrows F3** (22 to 19).
3. H03 is counted as historical but perturbs the continued-fraction form that row 3 lists as author-derived; strictly 16 of 16. No change.
4. V:1539 (greedy output for 2/17, no Rhind number) is tallied PRIMARY DATA, while the same-form V:1541 is tallied NAME ONLY. No change.
5. Section 8.1 presents seven runs as contradicting PR:39; four test only the literal reading. **Narrows F5.**
6. Section 8.8 treats SI:151 and SR:4 as one subject. **Narrows F7.**
7. Sona and Bamana are offered as possible NAME ONLY although the named construction is executed. No change to the nine.

## Rulings

| Finding | Ruling | Reason |
|---|---|---|
| F1 | STANDS | 0 of 316 differ in my 51-stem rename; the test cannot separate name-only from data-bearing parts |
| F2 | Counts STAND; mechanism NARROWED | 7 of 12 historical reruns break an input-to-input relation, not a stored pin |
| F3 | 8 STAND, Qin NARROWED | Qin checks run on Maya moduli: 19 number-free checks, not 22 |
| F4 | STANDS | No citation for any historical literal; RR:16 concedes non-verification only |
| F5 | STANDS NARROWED | Four runs contradict the literal reading, three the authors' reading; every run exits 2 |
| F6 | STANDS | No label in either directory; no rule requires one |
| F7 | STANDS NARROWED | SI:171 conflicts with SR:4; SI:151 is unsupported, not contradicted |
