# Frozen plan: can a human-kept record see a known physical event?

**Status:** frozen before any data file was opened. Written 2026-11-29. The commit that first holds this file, pushed to the remote before the data was fetched, is the timestamp. Later changes go in a dated "Amendments" section at the end and quote the text they replace.

**Applies:** `spec/LAWS_AND_GATES.md` (Gate 8, Own-Terms-First) and, as far as one session allows, the twelve gates of the not-yet-adopted `spec/proposals/EMPIRICAL_CLAIMS.md`. Section 11 lists which of those gates this study does and does not meet.

## 1. What is being asked, and why this way

The wider question is whether old bodies of knowledge hold information that present-day science lacks. Before trusting any answer to that, we need a measuring procedure that is known to say "yes" when the answer is yes and "no" when it is no. This plan tests such a procedure on three kinds of case at once:

- a case where physics says the answer should be **yes**: large volcanic eruptions cool European summers, and grapes ripen later in a cool summer, so six centuries of recorded Burgundy grape-harvest dates should show later harvests after large eruptions;
- a case where the answer is **not known to us**: whether twelve centuries of recorded Kyoto cherry-blossom dates shift after large eruptions;
- cases where the answer should be **no**: the same two records tested against (a) the dates of Jupiter-Saturn conjunctions, which medieval astrologers in several traditions used to forecast weather and harvests, and (b) the eruption dates moved ten years early.

The eruption dates come from sulfate in polar ice. The records were kept by people who knew nothing about ice cores. So the "yes" case uses the old record as data and a present-day instrument as the clock, and the "no" case gives a historical body of predictive knowledge the same test on its own claimed ground.

## 2. Inputs

Three text files from the NOAA World Data Service for Paleoclimatology, fetched once, with URL, date, byte size and SHA-256 written to `manifest.json`:

| Key | URL | What is used |
|---|---|---|
| `K` | `https://www.ncei.noaa.gov/pub/data/paleo/historical/phenology/japan/kyoto2010flower.txt` | For each year: the observed full-flowering date of cherry trees in Kyoto as a day of the year. Larger means later. Years with no observation are missing. |
| `B` | `https://www.ncei.noaa.gov/pub/data/paleo/historical/france/burgundy2004.txt` | For each year: the recorded grape-harvest date in Burgundy, in the file's own day count. Larger means later. Use the recorded date, not any temperature computed from it. |
| `E` | `https://www.ncei.noaa.gov/pub/data/paleo/climate_forcing/volcanic_aerosols/gao2008ivi2/IVI2TotalInjection_501-2000Version2.txt` | For each listed year: the Northern Hemisphere stratospheric sulfate injection. |

Numbers are read as exact integers or exact decimals. No floating point is used anywhere on the path from these bytes to a verdict. If a record's values carry decimals, all its values are multiplied by the same power of ten so that they become integers; this changes no comparison.

How each file's columns and missing-value marks are read is a parsing matter. It is written down in `PARSING.md` after the files are fetched and before the verdict run, and it may not change any rule in sections 3 to 7.

## 3. Windows and event lists

**Windows.** Kyoto: years 1250 to 1900 inclusive. Burgundy: from the later of 1250 and the first year with a value in the file, to 1900 inclusive. Reason for 1250: ice-core eruption dates in chronologies made before 2015 can be several years off in earlier centuries, and this test needs dates good to about a year. Reason for 1900: both records change character in the industrial era.

**Eruption years (`V`).** In file `E`, find the Northern Hemisphere injection listed for the year 1991 (the Pinatubo eruption, the largest observed with modern instruments). A year *qualifies* if its Northern Hemisphere injection is at least that value. If `E` has no positive value for 1991, stop and amend. An eruption year is *kept* if it lies in the window and no other qualifying year lies in the five years before it (so its "before" years are not already depressed by another eruption). Qualifying years outside the window still count for this exclusion.

