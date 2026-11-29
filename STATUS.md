# Status

Current state only. Git history records what happened.

## Waiting on Lauren

- Summarize stage, four calls from 010 and its checks (say if any should change):
  1. The sums check's 1e-9 tolerance is relative to the larger total, so a column whose total nets to about zero (offsetting amounts) can fail on rounding although the data is right (194 of 200 made-up sets failed). HCRIS is not affected. Default: measure it against the sum of absolute values instead (a small fix chunk).
  2. The column profile covers only tables a built-in summary reads, so HCRIS RPT is not profiled. Default: keep as built.
  3. `work.db` is 9.6 times the source text, against the ADR's 3 to 4 times; `_file` on every row of every copy is about 42% of it. Default: keep every stage's tables for now; a disk chunk later.
  4. The NMRC profile takes about 78 s of the 97 s summarize stage. Default: fine.
- Clone the repo on the remote desktop (it is public now) and run `python -m data_prepper selftest`, then report the output. This is the first run on Python 3.13 and SQLite 3.45.3.

- Merge stage, four definition calls built as defaults in 009 (from its check; say if any should change):
  1. `one_to_one`: several left rows may have a NULL key; they go unmatched. Default: yes, as built.
  2. An empty left table passes `min_match_rate` (rate shown as null). Default: yes, as built.
  3. v1 merge can't join on or bring over a column a model transform adds. Default: yes; a new chunk if a real dataset needs it.
  4. Merge leaves NULL keys out of its duplicate count, while clean counts them. Default: leave both as they are.

## In progress

(none)

## Ready

- Merge stage nits from the 009 check (no chunk file yet): a `note` key inside an `on` object is read as a column name (exit 2; chunk 006 says `note` is ignored anywhere); selftest's merge part skips the type check and multi-column keys, which matter for SQLite 3.45 on the remote desktop; chunk 009 says a type mismatch gives zero matches, but SQLite quietly coerces text `'01'` to integer `1` and matches (check 3 still stops it).
- Summarize nits from the 010 checks (no chunk file yet): when only summarize fails, selftest also prints a false "FAIL merge" (`check_merge` compares the whole run's exit code); chunk 010's Handoff says 30 tests in `test_summarize.py`, now 32; selftest covers only the integer sum path.
- Model stage: write a partial `03-model.json` before exiting 2 when a SQL error stops a rule (from 008; Lauren said defaults are fine, 2026-11-22). Same kind of gap as the 006 "`work.db` with no report" item below, so do them together. No chunk file yet. Details in the [008 Handoff](chunks/008-model-stage.md).
- Model stage: rule 020 (`020_fy_dates_in_order.sql`) also flags an empty begin or end date (from 008). No chunk file yet.
- Model stage: refuse rule files outside the dataset folder, meaning absolute paths and `..` (from 008). No chunk file yet.
- [011](chunks/011-nppes-by-config.md): NPPES by config only. Needs Lauren to download the public NPPES file first.
- [012](chunks/012-remote-desktop-trial.md): trial on the remote desktop. Lauren's. The remote desktop has 203 GB free (Lauren, 2026-11-20); HCRIS FY2023 through all five stages makes a 7.4 GiB `work.db`. The repo is public, so it can be cloned there.
- Load gaps left from 006 (a later chunk; no chunk file yet). Lauren said on 2026-11-20 these can wait: a stray quote on the last line of a file with no final line break still passes; the parse-error line can be far below the quote that caused it; an exit 2 after the run folder is made leaves a `work.db` with no report; "at byte N" in the bad-encoding message is not a file offset; an empty file with a header reports "file has None"; `csv.field_size_limit` is set at import for the whole process; a UTF-8 BOM in a file declared as another encoding is stored in the first value. Details in the [006 Handoff](chunks/006-skeleton-and-load.md).

## Done

- [010](chunks/010-summarize-stage.md): the summarize stage. [PR #19](https://github.com/aladyinsane/data-prepper/pull/19) merged 2026-11-28 after two fresh qa-peer rounds. HCRIS FY2023 runs through all five stages from one command: default summary 254,458 groups, both checks pass; about 327 s; `work.db` 7.4 GiB.
- [009](chunks/009-merge-stage.md): the merge stage. [PR #18](https://github.com/aladyinsane/data-prepper/pull/18) merged 2026-11-28 after a fresh qa-peer pass. HCRIS FY2023: `merged_nmrc` 19,574,053 rows, match rate 1.0, 0 unmatched; join 20.5 s.
- [008](chunks/008-model-stage.md): the model stage. [PR #17](https://github.com/aladyinsane/data-prepper/pull/17) merged 2026-11-25. Both HCRIS checks pass with 0 failing rows.
- [007](chunks/007-clean-stage.md): the clean stage. [PR #16](https://github.com/aladyinsane/data-prepper/pull/16) merged 2026-11-22.
- [006](chunks/006-skeleton-and-load.md): package skeleton and load stage. PR #10 merged 2026-11-20 after four qa-peer checks.
- [005](chunks/005-adr-package-design.md): ADR-0001 accepted and merged.
- Chunk files 006 to 012 written and merged.
- Provider identifier work (old chunks 001 to 003) moved to `C:\dev\provider-changes`.
