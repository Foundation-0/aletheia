# Can a human-kept record see a known physical event? A calibration run

**Outcome, by the plan's own table: `POSITIVE_CONTROL_MISSED`.** The procedure did not see patterns where none should be. It also failed to detect, at its pre-set level, the one effect that physics says should be there. A procedure that misses its positive control cannot be read as showing absence anywhere else, so the question this run was built to open, whether Kyoto cherry-blossom dates shift after large eruptions, stays open.

Novelty: `N0`. Nothing here is new knowledge about volcanoes, grapes or cherry trees. What the run produced is a tested procedure, a measured limit on what it can see, and one planning lesson.

Written by an AI model in one session on 2026-11-29. No person has reviewed it.

## What was asked

Before using old records to learn anything new, we wanted a procedure known to say "yes" when the answer is yes and "no" when it is no. `PLAN.md` fixed three kinds of case before any data was opened:

| Case | Record | Events | Expected |
|---|---|---|---|
| Should be yes | Burgundy grape-harvest dates, 1370–1900 | Large eruptions dated from sulfate in polar ice | Later harvests: eruptions cool European summers and grapes ripen late in a cool summer |
| Not known | Kyoto cherry full-flowering dates, 1250–1900 | The same eruptions | No expectation |
| Should be no | Both records | Jupiter–Saturn conjunction years, which medieval astrologers used to forecast weather and harvests | Nothing |
| Should be no | Both records | The eruption years moved ten years earlier | Nothing |

The measured quantity is simple: for each event year, the mean of the record in the response years minus its mean in the five years before. Chance is judged by sliding the whole event list along the untouched record, every possible position, and asking how often a slid list gives a shift at least as large. That keeps the record's slow drift and the eruptions' clustering intact, which a shuffle would destroy.

## What happened

An eruption qualified if its Northern Hemisphere sulfate injection was at least that of Pinatubo in 1991 (15.05 million tonnes in the same table). That rule, fixed in advance, yielded far fewer events than the plan had assumed.

| Test | Record × events | Valid events | Mean shift (days) | p used | After Holm | Meets 1/20? |
|---|---|---|---|---|---|---|
| C1 | Burgundy × eruptions | 10 | +3.40 (later) | 44/527 ≈ 0.083, one-sided | 88/527 ≈ 0.167 | no |
| C2 | Kyoto × eruptions | 11 | +1.78 (later) | 234/641 ≈ 0.365 | 0.365 | no |
| N1 | Burgundy × conjunctions | 26 | −2.40 | 88/527 ≈ 0.167 | 0.668 | no |
| N2 | Kyoto × conjunctions | 29 | −0.21 | 496/647 ≈ 0.767 | 1 | no |
| N3 | Burgundy × shifted eruptions | 10 | −3.33 | 112/527 ≈ 0.213 | 0.668 | no |
| N4 | Kyoto × shifted eruptions | 10 | +0.68 | 498/617 ≈ 0.807 | 1 | no |

All p-values are exact fractions. The full numbers, including the shift after each individual eruption, are in `results.json`.

Reading the table with the plan's outcome rules:

- **No control fired.** Conjunction dates and shifted eruption dates showed nothing in either record.
- **The positive control was missed.** Burgundy harvests were 3.4 days later on average after the ten qualifying eruptions, the direction expected, but 43 of 526 slid lists did as well or better.
- **Kyoto is therefore uninterpretable.** Its 1.8-day shift could be nothing or could be a real effect too small for this test.

After the eruption of 1600 the Burgundy harvest was 13 days later than the five years before; after 1641, 20 days; after 1815, 10 days. After 1452, 1719 and 1783 it was 5 to 7.5 days *earlier*. Ten events with that spread cannot pin down a mean of three days.

## What the procedure could have seen

After the verdict, the plan's sensitivity estimate planted shifts of known size into the real records at random non-eruption years and counted how often the test caught them.

