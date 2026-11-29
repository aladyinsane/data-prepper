# 010: The summarize stage

- **Status:** PR open, waiting on check and merge
- **Who:** agent (a cheaper model is fine)
- **Goal:** write the grouped summaries each dataset asks for, plus a profile of every column, with counts and sums that are proven to add up.
- **Inputs:**
  - `docs/adr/0001-package-design.md` and the code from chunks 006 to 009.
  - "Rules for all build chunks" in `chunks/006-skeleton-and-load.md`. They apply here.
  - Public HCRIS FY2023, same file as chunk 006.
- **Output:**
  - `data_prepper/summarize.py`, wired into `run` after merge, and into `selftest`.
  - The `summarize` section in `datasets/hcris/dataset.json`, and `datasets/hcris/summaries/` for the custom one.
  - Tests in `tests/`.
  - `README.md`: the one command that runs all five stages, and where the outputs land.

## What to build

**Which table is read.** For a table name in the config, read `merged_<table>` if it exists, otherwise `model_<table>`.

**Config.** `summarize` is a list. Each entry:

```json
{"table": "visits", "group_by": ["county"], "totals": ["paid_amount"], "name": "visits_by_county"}
```

- `group_by`: one or more columns. `totals`: zero or more columns, each of type `integer` or `number`. This is the default kind: a row count and a sum per column.
- `name`: optional. Default: the table name, `_by_`, and the group columns joined with `_`.

There are two ways to get something other than counts and sums.

**Other built-in aggregations.** Add `aggregates` to an entry:

```json
{"table": "visits", "group_by": ["county"], "totals": ["paid_amount"],
 "aggregates": [{"column": "paid_amount", "fn": "avg"}, {"column": "visit_date", "fn": "max"}]}
```

- `fn` is one of `avg`, `min`, `max`, `count` (non-null values), `count_distinct`. These are the ones SQLite 3.45.3 has built in. `avg` needs a numeric column.
- Each adds a column named `<fn>_<column>`, after the `sum_` columns, in the order listed.

**Anything else: a summary written as SQL.** For medians, percentiles, ratios, or a summary across several tables:

```json
{"name": "paid_quartiles_by_county", "sql": "summaries/paid_quartiles_by_county.sql"}
```

- The file holds exactly one `select` (it may start with `with`), checked the same way as a rule file in chunk 008. Its result is written to `out/<name>.csv` as it comes, in the order the query gives.
- It can read any table by its plain name. The plain name points to `merged_<table>` when that exists, otherwise `model_<table>`.
- `name` is required. An entry has either `sql`, or `table` and `group_by`, never both.
- SQLite 3.45.3 has no median or percentile function. Window functions (`ntile`, `row_number`, `percent_rank`) are there and are the way to get them.

Config errors (exit code 2, before anything runs): an unknown table or column, a `totals` or `avg` column that is not numeric, an unknown `fn`, an entry that mixes the two kinds, a SQL file that is missing or is not one `select`, or two entries with the same name.

**Summary files.** One CSV per entry at `out/<name>.csv`:

- A header row. Columns: the group columns, then `rows`, then `sum_<column>` for each total, then the `aggregates` columns.
- Sorted by the group columns. UTF-8. A null group value is written as an empty field.
- Written with `csv.writer`, streamed from the query. Don't hold the result in memory.

**Profile.** For every table summarized, one entry per column: `count` (non-null), `nulls`, `distinct`, `min`, `max`. Skip `_file` and `_row`. Write the seconds taken per table, since `distinct` on a wide table is the slow part.

**Checks per summary.** These are a second route to the same numbers. They cover `rows` and the `sum_` columns only. Other aggregations and SQL summaries can't be checked this way (averages don't add up across groups), so the report marks them `"checked": false`. Checking those is on whoever wrote them.

1. The `rows` column adds up to the table's row count (error).
2. Each `sum_<column>` adds up to the same total as a plain `sum()` over the table with no grouping (error). For `number` columns allow a relative difference of 1e-9, since adding decimals in a different order changes the last digits. For `integer` columns the totals must be equal.

