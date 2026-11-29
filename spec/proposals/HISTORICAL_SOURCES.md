# Proposal: rules for work that draws on historical sources

**Status:** Proposal, not adopted. Adoption is for the method's maintainers. Written against `aletheia.spec.v2.0` on 2026-11-29. No certifier code exists for these rules. The evidence behind each rule is in `studies/historical_sources/` and `studies/historical_record_calibration/`.

## Why a separate set of rules

The adopted gates were built for claims that exact computation can close. A claim that an old text, record or practice adds something to present-day science has steps that no computation closes: was the record made by someone who saw the thing, has it been copied faithfully, does the old word mean what we take it to mean, and did we find the match because it is there or because we looked in enough places. The empirical proposal (`EMPIRICAL_CLAIMS.md`) covers the step from data to world. These rules cover the step before that, from source to data, and one failure that is specific to this subject: attaching an old name to a present-day operation and calling the result a synthesis.

Every rule below is tied to a failure that has actually happened, either in the published record or in this repository's own work.

## The first question: what does the source supply?

A historical source can add to present-day knowledge only by supplying something that is true, that the present-day record does not already hold, and that can be recovered with few enough errors to use. There are four things it can supply, and one thing that is not a contribution:

| | What the source supplies | Where the risk sits |
|---|---|---|
| **Record** | An observation of an event that cannot be observed again (an eclipse time, a flood height, a harvest date) | Whether the record is genuine, made at the time, and correctly dated |
| **Tested practice** | The outcome of generations of trial and error (a remedy, a mortar, a crop system) | Whether it beats what an unguided present-day search would find anyway |
| **Problem or procedure** | A precisely stated question, or a method that differs from the present-day default | Whether it is already known under another name |
| **Unread material** | Text or data nobody has yet read or deciphered | Whether the reading is right; this is a precondition for the other three |
| *Name only* | *A historical name on an operation that would be the same without it* | *Not a contribution* |

## The rules

**H1. Say which of the four it is, and run the two-sided deletion test.**
Each study states which row of the table it claims. It then runs two reruns.
(i) *Rename.* Replace every historical proper name in the code with a neutral token. No computed value should change.
(ii) *Perturb.* Keep the names and change one number, word or record that was taken from the historical source. Some computed value or verdict should change.
A study where (i) changes nothing and (ii) has nothing to perturb is *name only* and may not describe itself as a synthesis with the historical source. A study that passes both is checking the historical record, which is a legitimate and different thing from drawing something new out of it.
*Failure it prevents:* In this organization's three repositories, renaming every historical name in seven certifiers changed no integer, true/false or fraction value, and seven substantive parts were found to be name only (`studies/historical_sources/AUDIT_OF_EXISTING_STUDIES.md`).
*Where part (ii) came from:* the advocate on that audit, who showed that changing al-Bīrūnī's reported figure by 100 cubits does flip a verdict, so the first version of this rule, which had only the renaming half, undercounted what the historical numbers do.
*Limit:* The test measures what is in the result. It does not measure whether the source helped someone think of the question. That needs its own experiment (H12).

**H2. Run the same procedure on a source that should be empty.**
Any procedure that finds matches between an old source and present-day results is also run, unchanged, on a control: a source or event list chosen in advance that should hold nothing. If the control matches as well, the procedure is the finding, not the source.
*Failure it prevents:* The "Bible code" result (odds of 1 in 60,000) was matched or beaten by the same procedure on a Hebrew translation of *War and Peace* (McKay, Bar-Natan, Bar-Hillel and Kalai, *Statistical Science* 1999). Outside that episode the skeptic's survey found no published case of a control source being run at all.
*In use:* `studies/historical_record_calibration/` ran medieval conjunction dates and shifted eruption dates as controls; neither produced a signal.

