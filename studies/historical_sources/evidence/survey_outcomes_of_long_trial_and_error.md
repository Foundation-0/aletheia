# Evidence file: survey outcomes of long trial and error

**What this is.** The report of a background reader run on 2026-11-29, saved word for word apart from two mechanical edits: local scratch paths are replaced by `<scratchpad>/` and the checkout prefix is removed from repository paths. It is the output of an AI model, not a reviewed publication.

**Brief.** Channel survey: practices, recipes and objects tuned over generations (medicines, materials, farming, food). Briefed with the same region list and ranking rule, and asked for measured hit rates against a baseline.

**How to read the sourcing.** The reader was told to tag every claim: a source it opened, a source seen only in a search summary, or recall. Those tags are the reader's own. Claims re-opened and confirmed by the coordinating session are listed in `../README.md` under "What was re-checked". Everything else here is unchecked beyond the reader's own tag.

---

# Channel brief: outcomes of long trial-and-error

## Bottom line

- **Real wins exist, but the measured advantage of following tradition is modest and assay-dependent.** The largest same-lab comparison (Vietnam/Laos, 1,816 collections) found no collection-level advantage for traditionally used plants [S4].
- **The advantage is largest where "use" is a proxy for toxicity or anti-infective action.** Arrow poisons and anthelmintics scored 3–5× the random rate in cytotoxicity screens [S1][S2].
- **Almost every verified materials win needed a laboratory.** I found one case where the work itself was compute-only (Balinese irrigation modelling [S75]) and one where computation chose what to test (a medieval recipe network [S34]).
- **For a compute-only group, three lines meet all three ranking criteria:** cross-cultural plant-use statistics, fermented-food metagenomes, and landrace genomes. Historical recipe combinations have the clearest open question but the weakest open data.

Limits on this brief: the shared web-search budget ran out part-way, so later checks used direct fetches and PubMed only. Two hosts did not resolve from this session and would need to be allowed in network settings: `naeb.brit.org` and `maoriplantuse.landcareresearch.co.nz`. Abstract-level facts were retrieved from PubMed; DOIs are in the source list.

## Candidate table

Cells follow the fixed order. "n/f" means not found. Source keys are listed at the end.