**Report `05-summarize.json`:** the profiles, and per summary the file name, table read, number of groups, grand total per column, the checks, and seconds taken. If any error check failed, write the report and exit with code 1.

**HCRIS.** Two summaries. The default kind: NMRC grouped by worksheet, line, and column, with the item value as the total. A SQL one, to prove the route works on real data: the number of reports per provider number from RPT, a structural count and not a methodology choice. Use the column names already in `datasets/hcris/dataset.json`.

- **Done when:**
  - [x] On made-up data with totals worked out by hand, the CSV has exactly the expected rows, order, header, and numbers, including a group whose value is null.
  - [x] On made-up data, the profile's `count`, `nulls`, `distinct`, `min`, and `max` are right for a text, an integer, a number, and a date column.
  - [x] On made-up data, each `fn` gives the hand-worked answer, and nulls are left out of `avg`, `min`, `max`, `count`, and `count_distinct`.
  - [x] On made-up data, a SQL summary that works out a median with window functions writes the hand-worked answer, and the report marks it unchecked.
  - [x] A summary reads `merged_<table>` when it exists and `model_<table>` when it doesn't (a test for each).
  - [x] Each kind of config error gives a one-line message and exit code 2.
  - [x] `python -m data_prepper run datasets/hcris --data-root <the fy2023 folder>` runs all five stages and writes five reports. This is the first "Done when" in `PROBLEM.md`.
  - [x] The default HCRIS summary has 254,458 groups, the number from the ADR's benchmark, and both checks pass. If the count differs, stop and say so.
  - [x] Seconds taken for the full five-stage HCRIS run, and the size of `work.db`, are in the Handoff. This is the first real measure of the ADR's "3 to 4 times" disk estimate.
  - [x] `python -m unittest discover tests` and `python -m data_prepper selftest` both pass, with summarize added to selftest.
- **Out of scope:** median or percentile as a built-in `fn` (they go through a SQL summary). Aggregations written in Python. Charts. Excel output. CCRs, per diems, or any other calculation that is a methodology choice.

## Handoff

Built on branch `feat/010-summarize-stage`. Evidence ran on `f9f846905894f1fa9bf4c50f87220eb73906b844`. Commits after it: Handoff edits only. The fix round after a qa-peer pass (below) is in this evidence commit. 10 of 10 "Done when" boxes met. Nothing loosened. Merge of origin/main: none needed (branch cut from `f38530c`, which was `origin/main`).

Run on: Python 3.14.6, SQLite 3.50.4 (Windows, Harold). Python 3.13 and SQLite 3.45.3 not available here, so untested. Standard library only. SQL used: window functions, `count(DISTINCT)`, `avg/min/max/sum`, all in 3.45.

