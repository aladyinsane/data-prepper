# 025: HCRIS FY2023 from its link

- **Status:** Ready (the download waits on Lauren's OK)
- **Who:** agent, with Lauren's OK for the download
- **Goal:** HCRIS FY2023 runs from its CMS link with one command, the same as from the daita copy. Piece 5 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md).
- **Inputs:** chunks [021](021-download-step.md) and [022](022-run-url-flag.md) merged. `datasets/hcris/dataset.json` (already reads `HOSP10FY*.ZIP` by pattern). The link daita used: `https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2023.ZIP`, 136,624,353 bytes, SHA-256 `adf2ed82...35b42b`, Last-Modified 14 Jul 2026 (from daita's read-only `fetch.json`, 2026-09-28). [Chunk 010](010-summarize-stage.md) numbers: about 327 s, `work.db` 7.4 GiB, 254,458 summary groups.
- **Output:** this chunk's Handoff with the numbers. No code or config changes expected.

## Before the download

Ask Lauren in chat, and wait for a yes: the file name, the link, and the size from a HEAD request. Disk: the zip in `C:\data\hcris\<yyyy-mm>\`, plus about 8 GB of `work.db` under `--runs`.

- **Done when:**
  - [ ] `python -m data_prepper run datasets/hcris --url https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2023.ZIP --runs <temp>` exits 0 with five reports.
  - [ ] `download.json` bytes equal `Content-Length`, and `Get-FileHash` gives the same SHA-256. If CMS has not changed the file since July, it also equals daita's recorded SHA-256; if it has, the Handoff says so.
  - [ ] Row counts in every stage report equal a run from the daita copy (`--data-root` on daita's folder), table by table, if the SHA-256 matches. If it does not, say what changed instead.
  - [ ] The same command again downloads nothing.
  - [ ] Handoff has: zip size, download seconds, seconds per stage, `work.db` size.
  - [ ] Nothing in `C:\data` or `C:\dev\daita` existed before and was changed.
- **Out of scope:** other fiscal years. Code or config changes (stop and say if one is needed).

## Handoff

(none yet)
