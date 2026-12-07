# 024: NPPES end to end from its link

- **Status:** Ready (the download waits on Lauren's OK)
- **Who:** agent, with Lauren's OK for the download
- **Goal:** NPPES runs from its CMS link with one command, and the numbers go in the Handoff. Piece 4 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md), and the first Done when box in `PROBLEM.md`.
- **Inputs:** chunks [021](021-download-step.md) to [023](023-nppes-zip-patterns.md) merged. The link, which Lauren gives (finding it is out of scope). [Chunk 011](011-nppes-by-config.md) numbers: about 35 min from an unzipped file, `work.db` 1.6x the 11.8 GB source.
- **Output:** this chunk's Handoff with the numbers. No code changes expected.

## Before the download

Ask Lauren in chat, and wait for a yes: the file name, the link, and the size from a HEAD request (the November zip was 1,130,479,129 bytes). Also say the disk needed: the zip in `C:\data\nppes\<yyyy-mm>\`, plus about 19 GB of `work.db` under `--runs`.

## Question for Lauren (default in brackets)

- The brief expects the same rows as 011. That holds only if CMS still serves the November file. [If the link is November's: same rows as 011, and its SHA-256 must equal the November zip already in `C:\data\nppes\2026-11`, a free second check. If it is December's: rows equal a line count of each member made a different way, minus the header.] `C:\data\nppes\2026-11` holds the November zip with no `download.json`, so a run into that folder stops by design and nothing there changes.

- **Done when:**
  - [ ] `python -m data_prepper run datasets/nppes --url <link> --runs <temp>` exits 0 with five reports.
  - [ ] Rows per the question above, for `npidata` and `othername`.
  - [ ] `download.json` bytes equal the server's `Content-Length`, and `Get-FileHash -Algorithm SHA256` on the zip gives the same SHA-256.
  - [ ] The same command again downloads nothing (no new bytes, same SHA-256 in both load reports).
  - [ ] Handoff has: zip size, download seconds, seconds per stage, whole run time next to 011's 35 min and 014's run, `work.db` size, and free disk at the lowest point.
  - [ ] Nothing in `C:\data` existed before and was changed (file list and sizes before and after).
  - [ ] `git diff --stat main -- data_prepper/` shows nothing.
- **Out of scope:** code changes (stop and say if one is needed). HCRIS (025). The remote desktop.

## Handoff

(none yet)
