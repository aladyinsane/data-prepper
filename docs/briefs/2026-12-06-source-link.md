# Brief: a source link in, a prepared dataset out (2026-12-06)
**Goal:** Lauren, 2026-11-29: "I want to be able to provide a source link and data prepper does the rest." `run <dataset folder> --url <link>` downloads one public file to `C:\data\<dataset>\<yyyy-mm>\`, then runs load to summarize from there. The dataset folder (config and rules) must already exist: the link replaces the hand download, not the config.
## Done when
- [ ] NPPES runs from its CMS link with one command: exit 0, five reports, the same rows as 011 (9,891,116 and 866,962). 011 took about 35 min from an unzipped file; the handoff gives the new time with the download.
- [ ] `download.json` next to the file has URL, time, bytes and SHA-256. Bytes equal the server's Content-Length, and `Get-FileHash` gives the same SHA-256.
- [ ] A second run with the same link and month downloads nothing and reads the same file. A different file with the same name stops with exit 2, and nothing is overwritten.
- [ ] A failed or cut-off download leaves only a `*.part` file that load never reads; exit 2 with one line.
- [ ] Unit tests and selftest cover the step with a local test server and no internet. `git diff --stat main -- data_prepper/` shows only a new `download.py`, `cli.py` and `run.py`.
## Pieces
(1) Download step: standard library `urllib`, write `*.part` then rename, refuse to start if free disk is under the file size, write `download.json`. (2) `run --url <link> [--month yyyy-mm]` sets the data root to the month folder; `--data-root` works as today without them. (3) NPPES config reads the zip by patterns that survive next month's names (today it names the `20261102` csv). (4) NPPES end to end from its link, numbers in the handoff (work.db was 1.6x the 11.8 GB source, so about 19 GB under `--runs`). (5) HCRIS FY2023 from its link.
## PROBLEM.md, proposed wording (not edited; needs Lauren's OK)
> - **Problem**, new item before Loading: "**Downloading** a public file from a link to `C:\data\<dataset>\<yyyy-mm>\`, kept unchanged, then read from there."
> - **What's shared**, new first row: "| Download | Fetches the link with the standard library, saves it unchanged, records URL, size and SHA-256 | The link |"
> - **Done when**, new first box: "Given the link to the NPPES file, one command downloads it and runs it through all five stages."
> - **Out of scope**, new line: "Finding the link, sources behind a login, and writing a dataset's config from a link. A dataset's config and rules come first."
## Lauren's calls (default in brackets)
- Sources first, and where: [NPPES, then HCRIS FY2023; both have configs. Laptop only; the remote desktop keeps `--data-root` with copied files.]
- `<yyyy-mm>`: [download month, as `C:\data\nppes\2026-11` already is; `--month` overrides; the server's Last-Modified goes in `download.json`.]
- Zip: [keep it as downloaded and read members in place, as HCRIS does; no unzipping. A member load can't read (Deflate64) stops with exit 2.] Checksum: [record our own SHA-256; check a published one only if the config gives it.]
- Folder already exists: [same file name and same SHA-256: reuse it. Anything else: stop, never overwrite or delete.]
