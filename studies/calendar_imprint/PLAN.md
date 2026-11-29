# Plan: does a hand-kept record of dates carry its keeper's calendar?

**Status: frozen.** Written 2026-11-29 by an AI model, before any calendar class was computed for any real record. After the first commit of this file, changes are made only as dated amendments at the end, and only before the verdict run. Nothing in sections 3 to 6 may change after the verdict run.

## 1. The question

A date in an old record is two things at once. It is a number (the 105th day of the year), and it is a place in the calendar the record-keeper lived by (a Sunday; the day after the full moon; a day of the Horse). Every use of such records for science treats the date as a number. The second reading is thrown away.

If the keeper's schedule had any say in which day was written down, the record will sit unevenly in the keeper's own cycles. A harvest that never opens on a Sunday leaves a hole every seventh day. That unevenness cannot be seen in the date as a number: averages, spreads and trends are untouched by it. It is information outside the numbers, and it says how much of the record is the event and how much is the person who wrote it down.

So the question is: **do the recorded dates sit unevenly in the calendar cycles of the people who recorded them, and evenly in cycles nobody used?**

This is a test of the record, not of nature. A cherry tree does not know what day of the week it is.

## 2. Inputs, and what had been seen when this was written

| | File | SHA-256 |
|---|---|---|
| K | `https://www.ncei.noaa.gov/pub/data/paleo/historical/phenology/japan/kyoto2010flower.txt` | `dfb6a8f8ccc06af77fccaf80a07efd3265ac542daaa5e8c1f5c72c7d8f8516ae` |
| F | `https://www.ncei.noaa.gov/pub/data/paleo/historical/phenology/finland2018historical.txt` | `7cfe1dcc8d589c2c30283ee946a34c776c062c1dbdd8173bcc80f6a1ab06c662` |

K is the Kyoto record of the day cherry trees reached full flower, one date a year, from court diaries and chronicles (Aono and Kazui 2008; Aono and Saito 2010). F is 44,487 dated field observations from Finland, 1750 to 1875, collected by Adolf Moberg and digitized by Holopainen, Helama and Väre (2018).

Seen before freezing, for both files: the header text; the column layout; the number of rows by era, by source code (K) and by phase, species and source book (F); that all day counts are whole numbers; and that in K the day-of-year column agrees with the month-and-day column under the Gregorian leap-year rule in all 785 rows, including the century years 1000, 1500, 1700, 1800 and 1900, which fixes the calendar K is written in. In an earlier study in this repository the author also saw K's day-of-year values lined up against eruption years.

Not computed or seen for either file: any count of records per class of any cycle.

## 3. Records, groups and reference days

Every record becomes a pair (year, offset). The offset counts days from a reference day of the year, so that a record can be moved to another year and keep its place in the season. Its Julian Day Number is `ref(year) + offset`, with dates in the Gregorian calendar throughout.

**K.** Data rows have at least five tab-separated fields, the first a year of three or four digits and the second a whole-number day of year. Rows whose source code is 11 (dates estimated from wisteria, not recorded) are dropped. Offset is the day of year; `ref(year)` is the day before 1 January. A row whose day of year disagrees with its month-and-day under the Gregorian rule makes the reader refuse the file.

- `K_old`: years 812 to 1872. Japan adopted the Gregorian calendar and the seven-day week for civil use on 1 January 1873.
- `K_new`: years 1873 to 2010.

**F.** Data rows have exactly nine tab-separated fields: running number, source book, site, latitude, longitude, year, days since the vernal equinox, phase, species. Years 1753 to 1875 are used; 1750 to 1752 are dropped because Sweden and Finland changed calendar on 1 March 1753. Offset is the day count; `ref(year)` is 21 March. A phase name outside the fifteen listed below makes the reader refuse the file.

- `F_act`, dates a person chose: phases `sowing`, `planting`, `harvest`, `beginning of hay making`.
- `F_sow`: phase `sowing` only.
- `F_nat`, dates of events a person watched: `blooming`, `leaf outbreak`, `leafing`, `berry ripening`, `fruit ripening`, `branch growth`, `grain maturation`, `beginning of grain maturation`, `outbreak`, `initial growth`.
- Left out: `new crop`, because it is not clear whether its date was chosen or watched.

