# data-prepper

A small Python package, plus per-dataset config, for the stages Lauren keeps rebuilding: load, clean, model, merge supplemental data, and summarize. Each project imports it and supplies its own config and rules.

Background and design decisions are in `OVERVIEW.md`. Where things stand is in `STATUS.md`.

## Usage

Everything below was run on the laptop (Python 3.14.6, SQLite 3.50.4). It has not been run on the remote desktop yet.

All five stages exist: load, clean, model, merge, and summarize. `run` does all five in order, with one command. Run these from the repo folder:

```
python -m data_prepper run <dataset folder> [--data-root <folder>] [--runs <folder>]
python -m data_prepper run <dataset folder> --url <link> [--month yyyy-mm] [--data-home <folder>] [--runs <folder>]
python -m data_prepper selftest
python -m unittest discover tests
python tests/large_file_check.py
```

- `<dataset folder>` holds a `dataset.json`. `datasets/hcris` is the HCRIS one.
- `--data-root` is the folder relative `source.path` values are resolved against. Default: the dataset folder.
- `--runs` is where run folders go. Default: `runs/` in the current folder. Each run makes `runs/<dataset>/<run id>/` with `work.db`, `reports/`, and `out/`.
- Exit codes: 0 success, 1 a check with severity error failed (the report is written first), 2 bad config, bad arguments, or a file or folder that cannot be read or written (for example a zip member packed with Deflate64 or encrypted, `--runs` pointing at a file, more columns than SQLite allows, or a full disk). Exit 2 prints one line on stderr. If a stage stops with exit 2 after the run folder is made, its report is still written, with an `error` key holding that line, unless the cause is an OS or disk error (no permission, a full disk, a SQLite I/O error). A bug in the code still shows a Python traceback.
- The load report is `reports/01-load.json`: files with size and SHA-256, rows read, rows loaded, rows with the wrong number of fields. Those rows go to `badrows_<table>` in `work.db`. Rows loaded and rows bad are counted from the two tables after loading, not from the loop that inserts them.
- The report has three checks per table, all severity error: no rows with the wrong number of fields, rows read = rows loaded + rows bad, and lines in the files = rows read. The last one fails when a quote swallows line breaks, so a file with a quoted field that really does span lines fails it too. It also fails when a quote is left open on a last line with no line break after it.
- `header` in a table's `source` is `true`, `false` or `"skip"`. `true`: line 1 of each file must equal the config's column names, in order, or the run stops with exit 2. `false`: there is no header; every line is data. `"skip"`: line 1 of each file is passed over without reading its names, for files whose header has spaces or other characters a config name cannot. The skipped header must be one line: a header that runs past line 1 (usually an unclosed quote, which would swallow the rows after it) stops the run with exit 2. With `true` or `"skip"`, `_row` still counts the header, so the first data row is 2.
- `"quoting": false` in a table's `source` turns quote handling off, so quote characters are stored as text. Default is true.
- Blank lines at the end of a file are ignored. A blank line anywhere else is a bad row. In a one-column table a blank line is an empty value instead, at the end of a file or anywhere else, and is loaded.
- With `"encoding": "utf-8"`, a UTF-8 byte order mark at the start of a file is dropped, so it never ends up in the first value or the header. With any other encoding, a file that starts with one stops the run with exit 2.
- `_file` is the bare file name (`<zip name>:<member>` for a zip member), so two files with the same name in different folders look the same.
- The clean stage turns each `raw_<table>` into `clean_<table>` (typed) and `reject_<table>`, and writes `reports/02-clean.json`. A column `type` is `text`, `integer`, `number`, or `date`. A `date` column needs a `format` in Python `strptime` codes; it is stored as `YYYY-MM-DD`. Leading and trailing spaces are removed; an empty value is null, which is not a type failure. `required: true` means null is a reject. A rejected row goes to `reject_<table>` with `reason` listing every problem in column order, then its raw text unchanged. Nothing is fixed or dropped.
  - `integer`: optional sign, then digits, within SQLite's 64-bit range. `number`: optional sign, digits, optional `.` and digits (so `5.` and `.5` fail), optional exponent; no commas, currency signs, `NaN`, `inf`, or a value too big for a float. `date` passes when `datetime.strptime` accepts it, so a format with no year (such as `%m/%d`) gives year 1900 and rejects `02/29`. A column cannot be named `reason` (the reject table has one). These rules are in `data_prepper/clean.py`.
  - The report has, per table: rows in, rows out, rows rejected, rejects by single problem, nulls per column (in `clean_<table>`), duplicate keys, up to 20 duplicate key values, exact duplicate rows, and seconds. Duplicate keys are counted on `clean_<table>` as the number of key values on more than one row. Exact duplicate rows are the extra copies (three identical rows count as 2), compared on the typed, trimmed values. A table with no `key` skips the key check.
  - Checks: rows in = rows out + rows rejected (error), no duplicate keys (error), no exact duplicate rows (warn), no rejected rows (warn). Rejects alone do not stop the run.
  - If load fails an error check, the run stops there and clean does not run.
