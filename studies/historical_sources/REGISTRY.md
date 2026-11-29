# Registry of candidate historical sources

Compiled 2026-11-29 from three channel surveys and one skeptic's brief (`evidence/`). Each survey was told in advance to cover the same ten world regions and to rank by a fixed rule, not by appeal. This file merges their results under one rule.

**How to read the sourcing.** Every fact here comes from an evidence file, where it carries that reader's own tag: opened, search summary only, or recalled. Only the items listed in `README.md` under "What was re-checked" were opened again by the coordinating session. Treat the rest as leads with addresses.

## The rule

A candidate passes if all four hold:

1. **Open data.** A machine-readable dataset exists at an address a reader opened.
2. **A check that can say no.** The outcome can be settled by exact computation, or tested against present-day data that is independent of the source.
3. **A stated open question.** A cited recent source says what is not yet known.
4. **Startable here.** It needs no laboratory, no field work, and no reader of a classical language to begin.

Candidates that pass are ordered by how few groups already work on them, because a crowded question is more likely to be already answered. Nothing is ordered by how exciting it sounds. The column "supplies" uses the four kinds from `spec/proposals/HISTORICAL_SOURCES.md`: record, tested practice, problem or procedure, unread material.

## Passes all four, few groups working on it

| Candidate | Supplies | Open data | The check | Open question | Main risk |
|---|---|---|---|---|---|
| **Erin Triples**, from English change ringing (problem posed 1908) | Problem | Self-contained; method library at `methods.cccbr.org.uk` | Exact: a solution is 840 yes/no choices that must visit all 5,040 orderings of seven bells once; a short program verifies it | Knuth, April 2026: among the 2^840 possibilities "none are yet known" | Hard. Composers and search specialists have tried for a century. A search on 29 November 2026 found no solution, impossibility proof or progress announced since Knuth's note, which is unchanged since 23 April and still says "none are yet known"; three ringing sites were not checked. The tradition supplies the question only; the mathematics would be new work, not recovered knowledge |
| **Khipu cord records**, Andes | Unread material | Open Khipu Repository v2.1.0, SQLite, MIT licence (`zenodo.org/records/18025748`) | Exact integer sums on cords, against shuffles that keep each khipu's layout | About a quarter of khipus show no sum structure; the system is undeciphered | A 2026 audit found that naive pattern-mining of this database recovers how records were catalogued, not how khipus were made. Shuffles must control for that. Independent confirmation so far is one census match |
| **Seoul rain-gauge diary series**, Korea, 1778–1907 | Record | Daily values, xlsx and netCDF (`doi.org/10.5281/zenodo.11076768`) | Tree-ring moisture reconstructions; the modern Seoul gauge | The 2024 data paper says the series has not been validated against instruments or other evidence | Gauge undercatch; earlier transcriptions disagree on thousands of days |
| **Medieval reports of dark lunar eclipses**, Europe, West Asia, East Asia, 1100–1300 | Record | Zenodo archive, CC BY (`zenodo.org/record/7652558`); contents not inspected | Ice-core sulfate, tree rings | Eruption dating and the height of the aerosol remain uncertain | Needs the original wording checked by someone who reads the languages before any new entry is trusted |
| **Kinship term systems**, 1,229 languages | Practice with structure | Kinbank, CSV, non-commercial licence (`zenodo.org/record/6471794`) | Exact enumeration of possible systems; comparison across language families | Which possible systems never occur, and why | The licence; the algebra is small, so the interest is in the comparison, which needs care about related languages |
| **String figures**, 826 figures from 92 societies | Practice with structure | OSF deposit (`doi.org/10.17605/OSF.IO/SKZVP`); file format not confirmed | Exact knot-style invariants; geographic shuffles | The published study has no formal chance model | One group's coding choices |
| **Does a plant's traditional use predict matching biological activity?** Global | Tested practice | Duke ethnobotany table, 82,873 rows, public domain; LOTUS natural-product chemistry; ChEMBL activity data | Forward hit rate of traditionally indicated plants against matched random plants | Whether the association survives once plant family, toxicity, abundance and how much a plant has been studied are controlled | The largest same-laboratory comparison found no advantage. Well-known plants are tested more, which inflates their apparent hit rate |
| **Do historically co-prescribed ingredients interact more than random pairs?** | Tested practice | Weak: one medieval text's ingredient list is a PDF supplement; formula databases are web-only | Published drug-combination screens | No study has compared historical pairs with matched random pairs at scale | Combination screens cover drugs, not plant extracts. Systematic screens find synergy rare (about 5–7% of pairs) and antagonism about as common |

