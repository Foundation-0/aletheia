# Widening the lens to historical sources: what holds, what does not, where to go

Written 2026-11-29. This folder answers one request: look beyond the classical Arabic material in `bayt-al-hikma` to other historical bodies of knowledge, see how they might combine with present-day data and tools, and apply the Aletheia method so that the wish for a positive answer does not produce one.

**Updated later the same day.** The owner named a fourth repository, `continuum`, and a sharper aim: to search raw records across time for patterns outside the numbers. Sections 9 and 10 report that round. Sections 1 to 8 stand as first written, apart from two checks that were owed and have now been made (sections 6 and 7).

Everything here was produced in one session by AI models of one family. No person who knows any of these periods has reviewed it. Labels follow `spec/LAWS_AND_GATES.md`; every result below is `N0` (known, or a repackaging) unless it says otherwise.

## 1. The question, from first principles

A historical source can add to present-day science only if it supplies something that is

1. true,
2. not already in the present-day record, and
3. recoverable with few enough errors to use.

All three must hold at once. There are four things a source can supply that might meet them:

- **A record** of an event nobody can observe again: the time of an eclipse, the height of a flood, the date a harvest began. Condition 2 holds almost by definition, since no instrument can be sent back. Everything rides on whether the record is genuine and correctly dated.
- **A tested practice**: a remedy, a mortar, a way of processing a crop that survived generations of people keeping what worked. It is the output of a very slow search. It adds something only if present-day search would not have found the same spot.
- **A problem or a procedure**: a precisely stated question, or a method that differs from the present-day default.
- **Unread material**: text or data that exists but that nobody has read. It is a precondition for the other three.

And there is one thing that is not a contribution: **a name**. If a historical name is attached to an operation that would be identical without it, nothing has been added.

## 2. What the existing studies do with history

A second reader, not told what to expect, classified how historical material enters every study in the three repositories, working from code and data files (`evidence/second_reader_classification_of_existing_studies.md`). An advocate then argued the authors' side on each finding. The findings, the advocate's rulings and the corrections are in `AUDIT_OF_EXISTING_STUDIES.md`. In brief:

All six findings survived the advocate; three were narrowed in the authors' favour.

- **Names carry nothing.** In seven certifiers that were rerun with every historical name replaced, no integer, true/false or fraction value changed. Seven substantive parts are name only: a standard operation with a historical name on it and no historical input.
- **Numbers from the record carry weight in a few places.** The advocate showed the other half of the test: keep the names, change a number that comes from the historical record (al-Bīrūnī's reported Earth radius, al-Kāshī's digits), and verdicts flip. Those parts rerun a classical calculation and check it against what its author reported. They are checks *of* the record, careful ones, and the authors label them `N0`.
- **Texts are used as data** in five parts, for word statistics about the texts themselves.
- **Only two parts** run a historical procedure head to head against a present-day one, both on inputs the present-day authors chose.
- **By the repositories' own labels, no result that depends on a historical source is rated above `N1`.** The two results an outside check left at or near `N2` are lattice folds and use no historical source.

So the statement that the three repositories converged on strong findings needs two qualifications that the repositories themselves already record. The outside check moved most of the ten internal `N2` labels down to `N1` or `N0`. And the historical material did not contribute to the ones that stayed.

This is not a criticism of the checking, which is careful. It is a statement about where the history sits so far: in names that can be deleted, and in classical numbers that are being confirmed. Nowhere yet does a historical source supply an observation, a tested practice or a procedure that yields something present-day methods did not already have.

## 3. What the outside evidence says

Three surveys, each covering a fixed list of ten world regions, and one assigned skeptic (`evidence/`). The skeptic was told to argue one side; read it with the surveys. The short version, with the numbers that matter:

**Records work, when they are the right kind.** The cases with a clear, repeated record of supplying what present-day data could not are all of this type: eclipse timings from 720 BC give the long-term slowing of Earth's rotation, which decade-scale fluctuations hide from modern measurement; Japanese tsunami records fixed the date of the 1700 Cascadia earthquake; Chinese and Japanese records of a new star in 1181 point to a specific nebula. They share four features: a dated and located observation made at the time; a quantity a present-day model could contradict; an independent physical check; and specialists who threw out doubtful entries before analysis. Where those are missing the error rates are high. One critical catalogue of medieval European earthquakes lists 1,507 real events and 1,585 false ones inherited from earlier catalogues.

