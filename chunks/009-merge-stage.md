# 009: The merge stage

- **Status:** PR open, waiting on check and merge
- **Who:** agent (a cheaper model is fine)
- **Goal:** join supplemental tables onto a main table without losing or multiplying rows, and report how well each join matched.
- **Inputs:**
  - `docs/adr/0001-package-design.md` and the code from chunks 006 to 008.
  - "Rules for all build chunks" in `chunks/006-skeleton-and-load.md`. They apply here.
  - Public HCRIS FY2023, same file as chunk 006.
- **Output:**
  - `data_prepper/merge.py`, wired into `run` after model, and into `selftest`.
  - The `merge` section in `datasets/hcris/dataset.json`.
  - Tests in `tests/`.

## What to build

**Config.** `merge` is a list. Each entry:

```json
{"left": "visits", "right": "clinics", "on": ["clinic_id"], "expect": "many_to_one",
 "columns": ["county"], "min_match_rate": 0.99}
```

- `left`, `right`: table names from `tables`. Any table can be a right side; there is no separate "supplemental" kind.
- `on`: the join columns. Either a list of names that are the same on both sides (`["clinic_id"]`), or, when the names differ, an object mapping each left column to its right column (`{"clinic_id": "site_id", "year": "fiscal_year"}`). The result keeps the left side's names; the right side's join columns are not brought over.
- `expect`: `many_to_one` or `one_to_one`. Nothing else in version 1. A many-to-many join is not supported.
- `columns`: optional. The right-side columns to bring over. Default: every right column except the `on` columns, `_file`, and `_row`.
- `min_match_rate`: optional, between 0 and 1.
- Config errors (exit code 2, before anything runs): an unknown table or column (on either side of `on`), an `expect` value that isn't one of the two, or a brought-over column whose name already exists on the left.

**How a join runs.** Entries run in the order listed. The first join on a left table reads `model_<left>` and writes `merged_<left>`; later joins on the same left table read and replace `merged_<left>`. The right side is always `model_<right>`.

- Every join is a left join. All left rows are kept. Left rows with no match get NULL in the brought-over columns.
- A NULL in any `on` column never matches.
- Before joining, create an index on the right side's `on` columns.
- A table that is never a left side gets no `merged_` table.

**Checks per join**, run in this order. The first three run before the join, and if one fails with severity error the join is not done.

1. Right side is unique on the `on` columns (error). This is the guard against rows multiplying.
2. For `one_to_one` only: left side is unique on the `on` columns (error).
3. Join columns have the same stored type on both sides (error). Compare the set of `typeof()` values of each `on` column on each side, ignoring null. A type mismatch gives a wrong join without any error. Which way depends on the declared column types: when one side is a typed `integer` column, SQLite turns the text `'01'` into `1` and they match; when neither side has a declared type (a column a model rule computed), the integer `1` and the text `'1'` do not match. This check is what catches both. (Corrected in chunk 020; the first version said only "zero matches".)
4. Rows after = rows before (error).
5. Match rate is at least `min_match_rate`, when set (error).

**Report `04-merge.json`**, one entry per join: `left`, `right`, `on`, `expect`, `rows_before`, `rows_after`, `left_rows_matched`, `left_rows_unmatched`, `left_rows_null_key`, `match_rate` (matched divided by rows before), `right_rows_unused` (right rows no left row matched), a sample of up to 20 unmatched key values with their row counts, the checks, and seconds taken.

After all joins, if any error check failed, write the report and exit with code 1.

**HCRIS.** One join: NMRC (left) to RPT (right) on the report record number, `many_to_one`, bringing over the provider number and the fiscal year begin and end dates, `min_match_rate` 1.0. Use the column names already in `datasets/hcris/dataset.json`.

- **Done when:**
  - [x] On made-up data, each of these gives exactly the expected table and report: a clean many-to-one join; a join where the column names differ between the two sides; unmatched left rows; null keys on the left; unused right rows; two joins in a row on the same left table.
  - [x] On made-up data, each of these stops with the right failed check and no `merged_` table written for that join: a duplicate key on the right; a `one_to_one` join with a duplicate on the left; an integer key on one side and a text key on the other; a match rate under the minimum.
  - [x] Each kind of config error gives a one-line message and exit code 2.
  - [x] HCRIS FY2023 runs load through merge from one command. `merged_nmrc` has 19,574,053 rows, the match rate is 1.0, and 0 rows are unmatched. These equal the numbers in the ADR's benchmark. If they don't, stop and say so.
  - [x] Seconds taken for the HCRIS join is in the Handoff.
  - [x] `python -m unittest discover tests` and `python -m data_prepper selftest` both pass, with merge added to selftest.
- **Out of scope:** inner, right, or full joins. Many-to-many joins. Fuzzy or approximate matching. Provider matching across releases (the `provider-changes` repo).

## Handoff

Built on branch `feat/009-merge-stage`. Evidence ran on `051b81a9e61f2a1c2aaa0b1a47f2cf6a9d5a23d9`. Commits after it: Handoff, STATUS and chunk-file edits only. 6 of 6 "Done when" boxes met. Nothing loosened. Merge of origin/main: none needed (branch cut from `5f1145e`, which was `origin/main`; fetched again before the push, still up to date).