## Added in the second round: records read for patterns outside the numbers

These came out of `studies/calendar_imprint/` and its prior-art search. Each needs its own frozen plan.

| Candidate | What is read | Open data | The check | Why it is open | Main risk |
|---|---|---|---|---|---|
| **Kyoto blossom dates by kind of record**, 812–1880 | The keeper's calendar | The newer file `KyotoFullFlower7.xls` in the same NOAA folder codes each date as direct description, viewing party, gift of twigs or poem. By the prior-art reader's count 448 of 695 dates before 1880 are party dates | The split-half calendar test, party dates against described dates | The pooled test found nothing at the size it can see; no test by kind was found in the literature | Spreadsheet format needs a reader outside the standard library. Small numbers once split |
| **Modern Kyoto dates and the weekend**, 1877 onward | The keeper's calendar | Same file; 92 of 126 dates from newspapers or a broadcaster, 22 from railway advertisements | One pre-set contrast: Saturday and Sunday against the rest, on dates not used in `calendar_imprint`, or on another city's newspaper series | This round's result sat on the decision line and a longer count put it just short | Few years. The contrast was suggested by the same data, so it must be confirmed elsewhere |
| **Beaune grape-harvest dates, 1507–1699** | The compiler's calendar | Published series (Labbé et al. 2019); the NOAA file holds regional composites only | The weekly test, where a weekly mark is known to have been built in by the reconstruction (dates are a meeting held twice a week plus three days) | A second known-answer case on European ground | Individual-town dates may not be openly downloadable |
| **Direction of time in yearly documentary series** | Order: whether a record looks the same run backwards | NOAA documentary archive; DOCU-CLIM | Bandt's three order-pattern contrasts, which are zero for any process that reads the same in both directions | The prior-art search found the method applied to tree rings and lake layers (Franke and Donner 2017) and to no documentary date series | That paper warns of a high false-alarm rate. Needs the split-half and whole-bundle discipline, and controls tested with a trend present |

## Passes all four, but many groups already work on it

| Candidate | Supplies | Note |
|---|---|---|
| Sunspot group counts, 1610 onward | Record | Open CSV; counting methods still disputed; at least eight groups |
| Eclipse timings, 720 BC to AD 1600, and the slowing of Earth's rotation | Record | Open tables; two ancient eclipses still conflict with the fit; the showcase success of the whole subject |
| DOCU-CLIM, 621 documentary climate series, 1400–1880 | Record | Open; many series unevaluated; thin outside Europe. The natural data for a properly powered repeat of `studies/historical_record_calibration/` |
| Grape-harvest dates, Europe, 1354 onward | Record | Open; heavily reused |
| Wheat and rice landrace genomes | Tested practice | Open; very crowded |
| Fermented-food metagenomes, 54 countries | Tested practice | Open; sampling is mostly European |
| Unit fractions and the Erdős–Straus conjecture | Problem | Exact and open, but the historical material has nothing further to give |

## Fails rule 4: needs a specialist, a laboratory or field work

