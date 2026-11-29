# Evidence file: survey records of unrepeatable events

**What this is.** The report of a background reader run on 2026-11-29, saved word for word apart from two mechanical edits: local scratch paths are replaced by `<scratchpad>/` and the checkout prefix is removed from repository paths. It is the output of an AI model, not a reviewed publication.

**Brief.** Channel survey: written, oral, carved or knotted records of events that cannot be observed again. Briefed with a fixed list of ten world regions to cover and a fixed ranking rule.

**How to read the sourcing.** The reader was told to tag every claim: a source it opened, a source seen only in a search summary, or recall. Those tags are the reader's own. Claims re-opened and confirmed by the coordinating session are listed in `../README.md` under "What was re-checked". Everything else here is unchecked beyond the reader's own tag.

---

# Channel brief: records of events that cannot be re-observed (pre-1900)

## How to read this

- **[n]** = a source I fetched and read in this task. **[sN]** = the claim comes only from a search-result summary of that URL; I did not open the page (or it was blocked). **UNVERIFIED** = from memory.
- Crowding figures are my own rough estimates from the author groups I met in the sources, not sourced counts.
- Feasibility: High = open data and compute only. Medium = partly open, or needs text extraction or language skills. Low = needs field, lab or community access, or there is no dataset.

## Headline

- The logic holds in a few well-checked cases: Earth-rotation history from eclipses [1], eruption dating from lunar-eclipse colour [7], the 1700 Cascadia date from Japanese tsunami records [10], SN 1181 → Pa 30 [12], and Nile flood suppression after eruptions [9].
- It fails most often in later compilations, in keyword or uncritical mining, and in retrospective or oral material. Measured error rates there run from about a third to over half.
- I found no channel-wide meta-analysis of reliability or of how often discoveries held up; only per-corpus numbers exist.
- Open machine-readable data is concentrated in climate, solar and eclipse series. Outside Europe and East Asia most candidates have no dataset at all.

## Candidate table (fixed field order)

