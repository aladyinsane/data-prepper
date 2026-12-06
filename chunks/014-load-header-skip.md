# 014: Load option to skip a header row

- **Status:** In progress
- **Who:** agent
- **Goal:** let a source say `"header": "skip"`, so a file whose header names cannot match the config (spaces, brackets, free text) loads without the header becoming a data row.
- **Inputs:** `data_prepper/config.py`, `data_prepper/load.py`, `data_prepper/selftest.py`, `tests/test_config.py`, `tests/test_load.py`, `README.md`, `datasets/nppes/dataset.json`, [chunk 011](011-nppes-by-config.md) Handoff (the design gap). Lauren, 2026-12-06: "skip" is the value. NPPES monthly file at `C:\data\nppes\2026-11` (read only).
- **Output:** the changed files above, and this chunk's Handoff.
- **Done when:**
  - [ ] `header` accepts `true`, `false` or `"skip"`. Any other value (another string, a number, null) is a config error: one line naming `tables.<name>.source.header`, exit 2.
  - [ ] With `"skip"`, line 1 of each file is passed over without comparing names, and `_row` numbers stay file line numbers (the first data row is 2). This holds for several files matched by one pattern and for a zip member.
  - [ ] With `"skip"`, a file that has only a header loads 0 rows, and an empty file loads 0 rows with no error. Each case has a test.
  - [ ] With `"skip"`, the line-count check in the load report agrees (no false line difference from the skipped row).
  - [ ] `true` and `false` behave as before: every existing test passes unchanged.
  - [ ] A test fails on the old code and passes on the new: a file with a free-text header and `"skip"` loads only its data rows.
  - [ ] Selftest covers `"skip"` and passes.
  - [ ] README documents the three values in the source section.
  - [ ] NPPES config uses `"skip"` on both tables. A full run exits 0: load rows 9,891,116 for `npidata` and 866,962 for `othername`, equal to `wc -l` minus 1, and clean rejects 0 on both. The clean "no rejected rows" warnings pass. Seconds per stage are recorded.
- **Out of scope:** the other load gaps from 006 (including the empty-file "file has None" message under `true`). Summarize profile speed. Any change to `true` or `false`. `STATUS.md`.

## Handoff

Written at the end of each session: what was done, what was found, where to pick up, questions for Lauren.
