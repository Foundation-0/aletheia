# Aletheia Domain Pack: History of Science and Transmitted Sources

> **Part of [The Aletheia Method](../README.md)** · See [Laws & Gates](../spec/LAWS_AND_GATES.md) · [Theory](../THEORY.md) · [Domains Index](./README.md) · [Own-Terms-First](../spec/proposals/OWN_TERMS_FIRST.md) · [1-second demo](../examples/law2b_transmitted_number/README.md)

Old scientific texts reach us as numbers, tables and procedures copied many times. When a transmitted number disagrees with the number computed today, two shadows are waiting. The first is **dismissal**: the old author made a mistake, close the file. The second is **numerology**: with enough freedom any number can be made to fit anything. This pack applies the five Laws, and Law 2b in particular, to the ground between them.

**Standing of this pack.** It was written from one study, `Foundation-0/hist0ria` (`excavations/transformed-fits`), which was on an open pull request and unreviewed by a person at the time of writing. Every worked example below is `N0`. Section 3's reading of the seven morphism families for transmitted numbers is a proposal, open to correction.

---

## 1. The Five Laws on a Transmitted Source

| Law | What it asks of work on an old text |
|---|---|
| **Law 1 — Portals** | Treat a disagreeing last digit, a rule that does not regenerate its own table, or a variant reading as an entry point, and return to the source with it. |
| **Law 2 and Law 2b — Steelman** | Before calling a figure an error, search a declared family of transformations for the question it answers exactly. |
| **Law 3 — Independent verification** | Recompute in exact arithmetic. Count by two unrelated methods. Run the same search on targets that should not fit. |
| **Law 4 — Honest novelty and scope** | Default `N0`. Say which edition was read, how much of it, and what was typed from memory. "Not found" is not "new". |
| **Law 5 — No language smuggling** | "The same idea in two traditions" needs the same typed object and a map that runs, not a shared word. |

**Own-Terms-First gives the order of work.** Phase 1 states the source's claim in its own units, notation and procedure and recomputes it there. Phase 2 compares with modern mathematics and with the literature, later and separately. A transmitted number that looks wrong in modern notation is often right in its own.

---

## 2. Portals in Transmitted Sources (Law 1)

- **Last digits that disagree.** The leading digits show what was computed. The trailing digits show how.
- **A rule beside a table it does not regenerate.** Either the rule is misread or the table was made another way.
- **The text's own words about remainders**: "the remaining fraction is discarded", "slightly less", "a little more than".
- **Variant readings between editions or manuscripts.** A variant is a datum. So is a small-print note that contradicts the main text.
- **A count that overshoots or undershoots by a round amount**: one numeral character, one power of the base, one unit of the notation.
- **A printed modern value** that differs from the exact one in its last place. The same method applies to a paper from last year.

---

## 3. Law 2b Moves for Transmitted Numbers

### 3.1 Declare the family before testing any figure

Write down the set of transformations to be searched, and its size, before comparing anything with the text. A family found by trying things until one fits has no stated size, so its null rate cannot be measured.

Families that have worked, with the free choices each carries:

| Family of transformations | Free choices | Filed under |
|---|---|---|
| **Remainder convention**: places kept in an intermediate step; cut off or rounded | 2 | `T7_ORDER_DOMAIN_RESIDUAL` |
| **Rounding threshold**: a fraction counts as a unit above a threshold other than one half | 1 | `T7_ORDER_DOMAIN_RESIDUAL` |
| **Cut place in a modern value**: an intermediate printed to n places and reused | 0 if the place is the one printed | `T7_ORDER_DOMAIN_RESIDUAL` |
| **Notation of the result**: a decimal written back as a fraction, or the reverse | 0 if the unit is read off the stated result | `T3_METRIC_CHART` |
| **Quantity tabulated**: sine against versed sine, chord against half-chord, diameter against radius | 1 | `T3_METRIC_CHART` |
| **Constant in a rule**: the same recurrence with a rescaled divisor | 0 if the identity fixes it | `T1_GAUGE_SIMILARITY` |
| **Single-step scribal slip**: one numeral character dropped, added or exchanged for a neighbour in that script | 1 per figure | not a morphism; see 3.4 |