| # | Record; region; period; size | Where the data live | Independent check | Documented success | Failures / controversies | Reliability number | Still open (per source) | Crowding (est.) | Feasibility |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Pre-telescopic eclipse records (Babylonian, Chinese, Arab, Greek, European). W Asia, E Asia, Europe. 720 BC–AD 1600. >180 Babylonian, 111 Chinese, 54 Arab, 11 Greek timings [1] | Tables S1–S14: https://doi.org/10.6084/m9.figshare.c.3579767 ; ΔT/length-of-day tables: http://astro.ukho.gov.uk/nao/lvm and https://hpiers.obspm.fr/eoppc/series/longterm/hmnao_a_2021.txt (text) [1][2] | JPL DE430 lunar ephemeris; tidal-friction prediction; VLBI since 1962 [1][2] | Stephenson, Morrison & Hohenkerk 2016, Proc R Soc A: day lengthens 1.78±0.03 ms/century vs 2.3±0.1 tidal; the long-term rate "cannot be measured directly from modern data" [1] | Japanese timings excluded (observed or calculated unclear); 10 BC eclipse dropped for circular dating; eclipses of −600 and −382 conflict with the fit [1] | A few outliers rejected per tradition [1]; <10% of original records survive [s1] | −600/−382 discrepancies; whether the ~1,500-yr oscillation is real; cause of non-tidal acceleration [1]. 2021 addendum reports ~14-century oscillation [s2] | 3–4 | High for re-analysis; new information needs new records |
| 2 | Babylonian Astronomical Diaries: commodity prices. W Asia. 582–61 BC, regular from 385 BC [s3]; 6 commodities, monthly [37] | xlsx, CC0: https://doi.org/10.34894/VJZ5Z9 [37]; texts: https://oracc.museum.upenn.edu/adsd/ [s4] | Astronomical retro-dating; ice-core volcanic series | None opened in this task | Earlier analyses criticised for not converting silver equivalents into prices [s3] | Of 417 dated diary records in vols I–III, 393 have edition text, 332 a translation [s4] | Not established from an opened source | ~3 | High technically; fails ranking criterion 3 |
| 3 | Nile flood records: Islamic Nilometer 622–1902; Ptolemaic flood quality, 96 years in 305–30 BC [9]. Egypt | Open file not located | Ice-core volcanic forcing; climate models [9] | Manning et al. 2017, Nat Commun: eruption-year floods 22 cm lower (p<0.01); eruptions associated with revolt onset [9] | Authors: documentary flood series "vulnerable to dating uncertainties" [9] | None found | Not established | 3–5 | Medium |
| 4 | Medieval lunar-eclipse brightness and dust-veil reports. Europe, W Asia, E Asia. 1100–1300; 180 European, 10 Middle Eastern, 199 East Asian accounts [s5] | https://zenodo.org/record/7652558 (zip 619.5 MB + readme, CC BY 4.0; contents not inspected) [6] | Bipolar ice-core sulfate, tree rings, aerosol models [7] | Guillet et al. 2023, Nature: refined dates of 5 stratospheric eruptions; 5 others tropospheric only [7]. Sigl et al. 2015, Nature: dust veils of 536, 626, 939 used as fixed age markers [8] | Earlier ice-core chronologies ran ~7 years off in the first millennium, partly from a tie to Vesuvius 79 CE [8] | Chroniclers recorded 51 of 64 European total lunar eclipses, 1100–1300 [5]; revised chronology good to <5 yr [8] | Ice-core dating and aerosol burden/altitude uncertainties; decadal–centennial response [7] | 2–3 | Medium–high |
| 5 | Sunspot group counts. Europe (+E Asia). 1610–2010; >1 million observations, 738 observers [s6] | TXT/CSV: DATA/GroupNumber/GNobservations_JV_V1-12.csv under https://www.sidc.be/SILSO/ [16] | F10.7, geomagnetic daily range [17]; cosmogenic isotopes [s7] | Usoskin et al. 2015, A&A: Maunder minimum confirmed as a grand minimum [s7] | Zolotova & Ponyavin 2015 claim of moderate–high activity rejected [s7]; Vaquero 2016 removed "a considerable number" of Maunder-minimum entries [15] | None found | Group-number reconstruction methods not mature; benchmark tests pending [17] | ≥8 | High |
| 6 | East Asian guest-star, aurora, comet records. China, Korea, Japan. ~2,000 yr | No open machine-readable catalogue verified | Remnant catalogues, expansion ages; tree-ring 14C; orbit integration | Schaefer 2023, MNRAS: records place the 1181 guest star where Pa 30 is the only notable source; peak V 0 to −1.4; visible 185 d [12]. Hayakawa 2017: 111 documents, aurora below 30° magnetic latitude, Sept 1770 [s8]. Halley: pre-837 orbit not recoverable from modern data alone [s9] | Text-search "new" aurorae: only one judged likely true [14]; 774 "red cross" read as supernova or aurora, re-read as halo [s10] | Supernova candidates: 5 certain, 4 probable, 5 spurious [s11]; "Mars at Xin": over half of 25 records wrong [40]; Han eclipses (127) "remarkably accurate" [s12] | Counterparts of the 369/386/393 guest stars [s13] | ≥6 | Medium |
| 7 | REACHES documentary climate database. China. 1644–1795; 49,714 records; 1,435 sites [4] | https://www.ncdc.noaa.gov/paleo/study/23410 ; https://doi.org/10.6084/m9.figshare.7039286 [4]; xlsx: https://www1.ncdc.noaa.gov/pub/data/paleo/historical/asia/china/reachesv3.xlsx [s14] | Tree rings, instruments (none run in the paper [4]) | None verified | Skewed to unusual events; clustered in Yellow/Yangtze plains; original text not supplied [4] | 6 of 9,130 checked characters affect interpretation (0.066%) [4] | No validation against independent series; not directly comparable to instruments [4] | 2–4 | High |
| 8 | Chinese locust records (AD 2–1911; >8,000) and gazetteer fauna (535 gibbon records, 420 gazetteers) [23][24] | PDF supplements only [23][24] | Stalagmite and multi-proxy temperature; modern range surveys | Tian et al. 2011, PNAS: locusts track dryness back to ~AD 500 [23]. Turvey et al. 2015, Proc B: gibbon collapse began before 1900; isolated populations lasted ~40 yr [24] | 73% of early-period years have no records; temperature link sensitive to detrending [23]; copying between gazetteer editions not addressed [24] | 11% of gibbon dates are ranges [24] | First 1,000 yr much less reliable [23]; predictive use untested [24] | 1–2 each | Medium |
| 9 | Seoul rain gauge from the Seungjeongwon Ilgi and Ilseongnok court diaries. Korea. 1778–1907; 47,480 days [22] | xlsx + netCDF: https://doi.org/10.5281/zenodo.11076768 [22] | Modern Seoul gauge [22] | Hong et al. 2024, Sci Data: gap-free daily series; ~1,200 mm/yr vs 1,418 mm (1991–2020) [22] | Older transcriptions disagree on 5,394 days; one is day-shifted in 1825–26 [22] | 7.5% of days wrong or missing in one diary alone [22] | Not validated against instruments or proxies; gauge undercatch [22]. Rest of the diary: <20% translated by 2017 [s15] | 2–3 | High |
| 10 | Kyoto cherry flowering (801–2005) and Lake Suwa freeze dates (1443–2014). Japan | https://ncei.noaa.gov/pub/data/paleo/historical/phenology/japan/kyoto2010temp.txt [s16]; Suwa: NSIDC lake-ice database + paper supplement [25] | Instrumental temperature | Sharma et al. 2016, Sci Rep: Suwa freeze trend 0.19 → 4.6 days/decade [s17] | Suwa 1682–1923 excluded as unreliable; 1505–1515 missing [25] | 242 of 572 Suwa years unusable (42%, my arithmetic from [25]); Torne River error ~2.1 d [25] | Continuity of the Kyoto series [s16] | Few; heavily reused | High, low novelty |
| 11 | Japanese tsunami chronicles (869 Jōgan; 1700 "orphan" tsunami). Japan / Cascadia | Narrative only | Tsunami deposits; ghost-forest tree rings [10] | Japanese records fixed Cascadia at ~9 pm, 26 Jan 1700 (Satake 1996, cited in [10]). Minoura 2001: 800–1,100-yr recurrence at Sendai, before 2011 [s18] | Recurrence estimates disagree (500–800 yr) [s18] | None | — | Many | Low |
| 12 | India felt-intensity catalogue. South Asia. 1636–2009; 570 earthquakes; 8,339 observations [s19] | HTML tables S1–S2: https://www.seismosoc.org/Publications/BSSA_html/bssa_100-2/2008328-esupp [26] | Instrumental magnitudes for 100 events [s19] | Szeliga et al. 2010, BSSA: intensity–magnitude–attenuation relations [s19] | >90% of events from the last two centuries [s19] | None | Not established | 2–3 | Medium–high |
| 13 | Stone inscriptions recording eclipses. India (+Cambodia, Sri Lanka, Nepal, Thailand) [27]. ~AD 400–1800; ~40,000 inscriptions surveyed; 340 lunar + 286 solar eclipses [s20] | No open dataset found | Eclipse canons | Five totality records used to bound Earth-rotation change [s20] | Some records differ sharply from computed eclipses; copper plates may carry interpolations [s20] | None | Only ~10% of epigraphy surveyed [s20]; possible Cambodian SN 1054 sighting unconfirmed [27] | 1–2 | Medium–low |
| 14 | Philippine typhoon chronology (1566–1900; 652 events) [s21]; mainland chronicles and inscriptions [28]. Southeast Asia | Inside the article; no separate dataset found | Tree-ring hydroclimate from ~1030 CE [28] | Lieberman & Buckley 2012: chronicle droughts of 1392–93 and 1410–11 match tree rings [28] | Chronicles used only as corroboration; series conflict [28] | None | Unexplained mismatches between records [28] | 1–2 | Medium–low |
| 15 | 19th-century documentary + gauge rainfall. Sub-Saharan Africa (+Algeria). 1801–1900; 90 regions; index −3 to +3 [21] | https://www.ncei.noaa.gov/pub/data/paleo/historical/africa/africa2001precip.txt (also .xls) [21] | Gauges; gridded GPCC [20] | Nicholson et al. 2012: extends African rainfall record to 1800 [s22] | Evaluation rests on ~10 yr overlap; reference data weak before 1900 [20] | None | Short-overlap validation [20] | 2–3 | High |
| 16 | Eclipses in oral traditions and king lists (Buganda, Bunyoro, Ankole, Kuba, Dahomey). Sub-Saharan Africa. A handful of cases [29] | None | Eclipse canons | None robust found | Conflicting identifications of the Ankole "Biharwe" eclipse [29]; volcanic dust can mimic eclipses; king lists stretch chronology [s23] | None | — | 0–1 | Low |
| 17 | Aboriginal oral traditions (coastal inundation, Budj Bim eruption, variable stars). Australia. 21 inundation stories [30] | None | Sea-level curve [30]; 40Ar/39Ar age 36.9±3.1 ka [s24] | Consistency claimed only (Nunn & Reid 2016) [30] | "Neither verified nor falsified" (Henige); "fantastical" (Hiscock); 19 of 21 stories from printed anthologies [30] | None | Whether the stories refer to the eruption at all [s24] | 2–3 | Low |
| 18 | Volcanic oral traditions (Pele–Hiʻiaka chants, Hawaiʻi; Kuwae, Vanuatu). Pacific | None | Tephra stratigraphy, 14C, ice cores | Swanson 2008, JVGR: chants fit a ~60-yr 15th-century eruption and caldera formation; geology "confirm[s] the essence" [31] | Called a speculative correlation in a USGS workshop [s25]; Kuwae–1450s link disputed on tephra chemistry [s26] | Oral traditions give sequence, not dates [s26] | Source of the ~1458 sulfate peak [s26] | Few | Low |
| 19 | Cascadia native earthquake stories (40 from 32 sources) [10]; Plains winter counts (>20; droughts 1777–1869) [11]. Indigenous N America | Tables in the papers | Japanese tsunami records, tree rings [10]; Drought Atlas, Army fort weather [11] | Ludwin et al. 2005, SRL: datable stories average 1701 vs true 1700 [10]. Gallo & Wood 2015: droughts "in agreement" with other data [11] | Date ranges span 1400–1825; up to 95% of traditions lost [10]; winter-count years can slip [11] | 9 of 40 stories datable [10] | — | Few | Low–medium |
| 20 | Hudson's Bay Company ship logs (ice index 1751–1870); Moravian Labrador readings (1771–1787). Arctic [s27] | Not verified open | Satellite-era ice; reanalysis | Catchpole & Faurer 1985: 1816 had the highest summer ice severity [s27] | None found | None | — | Few | Medium–low |
| 21 | Aztec annals: 12 earthquakes 1460–1542 [32]; 13 drought years 1332–1543 [s28]; Maya Dresden Codex eclipse table. Mesoamerica | None machine-readable | Tree-ring drought reconstructions; Spanish accounts; eclipse canons | Suárez & García-Acosta 2021, SRL: 1507 quake matched to friars' accounts [32]. Therrell et al. 2004, BAMS: tree rings match annal droughts [s28] | Location and size not recoverable [32]; Dresden table: observed vs computed contested, depends on calendar correlation [s29] | None | Other codices unexamined [32] | Few | Low |
| 22 | Khipu knotted cords (Open Khipu Repository). South America. Inka–colonial; 619 khipus, 54,403 cords [s30] | https://zenodo.org/records/18025748 (zip, 79.8 MB) [33]; https://github.com/khipulab/open-khipu-repository [34] | Colonial censuses; radiocarbon | Medrano & Urton 2018, Ethnohistory: six khipus match a 1670 census of ~132 tributaries [35] | Single case [35]; a 2026 preprint reports machine-learning clusters failing null-model tests [s30]; "giant" Rapaz khipu is 263 objects [34] | None | "Recording system remains undeciphered" [33] | 3–5 | High compute; weak check |
| 23 | El Niño documentary chronology, northern Peru. South America. 1550–1900; 59 El Niño years [36] | https://www.ncei.noaa.gov/pub/data/paleo/historical/southamerica/peru/readme-trujillo2008.txt [36] | Coral and tree-ring ENSO series | García-Herrera et al. 2008, J Climate: primary-source event list [36] | Quinn's earlier list: 42 events doubtful, ~25 to drop, 7 added (Ortlieb 2000) [s31] | See left | Not established | 2–3 | High, small |
| 24 | Grape-harvest dates. Europe. 1354–2007; 380 series, 27 regional composites [19] | https://www.ncei.noaa.gov/pub/data/paleo/historical/europe/europe2012ghd.txt (+.xls) [19] | Station temperatures [18] | Chuine et al. 2004, Nature: Burgundy 1370–2003; 2003 warmest [s32] | Keenan 2007 comment: poor indicators; many series inhomogeneous [s32]; correlations degrade c. 1900 [18] | Mean inter-regional r = 0.58 [18] | Homogeneity [s32] | High | High, low novelty |
| 25 | DOCU-CLIM documentary climate series. Global, mostly Europe. 1400–1880; 621 series; >100,000 values [20] | ASCII: https://boris-portal.unibe.ch/handle/20.500.12422/207 ; code: github.com/sbroennimann/DOCU-CLIM [20] | Forward models on BEST, HadCRUT5, GPCC [20] | Burgdorf et al. 2023, Sci Data: input to a reanalysis starting 1420 [20] | Outliers unfiltered; English-language search bias [20] | Most series r>0.5, mode 0.7–0.9 [20] | Unevaluated series; trend suitability; thin South America, Africa, Oceania (2 records) [20] | 1 consortium | High |

