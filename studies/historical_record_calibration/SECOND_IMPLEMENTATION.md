# Second implementation: report

**What this is.** The report of a background reader run on 2026-11-29, saved word for word apart from two mechanical edits: local scratch paths are replaced by `<scratchpad>/` and the checkout prefix is removed from repository paths. It is the output of an AI model of the same family as the first author, not a reviewed publication.

**Brief.** Write an independent program from `PLAN.md` and `PARSING.md` alone, in a folder holding only those two files and the three data files, without opening the first implementation; report every number, every place the plan was unclear, and anything that looked like an error. Its program and output are in `second_impl/`. `compare_implementations.py` checks the two sets of numbers against each other.

---

## Second implementation of PLAN.md sections 2 to 7: report

**Outcome line from my run: `POSITIVE_CONTROL_MISSED`** (controls fire: no; C1: not reject; C2: not reject). No alternative reading I tried changes any of the six decisions or the outcome line.

Rule compliance: I did not open, list, search or read anything under <checkout>, and did not use the network. Sections 8 and 9 are not implemented.

Files (all in <scratchpad>/second_impl/):
- <scratchpad>/second_impl/second.py: the program, standard library only, ints and `fractions.Fraction` only.
- <scratchpad>/second_impl/second_tests.py: 142 hand-worked checks, all pass.
- <scratchpad>/second_impl/second_results.json: results, sha256 `a9a334bb…dce4b360`, reproduced byte for byte on a second run.

Run with `python3 -I second.py data second_results.json`.

### 1. Inputs as read

| File | Bytes | sha256 (start) | What was read |
|---|---|---|---|
| kyoto2010flower.txt | 38944 | dfb6a8f8… | 1210 rows, 801 to 2010; 785 with a value, 812 to 2010; 526 of the 651 window years have a value |
| burgundy2004.txt | 23454 | 635ca10d… | 634 rows, 1370 to 2003; 633 with a value; only 1978 has none; 531 of 531 window years have a value |
| IVI2TotalInjection_501-2000Version2.txt | 60118 | a2653cf1… | 1500 rows, 501 to 2000, each year once |

All row counts match PARSING.md.

### 2. Eruption list

- **Reference value:** Northern Hemisphere injection for 1991 = 15.05 Tg (exactly 301/20).
- **Qualifying years (23, value >= 15.05):** 529, 619, 901, 933, 1167, 1176, 1195, 1227, 1258, 1284, 1328, 1452, 1459, 1584, 1600, 1641, 1719, 1783, 1809, 1815, 1831, 1835, 1991.
- **Near misses:** the closest value below the bar is 1476 (14.85). No year other than 1991 has exactly 15.05, so ">=" versus ">" makes no difference inside the windows.
- **Dropped by the isolation rule:** 1835 (1831 lies in 1830 to 1834).

### 3. Windows and event lists

| | Burgundy | Kyoto |
|---|---|---|
| Window | 1370 to 1900, L = 531 | 1250 to 1900, L = 651 |
| V | 10: 1452, 1459, 1584, 1600, 1641, 1719, 1783, 1809, 1815, 1831 | 13: 1258, 1284, 1328, then the same ten |
| A | 26: 1385, 1405, 1424, 1444, 1464, 1484, 1504, 1524, 1544, 1563, 1583, 1603, 1623, 1643, 1663, 1683, 1702, 1722, 1742, 1762, 1782, 1802, 1822, 1841, 1861, 1881 | 32: 1266, 1285, 1305, 1325, 1345, 1365, then the same 26 |
| S | 10: 1442, 1449, 1574, 1590, 1631, 1709, 1773, 1799, 1805, 1821 | 12: 1274, 1318, then the same ten |

- The known answers 1583, 1603 and 1623 are in A.
- The conjunction instant closest to a year boundary is 1841.9971, so the floor is not fragile there, though a float implementation should still be checked.

### 4. Results

T is in **days** for every test. Burgundy is computed in whole tenths of a day and divided by 10; Kyoto file values are whole days. Shift range is s = 3 to L−3 inclusive: 526 shifts tried for Burgundy, 646 for Kyoto.

| Test | Record, events | In list | Valid | T (days) | Shifts counted | T_s >= T | T_s <= T | p_later | p_earlier | p_two_sided |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 | Burgundy, V | 10 | 10 | 851/250 (3.404) | 526 | 43 | 483 | 44/527 | 484/527 | 88/527 |
| C2 | Kyoto, V | 13 | 11 | 391/220 (1.777273) | 640 | 116 | 524 | 117/641 | 525/641 | 234/641 |
| N1 | Burgundy, A | 26 | 26 | −623/260 (−2.396154) | 526 | 483 | 43 | 484/527 | 44/527 | 88/527 |
| N2 | Kyoto, A | 32 | 29 | −181/870 (−0.208046) | 646 | 399 | 247 | 400/647 | 248/647 | 496/647 |
| N3 | Burgundy, S | 10 | 10 | −3327/1000 (−3.327) | 526 | 471 | 55 | 472/527 | 56/527 | 112/527 |
| N4 | Kyoto, S | 12 | 10 | 409/600 (0.681667) | 616 | 248 | 368 | 249/617 | 369/617 | 498/617 |