| Candidate | What is missing |
|---|---|
| Pāṇini's rule for choosing between conflicting grammar rules | A Sanskrit grammarian. Otherwise strong: open text, an executable rule base covering about half the rules, an exact pass/fail check, and a 2026 review saying no proposal is adequate |
| Unstudied Arabic and Persian mathematical manuscripts; unread cuneiform mathematics | Readers of the scripts and languages. Specialists say most of both corpora is unstudied; no measured figure was found |
| Roman concrete, Maya blue, crucible steel, sticky-rice mortar, Egyptian blue | A laboratory. These are the best-documented wins of the "tested practice" kind, and every one was established at the bench |
| Remedy texts (Bald's Leechbook and others) | Microbiology to confirm anything a text analysis suggests |
| Oral traditions as records of eruptions, floods and earthquakes | No datasets; several claims are judged unfalsifiable by specialists; contamination by later contact is documented in one famous case |

## Looked exciting, fails the rule, and why

- **Guest-star records as supernova and nova sightings.** One clear recent success (the star of 1181 and the nebula Pa 30), but no open machine-readable catalogue was found, and specialists reject about a third of proposed historical supernovae.
- **Babylonian diary price series.** Open and public-domain, but no opened source states an open question.
- **Counting boards (yupana).** At least seven incompatible reconstructions from one drawing. The evidence cannot choose between them.
- **Babylonian "exact trigonometry".** Rejected by specialists; the claim needs a concept of angle the period did not have.

## Coverage by region

The surveys were required to report empty cells. Open machine-readable data is concentrated in Europe and East Asia.

| Region | Records | Tested practices | Practices with structure, problems |
|---|---|---|---|
| Sub-Saharan Africa | 19th-century rainfall index (open); oral eclipse traditions (no data) | African natural-products database (open); Ethiopian prescriptions (web only) | Sona sand drawings (print only); sowing games (open database) |
| North Africa, West Asia | Eclipse timings (open); Babylonian prices (open); Nile flood record (no open file found) | Nothing machine-readable found for Mesopotamian, Persian or Arabic remedy texts | Cuneiform catalogue (open, stale); Arabic manuscripts (scattered) |
| South Asia | Felt-earthquake catalogue (HTML tables); eclipse inscriptions (no dataset) | Indian formulation database (web only) | Pāṇini (open); kolam drawings (open, contents unconfirmed) |
| East Asia | Seoul rain gauge (open); Chinese documentary climate (open); Kyoto blossom dates (open) | Chinese and Japanese formula databases (mostly web only) | Sangaku tablets (images only) |
| Southeast Asia | Philippine typhoon list (in an article); nothing usable found for Burmese, Thai, Vietnamese or Javanese chronicles | Indonesian formula database (web only) | Balinese tuning measurements (spreadsheets) |
| Oceania, Pacific | Oral traditions only (no data) | Nothing reachable | Kinship (open); string figures (open); sand drawings (restricted) |
| Europe | Many, open | Medieval recipe list (PDF) | Change ringing (open) |
| Indigenous North America, Arctic | Winter counts and earthquake stories (tables in papers); nothing usable found for Inuit oral history | Ethnobotany database (host unreachable from this session) | String figures only |
| Mesoamerica | Aztec annals (no dataset) | Use-records database (no download found); Florentine Codex (searchable text) | Dresden Codex eclipse table; land registers (paywalled supplement) |
| South America | El Niño chronology for Peru (open) | Nothing checked | Khipu (open) |

An empty or weak cell here means "no usable open data was found in a bounded search by a model trained mostly on English text". It does not mean the tradition has nothing to offer. It means that work there starts with digitization and with the people who hold the material, not with analysis.

## Measured reliability, by kind of source

From the evidence files; baselines differ, so the numbers are not comparable with one another.

- Monastic chroniclers recorded 51 of the 64 total lunar eclipses visible in Europe, 1100–1300.
- All but 4 of 37 solar-eclipse dates in one early Chinese chronicle are correct.
- A critical catalogue of European earthquakes, 284–1550: 1,507 real, 1,585 false entries inherited from older catalogues (re-opened and confirmed).
- Proposed historical supernovae: 5 secure, 4 probable, 5 rejected.
- "New" aurorae found by keyword search of Chinese histories: 1 of 11 judged likely real on review.
- Native earthquake stories from Cascadia: 9 of 40 could be dated; those nine centre on the right year.
- One long Japanese lake-freeze record: 42% of its years judged unusable.

The pattern: records made at the time, by an institution, with a date and a place, mostly hold up. Later compilations, keyword harvests and retrospective material fail between a third and a half of the time.