| Planted shift | Burgundy, 10 events: caught | Kyoto, 11 events: caught |
|---|---|---|
| 3 days | 50 of 200 | 35 of 163 |
| 4 days | 70 of 200 | 63 of 163 |
| 6 days | 125 of 200 | 132 of 163 |
| 8 days | 168 of 200 | 157 of 163 |
| 10 days | 190 of 200 | 162 of 163 |

By the plan's rule (at least 160 of 200 lists) the smallest reliably detectable shift is **8 days for Burgundy and 10 days for Kyoto**. For Kyoto the rule is harsher than it looks: 37 of the 200 random lists could not be run at all because of gaps in the record, and the plan counts those as misses. Of the 163 that ran, an 8-day shift was caught 157 times.

So if the true effect on Burgundy harvests is about the 3.4 days observed, this test had roughly a one-in-four to one-in-three chance of detecting it. The positive control was never a fair one.

## The planning error, stated plainly

The plan's pre-data sensitivity check planted a 4-day shift at **25** events and found it 254 times in 300. The plan's author guessed that the Pinatubo-sized threshold would yield twenty to thirty events in the window. It yielded ten for Burgundy and eleven valid for Kyoto. The plan also said in writing that C1 "is therefore expected to reject". It did not.

The error could have been caught without touching the outcome: the eruption table alone fixes the number of events. Opening that table first, counting, recomputing sensitivity, and only then opening the two records would have shown the test was underpowered while the plan could still be amended. That is now rule H6 in `spec/proposals/HISTORICAL_SOURCES.md`.

Nothing was adjusted after the verdict. Lowering the threshold to gather more events and re-testing the same two records would be choosing the analysis after seeing the result. A repeat needs a new frozen plan and records not yet looked at.

## What held, independent of the outcome

Before any data was opened, `calibrate.py` ran the procedure on made-up records with known answers:

- **False alarms.** With nothing planted, across 18 settings (weak to strong year-to-year persistence, with and without gaps, events random, periodic or clustered), the test fired 7 to 23 times in 300 at a stated rate of 15 in 300. All within the bound fixed in advance (at most 26).
- **A weak test was caught.** A test of the common form, comparing event years with all other years and judging the gap against independent random draws, fired **46 times in 300** on slowly drifting records with clustered events and nothing planted. The sliding test fired 18 times on the same 300 records. A published result of this kind that rests on a two-sample comparison across years deserves a second look with a test that respects persistence. This run does not show any particular published result to be wrong.

## Second implementation

A second program was written from `PLAN.md` and `PARSING.md` alone, by a reader working in a folder that held only those two files and the data, and told not to open the first program. Its code, its 142 hand-worked checks and its output are in `second_impl/`; its full report is `SECOND_IMPLEMENTATION.md`.

**The two programs agree exactly on every number that enters a decision**: the threshold, the 23 qualifying years, and for all six tests the event years, the valid events, the mean shift as an exact fraction, the count of slid lists on each side of the observed value, all p-values, the Holm adjustment, and the outcome line. `compare_implementations.py` checks this field by field, confirms the second program imports nothing from the first and shares no file with it, and fails if one digit is changed.

The second reader also tried five other reasonable readings of sentences in the plan that turned out to be unclear (for example, whether a slid list with fewer than eight usable years is skipped). None changes any decision or the outcome.

**Flaws in the plan that the second reader found.** These are recorded, not repaired; repairing them after the verdict would be choosing the analysis after seeing the result.