*On the reference day for F.* The file does not say whether "the vernal equinox" is a fixed calendar date or the astronomical date of each year. If it is a fixed date other than 21 March, every class label shifts by the same amount and no statistic in this plan changes. If it is the astronomical date, which moves between two neighbouring days, an imprint would be smeared across two classes and weakened, never created. A source check is under way. If it shows the astronomical date was used, section 3 is amended to that rule before the verdict run.

## 4. Cycles

| Code | Cycle | Classes | Class of Julian Day Number `j` |
|---|---|---|---|
| `W` | the seven-day week | 7 | `j mod 7` (0 is Monday) |
| `S` | the ten stems of the East Asian day count | 10 | `j mod 10` |
| `B` | the twelve branches of the same count | 12 | `j mod 12` |
| `L` | the lunar month | 8 | `floor(8 * age / M)`, `age = (j * 10^9 - 2451550097660000) mod M`, `M = 29530588861` |
| `X11` | an 11-day cycle nobody used | 11 | `j mod 11` |
| `X13` | a 13-day cycle nobody used | 13 | `j mod 13` |

`M` is the mean length of the lunar month in billionths of a day, and the constant is a mean new moon (Julian Date 2451550.09766). The true new moon wanders up to about 0.6 day from the mean one; a bin is 3.7 days wide. All arithmetic is in whole numbers.

## 5. The statistic and the chance model

For one group of records and one cycle with `m` classes:

1. Split the years into odd years (half A) and even years (half B).
2. Count the records in each class, separately in each half: `a_r` and `b_r`, with totals `n_A` and `n_B`.
3. `R = sum over classes r of (m*a_r - n_A) * (m*b_r - n_B)`.

`R` is large and positive only when the two halves are uneven in the same way. Unevenness that appears in one half by accident does not repeat in the other, and contributes nothing on average. The test is one-sided: large `R`.

**Chance.** If the calendar left no mark, then which year a season's dates fell in has nothing to do with where they sit in the cycle. So: within each half, move each year's whole bundle of records into another year of that half, chosen by a random permutation of the half's years, keeping every offset. Recompute `R`. Records made in the same year move together, so shared weather, shared outings and several records written on one day stay exactly as they were. Repeat 20,000 times. With `G` the number of permutations giving `R` at least as large as observed, `p = (1 + G) / 20001`.

A test is run only if each half has at least 12 years and at least 40 records.

**The random sequence, exactly.** State `s` is a 64-bit number. One step: `s = (s * 6364136223846793005 + 1442695040888963407) mod 2^64`; the output is `s` shifted right by 33 bits, a number below 2^31. To draw a number below `k`: let `limit = floor(2^31 / k) * k`; take outputs until one is below `limit`; return it mod `k`. To shuffle a list of length `n`: for `i` from `n-1` down to 1, draw `j` below `i+1` and swap positions `i` and `j`.
For test number `t` (section 6) the starting state is `20261130000 + t`. Each half keeps a list of positions `0 .. n-1` in ascending-year order, starting in order. Each of the 20,000 rounds shuffles half A's list and then half B's list, without resetting either, and the bundle of the `i`-th year is moved into the year at position `list[i]`.

## 6. The tests, the families and the outcome

| No. | Name | Group | Cycle | Role | What is expected |
|---|---|---|---|---|---|
| 1 | P1 | `F_act` | `W` | should say yes | Field work on Sundays was barred by church law and custom. If this fails, the procedure cannot be trusted to say no |
| 2 | Q1 | `F_nat` | `W` | open | Do watched events carry the watcher's week? |
| 3 | Q2 | `F_sow` | `L` | open | Did sowing follow the moon, as farming lore advised? |
| 4 | Q3 | `F_nat` | `L` | open | |
| 5 | Q4 | `K_old` | `W` | open | The week was written in Japanese calendars but did not order daily life |
| 6 | Q5 | `K_old` | `S` | open | Court life was ordered by lucky and unlucky days of this count |
| 7 | Q6 | `K_old` | `B` | open | The same |
| 8 | Q7 | `K_old` | `L` | open | Dates were kept by the lunar month |
| 9 | Q8 | `K_new` | `W` | open | Newspaper and observatory era |
| 10–13 | C1–C4 | `F_act` | `S`, `B`, `X11`, `X13` | should say no | Cycles foreign to Finland, or to everyone |
| 14–17 | C5–C8 | `F_nat` | `S`, `B`, `X11`, `X13` | should say no | The same |
| 18–19 | C9–C10 | `K_old` | `X11`, `X13` | should say no | Cycles nobody used |
| 20–21 | C11–C12 | `K_new` | `X11`, `X13` | should say no | The same |

