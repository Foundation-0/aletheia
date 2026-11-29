# How the existing studies use history

Written 2026-11-29. Two readers and an advocate, all AI models of one family; no person has reviewed this. Paths: `B` = `bayt-al-hikma`, `A` = `aletheia`, `C` = `cave-expedition`.

## What was done

1. **A second reader** classified how historical material enters every study in the three repositories that invokes a pre-1800 person, text or artifact. It worked from code and data files, was given neutral category definitions, and was not told what the first reader expected. Its report, with file and line for every entry, is `evidence/second_reader_classification_of_existing_studies.md`.
2. **Six findings** were drawn from that report. Because they narrow claims the repositories make, Gate 10 requires a second pass that takes the authors' side. **An advocate** rebuilt the evidence, reran one certifier under its own renaming test, recomputed both head-to-head comparisons, and ruled on each finding. Its report is `evidence/advocate_rulings_on_classification.md`.
3. The coordinating session opened two of the discrepancies the second reader reported and confirmed both (listed at the end).

Result: **nothing fell. Three findings stand as written and three stand narrowed.** Every file-and-line citation of the second reader that the advocate opened was accurate. The narrowing is in the summary sentences, which claimed a little more than the evidence under them.

## The categories

| Category | Meaning |
|---|---|
| Primary data | The computation reads bytes of a historical text, or a dataset transcribed from one |
| Procedure compared | A procedure from a historical source is run and compared with a named present-day alternative on the same task |
| Known result rechecked | A known classical result is recomputed or formalized |
| Name only | A historical name on an operation that is otherwise standard; no historical bytes read, no historical procedure compared |
| Other | Lineage tables, a corpus census, dialogue personas, mentions |

## Findings and rulings

### F1. Renaming every historical name changes no computed value — *stands, narrowed*

*As first stated:* deleting every historical proper name from the code changes no computed number, verdict or certificate field, apart from one keyword score.

*Evidence:* the second reader replaced about 80 name tokens in seven certifiers and compared outputs: 72 to 451 numeric values per certifier, all identical. The advocate repeated this on `B/polymath-lineage` with 98 names (400 substitutions) in all three interpreter modes: 0 of 244 values differ once names are mapped back.

*Narrowed to:* in the seven certifiers that were run, consistently renaming historical names changes no integer, true/false or fraction value. It does change key names, label strings and hashes. Five further entries were classified by reading, not by running.

*The authors' side, which the first statement missed:* the renaming test removes labels, not historical content. Keep the names and change a number that comes from the historical record, and verdicts flip. Changing al-Bīrūnī's reported Earth radius from 12,803,337 to 12,803,437 cubits flips one check; changing al-Khwārizmī's 39 to 40 flips another. So in several certifiers the historical *numbers* carry weight even though the *names* do not.

### F2. Ten parts are name only — *stands, narrowed*

*Narrowed to:* seven substantive parts are name only as defined, plus one incidental use of a name in a theorem title. At least three further parts contain name-only components that the second reader's counting rule filed under another heading. One of the original ten (a credit to Archimedes for a known projection) is an ordinary attribution and should not have been counted.

The seven: a quadratic through three points called an "Ibn Rushd witness", an L1 distance called "al-Kindī", and a decaying error called an "al-Jazarī valve" (`B/polymath-lineage`); a two-by-two causal table named for al-Ghazālī and Ibn Rushd (`B/veins-and-branches`); a mesh of author-assigned edge weights (`B/heritage-corpus-atlas`); a binary tree of integers called a khipu (`B/socratic-operator-seminar`); all seven hypotheses of `A/studies/multimodal_historical_interposition`, whose data is the authors' own sensor capture; matrix symmetrisation called a "Ṭūsī operator" (`A/evidence/track-s91…`); and small graphs called "Petra Siq" and "Roman Gier" (`C/symbiosis/historical-operators`).

*Credit to the authors:* one of these studies says so itself: "properties of the symmetrisation construction, not data findings" and "not findings about the texts or certificates".

*Not determinable from the files:* whether the historical sources guided which operators were chosen. Nothing records how they were picked.

### F3. Only two parts run a historical procedure against a present-day one — *stands, narrowed*

The two: al-Kāshī's iteration against Newton's method (`A/evidence/track-s91…`) and Mādhava's correction terms against the uncorrected series (`C/symbiosis/historical-operators`). In both, the numbers fed in were chosen by the present-day authors. The advocate recomputed both and matched the certificates.

*Narrowed to:* that sentence is right about head-to-head comparisons but leaves out two parts that do something closer to history: they run a historical computation on numbers taken from the historical record, through cited modern editions, and check the result against what the record reports. Those are al-Bīrūnī's Earth-radius calculation (`B/polymath-lineage`), where a three-place sexagesimal cosine reproduces the reported 12,803,337 and exact arithmetic does not, labelled by the authors as a single-number hypothesis and "not archival proof"; and al-Kāshī's iteration for the sine of one degree (`B/veins-and-branches`), whose first nine sexagesimal places match his reported digits.

