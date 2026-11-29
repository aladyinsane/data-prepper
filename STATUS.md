# Status

Current state only. Git history records what happened.

## Waiting on Lauren

- [PR #21](https://github.com/aladyinsane/data-prepper/pull/21), chunk 011 NPPES: does box 3 ("rows loaded equals a line count minus the header") count as met? Load counts the header as a row (9,891,117), clean rejects it, and clean rows out equal the 9,891,116 records. Default: yes, with the box annotated and a new chunk for the header gap. Also: should the summary count the 360,013 deactivated NPIs (blank but NPI and dates)? Default: yes. Claude merges after her answer.
- Clone the repo on the remote desktop (it is public now) and run `python -m data_prepper selftest`, then report the output. This is the first run on Python 3.13 and SQLite 3.45.3.

## In progress

- [011](chunks/011-nppes-by-config.md): NPPES by config only, [PR #21](https://github.com/aladyinsane/data-prepper/pull/21). Runs all five stages with no package change: 11.8 GB source, 9,891,116 rows, 330 columns, about 35 min, `work.db` 18.8 GB (1.6x source). Fresh qa-peer: pass with fixes (wording); fixes in progress. Run output `%TEMP%\data-prepper-nppes\` is temporary (about 19 GB).
- 013: summarize sums check and nits, [PR #20](https://github.com/aladyinsane/data-prepper/pull/20), worktree `C:\dev\data-prepper-wt\summarize-fixes`. Three fix rounds; qa-peer round 4 running.

## Ready

- Brief (Opus): a source link in, a prepared dataset out. Lauren, 2026-11-29: "I want to be able to provide a source link and data prepper does the rest." Adds a download step that saves to `C:\data\<dataset>\<yyyy-mm>\` before load. This changes `PROBLEM.md`, so the brief needs her OK before anything is built. 011 can go first; its numbers feed the brief.
- Merge stage nits from the 009 check (no chunk file yet): a `note` key inside an `on` object is read as a column name (exit 2; chunk 006 says `note` is ignored anywhere); selftest's merge part skips the type check and multi-column keys, which matter for SQLite 3.45 on the remote desktop; chunk 009 says a type mismatch gives zero matches, but SQLite quietly coerces text `'01'` to integer `1` and matches (check 3 still stops it).
- Summarize sums check (Lauren, 2026-11-29, default): measure the 1e-9 tolerance against the sum of absolute values, so a column whose total nets to about zero no longer fails on rounding (194 of 200 made-up sets failed). Small fix chunk, no chunk file yet. Do it with the summarize nits below.
- Summarize nits from the 010 checks (no chunk file yet): when only summarize fails, selftest also prints a false "FAIL merge" (`check_merge` compares the whole run's exit code); chunk 010's Handoff says 30 tests in `test_summarize.py`, now 32; selftest covers only the integer sum path.
- Model stage: write a partial `03-model.json` before exiting 2 when a SQL error stops a rule (from 008; Lauren said defaults are fine, 2026-11-22). Same kind of gap as the 006 "`work.db` with no report" item below, so do them together. No chunk file yet. Details in the [008 Handoff](chunks/008-model-stage.md).
- Model stage: rule 020 (`020_fy_dates_in_order.sql`) also flags an empty begin or end date (from 008). No chunk file yet.
- Model stage: refuse rule files outside the dataset folder, meaning absolute paths and `..` (from 008). No chunk file yet.
- [011](chunks/011-nppes-by-config.md): NPPES by config only. Unblocked: the November 2026 V2 file is in `C:\data\nppes\2026-11\` (zip 1.1 GB, downloaded 2026-11-29 with Lauren's OK; unzipped 12.1 GB, main file `npidata_pfile_20050523-20261102.csv` 11.8 GB, plus the layout and code-value PDFs). Use it as `--data-root`; read only.
- [012](chunks/012-remote-desktop-trial.md): trial on the remote desktop. Lauren's. The remote desktop has 203 GB free (Lauren, 2026-11-20); HCRIS FY2023 through all five stages makes a 7.4 GiB `work.db`. The repo is public, so it can be cloned there.
- Load gaps left from 006 (a later chunk; no chunk file yet). Lauren said on 2026-11-20 these can wait: a stray quote on the last line of a file with no final line break still passes; the parse-error line can be far below the quote that caused it; an exit 2 after the run folder is made leaves a `work.db` with no report; "at byte N" in the bad-encoding message is not a file offset; an empty file with a header reports "file has None"; `csv.field_size_limit` is set at import for the whole process; a UTF-8 BOM in a file declared as another encoding is stored in the first value. Details in the [006 Handoff](chunks/006-skeleton-and-load.md).

## Done

- Lauren, 2026-11-29: the four merge-stage calls from 009 stay as built (blank keys under `one_to_one` go unmatched; an empty left table passes `min_match_rate`; no join on model-stage columns until a dataset needs it; merge and clean count NULL-key duplicates differently).
- Lauren, 2026-11-29: summarize calls 2 to 4 stay as built (profile covers only tables a built-in summary reads; keep every stage's tables, a disk chunk later; the 78 s NMRC profile is fine).
- [010](chunks/010-summarize-stage.md): the summarize stage. [PR #19](https://github.com/aladyinsane/data-prepper/pull/19) merged 2026-11-28 after two fresh qa-peer rounds. HCRIS FY2023 runs through all five stages from one command: default summary 254,458 groups, both checks pass; about 327 s; `work.db` 7.4 GiB.
- [009](chunks/009-merge-stage.md): the merge stage. [PR #18](https://github.com/aladyinsane/data-prepper/pull/18) merged 2026-11-28 after a fresh qa-peer pass. HCRIS FY2023: `merged_nmrc` 19,574,053 rows, match rate 1.0, 0 unmatched; join 20.5 s.
- [008](chunks/008-model-stage.md): the model stage. [PR #17](https://github.com/aladyinsane/data-prepper/pull/17) merged 2026-11-25. Both HCRIS checks pass with 0 failing rows.
- [007](chunks/007-clean-stage.md): the clean stage. [PR #16](https://github.com/aladyinsane/data-prepper/pull/16) merged 2026-11-22.
- [006](chunks/006-skeleton-and-load.md): package skeleton and load stage. PR #10 merged 2026-11-20 after four qa-peer checks.
- [005](chunks/005-adr-package-design.md): ADR-0001 accepted and merged.
- Chunk files 006 to 012 written and merged.
- Provider identifier work (old chunks 001 to 003) moved to `C:\dev\provider-changes`.