**Families.** The main family is P1 and Q1 to Q8, nine tests. The control family is C1 to C12. Each family is adjusted by Holm's step-down method on its own. A test *fires* when its adjusted p is at most 1/20.

**Outcome of the run**, read in this order:

- `CONTROL_FIRED` if any of C1 to C12 fires. The procedure sees patterns where none can be, and nothing else in the run can be read.
- `POSITIVE_CONTROL_MISSED` if no control fires and P1 does not fire. The open tests cannot then be read as showing absence.
- `PROCEDURE_VALID` otherwise. Each open test is then `DETECTED` if it fires and `NOT_DETECTED` if not, the latter always reported with the smallest imprint the test could have caught (section 8).

**What a result would and would not mean.**

- A detection says the recorded days depend on that cycle. It does not say which records, which era, or why.
- A detection in `F_nat` would be about observers. It would not be about plants.
- No detection means no *shared* imprint larger than the stated size. An imprint private to each keeper, with no day in common, is invisible to a pooled test; the made-up-record suite shows this on purpose.
- Which class is over- or under-filled, and its name as a weekday or branch, is reported for any detection as description only. No test in this plan depends on a class label.

## 7. Known-answer tests on made-up records

`calibrate.py` builds two kinds of made-up record with the real calendar and nothing else real: a single keeper writing one date a year for 650 years, with gaps, slow drift and a trend; and a network of 30 sites over 40 years where every site shares the year's weather, goes out on eight days a year and writes several records per outing. Each check uses 200 worlds, 499 permutations and level 1/20. Bounds, fixed here:

| Check | Bound |
|---|---|
| Nothing planted, single keeper, cycles `W`, `B`, `L`, with and without drift and trend | fires in at most 18 of 200 |
| Nothing planted, network, cycles `W`, `S`, `L`, `X11` | at most 18 of 200 |
| Single keeper, one branch class avoided with chance 1/2 | at least 160 of 200 |
| Network, one weekday avoided with chance 1/5 | at least 160 of 200 |
| Network, every site-year avoids its own private weekday, none shared | at most 18 of 200 |
| A weak test that treats every record as an independent draw, network, nothing planted | **more than** 18 of 200 |

The last line is a test of the suite. A procedure that ignores records written on the same outing should raise false alarms, and a suite that cannot catch it proves nothing by passing the real one. When the true rate is 1/20, a count above 18 in 200 has probability about 1 in 170.

## 8. Staged opening and sensitivity

The order is fixed, and each step is committed before the next.

1. **Fetch and count.** Download, check digests, parse, and report the number of years and records per group and half. No class of any cycle is computed.
2. **Sensitivity, on re-dated records.** For each main-family test: move each year's records into a random other year of the same half (which removes any real tie between dates and calendar and keeps everything else); move records that fall on one class to the next day, each cluster of records from one site and day together, with chance `q`; run the test with 499 permutations. One hundred runs for each `q` in 1/10, 1/5, 1/2 and 1, with the avoided class rotating through the cycle. The *smallest catchable imprint* of a test is the smallest `q` caught in at least 80 of 100 runs at level 1/180, which is 1/20 shared among nine tests.
3. **Adequacy.** P1 must have a smallest catchable imprint of 1/5 or less. If it does not, this plan is amended before step 4, in the open, to say what replaces it. No real `R` is computed until this is settled.
4. **The verdict run.** Once. It is logged with the commit it ran from and refuses to run twice.

## 9. What the author expects

Written down so the reader can see the bias. P1 will fire. Q1 will probably fire weakly: people who watch plants also keep a week. Q2, Q3 and Q4 will not. Q5, Q6 and Q7 are the real unknowns; the author leans to no, because a thousand years of changing custom is pooled and each test can only catch a strong shared habit. Q8 has too few years to catch anything but a gross effect.

## 10. Gates met and not met