Also met but not tabled:
- Biraben plague list (see false discoveries).
- Global Historical Earthquake Archive 1000–1903 (INGV page shows no downloadable file [41]).
- CLIWOC ship logs 1750–1854 [s33].
- History of Marine Animal Populations fisheries data (116 MB CSV listed at USGS ScienceBase [s34]).

## Coverage check

| Cell | Result |
|---|---|
| Sub-Saharan Africa | Rows 15, 16. Also a Timbuktu chronicle meteor shower of Aug 1583 [s35]. Ethiopian chronicles: searched, nothing with usable data found. |
| North Africa and West Asia | Rows 1, 2, 3. |
| South Asia | Rows 12, 13. |
| East Asia | Rows 6–11. |
| Southeast Asia | Row 14. Burmese, Thai, Vietnamese and Javanese event datasets: searched, nothing with usable data found. |
| Oceania and Pacific | Rows 17, 18 (no datasets). |
| Europe | Rows 4, 5, 24, 25. |
| Indigenous North America and Arctic | Rows 19, 20. Inuit oral-history datasets: searched, nothing with usable data found. |
| Mesoamerica | Row 21. |
| South America | Rows 22, 23. |

## Channel-wide base rates

No channel-wide figure exists that I could find. Per-corpus numbers:

**Contemporaneous, institutional, dated records mostly check out**
- European chroniclers caught 51 of 64 total lunar eclipses (80%) [5].
- Han solar-eclipse reports (127) were judged "remarkably accurate" [s12].
- Babylonian and Chinese timings needed only a handful of outlier rejections [1].
- REACHES transcription error is 0.066% [4]. This measures digitisation, not source truth.

