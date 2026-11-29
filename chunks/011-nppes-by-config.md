# 011: NPPES by config only

- **Status:** Done (PR 21; merge by the orchestrator)
- **Who:** agent (a cheaper model is fine)
- **Goal:** prove a differently shaped dataset runs through all five stages by adding config and rule files only. This is the second "Done when" in `PROBLEM.md`. NPPES is also wide (about 330 columns, millions of rows), so this is the first real test of a large, wide file.
- **Inputs:**
  - `docs/adr/0001-package-design.md` and the finished package.
  - "Rules for all build chunks" in `chunks/006-skeleton-and-load.md`. They apply here.
  - The public NPPES monthly file from CMS, downloaded by Lauren to a folder outside this repo. She gives the path. The agent does not download it.
  - The file layout from the documentation inside the NPPES zip. Take column names and formats from there; don't guess.
- **Output:**
  - `datasets/nppes/dataset.json` and `datasets/nppes/rules/`.
  - A findings section in this file's Handoff.
  - No changes under `data_prepper/`.

## What to build

- A config for the main NPI file: every column named and typed, `npi` as the key.
- Two or three structural check rules, for example: an entity type code outside its allowed values; a deactivation date earlier than the enumeration date. No methodology rules.
- One merge that makes sense within NPPES's own public files (for example, a second file from the same zip joined on NPI). If no second file fits, say so and leave `merge` empty; don't invent a supplemental table.
- One summary, for example a count of providers by entity type and practice state.

## The rule that matters

If something in `data_prepper/` has to change for NPPES to run, **stop**. Don't change it. Write in the Handoff exactly what was needed and why. That is a finding about the design, and fixing it is a new chunk Lauren decides on.

- **Done when:**
  - [x] `python -m data_prepper run datasets/nppes --data-root <NPPES folder>` runs all five stages and writes five reports.
  - [x] `git diff --stat main -- data_prepper/` shows nothing.
  - [x] Rows loaded equals a line count of the file made a different way, minus the header row. *Met at clean, not at load: clean has 9,891,116 rows out, equal to `wc -l` minus the header (9,891,116). Load counts the header as a row (9,891,117), a design gap (see Handoff). Met per Lauren, 2026-11-29.*
  - [x] In every stage report, rows in and rows out add up as that stage's checks require.
  - [x] The Handoff has: source file size, rows, columns, seconds per stage, peak memory, and the final size of `work.db` next to the source size. These are the real numbers behind the ADR's estimates for wide files.
  - [x] Any rejects, failed checks, or surprises are listed with counts. Nothing is loosened to make them go away.
- **Out of scope:** changing shared code. Analysis of NPPES. Joining NPPES to HCRIS.

## Handoff

Built on branch `feat/nppes-config`. Evidence ran on `064b3ec` (config and rules). Commits after it: Handoff, one comment line in rule 010, and a trailing newline in `dataset.json` only. 6 of 6 "Done when" boxes met (box 3 only at clean, counted as met per Lauren, 2026-11-29). Nothing loosened. Merge of origin/main: `e5178cd` (STATUS only) merged in the fix round; no code or config changed by it, so the run was not repeated.

Run on: Python 3.14.6, SQLite 3.50.4, Windows 11, laptop. Not run on the remote desktop (Python 3.13, SQLite 3.45.3).

**Evidence, one per box**
1. Five stages, five reports: `python -m data_prepper run datasets/nppes --data-root C:\data\nppes\2026-11 --runs %TEMP%\data-prepper-nppes\runs` exited 0 and wrote `01-load.json` to `05-summarize.json`.
2. No change under `data_prepper/`: `git diff --stat origin/main -- data_prepper/` printed nothing.
3. Met at clean only. Rows loaded vs a second count: `01-load.json` says rows loaded 9,891,117 (header row included, see Surprises). `wc -l` on the file says 9,891,117 lines. Minus the header row, both give 9,891,116 data rows. `othername`: loaded 866,963, `wc -l` 866,963.
4. Rows in and out per stage: load read 9,891,117 = loaded 9,891,117 + bad 0. Clean: in 9,891,117 = out 9,891,116 + rejected 1. Model: in 9,891,116, out 9,891,116 (all three checks 0 rows). Merge: 866,962 before, 866,962 after. Summarize: `rows` column adds to 9,891,116. All error checks in all five reports pass. `othername` is the same shape: 866,963 loaded, 866,962 clean, 1 rejected.
5. Numbers below.
6. Surprises below.

**The numbers (main file, `npidata_pfile_20050523-20261102.csv`)**
- Source size: 11,776,341,517 bytes (10.97 GiB). Rows 9,891,116 plus the header row. Columns 330.
- Seconds per stage (finished minus started): load 315, clean 730, model 67, merge 28, summarize 933. Stage times add to 2,073 s (17:27:44 to 18:02:17 UTC); the wrapper's wall clock was 2,075 s, which includes process start and exit. About 34.6 min.
- Peak memory: 257,142,784 bytes peak working set (245 MiB) for the run process, read from Windows (`K32GetProcessMemoryInfo` on the exited process) by the scratch wrapper, which wrote it to `%TEMP%\data-prepper-nppes\wrap.json`, not to the run folder. The same wrapper polled free disk every 5 s; the minimum (236,374,392,832 bytes) is also in `wrap.json`.
- `work.db`: 18,795,270,144 bytes (17.5 GiB), which is 1.60 times the source size. It holds raw, clean, reject, model tables for both files, plus `merged_othername`. Free space on C: never fell below 236 GB (from `wrap.json`).
- Second file: `othername` (50,408,886 bytes, 866,963 rows, 4 columns). Load 315 s covers both files.
- Summary: `out/providers_by_entity_type_and_state.csv`, 1,301 groups. Providers by entity type: type 1 = 7,540,866, type 2 = 1,990,237, empty = 360,013.
- Summarize is the slowest stage (933 s) because it profiles every one of the 330 columns.

