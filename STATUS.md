Tier: Parked

# Status

Current state only. Git history records what happened.

## Waiting on Lauren

(none)

## In progress

(none)

## Ready

- Start here: pick one real question to answer on Harold, and fix only what gets in the way.
- Record the source's release month in `download.json`, which the download step writes. Lauren decided on 2027-01-01 that `C:\data` folders use the download month and the release month goes in that file; today it only has the server's `Last-Modified`. First settle where the release month comes from.
- At work: Run the trial on the remote desktop, only if you need this at work ([012](chunks/012-remote-desktop-trial.md)). The remote desktop has 203 GB free (Lauren, 2026-11-20); HCRIS FY2023 through all five stages makes a 7.4 GiB `work.db`. The repo is public, so it can be cloned there.

## Done

- Line endings: 26 CRLF files stored as LF plus `.gitattributes` ([PR #41](https://github.com/aladyinsane/data-prepper/pull/41), merged 2026-12-11 after a fresh qa-peer pass).
- Remote-desktop selftest: all PASS on Python 3.13.2 and SQLite 3.45.3 (Lauren, 2026-12-09).
- [027](chunks/027-load-gaps.md): the six load gaps left from 006 closed ([PR #40](https://github.com/aladyinsane/data-prepper/pull/40), merged 2026-12-08 after two fresh qa-peer checks, one fix round): stray quote on a last line with no line break fails the lines check; parse errors name the line the record starts on; bad bytes get line and file offset; empty file with a header says so; csv field limit set only while loading; a UTF-8 BOM under another encoding stops with exit 2. HCRIS load unchanged (same rows, 34 s).
- [026](chunks/026-ready-cleanups.md): four small Ready items ([PR #39](https://github.com/aladyinsane/data-prepper/pull/39), merged 2026-12-08 after two fresh qa-peer checks): HCRIS `alpha.RPT_REC_NUM` integer (same rows as 025, 0 rejects); NPPES note on one monthly zip per folder; dataset and summary names that Windows reserves refused; `line_num > 1` dropped from the header-skip check.
- Lauren deleted the 024 and 025 run folders (62 GB) on 2026-12-08.
- PROBLEM.md's first Done when box (NPPES from its link) ticked with Lauren's OK, merged 2026-12-08 after a fresh qa-peer check ([PR #38](https://github.com/aladyinsane/data-prepper/pull/38)).
- Source link ([brief](docs/briefs/2026-12-06-source-link.md)), 021 to 025 merged 2026-12-07 after fresh qa-peer checks: [021](chunks/021-download-step.md) download step ([PR #33](https://github.com/aladyinsane/data-prepper/pull/33)); [022](chunks/022-run-url-flag.md) `run --url [--month] [--data-home]` ([PR #34](https://github.com/aladyinsane/data-prepper/pull/34), four fix rounds); [023](chunks/023-nppes-zip-patterns.md) NPPES reads the monthly zip by patterns ([PR #35](https://github.com/aladyinsane/data-prepper/pull/35), merged by Claude with Lauren's overnight OK); [024](chunks/024-nppes-from-link.md) NPPES from its link: 65 s download, 1,256 s in all, rows and SHA-256 equal the hand-placed November zip ([PR #36](https://github.com/aladyinsane/data-prepper/pull/36)); [025](chunks/025-hcris-from-link.md) HCRIS FY2023 from its link: 344 s; CMS replaced 963 reports on 5 Oct 2026, so nmrc +14,654 and alpha +7,581 rows against daita's copy ([PR #37](https://github.com/aladyinsane/data-prepper/pull/37)).
- 016 to 020, merged 2026-12-06 after fresh qa-peer checks: [016](chunks/016-quote-names.md) `q()` escapes `"` ([PR #25](https://github.com/aladyinsane/data-prepper/pull/25)); [017](chunks/017-summarize-sum-overflow.md) summary sums cannot overflow partway, integer totals too ([PR #27](https://github.com/aladyinsane/data-prepper/pull/27), five rounds); [018](chunks/018-load-header-tests.md) header refusal tests ([PR #28](https://github.com/aladyinsane/data-prepper/pull/28)); [019](chunks/019-model-stage-gaps.md) report on exit 2, rule 020 empty dates, rule paths inside the folder ([PR #29](https://github.com/aladyinsane/data-prepper/pull/29)); [020](chunks/020-merge-nits.md) merge nits ([PR #30](https://github.com/aladyinsane/data-prepper/pull/30)).
- [015](chunks/015-summarize-profile.md): a `"profile"` setting, `"full"` (default), `"basic"` (no distinct) or `"off"`. [PR #24](https://github.com/aladyinsane/data-prepper/pull/24) merged 2026-12-06 after a fresh qa-peer pass. NPPES uses `"basic"`: summarize 905 s to 100 s, whole run 1,975 s to 1,167 s, every check passes.
- [014](chunks/014-load-header-skip.md): `"header": "skip"` passes over line 1 without matching names; a header past line 1 is refused (exit 2). [PR #23](https://github.com/aladyinsane/data-prepper/pull/23) merged 2026-12-06 after two fresh qa-peer checks (one fix round). NPPES: load 9,891,116 and 866,962 rows, equal to the line count minus the header; 0 clean rejects.
- [005](chunks/005-adr-package-design.md): ADR-0001 accepted and merged.
- Chunk files 006 to 012 written and merged.
- Provider identifier work (old chunks 001 to 003) moved to `C:\dev\provider-changes`.