| Test | p-value used | Holm-adjusted | At most 1/20? |
|---|---|---|---|
| C1 | p_later = 44/527 (0.083491) | 88/527 (0.166983) | no |
| C2 | p_two_sided = 234/641 (0.365055) | 234/641 | no |
| N1 | p_two_sided = 88/527 | 352/527 (0.667932) | no |
| N2 | p_two_sided = 496/647 | 1 | no |
| N3 | p_two_sided = 112/527 | 352/527 | no |
| N4 | p_two_sided = 498/617 | 1 | no |

- **Family sizes:** confirmatory 2, control 4; all six tests ran.
- **Ties:** no shift has T_s exactly equal to T_observed in any test (the two counts add up to the shifts counted), so tie handling does not affect these numbers.
- **C1 and N1 mirror each other (43/483 and 483/43).** I checked this with a separately written brute-force calculation, which reproduced all six tests exactly; it is a coincidence in the data.

**Event years not valid at shift 0** (all are inside the window; none fails the window rule):
- C2: 1258 (two before-values), 1328 (no response value).
- N2: 1266, 1305, 1345 (two before-values each).
- N4: 1274 (two before-values, no response value), 1709 (no response value).

**Shifts not counted** (fewer than 8 valid years):
- C2, 6 shifts: 68, 69, 114, 117, 118, 131.
- N4, 30 shifts: 72, 78, 79, 102, 119, 123–130, 135, 141, 156–158, 183, 187, 190, 222, 248, 298, 299, 418, 597–599, 604.

**D(t) per valid event, in days**, for comparing term by term:
- C1: 1452 −67/10; 1459 5/2; 1584 11/5; 1600 66/5; 1641 98/5; 1719 −149/20; 1783 −27/5; 1809 333/50; 1815 969/100; 1831 −13/50.
- C2: 1284 13/2; 1452 5; 1459 37/10; 1584 5/2; 1600 −42/5; 1641 35/4; 1719 −1/2; 1783 33/10; 1809 0; 1815 −7/2; 1831 11/5.
- N3: 1442 −61/10; 1449 −59/5; 1574 2/5; 1590 −57/5; 1631 −32/5; 1709 5; 1773 −71/20; 1799 501/100; 1805 989/100; 1821 −358/25.
- N4: 1318 47/4; 1442 34/5; 1449 −9/2; 1574 0; 1590 −47/5; 1631 −13/3; 1773 −7/2; 1799 −7/5; 1805 57/5; 1821 0.
- N1 and N2 are in the JSON.

I checked C1 1815, C1 1452, C2 1284 and C2 1809 by hand against the raw file rows.

### 5. Readings I chose on the points you flagged

- **Inside the window.** "every year referred to must lie inside the window." I read this strictly: if any of t−5 to t−1 or the response years is outside the window, t is not valid. Valid t is therefore 1375 to 1899 for Burgundy and 1255 to 1898 for Kyoto. Kyoto values before 1250 and Burgundy 1901 are never used.
- **Wrap-around.** Position = year minus first window year; a slid event sits at (position + s) mod L. The record is never moved. An event landing in the first five positions or the last one (Burgundy) or last two (Kyoto) is simply not valid at that shift.
- **Shift range.** s = 3, 4, …, L−3, both ends included. Since −s ≡ L−s, the set is symmetric and slide direction cannot matter.
- **Ties.** Exact fraction comparison; a tie counts in both the ">=" and "<=" counts.
- **Isolation.** For V: any other qualifying year in t−5 to t−1, looking at the whole 501 to 2000 table. For S, with s = kept year − 10: any qualifying year in s−5 to s+2 inclusive, whole table.
- **Holm with equal p-values.** Sort ascending, multiply the i-th of m by (m−i+1), cap at 1, take the running maximum. Equal p-values always get equal adjusted values. No two p-values are equal within a family here.

### 6. Ambiguous or silent places, with both readings computed

Each row below is against the main run. Decisions and outcome are unchanged in every one.