Met: plan before data; known-answer and must-fail tests before data; raw bytes with digests; exact whole-number arithmetic; a counted list of every test; controls that should say no; a control that should say yes; the side that fixes sample size opened first.

Not met:

- No sealed data. Both files are public and one had been read for another purpose.
- The plan's timestamp is a commit on a branch its author could rewrite.
- The p-values are counts over a fixed, fully specified random sequence. They are exact fractions of that sequence. They are estimates of the true permutation probability.
- Class labels (which class is Sunday, which is the day of the Horse) rest on dating conventions that no specialist has checked. No test depends on them.
- Author and every checker are AI models of one family. No historian of Japan or Finland has seen this.
- The expectation behind P1 is the author's recollection of church law until the source check returns.

Novelty label for anything this run produces: `N0` until a mechanism-first search of prior work and a specialist say otherwise.

## Amendments

### Amendment 1 — 2026-11-29, before the verdict run

The plan as first frozen is commit `7d4d64c`, SHA-256 `3b3dcf76baeff1792b7633cd71c9d3b9bfc1336db0551fd0fcadfce84f1cb2fd`. When this amendment was written the author's code had computed no real `R` for any test.

**A. What happened**

1. *The adequacy bar was not met.* Step 2 found that P1 catches an avoided weekday reliably only when the chance of moving is 1/2 (at 1/5: 60 of 100 runs at level 1/180, 87 of 100 at level 1/20). Step 3 had asked for 1/5. The full first sensitivity run is kept as `sensitivity_first_frozen.json`.
2. *The source check on file F returned.* It found that the file's day count runs from the astronomical equinox of each year, which fell on 19, 20 or 21 March (the 2018 paper, section 2.6); that Moberg printed New Style calendar dates throughout; and that Sunday work was an offence under the Swedish code of 1734, which applied in Finland.
3. *A breach of the staged opening.* To settle the equinox question the source-checker, without being asked, counted Finnish farm-work records by weekday on the real file. Its report told the author the answer to P1 in advance: Sundays hold about 3% of farm-work records. So the author knew, before the verdict run, that P1 would fire. The author has not opened that reader's working files and knows nothing of that kind about any other test.
4. *The sensitivity step measured the wrong thing for the lunar cycle.* It moved a record one day. A lunar bin is 3.7 days wide, so a one-day move leaves the bin only about a quarter of the time.

**B. What changes**

1. *Reference day for F.* `ref(year)` becomes the Julian Day Number of the civil day, in Helsinki mean time (1 h 40 min ahead of Greenwich), that holds the mean March equinox:
   `JDE = 2451623.80984 + 365242.37404*Y + 0.05169*Y^2 - 0.00411*Y^3 - 0.00057*Y^4`, with `Y = (year - 2000) / 1000`;
   `ref(year) = floor(JDE + 100/1440 + 1/2)`.
   This is the change section 3 said would be made in this case. Helsinki is where Moberg worked and where Finnish almanacs were reckoned. The formula gives the mean equinox, which matches four known modern equinoxes to within nine minutes and can differ from the true one by up to about half an hour. In six of the 123 years (1755, 1788, 1817, 1821, 1850, 1854) it falls within 40 minutes of local midnight, so the true date may be the neighbouring day. For 1750 to 1875 the rule gives 19 March in 1788, 1792 and 1796, 21 March in 39 years and 20 March in the rest. The source-checker reached the same three counts by its own route.
2. *Both rules are run.* Because the author knew P1's answer when writing B1, every Finnish test is also run under the rule as first frozen (21 March every year) with the same seeds, and reported beside the main result. The outcome of the run is read from the amended rule. Whether the two rules agree on which tests fire is reported.
3. *Adequacy bar.* Restated as 1/2. This is written with knowledge that the real imprint is far above it, so P1 is no longer a blind test. What it still shows is that a procedure fixed in advance sees an imprint that history says is there.
4. *Sensitivity for the lunar cycle.* The planted move is four days, which always leaves the bin. Other cycles keep one day.
5. *Step 2 is re-run* under this amended plan before the verdict.

**C. What does not change**

Sections 4, 5 and 6: the cycles, the statistic, the chance model, the seeds, the list of tests, the families and the outcome rules. Nothing about file K.
