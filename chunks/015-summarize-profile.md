# 015: Summarize, a cheaper profile

- **Status:** Done (PR open, waiting on the merge)
- **Who:** agent
- **Goal:** let a dataset choose how much of a profile summarize writes, so a wide table does not spend most of the run on distinct counts.
- **Inputs:** `data_prepper/config.py`, `data_prepper/summarize.py`, `tests/test_summarize.py`, `tests/test_config.py`, `datasets/nppes/dataset.json`, `README.md`. Chunk 011 measured the profile at 933 s of about 2,073 s on NPPES (330 columns); the 014 run took 905 s. On made-up data (200,000 rows, 60 columns) the full profile took 3.9 s and the same without `count(DISTINCT)` took 0.5 s.
- **Output:** a top-level dataset key `"profile"`: `"full"` (the default, as now), `"basic"` (count, nulls, min, max; no `distinct` key) or `"off"` (no profile). The report body gains `"profile"` with the level used. NPPES uses `"basic"`.
- **Done when:**
  - [x] With no `"profile"` key, the report and its profiles are the same as on `main` (existing tests unchanged and passing).
  - [x] `"basic"` gives count, nulls, min and max equal to `"full"` on made-up data, with no `distinct` key.
  - [x] `"off"` gives an empty `profiles` object; summaries and their checks are unchanged.
  - [x] Any other value (wrong case, a space, a boolean, a number, null) is exit 2 naming `profile`.
  - [x] `"profile"` is in the report body as the level used.
  - [x] Unit tests and `python -m data_prepper selftest` pass.
  - [x] NPPES with `"basic"`: a full run exits 0, every check in all five reports passes, and summarize takes well under 905 s.
  - [x] README says what the three values do.
- **Out of scope:** estimated distinct counts, profiling only some columns, profiles of tables read only by SQL summaries, other summarize items in STATUS.

## Handoff

**NPPES run (step 2).** `datasets/nppes/dataset.json` has `"profile": "basic"`. Command: `python -m data_prepper run datasets/nppes --data-root C:\data\nppes\2026-11 --runs %TEMP%\data-prepper-nppes\runs`, on `4412473` plus this config change. Exit 0, 1,167 s wall. Seconds from report start and finish: load 295, clean 682, model 64, merge 26, summarize 100 (the profile of 330 columns 86.9 s, the summary 12.4 s). The 014 run took 905 s in summarize and 1,975 s in all. Load 9,891,116 and 866,962 rows, 0 bad, the same as 014. Every check in all five reports passes. Second way: count, nulls, min and max of four columns (`npi`, `entity_type_code`, `other_provider_identifier_state_15`, `certification_date`) recomputed with separate queries on `work.db` all match the profile. The run folder (18 GiB) was deleted after the checks.

**qa-peer (step 3).** A fresh qa-peer passed it with nits, no blockers. It compared 7 made-up datasets on `origin/main` and the branch: with no key the only change is the new `"profile"` key in the report. `"basic"` equalled `"full"` minus `distinct` on a 29-column table and matched separate per-column queries. It also tried an empty table, a SQL-only section, a column name with a space, and `"note"` beside `"profile"`. Fixed from its nits: the README says `"off"` gives an empty `profiles`, and this status line. Left: `q()` in summarize.py does not escape a `"` in a column name, so such a column fails summarize with exit 2 (pre-existing on `main`; under Ready). The NPPES second check covered 4 of 330 columns and the run folder is gone, so the timing evidence can't be checked again.
