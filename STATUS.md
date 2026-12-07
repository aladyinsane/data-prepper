Tier: Active

# Status

Current state only. Git history records what happened.

## Waiting on Lauren

- Merge PRs [#25](https://github.com/aladyinsane/data-prepper/pull/25), [#27](https://github.com/aladyinsane/data-prepper/pull/27), [#28](https://github.com/aladyinsane/data-prepper/pull/28), [#29](https://github.com/aladyinsane/data-prepper/pull/29), [#30](https://github.com/aladyinsane/data-prepper/pull/30) (steps 1 to 5), in that order. All passed a fresh qa-peer; a trial merge of all five had no conflicts and every test and selftest passed.
- Clone the repo on the remote desktop (it is public now) and run `python -m data_prepper selftest`, then report the output. This is the first run on Python 3.13 and SQLite 3.45.3.

## In progress

- Lauren, 2026-12-06: do these five in order, one chunk and one PR each, a fresh qa-peer before each merge.
- Step 1 of 5, [016](chunks/016-quote-names.md): `q()` escapes `"` in every stage. [PR #25](https://github.com/aladyinsane/data-prepper/pull/25) open; a fresh qa-peer passed it, ready for Lauren to merge. Check: a model-rule column named `it"s` runs through summarize with exit 0.
- Step 2 of 5, [017](chunks/017-summarize-sum-overflow.md): summarize sums cannot overflow partway (integer totals too). [PR #27](https://github.com/aladyinsane/data-prepper/pull/27) open; five qa-peer rounds, last one passed. Ready for Lauren to merge.
- Step 3 of 5, [018](chunks/018-load-header-tests.md): tests for the header refusal. [PR #28](https://github.com/aladyinsane/data-prepper/pull/28) open; qa-peer passed after one fix (a subtest), recheck passed. Ready for Lauren to merge.
- Step 4 of 5, [019](chunks/019-model-stage-gaps.md): report on exit 2, rule 020 empty dates, rule paths inside the folder. [PR #29](https://github.com/aladyinsane/data-prepper/pull/29) open; qa-peer passed with one README fix, done. Ready for Lauren to merge.
- Step 5 of 5, [020](chunks/020-merge-nits.md): merge nits. [PR #30](https://github.com/aladyinsane/data-prepper/pull/30) open; qa-peer blocker fixed, recheck passed. Ready for Lauren to merge.

## Ready

- Load: in the `"header": "skip"` check, `reader.line_num > 1` may never change the result (the `any(...)` part catches every case the 018 qa-peer tried, with `,` and default quoting). Remove it or find a case for a test. No chunk file yet.
- Brief (Opus), being written in another session (2026-12-06): a source link in, a prepared dataset out. Lauren, 2026-11-29: "I want to be able to provide a source link and data prepper does the rest." Adds a download step that saves to `C:\data\<dataset>\<yyyy-mm>\` before load. This changes `PROBLEM.md`, so the brief needs her OK before anything is built. 011 can go first; its numbers feed the brief.
- [012](chunks/012-remote-desktop-trial.md): trial on the remote desktop. Lauren's. The remote desktop has 203 GB free (Lauren, 2026-11-20); HCRIS FY2023 through all five stages makes a 7.4 GiB `work.db`. The repo is public, so it can be cloned there.
- Load gaps left from 006 (a later chunk; no chunk file yet). Lauren said on 2026-11-20 these can wait: a stray quote on the last line of a file with no final line break still passes; the parse-error line can be far below the quote that caused it; an exit 2 after the run folder is made leaves a `work.db` with no report; "at byte N" in the bad-encoding message is not a file offset; an empty file with a header reports "file has None"; `csv.field_size_limit` is set at import for the whole process; a UTF-8 BOM in a file declared as another encoding is stored in the first value. Details in the [006 Handoff](chunks/006-skeleton-and-load.md).

## Done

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