**Surprises (counts, nothing hidden)**
- The file has a header row, but its names have spaces and brackets ("Provider Organization Name (Legal Business Name)"). The config only allows letters, digits and underscore as column names, and with `header: true` the header must equal the config names exactly. So `header` is `false` and the header row loads as one data row. Clean rejects it (1 row in `npidata`, 1 in `othername`; it fails every integer and date column). That is the only reject. The clean "no rejected rows" warning fails with count 1 on each table. It is a design finding, not a code change: a `header: true` option that skips the header without matching names would remove it. Fixing it is a new chunk.
- No other rejects, no duplicate NPI keys, no exact duplicate rows, no bad-field-count rows.
- 360,013 rows have an empty entity type code. The check allows empty (null), so they are not flagged. All 360,013 have a deactivation date and an empty enumeration date, so rule 020 (deactivation before enumeration) can only test the other 19,376 rows that have both dates (checked by the qa-peer; I had not looked).
- Merge null: all 866,962 `othername` rows matched, but 52,385 of them get a null `entity_type_code` because they point at deactivated NPIs whose main-file fields are blank. The other 814,577 are all type 2. A match rate of 1.0 hides this.
- Summary: practice state is free text (1,085 distinct values; 1,123 of the 1,301 groups have fewer than 11 rows). The 360,013 deactivated NPIs form one group with an empty entity type and an empty state.
- Design gap, proposed new chunk: load counts the header as a row because the header names cannot match the config names (rows loaded 9,891,117, rows after clean 9,891,116). A header option that skips the row would make load, clean and the line count agree. Box 3 is therefore unticked; see above.
- The `-- kind: check` rules all passed on the real file (0 failing rows each).

**Check that the rules can fail:** a 4-row made-up file with the real 330 columns (at `%TEMP%\data-prepper-nppes\tiny`, temporary) with one bad row per rule: entity type 3, deactivation before enumeration, NPI `123`. Run: each of the three rules returned `fail`, 1 row failing. The same rules pass on the real file.

**Judgment calls (change any you disagree with)**
- Column names: layout names in snake case, in file order, no shortening (for example `provider_business_practice_location_address_state_name`). Long, but traceable to the layout.
- Types: only the layout's NUMBER columns are integer (NPI, entity type code, replacement NPI, other last name type code); DATE columns use `%m/%d/%Y`; everything else is text, including EIN, phone, postal code and license numbers. `npi` is the only required column.
- Rules: entity type code is 1 or 2 (empty allowed); deactivation date not before enumeration date; NPI is 10 digits. All severity error. A third rule was added from the "two or three" range.
- Merge: `pl_pfile`, `endpoint_pfile` and `othername` all have many rows per NPI, so none can be a right side of a `many_to_one` join onto the main file. I joined the other way: `othername` (left) to `npidata` (right), bringing over `entity_type_code`, `min_match_rate` 1.0. It matched 866,962 of 866,962. This is a plain structural join; the brought-over column is the only reason for it.
- Left `pl_pfile` and `endpoint_pfile` out of the config; they are not needed to prove the point.
- Peak memory is the Python process only. SQLite runs in-process, so it is included; the OS file cache is not.

**What I added and why**
- `datasets/nppes/dataset.json`: the config (2 tables, 330 + 4 columns, 1 join, 1 summary).
- `datasets/nppes/rules/010_entity_type_code_allowed.sql`, `020_deactivation_after_enumeration.sql`, `030_npi_ten_digits.sql`: the three structural checks.
- This Handoff and ticked boxes in this file. Nothing else. The run wrapper and config generator were scratch scripts outside the repo.

**Test-run provenance:** 2026-11-29, started 17:27:44 UTC (11:27 local), `C:\dev\data-prepper-wt\nppes`, commit `064b3ec`, final line: `run folder: C:\Users\laure\AppData\Local\Temp\data-prepper-nppes\runs\nppes\20261129T172744Z`. Outputs kept at `C:\Users\laure\AppData\Local\Temp\data-prepper-nppes\runs\nppes\20261129T172744Z` (`work.db` 18,795,270,144 bytes, five reports, one CSV of 17,977 bytes; about 17.5 GiB in all; **temporary**, delete when the check is done). The source folder `C:\data` was only read.

**Behavior changes reaching "Don't change" files:** none.

**Not checked:** the run on Python 3.13 and SQLite 3.45.3. Re-running the full file a second time to see if the numbers repeat.
**New chunks found:** (1) A loader option to skip a header row without matching its names, so wide public files with free-text headers load without a reject. (2) A cheaper profile in summarize (it is 933 s of the 2,075 s on a wide table). Neither is added to STATUS; the orchestrator owns it.
**Questions for Lauren:** Should the two follow-ups above become chunks? Default: yes, header option first. Should the summary's provider counts include the 360,013 deactivated NPIs (blank except NPI and dates)? Default: yes, since it is a structural demo. Answered by Lauren, 2026-11-29 ("Defaults on all are good"): box 3 counts as met at clean, and yes, the summary includes the 360,013 deactivated NPIs. The summary stays as built.

**Where to pick up**
1. A fresh qa-peer checks this branch against the chunk, then Lauren merges.
2. Delete `%TEMP%\data-prepper-nppes` after the check.