**Tested practices have real wins and a modest measured advantage.** Artemisinin, Roman lime concrete and Maya blue are real. But where anyone measured a forward rate against randomly chosen candidates, the advantage of following tradition ranges from none (two same-programme comparisons of more than a thousand samples each), through 1.4 to 2.6 times (a cancer screen of some twenty thousand species), to several-fold (small studies, and plants used as poisons tested for cell-killing). The artemisinin search reviewed more than 2,000 recipes for one drug. Nearly every materials win needed a laboratory.

**Old texts no longer yield unknown theorems, but still yield problems.** The survey found no case in thirty years of a theorem unknown to present-day mathematics being recovered from an old text. It did find old sources supplying sharp open questions: a rule in Pāṇini's grammar with no accepted reconstruction; a temple-geometry problem settled only in 2020; a bell-ringing problem from 1908 that Donald Knuth wrote up in April 2026 as unsolved.

**Practices were mostly formalized long ago.** Origami, kinship systems, threshold drawings, sowing games and weaving each already have a mathematical literature. In every verified case the new mathematics was made by a present-day mathematician abstracting a question from the material. The material did not contain the theorem.

**Claims that "they already had it" survive only with a fingerprint.** The ones that held rest on an exact number or computed table. The ones that failed needed a present-day concept read into old words.

**The one published control is sobering.** A famous pattern-in-an-old-text result was matched by running the same procedure on a novel. Outside that episode the skeptic found no study that ran a deliberately empty source as a control.

## 4. Where the starting hypothesis was wrong

The session began with a working guess: old texts are mined out, and the unexplored value lies in practices nobody wrote down as mathematics. The survey was told to test that, not assume it, and reported that both halves are partly wrong. Texts still supply open problems and large unread corpora. Practices are mostly formalized already, and are where over-reading is most often documented. The guess is recorded here because it was the coordinating model's own bias, and the evidence corrected it.

## 5. A first run on real data, and what it taught

`studies/historical_record_calibration/` froze a plan, tested the procedure on made-up records, pushed the plan, and only then opened three public files. It asked whether six centuries of Burgundy grape-harvest dates (the case that should say yes) and twelve centuries of Kyoto cherry-blossom dates (unknown) shift after large volcanic eruptions dated from polar ice, with two controls that should say no: the dates of Jupiter-Saturn conjunctions, which medieval astrologers used to forecast weather, and the eruption dates moved ten years early.

- Neither control produced a signal. The procedure did not see patterns where none should be.
- The case that should say yes came out in the right direction, harvests 3.4 days later on average after the ten qualifying eruptions, but was not distinguishable from chance (one-sided p = 44/527, about 0.08).
- By the plan's own table the outcome is `POSITIVE_CONTROL_MISSED`, and the Kyoto result (1.8 days later, p about 0.37) therefore means nothing either way.

The plan had predicted in writing that the yes case would succeed. It did not, and the reason is a planning error: sensitivity had been tested assuming 25 eruptions, and the frozen selection rule yielded 10. With ten, the procedure could reliably catch only a shift of 8 days or more. That error became rule H6 of the proposal: open the side that fixes the sample size first.

A second program, written from the plan's text alone by a reader who could not see the first, agrees with it on every number. That reader also found that one of the plan's rules does not do what the plan says it is for; the flaw is recorded in that folder and was not repaired after the fact.

Two things came out of the made-up-record tests that hold regardless. A test of the common form (compare event years with all other years, assume years are independent) raised false alarms three times as often as it claimed on drifting records with clustered events. And a test that slides the event list along the untouched record kept its stated rate in all eighteen settings tried.

## 6. Where to go

`REGISTRY.md` ranks candidates by a fixed rule: open data, a check that can say no, a stated open question, and startable without a laboratory or a language specialist; then fewest groups already working on it. Three recommended starts, one for each kind of thing a source can supply:

1. **A problem: Erin Triples.** A question from seventeenth-century English bell-ringing, posed in 1908: is there a way to ring all 5,040 orderings of seven bells once each under one fixed pattern, choosing between two moves at 840 points? Exact, with a short certificate anyone can verify. It suits this organization's strengths in exact search and machine-checked proof. It is hard and specialists have tried. A search on 29 November 2026 found no solution or progress announced since Knuth's note. Note what the tradition supplies here: the question. Any answer would be new mathematics, not recovered knowledge.
2. **Unread material: khipu.** The earlier studies here used "khipu" as the name of a checksum without reading a khipu. The Open Khipu Repository holds cord-by-cord data for 619 of them. The check is exact integer sums against shuffles, and a 2026 audit has already shown the main trap: patterns that reflect how records were catalogued.
3. **A tested practice: the forward rate.** Whether a plant's traditional use predicts matching biological activity, once plant family, toxicity, abundance and study effort are controlled, is stated as open and can be tested from public tables. It measures a base rate the whole subject lacks.

For records, the next step is a properly staged repeat of the calibration run on many documentary series pooled, which is likely to be known ground but would give the procedure a working positive control.

**On a new repository.** This work does not fit `bayt-al-hikma`, whose scope is classical Arabic. A repository with one lane for each of the four kinds of contribution, and rule H1 (the deletion test) as its entry condition, would hold it. This session could not create repositories, so both study folders are staged here in `aletheia/studies/` and can be moved as they are.

## 7. What was re-checked, and what was not

The surveys' claims carry each reader's own tags. The coordinating session re-opened the sources for four claims chosen because they are surprising or load-bearing, and all four matched:

- the Malagasy antimalarial screen (according to PubMed: Applequist et al. 2017, [DOI](https://doi.org/10.1007/s12231-017-9373-3));
- the earthquake catalogue counts (Alexandre and Alexandre-Lamotte 2024, Royal Observatory of Belgium);
- Knuth's note on Erin Triples (18 April 2026, revised 22 April 2026);
- the 2026 audit of the khipu repository (arXiv 2607.00185).

Four of four is a small sample. Everything else in `evidence/` and `REGISTRY.md` is unchecked beyond its reader's tag, and should be opened before it is relied on.

Two discrepancies the second reader reported inside the repositories were also opened and confirmed (section 8).

**Limits.**
- Author, second reader, advocate, surveyors and skeptic are all models of one family. Their errors can move together (proposal rule H8). The independent parts of this work are the exact computations, the public data files and the commitments made before looking.
- Two checks were owed when this was first written and were made in the second round. Erin Triples: no solution, impossibility proof or progress found; Knuth's note is unchanged since 23 April 2026. Kyoto blossom dates and eruptions: no prior test found; for Swiss grape harvests, Meier and others (2007) report later harvests after large eruptions. Both are in `evidence/prior_art_calendar_imprint_and_three_owed_checks.md`.
- No specialist in any of these periods or languages has seen this.
- The surveys were bounded. An empty cell means nothing usable was found in a bounded search.

## 8. Things found in the repositories along the way

Reported for the owner; nothing was changed.

- `bayt-al-hikma/raw-arabic-scientific-mesh/REPORT.md` line 80 still presents the four-layer "lift reversal" as significant after correction. The copy of the same study at `aletheia/evidence/track-s92-raw-arabic-scientific-mesh/REPORT.md` line 82 retracts that significance claim as an effect of vocabulary size. The two copies disagree.
- In `bayt-al-hikma/socratic-operator-seminar/`, `ablation_transcripts/provenance_map.json` records 4 interpositions for two arms where the scorecard reports 12.
- `bayt-al-hikma/verify_all_standalone.py` reports failure when run as the root user: two test suites expect a read-only folder to refuse writes, which it does not for root. The certificates themselves recompute correctly.
- `aletheia/studies/multimodal_historical_interposition/` states that its analysis plan was committed after the data was collected. Its seven hypotheses are all name only under rule H1; the one that tested a historical claim on its own ground (a 53-step tuning grid against room acoustics) was correctly reported as falsified.

## 9. A fourth repository, and what "outside the numbers" means

**`continuum` under the same audit.** A second reader and an advocate went through it as they had the other three (`AUDIT_OF_EXISTING_STUDIES.md`, addendum). The repository says of itself that its verifier "does not check the historical attributions attached to each entry", and the audit agrees and adds detail. Renaming every historical name changes none of 316 computed values. Eight parts carrying 19 of its 82 checks are a standard operation under a historical name. No historical number cites an edition. The advocate added the sharpest point of the whole audit: most checks compare a computation with its own stored answer, and those accept any number you give them. Only where two recorded numbers must agree with each other does the past constrain anything, and those few checks confirm what is known.

**What `continuum` gives this work is its central idea.** A pattern is whatever stays fixed when the observer's net is changed. That turns "a pattern outside the numbers" from a phrase into something that can be tested, because it says what to do: change the numbers in a stated way and see what survives.

A number in a record can be read five ways.

| Reading | What it uses | The change that defines it | Example |
|---|---|---|---|
| Size | How big the number is | none; this is ordinary analysis | The mean harvest date moved four days |
| Order | Only whether each value is above or below its neighbours | Stretch or squeeze the scale any way that keeps order | A record that looks different run backwards |
| Frame | Where the number sits in its keeper's own cycles and units | Re-date it, or re-express it in another unit | Harvests that never open on a Sunday; weights that cluster on round numbers of an old unit |
| Arrangement | How records are laid out on the thing that carries them | Rename the symbols; keep the layout | Cord colour and knot direction on a khipu |
| Presence | That something was written at all | none of the above; compare with what could have been written | Gaps in wartime; only the survivors of a fire |

The first reading is the one science has made of these records. The other four are where a pattern could have been missed. They are also where one is most easily imagined, because nothing as simple as an average is there to contradict it. `spec/proposals/HISTORICAL_SOURCES.md` now has rules H13 to H19 for searching them.

One caution about the word. The owner wrote "extranumeric". This section's reading of it is the coordinating model's, made concrete so that it could be tested. If something else was meant, the table is the place to correct it.

## 10. A first search of that kind: the keeper's calendar

`studies/calendar_imprint/` took the *frame* reading. It asked whether the dates in two public records sit unevenly in the calendar cycles of the people who wrote them, and evenly in cycles nobody used. Plan, code and made-up-record tests were pushed before any real class was counted.

**What it found.**

- *What people did carries the week almost completely.* Of 5,573 Finnish sowing, planting, harvest and haymaking dates from 1758 to 1875, 3.1% fall on a Sunday, against 14.3% if days were equal. Sunday work was an offence in law.
- *What people saw barely carries it.* Of 38,231 blooming, leafing and ripening dates noted by the same observers, 13.4% fall on a Sunday. The test would have caught one in ten being put off a day. It did not fire.
- *Sowing did not follow the moon*, at the size the test can see, though farming lore said it should.
- *A thousand years of Kyoto blossom dates show no shared calendar mark*, in the week, the stems, the branches or the lunar month, at the size the test can see.
- *The modern Kyoto dates lean to the weekend* (42% on Saturday or Sunday against 29%). The pre-set test fired on this by the thinnest margin possible and a count a hundred times longer put it just short. It is a lead. The modern years are the ones the long temperature reconstruction is calibrated on, so it is worth a proper test.

**What it is worth.** Nothing here is new knowledge about nature; every result is about record-keepers. The mechanism is known: weekend effects in volunteer nature records and luck-day effects in a Kyoto hospital are in the literature. A bounded search found no earlier test of the Kyoto dates against any calendar cycle. Label `N0`.

What the run does show is that the second reading of a date works as an instrument. It separated two kinds of record that share observers, years and places, by a factor of four in their Sunday share, using nothing but the calendar. Under rule H1 the historical input is doing work here: swap the seven-day week for an eleven-day cycle and the result is gone.

**What went wrong, briefly.** A helper computed part of the answer early. The positive control missed its own adequacy bar. One of the "nobody used it" controls turned out to share a common multiple with the week and nearly voided the run. One verdict fell inside its own counting error. Each is written up in that folder, and each became a rule (H16, H18, H19) or a listed limit. An independently written second program matches the first on all 33 test results, and showed that under another reasonable reading of one sentence in the plan the faulty control would have fired.

## Files

| File | What it is |
|---|---|
| `README.md` | This synthesis |
| `AUDIT_OF_EXISTING_STUDIES.md` | How the existing studies use history: findings, advocate's rulings |
| `REGISTRY.md` | Candidate sources ranked by a fixed rule, with regional coverage |
| `evidence/` | The readers' reports, word for word: three surveys, the skeptic, the second reader and advocate for the first three repositories, the same pair for `continuum`, the prior-art search of the second round, and a source check on the Finnish file |
| `../historical_record_calibration/` | The frozen plan, code, results and ledger of the first real-data run |
| `../calendar_imprint/` | The second real-data run: do dated records carry their keepers' calendar? |
| `../../spec/proposals/HISTORICAL_SOURCES.md` | Nineteen proposed rules, each tied to a documented failure |
