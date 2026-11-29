# Evidence file: survey practices and formal systems

**What this is.** The report of a background reader run on 2026-11-29, saved word for word apart from two mechanical edits: local scratch paths are replaced by `<scratchpad>/` and the checkout prefix is removed from repository paths. It is the output of an AI model, not a reviewed publication.

**Brief.** Channel survey: written formal traditions and practices with mathematical structure. Briefed with a hypothesis to test, not assume; it reports that the hypothesis was partly contradicted.

**How to read the sourcing.** The reader was told to tag every claim: a source it opened, a source seen only in a search summary, or recall. Those tags are the reader's own. Claims re-opened and confirmed by the coordinating session are listed in `../README.md` under "What was re-checked". Everything else here is unchecked beyond the reader's own tag.

---

# Historical knowledge as a source of new mathematics: channel "ideas, representations and practices with mathematical structure"

**Evidence tags.** [Sn] = a source I opened in this task (list at the end). (SR) = seen only in a search-result summary, not opened. (UNV) = from memory, unverified.

## 1. Verdict on the hypothesis

The evidence contradicts the hypothesis as stated. Both halves are partly wrong.

**Half 1, "written traditions (a) now yield little that is new".** This holds for theorems and fails for problems, procedures and unread corpora.
- **For:** I found no case in the last 30 years where a theorem unknown to present-day mathematics was recovered from an old text. The well-known recent results are new history, not new mathematics: the Jupiter trapezoids [S6], Hipparchus's 103,049 [S45], Llull's pairwise voting [S46]. The Kerala series is absorbed and already in mathlib [S20, S21].
- **Against:** written sources still supply sharp open problems.
  - Pāṇini's rule-conflict procedure has no accepted reconstruction. Kiparsky (2026) rejects the 2022 Rajpopat proposal, and the main software implementation orders rules by hand [S15, S17].
  - A sangaku problem was resolved only in 2020, with a Galois-theoretic impossibility result [S29].
  - The unit-fraction format still drives live number theory (Erdős–Straus is open) [S22, S23].
  - Specialists say much of the Arabic manuscript corpus and many cuneiform mathematical texts remain unstudied [S25, S5].

**Half 2, "practices (b) were never formalized and may still hold structure".** The premise is false for ordinary mathematics and true only for machine-checked mathematics.
- **Against the premise:** almost every practice I checked already has a mathematical literature.
  - Origami: 1936 onward [S31].
  - Kinship: 1949 [S38].
  - Kolam: 1972–74 [S11].
  - Mancala: 1995 [S48].
  - Sona: 2007 and earlier [S12].
  - Weaving: 1980 (SR).
  - Change ringing: 1948 (SR).
- **For:** I found only one machine-checked development, a 2026 Lean 4 origami framework [S33]. Sub-kind (b) also has precisely stated open problems, such as bobs-only Erin Triples [S41] and Go under superko [S34], and it has open datasets (khipu, kinship, string figures, kolam, board games).
- **Caution:** (b) is also where over-reading is most often documented.
  - Ishango bone: "A single bone may well collapse under the heavy weight of conjectures piled onto it" (G. Joseph) [S51].
  - Yupana: at least seven incompatible reconstructions [S54].
  - Girih: no evidence the builders knew the quasi-periodicity [S27].
  - Khipu: machine-learning clusters turned out to track how records were documented [S3].

**A pattern across both sub-kinds.** In every verified success, a present-day mathematician created the new mathematics by abstracting a question or constraint system from the material. Examples are the fold axioms, array grammars, mirror curves and combinatorial game theory. The material did not contain the theorem. "The ancients had X" claims that survived all rest on an exact numeric or textual fingerprint:
- 103,049 as the tenth Schröder number [S45];
- trapezoid areas on four tablets [S6];
- Soddy's hexlet on an 1822 tablet [S28];
- plain changes (1668) as adjacent-transposition permutation generation [S41, S44].

Claims that failed required attributing a concept: angle and trigonometry [S5, S4], quasi-crystal awareness [S27], primes [S51].

## 2. Coverage by region

Every cell has at least one candidate.