Run on: Python 3.14.6, SQLite 3.50.4 (Windows, Harold). Python 3.13 and SQLite 3.45.3 not available here, so untested. Standard library only; `merge.py` imports sqlite3, time, and the package.

**Evidence, one per box**
1. Made-up data, good cases: `python -m unittest discover tests` gave 170 tests OK (31 new in `tests/test_merge.py`). `GoodJoins` covers a clean many-to-one, different column names (`on` object), a two-column key, unmatched left rows, null keys on the left, unused right rows (and null keys on the right), two joins in a row on one left table (the second joins on a column the first brought over), one_to_one, min rate met, and a model rule's output as input. Each asserts the exact merged table and report numbers.
2. Made-up data, stop cases: `FailingJoins` covers a duplicate on the right, a one_to_one duplicate on the left, an integer key against a text key, and a match rate under the minimum. Each asserts exit 1, the named check failed, and no `merged_` table (and no `_new_merged_` leftover). Also: the rows-after check forced to fail by blinding the uniqueness guard; a failed join skips later joins on its left table only.
3. Config errors: `ConfigErrors` covers an unknown left or right table, an unknown column on each side of `on`, an unknown brought column, a bad `expect`, a brought column already on the left (also from an earlier join, and from the default list), a bad `min_match_rate`, bad shapes, and a table name clashing with `merged_`. Each: exit 2, one stderr line, no run folder made.
4. HCRIS: `python -m data_prepper run datasets/hcris --data-root C:\dev\daita\data\bronze\cms-hcris-hospital-2552-10\files\20260928T081652Z_fy2023 --runs <temp>` exit 0, all four stages, 3m54s. `04-merge.json`: rows_before = rows_after = 19,574,053, matched 19,574,053, unmatched 0, null key 0, match_rate 1.0, right_rows_unused 0, all four checks pass. Second path: `select count(*) from merged_nmrc` gave 19,574,053; an inner join of `model_nmrc` and `model_rpt` gave 19,574,053; 0 rows with a null brought column. The numbers equal the chunk's, so there was nothing to stop on.
5. Seconds for the HCRIS join: 20.49 (from the report; includes the index, the counts, the join and the checks).
6. `python -m unittest discover tests`: 170 tests, OK. `python -m data_prepper selftest`: PASS load, clean, model, merge, exit 0.

**Checks I added can fail.** I broke each in `merge.py`, saw a unit test fail, and restored it (170 OK again): right-side uniqueness off (2 tests fail, selftest prints FAIL merge); left-side uniqueness off (1); type check off (1); null keys matching (`IS` for `=`) (2); min match rate always passing (2).

**Test-run provenance:** 2026-11-28, about 22:07 to 22:11 local time, worktree `C:\dev\data-prepper-wt\merge-stage`, commit `051b81a`. Final line of the run output: `run folder: C:\Users\laure\AppData\Local\Temp\data-prepper-009\runs\hcris\20261129T040756Z`. Outputs kept at that path (4 reports; `work.db` 7.9 GB). Temporary; can be deleted.

**Behavior changes reaching "Don't change" files:** none. The config now checks `merge` instead of ignoring it, and `merged_` is a reserved table-name prefix (a table called `merged_x` next to `x` is a config error). `run.py`'s `failed_errors` also reads checks inside a report's `joins`.

**Judgment calls (change any you disagree with)**
- Config checks columns against the columns listed in `tables`, plus ones earlier joins on the same left table bring over. A column a model transform adds cannot be named in `merge`. At run time, a column a transform dropped gives exit 2 with one line.
- Integer and real count as the same stored type in check 3 (SQLite compares them as numbers). A side with no non-null values passes the type check.
- Rows with a NULL in the key are left out of the uniqueness checks 1 and 2, since they never match.
- All three pre-join checks run even if one fails, so the report lists every problem. Checks 4 and 5 are then `skipped`.
- A failed join blocks later joins on the same left table (reported as `skipped`); other left tables still run.
- Check 5 with an empty left table: `match_rate` is null and the check passes.
- `columns` may be an empty list, and an explicit `columns` entry may name a right-side `on` column when the names differ.
- A join that fails check 4 or 5 builds its table first, then drops it. The right-side index is made per join and dropped after.
- `unmatched_sample` entries are `{"key": {col: value}, "rows": n}`, most rows first. `right_rows_unused` counts right rows with a null key as unused.

**What I added and why**
- `data_prepper/merge.py`: the stage.
- `data_prepper/config.py`: `Join` dataclass, merge parsing and errors, `merged_` reserved prefix.
- `data_prepper/run.py`: stage 4 in the list; failed checks inside `joins` stop the run.
- `datasets/hcris/dataset.json`: the NMRC to RPT join.
- `data_prepper/selftest.py`: two made-up merge datasets (clean, and a duplicate right key).
- `tests/test_merge.py`: 31 tests.
- `README.md`: a Merge section.

**Not checked:** Python 3.13 and SQLite 3.45.3. A left table of tens of millions of rows with a multi-column key (only the single-column HCRIS join was timed).
**New chunks found:** none.
**Questions for Lauren:** none.

**Where to pick up**
1. A fresh qa-peer checks this branch against the chunk.
2. After merge, chunk 010 (summarize).