**Compilations and re-transcriptions are much worse**
- Lower Rhine/Meuse earthquake catalogues: 29 false events flagged against 15 retained for 700–1259 [s36]. The periods differ slightly, so the ratio is approximate.
- Quinn's El Niño list: 42 events doubtful [s31].
- Historical supernova candidates: 5 of 14 spurious (36%) [s11].
- "Mars at Xin" omens: over half of 25 wrong [40].
- Lake Suwa: 42% of years unusable [25].
- Earlier Seoul rainfall transcriptions: thousands of mismatched days [22].

**Keyword mining adds little**
- Of the presumed new Chinese aurorae from digital search, only one was judged likely true [14].

**Oral material**
- 9 of 40 Cascadia stories were datable, though those nine centred on the right year [10].

**Survivorship**
- Under 10% of ancient eclipse records survive [s1].
- Up to 95% of Cascadia oral traditions were lost before collection [10].

**Discoveries held up vs not**
I found no published rate. In the convenience sample here, which I chose partly for controversy, the tally is:
- Held: Earth-rotation history, 1700 Cascadia date, Guillet eruption dates, Maunder grand minimum, Nile–volcano link, SN 1181–Pa 30 ("strongly suggests").
- Overturned or seriously contested: see next section.
This is not a base rate.

## Best-documented false discoveries

