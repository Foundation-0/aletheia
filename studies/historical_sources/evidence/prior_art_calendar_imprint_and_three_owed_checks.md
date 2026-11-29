> Editor's note. Reader: an AI model with a cap of 45 searches, asked to tag every claim as opened, seen in a summary only, or recalled. The text below is word for word, except that local folder paths have been shortened to `<scratch>/` and `<local checkout ...>`.

## Summary

**The report file was not written.** The Write tool refused it ("Subagents should return findings as text, not write report files"), and I did not work around that. The full report follows this summary; save it to `<scratch>/prior_art_calendar/REPORT.md` yourself if you want it on disk (the folder exists and is empty).

**Searches used: 45 of 45** (34 web searches, 7 PubMed queries, 2 database API queries, and 2 Elicit calls that were refused but counted anyway).

**Question A verdicts**

- **Tested before on Kyoto: not found.** Aono & Kazui (2008) and Aono & Saito (2010), both opened, convert party dates straight to day of year and name only observer subjectivity and location as error sources. https://omu.repo.nii.ac.jp/record/709/files/2010000032.pdf
- **Tested before on grape harvest dates: not found.** Social setting of the ban is well recognised (Daux et al. 2012; Labbé et al. 2019), but I found no weekday or feast-day test. Guerreau (1995) and Labbé & Gaveau (2011, 2013) could not be read. https://cp.copernicus.org/articles/8/1403/2012/cp-8-1403-2012.pdf
- **Mechanism known in neighbouring fields: yes.** Best source: Sparks, Huber & Tryjanowski (2008), 44% of bird-phenology records on weekends against 28.6% expected, https://doi.org/10.1007/s00484-008-0146-7. For a Japanese cycle: Hira et al. (1998, BMJ), Kyoto hospital discharges by rokuyō day.

**Other points from A**

- By my count from the NOAA-archived data file, 448 of 695 pre-1880 Kyoto values (64%) are coded as viewing-party dates, and the code is published per year.
- Beaune dates for 1507–1699 are derived from twice-weekly chapter meetings plus a fixed offset, so a weekday pattern there is built in by the reconstruction.
- Lake Suwa data for 1682–1923 were dropped partly because the ceremony date was often substituted for the ice date.
- Scholarly sources confirm day selection for imperial outings, katatagae, monoimi seclusion and a 1022 ceremony postponed for a calendrically inauspicious day. None ties these to blossom viewing specifically. Rokuyō is weakly sourced and appears to be a late, lunar-date-derived cycle.

**Question B.** Bandt (2019) opened: β = p123 − p321; τ = p123 + p321 − 1/3; γ = p213 + p231 − p132 − p312; δ = p132 + p213 − p231 − p312. β, γ and δ vanish for reversible processes; τ does not. No irreversibility test on Kyoto, grape harvest, Nile or ice-date records was found; the closest is Franke & Donner (2017) on annual tree-ring and varve records.

**Question C.** No solution, impossibility proof or substantial progress found. Knuth's note is unchanged since 22–23 April 2026 ("none are yet known"; "I'm stuck"); the ringing-theory archive, arXiv and MathOverflow show nothing. ringing.org, The Ringing World and complib were not checked.

**Question D.** Kyoto: not found. Grape harvest dates: yes. Meier et al. (2007) report significantly later harvests one to two years after large tropical eruptions (abstract only).

---

# Prior-art search: human-calendar imprint in documentary date series, and three side questions

Search date: 29 November 2026.

## How to read this report

**Tags.** Every factual claim carries one of:

- **[OPENED]**: I fetched the page or PDF and read the text. PDFs were converted locally and read directly; HTML pages were read through a page-reading tool that returns extracts. "OPENED, abstract only" means only the abstract was accessible.
- **[SUMMARY]**: seen only in a search-result snippet.
- **[RECALLED]**: from memory, not verified in this session.
- **[MY COUNT]** / **[MY INFERENCE]**: something I computed or reasoned from an opened source; not a claim made by the source.

**Access failures that limit the conclusions.**

- Aono's own data page (atmenv.envi.osakafu-u.ac.jp) returned HTTP 503; web.archive.org is not reachable from this environment.
- Persée serves only page 1 of Guerreau (1995); the PDF endpoint returned 403.
- Cairn (Labbé & Gaveau 2011, 2013), HAL (Labbé & Gaveau, "Le goût de la récolte"), Wiley (Meier et al. 2007 full text), MDPI and the CAMPOP blog were blocked.
- The two Aono & Omoto J-STAGE papers (1993, 1994) downloaded but their Japanese text could not be extracted.

PubMed-derived items are attributed as "According to PubMed" with DOI links.

---

## Question A. Has the human-calendar imprint been tested or discussed?

### A1. Kyoto cherry-blossom series

**What the source papers say about what a "date" is**

