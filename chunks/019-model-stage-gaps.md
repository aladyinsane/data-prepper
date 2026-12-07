# 019: Model stage gaps

- **Status:** In progress
- **Who:** agent
- **Goal:** close three model-stage gaps from the 008 check, and the 006 "`work.db` with no report" gap that has the same cause.
- **Inputs:** `data_prepper/model.py`, `data_prepper/run.py`, `data_prepper/config.py`, `datasets/hcris/rules/020_fy_dates_in_order.sql`, `tests/test_model.py`, `tests/test_load.py`, `tests/test_summarize.py`, `README.md`. Lauren said defaults are fine (2026-11-22).
- **Output:**
  - A stage that stops with exit 2 (a data or SQL problem, not a disk error) after the run folder is made still writes its report, with an `error` key. The model report also has the rules run so far, the failed rule last with status `error`, and table counts.
  - Rule 020 also flags an RPT row whose begin or end date is empty.
  - A rule file or summary SQL file must be inside the dataset folder: an absolute path, a root or drive path, or `..` out of the folder is a config error.
- **Done when:**
  - [x] A SQL error in the second of three rules: exit 2, one line on stderr, and `03-model.json` lists rule 1 (`fail`) and rule 2 (`error`), with the error text and table counts. Rule 3 is not run. No later report.
  - [x] A failed transform after an applied one: the report shows the table as the applied transform left it.
  - [x] A load error after the run folder is made (header mismatch) writes `01-load.json` with `error`.
  - [x] Rule 020 flags an empty begin, an empty end and both empty (HCRIS rule test).
  - [x] `../x.sql`, `rules/../../x.sql`, an absolute path (even one inside the folder), `/x`, `\x` and `C:x` are refused for rule files; `..` and an absolute path for a summary SQL file. `rules/../rules/a.sql` still works.
  - [x] The new tests fail on `main` and pass here. Unit tests and `python -m data_prepper selftest` pass. README updated.
- **Out of scope:** the other 006 load gaps; merge (020).

## Handoff

The partial report is written by `run.py` for any stage that raises a config error, so it covers load, clean, merge and summarize too, not only model. Only model adds its own partial body; the others write `error` alone. Disk and file errors (OSError and SQLite disk codes) still write nothing, because the disk may be what failed.

Judgment calls:
- The failed rule is listed in the report with status `error`, and rules after it are left out (they did not run).
- The refusal of paths outside the folder applies to summary SQL files too, not only rule files, since they are read the same way.
- An absolute path is refused even when it points inside the dataset folder, so a config stays the same when the folder moves.
- Rule 020 now treats an empty date as a failure. HCRIS FY2023 has no empty FY dates (008 check: 0 null begin, 0 null end), so its result does not change.