- `--url` downloads one public file (see Download below) to `<data home>\<dataset>\<yyyy-mm>\`, then runs all five stages with that folder as the data root. `<dataset>` is the config's `dataset` value. `--month` is the folder name; the default is this month on the local clock. `--data-home` defaults to `C:\data`. The config is read before anything is downloaded. `--month` or `--data-home` without `--url`, `--url` with `--data-root`, or a month that is not `yyyy-mm` exits 2. The month folder must hold only what this link brings (the file, `download.json`, and its own `.part` from a cut-off try): any other file stops the run with exit 2. Each table's `source.path` must match only the downloaded file: a path with `..`, a full path, the file's name in another case or with a trailing dot or space, or a pattern that also matches `download.json` stops before the run folder is made. After load, every file read must have the download's name and SHA-256, or the run stops with exit 2. An empty `--data-home` exits 2; a relative one is shown as an absolute path. A download that stops exits 2 before a run folder is made. Running the same command again reuses the file, with no download.
- `selftest` builds small made-up datasets in a temp folder and checks all five stages against known answers, and `run --url` against a test server on 127.0.0.1. It needs no data files and no internet.
- The model stage runs the rule files named in the config's `model` section and writes `reports/03-model.json`. See "Writing rules" below.
- `tests/large_file_check.py` is not part of the normal test run. It makes 200 MB and 1 GB made-up files, so it needs Windows, a few minutes, and about 1.5 GB of temp disk.

Example, HCRIS FY2023 from the read-only daita copy:

```
python -m data_prepper run datasets/hcris --data-root C:\dev\daita\data\bronze\cms-hcris-hospital-2552-10\files\20260928T081652Z_fy2023
```

With all five stages that took about 5.5 minutes and made a 7.4 GiB `work.db` (every stage keeps its tables).

Python 3.13 and SQLite 3.45.3 (the remote desktop) were not available here, so neither was tested. The unit tests and selftest also pass on Python 3.12.15, so nothing newer than 3.12 is in use.

## Download

`data_prepper/download.py` fetches one public file from an `http` or `https` link into a folder, unchanged. `run --url` uses it.

- The file name is the last part of the URL's path after redirects; a query string is not used (`/get?file=x.zip` saves as `get`). Names Windows does not allow, including device names such as `CON` or `nul.zip`, stop. The server must send `Content-Length`, and the folder's drive must have at least that much free, or it stops before writing anything.
- The file is written to `<name>.part` and renamed to `<name>` only when every byte has arrived. A failed or cut-off download leaves at most the `.part` file. The next try of the same link replaces it. `run --url` never runs on a folder that holds a `.part` file; load itself does not skip `.part` files, so a hand `--data-root` run with a wide `path` pattern could read one.
- `download.json` next to the file records the link, the final URL, the UTC time, the bytes, the SHA-256 and the server's `Last-Modified`.
- One download per folder. If the file is already there, it is reused, with no download, only when `download.json` names the same link, the file still has the recorded SHA-256, and the server still gives the same size and `Last-Modified`. Anything else stops, including a file with no `download.json`. Nothing is overwritten, renamed or deleted.
- Every stop is one line, exit 2.

## Merge

The merge stage joins other tables onto a main table and writes `reports/04-merge.json`. The config's `merge` section is a list, run in the order listed:

```
"merge": [{"left": "visits", "right": "clinics", "on": ["clinic_id"], "expect": "many_to_one",
           "columns": ["county"], "min_match_rate": 0.99}]