| Region | Candidates (row numbers in the table below) |
|---|---|
| Sub-Saharan Africa | sona (22), mancala (23); Ishango bone as a failure case |
| North Africa and West Asia | cuneiform (6), Egyptian fractions (7), Arabic manuscripts (8), girih (9) |
| South Asia | Pāṇini (10), Navya-Nyāya (11), Kerala (12), kolam (13) |
| East Asia | sangaku (14), origami (15), Go (16) |
| Southeast Asia | gamelan tuning (17); Pawukon calendar (see note) |
| Oceania and Pacific | Vanuatu sand drawing (18), kinship (19), wave piloting (20), string figures (21) |
| Europe | change ringing (3), Hipparchus (4), weaving theory (5); Llull as a confirmed anticipation |
| Indigenous North America and Arctic | string figures (21) only |
| Mesoamerica | Dresden Codex eclipse table (24), Acolhua land registers (25) |
| South America | khipu (1), yupana (2) |

- **Southeast Asia, Pawukon calendar.** It is already algorithmized (ten concurrent weeks in a 210-day cycle, with irregular 4-, 8- and 9-day weeks) [S36]. I found nothing open. A query for Burmese and Thai computational calendars returned nothing.
- **Indigenous North America.** Beyond string figures I searched and found nothing usable. The query was "indigenous North America ethnomathematics formal structure Inuit string figures Navajo weaving symmetry Native American games probability Ascher". It returned Ascher's descriptive chapters and Petit's 2022 chapter on Inuit string figures (SR), with no dataset and no stated open problem.

## 3. Candidate table

Columns follow the requested order. "MC" = machine-checked form. Feasibility is for a compute-only group strong in exact arithmetic and Lean.

