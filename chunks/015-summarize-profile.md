# 015: Summarize, a cheaper profile

- **Status:** In progress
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
  - [ ] NPPES with `"basic"`: a full run exits 0, every check in all five reports passes, and summarize takes well under 905 s.
  - [x] README says what the three values do.
- **Out of scope:** estimated distinct counts, profiling only some columns, profiles of tables read only by SQL summaries, other summarize items in STATUS.

## Handoff

(not yet written)