1. **Seshat "moralizing gods" (Nature 2019).** Retracted July 2021 after a critique showed missing data had been coded as absence [38]. Beheim et al. put this at 61% of outcome data [s37].
2. **Biraben plague list.** 6,929 unsourced "outbreaks" were digitised and reused in PNAS, Sci Rep and others. Roosen & Curtis 2018 showed French-archive and urban bias (Paris 90 outbreaks, Soissons 3) and missing regions [3]. This is a critique, not a retraction.
3. **Giordano Bruno crater, 1178.** A Canterbury chronicle was read as a lunar impact (1976). Withers 2001 showed the required week-long meteor storm appears in no archive [39].
4. **Vesuvius 79 CE ice-core tie point.** It contributed to a ~7-year error in first-millennium ice-core dates, fixed in 2015 [8]. Similarly, the Kuwae eruption attribution for the 1450s sulfate is now disputed [s26].
5. **774 "red crucifix".** Proposed as a supernova or aurora behind the 775 radiocarbon spike; re-read as a halo display, probably of 776 [s10].
6. **Quinn El Niño chronology.** About 25 events proposed for deletion [s31].
7. **Maunder minimum revisionism.** The Zolotova & Ponyavin 2015 claim was rejected "at a high confidence level" [s7].
8. **Uncritical digital text search for aurorae and sunspots** [14].
9. **Eclipse dating of African king lists** [29].
10. **Still contested, not refuted:** Chuine 2004 grape-harvest reconstruction [s32]; Algol's period in the Cairo Calendar (I found no independent replication or rebuttal, and the authors acknowledge sceptics [s38]); Aboriginal 7,000-year sea-level memories [30].