- *The rule for keeping eruptions apart does not do what the plan says it is for.* The plan drops an eruption year if another qualifying year lies in the five years before it, "so its 'before' years are not already depressed by another eruption". But an eruption six years earlier is allowed, and its response year then falls inside the five "before" years. This happens for 1815 (the eruption of 1809 puts its response year 1810 into 1815's baseline), which works against detecting an effect. It also happens in a control: the shifted-date year 1821 has 1816, the year after the 1815 eruption, in its baseline, and that single term (−14.3 days) is the largest in control N3. The control still did not fire.
- *The smallest reachable p-values in section 6 are stated loosely.* The exact one-sided minimum is 1/527 for Burgundy and 1/617 to 1/647 for Kyoto, and a two-sided test can reach only twice that. Every test can still reach its level.
- *Two letters are each used for two things* (`S` for a list and a count, `T` for a time and a statistic). No numerical effect.

Both programs were written by models of one family. Agreement between them rules out a coding slip in either. It does not rule out a mistake both would make in reading the plan the same way.

## How to reproduce

Python 3 standard library only. From this folder:

```bash
python3 -I -B test_sea.py && python3 -I -B test_parse.py   # known-answer and must-fail tests
python3 -I -B calibrate.py                                  # made-up-record suite (about 25 s); exit 0
python3 -I -B fetch.py                                      # downloads the three files and checks them against manifest.json
python3 -I -B run_verdict.py --recheck                      # regenerates results.json byte for byte, checks the ledger chain
python3 -I -B compare_implementations.py                    # the two programs agree, exactly
```

The tests give the same output under `python3 -I -B`, `-I -O -B` and `-I -B -W error`. The raw data files are not committed; `manifest.json` holds their addresses, sizes and SHA-256 digests. They are downloaded to a folder outside the repository (the environment variable `HRC_DATA_DIR`, or a folder under the system temporary directory), because one of them has Windows line endings, which this repository's own hygiene check refuses anywhere in its tree.

## Files

| File | Role |
|---|---|
| `PLAN.md` | The frozen plan. First committed in `efce651`, pushed before the data was fetched. SHA-256 `a3d3a352…f3c6a9c` |
| `PARSING.md` | How the three files are read; written after fetching, before the verdict |
| `sea.py` | The test: integers and exact fractions only, no randomness |
| `calibrate.py` | Known-answer suite on made-up records |
| `parse.py`, `fetch.py` | Strict readers; fetch with manifest |
| `run_verdict.py` | The one verdict run, the sensitivity estimate, the recheck |
| `results.json`, `ledger.jsonl`, `manifest.json` | Outputs: results, hash-chained run log (one parse check, one verdict), input digests |
| `test_sea.py`, `test_parse.py` | Tests with no `assert` statements |
| `second_impl/`, `SECOND_IMPLEMENTATION.md` | The independently written program, its checks, its output, and its report |
| `compare_implementations.py` | Field-by-field exact comparison of the two programs' results |

## Checks on the checks

- `aletheia audit-check --safety-scan --strict-unseeded` on the committed files: pass.
- `aletheia mutate` (remove or shift each guard, expect a test to fail): on the first run 23 of 29 changes to `sea.py` and 17 of 25 to `parse.py` were caught. The uncaught ones were guards no test defended. Tests were added, and one redundant guard in `parse.py` was removed; now 29 of 29 and 23 of 23. `results.json` regenerates byte for byte after those changes.
- `calibrate.py`, `run_verdict.py`, `fetch.py` and `compare_implementations.py` were not mutation-tested. `compare_implementations.py` has one tamper control: changing one count in a copy of the second result makes it fail.

**Changed after the verdict run** (commit `956f7bf`), none of it touching a rule of the plan, and `results.json` regenerates byte for byte after each: tests added for undefended guards; one redundant guard removed from `parse.py`; the data folder moved outside the repository tree.

## Limits

- One eruption list, built on ice-core dating from 2008 that later work revised; this is why the window starts at 1250. One record per region.
- The files are long public. There was no sealed holdout. The plan's timestamp is a commit on a branch its author could rewrite.
- The author knew in general terms what these records contain (`PLAN.md` section 10).
- When this was first written no search of prior work on Kyoto blossom dates and eruptions had been done. One was made later the same day (`../historical_sources/evidence/prior_art_calendar_imprint_and_three_owed_checks.md`, question D). It found no such test on the Kyoto dates. For grape-harvest dates it found one: Meier and others (2007) report significantly later Swiss harvests one to two years after large tropical eruptions, which is the direction seen here. The search read that paper's abstract only. The label stays `N0`.
- The second implementation was written by a model of the same family as the first.