`T2_AFFINE_BREGMAN` (an offset in the tabulated quantity) and `T6_SUBSPACE_PROJECTION` (the rule holds on a stated part of the table) have natural readings here and no worked example yet. No reading is proposed for `T4_SPECTRAL_PSD_SHIFT` or `T5_SEMIRING_TROPICAL`.

### 3.2 Count constraints honestly (`G2`)

`G2` asks for fewer free choices than held-out constraints. Three rules keep the count honest.

1. **A figure the text derives from another figure is not a second constraint.** If the text adds a to b and states the sum, the sum and the addend count once.
2. **A fact about mathematics is not a constraint on the text.** That the true value also rounds to the stated one supports a reading; it does not test it.
3. **Hold figures out for real.** Fix the transformation on a small part of the data and treat the rest as predictions. Where the data cannot be split, count the entries that the others force when each is left out in turn.

**One number explained by one free choice is not submitted.** It is reported as a candidate, with the reason. Most single-number puzzles in old texts end here, and saying so is a result.

### 3.3 Build a null panel that can fail (`G1`)

The null panel is the same search run on targets that should not fit.

- **One-unit alterations.** Move each held-out figure by one unit in its last place.
- **The literal table.** The true values, cut off and rounded. If the search "explains" those as well, it explains nothing.
- **Neighbouring candidates.** For a rule with a simple fraction, every other fraction with a small denominator. For a count, the nearest other counts.
- **Planted recovery.** Generate a table with a known convention from the family and confirm the search returns that convention.

Alternatives inside the family that fail to fit are not a null panel. They show the fit is unique within the family, not that the family is hard to satisfy.

### 3.4 Scribal slips

A copying slip is a claim about transmission, not a transformation of the mathematics. It has one free choice per figure, so it never passes `G2` on its own, and it is not submitted. Record it with (a) the exact one-step neighbourhood in the numeral system of that script, enumerated; (b) how many candidates lie in that neighbourhood; (c) whether the scholarly literature already proposes it. A published explanation is `N0` and is cited as such.

### 3.5 Closing a mismatch as a real error

A transmitted figure may be closed as wrong only as `INVARIANT_FALSIFIED`: all seven families searched and the same obstruction surviving each. "Corrupt, with no simple cause in the set tried" is the honest label until then. An unsearched `FALSIFIED_RAW` is refused by the gate.

---

## 4. Oracles (Law 3)

| What is checked | Oracle | Class |
|---|---|---|
| Arithmetic on stated figures | `int` and `fractions.Fraction` | `exact` |
| Square roots, π, sines | Integer intervals at fixed precision (`math.isqrt` brackets). A floor or a rounding is reported only when both ends of the interval agree; otherwise the check refuses. | `exact` |
| Counts | Two unrelated enumerations: a recurrence against brute force on small cases | `exact` |
| A procedure in the text | Replay of the procedure step by step in the source's own units | `exact` |
| The transmitted figures themselves | The edition or transcription read, its location, the date read and the words quoted | `anchor` |

**No floats.** A threshold window or a last digit decided by floating-point rounding is not a result.

**The transcription is the weakest link.** The verifier checks arithmetic on figures typed in by hand. Record for each figure whether it was read in a source during the study or recalled from memory, and never present a recalled figure as transmitted.

---

## 5. Worked Ledger

All from `Foundation-0/hist0ria`, `excavations/transformed-fits` (PR-only at the time of writing; see [`evidence/EXTERNAL_EVIDENCE.md`](../evidence/EXTERNAL_EVIDENCE.md)). All `N0`. "Certified" means `aletheia.gates_v2.certify_transformational_steelman` admitted a record whose counts that study's verifier computes.