- Aono & Kazui (2008, Int. J. Climatol. 28: 905–914) state the working assumption directly: "the dates, according to the Japanese lunar calendar, on which cherry-blossom viewing parties were held or on which the trees were observed to be full with flowers were compiled and then converted to the day of year (DOY) according the modern Gregorian calendar. We regarded these dates as the first dates in full-flowering status". [OPENED] https://omu.repo.nii.ac.jp/record/709/files/2010000032.pdf
- Their justification: *P. jamasakura* is in full flower "only for 2–4 days", and "the onset of full-flower status strongly brought about the motives for dwellers in Kyoto immediately to hold the parties", so the party date "seems to be considerably near to the first date in full-flower status". [OPENED] same URL
- Source mix in that paper: full-flowering dates for 601 years, "386 dates from old diaries, 87 from chronicles, 17 from Japanese poetry, and the rest from advertisements in daily newspapers", for 732 data points in total including earlier compilations. [OPENED] same URL
- The only error source they name for the historical dates: the larger pre-20th-century spread "was apparently caused by the large subjectivity with which the different individuals who wrote the diaries viewed the cherry tree flowering status, as well as by the different geographical points". [OPENED] same URL
- A text search of the whole paper finds no occurrence of "auspicious", "sexagenary", "moon", "taboo", "ritual", "schedul-", "postpon-" or "holiday"; "week" occurs only as "3 weeks"; "festival" only in the title of Sekiguchi (1969) in the references. The lunar calendar appears only as something to convert from. [OPENED] same URL
- Aono & Saito (2010, Int. J. Biometeorol. 54: 211–219) repeat the same assumption for AD 801–1400, adding 51 years ("24 days from old diaries, 13 from chronicles, and 14 from Japanese poetry") for 224 data points in the 9th–14th centuries. [OPENED, repository author manuscript] https://omu.repo.nii.ac.jp/record/710/files/2010000033.pdf
- For six years they estimate cherry dates from wisteria by regression (r² = 0.53, RMSE 3.4 d), noting wisteria is in full flower for about a week so "the uncertainty … might be larger". [OPENED] same URL
- That manuscript also contains no discussion of scheduling, auspicious days, lunar day or weekday (text search: no hits for auspic-, moon, taboo, schedul-, postpon-, sexagen-, ritual, custom, social). [OPENED] same URL
- Aono & Nishitani (2022, peony and iris in Kyoto) rank record types "in order of decreasing reliability": direct observations of full bloom, then "sightseeing excursions and parties", then "reports of gifts of the flowers", then poetry. This is an explicit admission that party dates are a weaker proxy, but still with no calendar analysis. [OPENED] https://omu.repo.nii.ac.jp/record/12751/files/2022000171.pdf
- Aono & Omoto (1994): "Dates given as cherry blossom festivals in old diaries and chronicles are assumed as full flowering dates of Prunus jamasakura". [SUMMARY] https://www.jstage.jst.go.jp/article/agrmet1943/49/4/49_4_263/_article/references/-char/ja

**How much of the series is party dates**

The NOAA-archived data file (`KyotoFullFlower7.xls`) defines these data type codes: 0 modern; 1 "from diary description about full-bloom"; 2 "from diary description about cherry blossom viewing party"; 3 "from diary description about presents of cherry twigs from party participants"; 4 "title in Japanese poety" [sic]; 8 from wisteria; 9 from kerria. [OPENED] https://www.ncei.noaa.gov/pub/data/paleo/historical/phenology/japan/LatestVersion/KyotoFullFlower7.xls

| Data type code | All dated years (812–2015) | Before 1880 |
|---|---|---|
| 0 modern | 124 | 0 |
| 1 direct full-bloom description | 166 | 164 |
| 2 viewing party | 454 | 448 |
| 3 gifts of twigs | 30 | 30 |
| 4 poetry | 39 | 39 |
| 8 wisteria / 9 kerria | 11 / 3 | 11 / 3 |
| Total | 827 | 695 |

So about 64% of pre-1880 values (448 of 695) are dates of a social event, not of a direct phenological description. [MY COUNT from the opened file] The type code is published per year, so a party-versus-description contrast is possible without new archival work. [MY INFERENCE]

**Later users of the series**

- Pausas (2025, New Phytologist 247: 2495–2498) runs a change-point analysis (shift at about 1890) and discusses urban heat, tree management and replanting as non-climatic influences; it has no calendar, festival or scheduling discussion. [OPENED] https://pmc.ncbi.nlm.nih.gov/articles/PMC12371147
- The Met Office summary of Christidis, Aono & Stott (2022) describes the data as "indicating the dates on which cherry blossom viewing parties had been held or other observations of peak blossom". [SUMMARY] https://www.metoffice.gov.uk/about-us/news-and-media/media-centre/weather-and-climate-news/2022/kyoto-cherry-blossom-dates-shifted-by-human-influence
- A popular essay (A. Kaurov, 8 May 2026) says the clerk wrote the date "because the court was scheduling a blossom-viewing party" and that such records "confound several things at once", but tests nothing. [OPENED] https://reckoningscience.org/accidental-climate-science/
- EGU26-4208 (Hasegawa et al. 2026) uses the cherry series as the reference for a multi-proxy cold-season reconstruction, with no source criticism of the dates. [OPENED] https://meetingorganizer.copernicus.org/EGU26/EGU26-4208.html

**Tested against lunar day or the sexagenary cycle?** Five searches (three English, two Japanese, covering sexagenary / auspicious day / day of week / lunar month / 暦注 / 物忌 / 吉日 / 干支) returned no study testing the Kyoto dates against any calendar cycle, and no paper that even raises the possibility. **Not found.**

### A2. European grape-harvest-date (GHD) series