**Evidence, one per box**
1. Made-up data, hand-worked totals: `python -m unittest discover tests` gave 202 tests OK (32 new in `tests/test_summarize.py`). `BuiltIn.test_counts_and_sums_with_a_null_group` asserts the exact CSV (header, rows, order, numbers) for seven visits with two in a null county group: `["", 2, 3.0, 5]`, `[N, 3, 15.0, 6]`, `[S, 2, 8.0, 2]`. Other tests: two group columns, default name, totals-then-aggregates column order.
2. Profile: `test_profile` asserts `count/nulls/distinct/min/max` for a text, an integer, a number and a date column, and that `_file` and `_row` are skipped.
3. Aggregates: `test_each_aggregate_ignores_nulls` asserts `avg`, `min`, `max`, `count`, `count_distinct` per group against hand-worked values, with nulls present in the averaged, counted and dated columns.
4. SQL summary: `SqlSummary.test_median_with_window_functions` writes a median per county (`3.0`, `7.5`, `4.0`) with `row_number` and `count() over`; the report has `"checked": false` and no checks. `test_sql_keeps_the_query_order` checks a `desc` order is kept.
5. Which table: `WhichTable` has a test for `merged_visits` (built-in and SQL plain name both read it, by grouping on a column the merge brought over), one for `model_clinics` (a right-side table never gets a merged table) and one for `model_visits` with no merge.
6. Config errors: `ConfigErrors` has 17 tests. Each asserts exit 2, one stderr line, and no run folder: unknown table, unknown group, total, and aggregate column, text and date totals, avg of text, unknown fn, mixed kinds, missing SQL file, SQL with two statements / a delete / only a comment, SQL entry with no name, duplicate names (also by case), duplicate output column, bad shapes.
7. `python -m data_prepper run datasets/hcris --data-root C:\dev\daita\data\bronze\cms-hcris-hospital-2552-10\files\20260928T081652Z_fy2023 --runs <temp>` gave exit 0 and printed five report lines; `reports/` holds `01-load.json` to `05-summarize.json`.
8. `05-summarize.json`: `nmrc_by_worksheet_line_column` has 254,458 groups (equals the chunk's number, nothing to stop on). Both checks pass (rows: 19,574,053 = rows of `merged_nmrc`; `sum_ITM_VAL_NUM` 307081378082214.6 equals the plain `sum()` within 1e-9). Second path for the group count: `wc -l` of the CSV gave 254,459 lines, one is the header. The SQL summary `reports_per_provider` has 6,046 rows, the same as `count(distinct PRVDR_NUM)` on `model_rpt`, and its counts add up to 6,109 = rows of `model_rpt`.
9. Full five-stage run: 327 seconds wall (5 min 27 s, the run on the evidence commit; earlier runs of the same stages took 328 and 330 s). Stage times from the report timestamps of the first run: load 34 s, clean 163 s, model 14 s, merge 20 s, summarize 97 s (profile of NMRC 78 s, default summary 19 s, SQL 0.01 s). `work.db` is 7,930,949,632 bytes (7.4 GiB). The source text is 824,384,826 bytes (0.82 GB: nmrc 677.7 MB, alpha 146.1 MB, rpt 0.6 MB; the zip is 136.6 MB). That is about 9.6 times the source text, not the ADR's "3 to 4 times". The file holds raw, clean, model and merged copies of NMRC, and the `alpha` table through load and clean and model. I did not stop on this: the chunk says to measure and report it.
10. `python -m unittest discover tests`: 202 tests, OK. `python -m data_prepper selftest`: PASS load, clean, model, merge, summarize; the summarize line has its own check (`check_summarize` checks `amt_by_county.csv`, the report and a profile row).

**Checks I added can fail.** I broke each in `summarize.py`, saw failures, and restored it from a copy (200 OK again). The rows check (added 1 to the running row total): 10 of 30 summarize tests failed and selftest printed FAIL merge with `summary checks ['fail', 'pass']`. The sums check (added 1 to each group sum): 3 summarize tests failed and selftest printed `['pass', 'fail']`. `test_failed_check_writes_the_report_and_exits_1` forces the tolerance function to false and asserts the report is written, exit 1, and the failing checks named.

**Fix round (qa-peer findings, all done):** (1) the sums check no longer keeps a list of group sums: a running exact sum (`add_exact`, the partials method `math.fsum` uses; a plain int for integer totals) is kept as rows stream. A test checks it equals `math.fsum` on 5,000 mixed values with cancellation and stays under 40 partials. On HCRIS the grand total is the same, 307081378082214.6. (2) README timing and size updated. (3) STATUS has 010 under In progress only. (4) A median test with an odd group (1, 2, 100 gives 2, not 34.3). (5) selftest prints its own PASS or FAIL summarize line (broken on purpose, it printed FAIL summarize; a FAIL merge line also shows then, because the run exit code is 1). Broken on purpose and restored: `add_exact` without its low part failed 1 test. The 1e-9 tolerance and the profile scope are unchanged. I added no test for a group total that nets to about zero: the tolerance is relative to the larger total, so a column that nets to about zero could fail on rounding. That is a known gap and Lauren's call.

**Test-run provenance:** 2026-11-28 about 22:45 to 22:51 Central (UTC 2026-11-29 04:45 to 04:51), worktree `C:\dev\data-prepper-wt\summarize-stage`, commit `f9f846905894f1fa9bf4c50f87220eb73906b844`, final line: `EXIT 0 SECONDS 327`. Outputs kept at `C:\Users\laure\AppData\Local\Temp\data-prepper-010\runs3\hcris\20261129T044502Z` (`work.db` 7.4 GiB, five reports, two CSVs of 254,459 and 6,047 lines; temporary). My earlier run folders are deleted. Left in that folder: `run1.log`, `run2.log`, `run3.log`, and `runs3`.

**Behavior changes reaching "Don't change" files:** none. `config.py` gained the `summarize` section (it was accepted and ignored before); `run.py` gained the stage and reads `summaries[].checks` in `failed_errors`. No earlier stage's behavior changed; the 170 earlier tests pass unchanged.

**Judgment calls (change any you disagree with)**
- Columns are checked at config time against `tables` plus the columns a merge brings over, as merge does. A column a model transform adds cannot be used (a rule dropping a column gives exit 2 when the summary runs).
- The profile covers tables read by a built-in summary only. A SQL summary can read anything, so its tables are not known.
- A SQL summary's file needs no `-- kind` header. It is read with the rule-file parser (one select) and run as written, with no wrapper, so its order is kept.
- CSV line ends are LF (`lineterminator="\n"`), not the csv module's CRLF.
- The report's `table_read` is the table name (`merged_nmrc`). `groups` is the number of rows written. `grand_totals` holds `rows` and each `sum_` column, null for a SQL summary.
- A `number` total is re-added with `math.fsum` and compared with SQLite's `sum()`. The tolerance is relative to the larger of the two, so a column that cancels to near zero could fail on rounding. If a group's values are all null its sum is null and the plain sum must be null too.
- Group columns may be any type, `_file` and `_row` are not allowed (not columns in config).
- The HCRIS default summary has an explicit name `nmrc_by_worksheet_line_column`, since the default name would carry upper-case column names. The SQL one is `reports_per_provider`.
- The profile runs in one scan per table with five aggregates per column. It is the slow part (78 s for NMRC, three times the summary itself).
- Python-side SQL errors in a summary give exit 2, one line, like a model rule. A report is not written in that case, the same gap as the model stage.

**What I added and why**
- `data_prepper/summarize.py`: the stage.
- `data_prepper/config.py`: `Summary`, the `summarize` parser, `read_summary_sql`, and a column-type table for merged columns.
- `data_prepper/run.py`: the stage entry and failed-check reading.
- `data_prepper/selftest.py`: summarize in the passing merge dataset (an `amt` column added to its visits).
- `datasets/hcris/dataset.json`, `datasets/hcris/summaries/reports_per_provider.sql`: the two HCRIS summaries.
- `tests/test_summarize.py`: 32 tests.
- `README.md`: a Summarize section, the five-stage command, and the outputs.

**Not checked:** Python 3.13 and SQLite 3.45.3 (not available here). Whether the `distinct` profile is acceptable on a table with hundreds of columns and tens of millions of rows (the made-up wide benchmark was not rerun).
**New chunks found:** none written. Possible: a profile that can be switched off or limited to some columns, if the 78 s matters on wide tables. A disk-use look at dropping earlier stage tables, since `work.db` is 9.6 times the source text (ADR decision).
**Questions for Lauren:**
- `work.db` came to 9.6 times the source text, against the ADR's 3 to 4 times. Keep every stage's tables as now? Default: yes, as built.
- Is 78 s for the NMRC profile fine? Default: yes.

**Where to pick up**
1. A fresh qa-peer checks this branch against the chunk.
2. Then Lauren merges; chunk 011 (NPPES) and the remote-desktop trial (012) follow.
