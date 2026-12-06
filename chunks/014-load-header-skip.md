# 014: Load option to skip a header row

- **Status:** Built, waiting on a fresh qa-peer check
- **Who:** agent
- **Goal:** let a source say `"header": "skip"`, so a file whose header names cannot match the config (spaces, brackets, free text) loads without the header becoming a data row.
- **Inputs:** `data_prepper/config.py`, `data_prepper/load.py`, `data_prepper/selftest.py`, `tests/test_config.py`, `tests/test_load.py`, `README.md`, `datasets/nppes/dataset.json`, [chunk 011](011-nppes-by-config.md) Handoff (the design gap). Lauren, 2026-12-06: "skip" is the value. NPPES monthly file at `C:\data\nppes\2026-11` (read only).
- **Output:** the changed files above, and this chunk's Handoff.
- **Done when:**
  - [x] `header` accepts `true`, `false` or `"skip"`. Any other value (another string, a number, null) is a config error: one line naming `tables.<name>.source.header`, exit 2.
  - [x] With `"skip"`, line 1 of each file is passed over without comparing names, and `_row` numbers stay file line numbers (the first data row is 2). This holds for several files matched by one pattern and for a zip member.
  - [x] With `"skip"`, a file that has only a header loads 0 rows, and an empty file loads 0 rows with no error. Each case has a test.
  - [x] With `"skip"`, the line-count check in the load report agrees (no false line difference from the skipped row).
  - [x] `true` and `false` behave as before: every existing test passes unchanged.
  - [x] A test fails on the old code and passes on the new: a file with a free-text header and `"skip"` loads only its data rows.
  - [x] Selftest covers `"skip"` and passes.
  - [x] README documents the three values in the source section.
  - [x] NPPES config uses `"skip"` on both tables. A full run exits 0: load rows 9,891,116 for `npidata` and 866,962 for `othername`, equal to `wc -l` minus 1, and clean rejects 0 on both. The clean "no rejected rows" warnings pass. Seconds per stage are recorded.
- **Out of scope:** the other load gaps from 006 (including the empty-file "file has None" message under `true`). Summarize profile speed. Any change to `true` or `false`. `STATUS.md`.

## Handoff

Built on branch `feat/header-skip`. Code on `d772ff8`; NPPES config on `d86eda2` and its note on `b62923a`. The NPPES run used `b62923a`. 9 of 9 "Done when" boxes met. Nothing loosened.

Run on: Python 3.14.6, SQLite 3.50.4, Windows 11, laptop. Not run on Python 3.13 or SQLite 3.45.3.

**Evidence, one per box**
1. Values: `tests/test_config.py` `test_header_skip_accepted` (`"skip"` is read) and `test_header_other_values` (`"Skip"`, `"SKIP"`, `"skip "`, `""`, null, 1, 0, `[]`, `{}` each give one line naming `tables.visits.source.header`, exit 2). `true`/`false` are covered by the existing tests.
2. Skip and line numbers: `tests/test_load.py` `HeaderSkip`: free-text header (first data row is `_row` 2), several files by pattern (each file starts at 2), zip member, a quoted header over two lines (first data row is 3), a header with a different field count (skipped, not a bad row), a bad row after the header keeps its line number.
3. Header only (with and without a final line break) and empty file: 0 rows read, loaded and bad, exit 0, all load checks pass (`test_file_with_only_a_header`, `test_empty_file`).
4. Line-count check: every `HeaderSkip` test that loads asserts all load checks pass. `load.py` now subtracts the lines the skipped header used, not a fixed 1.
5. `true` and `false` unchanged: `git diff main -- tests` is additions only. 209 tests on `main`, 220 on the branch, all pass. Under `true` the line count still subtracts exactly 1.
6. Fails on old code: the new tests copied next to `main`'s `data_prepper/` and run there. 10 `HeaderSkip` tests fail and `test_header_skip_accepted` errors; `test_header_other_values` passes on both (those values were already refused).
7. Selftest: the clinics table now has the header `Clinic ID,County (Name)` and `"header": "skip"`. Selftest checks its first row is `(2, 'C01')` and its load checks pass. `python -m data_prepper selftest` prints PASS for all five parts.
8. README: one bullet in the load section on `true`, `false` and `"skip"`.
9. NPPES: below.

**NPPES run** (`python -m data_prepper run datasets/nppes --data-root C:\data\nppes\2026-11 --runs %TEMP%\data-prepper-nppes\runs`, exit 0, 2026-12-06, run `20261206T070409Z`)
- Load: `npidata` read 9,891,116, loaded 9,891,116, bad 0. `othername` read 866,962, loaded 866,962, bad 0. All load checks pass, including lines in the files = rows read.
- Second count: `wc -l` gives 9,891,117 and 866,963; both files end in a line break. Minus the header, 9,891,116 and 866,962. Equal to load.
- Clean: `npidata` in 9,891,116, out 9,891,116, rejected 0; `othername` in 866,962, out 866,962, rejected 0. All seven clean checks pass, including both "no rejected rows" warnings (each failed with count 1 in 011).
- Model, merge, summarize: every check passes. Merge 866,962 before and after, match rate 1.0. Summary 1,301 groups, `rows` adds to 9,891,116. Same as 011.
- Seconds per stage: load 300, clean 680, model 64, merge 26, summarize 905. Wall clock 1,975 s (about 33 min). 011 took 315, 730, 67, 28, 933; the small drop is run-to-run noise, not this change.
- `work.db`: 18,795,249,664 bytes (011: 18,795,270,144).

**Judgment calls (change any you disagree with)**
- A header line with the wrong field count is skipped, not a bad row. Skip means the line is not read.
- `"skip"` is case sensitive and has no spaces, like the other config values.
- I also fixed the NPPES config's `note`, which said the header loads as a data row.

**Not checked:** Python 3.13 and SQLite 3.45.3. A second NPPES run.
**New chunks found:** none.
**Outputs kept:** `%TEMP%\data-prepper-nppes\runs\nppes\20261206T070409Z` (about 17.5 GiB, **temporary**). Delete after the check.

**Where to pick up**
1. A fresh qa-peer checks this branch against the chunk.
2. Push, PR, then Lauren merges.
