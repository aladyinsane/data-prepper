# 023: NPPES config reads the zip by patterns

- **Status:** Ready
- **Who:** agent
- **Goal:** `datasets/nppes/dataset.json` reads both tables from the monthly zip as downloaded, by patterns that still match next month's names. Piece 3 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md).
- **Inputs:** `datasets/nppes/dataset.json`, `data_prepper/load.py` (`find_files`: only `*` is special in `path`; `member` is an `fnmatch` pattern), [chunk 011](011-nppes-by-config.md). The November zip at `C:\data\nppes\2026-11\NPPES_Data_Dissemination_November_2026_V2.zip` (1,130,479,129 bytes, read only). Its members are Deflate (type 8), which `zipfile` reads. A member `zipfile` cannot read (Deflate64) already stops with exit 2 (`load.py`, tested in `tests/test_load.py`), as the brief's zip call asks.
- **Output:** the changed `dataset.json`, a test or a check script, this chunk's Handoff.

## What to build

- `path`: a pattern for the monthly zip, for example `NPPES_Data_Dissemination_*_2*_V2.zip`. Only `*` works in `path` (`find_files` escapes `?` and `[`). `NPPES_Data_Dissemination_*_V2.zip` is wrong: it also matches a weekly zip, and every matching zip is loaded (qa-peer on PR #32).
- `member`: patterns that pick the data file and not its `_fileheader.csv` twin, for example `npidata_pfile_????????-????????.csv` and `othername_pfile_????????-????????.csv`.
- The `note` says the source is the zip as downloaded.

- **Done when:**
  - [ ] Against the November zip, each table's patterns match exactly one zip and one member: `npidata_pfile_20050523-20261102.csv` and `othername_pfile_20050523-20261102.csv`.
  - [ ] A test with made-up names shows the patterns match a December name (`NPPES_Data_Dissemination_December_2026_V2.zip`, `npidata_pfile_20050523-20261207.csv`) and do not match the `_fileheader.csv` members or a weekly zip name (`NPPES_Data_Dissemination_120126_120726_Weekly_V2.zip`).
  - [ ] A full run with `--data-root C:\data\nppes\2026-11` (no download) exits 0 with five reports, load rows 9,891,116 and 866,962, as in 011 and 014. Seconds per stage recorded next to 014's (reading from the zip may be slower).
  - [ ] `git diff --stat main -- data_prepper/` shows nothing.
- **Out of scope:** downloading (024). `pl_pfile` and `endpoint_pfile`. Any change to columns, rules, merge or summary.

## Handoff

(none yet)
