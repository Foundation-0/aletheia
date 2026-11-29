# Second implementation: the independent reader's report

An AI model of the same family as the first program's author was given a folder holding only `PLAN.md` (with Amendment 1) and the two data files, told not to open anything else, and asked to write its own program and its own hand-worked checks. It was also told not to state any result in its report, so that the coordinating session could not learn the outcome from it. Its program and checks are in `second_impl/`; `compare_implementations.py` compares its output with the first program's, exactly.

What follows the line is that reader's report, word for word, except that three file paths have been changed to where the files now sit, and its output file is stored here as `second_impl/second_results.json`. Its alternative-reading outputs were not copied into the repository; what they show is summarised in `README.md`.

---

Second implementation finished. Nothing outside the folder was read; no web search. Both input digests match the plan. No result is stated below.

Files:
- second_impl/second.py
- second_impl/second_tests.py
- second_impl/second_results.json

Alternative readings are `--alt=NAME` switches of second.py; their outputs are in the `out` folder beside it.

AMBIGUITIES (quote; chosen; other; does the other change any decision)

1. "Data rows have exactly nine tab-separated fields" with "A phase name outside the fifteen ... makes the reader refuse the file." The column-heading line has exactly nine fields and no `#`; read literally, its phase "Phase" refuses the file. Chosen: a data row also needs a whole-number running number. Other: skip the first non-comment line (same records: no), or refuse (no output).
2. "Split the years into odd years ... and even years", "a random permutation of the half's years", "at least 12 years". Chosen: years holding at least one record of the group. Other: every calendar year of the group's span, empty years being slots. YES.
3. "the output is s shifted right by 33 bits". Chosen: the state after the step. Other: before the step. YES.
4. "the bundle of the i-th year is moved into the year at position list[i]". Chosen: literally. Other: year i receives bundle list[i]. YES.
5. "Rows whose source code is 11 ... are dropped". Two K rows have an empty source code. Chosen: kept. Other: dropped. YES.
6. "whole-number" day counts: two F rows are negative. Chosen: kept. Other: dropped. No.
7. "If it is a fixed date other than 21 March ... no statistic in this plan changes." False for cycle L: bins are 3.7 days wide, so a one-day shift is not a relabelling. Tried 20 and 22 March as the first-frozen rule: observed R of the Finnish L tests changes; decisions: no.
8. Holm: the cap at 1 and the family size when a test is not run are unstated. Chosen: cap; a test not run keeps its place with p = 1. All 21 tests met the 12-year/40-record rule, so no.
9. Amendment B1 gives day counts "For 1750 to 1875" but doubtful years "of the 123 years"; section 3 says the astronomical date "moves between two neighbouring days", B1 has three. My rule reproduces every count B1 states, including the six years within 40 minutes.
10. Unspecified formats: the outcome line; K's month-and-day (read as month*100+day); p (given as n/20001 and in lowest terms; Holm likewise).
11. Your brief says 13 Finnish tests; the plan's table has 12 (P1, Q1-Q3, C1-C8). I re-ran 12.

Readings 3 and 4 differ from the chosen ones only in which pseudo-random permutations are drawn; statistically they are the same procedure.

RULES THAT DO NOT DO WHAT THE PLAN SAYS

- Lunar bins. `floor(8*age/M)` puts new moon, full moon and the quarters exactly on bin edges, so an imprint centred on new or full moon is split between two bins (in my checks solar-eclipse days fall in bins 7 and 0, lunar-eclipse days in 3 and 4). The "0.6 day against 3.7 days" argument does not cover this. It weakens Q2, Q3 and Q7; it cannot create a signal.
- Equinox rule. For 1755 the formula puts the equinox 1.2 minutes after local midnight, for 1788 2.4 minutes before: far inside its stated half-hour error. The formula is also in dynamical time, used as clock time. For those years the rule's day is not determined by its own accuracy. Tried +120 minutes (three years move) and +0 (seven move): decisions under the amended rule: no, no.
- Section 10 calls the p-values "exact fractions of that sequence". Items 3 and 4 show 20,000 rounds do not make every decision independent of arbitrary sequencing details.

DATA THE READING RULES DID NOT ANTICIPATE

- F: the nine-field heading line (item 1); two rows with negative day counts; the header declares UTF-8 but names are single-byte Latin-1 (names only).
- K: two rows, the latest years, with an empty source-code field; 425 rows holding a year, three empty fields and "-" (not data rows under the rule).
- Both files end lines with CR LF; unstripped, the last field carries the CR.
- F_act and F_sow have no record in 6 of the 123 years; K_old has records in 653 of 1,061 years, K_new in 126 of 138. This is why item 2 matters.

CHECKS, DIGESTS, TIME

- 267 checks with hand-worked or independent-fact answers: 14 Julian Day Numbers, 13 weekdays, generator outputs and rejection cases (long arithmetic done with bc), R, three tiny permutation tests (two traced round by round, one telling item 4's readings apart), Holm, outcome rules, equinox days and instants, 20 eclipses, both readers. Of 37 faults planted in a copy of second.py, 36 were caught; the other is algebraically equivalent.
- Also 42 round-by-round cross-checks against a separately written re-dating routine, 449 re-derivations of the output file, and 33 recounts of all 20,000 rounds by that routine (every test, both rules). 791 checks, all pass.
- `python3 -I -B`, `-I -O -B`, `-I -B -W error`: second.py and second_tests.py pass under each; the output file is byte-identical across the three. The 33 full recounts were run under `-I -B` only.
- SHA-256 second.py: 3da6147e371fca8a8b9034fd5eb4331f01f82945973f3b867a267076f7a0071b
- SHA-256 second_output.json: 885cb1e18480c259c5e948163cde06c0fe1dc8bbe9c7ca66ee9484eb7303d3ae
- Run time: second.py about 100 seconds; second_tests.py 9 seconds; the 33 full recounts 190 seconds on four cores.
