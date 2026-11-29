# Proposal: rules for work that draws on historical sources

**Status:** Proposal, not adopted. Adoption is for the method's maintainers. Written against `aletheia.spec.v2.0` on 2026-11-29. No certifier code exists for these rules. The evidence behind each rule is in `studies/historical_sources/`, `studies/historical_record_calibration/` and `studies/calendar_imprint/`.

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
(iii) *Re-pin.* Change one such number and also update the stored result it is compared with. If every check then passes, the check was testing arithmetic and would have accepted any number.
A study where (i) changes nothing and (ii) has nothing to perturb is *name only* and may not describe itself as a synthesis with the historical source. A study that passes (i) and (ii) is checking the historical record, which is a legitimate and different thing from drawing something new out of it. A check passes (iii) only where two numbers that the authors did not choose have to agree with each other, such as a recorded row that must sum to a recorded total; that is the one place a record constrains the result.
*Failure it prevents:* In this organization's three repositories, renaming every historical name in seven certifiers changed no integer, true/false or fraction value, and seven substantive parts were found to be name only (`studies/historical_sources/AUDIT_OF_EXISTING_STUDIES.md`).
*Where part (ii) came from:* the advocate on that audit, who showed that changing al-Bīrūnī's reported figure by 100 cubits does flip a verdict, so the first version of this rule, which had only the renaming half, undercounted what the historical numbers do.
*Where part (iii) came from:* the advocate on the `continuum` audit. Changing a named ratio there from 3/2 to 5/3 and updating its four stored results left all 82 checks passing, while a changed gear-tooth count could not be made to pass that way because a second, independent number had to match it.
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

## Rules for searching records for patterns outside the numbers

Added 2026-11-29 after `studies/calendar_imprint/`. A number in a record can be read for its size, which is what ordinary analysis does. It can also be read for its order among its neighbours, for its place in the frame of whoever wrote it down (their week, their month, their units), for how it is arranged on the object that carries it, or for the fact that it was written at all. Patterns of those kinds are untouched by averages, spreads and trends, so they are easy to miss and easy to imagine. These rules are for looking for them.

**H13. Say what change of the numbers the pattern must survive, and make the change.**
A pattern outside the numbers is defined by what can be altered without destroying it: stretching the scale (an order pattern), running the record backwards (a direction pattern), re-dating a year's records into another year (a calendar pattern), renaming the symbols (an arrangement pattern). State the change, apply it, and show the pattern is still there, or, for a pattern that should depend on the change, that it is gone.
*Failure it prevents:* the `continuum` repository records that its first detectors of "blind invariants" were "fooled by drifts and uncoupled carriers": they reported as structure what a change of probe would have removed.
*Source of the idea:* the `continuum` thesis that what is real is what stays fixed when the observer's net is changed. It is an old idea in mathematics (Klein, 1872) and carries no novelty here.

**H14. Read each record against its keeper's own cycles and against cycles foreign to the keeper.**
The same test is run on the cycles the record-keepers lived by and on cycles they did not use. A mark in the keeper's own cycle is a fact about the keeper. A mark in a foreign cycle is a fault in the procedure.
*Failure it prevents:* published date series already contain such marks unlabelled. The Beaune grape-harvest dates for 1507 to 1699 are a fixed number of days after a meeting held twice a week; Lake Suwa ice dates for 1682 to 1923 were set aside partly because a ceremony date had often been written in place of the ice date (both from the prior-art search, opened at source). In `studies/calendar_imprint/`, Finnish farm-work dates of 1758 to 1875 fall on a Sunday 3% of the time against 14% if days were equal, and the same test sees nothing in the ten-day, twelve-day and eleven-day cycles.

**H15. Move together what was written together.**
The chance model treats as one unit everything that shares a cause other than the pattern sought: all records of one year, one site, one outing. Records are never shuffled one at a time.
*Failure it prevents:* on made-up records from 30 sites sharing each year's weather, with nothing planted, a test that treated every record as an independent draw reported a weekly pattern in 161 of 200 worlds. The test that moves whole years reported one in 12.

**H16. Test every control with the known effect present.**
A control that is silent when nothing is planted may still fire when a real effect of another kind is there. Each control is run on made-up records that contain the effect the study expects to find, before any real data.
*Failure it prevents:* in `studies/calendar_imprint/` a 13-day cycle was chosen as a cycle "nobody used". But 364 days is 52 weeks and also 28 thirteens, so a weekly gap falls on the same classes of a 13-day cycle year after year. On made-up records with a weekday avoided four times in five, that control fired in 161 of 200 worlds. On the real record it came within a hair of firing and of voiding the run. The suite had tested it only with nothing planted.

**H17. A pattern counts only if it repeats in a half fixed beforehand, and every test tried is on a list fixed beforehand.**
Split the record before looking, by a rule that cannot depend on the answer. Let the statistic be large only when both halves show the same pattern. Count every record, cycle and group tested, and adjust for the count.
*Failure it prevents:* the closest prior work to a search of this kind, a time-direction test on yearly tree-ring and lake records, warns that the test "is known to exhibit a relatively large false positive rate" and that at most times some individual record was significant (Franke and Donner 2017, from the prior-art search).

**H18. Tell every helper what must not be computed.**
A reader sent to check a source or a convention is told in writing which quantities on the real data are closed until the verdict run, and is asked to settle conventions from documents, not from the outcome.
*Failure it prevents:* in `studies/calendar_imprint/` a reader asked how a file counted its days settled the question by counting records per weekday on the real file, and reported the result. The plan's author learned the answer to the positive control before running it.

**H19. Say beforehand what happens when a counted p-value lands on the line.**
A p-value counted from random re-arrangements has counting error. The plan states the number of re-arrangements and also the rule for a result that falls within that error of a decision line: more re-arrangements until the line is clearly on one side, or the result is reported as undecided.
*Failure it prevents:* in `studies/calendar_imprint/` one test fired with an adjusted p of 1000/20001 against a line of 1000.05/20001. A count a hundred times longer gave 0.055, on the other side. Under four other reasonable readings of the plan's wording, each of which changed only details of the random sequence or two rows of data, the same test did not fire.

## What these rules do not do

They do not make a historical claim certain. They move the uncertainty to where it can be seen: the genuineness of the source, the reading of the language, and the count of places looked. They also do not replace the people who know a period. Rules H4, H8 and H10 exist because no arrangement of models checking models supplies that.
