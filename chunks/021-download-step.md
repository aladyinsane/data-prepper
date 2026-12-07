# 021: Download step

- **Status:** Ready
- **Who:** agent
- **Goal:** a new `data_prepper/download.py` that fetches one public file from a link into a given folder, unchanged, and records what it fetched. Piece 1 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md).
- **Inputs:** the brief and its calls (Lauren accepted the defaults, 2026-12-06). "Rules for all build chunks" in [chunk 006](006-skeleton-and-load.md). `data_prepper/cli.py` for how errors become exit 2 (`ConfigError`, `OSError`). `tests/helpers.py`.
- **Output:** `data_prepper/download.py`, `tests/test_download.py`, a README section, this chunk's Handoff.

## What to build

- `fetch(url, folder)`: standard library `urllib` only. `http` and `https` links only. Follows redirects. The file name is the last part of the final URL's path; an empty name or one with a path separator is refused.
- Before writing: the server must give `Content-Length`. Free disk on the folder's drive (`shutil.disk_usage`) must be at least that many bytes, or it stops.
- Streams to `<name>.part` in blocks, hashing as it goes, then renames to `<name>` only when the bytes equal `Content-Length`.
- Writes `download.json` next to the file: URL asked for, final URL, UTC time, bytes, SHA-256, the server's `Last-Modified` (or null).
- Folder already holds `<name>`: reuse it only if `download.json` names the same URL, the local file's SHA-256 equals the recorded one, and a HEAD request gives the same `Content-Length` and `Last-Modified` as recorded. Then nothing is downloaded. Anything else stops: nothing is overwritten, renamed or deleted. A `<name>` with no `download.json` also stops.
- Every stop is exit 2 with one line on stderr (raise `ConfigError` or an error `cli.py` already turns into exit 2).

## Judgment calls (change any you disagree with)

- No `Content-Length` stops the download. Both CMS sources send it, and the brief's size check needs it.
- Reuse checks the server with a HEAD request, so a changed file under the same name stops before downloading anything.
- A leftover `<name>.part` from an earlier failed run is replaced, never read. It is never the finished file.

- **Done when:**
  - [ ] A test against a local test server (`http.server` on 127.0.0.1, in a thread) downloads a made-up file: the saved bytes equal the served bytes, and `download.json` has URL, final URL, time, bytes, SHA-256 and Last-Modified.
  - [ ] Bytes in `download.json` equal the server's `Content-Length`, and SHA-256 equals `hashlib.sha256` of the saved file computed a second way in the test.
  - [ ] Same link again: the test server sees no GET, and the file and `download.json` are unchanged (same bytes, same modified time).
  - [ ] A different file under the same name (server serves new bytes, or a new Last-Modified): exit-2 error, one line, and the old file and `download.json` are byte-identical to before.
  - [ ] `<name>` present with no `download.json`: exit-2 error, file untouched.
  - [ ] A cut-off download (server closes early) and a server error (404, 500): only `<name>.part` or nothing is left, no `<name>`, exit-2 error with one line.
  - [ ] No `Content-Length`, a `file:` or `ftp:` link, and free disk under the size (disk check patched in the test): each stops with one line before any file is written.
  - [ ] A redirect is followed and the final URL is recorded.
  - [ ] `download.py` imports only standard library modules.
  - [ ] No test touches the internet or `C:\data`. Every test uses a temp folder.
  - [ ] `python -m unittest discover tests` and `python -m data_prepper selftest` pass. `git diff --stat main -- data_prepper/` shows only the new `download.py`.
  - [ ] README has a short Download section: what it does, `download.json`, reuse, and when it stops.
- **Out of scope:** the `--url` flag and the month folder (022). Dataset configs. Any real download. Checking a published checksum (only if a config gives one, later).

## Handoff

(none yet)
