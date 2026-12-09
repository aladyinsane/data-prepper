Tier: Active

# Status

Current state only. Git history records what happened.

## Waiting on Lauren

- Clone the repo on the remote desktop (it is public now) and run `python -m data_prepper selftest`, then report the output. This is the first run on Python 3.13 and SQLite 3.45.3.

## In progress

Lauren, 2026-12-08: do every Ready item Claude can; Claude may review and merge PRs.

1. [026](chunks/026-ready-cleanups.md): four small Ready items in one PR (HCRIS alpha `RPT_REC_NUM` integer, NPPES config note, Windows reserved names refused, header check simplified). Check: tests pass; an HCRIS run shows `alpha` `RPT_REC_NUM` as INTEGER with the same row counts as 025.
2. [027](chunks/027-load-gaps.md): the six load gaps left from 006, one PR. Check: a test for each gap.

## Ready

- HCRIS: `clean_alpha` and `model_alpha` store `RPT_REC_NUM` as REAL, while `nmrc` and `rpt` store it as INTEGER (025 qa-peer). Check the alpha column types in `datasets/hcris/dataset.json`. No chunk file yet.
- NPPES config: two monthly zips in one `--data-root` folder both load and double every row, and weekly zips stay out only because CMS names them MMDDYY. Say both in the config note (023 qa-peer nits). `--url` runs are safe: one download per folder.
- Config: a `dataset` name that Windows reserves (`CON`, `NUL`, `COM1`) is accepted and makes folders with that name. Refuse it in `config.py` (found by the 022 qa-peer; predates 022). No chunk file yet.
- Load: in the `"header": "skip"` check, `reader.line_num > 1` may never change the result (the `any(...)` part catches every case the 018 qa-peer tried, with `,` and default quoting). Remove it or find a case for a test. No chunk file yet.
- [012](chunks/012-remote-desktop-trial.md): trial on the remote desktop. Lauren's. The remote desktop has 203 GB free (Lauren, 2026-11-20); HCRIS FY2023 through all five stages makes a 7.4 GiB `work.db`. The repo is public, so it can be cloned there.
- Load gaps left from 006 (a later chunk; no chunk file yet). Lauren said on 2026-11-20 these can wait: a stray quote on the last line of a file with no final line break still passes; the parse-error line can be far below the quote that caused it; "at byte N" in the bad-encoding message is not a file offset; an empty file with a header reports "file has None"; `csv.field_size_limit` is set at import for the whole process; a UTF-8 BOM in a file declared as another encoding is stored in the first value. Details in the [006 Handoff](chunks/006-skeleton-and-load.md).

## Done

- Lauren deleted the 024 and 025 run folders (62 GB) on 2026-12-08.
- PROBLEM.md's first Done when box (NPPES from its link) ticked with Lauren's OK, merged 2026-12-08 after a fresh qa-peer check ([PR #38](https://github.com/aladyinsane/data-prepper/pull/38)).
- Source link ([brief](docs/briefs/2026-12-06-source-link.md)), 021 to 025 merged 2026-12-07 after fresh qa-peer checks: [021](chunks/021-download-step.md) download step ([PR #33](https://github.com/aladyinsane/data-prepper/pull/33)); [022](chunks/022-run-url-flag.md) `run --url [--month] [--data-home]` ([PR #34](https://github.com/aladyinsane/data-prepper/pull/34), four fix rounds); [023](chunks/023-nppes-zip-patterns.md) NPPES reads the monthly zip by patterns ([PR #35](https://github.com/aladyinsane/data-prepper/pull/35), merged by Claude with Lauren's overnight OK); [024](chunks/024-nppes-from-link.md) NPPES from its link: 65 s download, 1,256 s in all, rows and SHA-256 equal the hand-placed November zip ([PR #36](https://github.com/aladyinsane/data-prepper/pull/36)); [025](chunks/025-hcris-from-link.md) HCRIS FY2023 from its link: 344 s; CMS replaced 963 reports on 5 Oct 2026, so nmrc +14,654 and alpha +7,581 rows against daita's copy ([PR #37](https://github.com/aladyinsane/data-prepper/pull/37)).
- 016 to 020, merged 2026-12-06 after fresh qa-peer checks: [016](chunks/016-quote-names.md) `q()` escapes `"` ([PR #25](https://github.com/aladyinsane/data-prepper/pull/25)); [017](chunks/017-summarize-sum-overflow.md) summary sums cannot overflow partway, integer totals too ([PR #27](https://github.com/aladyinsane/data-prepper/pull/27), five rounds); [018](chunks/018-load-header-tests.md) header refusal tests ([PR #28](https://github.com/aladyinsane/data-prepper/pull/28)); [019](chunks/019-model-stage-gaps.md) report on exit 2, rule 020 empty dates, rule paths inside the folder ([PR #29](https://github.com/aladyinsane/data-prepper/pull/29)); [020](chunks/020-merge-nits.md) merge nits ([PR #30](https://github.com/aladyinsane/data-prepper/pull/30)).
- [015](chunks/015-summarize-profile.md): a `"profile"` setting, `"full"` (default), `"basic"` (no distinct) or `"off"`. [PR #24](https://github.com/aladyinsane/data-prepper/pull/24) merged 2026-12-06 after a fresh qa-peer pass. NPPES uses `"basic"`: summarize 905 s to 100 s, whole run 1,975 s to 1,167 s, every check passes.
- [014](chunks/014-load-header-skip.md): `"header": "skip"` passes over line 1 without matching names; a header past line 1 is refused (exit 2). [PR #23](https://github.com/aladyinsane/data-prepper/pull/23) merged 2026-12-06 after two fresh qa-peer checks (one fix round). NPPES: load 9,891,116 and 866,962 rows, equal to the line count minus the header; 0 clean rejects.
- [011](chunks/011-nppes-by-config.md): NPPES by config only, [PR #21](https://github.com/aladyinsane/data-prepper/pull/21) merged 2026-11-29. All five stages with no package change: 11.8 GB source, 9,891,116 rows, 330 columns, about 35 min, `work.db` 18.8 GB (1.6x source). Summary keeps the 360,013 deactivated NPIs (Lauren, 2026-11-29).
- [013](chunks/013-summarize-fixes.md): summarize sums check against the sum of absolute values, selftest labels each part by stage, float path in selftest. [PR #20](https://github.com/aladyinsane/data-prepper/pull/20) merged 2026-11-29 after four fresh qa-peer rounds.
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