| # | Name; what; region; period; sub-kind | Where the material lives | Documented successes | Failures and controversies | Still open | MC | Crowded | Feasibility |
|---|---|---|---|---|---|---|---|---|
| 1 | **Khipu**: knotted-cord records; Andes; Inka and colonial (UNV); (b) | Open Khipu Repository v2.1.0 (22 Dec 2025): https://zenodo.org/records/18025748 (zip, 79.8 MB), also https://github.com/khipulab/open-khipu-repository; SQLite `data/khipu.db`; MIT [S1] | Medrano & Khosla, Latin American Antiquity 36(2), online 2024: Ascher's cord-sum relations hold corpus-wide (at least 74% of 650 khipus); two fragments rejoined by arithmetic [S2]. Medrano & Urton 2018 census match (SR) | 2026 audit of the repository: clusters and provenance signal track documentation; permutation null mostly not rejected; "imperial style" classification withdrawn [S3] | System "remains undeciphered" [S1]; about a quarter of the corpus has no sum structure; white-cord boundary rule is a hypothesis [S2] | None found | Low to moderate; one shared database | **High**: integer data, exact sum identities, permutation nulls. Lean adds little |
| 2 | **Yupana**: Inka counting board; Andes; 16th-c. drawing; (b) | No dataset; one drawing plus a few objects [S54] | None verified | At least seven incompatible reconstructions (base 10 versus base 40 "Fibonacci"); Florio's worked 32×5 gives 151 [S54] | Use unknown | None | Low | **Low**: evidence under-determines any model |
| 3 | **Change ringing**: permutation "methods" for tower bells; England; 17th c. to present; (b) | CCCBR Methods Library https://methods.cccbr.org.uk/, file `xml/CCCBR_methods.xml.zip` (XML; also text and MicroSiril); updated 28 Nov 2026; no licence stated [S43] | Plain changes (1668) is adjacent-transposition permutation generation, rediscovered by Johnson and Trotter in the early 1960s [S41, S44]. Bobs-only Stedman Triples (Wyld 1994) led to SAT methods for Hamiltonian cycles [S41] | None found | Bobs-only Erin Triples: a cycle among 2^840 choices; "none are yet known" (Knuth, April 2026) [S41, S42] | None found (one query) | Small expert community; Knuth's note will attract solvers | **High**: finite and exact; a solution is a short certificate checkable in Lean. A non-existence proof would be very hard |
| 4 | **Hipparchus's numbers**: Greek combinatorics; 2nd c. BCE; (a) | Two numbers in Plutarch; no dataset | 103,049 recognized in 1994 (Hough) as the tenth Schröder number; Acerbi explained the second number [S45] | Second number depends on a textual reading (SR) | Nothing stated | Not checked | Closed | **Low**: nothing left to do |
| 5 | **Weaving and knitting structure**; cross-regional; (b) | No corpus identified | Grünbaum & Shephard 1980, isonemal fabrics (SR); Thomas 2024 colourings [S47]; Markande & Matsumoto 2020, knits as tangles in a thickened torus (SR) | Griswold: isonemality is irrelevant to weavers (SR) | None stated in opened sources | None found | Tiny | **Medium**: exact finite enumeration, but no historical data |
| 6 | **Mathematical cuneiform** (Plimpton 322; Jupiter trapezoids); Mesopotamia; about 1800 BCE and 350–50 BCE; (a) | CDLI dump https://github.com/cdli-gh/data: `cdli_cat.csv`, `cdliatf_unblocked.atf` (ATF text); mirror stale since Aug 2022 [S7] | Ossendrijver, Science 351:482 (2016): four tablets compute Jupiter's displacement as a trapezoid area in time–velocity space; first geometric method in Babylonian astronomy [S6]. New history | Mansfield & Wildberger 2017 "exact trigonometry": "any fraction is exact"; the tablet has known errors [S4]. Robson 2001: a trig table "cannot be correct" given the Old Babylonian angle concept [S5] | Robson: "dozens, if not hundreds" of other texts deserve attention [S5] | None found | Small specialist field; needs Akkadian | **Low to medium**: exact sexagesimal arithmetic fits, but no crisp open problem |
| 7 | **Egyptian unit fractions**; Egypt; Rhind papyrus (date UNV); (a) | None needed | Erdős–Straus (1948) descends from the format [S22]; Bloom's density theorem (SR) | None | Erdős–Straus open; checked to 10^17 (2014) and 10^18 (2025 preprint); Mordell-type identities cannot cover all residue classes [S22, S23] | Bloom's theorem in Lean, "totally sorry free" 12 Jun 2022 [S24]; Erdős–Straus not | High | **Medium**: exact and Lean-friendly, but the history adds nothing further |
| 8 | **Arabic and Persian mathematical manuscripts**; North Africa and West Asia; 9th–15th c. (UNV); (a) | Scattered libraries; no corpus found | 2025 press release: Apollonius Conics 5 and 7 in an 11th-c. Arabic copy at Leiden [S25]. The "lost works" framing is press wording; these books have been known in Europe for centuries (UNV) | None | "Only a small portion" of collections studied [S25]; no measured figure (query failed) | None | Few specialists | **Low**: needs palaeography and languages |
| 9 | **Girih and zellij ornament**; Iran to Maghreb; 12th–15th c.; (b) | No open corpus found (not searched deeply) | Lu & Steinhardt, Science 315:1106 (2007): girih-tile decomposition; near-quasi-crystalline Darb-i Imam panel [S26, S27] | Makovicky (1992) and Bonner (2003) "legitimately claim prior discovery"; comment in Science 318:1383; "no indication" of what the architects knew [S26, S27] | Other panels "warrant further study" [S26] | None | Moderate | **Medium**: exact arithmetic in the golden-ratio ring, but no dataset |
| 10 | **Pāṇini's Aṣṭādhyāyī**: rule system for Sanskrit; South Asia; mid-1st millennium BCE (UNV); (a) | https://github.com/ashtadhyayi-com/data (sūtras, roots, lists; reuse with credit; format not stated) [S18]. Executable rules: https://github.com/ambuda-org/vidyut (Rust; just over 2,000 of about 4,000 rules) [S17] | Ingerman's 1967 "Pāṇini–Backus form" is an analogy, not a transmission (SR) | Rajpopat (2022 thesis, 2025 book): Kiparsky finds the same-operand theory "ill-defined" and the different-operand theory "wrong"; two unpublished reviews (Scharf, Bodas) are "highly critical" [S15, S16] | No accepted procedure for choosing between conflicting rules; the implementer was "manually ordering rules" [S17]; competing principles in [S15] | None found | Moderate | **Medium**: outcome is exact string equality over derivations, but needs Sanskrit grammar expertise |
| 11 | **Navya-Nyāya**: technical language of logic; eastern India; late medieval (UNV); (a) | No corpus identified | None verified | Earlier formalizations (first-order, higher-order) each lose structure, per a 2026 preprint [S19] | Dependent delimitation, typed absence, non-extensional identity, unbounded relation chains [S19] | Only "an implementation sketch in Cubical Agda" [S19] | Very low | **Low to medium**: type theory suits Lean; sources need Sanskrit |
| 12 | **Kerala series**; South India; 14th–16th c.; (a) | Not applicable | Priority recognized | Transmission to Europe: "no direct manuscript evidence"; Bressoud: "no evidence that the Indian work of series was known beyond India" [S20] | Nothing mathematical | mathlib `Real.tendsto_sum_pi_div_four`; Mādhava not named [S21] | Closed | **Low** |
| 13 | **Kolam**: threshold drawings; Tamil Nadu; living; (b) | https://github.com/nhtran93/kolam_signaling: `data/kolam_data_share.RData` or csv, example `.yaml` transcriptions; CC BY 4.0 [S9]. Corpus of 3,139 kolam from 192 artists (SR) | Siromoney and co-authors' kolam array grammars (1972–74, SR): still a named class in picture-language theory [S11] | None found | Enumeration by symmetry type; "constraint problems are posed" [S10] | None | Low | **Medium to high**: exact enumeration. First confirm the repository holds raw stroke sequences |
| 14 | **Sangaku**: temple geometry tablets; Japan; 17th–19th c.; (a) | https://sangaku-archive.org/ (image index; no structured text seen) [S30]; about 900 tablets survive [S28] | Soddy's hexlet on an 1822 tablet (West: 1937) [S28]. Holly & Krumm 2020: Morikawa's problem has no closed-form algebraic solution [S29] | None found | Unsolved sangaku are rare (SR); Kinoshita 2018 "unsolved problem" not checked | None found (one query) | Low, steady | **Medium**: exactly checkable algebra, but statements must be transcribed by hand |
| 15 | **Origami**; Japan and East Asia; (b) | No historical corpus | Beloch 1936 (cubics); Justin 1986 and Huzita 1989 axioms; Miura-ori 1980, used for spacecraft solar arrays; flat-foldability NP-complete [S31]; flat origami Turing-complete [S32] | The 1996 NP-completeness proof needed a 2016 correction [S31] | None listed explicitly [S31] | Lean 4 with mathlib, 2026: seven Huzita operations, constructible numbers, Haga's theorem [S33] | High | **Medium**: crowded; complexity proofs are unformalized |
| 16 | **Go**; East Asia; (b) | Rules only | Conway's study of Go led to surreal numbers; exact count of legal 19×19 positions (2016) [S34] | None found | Complexity under superko; whether endgames are in PSPACE [S34] | mathlib game-theory basics (UNV) | High | **Low to medium** |
| 17 | **Balinese gamelan tuning**; Bali; living; (b) | Toth's pitch measurements of 49 complete gong kebyar; spreadsheets in Hz linked from [S35] | Sethares's dissonance-curve account of scales (SR) | Measurement-only studies criticized for ignoring tuners' intent [S35] | None stated | None | Low | **Low to medium**: real-valued data, statistical only |
| 18 | **Vanuatu sand drawing**; Melanesia; living; (b) | About 60 drawings (2018–19) plus Deacon's 100+ (1926–27) [S37]; thesis on HAL (SR); no dataset found | Da Silva 2022: two-vertices-per-node Eulerian model with cycle decomposition [S37] | Ascher's symmetry transformations "did not play a fundamental role for artists" [S37] | Whether decomposition works for every drawing; whether layer order matters [S37] | None | One or two researchers | **Medium** if digitized; access is culturally restricted |
| 19 | **Kinship systems**; Aboriginal Australia, Vanuatu, global; (b) | Kinbank: https://zenodo.org/record/6471794 and https://github.com/kinbank; CLDF (CSV); 210,903 terms, 1,229 languages; CC BY-NC 4.0 [S39] | Weil's group model of Murngin marriage rules (appendix to Lévi-Strauss); the same framework gives S3 for Ambrym [S38] | Kinbank found no positive evidence that cross-cousin marriage and terminology co-evolve in Bantu [S39] | Which kin categories are unattested and why [S39] | None | Moderate in linguistics, low in algebra | **Medium to high**: finite algebra in Lean; phylogenetic null available |
| 20 | **Marshallese wave piloting**; Micronesia; (b) | None | 2005 project with oceanographers "validate and confirm some" local explanations [S40] | None found | Navigators sensed waves the researchers could not [S40] | None | Low | **Low**: needs field oceanography |
| 21 | **String figures**; Arctic, North America, Oceania, global; (b) | https://doi.org/10.17605/OSF.IO/SKZVP (data and R code; file format not confirmed) [S8] | Kaaronen et al., J. R. Soc. Interface 2024: Gauss-code encoding of 826 figures from 92 societies; 83 recurring designs [S8] | Deep-ancestry claims are hypotheses; no formal null model [S8] | Gauss coding ambiguous for 3-D figures; uneven sampling [S8] | None; no knot library found in mathlib | One group | **Medium to high**: exact invariants; add a permutation null |
| 22 | **Sona**: sand drawings; Angola and Zambia; recorded 20th c.; (b) | Printed collections; no digitized corpus found | Mirror curves and cycle matrices [S12]. Chiu et al. 2020: minimum-length sona drawing is NP-hard [S13] | Tradition was "secret and in extinction" when recorded [S14] | 2006–07 problem lists, partly settled in 2020 [S12, S13] | None | Low | **Medium**: exact, but the corpus must be keyed in |
| 23 | **Mancala**: sowing games; Africa-wide; (b) | https://github.com/Ludeme/GameDatabase: `database/ludiiGames.sql`, `database.zip`; MIT [S50] | Broline & Loeb 1995: winning solitaire positions grow like n²/π [S48]. Dickey & Mader, Nov 2026: generalized Kalah is PSPACE-complete [S49]. Awari solved 2002 (SR) | None found | Values and complexity of other variants (not listed in opened sources) | None | Moderate | **Medium to high**: exact retrograde analysis; small Lean role |
| 24 | **Dresden Codex eclipse table**; Maya; (a) | Maya Hieroglyphic Database, CSV export, licence unconfirmed (SR) | Justeson & Lowry, Science Advances 2025: restarting at month 358, occasionally 223, keeps predictions valid for centuries [S52] | Reception mixed (SR) | None stated | None | Small | **Medium**: exact calendar arithmetic against an eclipse canon |
| 25 | **Acolhua (Aztec) land registers**; central Mexico; 16th c. (UNV); (a)/(b) | Supplementary `sup004.db` (34 KB) with Jorge et al. 2021; article paywalled [S53] | Williams & Jorge y Jorge, Science 2008: area algorithms recovered (SR). 2021: recorded areas feasible against maximum area [S53] | None found | Not stated in the abstract | None | One group | **Medium**: exact integer test of candidate algorithms |