*Caveat the repository itself records:* the cited editions were not checked against the books.

### F4. Five parts read historical text as data; all are about the texts themselves; none is rated above N1 — *stands*

They cover two corpora: nine files of Qur'anic and early Arabic prose and poetry, and twelve scientific treatises. The results are word statistics. The authors retracted or falsified several of their own hypotheses and labelled the rest `N0` or `N1`. The corpora are not in the checkouts, so a default run replays stored counts.

### F5. No result that depends on a historical source is rated above N1; the results left at or near N2 use none — *stands*

`B/README.md` states "honest ceiling `N1` (`0` `N2` claims)". The outside check kept one result at `N2` with medium confidence and one as a strong candidate; both are lattice folds, and neither their ledger rows nor the outside audit names a pre-1800 source.

*One loose end:* `C/cartography/UNIFIED_OPERATOR_ATLAS.md` puts an "`N1`/`N2`" tag on a block naming girih tiling and the Book of Kells, and the tracks it refers to are in none of the three repositories. That tag could not be assessed.

### F6. The label-removal experiment shows nothing either way — *stands*

The seminar ran one arm with seats named for scholars and one with the names stripped. The stripped arm passed 18 of 21 turns against 16 of 21, with equal cross-seat compositions. That is one session per arm on one topic, with routing differences the authors disclose.

*Credit to the authors:* they built this control themselves and wrote that the result is "not overclaimed". Their phrase "refuting persona theater" reads one session as far as the opposite claim would.

*What the experiment cannot test:* the stripped arm kept the historically derived operators under neutral titles. No arm lacked them. It bears on names and personas only.

## What follows

Put together, the picture is more specific than "the history is in the names":

- **Names** can be removed without changing any value.
- **Numbers from the historical record** matter in a few places, where a classical calculation is rerun and checked against what its author reported. These are checks *of* the record. They are careful, and they are `N0` by the authors' own labels: they confirm what is known.
- **Texts as data** are used for word statistics about the texts.
- **Nowhere yet** does a historical source supply an observation, a tested practice or a procedure that produces a result present-day methods did not already have.

The advocate's point about F1 improves the test itself, and is taken into rule H1 of the proposal: rename the names and nothing should change; then perturb a number taken from the source and something should. A study that passes the first and fails the second is name only. One that passes both is checking the record. Neither is yet a contribution from the record.

## Errors found in the second reader's report

Listed by the advocate; none changes a ruling.

1. One incidental entry was counted as name only against the reader's own rule excluding ordinary attributions.
2. One citation of parameter lines omitted the single case that is al-Kāshī's own equation.
3. A mesh of author-assigned edges was classed name only while two similar lineage graphs were classed other.
4. The summary of F1 said "certificate field" where only numeric values had been compared.

## Discrepancies inside the repositories, confirmed by opening the files

- `B/raw-arabic-scientific-mesh/REPORT.md` line 80 presents a four-layer "lift reversal" as significant; the copy at `A/evidence/track-s92-raw-arabic-scientific-mesh/REPORT.md` line 82 retracts the significance claim.
- `B/socratic-operator-seminar/ablation_transcripts/provenance_map.json` records 4 interpositions for two arms where the scorecard reports 12.

## Not checked by anyone

Renaming runs of the other certifiers; the live corpus modes (corpora absent); all Lean builds; any historical number against a printed edition.

---

# Addendum: the `continuum` repository

Added 2026-11-29, after the owner named `Foundation-0/continuum` as part of the picture. Same method as above: a second reader given neutral categories and not told what to expect, then an advocate arguing the authors' side. Both are AI models of the same family as the coordinating session; no person has reviewed this. The checkout was read-only (commit `c88b7d5`) and nothing in it was changed. Reports, word for word: `evidence/second_reader_classification_of_continuum.md` and `evidence/advocate_rulings_on_continuum.md`. File and line for every statement is in those reports.

## What `continuum` is

A thesis ("what is real is the invariant that survives every change of net"), a page that argues it, and a set of exact-arithmetic verifiers. The part that names historical sources is `periodic-table-invariants/`: sixteen entries backed by 82 exact checks, filed "by shared operator morphology rather than disciplinary labels".

The repository is candid about its own standing. Its front page grades the framework and the ten-form atlas as *proposed*, its first detectors as *falsified as stated*, and its instruments as `N0`. Its README says the verifier "does not check the historical attributions attached to each entry". The findings below add detail to that sentence. They do not contradict it.

## Findings and rulings

**C1. Renaming every historical name changes no computed value: *stands*.** The reader replaced 51 groups of names (840 replacements) and compared 316 integer, true/false and fraction values: none differ. The advocate repeated it with its own rules: none differ. What the test cannot show, as the advocate notes, is which parts carry data: a recorded row of numbers survives renaming as well as an invented one.

