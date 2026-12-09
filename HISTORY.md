# History

What was cut from `STATUS.md` Done lists. Nobody reads this by default.

## Cut 2026-12-09

- [011](chunks/011-nppes-by-config.md): NPPES by config only, [PR #21](https://github.com/aladyinsane/data-prepper/pull/21) merged 2026-11-29. All five stages with no package change: 11.8 GB source, 9,891,116 rows, 330 columns, about 35 min, `work.db` 18.8 GB (1.6x source). Summary keeps the 360,013 deactivated NPIs (Lauren, 2026-11-29).
- [013](chunks/013-summarize-fixes.md): summarize sums check against the sum of absolute values, selftest labels each part by stage, float path in selftest. [PR #20](https://github.com/aladyinsane/data-prepper/pull/20) merged 2026-11-29 after four fresh qa-peer rounds.
- Lauren, 2026-11-29: the four merge-stage calls from 009 stay as built (blank keys under `one_to_one` go unmatched; an empty left table passes `min_match_rate`; no join on model-stage columns until a dataset needs it; merge and clean count NULL-key duplicates differently).
- Lauren, 2026-11-29: summarize calls 2 to 4 stay as built (profile covers only tables a built-in summary reads; keep every stage's tables, a disk chunk later; the 78 s NMRC profile is fine).
- [010](chunks/010-summarize-stage.md): the summarize stage. [PR #19](https://github.com/aladyinsane/data-prepper/pull/19) merged 2026-11-28 after two fresh qa-peer rounds. HCRIS FY2023 runs through all five stages from one command: default summary 254,458 groups, both checks pass; about 327 s; `work.db` 7.4 GiB.
- [009](chunks/009-merge-stage.md): the merge stage. [PR #18](https://github.com/aladyinsane/data-prepper/pull/18) merged 2026-11-28 after a fresh qa-peer pass. HCRIS FY2023: `merged_nmrc` 19,574,053 rows, match rate 1.0, 0 unmatched; join 20.5 s.
- [008](chunks/008-model-stage.md): the model stage. [PR #17](https://github.com/aladyinsane/data-prepper/pull/17) merged 2026-11-25. Both HCRIS checks pass with 0 failing rows.
- [007](chunks/007-clean-stage.md): the clean stage. [PR #16](https://github.com/aladyinsane/data-prepper/pull/16) merged 2026-11-22.
- [006](chunks/006-skeleton-and-load.md): package skeleton and load stage. PR #10 merged 2026-11-20 after four qa-peer checks.
