# Does a hand-kept record of dates carry its keeper's calendar?

**Outcome, by the plan's own table: `PROCEDURE_VALID`.** No control fired, and the case that history says should show a mark showed it. Of the eight open questions, seven came back *not detected* and one came back *detected* by the narrowest margin possible, which a longer count then reversed. Read on for what that leaves standing.

Novelty: `N0`. The mechanism is known in neighbouring fields. Written by an AI model in one session on 2026-11-29. No person, and no historian of Finland or Japan, has reviewed it.

## The idea

A date in an old record is a number: the 105th day of the year. It is also a place in the calendar its keeper lived by: a Sunday, the day after full moon, a day of the Horse. Science uses the first reading and discards the second.

If the keeper's week or month had any say in which day got written down, the record sits unevenly in the keeper's own cycles. A harvest that never opens on a Sunday leaves a gap every seventh day. No average, spread or trend can show that gap. It is a pattern outside the numbers, and it measures how much of a record is the event and how much is the person holding the pen.

The test asks one thing of each record: are its dates uneven in the cycles its keepers used, and even in cycles nobody used?

## What was tested

Two public files with one exact date per event:

- **Kyoto**, the day the cherry trees reached full flower, 812 to 2010, one date a year from court diaries, chronicles and, after the 1870s, newspapers and railway advertisements.
- **Finland**, 44,487 dated field observations from 193 places, 1750 to 1875, collected by Adolf Moberg from clergy, doctors, officials and students.

Each was tested against its own keepers' cycles and against the other culture's: the seven-day week; the ten "stems" and twelve "branches" by which East Asian calendars count days; the lunar month; and two cycles nobody used, of 11 and 13 days.

The Finnish file allows a clean contrast. Some of its dates were chosen by a person (sowing, planting, harvest, start of haymaking). Others were only watched (blooming, leafing, ripening). Same observers, same years, same places.

**The statistic** is the simplest one that cannot be fooled by a fluke in one part of the record. Split the years into odd and even. Count dates per class of the cycle in each half. Multiply the two halves' departures from evenness, class by class, and add. The sum is large only if both halves are uneven in the same way.

**Chance** is judged by picking up each year's whole bundle of records and setting it down in another year, at random, 20,000 times. Everything written in one season stays together, so shared weather and many records from one outing cannot pass for a pattern. Only the tie between the dates and the calendar is cut.

The plan, the code and a suite of made-up-record tests were committed and pushed (`7d4d64c`) before any class of any cycle was computed for either real file.

## What was found

| | Record × cycle | Records | p | After adjusting | Reading |
|---|---|---|---|---|---|
| P1 | Finnish chosen dates × week | 5,573 | 1/20001 | 0.0004 | **fires** (expected) |
| Q1 | Finnish watched dates × week | 38,231 | 0.064 | 0.45 | not detected |
| Q2 | Finnish sowing × moon | 3,042 | 0.32 | 1 | not detected |
| Q3 | Finnish watched dates × moon | 38,231 | 0.65 | 1 | not detected |
| Q4 | Kyoto 812–1872 × week | 653 | 0.52 | 1 | not detected |
| Q5 | Kyoto 812–1872 × stems | 653 | 0.66 | 1 | not detected |
| Q6 | Kyoto 812–1872 × branches | 653 | 0.70 | 1 | not detected |
| Q7 | Kyoto 812–1872 × moon | 653 | 0.65 | 1 | not detected |
| Q8 | Kyoto 1873–2010 × week | 126 | 125/20001 | 1000/20001 | fires by the rule; **reversed by a longer count** |
| C1–C12 | twelve controls | | smallest 0.0055 | smallest 0.067 | none fires |

Adjusted p-values use Holm's method within the nine main tests and, separately, within the twelve controls. Full numbers and every class count are in `results.json`.

**Dates people chose carry the week almost completely.** Of 5,573 Finnish sowing, planting, harvest and haymaking dates, 170 fall on a Sunday: 3.1%, against 14.3% if every day were equal. Monday holds 19.8%. Sunday work was an offence under the Swedish code of 1734, which applied in Finland. Not one of 20,000 re-datings reached the observed value.

**Dates people watched carry it faintly, if at all.** Of 38,231 blooming, leafing and ripening dates recorded by the same observers, 13.4% fall on a Sunday. That is a little under even, in both halves, and not distinguishable from chance by this test (p = 0.064). The test would have caught one Sunday observation in ten being put off to Monday in 97 of 100 tries. So the observers' week left at most a small mark on what they saw, and a very large one on what was done.

**Sowing did not follow the moon.** Farming lore advised sowing by the moon's phase. Across 3,042 sowing dates the lunar month is flat. The test could reliably catch half of all sowings in one eighth of the month being moved; a weaker habit would escape it.

