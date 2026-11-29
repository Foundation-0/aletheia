# How the three files are read

Written after the files were fetched and before the verdict run. These are reading rules only. None of them changes a rule in `PLAN.md` sections 3 to 7. The code is `parse.py`; each reader refuses any line it does not expect.

**Kyoto (`kyoto2010flower.txt`).** Lines starting with `#` are documentation. The first other line is the header `age_CE DOY MDD source ref`, tab-separated. Each later line has five tab-separated fields. Field 1 is the year. Field 2 is the full-flowering day of the year, a whole number. An empty field 2 means no observation that year. Lines end in carriage-return plus newline; the carriage return is dropped. Unit: whole days.

**Burgundy (`burgundy2004.txt`).** Only the first table is read. It begins after the line `Year     Harvest date` and ends at the line beginning `2. Summer Temperature`. Each row is a year and the harvest date as days after 1 September with one decimal place. A row that holds a year and nothing else means no harvest date that year (found on the first read attempt: the reader refused the row `1978`, and this rule was added; it was the only change made after seeing the file). Values are held as whole tenths of a day, so every comparison stays exact; reported shifts are converted back to days. The second table, a temperature computed from these dates, is never read.

**Eruptions (`IVI2TotalInjection_501-2000Version2.txt`).** Rows begin after the line starting `Year     NH`. Each row is: year, Northern Hemisphere injection, Southern Hemisphere injection, global injection, and sometimes a `***` mark meaning the value was revised from the earlier version. Only the year and the Northern Hemisphere value are used. The table must list every year from 501 to 2000 exactly once.

**Row counts on the first successful read** (also the first ledger entry, kind `parse_check`): Burgundy 633 years with a value, 1370 to 2003, all 531 years of its window 1370 to 1900 present. Kyoto 785 years with a value, 812 to 2010, 526 of the 651 years of its window 1250 to 1900 present. Eruption table 1,500 rows.

Nothing else about the data was looked at before the verdict run.