| Reading | What changes |
|---|---|
| (a) A shifted list counts with at least 1 valid year, not 8 | C2: 646 counted, 117 / 529, p_two 236/647. N4: 646 counted, 254 / 392, p_two 510/647. Others same. |
| (b) Only events valid at shift 0 are slid | C2: 547 counted, 115 / 432, p_two 58/137. N2: 397 / 249, p_two 500/647. N4: 417 counted, 161 / 256, p_two 162/209. Burgundy tests same. |
| (c) Out-of-window years treated as missing | C2: 641 counted, 116 / 525, p_two 39/107. N1: 484 / 42, p_two 86/527, Holm 344/527. N3: 472 / 54, p_two 110/527, Holm 344/527. N4: 619 counted, 248 / 371, p_two 249/310. C1, N2 same. |
| (c′) File values outside the window used (contradicts the plan; diagnostic) | C2: 644 counted, 115 / 529, p_two 232/645. N2: 394 / 252. N3: 472 / 54. N4: 624 counted, 245 / 379. C1, N1 same. |
| (d) Shifts 3 to L−4 (off-by-one; diagnostic, not a reading) | C1: 525 counted, 43 / 482, p_later 22/263, Holm 44/263. C2: 639, 116 / 523, 117/320. N1: 482 / 43, 44/263. N2: 645, 398 / 247. N3: 470 / 55. N4: 615, 248 / 367. |
| (e) S built from isolated years regardless of window | Identical; no qualifying year lies in 1901 to 1910. |

The sentences behind these:
- **(a) and (b):** "move every event year by s positions… and recompute T with the same validity rules… A shift whose T cannot be computed is not counted." The plan does not say whether "cannot be computed" means fewer than 8 valid years or none, nor whether "every event year" includes list years that are invalid at shift 0. I took 8, and the whole list.
- **(c):** the window sentence quoted in section 5.
- **"the window" in section 3.** "An eruption year is kept if it lies in the window…" There are two windows. I built V, A and S per record.
- **"it" in the S rule.** "…if it lies in the window and no qualifying year lies from five years before it to two years after it." I read "it" as the shifted year; reading it as the eruption year would exclude every year.
- **C2 direction.** The plan does not say how reject-later versus reject-earlier is decided. I would use the sign of T, cross-checked against the smaller one-sided p. It was not needed.

### 7. PARSING.md versus the files

No contradiction found. Silent points, and what I did:
- **Burgundy:** four blank lines sit between the 2003 row and "2. Summer Temperature". I skip blank lines.
- **Eruptions:** one blank line follows the "Year     NH" header, and rows carry trailing spaces. I skip blanks and split on whitespace. Eleven rows carry `***`; all NH values have exactly two decimals.
- **Kyoto:** all 1346 lines end in CR LF, and every data row has five tab fields. Missing years have fields 2 to 4 empty and "-" in field 5.
- **Extra strictness of mine:** years must be consecutive in the Kyoto and Burgundy tables, and Burgundy values must have exactly one decimal. Both held.

### 8. Things in the plan that look like errors or loose ends

- **The isolation rule does not fully do what its stated reason says.** Section 3: "no other qualifying year lies in the five years before it (so its 'before' years are not already depressed by another eruption)". A qualifying year at t−6 is allowed, yet its response year falls inside t−5 to t−1. The same gap exists in the S rule (s−5 to s+2). Instances in the real lists:
  - V 1815: 1809 is at t−6. Its Burgundy response year 1810 and Kyoto response years 1810 and 1811 are before-years of 1815.
  - V 1459: 1452 is at t−7. Kyoto response year 1454 is a before-year.
  - S 1590: 1584 is at s−6.
  - S 1821: 1815 is at s−6, so 1816 is a before-year. N3's largest term is D(1821) = −358/25 days.
- **Smallest reachable p-values.** Section 6 says "about 1/640 for Kyoto, about 1/520 for Burgundy". By my counts the one-sided minimum is 1/527 for all Burgundy tests, and 1/641 (C2), 1/647 (N2), 1/617 (N4) for Kyoto. The five two-sided tests can reach only twice that. All still reach their Holm level.
- **Symbol reuse.** `S` is both the shifted-eruption list and the number of shifts counted; `T` is both Julian centuries and the mean shift. No numerical effect.
- **Conjunction constants.** They are internally consistent: 15.74092177 and 1812.78877033 are exactly the differences of the printed longitude constants. I could not check them against the JPL table without the network.

### 9. How the program was tested before the real run

142 checks whose expected values were worked out by hand (derivations are in comments), covering:
- conjunction years for k = −21, −20, −19, 0, 1, plus a negative-floor case;
- Holm on two, three and four p-values, including ties, the cap at 1, the running maximum, and the 1/20 boundary;
- D(t) on a tiny linear record, including missing values and window edges;
- wrap-around positions;
- a flat 440-year record with a planted shift at 11 events, for both response patterns and both signs (expected T = d, 435 shifts, 10 at or above, p_later 11/436);
- an all-ties flat record;
- the 8-valid and 400-shift thresholds at their boundaries;
- a made-up eruption table exercising s−6, s−5, s+2, s+3 and out-of-window exclusion;
- the three file readers, including refusals;
- all 24 outcome-table combinations;
- an end-to-end made-up case with hand-derived p-values and Holm values.

Eighteen deliberately broken copies of the program (off-by-one shift bounds, strict versus non-strict ties, wrong modulus, wrong Holm multiplier, and so on) were each caught by these checks; a nineteenth, for the floor rule, did not compile, though the negative-floor check covers it.