**Conjunction years (`A`).** A mean conjunction is an instant when the mean longitudes of Jupiter and Saturn are equal. With `T` in Julian centuries from J2000.0, mean longitudes are `34.33479152 + 3034.90371757 T` (Jupiter) and `50.07571329 + 1222.11494724 T` (Saturn), in degrees (JPL, "Approximate Positions of the Planets", Table 2a). Conjunctions are at `T_k = (15.74092177 + 360 k) / 1812.78877033` for integer `k`. The conjunction year is `floor(2000 + 100 T_k)`. `A` is every such year in the window. Known answers: the list must contain 1583, 1603 and 1623.

**Shifted-eruption years (`S`).** Every kept eruption year minus 10, if it lies in the window and no qualifying year lies from five years before it to two years after it.

## 4. The measured quantity

For a record and a year `t`:

- *after* = the mean of the record's values in the response years. Burgundy: `t` and `t+1` (the harvest is in autumn, so an eruption can affect the same year). Kyoto: `t+1` and `t+2` (the blossom is in spring, usually before or just after an eruption of the same year). At least one value must exist.
- *before* = the mean of the record's values in `t-5 … t-1`. At least three must exist.
- every year referred to must lie inside the window.

If these hold, `D(t) = after − before`, in days. Otherwise `t` is not valid for that record.

For an event list, `T` = the mean of `D(t)` over its valid years. At least 8 valid years are required; otherwise the test is **not run**. `T > 0` means later than the preceding five years.

Each record uses its own response years for all of its tests, including the controls.

## 5. How chance is judged

A record like this drifts slowly, and eruptions come in clusters, so two things that have nothing to do with each other can line up by accident much more often than a textbook test assumes. To judge chance without assuming independence between years, the record is left untouched and the whole event list is slid along it.

Number the window's years `0 … L−1`. For each shift `s` from 3 to `L−3`, move every event year by `s` positions, wrapping around the end of the window, and recompute `T` with the same validity rules (the record itself is never wrapped). A shift whose `T` cannot be computed is not counted. If fewer than 400 shifts are counted, the test is **not run**.

With `S` shifts counted:

- `p_later = (1 + number of shifts with T_s ≥ T_observed) / (1 + S)`
- `p_earlier = (1 + number of shifts with T_s ≤ T_observed) / (1 + S)`
- `p_two_sided = min(1, 2 · min(p_later, p_earlier))`

All of these are exact fractions. Every shift is used, so there are no random draws and no seeds in the verdict. Sliding keeps the spacing between events and all of the record's year-to-year persistence, which is what a shuffle would destroy.

## 6. Tests

| Name | Record | Events | Direction | Family |
|---|---|---|---|---|
| `C1` | Burgundy | `V` | later only (`p_later`) | confirmatory |
| `C2` | Kyoto | `V` | either (`p_two_sided`) | confirmatory |
| `N1` | Burgundy | `A` | either | control |
| `N2` | Kyoto | `A` | either | control |
| `N3` | Burgundy | `S` | either | control |
| `N4` | Kyoto | `S` | either | control |

Within each family the p-values are adjusted by the Holm step-down method over the tests that were run. A test *rejects*, and a control *fires*, when its adjusted p-value is at most 1/20. Smallest reachable p-value: about 1/640 for Kyoto, about 1/520 for Burgundy, so every test can reach its level.

## 7. Outcome table

`controls_fire` is yes if any of `N1 … N4` fires. `C1` is one of reject, not reject, not run. `C2` is one of reject-later, reject-earlier, not reject, not run. That is 2 × 3 × 4 = 24 combinations; each maps to exactly one line.

| controls fire | C1 | C2 | Outcome |
|---|---|---|---|
| yes | any | any | `INSTRUMENT_UNSAFE` — the procedure saw something where nothing should be; no other result here is to be believed until that is explained |
| no | not run | any | `POSITIVE_CONTROL_NOT_RUN` |
| no | not reject | any | `POSITIVE_CONTROL_MISSED` — the procedure failed to see what should be there; a null on Kyoto then means nothing |
| no | reject | reject-later | `CALIBRATED__KYOTO_LATER_AFTER_ERUPTIONS` |
| no | reject | reject-earlier | `CALIBRATED__KYOTO_EARLIER_AFTER_ERUPTIONS` |
| no | reject | not reject | `CALIBRATED__KYOTO_NO_DETECTED_SHIFT` — reported together with the smallest shift the procedure would have caught (section 8) |
| no | reject | not run | `CALIBRATED__KYOTO_NOT_RUN` |