## Ranked top 5

The criterion is strictly: open machine-readable data, an independent present-day check, and an open question stated in a cited recent source. More than five pass. I ordered the passers by how completely I verified each leg from an opened source and how recent the open-question source is, not by appeal.

1. **Sunspot group counts (row 5).** Data: CSV at SILSO [16]. Check: F10.7 and geomagnetic range [17]. Open: group-number methods unsettled [17] (2023). Caveat: crowded.
2. **Pre-telescopic eclipse records (row 1).** Data: figshare tables [1]. Check: ephemeris and tidal prediction [1][2]. Open: −600/−382 conflicts and the oscillation [1] (2016; 2021 addendum [s2]).
3. **DOCU-CLIM (row 25).** Data: ASCII [20]. Check: instrumental forward models [20]. Open: unevaluated series and regional gaps [20] (2023).
4. **Medieval lunar-eclipse reports (row 4).** Data: Zenodo, CC BY [6]. Check: ice cores, tree rings [7]. Open: dating and aerosol uncertainties [7] (2023). Caveat: I did not open the archive.
5. **Seoul 1778–1907 rain gauge (row 9).** Data: Zenodo xlsx/netCDF [22]. Check: modern gauge [22]. Open: no instrumental or proxy validation yet [22] (2024).

Runners-up that also pass: REACHES (row 7; open-question source is from 2018), African rainfall (row 15), grape-harvest dates (row 24).

Exciting candidates that fail the criterion:
- **Khipu (row 22).** Open data, but the independent check is one census match.
- **SN 1181-type guest stars (row 6).** No open catalogue verified.
- **Babylonian prices (row 2).** Open CC0 data, but I opened no recent source stating an open question.
- **Oral traditions (rows 16–19).** No datasets; several claims are judged unfalsifiable.
- **Unread corpora.** The Seungjeongwon Ilgi bulk is under 20% translated [s15]. Akkadian machine translation reaches BLEU-4 of about 37 [s39]. Neither is science-ready data yet.

## Dead ends and failed queries

**Blocked pages**
- old.narit.or.th (Pankenier 2012 PDF) did not resolve. It needs to be allowed in the session's network settings.
- nature.com redirected to a login.
- PMC returned a captcha for the Guillet and Manning pages; I used alternates.
- pubs.usgs.gov and academic.oup.com returned 403.
- geosociety.org and a seismosoc.org news page returned 404.
- docta.ucm.es returned 503.
- The IRD repository (Ortlieb 2000 PDF) was in maintenance.

**Queries with no usable result**
- "Huang Yi-long Mars lingering in Xin 23 records 17 fabricated"
- "Japanese solar eclipse records fraction predicted not observed"
- "fake earthquakes historical catalogues percentage"
- "Southeast Asia chronicles eclipses earthquakes … Đại Việt sử ký typhoon drought dataset"
- "Ethiopian chronicles eclipses famine Pankhurst data"
- "Inuit oral history climate … Arctic historical data"
- "documentary data reliability … spurious events percentage"
- "Old Weather results reanalysis"

## Not verified

- Every [sN] item rests on search summaries only.
- Crowding counts are my estimates.
- Huang Yi-long's "17 of 23 Mars-at-Xin records false" is from memory (UNVERIFIED). What I found instead is 25 records, over half wrong, from a popular article [40].
- I recall the Roda nilometer series circulating in statistics packages (UNVERIFIED); I located no open file.
- I recall studies linking Babylonian prices to eruptions (UNVERIFIED); none opened.
- Quinn's total event count, so no rejection fraction.
- Pankenier's exact error counts.
- Whether the Guillet archive contains a tabulated eclipse database.
- Full SILSO file URLs (inferred from relative paths on [16]).
- REACHES direct xlsx link and its 1368–1911 extension.
- Global Historical Earthquake Archive download route and licence (two pages disagree).
- CLIWOC and fisheries-database downloads.
- Minoura 2001 figures (secondary sources only).
- The 2026 arXiv preprints on khipu and diary dating (not peer reviewed, not opened).
- A reported figure that ~58% of Dresden table dates cannot be eclipses; I could not pin the source page.

## Sources