**The old Kyoto record is clean at the size this test can see.** For 812 to 1872 the dates are even across the week, the stems, the branches and the lunar month. Court life in those centuries was ordered by lucky and unlucky days, and the prior-art search confirmed from scholarly sources that days were chosen for imperial outings. If such choices moved blossom dates, the shared effect is smaller than half of the dates on one stem, one weekday or one eighth of the month being moved, or than all of the dates on one branch. A habit private to each diarist, with no day in common, is invisible to a pooled test. The made-up-record suite shows that on purpose.

**The modern Kyoto record leans to the weekend, and this run cannot settle whether that is real.** For 1877 to 2010, 53 of 126 dates fall on a Saturday or Sunday: 42%, against 29% if days were equal. Monday to Wednesday hold 25% against 43%. Of those 126 dates, 92 come from newspapers or a broadcaster and 22 from railway advertisements for blossom viewing.

By the frozen rule this test fires: its adjusted p is 1000/20001 against a line of 1/20, which is 1000.05/20001. One more re-dating at or above the observed value would have reversed it. A p-value counted from 20,000 re-datings has counting error, so the same test was repeated with 2,000,000 re-datings from an unrelated starting point (`precision_check.py`). That gives p = 0.0069, which is above the line of 1/160 that the second-smallest of nine p-values has to meet. Adjusted, it is 0.055.

