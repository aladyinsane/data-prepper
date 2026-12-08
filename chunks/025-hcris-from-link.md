# 025: HCRIS FY2023 from its link

- **Status:** Done (PR open). Lauren OK'd the download on 2026-12-07.
- **Who:** agent, with Lauren's OK for the download
- **Goal:** HCRIS FY2023 runs from its CMS link with one command, the same as from the daita copy. Piece 5 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md).
- **Inputs:** chunks [021](021-download-step.md) and [022](022-run-url-flag.md) merged. `datasets/hcris/dataset.json` (already reads `HOSP10FY*.ZIP` by pattern). The link daita used: `https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2023.ZIP`, 136,624,353 bytes, SHA-256 `adf2ed82...35b42b`, Last-Modified 14 Jul 2026 (from daita's read-only `fetch.json`, 2026-09-28). [Chunk 010](010-summarize-stage.md) numbers: about 327 s, `work.db` 7.4 GiB, 254,458 summary groups.
- **Output:** this chunk's Handoff with the numbers. No code or config changes expected.

## Before the download

Ask Lauren in chat, and wait for a yes: the file name, the link, and the size from a HEAD request. Disk: the zip in `C:\data\hcris\<yyyy-mm>\`, plus about 8 GB of `work.db` under `--runs`.

- **Done when:**
  - [x] `python -m data_prepper run datasets/hcris --url https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2023.ZIP --runs <temp>` exits 0 with five reports.
  - [x] `download.json` bytes equal `Content-Length`, and `Get-FileHash` gives the same SHA-256. If CMS has not changed the file since July, it also equals daita's recorded SHA-256; if it has, the Handoff says so.
  - [x] Row counts in every stage report equal a run from the daita copy (`--data-root` on daita's folder), table by table, if the SHA-256 matches. If it does not, say what changed instead.
  - [x] The same command again downloads nothing.
  - [x] Handoff has: zip size, download seconds, seconds per stage, `work.db` size.
  - [x] Nothing in `C:\data` or `C:\dev\daita` existed before and was changed.
- **Out of scope:** other fiscal years. Code or config changes (stop and say if one is needed).

## Handoff

No code or config changes. Added `tests/hcris_compare_check.py`, a read-only script that compares two HCRIS zips (judgment call: so the "what changed" numbers below come from a committed script). It is not part of the test run.

CMS changed the file after daita fetched it. A HEAD request on 2026-12-07 gave 136,799,140 bytes and Last-Modified 5 Oct 2026; daita's copy (fetched 2026-09-28) is 136,624,353 bytes with Last-Modified 14 Jul 2026. So the SHA-256 and rows differ from daita's, and the Handoff says what changed.

Command, run twice from the worktree on `main` at `c06901a`, through the same timer script as 024:
`python -m data_prepper run datasets/hcris --url https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2023.ZIP --runs %LOCALAPPDATA%\Temp\data-prepper-025\runs`. The file went to `C:\data\hcris\2026-12\`, a new folder.

Daita-copy run for comparison: `python -m data_prepper run datasets/hcris --data-root C:\dev\daita\data\bronze\cms-hcris-hospital-2552-10\files\20260928T081652Z_fy2023 --runs %LOCALAPPDATA%\Temp\data-prepper-025\daita-runs`, exit 0 (`20261207T085127Z`).

**Evidence, one per box**

1. First run exit 0, five reports (`20261207T160752Z`). Second run exit 0, five reports (`20261207T161326Z`).
2. HEAD `Content-Length` 136,799,140 = `download.json` bytes = size on disk. SHA-256 `fff18bb3...b9a6c321` in `download.json` and from `Get-FileHash -Algorithm SHA256`. Daita's `fetch.json` has `adf2ed82...35b42b`: different, because CMS changed the file on 5 Oct 2026.
3. Rows, daita copy then download, table by table:
   - `rpt` 6,109 and 6,109 in every stage.
   - `nmrc` 19,574,053 and 19,588,707 (+14,654) in load, clean, model, the merge join and the summarize profile.
   - `alpha` 3,778,351 and 3,785,932 (+7,581) in load, clean and model.
   - Summary groups (worksheet, line, column) 254,458 and 254,706. Every other row count is equal; null counts, distinct counts, maximums and sums in the clean and summarize reports differ because of the replaced reports (for example `rpt` `NPR_DT` nulls 2,716 and 1,812).
   - What changed, from `tests/hcris_compare_check.py` on the two zips: the same three members, all three changed. CMS replaced 963 of the 6,109 reports. 963 `RPT_REC_NUM`s were removed and 963 new ones added (839,561 to 844,942); the rest are identical. The new reports have the same provider number and fiscal year begin and end as the removed ones, one for one. Their `RPT_STUS_CD` went from mostly 1 (695 of 963) to mostly 2 (883 of 963), and every one has a new `PROC_DT` and `FI_CREAT_DT`. All 14,654 extra `nmrc` rows and 7,581 extra `alpha` rows are in those 963 reports: `nmrc` 3,464,654 rows in the removed reports and 3,479,308 in the added ones, `alpha` 642,198 and 649,779. The 5,146 reports in both files have the same rows (compared in sorted order). This looks like CMS reprocessing those cost reports, not a change in data-prepper.
4. Second run printed `already there, reused` after 0.6 s. Both load reports give SHA-256 `fff18bb3...` for all three tables.
5. Numbers:
   - Zip 136,799,140 bytes. Download, with Python start-up, the HEAD and the config read: 10.8 s.
   - Seconds per stage from report start and finish, first run: load 36, clean 165, model 14, merge 20, summarize 98; whole run 344 s. Second run: load 34, clean 162, model 13, merge 20, summarize 96; 326 s. Daita-copy run: 35, 170, 13, 21, 97 (336 s). 010 recorded about 327 s.
   - `work.db` 7,938,076,672 bytes (7.4 GiB); daita-copy run 7,930,949,632.
6. File lists with size and modified time, before and after: `C:\data` 13 files before, none changed, 2 new (the zip and `download.json` in `C:\data\hcris\2026-12`). Daita's `cms-hcris-hospital-2552-10` folder: 15 files, none changed (its files are read-only). The daita-copy run happened before that snapshot; it only reads, and the files kept their 2026-09-28 times.
