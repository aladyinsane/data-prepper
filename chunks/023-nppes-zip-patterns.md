# 023: NPPES config reads the zip by patterns

- **Status:** Done (PR open)
- **Who:** agent
- **Goal:** `datasets/nppes/dataset.json` reads both tables from the monthly zip as downloaded, by patterns that still match next month's names. Piece 3 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md).
- **Inputs:** `datasets/nppes/dataset.json`, `data_prepper/load.py` (`find_files`: only `*` is special in `path`; `member` is an `fnmatch` pattern), [chunk 011](011-nppes-by-config.md). The November zip at `C:\data\nppes\2026-11\NPPES_Data_Dissemination_November_2026_V2.zip` (1,130,479,129 bytes, read only). Its members are Deflate (type 8), which `zipfile` reads. A member `zipfile` cannot read (Deflate64) already stops with exit 2 (`load.py`, tested in `tests/test_load.py`), as the brief's zip call asks.
- **Output:** the changed `dataset.json`, a test or a check script, this chunk's Handoff.

## What to build

- `path`: a pattern for the monthly zip, for example `NPPES_Data_Dissemination_*_2*_V2.zip`. Only `*` works in `path` (`find_files` escapes `?` and `[`). `NPPES_Data_Dissemination_*_V2.zip` is wrong: it also matches a weekly zip, and every matching zip is loaded (qa-peer on PR #32).
- `member`: patterns that pick the data file and not its `_fileheader.csv` twin, for example `npidata_pfile_????????-????????.csv` and `othername_pfile_????????-????????.csv`.
- The `note` says the source is the zip as downloaded.

- **Done when:**
  - [x] Against the November zip, each table's patterns match exactly one zip and one member: `npidata_pfile_20050523-20261102.csv` and `othername_pfile_20050523-20261102.csv`.
  - [x] A test with made-up names shows the patterns match a December name (`NPPES_Data_Dissemination_December_2026_V2.zip`, `npidata_pfile_20050523-20261207.csv`) and do not match the `_fileheader.csv` members or a weekly zip name (`NPPES_Data_Dissemination_120126_120726_Weekly_V2.zip`).
  - [x] A full run with `--data-root C:\data\nppes\2026-11` (no download) exits 0 with five reports, load rows 9,891,116 and 866,962, as in 011 and 014. Seconds per stage recorded next to 014's (reading from the zip may be slower).
  - [x] `git diff --stat main -- data_prepper/` shows nothing.
- **Out of scope:** downloading (024). `pl_pfile` and `endpoint_pfile`. Any change to columns, rules, merge or summary.

## Handoff

`datasets/nppes/dataset.json`: both tables now have `"path": "NPPES_Data_Dissemination_*_2*_V2.zip"` and a `member`, `npidata_pfile_????????-????????.csv` and `othername_pfile_????????-????????.csv`. The note says the source is the monthly zip as downloaded. Nothing else in the config changed.

**Evidence, one per box**

1. `load.find_files` on `C:\data\nppes\2026-11` (which also holds the unzipped csvs): `npidata` gives one pair, `NPPES_Data_Dissemination_November_2026_V2.zip` with `npidata_pfile_20050523-20261102.csv`; `othername` gives the same zip with `othername_pfile_20050523-20261102.csv`. The load report lists the same zip and member for each table.
2. `tests/test_nppes_config.py`, 3 tests on made-up zips built in a temp folder. A December zip matches one member per table (`..._20050523-20261207.csv`). With a November monthly zip, a weekly zip (`NPPES_Data_Dissemination_120126_120726_Weekly_V2.zip`), a deactivation zip and a loose csv in one folder, each table reads only the monthly zip's data member, never the `_fileheader.csv` twins. 304 tests OK on 3.14.6.
3. `python -m data_prepper run datasets/nppes --data-root C:\data\nppes\2026-11` on `8d5fcdb`: exit 0, five reports. Load rows 9,891,116 (`npidata`) and 866,962 (`othername`), as in 011, 014 and 015. Seconds from each report's start and finish: load 292, clean 696, model 67, merge 28, summarize 101; 1,184 s in all. 015 (same config but reading the unzipped csv, `"profile": "basic"`) had load 295, clean 682, model 64, merge 26, summarize 100, 1,167 s. 014's 905 s summarize was before 015's basic profile. Reading from the zip is not slower. `work.db` 20,899,926,016 bytes. Nothing in `C:\data` was written.
4. `git diff --stat main -- data_prepper/` is empty.