```

- `left` and `right` are tables from `tables`. Any table can be a right side. `on` is a list of column names that are the same on both sides, or an object mapping each left column to its right column (`{"clinic_id": "site_id"}`). The result keeps the left names. `expect` is `many_to_one` or `one_to_one`. `columns` (optional) are the right columns to bring over; the default is every right column except the `on` columns, `_file`, and `_row`. `min_match_rate` (optional) is from 0 to 1.
- The first join on a left table reads `model_<left>` and writes `merged_<left>`. Later joins on the same left table read and replace `merged_<left>`, so they can use columns an earlier join brought over. The right side is always `model_<right>`. Every join is a left join: all left rows are kept, and unmatched ones get NULL. A NULL in any `on` column never matches. A table that is never a left side gets no `merged_` table.
- Config errors (exit 2, before anything runs): an unknown table or column, an `expect` that is not one of the two, a brought-over column that already exists on the left (including one an earlier join brought), a `min_match_rate` outside 0 to 1. The config is checked against the columns listed in `tables`, so a column a model rule adds cannot be used. If a model rule drops a column the join needs, the run exits 2 when the join starts.
- Checks per join, in order (all severity error): right side unique on the `on` columns; for `one_to_one`, left side unique too; the join columns have the same stored type on both sides (integer and real count as one type; a side with no values passes); rows after = rows before; match rate at least `min_match_rate`. The first three run before the join and all three are reported; if one fails, the join is not done. A failure in the last two drops the new table, so no `merged_` table is written for that join. Rows with a NULL in the key are left out of the uniqueness checks, since they never match.
- After a failed join, later joins on the same left table are reported as `skipped`. Joins on other left tables still run. Then the run exits 1.
- The report has, per join: `left`, `right`, `on`, `expect`, `rows_before`, `rows_after`, `left_rows_matched`, `left_rows_unmatched` (a key with no match; null keys are counted apart), `left_rows_null_key`, `match_rate` (matched over rows before; null when the left is empty), `right_rows_unused`, up to 20 unmatched keys with their row counts, `checks`, `seconds`. A join stopped by checks 1 to 3 has only the first of these filled in.

## Summarize

The summarize stage writes the grouped summaries the config's `summarize` section asks for, plus a profile of every column. It writes `reports/05-summarize.json` and one CSV per summary at `out/<name>.csv` in the run folder. A table name reads `merged_<table>` if the merge stage made it, otherwise `model_<table>`. The `summarize` section is a list. There are two kinds of entry.

Built in, a row count and a sum per column, optionally more aggregations:

```
{"table": "visits", "group_by": ["county"], "totals": ["paid_amount"], "name": "visits_by_county",
 "aggregates": [{"column": "paid_amount", "fn": "avg"}, {"column": "visit_date", "fn": "max"}]}