## 4. Ranked top 5

The criterion is strictly: open machine-readable material exists, a cited source states an open problem or unformalized structure, and the outcome is checkable exactly or against a matched statistical null. Order within the five reflects how completely each criterion is documented.

1. **Change ringing: bobs-only Erin Triples.**
   - Material: the CCCBR XML library [S43]. The problem itself is fully specified in Knuth's note [S41].
   - Open problem: stated by Knuth (April 2026) and by Haythorpe & Johnson [S42].
   - Check: exact. A solution is 840 binary choices, and a Lean kernel computation can verify it visits all 5,040 permutations.
   - Risks: non-existence would need a proof-logged search. Expert composers have tried since 1908.

2. **Khipu: Open Khipu Repository.**
   - Material: SQLite, MIT licence, updated December 2025 [S1].
   - Open structure: undeciphered; sum conventions cover only part of the corpus [S1, S2].
   - Check: exact integer identities, tested against permutation nulls.
   - Risk: the 2026 audit shows naive structure-mining recovers documentation artifacts, so nulls must control for missingness and contributor [S3].

3. **Pāṇini's rule-conflict resolution.**
   - Material: open text data and an executable rule base [S18, S17].
   - Open problem: Kiparsky 2026 says no proposal is adequate; the implementer hand-ordered rules [S15, S17].
   - Check: exact. A candidate principle either derives the attested forms or it does not.
   - Risk: encoding rule conditions declaratively needs a Sanskritist. This is the strongest sub-kind (a) candidate.