**Fetched and read**
- [1] https://pmc.ncbi.nlm.nih.gov/articles/PMC5247521/
- [2] https://hpiers.obspm.fr/eoppc/series/longterm/hmnao_a_2021.txt
- [3] https://pmc.ncbi.nlm.nih.gov/articles/PMC5749453/
- [4] https://pmc.ncbi.nlm.nih.gov/articles/PMC6298253/
- [5] https://www.cam.ac.uk/research/news/medieval-monks-accidentally-recorded-some-of-historys-biggest-volcanic-eruptions
- [6] https://zenodo.org/record/7652558
- [7] https://archive-ouverte.unige.ch/unige:180043
- [8] https://www.whoi.edu/cms/files/sigl15nat_240284.pdf (pp. 1–3)
- [9] https://boos.berkeley.edu/pdf/ManningEtAl2017.pdf (pp. 1–3)
- [10] https://kamome.humboldt.edu/sites/default/files/ludwin_native_stories_cascadia.pdf (pp. 1–2)
- [11] https://www.mrcc.purdue.edu/files/resources/GreatPlainsResearch25-Gallo2015.pdf (pp. 1–3)
- [12] https://arxiv.org/abs/2301.04807
- [14] https://arxiv.org/abs/1711.05132
- [15] https://arxiv.org/abs/1609.04882
- [16] https://www.sidc.be/SILSO/groupnumberv3
- [17] https://arxiv.org/abs/2301.02084
- [18] https://cp.copernicus.org/articles/8/1403/2012/
- [19] https://www.ncei.noaa.gov/pub/data/paleo/historical/europe/europe2012ghd.txt
- [20] https://pmc.ncbi.nlm.nih.gov/articles/PMC10290071
- [21] https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/noaa-historical-12201/html
- [22] https://pmc.ncbi.nlm.nih.gov/articles/PMC11143334/
- [23] https://pmc.ncbi.nlm.nih.gov/articles/PMC3167559
- [24] https://pmc.ncbi.nlm.nih.gov/articles/PMC4632630
- [25] https://pmc.ncbi.nlm.nih.gov/articles/PMC4844970
- [26] https://www.seismosoc.org/Publications/BSSA_html/bssa_100-2/2008328-esupp
- [27] https://www.cambridge.org/core/journals/proceedings-of-the-international-astronomical-union/article/stone-inscriptions-from-south-asia-as-sources-of-astronomical-records/81A752BD4E17E4CA178E09149354F367
- [28] https://www.cambridge.org/core/journals/modern-asian-studies/article/impact-of-climate-on-southeast-asia-circa-9501820-new-findings/4EA47A9F9791A563B829EE6ACABAAC66
- [29] https://www.cambridge.org/core/journals/comparative-studies-in-society-and-history/article/day-was-of-sudden-turned-into-night1-on-the-use-of-eclipses-for-dating-oral-history/464F2A1DBE397F0F2C221318A1004E44
- [30] https://www.sciencenews.org/article/handed-down-tales-tell-ancient-sea-level-rise
- [31] https://www.usgs.gov/publications/hawaiian-oral-tradition-describes-400-years-volcanic-activity-kilauea
- [32] https://www.sciencenews.org/article/earthquake-pictogram-oldest-known-account-americas
- [33] https://zenodo.org/records/18025748
- [34] https://www.cambridge.org/core/product/2736F37CFEC0FD9A041B6B92B8D5BEA5/core-reader
- [35] https://news.harvard.edu/gazette/story/2017/08/a-students-mines-voices-from-the-incan-past
- [36] https://www.ncei.noaa.gov/pub/data/metadata/published/paleo/json/noaa-historical-6210.json
- [37] https://b2find.eudat.eu/dataset/6fccc2f4-624c-5d32-9a39-a72d080c4b25
- [38] https://retractionwatch.com/2021/07/07/critique-topples-nature-paper-on-belief-in-gods/
- [39] https://science.nasa.gov/earth/moon/what-medieval-witnesses-saw-was-not-big-lunar-impact-grad-student-says/
- [40] https://www.theworldofchinese.com/2020/08/sky-signal
- [41] https://data.ingv.it/en/dataset/73

