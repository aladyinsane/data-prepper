# 016: Quote any column name

- **Status:** Done (PR open, waiting on the merge)
- **Who:** agent
- **Goal:** a `"` in a column name made by a model rule no longer breaks a later stage.
- **Inputs:** `q()` in `data_prepper/clean.py`, `merge.py`, `model.py`, `summarize.py`; `tests/test_summarize.py`. Found by the 015 check: a model-rule column `it"s` made summarize exit 2.
- **Output:** each `q()` doubles a `"` inside the name, as SQLite expects. One new test.
- **Done when:**
  - [x] A model rule that makes a column `it"s` runs through summarize with exit 0, and the profile has that column (new test; it failed with exit 2 before the fix).
  - [x] Unit tests and `python -m data_prepper selftest` pass.
- **Out of scope:** names the config already limits to letters, digits and `_` (table names, load columns, summary names). The other summarize items in STATUS.

## Handoff

The config only allows load-stage columns in `group_by`, `totals` and `aggregates`, so a model-rule column reaches summarize only through the profile, which reads every column. The test covers that path. Clean, merge and model never saw such a name in the test run (model passed it through before the fix); their `q()` got the same one-line fix so the four copies stay alike. Two places build quotes by hand (`clean.py:158`, `load.py:192`); both use names the config checks, so they were left alone.

**qa-peer.** A fresh qa-peer passed it, no blockers. The new test fails on `main` (exit 2) and passes on the branch. Its own made-up dataset gave exit 2 on `main` and exit 0 on the branch, with the profile's distinct count matching a hand count. A second dataset with five odd names (`a b`, `a""b`, `"`, `x"`, `y"z"`) through a check, a merge and a summary also gave exit 0 on the branch. Line ends unchanged. Nits left: the test checks only the profile (the exit 0 already shows the run finished); the four `q()` copies stay duplicated.