4. **Kinship terminologies: Kinbank.**
   - Material: CLDF CSV, 1,229 languages; non-commercial licence [S39].
   - Open question: which categories are unattested and why [S39].
   - Check: exact enumeration of the possible category systems, plus a phylogenetically matched null. Weil-style group and semigroup models are small enough for Lean [S38].

5. **String figures: Kaaronen dataset.**
   - Material: OSF deposit [S8]. I could not confirm the file format.
   - Open structure: no formal null; ambiguous coding of 3-D figures [S8].
   - Check: exact link invariants plus a geographic permutation null.

**Runners-up that fail one criterion.**
- Mancala and the Ludii database: open data and exact methods, but no opened source lists a specific open problem.
- Sangaku: exact, but the material is images and unsolved problems are rare.
- Erdős–Straus: exact and open, but there is no historical material left to use.
- Acolhua registers: data sits behind a paywalled supplement.

## 5. How often "the ancients already had X" survives, and historians' warnings

- **No rate exists that I could find.** Two searches (one extended) for any quantitative estimate returned only sociology-of-science surveys of scientists being scooped (SR). None concerned ancient-priority claims.
- **Kenneth May (1975)** [S55]:
  - Historians laugh at the assumption that "a brilliant mathematician of past centuries must have understood a concept or had a proof because these would be evident to lesser lights today."
  - They also reject the assumption "that words have fixed meanings."
  - Priority questions "throw little light on historical issues."