- **Daux et al. (2012, Clim. Past 8: 1403–1418)** has a section "Scheduling of the grape harvest". Before the Revolution owners "had to wait for a public order to harvest ('ban des vendanges')"; "The harvest date was a considered seigniorial or municipal decision". It notes harvests "may be purposely delayed or brought forward because of the socio-political context" and that "Estimating an average error on GHD connected to socio-political events is a priori impossible because the distribution of these events does not follow an identifiable probability law." [OPENED] https://cp.copernicus.org/articles/8/1403/2012/cp-8-1403-2012.pdf
- Its only calendar treatment is Julian-to-Gregorian: dates before 1583 "were added by 10 days for the 16th century, 9 days for the 15th century and 8 days for the 14th century". The text contains no occurrence of "Sunday", "weekday", "day of the week", "feast", "holiday" or "Republican". [OPENED] same URL
- **Labbé et al. (2019, Clim. Past 15: 1485–1501, Beaune 1354–2018)** states "setting the vintage ban is a social outcome and does not depend only on the observation of the full maturity of grapes", and that the council also considered "the availability of day labourers coming from outside" and "military threats and plague outbreaks". [OPENED] https://cp.copernicus.org/articles/15/1485/2019/cp-15-1485-2019.pdf
- **A built-in weekly structure in Beaune, 1507–1699.** The harvest date is inferred from the last chapter meeting before the harvest vacation: "As church chapter meetings took regularly place twice a week, 3 d were added to the date of the last meeting to assess the harvest date." From 1583, when the books show when food for labourers was organised, "it was assumed that the harvest began 8 d later." [OPENED] same URL
- So for that segment the published dates are a fixed offset from a twice-weekly meeting schedule; a weekday test would detect the reconstruction method, not vintners' behaviour. [MY INFERENCE]
- The Labbé paper has no occurrence of "Sunday", "weekday", "day of the week" or "holiday" ("Feast" only in a book title). [OPENED] same URL
- **Garnier (Besançon 1525–1847, French-language article)**: dates known to be set for military or health reasons are 8% of the series; adding years without harvest for the same reasons (17%) gives 25%: "un quart de la série des bans de vendanges n'aurait aucun rapport avec le contexte climatique". No mention of dimanche, lundi, jours de la semaine or fêtes; the Republican calendar appears only as the etymology of "vendémiaire". [OPENED] https://thema.umlp.fr/ifc/pdf/IFC44_Art02.pdf
- **Wetter & Pfister (2013, Clim. Past 9: 41–56)**, citing Labbé & Gaveau (2011): before 1535 the Dijon vineyards "were divided into a variable number of small local bans in which grape harvests began at different dates extending over a period of 13 days", and "Not until 1607 the municipal council considered grape maturity to be the most important parameter". [OPENED] https://cp.copernicus.org/articles/9/41/2013/cp-9-41-2013.pdf
- **Wetter & Pfister (2011, Clim. Past 7: 1307–1326, rye harvest dates)** is the closest explicit acknowledgement of calendar structure that I found:
  - the start of harvest after a tithe auction "depended on several factors such as the maturity of the crop, the observation of holidays and, most importantly, on weather conditions";
  - pre-1559 Basel dates are written relative to saints' days ("Friday after Margaret Day") and decoded with Grotefend;
  - in Louny (Brázdil & Kotyza 2000) wages were paid weekly on Saturdays, "Unlike the weekly payments customary in the Town of Louny … labourers in Basel were paid at the end of every single working day."

  No weekday distribution is tested. [OPENED] https://cp.copernicus.org/articles/7/1307/2011/cp-7-1307-2011.pdf
- **Meier et al. (2007, GRL 34: L20705)**: the abstract says nothing about weekdays or feast days. [OPENED, abstract only, as reproduced in the NOAA data file] https://www.ncei.noaa.gov/pub/data/paleo/historical/switzerland/meier2007grape.txt
- **Chuine et al. (2004, Nature 432: 289–290)**: the abstract says nothing on the subject. [OPENED, abstract only] https://www.nature.com/articles/432289a
- **Možný et al. (2016, Czech GHD)**: "Each town had a wine growers' guild that organized the beginning of the grape harvest"; no weekday discussion. [OPENED] https://cp.copernicus.org/articles/12/1421/2016/cp-12-1421-2016.pdf
- **Bonardi, Lorusso & Mastrovito (2019, Italy)**: no weekday discussion; it cites Guerreau (1995) and Garnier et al. (2011) as the methodological critiques of ban dates. [OPENED] https://iris.unive.it/retrieve/e3c87799-ddee-430b-9ce3-cf3efc2f1384/Article_Bonardi_Lorusso_Mastrovito_Rencontres%20du%20clos-vougeot_2019.pdf
- **Guerreau (1995), "Climat et vendanges (XIVe–XIXe siècles): révisions et compléments", Histoire & Mesure 10: 89–147** exists and is the main statistical critique by a historian; I could read only its first page. [OPENED, page 1 only] https://www.persee.fr/doc/hism_0982-1783_1995_num_10_1_1460

**Weekday distribution of harvest dates tested?** Six searches (English, French, German; Sunday / dimanche / Sonntag / weekday / feast day / jour de la semaine) found no paper that tabulates or tests GHD or ban dates by weekday, and none on Republican-calendar (décadi) effects. **Not found.** The likeliest unread places are Guerreau (1995) and Labbé & Gaveau (2011, 2013).