So the pre-set rule says *detected* and a hundred times more counting says *just short*. The honest label is **a lead, not a finding**. Two things make it worth following. A weekend excess of this size is well documented in volunteer nature records: according to PubMed, Sparks, Huber and Tryjanowski (2008) found 44% of over 14,000 British bird-migration records made at weekends against 28.6% expected ([DOI](https://doi.org/10.1007/s00484-008-0146-7); re-opened and confirmed). And taken alone, with the weekend picked out after seeing the counts, 53 or more of 126 has an exact chance of about 8 in 10,000 if days were equal. That last number is a description. It is not a test, because the contrast was chosen after looking.

It matters because the modern years are the ones against which the thousand-year temperature reconstruction is calibrated.

## What the test could have seen

Before the verdict run, known imprints were planted in the real records after re-dating them at random, which removes any real tie to the calendar and keeps everything else. A record that fell on one class was moved to the next day (four days for the lunar month) with chance `q`. The table gives the number of runs in 100 caught at the strict level of 1/180.

| Test | q = 1/10 | 1/5 | 1/2 | 1 | Smallest reliably caught |
|---|---|---|---|---|---|
| P1 chosen dates × week | 6 | 63 | 100 | 100 | 1/2 |
| Q1 watched dates × week | 97 | 100 | 100 | 100 | 1/10 |
| Q2 sowing × moon | 0 | 36 | 100 | 100 | 1/2 |
| Q3 watched dates × moon | 23 | 100 | 100 | 100 | 1/5 |
| Q4 Kyoto old × week | 0 | 15 | 99 | 100 | 1/2 |
| Q5 Kyoto old × stems | 2 | 6 | 86 | 100 | 1/2 |
| Q6 Kyoto old × branches | 1 | 2 | 70 | 100 | 1 |
| Q7 Kyoto old × moon | 0 | 11 | 99 | 100 | 1/2 |
| Q8 Kyoto modern × week | 2 | 3 | 15 | 97 | 1 |

The same step repeated with better-separated random seeds (`sensitivity_scrambled_seeds.json`; see "Checks on the checks") gives the same smallest reliably caught imprint for all nine tests. For the three lunar tests the planted habit sits inside one bin; a habit centred on new or full moon would be split across two bins and be harder to catch than this table says (see "Second implementation").

## Four things that went wrong

Each is recorded where it happened. None was repaired after the verdict.

**1. A helper looked at the answer.** The Finnish file counts days "since the vernal equinox" without saying which day that is. A reader was sent to find out from the publications. It settled the matter partly by counting farm-work records per weekday on the real file, and reported that Sundays hold about 3%. So the plan's author knew the answer to the positive control before running it. This is recorded in Amendment 1 of `PLAN.md`, written before the verdict run. To show that nothing was tuned to that knowledge, every Finnish test was also run under the reference day as first frozen (21 March every year): the same tests fire and the same do not. Under the first rule the Sunday gap is smeared across two neighbouring classes, as the plan had said it would be. The author did not open that reader's working files and knew nothing about any other test.

**2. The positive control missed its own adequacy bar.** The plan asked that P1 be able to catch an avoided weekday at a chance of 1/5. Measured, it needed 1/2. The bar was restated in the amendment, with the plain statement that by then the author knew the real effect was far larger.

**3. A control was not a control.** A 13-day cycle was chosen as one "nobody used". But 364 days is 52 weeks and also 28 thirteens, so the Sundays of one year fall on the same classes of a 13-day cycle as the Sundays of the next. A weekly gap therefore repeats in the 13-day cycle year after year, and the test reads it as a 13-day pattern. On the real Finnish farm-work record that control reached an adjusted p of 0.067 against a line of 0.05. Had it crossed, the plan would have voided the whole run for a reason that has nothing to do with the records. This was worked out after the run. `alias_check.py` confirms it on made-up records: with a weekday avoided four times in five, the 13-day control fires in 161 of 200 worlds, and the 11-day, ten-day, twelve-day and lunar tests fire in 0 to 5. The suite had tested its controls only with nothing planted. The control was not replaced and the run was not repeated.

**4. A verdict landed inside its own counting error.** See the modern Kyoto result above. The plan did not say what to do when a counted p-value falls within counting error of the line. It should have.

## What this does and does not show

- It shows that a record of dates can be read a second way, and that the second reading separates what people did from what they saw: a 3% Sunday share against 13%.
- It shows, for the oldest long phenological record there is, no shared calendar mark of the size the test can see across a thousand years of diaries. That is a statement about a limit, given above, and not a proof of absence.
- It does not show anything about nature. No plant was tested. Every result is about record-keepers.
- It does not establish the weekend lean in the modern Kyoto years. It gives a reason to test it properly.

**Prior work.** The mechanism is known. Weekend effects are documented in bird-arrival records back to 1880, and a six-day luck cycle shows in discharge dates from a Kyoto hospital: according to PubMed, 25.8 patients a day on the lucky day against 19.3 on the unlucky one (Hira et al. 1998, [DOI](https://doi.org/10.1136/bmj.317.7174.1680); re-opened and confirmed). A search of 45 queries found no test of the Kyoto blossom dates against any calendar cycle, and none of grape-harvest dates against the week, though both literatures say plainly that the dates are social decisions. That search was done by an AI model with several sources unreachable; it is in `../historical_sources/evidence/prior_art_calendar_imprint_and_three_owed_checks.md`. Absence from one bounded search is weak evidence.

The same search turned up records where a calendar mark was put in by the people who compiled the series. The Beaune harvest dates for 1507 to 1699 are a fixed number of days after a meeting held twice a week. Lake Suwa ice dates for 1682 to 1923 were set aside partly because a ceremony date had been written in place of the ice date.

## Second implementation

A second program was written from `PLAN.md` alone, by a reader working in a folder that held only the plan and the two data files, and told not to state any result in its report. Its code, its 267 hand-worked checks and its output are in `second_impl/`; its report is `SECOND_IMPLEMENTATION.md`.

**The two programs agree exactly on all 33 test results** (21 under the amended reference day, and the 12 Finnish ones again under the first): every class count in both halves, the statistic, the number of re-datings at or above it, the p-value, the adjusted p-value and the decision; and on the equinox day for each of the 123 years. `compare_implementations.py` checks this field by field and confirms the second program shares no code with the first.

The second reader also tried other reasonable readings of sentences in the plan that turned out to be unclear. Two results depend on the reading, and they are the same two this document already flags:

- **The modern Kyoto test stops firing under all four readings that change the random sequence or two rows of data** (p of 129, 150, 156 and 158 in 20,001 against the 125 of the chosen reading). That agrees with the long count: its firing was the luck of one sequence.
- **Under one reading the leaky 13-day control fires and the plan's table would read `CONTROL_FIRED`.** The plan says to split "the years" into odd and even. The first program and the second both took that as the years that hold a record. If every calendar year in the span is a slot, empty ones included, the 13-day control on Finnish farm work reaches an adjusted p of 0.047. The cause is the leak described above, and the lesson is the same.

**Flaws in the plan that the second reader found.** Recorded, not repaired.

- *The lunar bins put new moon and full moon exactly on a boundary.* A habit centred on either would be split across two bins and weakened. This lowers the sensitivity of the three lunar tests below what the table above suggests for such a habit. It cannot create a signal.
- *The plan said that a different fixed reference day for the Finnish file "changes no statistic".* That is true for cycles of whole days. It is false for the lunar month, whose bins are 3.7 days wide. The second reader tried 20 and 22 March: the lunar statistics move and no decision changes.
- *For two years the equinox rule is decided by less than its own accuracy.* The formula puts the 1755 equinox 1.2 minutes after local midnight and the 1788 one 2.4 minutes before. Shifting the clock by two hours either way moves three to seven years by a day and changes no decision.
- *The plan called its p-values "exact fractions" of a fixed sequence.* They are, and one decision still turned on details of that sequence that the plan's wording did not pin down.
- *The first author's brief to the second reader said there were 13 Finnish tests.* There are 12.

Both programs were written by models of one family. Agreement rules out a slip in either. It does not rule out a mistake both would make in reading the plan the same way, and the first reading above is an example: both took "the years" the same way without noticing there was a choice.

## How to reproduce

Python 3 standard library only. From this folder:

```bash
python3 -I -B run_tests.py            # known-answer and must-fail tests for the test and the readers
python3 -I -B calibrate.py            # made-up-record suite, about 7 minutes; exit 0
python3 -I -B records.py              # download the two files and check them against the digests in PLAN.md
python3 -I -B run.py --recheck        # regenerate counts and results byte for byte; check the ledger chain
python3 -I -B alias_check.py          # the 13-day control leak, on made-up records
python3 -I -B precision_check.py      # the long count for the modern Kyoto test
```

The raw files are not committed. They are downloaded to a folder outside the repository (the environment variable `CAL_DATA_DIR`, or a folder under the system temporary directory), because both have Windows line endings, which this repository's hygiene check refuses.

## Files

| File | Role |
|---|---|
| `PLAN.md` | The plan. First frozen in `7d4d64c`; Amendment 1 in `1decb3c`, before the verdict |
| `imprint.py` | The test: whole numbers and exact fractions only |
| `records.py` | Fetch with fixed digests; strict readers; groups; reference days |
| `calibrate.py` | Known-answer suite on made-up records |
| `run.py` | The staged run: sizes, sensitivity, verdict (once), recheck |
| `counts.json`, `sensitivity.json`, `results.json`, `ledger.jsonl` | Outputs of the three steps and the hash-chained log |
| `sensitivity_first_frozen.json` | The first sensitivity run, which showed the adequacy bar was missed |
| `sensitivity_scrambled_seeds.json` | The sensitivity step repeated with mixed seeds |
| `alias_check.py`, `precision_check.py`, `precision_check.json` | Written after the verdict, to explain two of its results. They change none |
| `test_imprint.py`, `test_records.py`, `run_tests.py` | Tests with no `assert` statements |
| `second_impl/`, `SECOND_IMPLEMENTATION.md`, `compare_implementations.py` | The independently written program, its report, and the exact comparison |

## Checks on the checks

- **Made-up records, before any data.** With nothing planted, the test fired in 7 to 15 of 200 worlds across ten settings, against a bound of 18. An avoided branch class at chance 1/2 was caught in 166 of 200, an avoided weekday at 1/5 in 200 of 200. A private weekday per site and year, with none shared, fired in 7 of 200, as it should not.
- **A weak test was caught.** A test that treats every record as an independent draw reported a weekly pattern in 161 of 200 worlds that had none. Records written on the same outing are not independent, and a suite that could not catch that would prove nothing.
- **Seeds.** The plan's seeds differ by small whole numbers, and a generator of this simple kind gives related streams from related seeds. After one count on made-up records looked too low to be chance, the suite was repeated with every seed passed through a mixing step: every bound still holds (false alarms 7 to 16 of 200, power 169 and 200 of 200, weak test 161, private weekday 15). The odd count did not recur: it was a property of closely spaced seeds, and it went away when they were mixed. The real verdict is not affected in the same way: there the data are not made by the generator.
- **Same output in three interpreter modes** (`-I -B`, `-I -O -B`, `-I -B -W error`) for the tests and the suite.
- **`aletheia audit-check --safety-scan --strict-unseeded`**: pass.
- **`aletheia mutate`** (delete or shift each guard, expect a test to fail): first run 29 of 33 for `imprint.py` and 2 of 37 for `records.py`, whose readers had no tests. Tests were added. Two of the new tests then passed for the wrong reason (a different guard was doing the refusing), which the second mutation run exposed. Now 33 of 33 and 37 of 37. `results.json` regenerates byte for byte after those changes.
- Not mutation-tested: `run.py`, `calibrate.py`, `alias_check.py`, `precision_check.py`.

## Limits

- Both files are long public. There was no sealed data. The plan's timestamp is a commit on a branch its author could rewrite.
- The p-values are counts over a fixed random sequence, and one decision turned on that.
- The Finnish reference day comes from a mean-equinox formula in Helsinki mean time. In six years of 123 it falls within 40 minutes of midnight and may be a day off. The rule was chosen on documentary grounds and gives the same three counts of equinox dates that the source-checker reached separately; the source-checker also used the weekday counts, which is the breach described above.
- Which class is Sunday rests on the standard day count and was checked against two dates of known weekday. Which classes are which stem and branch was not needed and not checked.
- The Kyoto file used here does not say which dates come from viewing parties and which from direct description. A newer version does: by the prior-art reader's count, 448 of 695 dates before 1880 are party dates. Splitting on that is the obvious next test and needs its own plan.
- Author, source-checker, prior-art reader and second implementer are AI models of one family.