- **Robson (2001)** [S5]:
  - Texts "must be viewed in the light of their mathematico-historical context, and not treated as artificial, self-contained creations in the style of detective stories."
  - She gives six tests for an interpretation: historical sensitivity, cultural consistency, calculational plausibility, physical reality, textual completeness, tabular order.
- **Fried (2014)** [S57]: treating history as present-day mathematics in older form misunderstands the historian's task.
- **Counter-voice, Blåsjö (2014)** [S56]: the historians' consensus rests on "a dubious redefinition of the purpose of history". Mathematically driven reconstruction has defenders.
- **Kiparsky on Rajpopat** [S15]: "These are remarkable claims, and they require commensurate evidence."
- **For sub-kind (b), from practice-based sources:** check that the formal model matches what practitioners do [S37], and check that a detected pattern is not an artifact of how the record was made [S3].

## 6. Dead ends and failed queries

- No digitized sona corpus: "sona drawings corpus catalogue digitized dataset Gerdes Chavey".
- No formalization of sangaku or change ringing: "sangaku … Lean OR Coq OR GeoGebra"; "change ringing formal proof Isabelle OR Coq OR Lean".
- No knot-theory library in mathlib: "Lean 4 knot theory formalization Reidemeister".
- No figure for the unstudied share of Arabic manuscripts.
- Pages that would not open: Grattan-Guinness 2004 on ScienceDirect (403); an Utrecht historiography PDF (403); an MAA essay (521); the HU Berlin Jupiter page (bot check); Ball's Nature Materials piece on girih (paywall); Sky & Telescope on the Dresden table (403); the OSF project page (rendered empty).
- The Wikipedia page on Unguru lists his 1975 paper but does not summarize it.

## 7. What I could not verify

- All items marked (SR) or (UNV) above.
- Whether the kolam repository holds raw stroke sequences or only derived features.
- File formats of the string-figure OSF deposit and of the ashtadhyayi data repository.
- Licence of the CCCBR library and of the Maya Hieroglyphic Database.
- Current status of the Kinoshita 2018 "unsolved" sangaku problem.
- Whether Erin Triples has been solved since April 2026.
- Whether the 2025 and 2026 preprints [S3, S19, S23, S33, S49] have been peer reviewed.
- Jain combinatorics, Pingala's prosody, Egyptian 2/n-table reconstruction, Chinese rod algorithms, maqam and shruti tuning, abacus traditions, and the Antikythera mechanism were not researched beyond a search or at all. The exception is that fangcheng elimination appears well studied (SR).

## Sources opened

