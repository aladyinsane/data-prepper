# 021: Download step

- **Status:** In progress (PR open, waiting on qa-peer and the merge)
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
  - [x] A test against a local test server (`http.server` on 127.0.0.1, in a thread) downloads a made-up file: the saved bytes equal the served bytes, and `download.json` has URL, final URL, time, bytes, SHA-256 and Last-Modified.
  - [x] Bytes in `download.json` equal the server's `Content-Length`, and SHA-256 equals `hashlib.sha256` of the saved file computed a second way in the test.
  - [x] Same link again: the test server sees no GET, and the file and `download.json` are unchanged (same bytes, same modified time).
  - [x] A different file under the same name (server serves new bytes, or a new Last-Modified): exit-2 error, one line, and the old file and `download.json` are byte-identical to before.
  - [x] `<name>` present with no `download.json`: exit-2 error, file untouched.
  - [x] A cut-off download (server closes early) and a server error (404, 500): only `<name>.part` or nothing is left, no `<name>`, exit-2 error with one line.
  - [x] No `Content-Length`, a `file:` or `ftp:` link, and free disk under the size (disk check patched in the test): each stops with one line before any file is written.
  - [x] A redirect is followed and the final URL is recorded.
  - [x] `download.py` imports only standard library modules.
  - [x] No test touches the internet or `C:\data`. Every test uses a temp folder.
  - [x] `python -m unittest discover tests` and `python -m data_prepper selftest` pass. `git diff --stat main -- data_prepper/` shows only the new `download.py`.
  - [x] README has a short Download section: what it does, `download.json`, reuse, and when it stops.
- **Out of scope:** the `--url` flag and the month folder (022). Dataset configs. Any real download. Checking a published checksum (only if a config gives one, later).

## Handoff

Built on branch `feat/download-step`, code on `180dbae`. 12 of 12 boxes met. Run on Python 3.14.6 and 3.12.15 (Windows 11, laptop). Not run on 3.13.

**Fix round 1 (after the first qa-peer check: no blockers, three should-fix).** (1) `download.json` is now written to `download.json.part` before the data file is renamed, and if the record's rename fails the file goes back to `<name>.part`, so a failure while finishing leaves only `.part` files and the next run starts over; errors there are `DownloadError`. (2) `Content-Length` must be ASCII digits (`²` passed `isdigit()` and then crashed `int()` with a traceback on the GET). (3) Windows device names (`CON`, `nul.zip`, `COM1.txt`, ...) are refused. Also from the nits: a GET that is not 200 stops; a folder that is a file stops with a `download:` line; the README says a query string is not used for the name. 7 new tests; 6 fail on `180dbae` and pass now (the seventh, HEAD and GET sizes differ, already passed). One gap is left: if the process is killed between the two renames, or both the record's rename and the roll-back fail, `<name>` and `download.json.part` are left; the next run stops with one line that names `download.json.part`, and they are deleted by hand (qa-peer re-check; test `test_file_with_only_a_record_part_names_it`). 282 tests and selftest pass on 3.14.6; all tests pass on 3.12.15 (`py -V:Astral/CPython3.12.15`).

**Evidence, one per box** (all in `tests/test_download.py`, a `ThreadingHTTPServer` on 127.0.0.1 port 0, opener with no proxy)
1. `test_downloads_the_file_unchanged_with_a_record`: saved bytes equal served bytes; `download.json` has exactly `url`, `final_url`, `downloaded`, `file`, `bytes`, `sha256`, `last_modified`; no `.part` left.
2. `test_bytes_equal_content_length_and_sha256_checked_a_second_way`: a separate HEAD gives the same `Content-Length`; `hashlib.sha256` of the saved file equals the record.
3. `test_same_link_again_downloads_nothing`: no GET, same bytes, same `st_mtime_ns` for both files.
4. `test_new_bytes_under_the_same_name_stop`, `test_new_last_modified_under_the_same_name_stops`: one line, no GET, both files byte-identical. Also `test_local_file_changed_since_its_record_stops` and `test_another_link_to_the_same_name_stops`.
5. `test_file_there_with_no_record_stops`: one line naming `download.json`, file untouched, no GET.
6. `test_cut_off_download_leaves_only_a_part_file` (only `data.zip.part` left), `test_server_errors_stop_and_leave_nothing` (404, 500), `test_unknown_path_is_404`, `test_server_that_is_not_there_stops`.
7. `test_no_content_length_stops_before_writing` (folder not even made, no GET), `test_only_http_and_https` (`file:`, `ftp:`, a Windows path, a bare name; the server sees nothing), `test_too_little_free_disk_stops_before_writing` (`_free_bytes` patched to size minus 1; exactly the size is enough).
8. `test_redirect_is_followed_and_the_final_url_recorded`: a 302 to `/real/HOSP10FY2023.ZIP`; the name comes from the final URL.
9. `test_imports_only_the_standard_library`: every top-level import of `download.py` is in `sys.stdlib_module_names`.
10. Every test uses a `TemporaryDirectory` and 127.0.0.1. Nothing names `C:\data` except one refused-link test, which never touches it.
11. `python -m unittest discover tests`: 274 tests OK at `180dbae` (251 before), 282 after fix round 1. Selftest: PASS for all five parts. `git diff --stat origin/main...HEAD -- data_prepper/` shows only `download.py`.
12. README: a Download section before Merge.

**How a stop becomes exit 2:** `DownloadError` is a subclass of `ConfigError`, which `cli.py` already prints as one line with exit 2. Tests assert the subclass, one line and the `download: ` prefix. The CLI path itself is tested in 022, when `--url` exists.

**Judgment calls beyond the chunk's (change any you disagree with)**
- One download per folder: a `download.json` for another file stops a new download instead of being replaced.
- A server that refuses HEAD stops (one line). Both CMS hosts answered HEAD for daita.
- The GET must reach the same final URL and give the same size as the HEAD, or it stops ("try again").
- A cut-off body is caught by the byte count: Python's `read()` returns a short body without an error when the server closes early, so the stop message is "got N bytes but the server said M".
- File names Windows does not allow, `download.json`, and names ending `.part` are refused.

**Not checked:** a real CMS server (that is 024 and 025). HTTPS against a real certificate (the test server is plain HTTP).

**Where to pick up:** a fresh qa-peer checks this branch, then Lauren merges. Then step 2, chunk 022.
