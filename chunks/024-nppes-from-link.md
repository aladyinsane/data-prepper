# 024: NPPES end to end from its link

- **Status:** Done (PR open). Lauren OK'd the download on 2026-12-07.
- **Who:** agent, with Lauren's OK for the download
- **Goal:** NPPES runs from its CMS link with one command, and the numbers go in the Handoff. Piece 4 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md), and the first Done when box in `PROBLEM.md`.
- **Inputs:** chunks [021](021-download-step.md) to [023](023-nppes-zip-patterns.md) merged. The link, which Lauren gives (finding it is out of scope). [Chunk 011](011-nppes-by-config.md) numbers: about 35 min from an unzipped file, `work.db` 1.6x the 11.8 GB source.
- **Output:** this chunk's Handoff with the numbers. No code changes expected.

## Before the download

Ask Lauren in chat, and wait for a yes: the file name, the link, and the size from a HEAD request (the November zip was 1,130,479,129 bytes). Also say the disk needed: the zip in `C:\data\nppes\<yyyy-mm>\`, plus about 19 GB of `work.db` under `--runs`.

## Question for Lauren (default in brackets)

- The brief expects the same rows as 011. That holds only if CMS still serves the November file. [If the link is November's: same rows as 011, and its SHA-256 must equal the November zip already in `C:\data\nppes\2026-11`, a free second check. If it is December's: rows equal a line count of each member made a different way, minus the header.] `C:\data\nppes\2026-11` holds the November zip with no `download.json`, so a run into that folder stops by design and nothing there changes.

- **Done when:**
  - [x] `python -m data_prepper run datasets/nppes --url <link> --runs <temp>` exits 0 with five reports.
  - [x] Rows per the question above, for `npidata` and `othername`.
  - [x] `download.json` bytes equal the server's `Content-Length`, and `Get-FileHash -Algorithm SHA256` on the zip gives the same SHA-256.
  - [x] The same command again downloads nothing (no new bytes, same SHA-256 in both load reports).
  - [x] Handoff has: zip size, download seconds, seconds per stage, whole run time next to 011's 35 min and 014's run, `work.db` size, and free disk at the lowest point.
  - [x] Nothing in `C:\data` existed before and was changed (file list and sizes before and after).
  - [x] `git diff --stat main -- data_prepper/` shows nothing.
- **Out of scope:** code changes (stop and say if one is needed). HCRIS (025). The remote desktop.

## Handoff

No code or config changes. Before the download a HEAD request showed CMS still serves the November file (2026-12-07), so the question's November case applies: rows equal 011's, and the SHA-256 equals the zip in `C:\data\nppes\2026-11`.

Command, run twice from the worktree on `main` at `c06901a`, through a small timer script that prints seconds since start and samples free disk on C: every 5 s:
`python -m data_prepper run datasets/nppes --url https://download.cms.gov/nppes/NPPES_Data_Dissemination_November_2026_V2.zip --runs %LOCALAPPDATA%\Temp\data-prepper-024\runs`. `--month` was left out, so the file went to `C:\data\nppes\2026-12\` (this month on the local clock), a new folder.

**Evidence, one per box**

1. First run: exit 0, five reports (`20261207T152633Z`). Second run: exit 0, five reports (`20261207T154632Z`).
2. Both runs load 9,891,116 (`npidata`) and 866,962 (`othername`), as in 011, 014, 015 and 023. Each table lists the downloaded zip and its own member (`npidata_pfile_20050523-20261102.csv`, `othername_pfile_20050523-20261102.csv`).
3. HEAD `Content-Length` 1,130,479,129; `download.json` bytes 1,130,479,129; file size on disk the same. SHA-256 `c5a34fba...0c18713` in `download.json`, from `Get-FileHash -Algorithm SHA256` on the download, and from `Get-FileHash` on the hand-placed zip in `C:\data\nppes\2026-11`: all three equal.
4. Second run printed `already there, reused` after 1.1 s. The zip's and `download.json`'s modified times did not change. Both load reports give the same SHA-256 for both tables.
5. Numbers:
   - Zip 1,130,479,129 bytes. Download, with Python start-up, the HEAD and the config read: 64.9 s (about 17 MB/s).
   - Seconds per stage, first run, from report start and finish: load 298, clean 694, model 69, merge 28, summarize 102. Second run (no download): load 298, clean 709, model 69, merge 29, summarize 105.
   - Whole run: 1,256 s (about 21 min) with the download, 1,211 s without. 011 took about 35 min from the unzipped file with the full profile; 014 1,975 s; 015 (basic profile, unzipped) 1,167 s; 023 (basic profile, zip) 1,184 s.
   - `work.db` 20,899,926,016 bytes (19.5 GiB), about 1.8x the 11.8 GB source that 011 measured against (011 said 1.6x; later chunks added tables and rules).
   - Free disk on C: at the lowest point during the first run 225,208,639,488 bytes. The second run went down to 201,361,203,200, mostly because the first run's 19.5 GiB stayed in place.
6. A list of every file under `C:\data` with size and modified time, before and after: 11 files before, none changed; 2 new, the zip and `download.json` in `C:\data\nppes\2026-12`.
7. `git diff --stat main -- data_prepper/` is empty. Only this chunk file changed.