Whatever the outcome, it is a statement about these two records, this eruption list and this procedure. It is not a statement about historical knowledge in general.

## 8. What the procedure could have seen (run on the real records, after the verdict)

For each record: draw 200 random event lists (seed `20261129` for Burgundy, `20261130` for Kyoto) with as many years as that record had valid eruption years, each drawn from window years that have no qualifying eruption from five years before to two years after, and more than five years apart from each other. For each list and each `d` in 1, 2, 3, 4, 5, 6, 8, 10 days, add `d` to the record at the list's response years and run the section-5 test. Count how often the test's own decision rule at the first Holm step (adjusted level 1/40; `p_later` for Burgundy, `p_two_sided` for Kyoto) is met. The *smallest reliably detectable shift* is the smallest `d` with at least 160 of 200. This number is reported next to any "not reject".

## 9. Known-answer tests before data (`calibrate.py`)

Run on made-up records before any real file is opened; the suite must exit 0.

- **False alarms.** 18 settings (year-to-year persistence 0, 0.6, 0.9; no gaps or heavy gaps; events random, every 20 years, or clustered), 300 made-up records each, with a slow 240-year wave and a trend added, values rounded to whole days. With no planted effect, the two-sided test at level 1/20 may fire at most 26 times in 300 in every setting.
- **Sensitivity.** With a 4-day shift planted in the response years (persistence 0.6, no gaps, 25 random events), the one-sided test at level 1/40 must find it at least 240 times in 300.
- **A weak test must be caught.** A test that compares event years with all other years and judges the gap against independent random draws must fire more than 26 times in 300 on slowly drifting records with clustered events, where nothing is planted. This is the form of test most often used for such questions, and the suite has to be able to tell it from a sound one.

Result before freezing: all bounds held on the first run (false alarms 7 to 23 of 300 across the 18 settings; planted shift found 254 of 300; the weak test fired 46 of 300 where the sliding test fired 18).

## 10. What the planner already knew

The plan was written by an AI model that has read about these records in its training data. It recalls that the 1816 Burgundy harvest was very late, and that large eruptions cool European summers. `C1` is therefore expected to reject; it is a positive control, not a discovery. It does not recall a published result for Kyoto blossom dates against an eruption list, and has no expectation for `C2`. It had not opened any of the three files when this plan was frozen; it had only confirmed that they exist and their sizes.

## 11. Which gates of the empirical proposal are met

| Gate | Met? | Note |
|---|---|---|
| 1 Plan before data | partly | Frozen and pushed before fetching. The remote is one the authors can rewrite, so this is weaker than an outside timestamp. |
| 2 Known-answer tests before data | yes | Section 9. |
| 3 Bytes, not summaries | yes | `manifest.json`; every reported number is regenerated from the fetched bytes. Raw files are not committed. |
| 4 Sealed holdout | no | All three files are long public. There is one logged verdict run, nothing more. |
| 5 Exact error accounting | yes | Exact fractions, every shift used, Holm over each whole family, smallest reachable p-values stated. |
| 6 Controls on the real data | yes | Destroying control `S`, placebo `A`, injection test of section 8. |
| 7 Second implementation | intended | A second program written from this text alone by a reader who has not seen `sea.py`. Reported in `README.md` whether it agreed. |
| 8 Independent data | no | One eruption list, one record per region. Named as the first follow-up. |
| 9 Mutation of safeguards | partly | Must-fail unit tests for the guards in `sea.py`; no full mutation run is claimed unless one is reported. |
| 10 Full run ledger | yes | `ledger.jsonl`, hash-chained. It counts only runs made through `run_verdict.py`. |

Novelty label by default: `N0`. Seeing volcanic cooling in European harvest dates is known. Any label above `N0` for the Kyoto result needs a full-text search of prior work first, done after the verdict and reported separately.

## Amendments

None.