**Search-summary only (page not opened)**
- [s1] https://pmc.ncbi.nlm.nih.gov/articles/PMC5247521/ (survival figure, via search summary)
- [s2] https://ui.adsabs.harvard.edu/abs/2021RSPSA.47700776M
- [s3] https://blogs.soas.ac.uk/librariannews/2014/07/24/commodity-prices-in-ancient-babylon-385-61-bc/ ; https://www.cambridge.org/core/product/F53BE9CBAFCF85C408AC3D840B529C5A/core-reader
- [s4] https://oracc.museum.upenn.edu/adsd/ ; https://arxiv.org/pdf/2610.34297
- [s5] https://pmc.ncbi.nlm.nih.gov/articles/pmid/37020006
- [s6] https://arxiv.org/pdf/1609.04882
- [s7] https://arxiv.org/pdf/1507.05191
- [s8] https://arxiv.org/pdf/1711.00690
- [s9] https://www.nature.com/articles/314587a0 ; https://ui.adsabs.harvard.edu/abs/2021Icar..36414278N/abstract
- [s10] https://arxiv.org/abs/1508.07955
- [s11] https://arxiv.org/pdf/1202.0245
- [s12] https://www.yunnanexplorer.com/bibliography/publication/pankenier2012
- [s13] https://arxiv.org/pdf/2007.01013
- [s14] https://paleo.ltrr.arizona.edu/json/noaa-historical-23410.json
- [s15] https://www.koreajoongangdaily.com/lifestyle/can-ai-interpret-ancient-texts-algorithm-could-help-speed-up-translation-of-joseon-court-records/10970030
- [s16] https://ncei.noaa.gov/pub/data/paleo/historical/phenology/japan/kyoto2010temp.txt ; https://ourworldindata.org/data-insights/japans-cherry-trees-have-been-blossoming-earlier-due-to-warmer-spring-temperatures
- [s17] https://pubs.usgs.gov/publication/70170590
- [s18] https://www.aist.go.jp/pdf/aist_e/synthesiology_e/vol5_no4/vol05_04_p241_p250.pdf ; https://irides.tohoku.ac.jp/media/files/publications/51approaches_en/51Approaches_Chap03.pdf
- [s19] https://core.ac.uk/download/51140438.pdf ; https://pubs.usgs.gov/publication/70042312
- [s20] https://www.downtoearth.org.in/news/study-of-ancient-eclipses-can-unveil-past-climate-trends-59817 ; https://www2.nao.ac.jp/%7Emitsurusoma/gendai4/vahia1.pdf
- [s21] https://docta.ucm.es/entities/publication/c02d5eaa-070b-4fe0-8206-548303a49f77/full
- [s22] https://mdsoar.org/items/44a6a6f5-2d51-46c9-b00c-c644d8a78457
- [s23] https://cambridge.org/core/journals/history-in-africa/article/volcanic-dust-in-the-atmosphere-and-the-interpretation-of-african-eclipse-traditions/5A38D8415A8FC1456E782165315CD504 ; https://www.doi.org/10.1017/S0021853700013220
- [s24] https://pursuit.unimelb.edu.au/articles/victoria-s-volcanic-history-confirms-the-state-s-aboriginal-inhabitation-before-34-000-years
- [s25] https://pubs.usgs.gov/of/2017/1043/ofr20171043.pdf
- [s26] https://ui.adsabs.harvard.edu/abs/2019NatSR...914437H ; https://link.springer.com/10.1186/s13617-023-00138-1
- [s27] https://journalhosting.ucalgary.ca/index.php/arctic/article/view/65173 ; https://cp.copernicus.org/articles/21/877/2025/
- [s28] https://bpb-us-e1.wpmucdn.com/wordpressua.uark.edu/dist/1/224/files/2017/09/2004_Therrell_Stahle_Aztec-drought-and-the-curse-of-One-Rabbit.pdf
- [s29] https://www.discovermagazine.com/the-ancient-maya-used-the-dresden-codex-to-predict-solar-eclipses-with-impressive-accuracy-48217
- [s30] https://arxiv.org/abs/2607.00185 ; https://arxiv.org/pdf/2610.38580
- [s31] https://docta.ucm.es/bitstreams/ec0dd2c6-d639-4466-9e93-5e167dcad867/download
- [s32] https://link.springer.com/article/10.1007/s00704-006-0197-9 ; https://www.nature.com/articles/432289a.pdf ; 2019 inhomogeneity paper: Clim. Past 15, 1485–1501 (URL not captured)
- [s33] https://b2find.eudat.eu/dataset/a75896b3-833a-5b8e-9d7f-4833525b011a
- [s34] https://sciencebase.gov/catalog/item/5707eed5e4b06fa6ac6644f8
- [s35] https://en.wikipedia.org/wiki/Mahmud_Kati
- [s36] https://njgjournal.nl/index.php/njg/article/view/12495
- [s37] https://pure.mpg.de/pubman/item/item_3241739_7/component/file_3241750/Beheim_Corrected_PsyArXiv_2019.pdf
- [s38] https://www.helsinki.fi/en/news/climate-change/ancient-egyptians-described-algols-eclipses
- [s39] https://academic.oup.com/pnasnexus/article/2/5/pgad096/7147349