| # | Practice; region; period | Where the data live | Present-day check | Documented successes | Documented failures / harms | Hit rates (baseline) | Still open (source) | Crowding | Compute-only feasibility |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Cross-cultural medicinal plant use; global; antiquity to present | Duke ETHNOBOT table, 82,873 plant–use–country rows, CSV zip, CC0 [D1]; Enveda repo, 24,085 database and 72,981 literature plant–disease pairs, MIT [D3]; LOTUS csv.gz [D2] | ChEMBL/NPASS bioactivity, LOTUS chemistry, phylogenies, drug-genera list [S12] | "Hot" clades of medicinal use are enriched for drug-producing genera [S10]; congeneric plants are used alike across cultures and share scaffolds [S11] | Use-matched plants no better than random in the largest concurrent test [S4]; standard use categories map poorly to bioactivity [S17]; cancer-use signal contaminated by biomedical feedback [S13] | See section A | Phylogenetic comparative methods "almost entirely neglected" for plant use [S22]; no effect sizes, coarse geography [S11] | Moderate: 65 PubMed records for ethnobotany AND phylogen*; one company active | **High**: all inputs open, purely statistical |
| 2 | Medieval and classical remedy texts (Bald's Leechbook 10th c.; Lylye of Medicynes 15th c.; Dioscorides 1st c.); Europe | Lylye ingredient list is a PDF supplement, 396 recipes, 3,548 ingredient entries [S34]; Dioscorides database (5,314 uses, 536 taxa) described but no open download found [S30] | ChEMBL/NPASS for ingredients; antibacterial combination data [S44] | Bald's eyesalve kills S. aureus biofilms and MRSA in mouse wounds, and needs all ingredients [S31][S32]; resistance evolves more slowly [S33]; network analysis picked combinations later shown synergistic [S34] | Weak literature support for aloe, frankincense, mastic, sarcocolla; aloe plus breast milk antagonised other agents [S34]; honey evidence mostly low quality beyond burns [S65] | None measured (2 recipes followed up from 396) | "Apply to a larger set of texts"; biofilm tests [S34] | Very low: 11 PubMed records | **Medium**: corpus building and enrichment tests are compute-only; confirmation is microbiology |
| 3 | Roman hot-mixed lime concrete; Europe; antiquity | No open dataset found | Reactive-transport or thermodynamic simulation | Lime clasts come from quicklime "hot mixing" and act as a calcium reservoir; modern lime-clast mixes self-healed cracks [S67] | n/f | n/a | Durability mechanisms "remain an enigma" [S67] | Low in PubMed (10), under-indexed | **Low** |
| 4 | Wheat landraces (Watkins collection); Europe/West Asia/global; pre-modern breeding | wwwg2b.com: 827 landrace and 208 cultivar genomes plus phenotypes (formats not confirmed) [S78] | Association genetics against a decade of field trials | Modern cultivars derive from 2 of 7 ancestral groups; 44,338 landrace-unique haplotypes assessed [S78] | Field value unproven; linkage drag [S78] | 143 prioritised loci, no baseline | Five groups untapped; structural variants not captured; allele interactions untested [S78] | High: 3,298 records for landrace AND genome | **High** |
| 5 | Traditional fermented foods; global (EU-led consortium); ancient to present | cFMD: 4,125 metagenomes, 54 countries, TSV and FASTA, CC-BY 4.0, fermented flag [D15] | Gene-cluster mining; comparison with >20,000 human metagenomes | 320 previously undescribed taxa; food species are about 3% of the adult gut microbiome [S81] | Alaska Native ferments cause botulism when plastic containers replace traditional methods [S63] | None | Food microbiome diversity "largely unexplored" [S81] | Moderate: 317 records | **High** |
| 6 | Chinese formulae and materia medica; East Asia; ~2,000 years | ETCM v2.0, 48,442 ancient-book formulas (web; bulk download unverified) [D6]; TCMBank [D7]; KampoDB, 42 formulas [D10] | ChEMBL; DrugComb; GDSC combinations | Artemisinin: a 4th-century cold-soak instruction prompted low-temperature extraction [S52]; realgar–indigo formula synergy mechanism [S39]; PHY906 reduces irinotecan gut toxicity [S40] | Aristolochic acid signature in 78% of 98 Taiwan liver cancers [S59] | >2,000 recipes reviewed, 640 shortlisted, 380 extracts tested, one drug [S52] | "Rationale of combining specific herbs remains unclear" [S42] | Extreme: 19,824 "network pharmacology" records, 5,227 in 2025 | **Medium**: saturated; predicted-target circularity |
| 7 | Sticky-rice–lime mortar; China; historical | None | Molecular dynamics of amylopectin on calcite | Amylopectin acts as a crystal-growth inhibitor giving compact calcite; improves restoration mortars [S68] | n/f | n/a | Not searched in depth | Low | **Low** |
| 8 | Indian formulations (Ayurveda and related); South Asia | IMPPAT 2.0: 4,010 plants, 1,095 uses (web; no bulk download found) [D8] | ChEMBL; pharmacokinetic data | Piperine raises curcumin bioavailability 2000% in humans [S48] | No successful double-blind placebo-controlled curcumin trial [S57]; 20% of 70 products held lead, mercury or arsenic [S58] | n/f | n/f | High | **Medium** |
| 9 | Wootz/Damascus steel; South Asian ingots, West Asian forging | None | Phase modelling | Banding traced to carbides on microsegregated vanadium at ~0.004 wt%; blades reproduced [S69] | Nanotube report [S69] disputed (search summary only) | n/a | Kiel summary: "open points" remain [S69] | Low | **Low** |
| 10 | Dhajji dewari timber-laced masonry; Kashmir; traditional | None open | Finite-element pushover and response-history analysis | Whole-house model withstands high-seismic loads when properly built; >100,000 homes rebuilt this way after 2005 [S74] | n/f | n/a | "Limited research to validate"; guidance rests on rules of thumb [S74] | Low | **Medium**: simulation only, no open benchmark |
| 11 | Rice landraces; South/Southeast Asia | 3K Rice Genomes, s3://3kricegenome, BAM/VCF [D13] | Association genetics | Sub1A from landrace FR13A gives ~2 weeks submergence tolerance; bred into a major variety [S77] | n/f | n/f | n/f | Very high | **High** technically, low novelty |
| 12 | Southeast Asian pharmacopoeias (Jamu; Vietnam/Laos; Kenyah of Borneo) | KNApSAcK Jamu, 3,138 formulas (web) [D9]; VIETHERB [D11] | Bioassays (raw data not public) | Kenyah consensus index tracked antiplasmodial activity [S16] | No collection-level advantage in Vietnam/Laos [S4]; Thai traditional combinations antagonistic in antioxidant assay [S88] | See section A | n/f | Low to moderate | **Medium** |
| 13 | Balinese subak water-temple scheduling; Southeast Asia; centuries old | Model code in supplement; satellite images commercial [S75] | Evolutionary-game model against satellite patch statistics | Local copying of schedules evolves toward a near-optimal pest/water trade-off; explains Green Revolution pest outbreaks [S75] | Power laws have other causes; temple hierarchy not modelled [S75] | n/a | Generality beyond Bali untested [S75] | Low | **Medium-high** |
| 14 | Egyptian blue pigment; Egypt; antiquity | None | Electronic-structure screening of related silicates | Exceptional near-infrared emission (910 nm, 10.5% yield) [S73]; nanosheets for bioimaging [S73] | n/f | n/a | n/f | Low | **Low-medium** |
| 15 | Pharaonic and Bedouin remedies; North Africa and West Asia | None machine-readable found | — | Frankincense plus myrrh oils: synergy or additivity, no antagonism [S47]; Sinai ethno-directed plants beat random [S6] | n/f | [S6] counts not retrieved | n/f | Low | **Low** |
| 16 | Southern and Eastern African medicinal floras | ANPDB, >11,000 compounds with traditional-use metadata, full download stated [D4]; ETM-DB, 1,054 herbs, 573 multi-herb prescriptions (web) [D5] | ChEMBL; antiplasmodial data | 49% of 134 selected taxa antiplasmodial [S18]; over-used orders are chemically diverse [S14] | Hoodia: no effect, adverse signs [S55]; Sutherlandia: no HIV benefit, more infection days [S56]; "very little connection between frequency of use and efficacy" [S24] | See section A | n/f | Low | **High** for ANPDB statistics |
| 17 | African staple crops: sorghum landraces vs Striga; cassava detoxification | Sorghum genotypes public per [S79] (location not checked) | Genome–environment association | Resistance alleles in landraces track parasite occurrence, with trade-offs [S79] | Konzo outbreaks when drought forced short-cut cassava processing [S64] | n/f | n/f | Moderate | **High** (sorghum), **low** (cassava) |
| 18 | Oceania: Samoan mamala; kava; Aboriginal Eremophila and spinifex | None reachable; Eremophila metabolomics of 291 specimens described [S87] | — | Prostratin from a healers' remedy reactivates latent HIV without tumour promotion [S85]; spinifex nanocellulose (search summary only) | Kava hepatotoxicity cases and a 2002 German ban [S61] | 12 of 56 Aboriginal-medicine extracts antibacterial, no baseline [S27] | n/f | Low | **Low** |
| 19 | Native North American medicinal flora | NAEB (host unreachable here) | Phylogeny; ChEMBL | Family use is non-random and fits defensive chemistry [S19]; Cree importance ranking tracks pharmacology [S29] | Echinacea: no demonstrated benefit [S53]; saw palmetto: no effect [S60] | 85% of 100 British Columbia extracts antibiotic, no baseline [S20] | n/f | Low | **Medium-high** if data obtained |
| 20 | Northwest Coast and Arctic practices: Kisameet clay, clam gardens, Alaska Native ferments | None | — | Clay kills resistant hospital pathogens in vitro [S83]; clam gardens hold 4× butter clams and 2× littlenecks [S82] | Botulism [S63] | n/a | n/f | Low | **Low** |
| 21 | Mesoamerican materials: Maya blue, rubber, lime plaster | None | Electronic-structure and molecular modelling (already used [S70]) | Maya blue stability is steric shielding of indigo in clay channels, which led to a zeolite–indigo pigment [S70]; morning-glory juice crosslinks latex [S71]; bark extracts toughen plaster [S72] | Role of oxidised indigo contested [S70] | n/a | Structure–durability "remain open questions" (2010) [S70] | Low | **Medium** (Maya blue) |
| 22 | Maize: nixtamalization; Sierra Mixe landrace; Mesoamerica | Not checked | Metagenomics | Alkaline processing is necessary for niacin bioavailability [S84]; landrace mucilage hosts nitrogen fixers supplying 29–82% of nitrogen [S80] | n/f | n/a | n/f | Moderate | **Medium** |
| 23 | Mesoamerican medicinal flora (Popoluca; Belize healers; 16th-c. Florentine Codex) | MAMPDB, 12,537 use-records, 2,188 taxa (download not found) [S28]; Digital Florentine Codex searchable text [D17] | Bioassay literature | Belize: 4 of 31 healer plants vasorelaxant vs 0 of 32 random [S5] | n/f | See section A | Effectiveness data lacking for widely used "safe" taxa [S28] | Low | **Medium** |
| 24 | Amazonian dark earth; Amazon; pre-Columbian to present | Soil data in supplement (3,532 samples); remainder community-owned [S76] | Remote-sensing prediction | Intentional creation documented; 9–22 vs 6–10 kg C/m² [S76] | Biochar, its modern derivative: no yield gain in temperate zones (search summary) [S66] | n/a | Extent and carbon inventory unknown [S76] | Low: 63 records | **Low-medium** |
| 25 | South American remedies: ayahuasca; Croton lechleri; Brazilian antimalarials | Not checked | — | Crofelemer approved after a 376-patient trial [S86]; ayahuasca pairs an orally inactive hallucinogen with enzyme inhibitors [S49] | A widely used "preventive" root was inactive against blood-stage parasites [S7] | ~20% of <50 traditional plants vs ~1% of 300 random [S7] | n/f | Low | **Low-medium** |

**Coverage check.** Every listed region has at least one row. Two sub-cells came up empty:
- **West Asia (Mesopotamian, Persian, Arabic texts):** searched, nothing with usable data found. PubMed queries tried: "Babylonian OR Mesopotamian medicine plants pharmacological evaluation cuneiform"; "ancient remedy … medieval Arabic OR Persian OR Avicenna recipe tested"; "Ebers papyrus remedies pharmacological evaluation". The Leipzig Egyptian-medicine site returned 503.
- **Arctic:** searched, nothing with usable data found beyond the botulism survey. Query tried: "Inuit medicinal plants Nunavik antimicrobial OR antidiabetic evaluation".

## A. Quantitative hit rates

**Concurrent or same-programme baselines**
- **NCI antitumour screen, 1960–74.** 10.4% of 20,525 species were active under "modified random" collection [S1][S2].
  - Species in medicinal or poison compendia: 1.4–2.6× that rate.
  - Anthelmintics 29.3%; fish poisons 38.6%; arrow poisons 45.7% [S1] or 52.2% [S2].
  - Plants used against cancer in folklore: 1.7×.
  - Spjut's own caveats: the gain tracks toxicity, and widespread medicinal species were screened more thoroughly [S1].
- **Vietnam/Laos, same labs** [S4].
  - Collections: 28.5% active (n=692 ethnomedical) vs 31.0% (n=1,124 random).
  - Samples: 28.1% vs 22.2%.
  - Tuberculosis favoured Laos ethnomedical plants (9.4% vs 4.9%); malaria collections were worse (about 7% vs 13.1%).
  - Plants whose use matched the assay were not significantly better than random.
- **Belize vasorelaxation.** 4 of 31 ethno-directed vs 0 of 32 random [S5].
- **Brazil antimalarial.** About 20% of fewer than 50 traditional plants vs about 1% (3 of 300) random [S7].
- **Sinai antimicrobial.** 24 ethno-directed vs 36 random species; ethno-directed higher, counts not retrieved [S6].

**Historical baselines (weaker)**
- Anti-HIV: 30% for anti-infective leads vs 8.5% random, and 71.4% for antiviral-use plants [S9]; Belize 25% vs 6% [S8]; prairie plants 12 of 20 vs 13.9% across 37,500 species [S3].

**Phylogenetic and cross-cultural tests**
- Nepal, New Zealand and the Cape (about 20,000 species): hot nodes hold 60% more medicinal plants overall and 133% more per condition than random samples. One region's hot nodes predict another's at +17%, or +38% per condition. Drug-producing genera are enriched (P=0.001 against 1,000 random genus sets) [S10].
- South Africa: 7 over-used and 5 under-used orders of 55 [S14]; phylogenetic signal in up to 45% of 33 use categories, depending on the null model [S15].
- 13,790 congeneric plant pairs are more similar in use than 100,000 cross-family pairs (q<1e-4, no effect size; all authors were employees of one company) [S11].
- 80% of approved nature-derived drugs come from 17 families [S12].

**Consensus as predictor: conflicting**
- Supports: Kenyah of Borneo, 17 remedies [S16].
- Against: Maputaland, 23 species [S24].

**No baseline at all**
- 85% of 100 British Columbia extracts [S20]; 49% of 134 South African taxa [S18]; 12 of 56 Aboriginal-medicine extracts [S27].

## B. Is synergy a blind spot, and has anyone mined recipes for it?

**Evidence for**
- A compound with no activity alone (5'-methoxyhydnocarpin) strongly potentiates berberine by blocking an efflux pump; a single-compound screen would discard it [S36].
- Bald's eyesalve: garlic explains killing of free-floating bacteria but not biofilm activity, which requires the full mixture [S32].
- Piperine raises curcumin exposure 2000% in humans, a pharmacokinetic effect invisible in vitro [S48].
- Whole-plant Artemisia delayed resistance three-fold versus pure artemisinin in rodents [S37].
- In 200 antifungal pairs, 38 were synergistic and 92% of those involved just six "promiscuous" drugs [S43]. Synergy concentrates in a few potentiators.

**Evidence against**
- Systematic screens find synergy rare: 5.2% of 108,259 cancer combination–cell-line pairs [S45].
- In about 17,050 antibacterial tests there were 1,230 synergies against 1,354 antagonisms (about 7% each by my arithmetic); more than 70% were species-specific, and antagonism was the more prevalent after correction [S44].
- Approved cancer combinations can be explained by independent action without synergy [S46].
- Reviews warn that antagonism is under-reported and synergy over-called [S35][S51].
- Within the medieval corpus itself, aloe plus breast milk antagonised other ingredients [S34].
- Ayahuasca's enzyme inhibitors were additive, not synergistic [S49].
- WHO does not support whole-plant Artemisia (search summary) [S38].

**Studies that used historical combinations**
- Network analysis of the Lylye found honey plus bile, and honey plus frankincense/sumac, synergistic against E. faecalis [S34].
- A mutual-information model over 3,865 Chinese formulae yielded herb pairs with synergistic or antagonistic effects in angiogenesis assays [S41].
- Frequently co-prescribed herb pairs sit closer in the protein-interaction network than random pairs (computational only) [S42].
- Frankincense with myrrh [S47]; realgar–indigo formula [S39]; four Zulu combinations, three synergistic [S24].

**Verdict.** The blind spot is demonstrated for potentiators inactive alone, pharmacokinetic enhancers, and biofilm or whole-animal phenotypes. Its frequency is not measured. I found no study comparing synergy rates in historically co-prescribed pairs against matched random pairs at scale. The small positive studies have no random baseline and likely publication bias.

## C. Failures beyond the table

- **Controlled trials:** ginkgo did not prevent dementia in 3,069 people (hazard ratio 1.12) [S54].
- **"Secrets" that were ordinary:** soloists could not tell old Italian violins from new at better than chance, and 6 of 10 preferred a new one [S62].
- **Contested claims:** the Haya "preheated-air steel" claim was challenged on engineering grounds (search summary only).
- **Field-level critique:** ethnobotany "has fulfilled little of its promise" [S9]; a 2024 debate piece asks for experiments over description [S25].

## Ranked top 5

Criterion: open machine-readable data AND a compute-only check against independent present-day data AND an open question stated in a cited recent source. Only the first three meet all three.

1. **Cross-cultural plant-use statistics (rows 1, 16).** Data opened and confirmed [D1][D2][D3]. Check: ChEMBL/NPASS and phylogeny. Open question: does traditional indication predict indication-matched bioactivity once phylogeny, toxicity, abundance and study effort are controlled? [S4][S17][S22].
2. **Fermented-food metagenomes (row 5).** Data confirmed [D15]. Check: human metagenomes and gene-cluster databases. Open question: diversity "largely unexplored" [S81]. Caveat: sampling is Europe-heavy.
3. **Landrace genomes (rows 4, 11, 17).** Data public [S78][D13]. Check: field phenotypes and environmental layers. Open question: five untapped ancestral groups, uncaptured structural variants [S78]. Most crowded of the five.
4. **Historical recipe combinations against combination screens (rows 2, 6, 12).** Clear open question [S42][S34][S35]. Checks exist [D16]. Data criterion only partly met: Lylye is a PDF, formula databases are web-only or download-unverified. Main risk: combination screens cover drugs, not plant compounds.
5. **Traditional resource-management modelling (row 13).** Compute-only precedent and a stated open question [S75]. Data criterion partly met: code is in a supplement and the imagery was commercial.

## Dead ends

- Blocked or failed pages: tms.org (403), science.org (403), SciELO review of ethno-directed surveys (502), KNB dataset page (did not render), De Gruyter (405), Springer (login redirect), PubMed website (cookie wall; used the API instead).
- Zero-hit PubMed queries: "Hübsch Van Vuuren interactive antimicrobial…"; "herb pairs … frequently used pairs versus random"; "Maori medicinal plants rongoa antimicrobial screening"; "Hawaiian pharmacopoeia plant families over-utilized"; "Samoan medicinal plants pharmacological screening Cox"; "Saslis-Lagoudakis Pterocarpus phylogeny ethnobotany".

## Not verified

- **From memory, UNVERIFIED:** Roman marine concrete mineral growth (Jackson 2017); Sinai figures of 83% vs 42%; Cox's "86% of Samoan plants active"; NCI totals of 114,000 extracts from 35,000 species; Hawaiian over-use of alkaloid-poor families (Ford & Gaoue 2017); Shaman Pharmaceuticals' bankruptcy; all period dates not given in a cited abstract.
- **Search-engine summary only, paper not opened:** [S23] [S38] [S66]; Haya steel critique; spinifex nanocellulose; nanotube dispute; [D7] [D8] [D12] [D13] [D17]; NAEB per-family CSV export.
- **Title not confirmed:** [S52] (PMC3414217; I believe Miller & Su, Cell 2011).
- **Discrepancy:** arrow-poison rate is 45.7% in [S1] and 52.2% in [S2].
- **Data not opened:** Watkins portal files; ANPDB and ETCM downloads; sorghum genotypes; Enveda repo file names.
- **Not checked at all:** wootz reproduction paper (primary), quinine, reserpine, arsenic trioxide, digoxin, galantamine, Delhi iron pillar.

## Sources

**Hit rates and ethnobotany**
- S1 Spjut 2005: https://archive.org/download/biostor-159728/biostor-159728.pdf
- S2 Lewis & Elvin-Lewis 1995: https://archive.org/download/biostor-12963/biostor-12963.pdf
- S3 Kindscher 1998: https://archive.org/download/biostor-175167/biostor-175167.pdf
- S4 Gyllenhaal 2012: https://pmc.ncbi.nlm.nih.gov/articles/PMC3533514 (https://doi.org/10.3109/13880209.2011.634424)
- S5 Slish 1999: https://doi.org/10.1016/s0378-8741(98)00225-6
- S6 Khafagi 2000: https://doi.org/10.1016/s0378-8741(00)00164-1
- S7 Krettli 2001: https://doi.org/10.1590/s0074-02762001000800002
- S8 Balick 1990: https://doi.org/10.1002/9780470514009.ch3; figures quoted at https://www.culturalsurvival.org/node/4372
- S9 Bletter 2007: https://pmc.ncbi.nlm.nih.gov/articles/PMC2248176
- S10 Saslis-Lagoudakis 2012: https://pmc.ncbi.nlm.nih.gov/articles/PMC3465383
- S11 Domingo-Fernández 2023: https://pmc.ncbi.nlm.nih.gov/articles/PMC10494464
- S12 Zhu 2011: https://doi.org/10.1073/pnas.1107336108
- S13 Leonti 2017: https://doi.org/10.1016/j.jep.2016.12.044
- S14 Douwes 2008: https://doi.org/10.1016/j.jep.2008.07.040
- S15 Yessoufou 2015: https://doi.org/10.1111/1755-0998.12310
- S16 Leaman 1995: https://doi.org/10.1016/0378-8741(95)01289-3
- S17 Ernst 2016: https://doi.org/10.1038/srep30531
- S18 Clarkson 2004: https://doi.org/10.1016/j.jep.2004.02.011
- S19 Moerman 1991: https://doi.org/10.1016/0378-8741(91)90141-y
- S20 McCutcheon 1992: https://doi.org/10.1016/0378-8741(92)90036-q
- S22 Teixidor-Toneu 2018: https://doi.org/10.1038/s41477-018-0226-6
- S23 Holzmeyer 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7275773
- S24 van Vuuren 2015: https://doi.org/10.1186/s12906-015-0570-2
- S25 Leonti 2024: https://doi.org/10.1186/s13002-024-00697-6
- S27 Palombo & Semple 2001: https://doi.org/10.1016/s0378-8741(01)00290-2
- S28 Geck 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7411306/
- S29 Hall 2022: https://doi.org/10.3389/fphar.2021.511078
- S30 Staub 2016: https://doi.org/10.1016/j.phymed.2016.06.016

**Recipes and synergy**
- S31 Harrison 2015: https://doi.org/10.1128/mBio.01129-15
- S32 Furner-Pardoe 2020: https://doi.org/10.1038/s41598-020-69273-8
- S33 Orababa 2026: https://doi.org/10.1128/msphere.00494-26
- S34 Connelly 2020: https://pmc.ncbi.nlm.nih.gov/articles/PMC7018648
- S35 Caesar & Cech 2019: https://doi.org/10.1039/c9np00011a
- S36 Stermitz 2000: https://doi.org/10.1073/pnas.030540597
- S37 Elfawal 2015: https://doi.org/10.1073/pnas.1413127112
- S38 WHO 2019: https://www.who.int/news/item/10-10-2019-the-use-of-non-pharmaceutical-forms-of-artemisia
- S39 Wang 2008: https://doi.org/10.1073/pnas.0712365105
- S40 Lam 2010: https://doi.org/10.1126/scitranslmed.3001270
- S41 Li 2010: https://doi.org/10.1186/1471-2105-11-S11-S6
- S42 Wang 2021: https://doi.org/10.1093/bib/bbab106
- S43 Cokol 2011: https://doi.org/10.1038/msb.2011.71
- S44 Brochado 2018: https://pmc.ncbi.nlm.nih.gov/articles/PMC6219701/
- S45 Jaaks 2022: https://pmc.ncbi.nlm.nih.gov/articles/PMC8891012/
- S46 Palmer & Sorger 2017: https://doi.org/10.1016/j.cell.2017.11.009
- S47 de Rapper 2012: https://doi.org/10.1111/j.1472-765X.2012.03216.x
- S48 Shoba 1998: https://doi.org/10.1055/s-2006-957450
- S49 McKenna 1984: https://doi.org/10.1016/0378-8741(84)90003-5
- S51 van Vuuren & Viljoen 2011: https://doi.org/10.1055/s-0030-1250736
- S52 Artemisinin review: https://pmc.ncbi.nlm.nih.gov/articles/PMC3414217
- S88 Pratoomsoot 2020: https://doi.org/10.1159/000507606

**Failures and harms**
- S53 Karsch-Völk 2014: https://doi.org/10.1002/14651858.CD000530.pub3
- S54 DeKosky 2008: https://doi.org/10.1001/jama.2008.683
- S55 Blom 2011: https://doi.org/10.3945/ajcn.111.020321
- S56 Wilson 2015: https://doi.org/10.1371/journal.pone.0128522
- S57 Nelson 2017: https://doi.org/10.1021/acs.jmedchem.6b00975
- S58 Saper 2004: https://doi.org/10.1001/jama.292.23.2868
- S59 Ng 2017: https://doi.org/10.1126/scitranslmed.aan6446
- S60 Bent 2006: https://doi.org/10.1056/NEJMoa053085
- S61 Teschke 2010: PubMed ID 20720265
- S62 Fritz 2014: https://doi.org/10.1073/pnas.1323367111
- S63 Chiou 2002: https://doi.org/10.3402/ijch.v61i1.17405
- S64 Mlingi 2011: https://doi.org/10.1016/j.fct.2010.09.017
- S65 Jull 2015: https://doi.org/10.1002/14651858.CD005083.pub4
- S66 Jeffery 2017: https://doi.org/10.1088/1748-9326/aa67bd

**Materials, farming, food**
- S67 Seymour 2023: https://doi.org/10.1126/sciadv.add1602
- S68 Yang 2010: https://doi.org/10.1021/ar9001944
- S69 Verhoeven work summarised at https://www.tf.uni-kiel.de/matwis/amat/iss/kap_a/illustr/ia_4_2.html; Reibold 2006: https://doi.org/10.1038/444286a
- S70 Giustetto 2005: https://doi.org/10.1021/jp048587h; Dejoie 2010: https://arxiv.org/abs/1007.0818; Rondão 2010: https://doi.org/10.1021/jp907718k
- S71 Hosler 1999: https://doi.org/10.1126/science.284.5422.1988
- S72 Rodriguez-Navarro 2023: https://doi.org/10.1126/sciadv.adf6138
- S73 Accorsi 2009: https://doi.org/10.1039/b902563d; Selvaggio 2020: https://doi.org/10.1038/s41467-020-15299-5
- S74 Hicyilmaz 2012: https://www.iitk.ac.in/nicee/wcee/article/WCEE2012_2691.pdf
- S75 Lansing 2017: https://pmc.ncbi.nlm.nih.gov/articles/PMC5488911/
- S76 Schmidt 2023: https://pmc.ncbi.nlm.nih.gov/articles/PMC11320335/
- S77 Xu 2006: https://doi.org/10.1038/nature04920
- S78 Cheng 2024: https://pmc.ncbi.nlm.nih.gov/articles/PMC11338829/; portal https://wwwg2b.com/
- S79 Bellis 2020: https://doi.org/10.1073/pnas.1908707117
- S80 Van Deynze 2018: https://doi.org/10.1371/journal.pbio.2006352
- S81 Carlino 2024: https://doi.org/10.1016/j.cell.2024.07.039
- S82 Groesbeck 2014: https://doi.org/10.1371/journal.pone.0091235
- S83 Behroozian 2016: https://doi.org/10.1128/mBio.01842-15
- S84 Suri & Tanumihardjo 2016: https://doi.org/10.1111/1541-4337.12216
- S85 Korin 2002: https://pmc.ncbi.nlm.nih.gov/articles/PMC155166
- S86 Frampton 2013: https://doi.org/10.1007/s40265-013-0083-6
- S87 Gericke 2021: https://doi.org/10.1111/tpj.15448

**Datasets**
- D1 Duke databases: https://ndownloader.figshare.com/files/43363335 (CSV zip, CC0); data dictionary https://ndownloader.figshare.com/files/43363338; record https://doi.org/10.15482/USDA.ADC/1239279
- D2 LOTUS frozen set: https://zenodo.org/records/7534071 (csv.gz, CC-BY 4.0)
- D3 Enveda: https://github.com/enveda/ethnobotany (MIT)
- D4 ANPDB: https://african-compounds.org (https://doi.org/10.1093/nar/gkaf1186)
- D5 ETM-DB: http://biosoft.kaist.ac.kr/etm (https://doi.org/10.1186/s12906-019-2634-1)
- D6 ETCM v2.0: http://www.tcmip.cn/ETCM2/front/#/ (https://doi.org/10.1016/j.apsb.2023.03.012)
- D7 TCMBank: https://tcmbank.cn/
- D8 IMPPAT 2.0: https://cb.imsc.res.in/imppat
- D9 KNApSAcK Jamu: http://kanaya.naist.jp/KNApSAcK_Family/ (https://doi.org/10.1155/2014/831751)
- D10 KampoDB: http://wakanmoview.inm.u-toyama.ac.jp/kampo/
- D11 VIETHERB: http://vietherb.com.vn/
- D12 World Checklist of Useful Plant Species: https://doi.org/10.5063/F1CV4G34
- D13 3K Rice Genomes: https://registry.opendata.aws/3kricegenome/
- D15 cFMD: https://github.com/SegataLab/cFMD
- D16 Combination screens: https://drugcomb.org/; https://gdsc-combinations.depmap.sanger.ac.uk/; https://github.com/AnaRitaBrochado/DrugInteractionsPipeline
- D17 Digital Florentine Codex: https://florentinecodex.getty.edu