**H3. Report forward rates against a random baseline, never backward counts from successes.**
"Most plant-derived drugs had a traditional use" starts from the winners. The useful number is what fraction of traditional claims succeed, against what fraction of randomly chosen candidates succeed.
*Failure it prevents:* The figure usually quoted, that 80% of 122 plant-derived drugs had a related traditional use, is a backward count. Forward comparisons are mixed. According to PubMed, in a screen of 1,294 Malagasy plant samples, 21.1% were antimalarial hits overall, 23.2% of those from genera with reported malaria use, and 17.9% of those from species with documented use; the authors conclude that ethnobotanical targeting "would not have substantially improved screening efficiency, and would have missed most of the potential hits" (Applequist et al. 2017, [DOI](https://doi.org/10.1007/s12231-017-9373-3); re-opened and confirmed). In the largest same-laboratory comparison the survey found (Vietnam and Laos, 1,816 collections), traditionally used plants were active 28.5% of the time against 31.0% for randomly collected ones ([DOI](https://doi.org/10.3109/13880209.2011.634424); from the survey, not re-opened). Smaller comparisons did favour traditional selection, and the advantage was largest where the traditional use was as a poison or worm treatment and the assay measured cell killing (survey source list, not re-opened). The answer depends on the assay, and only a forward rate with its baseline shows which case one is in.

**H4. Source criticism comes before analysis, and the kind of source matters.**
No record enters a dataset until someone competent in the period has checked that it is a dated, located observation made at the time, not a later compilation, a computed entry, a duplicate or a mistranslation. The original wording is kept beside the translation. Compilations and keyword searches are treated as leads, not data.
*Failure it prevents:* A critical catalogue of European earthquakes for 284 to 1550 lists 1,507 real earthquakes and 1,585 false ones inherited from earlier catalogues (Alexandre and Alexandre-Lamotte 2024). A digital keyword search of Chinese histories for "new" aurorae yielded, on specialist review, one likely aurora out of eleven (survey source list). By contrast, monastic chroniclers recorded 51 of the 64 total lunar eclipses visible in Europe in 1100 to 1300.

**H5. An "they already had it" claim needs a fingerprint, not a concept.**
A claim that an old source contains a present-day result must rest on an exact numeric or textual match stated before looking, such as a specific number or a specific computed table. A claim that rests on reading a present-day concept into old words is a hypothesis about history and is labelled as one.
*Failure it prevents:* The claims that survived scrutiny in the survey all had a fingerprint (Hipparchus's 103,049 is the tenth Schröder number; four Babylonian tablets compute a trapezoid area). The claims that failed needed a concept attributed (Plimpton 322 as "exact trigonometry"; quasi-crystal awareness in girih tiling).

**H6. Open the side that fixes the sample size first.**
When a test lines up events against a record, the event list is opened first. The number of usable events is counted, the smallest effect the test could catch with that number is computed, and the plan is amended if that is too large. Only then is the record opened.
*Failure it prevents:* In `studies/historical_record_calibration/` the plan's sensitivity check assumed 25 events. The frozen selection rule yielded 10. The positive control came out in the expected direction and was missed. The test could only have caught a shift of 8 days or more; the observed shift was 3.4 days.

**H7. The chance model must keep the record's persistence and the events' clustering.**
Long records drift, and events such as eruptions cluster. A test that compares event years with all other years and assumes each year is independent will raise false alarms far above its stated rate.
*Failure it prevents:* On made-up records with slow drift and clustered events and nothing planted, a test of that form fired 46 times in 300 at a stated rate of 15 in 300; a test that slides the whole event list along the untouched record fired 18 times in the same 300 (`calibrate.py`). Published work on such questions often uses the first form.

**H8. A model of the same family is not an independent checker.**
Independence means errors that do not move together. Two instances of one model, or of models trained on much the same text, share blind spots. Independence in this subject comes from exact computation, raw bytes, commitments made before looking, and people who know the period. Every citation a model supplies is opened at the source before it is relied on, with extra care for obscure topics. Each claim is tagged as opened, seen in a search summary only, or recalled.
*Failure it prevents:* Across more than 350 models, pairs agree about 60% of the time when both are wrong, more so for the same provider (arXiv 2506.07962). Measured citation fabrication runs from 6% on well-studied topics to 28–29% on less-studied ones for one recent model (survey source list). This organization's author, verifier, advocate and outside observer have all been models of one family.

**H9. Enumerate candidates over a fixed grid, and report the empty cells.**
Which traditions come to mind is itself biased, for people and more so for models trained mostly on English text. Candidate sources are listed against a fixed list of regions decided in advance. A cell with nothing usable is reported as such, with the searches tried.
*Failure it prevents:* Model accuracy is markedly better for cultures that are heavily represented online (arXiv 2406.09948). In this session's surveys, open machine-readable data turned out to be concentrated in Europe and East Asia; several cells came back empty and say so.

**H10. Readings in a classical or low-resource language need a person who reads it.**
A model's translation or interpretation of such a text is a lead until a specialist confirms it. Old categories are kept as they are; mapping them onto present-day species, diseases or phenomena is a separate hypothesis.
*Failure it prevents:* On a benchmark of ancient Chinese the best of eight models averaged 37% (arXiv 2310.09550). The classical term behind "malaria" in the artemisinin story covered many fevers, and an eleventh-century authority credited the wrong plant species.

**H11. Check rights and community standing for living traditions.**
Material from a living tradition is used only under its licence and with attention to restrictions the community places on it.
*Failure it prevents:* Some of the datasets found are non-commercial only, and access to one corpus of sand drawings is culturally restricted.

**H12. A claim that history helps generate ideas needs its own controlled comparison.**
If the claim is that framing a problem through historical figures or traditions leads to better questions, that is tested with matched arms that differ only in the framing, several topics, several runs per arm, and a fixed budget.
*Failure it prevents:* The one such comparison in these repositories has one session per arm on one topic; the arm with labels removed passed 18 of 21 against 16 of 21 with labels, and the arms also differed in the operator cards they were given. It shows nothing either way.

## What these rules do not do

They do not make a historical claim certain. They move the uncertainty to where it can be seen: the genuineness of the source, the reading of the language, and the count of places looked. They also do not replace the people who know a period. Rules H4, H8 and H10 exist because no arrangement of models checking models supplies that.