| Source | Mismatch | Outcome | Standing |
|---|---|---|---|
| Liu Hui, 263: working figures | Squared sides differ from the true values in their last four digits | One remainder convention, fixed on the first figure, reproduces the five that follow. 0 of 12 null tables fitted. | Certified, 2 free choices against 3 constraints. Replayed in the [demo](../examples/law2b_transmitted_number/README.md). |
| Liu Hui, 263: added term | Adds 36/625 where one third of his difference is 35/625 | The result quoted to the nearest hundredth, written back in 625ths. 0 of 30 other simple fractions give it. | Certified, 0 free choices against 1 constraint. |
| Āryabhaṭa, 499: sine table | Five of 24 entries off by one | One rounding threshold, with versed sines above 45°. 20 of 22 entries are forced by the others. | Certified, 2 against 20. A published account (Hayashi 1997) was not obtained and may supersede it. |
| Āryabhaṭa, 499: difference rule | With divisor 225 the rule regenerates at most 7 of 24 entries | With the divisor 1 / (2(1 − cos 3.75°)) the rule is an identity. The Kerala school gave that correction. | Certified as a statement about the formula, not about the table. |
| A 2016 paper | A printed time differs from the exact one in the fifth sexagesimal place | The velocity was reused at the printed number of places. 0 of 10 other cut places give it. | Certified, 0 against 1. |
| Shen Kuo, 1088 | A note says 52 where 43 fits | A 21-line board gives 52. The text rules it out, and the family reaches 9 of 50 other counts. | **Refused.** Replayed in the demo. |
| Plutarch on Hipparchus | 310,952 where the model gives 310,954 | A copying slip (published) and a counting rule (rejected in the literature) both fit. | Not submitted: one number, one choice. |
| Jing Fang, 1st century BCE | 176,776 where the exact value is 176,777 and a fraction | One convention of 26 fits, and predicts four further figures. | Not submitted until the prediction is checked against the source. |

---

## 6. Anti-Patterns in This Domain

- **Figures typed from memory.** In the study above, three "transmitted" figures first entered from memory were not what the source says. Read the source before fitting.
- **One number, one knob.** A free board size, a free unit or a free exponent that explains exactly one figure.
- **Derived figures counted as independent.** A sum and its addend; a quarter and the number it is a quarter of; a ratio and the value divided by 100.
- **The convention chosen per figure.** A different rounding for each entry fits every table.
- **Choosing the convention with all figures in view, then calling them held out.**
- **A null panel made of the family's own failures.**
- **A fit presented as an explanation** when the text, or the specialist literature, rules it out.
- **"Error" as a closing verdict** with no search behind it.
- **Edition blindness.** Reporting one reading as "the transmitted figure" when the editions differ.
- **Priority from a match.** A procedure that reproduces a modern method is not shown to be its source. Say "the same computation", not "anticipated", unless transmission is documented.
- **Phase 2 before Phase 1.** Translating into modern notation first, then finding the modern error.

---

## 7. Practitioner Checklist (Transmitted Sources)

- [ ] **Source read, not recalled:** every transmitted figure carries its edition or transcription, location, date read and quoted words; recalled figures are marked as recalled.
- [ ] **Own terms first:** the claim is restated and recomputed in the source's units and procedure before any modern comparison.
- [ ] **Literal reading fails, with a witness** (`G0`).
- [ ] **Family declared with its size** before any figure is tested.
- [ ] **Held-out split or leave-one-out count stated;** derived figures and facts about mathematics are not counted as constraints (`G2`).
- [ ] **Null panel run and counted,** including the literal table and a planted recovery (`G1`).
- [ ] **Scope delta written down:** what was changed in the claim, in one sentence, and the transformed claim is not presented as the literal one (`G3`).
- [ ] **One-number fits reported as candidates,** not submitted.
- [ ] **Prior work:** what was searched, what was read in full, what could not be obtained. `N0` otherwise.
- [ ] **R4 parity:** no floats, no bare `assert`, identical output under `python3 -I -B`, `python3 -I -O -B` and `python3 -I -B -W error`; every verifier has must-fail controls.

---

## 8. Run the Cycle in One Second

```bash
python3 -I -O -B -W error examples/law2b_transmitted_number/run_demo.py
```

One mismatch rescued and certified, one fit refused, seven must-fail controls, every count computed in front of you.