- S1 https://zenodo.org/records/18025748 ; https://github.com/khipulab/open-khipu-repository
- S2 https://www.cambridge.org/core/journals/latin-american-antiquity/article/how-can-data-science-contribute-to-understanding-the-khipu-code/E2D0E68A0515F3F9582A23C63693F4CE
- S3 https://arxiv.org/abs/2607.00185
- S4 https://www.scientificamerican.com/blog/roots-of-unity/dont-fall-for-babylonian-trigonometry-hype/
- S5 https://jmhammond.github.io/history/Robson2001.pdf
- S6 https://userpage.fu-berlin.de/ossendrijver/ossendrijver-2016-science-all.pdf
- S7 https://github.com/cdli-gh/data
- S8 https://pmc.ncbi.nlm.nih.gov/articles/PMC11614528
- S9 https://github.com/nhtran93/kolam_signaling
- S10 https://arxiv.org/abs/2304.14134
- S11 https://arxiv.org/abs/0910.2829
- S12 https://erikdemaine.org/papers/Sona_JMA/paper.pdf
- S13 https://arxiv.org/abs/2007.15784
- S14 https://en.wikipedia.org/wiki/Lusona
- S15 https://web.stanford.edu/~kiparsky/Papers/panini-2026.rev.pdf
- S16 https://list.indology.info/pipermail/indology/2023-April/057549.html
- S17 https://languagelog.ldc.upenn.edu/nll/?p=61507
- S18 https://github.com/ashtadhyayi-com/data
- S19 https://arxiv.org/abs/2605.12548
- S20 https://en.wikipedia.org/wiki/Kerala_school_of_astronomy_and_mathematics
- S21 https://florisvandoorn.com/BonnAnalysis/docs/Mathlib/Data/Real/Pi/Leibniz.html
- S22 https://en.wikipedia.org/wiki/Erd%C5%91s%E2%80%93Straus_conjecture
- S23 https://arxiv.org/abs/2509.00128
- S24 https://leanprover-community.github.io/archive/stream/113488-general/topic/Density.20conjecture.20on.20unit.20fractions.html
- S25 https://www.eurekalert.org/news-releases/1072604
- S26 https://static1.bridgesmathart.org/2011/cdrom/proceedings/106/paper_106.pdf
- S27 https://en.wikipedia.org/wiki/Girih_tiles
- S28 https://en.wikipedia.org/wiki/Sangaku
- S29 https://arxiv.org/abs/2008.00922
- S30 https://sangaku-archive.org/
- S31 https://en.wikipedia.org/wiki/Mathematics_of_paper_folding
- S32 https://arxiv.org/abs/2309.07932
- S33 https://arxiv.org/abs/2609.14912
- S34 https://en.wikipedia.org/wiki/Go_and_mathematics
- S35 http://iftawm.org/journal/oldsite/articles/2021b/Vitale_Sethares_AAWM_Vol_9_2.pdf
- S36 https://en.wikipedia.org/wiki/Pawukon_calendar
- S37 https://www.scientificamerican.com/article/an-ancient-art-form-topples-assumptions-about-mathematics/
- S38 https://math.stonybrook.edu/~tony/whatsnew/oct09/vanuatu2.html
- S39 https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0283218
- S40 https://www.smithsonianmag.com/smithsonian-institution/how-sticks-and-shell-charts-became-sophisticated-system-navigation-180954018/
- S41 https://cs.stanford.edu/people/knuth/papers/erin-bobs.pdf
- S42 https://arxiv.org/abs/1702.02623
- S43 https://methods.cccbr.org.uk/
- S44 https://en.wikipedia.org/wiki/Steinhaus%E2%80%93Johnson%E2%80%93Trotter_algorithm
- S45 https://en.wikipedia.org/wiki/Schr%C3%B6der%E2%80%93Hipparchus_number
- S46 https://www.math.uni-augsburg.de/emeriti/pukelsheim/2001a.html
- S47 https://arxiv.org/abs/2406.07810
- S48 https://arxiv.org/abs/math/9502225
- S49 https://arxiv.org/abs/2611.17252
- S50 https://github.com/Ludeme/GameDatabase
- S51 https://en.wikipedia.org/wiki/Ishango_bone
- S52 https://www.sciencealert.com/scientists-reveal-how-the-maya-predicted-eclipses-for-centuries
- S53 https://www.cambridge.org/core/journals/latin-american-antiquity/article/abs/mathematical-description-of-the-agricultural-fields-of-the-acolhua-codices-vergara-and-santa-maria-asuncion/0A5DC229B315B718A5EC7D3841357F22
- S54 https://en.wikipedia.org/wiki/Yupana
- S55 https://mathshistory.st-andrews.ac.uk/Extras/May_papers/
- S56 https://scholarship.claremont.edu/jhm/vol4/iss2/12
- S57 https://scholarship.claremont.edu/jhm/vol4/iss2/13

No files were created as deliverables; downloaded PDFs were read only from the tool cache and the session scratchpad.