```

- `group_by` has one or more columns. `totals` has zero or more `integer` or `number` columns. `name` is optional; the default is the table name, `_by_`, and the group columns joined with `_`. `fn` is `avg` (numeric columns only), `min`, `max`, `count` (non-null values) or `count_distinct`. Nulls are left out of all of them.
- The CSV has a header, then the group columns, `rows`, `sum_<column>` for each total, then `<fn>_<column>` for each aggregate in the order listed. It is sorted by the group columns (a null group sorts first and is an empty field), UTF-8, with LF line ends, and is streamed from the query.

Written as SQL, for medians, percentiles, ratios, or a summary across tables:

```
{"name": "paid_quartiles_by_county", "sql": "summaries/paid_quartiles_by_county.sql"}
```

- The file holds exactly one `select` (it may start with `with`), checked like a rule file; no header comments are needed. It reads any table by its plain name (which means `merged_<table>` when that exists, otherwise `model_<table>`). The result is written in the order the query gives, with the query's column names as the header. SQLite 3.45.3 has no median function; use window functions (`row_number`, `ntile`, `percent_rank`). `name` is required, and an entry has `sql`, or `table` and `group_by`, never both.
- Config errors (exit 2, before anything runs): an unknown table or column, a `totals` or `avg` column that is not integer or number, an unknown `fn`, an entry that mixes the two kinds, a SQL file that is missing, outside the dataset folder, or is not one `select`, a missing `name` on a SQL entry, two entries with the same name (not case sensitive), or two output columns with the same name. The config is checked against the columns listed in `tables` plus the ones a merge brings over, so a column a model rule adds cannot be used. A SQL error found when a SQL summary runs also exits 2, with one line.
- Checks for a built-in summary (both severity error): the `rows` column adds up to the table's row count, and each `sum_<column>` adds up to a plain `sum()` over the table. `integer` totals must be equal; `number` totals may differ by 1e-9 of the sum of the absolute values in the column. Aggregates and SQL summaries are not checked this way (`"checked": false` for SQL summaries), so checking those is on whoever wrote them.
- The profile has, for each table a built-in summary reads: `count` (non-null), `nulls`, `distinct`, `min` and `max` for every column except `_file` and `_row`, the rows, and the seconds taken.
- A top-level `"profile"` key sets how much profile: `"full"` (the default), `"basic"` (no `distinct`, which is most of the time on a wide table) or `"off"` (an empty `profiles`). The report's `profile` says which was used.
- The report has the profiles, and per summary: `name`, `kind`, `file`, `table_read`, `groups` (rows written), `grand_totals`, `checked`, `checks`, `seconds`. If an error check failed the report is written and the run exits 1.

## Writing rules

The model stage runs `.sql` rule files against the clean tables. The config's `model` section maps a table name to a list of rule files (paths relative to the dataset folder, and inside it: an absolute path, or `..` out of the folder, is a config error):

```
"model": {"nmrc": ["rules/010_nmrc_has_report.sql"], "rpt": ["rules/020_fy_dates_in_order.sql"]}
```

Tables run in the order they appear in `model`, and the rules for a table run in the order listed (not by file name). A table with no rules is still copied.

A rule file is header comments, then exactly one `select` statement (it may start with `with`), with or without a final `;`:

```sql
-- kind: check
-- severity: error
-- Rows returned are the rows that break the rule.
select visit_id, paid_amount from visits where paid_amount < 0;
```

- `-- kind:` is `check` or `transform`. Required. `-- severity:` is `error` or `warn`. Required on a check, not allowed on a transform. Keys and values are not case sensitive. Other comment lines are ignored. Only the `--` lines before the statement count as header.
- A missing or unknown header value, a repeated header, more than one statement, no statement, a statement that is not a `select`, an unreadable file, or a table name in `model` that is not in `tables`, a table name that clashes with a stage's own table (`x` and `model_x`, or `x` and `clean_x`, and so on) is a config error: one line naming the file, exit code 2. All rule files are read when the config is read, so this happens before load starts.
- A SQL or data error found when a rule runs (a misspelled column, for example) also exits 2 with one line naming the file. `03-model.json` is still written: the rules run so far, the failed rule last with status `error`, table counts, and an `error` key. A transform that failed leaves `model_<table>` as it was.
- At the start of the stage every config table gets `model_<table>`, a copy of `clean_<table>`, and a temp view with the plain table name that selects from it. Rules use the plain names (`visits`) and can read any table in the dataset. `clean_<table>` is never changed.
- A **check** returns the rows that break the rule; nothing changes. Status is `pass` (no rows) or `fail`. The report has `rows_failing` and up to 20 of those rows.
- A **transform**'s result becomes the new `model_<table>` for the table it is listed under, so a later rule sees the new rows and columns. `_file` and `_row` survive only if the query selects them. Columns the query computes have no declared type in SQLite; columns copied straight from the table keep theirs.
- All rules run and the report is written. Then, if any check with severity `error` failed, the run exits 1. The one exception: after a failed error check on a table, later transforms listed for that same table are reported as `skipped`. Later checks on it still run, and other tables are not affected.
- `03-model.json` has one entry per rule in run order (`table`, `file`, `kind`, `severity`, `status`, `rows_failing` and `sample` for a check, `rows_before` and `rows_after` for a transform, `seconds`), and per table `rows_in` and `rows_out`. `rows_before` and `rows_after` are null for a skipped transform.
- SQL runs on SQLite 3.45.3 on the remote desktop. Don't use anything newer.
