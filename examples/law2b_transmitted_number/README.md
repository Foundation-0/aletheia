# Law 2b on a Transmitted Number (1-Second Exact Demo)

> **Parent framework:** [The Aletheia Method](../../README.md) · [Canonical Laws & Gates](../../spec/LAWS_AND_GATES.md) · [Domain pack: History of Science & Transmitted Sources](../../domains/history-of-science-and-transmitted-sources.md)

A number handed down in an old text disagrees with the number computed today. This demo runs Law 2b on that situation end to end: one mismatch that a declared transformation explains and the gate admits, and one that a transformation fits and the gate refuses.

```bash
python3 -I -O -B -W error examples/law2b_transmitted_number/run_demo.py
python3 -I -O -B -W error examples/law2b_transmitted_number/run_demo.py --json
```

Pure Python 3 standard library, whole numbers and exact fractions, no floats, no bare `assert`. The output is identical under `-I -B`, `-I -O -B` and `-I -B -W error`. It runs in under a second.

## What it shows

| Stage | What happens |
|---|---|
| 1 | **The mismatch is real (`G0`).** Liu Hui (263 CE) states the squared side of the inscribed 12-gon as 267,949,193,445 square *hu*. The true value, cut off, is 267,949,192,431. |
| 2 | **The family is declared first.** His own doubling step under 12 conventions for keeping remainders: the long leg kept to 0 to 5 decimal places of a *hu*, remainders cut off or rounded. Two free choices. |
| 3 | **Calibrate on one figure, test on the rest (`G2`).** Four conventions fit the first figure. One of them reproduces all five figures that follow. No other convention matches even one. |
| 4 | **The search can fail (`G1`).** The same search is run on 12 tables that should not fit: each held-out figure moved by one unit in its last place, and the true values cut off or rounded. It fits none. |
| 5 | **The measured record goes to the gate.** `certify_transformational_steelman` returns `CERTIFIED_TRANSFORMED_EXACT`. |
| 6 | **A fit that must be refused.** A note in Shen Kuo's Go-board count (1088) says "ten thousand" is written 52 times where 43 fits. A board of 21 lines instead of 19 gives exactly 52. That is one number explained by one free choice, and the same freedom reaches 9 of the 50 nearest other counts. The gate refuses it twice over: `G1_NULL_FALSE_PASS_EXCEEDED` as measured, and `G2_DOF_EXCEEDS_CONSTRAINTS` even if the nulls had been clean. |
| 7 | **Must-fail controls.** Seven broken records and inputs, each refused with the code shown. |

## What is counted as a constraint

Three, not five. Two of the five held-out figures are quarters of a figure already counted, so they are targets the transformation must reproduce but not independent constraints. The record declares 2 free choices against 3 constraints.

## Scope and limits

- **Oracle class:** `exact` for the arithmetic. The transmitted figures are an `anchor`: typed in from the sources below, not checked by the demo.
- **What the gate checks.** That the record is well formed and its counts satisfy the guards. Every count is computed by the demo; the gate does not recompute them.
- **Novelty `N0`.** That Liu Hui's figures carry the mark of his rounding is not claimed as new. No prior-art search was made for this specific replay.
- **The null panel is small** (12 tables) and built from one kind of alteration. It shows the search is able to fail; it does not estimate a false-positive rate for other kinds of corruption.
- **Shen Kuo's 52** is in a small-print note that carries the variant reading 43 and later says "43 multiplications"; the main text reads 43. The text itself rules the 21-line board out. The demo uses it only as a fit that should not be believed.

## Sources for the transmitted figures

Read on 3 December 2026 for the study this demo is taken from, `Foundation-0/hist0ria` (`excavations/transformed-fits`, on an open pull request at the time of writing).

- Liu Hui, commentary on the *Nine Chapters*, circle-field rule: https://zh.wikisource.org/wiki/九章算術
- Shen Kuo, *Dream Pool Essays*, chapter 18: https://zh.wikisource.org/wiki/夢溪筆談/卷18