**C2. Changing a historical number breaks a check, and so does changing an invented one: *counts stand, wording narrowed*.** 17 of 17 changes to numbers the reader judged historical made the verifier fail, and so did 11 of 13 changes to numbers the authors chose. The reader concluded the mechanism is the same in both groups: a computed value is compared with a stored one. The advocate showed this is too broad. 69 of the 82 checks do have that form. But in 7 of the 12 historical changes it re-ran, the check that failed compares two inputs with each other: the Rhind row must sum to 2/17; the rate derived from gear-tooth counts must equal the rate derived from period counts; the Mādhava correction terms must bracket π. Those cannot be made to pass by updating a stored answer.

The advocate also ran the converse. It changed the ratio named for the *Yingzao Fashi* brackets from 3/2 to 5/3, updated the four stored results, and all 82 checks passed. A check against one's own stored answer accepts any number.

*Narrowed to:* a historical number constrains the result only where two numbers the authors did not choose have to agree. That is so for a minority of the checks. The verifier's verdict cannot tell such a check from one that compares a number with its own stored result.

**C3. Eight parts, carrying 19 of the 82 checks, are name only: *eight stand, one narrowed*.** They are: the decomposition of 5/21 labelled Egyptian; the bit-loss "wall" named for al-Kāshī; the stereographic maps named for al-Bīrūnī's *Istīʿāb*; a seven-node tree called a khipu; a hub-and-rings graph called Casarabe; a Schur complement named for Ibn al-Nafīs; a hysteresis formula named for *dougong* brackets; a 1963 rocking-block formula named for Machu Picchu. In each, the advocate looked for a number or procedure from the record and found none in the code. The ninth, a remainder-theorem solver named for Qin Jiushao, is a textbook routine under his name, but its three checks run on the Maya calendar counts 260, 365 and 584, so they are not free of historical numbers.

*Credit to the authors:* the Chokwe sand-drawing and Bamana divination parts, which the reader thought might also be name only, run the tradition's own construction exhaustively (576 grids; 65,536 tableaux). The advocate judged them correctly classed as a known result rechecked.

**C4. No historical number in the repository cites an edition, a museum number or a publication: *stands*.** The fourteen Śivasūtra rows, the Rhind row and the Antikythera tooth counts are typed into the source with no reference. The advocate notes that all three match the values it knows, so uncited does not mean wrong, and that the repository concedes it does not verify attributions. It does not say that they are unsourced, and comments in the code still call some of them "authentic" and "canonical".

**C5. A sentence in the periodic-table README is not true as written: *stands, narrowed*.** It says "degrading any pillar flips its evidence dict and grade". In four of the reader's runs a check failed with no flag or grade change. The advocate tested every one of 145 outputs singly: 89 changed the grade or stopped the build, 3 changed a flag only, and 53 changed nothing the table reads. Under the reading the authors' own test uses, three runs contradict the sentence; under the literal reading, four more do. In every case the verifier as a whole still reports failure. The fault is in the sentence.

**C6. The periodic table and the curvature-triad study carry no novelty label: *stands*.** Other parts are labelled `N0`, and one study `N1`. No rule in that repository requires a label on every part.

**C7. The front page calls its instruments checked "with an independent verifier"; the synthesis report calls the same checks "self-checks, not an independent recomputation": *stands for that sentence*.** A second sentence on the page, "each independently audited", refers to an audit history whose records are not in the repository, so it can be neither confirmed nor contradicted from the files.

## What follows

The picture is the same as for the other three repositories, with one refinement that came from the authors' side of the argument:

- Names can be deleted without changing any value.
- Most checks compare a computation with its own stored answer. Those verify arithmetic and nothing about the past.
- A few checks require two recorded numbers to agree with each other. Those are the only place where the historical record constrains anything, and they confirm what is already known.
- Nothing in `continuum` reads a historical record as data. Its three data-bearing parts are short lists typed into the source.

The refinement is taken into rule H1 of the proposal as a third step, *re-pin*: change the number and its stored answer together, and see whether anything objects.

`continuum` contributes something else to this work that the audit does not touch: its definition of a pattern as what stays fixed when the observer's net is changed. That idea is used, with credit, as the working definition for the search in `studies/calendar_imprint/`.

## Errors found in the reader's report on `continuum`

Listed by the advocate; three narrow a ruling as shown above, the rest change nothing.

1. "Each check is computed-equals-literal" holds for 69 of 82. (Narrows C2.)
2. The Qin Jiushao part was said to use no historical number; its checks use the Maya counts. (Narrows C3 from 22 checks to 19.)
3. One change counted as historical altered a form the reader had itself listed as author-derived; strictly 16 of 16.
4. Two checks of the same form were filed under different categories.
5. Seven runs were presented as contradicting the README sentence; four do so only on the literal reading. (Narrows C5.)
6. Two sentences of the front page were treated as one claim. (Narrows C7.)
7. The sand-drawing and divination parts were offered as possibly name only although the named construction is run.

## Not checked by anyone

Any historical number against a printed edition; the Lean proofs; the continuous-integration runs; whether the material named for Chokwe, Bamana, khipu and Casarabe traditions is older than 1800.