### A3. Other documentary date series

- **Lake Suwa (Sharma et al. 2016, Sci. Rep. 6: 25061)** comes closest to stating the mechanism, as a data-quality exclusion and not as a test. Data for 1682–1923 were dropped because "various changes in the calendar confused the record, ice cover dates often were indicated as approximate … and Omiwatari date or even the Omiwartari ceremony often were substituted for the ice cover date." [OPENED] https://www.nature.com/articles/srep25061.pdf
- The paper also notes that in an earlier analysis "the Suwa data in the early 1800s was not used because of a changing and inconsistent Japanese calendar". No weekday, lunar or cycle analysis is reported. [OPENED] same URL
- **Torne River**: sources include "observation journals, newspapers, weather monitoring services … and local guessing competitions"; no calendar-cycle analysis. [OPENED] same URL
- **Bird-arrival phenology (seven-day week), direct tests exist.** According to PubMed, Sparks, Huber & Tryjanowski (2008, Int. J. Biometeorol. 52: 505–510) examined over 14,000 UK bird-migration observations of 45 species: "44% of all records were taken at weekends in contrast to the 28.6% … that would be expected if records were evenly spread throughout the week". [OPENED, abstract only] [DOI](https://doi.org/10.1007/s00484-008-0146-7)
- According to PubMed, Courter et al. (2013, Int. J. Biometeorol. 57: 715–720) tested five North American species in historical (1880–1969, N = 25,555) and recent (1997–2010, N = 63,149) first-arrival data. They found more first arrivals on weekends, about 0.5 day differences in mean arrival date for four of five species, and a weekend share falling from 33.7% to 32%; they recommend "including a 'day of week' term in models". [OPENED, abstract only] [DOI](https://doi.org/10.1007/s00484-012-0598-7)
- According to PubMed, Cooper (2014, Int. J. Biometeorol. 58: 1415–1419) found nest visits concentrated on Saturdays and a Saturday excess in some self-estimated clutch-initiation dates. [OPENED, abstract only] [DOI](https://doi.org/10.1007/s00484-013-0742-z)
- **Chinese poem-based phenology (Liu et al. 2021, Clim. Past 17: 929–950)** discusses lunar-to-Gregorian conversion and shows many records are anchored to festival days (a palace banquet "on People's Day"; "New swallow came ten days before the festival of She"; "Pear flowers bloom during the Cold Food Festival"; "Paulownia blooms on Qingming Festival"). It does not test whether festival anchoring biases the dates. [OPENED] https://cp.copernicus.org/articles/17/929/2021/cp-17-929-2021.pdf
- Korean phenological records: not searched specifically; nothing surfaced.

### A4. Neighbouring fields: the mechanism under other names, and the tests used

| Field | Source | Data | Test / statistic | Finding |
|---|---|---|---|---|
| Phenology (volunteer records) | Sparks et al. 2008; Courter et al. 2013 (above) | 14,000+ UK records; about 88,700 N. American records including 1880–1969 | Share of records on weekend days against the 2/7 expectation; difference in mean date; proposed day-of-week model term | Weekend excess, declining over time |
| Epidemiology / health services, Japan | Hira et al. 1998, BMJ 317: 1680–1683 | Discharges from Kyoto University Hospital, 1 Apr 1992 – 31 Mar 1995 | Mean discharges per day for each day of the six-day rokuyō cycle | Highest on Taian, lowest on Butsumetsu (25.8 v 19.3 patients/day, P = 0.0001) |
| Historical demography | Schofield 2005, Continuity and Change 20: 93–109 | English parish registers, 1542–1847 | Weekday computed as day count modulo 7; graphs of relative popularity by weekday | "some surprises"; details not accessible |
| Demography (date heaping) | Lledó, Pavía & Simó-Noguera 2025, Population Studies 79: 167–185 | Spanish register microdata | Day-of-month classes defined by digit preference; departure from an even spread | Concentration on preferred days, stronger for immigrants |
| History of astronomy | Hayakawa et al. 2015, Earth Planets Space | Songshi aurora-candidate records, CE 960–1279 | Histogram of record dates by lunar phase (0–1) | "no significant tendency" |

Sources for the table:

- According to PubMed, Hira et al. [OPENED, abstract only] [DOI](https://doi.org/10.1136/bmj.317.7174.1680)
- Schofield. [OPENED, abstract only] https://www.cambridge.org/core/journals/continuity-and-change/article/mondays-child-is-fair-of-face-favoured-days-for-baptism-marriage-and-burial-in-preindustrial-england/F2E76A93BD452B8F83AE023D86E06B6F
- According to PubMed, Lledó et al. [OPENED, abstract only] [DOI](https://doi.org/10.1080/00324728.2024.2393622)
- Hayakawa et al. [OPENED] https://arxiv.org/pdf/1506.03715

Further points:

- Hayakawa et al. motivate the lunar-phase check thus: "If the frequency of the 'potentially aurora' records depends on the moon phase, it indicates that there may be significant number of events that are actually atmospheric optics." They contrast their null result with Vaquero et al. (2003) and Vaquero & Trigo (2005), who found "a marked tendency of increased auroral observation towards the last quarter of the moon phase" in European records. [OPENED] https://arxiv.org/pdf/1506.03715
- A search snippet attributed to a Cambridge Group (CAMPOP) page says that around 1500 roughly 40% of marriages fell on Sunday, declining by the mid-1700s. The page returned 403 when I tried to open it, and I am not certain which of two CAMPOP pages the snippet came from. [SUMMARY] https://www.campop.geog.cam.ac.uk/blog/2024/12/26/seasonality/
- Yang, Park & Park (2005, Icarus 175: 215–225) tested Korean, Chinese and Japanese meteor records with a Monte Carlo test [OPENED, abstract only]; the null was drawn from the distribution of general astronomical records and not from a uniform one. [SUMMARY] https://arxiv.org/abs/astro-ph/0501216
- Economic history (market-day effects): one search returned only modern stock-market day-of-week literature. **No example found.**
- Epidemiological weekday reporting artefacts (for example COVID-19 counts): two PubMed queries returned nothing usable. The existence of such a literature is [RECALLED] only.
- Other unverified examples: the 1966 hinoeuma (fire-horse, a sexagenary year) dip and shifting of registered births in Japan; caesarean scheduling on auspicious days in Taiwan; age heaping and the Whipple index; a claim that Neo-Assyrian dated legal documents avoid hemerologically "evil" days (Livingstone). All [RECALLED]. For the last, my search confirmed only an anecdote: a treaty to be drafted on the 15th "but conclude it only on the 16th day". [OPENED] https://www.csmc.uni-hamburg.de/publications/mesopotamia/2025-02-26.html

### A5. Japanese customs that would schedule or forbid court outings, from scholarly sources

- **Day selection for imperial outings (Heian).** Shigeta Shin'ichi (2013), "A Portrait of Abe no Seimei", Jpn. J. Relig. Stud. 40/1: 77–97: "When magical rites were to be performed for the emperor, or when he left the palace, it was extremely important that the day and time be carefully selected to avoid inauspicious days and hours. This would also have been the task of the Kurōdo-dokoro onmyōji." [OPENED] https://nirc.nanzan-u.ac.jp/journal/6/article/1365/pdf/download
- His table of Seimei's documented acts (from Shōyūki, Gonki, Midō kanpakuki) includes selecting "an auspicious day and hour" for a princess's change of residence; being asked (Kankō 1 (1004).2.26) "whether it was auspicious or not to perform a Buddhist rite on a Kōshin day"; and reporting (Kankō 1 (1004).6.20) that it was unsuitable to erect a statue "on a metsumon (inauspicious) day". [OPENED] same URL
- **Katatagae (directional taboo).** Masuo Shin'ichirō (2013), JJRS 40/1: 19–43: "In order to not anger deities wandering in the eight directions — deities such as Daishogun, Taihaku, Tenichi, Konjin … they travel in a different direction and avoid calamitous taboos. Katatagae was especially practiced during the Heian period (Frank 1958)." [OPENED] https://nirc.nanzan-u.ac.jp/journal/6/article/1363/pdf/download
- The same article gives a ritual fixed to a stem day: the Niwabi/Hirano hearth-deity rite "was performed every month on a mizunoto 癸 day selected to be auspicious". [OPENED] same URL
- The standard monograph is Bernard Frank, *Kata-imi et kata-tagae* (1958; repr. Collège de France 1998), which I did not open. Citation confirmed in the editors' introduction. [OPENED] https://nirc.nanzan-u.ac.jp/journal/6/article/1362/pdf/download
- **Monoimi.** Encyclopedia of Shinto (Kokugakuin University), entry "Monoimi" by Iwai Hiroshi: Heian aristocrats, "following the divinatory advice of a Yin-yang diviner (onmyōji)", hung monoimi talismans on their gates and secluded themselves at home "with the gate closed for a set period of time", or went out with talismans on headgear and hair. The entry does not say which days or how often. [OPENED] https://d-museum.kokugakuin.ac.jp/eos/detail/?id=8745
- **A documented postponement for a calendar reason.** Nihon kiryaku, Jian 2 (1022), 1st month, 29th day: "The Ceremony of Assigning Posts was postponed, because it was a calendrically inauspicious day." Translators' note (Edwards & Smith, USC Project for Premodern Japan Studies): "there were twenty days that were categorized as inauspicious days as determined by the position of Jupiter." [OPENED] http://www.uscppjs.org/translation-archive/2025/4/16/nihon-kiryaku-jian-2-1022-1-3
- **Muromachi.** Stavros & Kurioka (2015), Japan Review 28: 3–46, translating the record of the 1381 imperial progress (Eitoku 1, 3rd month, 11th day): "The format of the imperial progress largely conformed to conventions observed when one travels to avoid directional taboos." [OPENED] https://nichibun.repo.nii.ac.jp/record/6026/files/jare_28_003.pdf
- **Edo.** Hayashi Makoto (2013), JJRS 40/1: 151–167: printed calendars carried, for each day, "the (in)auspiciousness of the day (such as kurobi 黒日, jushibi 受死日, and kamiyoshinichi 神吉日)". "Practices such as considering the (in)auspiciousness of days and fearing and avoiding the gods of compass directions … were originally followed most closely by the Heian nobility. However, with these practices being clearly written in the calendars of the Tenmongata, they began to enter peoples' lives." [OPENED] https://nirc.nanzan-u.ac.jp/journal/6/article/1368/pdf/download
- **Rokuyō: weak sourcing; treat with caution.** The only source I could open is a machine-translated Japanese Wikipedia article, not scholarship. It says rokuyō was introduced from China in the late Kamakura to Muromachi periods, "began to be secretly described in a folk calendar from the end of the Edo period", and is computed from the lunisolar date as (month + day) mod 6. [OPENED, non-scholarly] https://www.japanesewiki.com/history/Rokuyo%20(6%20days%20of%20the%20Buddhist%20calendar)..html
- If that is right, rokuyō is the wrong cycle for Heian–Edo court diaries, and it is a deterministic function of the lunar date, so a rokuyō imprint cannot be separated from a lunar-day imprint. [MY INFERENCE]

**Not found:** any scholarly statement that blossom-viewing parties specifically were scheduled on auspicious days or cancelled for monoimi. The sources establish the general practice (day selection for imperial outings; postponement of a court ceremony for a calendrical reason), not its application to hanami.

### Verdict for Question A

- **Tested before on Kyoto: not found.** Best evidence of absence: Aono & Kazui (2008) and Aono & Saito (2010), both opened, convert party dates straight to DOY and name only observer subjectivity and location as error sources; five targeted searches found nothing. https://omu.repo.nii.ac.jp/record/709/files/2010000032.pdf
- **Tested before on grape harvest dates: not found.** Social determination of the ban is well recognised (Daux et al. 2012; Labbé et al. 2019; Garnier), and "the observation of holidays" is named for grain harvest (Wetter & Pfister 2011), but no weekday or feast-day distribution test was found. Caveat: Guerreau (1995) and Labbé & Gaveau (2011, 2013) could not be read. https://cp.copernicus.org/articles/8/1403/2012/cp-8-1403-2012.pdf
- **Mechanism known in neighbouring fields: yes.** Best source: Sparks, Huber & Tryjanowski (2008), weekend share of phenological records against the 2/7 expectation ([DOI](https://doi.org/10.1007/s00484-008-0146-7)); for a Japanese calendar cycle, Hira et al. (1998) ([DOI](https://doi.org/10.1136/bmj.317.7174.1680)).

### What I could not establish (A)

- Whether Guerreau (1995) or Labbé & Gaveau (Revue historique 2011, 2013; "Le goût de la récolte") tabulate ban dates by weekday or discuss Sunday or feast-day avoidance. I have no reliable memory either way.
- The content of Aono & Omoto (1993, 1994) and Aono (2011, 2012), in Japanese, on the gap between party date and full bloom; and anything on Aono's own data page.
- Whether Sekiguchi (1969), Taguchi (1939) or Arakawa discuss festival scheduling.
- The full text of Meier et al. (2007), Chuine et al. (2004), Garnier et al. (2011, Climatic Change) and Schofield (2005).
- Any treatment of the French Republican calendar (décadi rest days) in GHD series.
- A scholarly source for rokuyō's history, and for the rules generating kuenichi and similar day-taboos from the sexagenary day.
- An economic-history market-day example and an opened source for epidemiological weekday reporting artefacts.

---

## Question B. Ordinal-pattern contrasts and time-irreversibility on documentary records

### Bandt's definitions

According to PubMed (full text via PMC), C. Bandt, "Small Order Patterns in Big Time Series: A Practical Guide", Entropy 21(6): 613 (2019), [DOI](https://doi.org/10.3390/e21060613), defines, for patterns of three equally spaced values x_t, x_{t+d}, x_{t+2d} with pattern probabilities p_π(d): [OPENED] https://pmc.ncbi.nlm.nih.gov/articles/PMC7515105/

- (3) up-down balance: β(d) = p123(d) − p321(d) = p12(d) − p21(d)
- (4) persistence: τ(d) = p123(d) + p321(d) − 1/3
- (5) rotational asymmetry: γ(d) = p213(d) + p231(d) − p132(d) − p312(d)
- (6) up-down scaling: δ(d) = p132(d) + p213(d) − p231(d) − p312(d)

Related statements in the same paper [OPENED, same URL]:

- Distance to white noise: Δ² = Σ_π (p_π − 1/6)², with the decomposition 4Δ² = 3τ² + 2β² + γ² + δ² (eq. 7, restated as Theorem 1).
- Turning rate: TR = p132 + p213 + p231 + p312 = 2/3 − τ (eq. 12).
- δ(d) = β(2d) − β(d) (eq. 11).
- Constraint: p132 + p231 − p213 − p312 = 0 (eq. 14), leaving four degrees of freedom.
- Ranges (Table 1): β, γ, δ in [−1, 1]; τ in [−1/3, 2/3].

**Which vanish under time reversibility.** "For stationary Gaussian processes, and more generally, for all reversible processes, β, γ, and δ are zero for every d." And: "Persistence is an even function like ρ, but our functions β, γ, and δ were odd" (time reversal changes their sign). So β, γ and δ vanish; τ does not. The paper says its approach "provides three measures of irreversibility, with parameter d instead of m". [OPENED] same URL

**One discrepancy to check against the publisher PDF.** Table 2 as rendered on PMC gives, under (time reversal, negative function, rotation): "ρ, Spearman, τ: + − −"; "β and δ: − − +"; "γ: − + −". [OPENED] The β/δ and γ rows agree with the definitions, but τ is unchanged by x → −x (it swaps 123 and 321), so the first row should read "+ + +"; that row looks like a rendering or typesetting error. [MY INFERENCE]

**Other Bandt papers.**

- According to PubMed, Bandt (2023), "Statistics and contrasts of order patterns in univariate time series", Chaos 33: 033124, introduces "an orthogonal system of four pattern contrasts" and calls the turning rate the most important. Normalisations there may differ from the 2019 paper. [OPENED, abstract only] [DOI](https://doi.org/10.1063/5.0132602)
- Bandt & Shiha (2007), "Order patterns in time series", J. Time Ser. Anal. 28: 646–665. [RECALLED; not opened]

### Has irreversibility been tested on annual documentary or phenological records?

Five searches (ordinal patterns, visibility graphs, third-order moments; Kyoto, grape harvest, Nile, ice break-up) found no such test on any of the four record types. **Not found.** Closest papers:

1. **Franke & Donner (2017), Climatic Change 143: 87** (arXiv:1809.09996). Horizontal-visibility-graph (HVG) time-irreversibility in sliding windows on "annually resolved paleoclimate records with at least 300 data points during the last two millennia": tree-ring and lake-sediment records from Northern Europe, not documentary series. They warn that the test "is known to exhibit a relatively large false positive rate" and that "during most times there have been individual records exhibiting significant HVG time-irreversibility". [OPENED] https://arxiv.org/pdf/1809.09996
2. **Donges, Vogel, Donner & Kurths (EGU2015-13441)**. Visibility-graph test on ice-core, speleothem and lacustrine records: irreversibility at about 40–60 kyr BP, "time-reversible climatic dynamics" in the Holocene. [OPENED] https://meetingorganizer.copernicus.org/EGU2015/EGU2015-13441.pdf
3. **Donges, Donner & Kurths (2013), EPL 102: 10004**. The method paper (time-directed degree and clustering of visibility graphs; no surrogates; short series); its real-data example is neurophysiological. [OPENED, abstract only] https://arxiv.org/abs/1211.1162
4. Schleussner et al. (2015) is cited by Franke & Donner as an earlier palaeoclimate application of the same test. [OPENED as a citation only] https://arxiv.org/pdf/1809.09996

Related but not irreversibility tests:

- Nile Roda gauge series analysed for long-range dependence, Hurst coefficient about 0.85 (Koutsoyiannis & Georgakakos). [SUMMARY] https://www.itia.ntua.gr/en/docinfo/841/
- Ordinal-pattern irreversibility measures by Martínez et al. and Zanin et al. are cited by Bandt (2019) for methodology only. [OPENED] https://pmc.ncbi.nlm.nih.gov/articles/PMC7515105/

### What I could not establish (B)

- Any application of ordinal patterns, visibility graphs or third-order statistics to Kyoto cherry dates, GHD, Nile or ice-date series.
- The exact contrast definitions and normalisation in Bandt (2023) and Bandt & Shiha (2007).
- Whether Table 2 of Bandt (2019) is misprinted in the publisher version.
- Which records Schleussner et al. (2015) used.

---

## Question C. Erin Triples with bobs: status since Knuth's April 2026 note

- Knuth's preprints page lists "Erin Triples With Bobs (26.04.18)"; the only later entry is "Fillomino densities (26.06.30)". [OPENED] https://www-cs-faculty.stanford.edu/~knuth/preprints.html
- The note is headed "(18 April 2026, revised 22 April 2026)". The server's Last-Modified header on 29 Nov 2026 was 23 Apr 2026, so it has not been updated since. [OPENED] https://www-cs-faculty.stanford.edu/~knuth/papers/erin-bobs.pdf
- It says of solutions "But none are yet known" and, of his own SAT/CEGAR attempt, "In other words, I'm stuck." [OPENED] same URL
- Prior work the note records [OPENED, same URL]:
  - Haythorpe & Johnson (EJGTA 7 (2019): 61–75): a graph with 13,440 vertices and 21,840 edges whose Hamiltonian cycles correspond to solutions.
  - Johnson (EasyChair Preprint 673, 2018): a SAT instance with 10,911 variables and 119,976 clauses.
  - Saddleton (late 1980s): a peal deviating from the template "in just two of the 5040 changes" (rung 1999).
  - Johnson: a bobs-only half peal ("Erin2", complib 65019).
- Knuth's news page: no item mentioning Erin, Triples, bobs or change ringing. [OPENED] https://www-cs-faculty.stanford.edu/~knuth/news.html
- Knuth's programs page: lists HAMSAT, "Try to find Hamiltonian cycles with SAT solving (Algorithm 7.2.2.4C, April 2026)", with no reported solution. [OPENED] https://www-cs-faculty.stanford.edu/~knuth/programs.html
- ringing-theory list archive: for 2026 it holds only June, August and September. Thread subjects are "Extension Processes", "Bristol Major Handbell Miracle" and "Link between Stedman sixes and Kent fours". I downloaded the three monthly text files: no message mentions Knuth, and "Erin" appears only as a method name in a list (June) and as Erin Doubles (September). [OPENED] https://lists.ringingworld.co.uk/pipermail/ringing-theory/
- Changeringing Wiki, "Erin": "It is still not known whether a bobs-only extent is possible." The page was last edited 9 March 2013, so it is uninformative about 2026. [OPENED] https://wiki.changeringing.co.uk/Erin
- arXiv API, all:"Erin Triples": one result, the 2017 Haythorpe–Johnson paper (1702.02623); nothing from 2026. [OPENED] https://export.arxiv.org/api/query?search_query=all:%22Erin+Triples%22
- MathOverflow: the site could not be fetched; the Stack Exchange API search for "Erin Triples" on mathoverflow.net returned 0 items. [OPENED] https://api.stackexchange.com/2.3/search/excerpts?q=%22Erin%20Triples%22&site=mathoverflow.net
- A GitHub repository (achanana/change-ringing) offers SAT encodings for the problem, notes "A solution may contain several separate cycles … Nothing here eliminates the extra cycles yet", and claims no result. [OPENED] https://github.com/achanana/change-ringing
- A community post reports a search that "stalled at 65%": partial, unverifiable, no composition given. [OPENED] https://moltbook.com/post/7f78e2e5-1e6c-4c54-8d6c-62dba8a69c6e

**Verdict: no solution, impossibility proof or substantial progress found** in any place checked, as of 29 November 2026. Two web searches for announcements returned only the pre-existing literature and Knuth's note.

### What I could not establish (C)

- ringing.org, The Ringing World and Composition Library (complib.org) were not checked directly; no search budget remained and they did not surface in results.
- Whether work is in progress privately or on forums not indexed (Facebook ringing groups, Hacker News threads).
- Whether the ringing-theory archive mirror is complete for 2026 (it shows no messages for January–May or October–November).

---

## Question D. Eruptions and documentary phenological dates

### Kyoto cherry blossom

**Not found.** Three searches (superposed epoch / volcanic / Tambora, Kuwae, Samalas / 1783, 1815, 1641) returned no study testing the Kyoto flowering dates against eruptions.

- Aono & Kazui (2008), Aono & Saito (2010) and Aono & Nishitani (2022) contain no occurrence of "volcan", "eruption" or "Tambora"; they interpret cold periods through solar minima. [OPENED] https://omu.repo.nii.ac.jp/record/709/files/2010000032.pdf ; https://omu.repo.nii.ac.jp/record/710/files/2010000033.pdf
- Pausas (2025) cites Sigl et al. (2015) on volcanic forcing but does not analyse eruptions in the cherry record. [OPENED] https://pmc.ncbi.nlm.nih.gov/articles/PMC12371147
- Nearest adjacent result: Guillet et al. (2017, Nature Geoscience) on the 1257 Samalas eruption, using "historical archives, ice-core data and tree-ring records", report that "Western Europe, Siberia and Japan experienced strong cooling" in summer. The abstract does not say whether the Kyoto cherry dates were used. [OPENED, abstract only] https://www.nature.com/articles/ngeo2875
- The cherry dates respond to February–March temperature per Aono & Kazui [OPENED], whereas the volcanic literature above concerns summers. [MY INFERENCE on the mismatch]

### Grape harvest dates

**Yes, tested.**

- Meier, Rutishauser, Pfister, Wanner & Luterbacher (2007, GRL 34: L20705), Swiss GHD 1480–2006: "Large tropical volcanic eruptions led to significantly later grape harvest dates (cooling) one to two years after the event." Also: latest vintages in the 1740s (decadal) and 1816 (annual); "Twelve days of grape harvest difference correspond to around 1°C April-August temperature difference." The method (superposed epoch or otherwise) and eruption list are not in the abstract. [OPENED, abstract only] https://www.ncei.noaa.gov/pub/data/paleo/historical/switzerland/meier2007grape.txt
- Ljungqvist, Christiansen, Schneider & Thejll (2025, Clim. Past 21: 327–342) summarise: "larger, especially tropical, volcanic eruptions resulted in significantly later grape harvest dates for 1–2 years after the volcanic event (Meier et al., 2007; Guillet et al., 2017; Pfister and Wanner, 2021)". [OPENED] https://cp.copernicus.org/articles/21/327/2025/cp-21-327-2025.pdf
- Their own superposed epoch analysis with a bootstrap is on wine production quantity (Moselle, 1444–1786), not on harvest dates: "Robust and highly significant wine production declines occurred in the years immediately following major volcanic events." [OPENED] same URL
- Labbé et al. (2019): between 1820 and 1860 Beaune GHD were 4 d later than the mean, a phase "strongly influenced by multiple volcanic eruptions" (citing Brönnimann et al. 2019). Descriptive, not an epoch analysis. [OPENED] https://cp.copernicus.org/articles/15/1485/2019/cp-15-1485-2019.pdf

### What I could not establish (D)

- Whether Meier et al. (2007) used superposed epoch analysis, which eruptions, and the size of the delay in days (full text blocked).
- What Guillet et al. (2017) and Pfister & Wanner (2021) actually did with GHD (not opened; known only through Ljungqvist et al.'s citation).
- Whether Guillet et al. (2017) used the Kyoto cherry dates as one of their Japanese sources.
- Any epoch analysis on the French (Daux et al.) GHD database or on Kyoto.
