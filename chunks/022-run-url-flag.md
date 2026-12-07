# 022: `run --url` and the month folder

- **Status:** In progress (PR open, waiting on qa-peer and the merge)
- **Who:** agent
- **Goal:** `python -m data_prepper run <dataset folder> --url <link> [--month yyyy-mm]` downloads the file to `<data home>\<dataset>\<yyyy-mm>\` with the 021 step, then runs all five stages with that folder as the data root. Piece 2 of the [source-link brief](../docs/briefs/2026-12-06-source-link.md).
- **Inputs:** [chunk 021](021-download-step.md) merged. `data_prepper/cli.py`, `data_prepper/run.py`, `data_prepper/selftest.py`, `README.md`. The brief's calls (defaults accepted 2026-12-06).
- **Output:** changes to `cli.py`, `run.py`, `selftest.py`, tests, README, this chunk's Handoff.

## What to build

- `--url <link>`: download, then run with `--data-root` set to the month folder.
- `--month yyyy-mm`: the folder name. Default: the current month on the laptop's local clock (the download month). Only valid with `--url`.
- `--data-home <folder>`: where dataset folders live. Default `C:\data`. Tests always pass a temp folder.
- `<dataset>` is the config's `dataset` value. The config is read before anything is downloaded, so a bad config stops first.
- `--data-root` works as today without `--url`. `--url` with `--data-root` is an argument error, exit 2.

## Judgment calls (change any you disagree with)

- `--data-home` is a new flag the brief did not name. Without it, tests could not keep out of `C:\data`.
- The brief's box says only `download.py`, `cli.py` and `run.py` change under `data_prepper/`. Selftest covering the step means `selftest.py` changes too. This chunk allows it.

- **Done when:**
  - [x] A test with a local test server and a made-up dataset: `run --url ... --data-home <temp> --month 2026-01` exits 0, the file and `download.json` are in `<temp>\<dataset>\2026-01\`, and five reports are written.
  - [x] Without `--month` the folder is the current local month (test patches the clock).
  - [x] `--month` without `--url`, `--url` with `--data-root`, and a bad month (`2026-13`, `26-01`, `2026-1`) each exit 2 with one line.
  - [x] A bad config with `--url` exits 2 and the test server sees no request.
  - [x] A failed download exits 2 with one line, no run folder is made, and load never reads a `*.part` file.
  - [x] Running the same command twice: the second run downloads nothing (no GET) and its load report has the same SHA-256 as the first.
  - [x] Selftest covers `--url` against a local test server and prints PASS. It touches no network beyond 127.0.0.1.
  - [x] Every existing test passes unchanged. `git diff --stat main -- data_prepper/` shows only `cli.py`, `run.py`, `selftest.py` (and nothing in `download.py` unless a fix is named in the Handoff).
  - [x] README usage line and a short paragraph on `--url`, `--month` and `--data-home`.
- **Out of scope:** NPPES and HCRIS configs (023 to 025). Any real download.

## Handoff

Built on branch `feat/run-url`, code on `4510cf0`. 9 of 9 boxes met. Run on Python 3.14.6 and 3.12.15 (Windows 11, laptop). Not run on 3.13.

**Fix round 1 (after the first qa-peer check: one blocker, two should-fix).** Blocker: `--url` also loaded files it did not download, if the month folder already held them (a hand-placed `x.csv` with path `*.csv` loaded two files). Now `run.py` checks the month folder before the download (only `download.json`, the file it names, and `.part` files may be there; anything else stops with no request) and after it (only the file and `download.json`; a `.part` from another link stops before the run). Should-fix: the month check uses `fullmatch`, so `2026-01` with a final line break stops; an empty `--data-home` stops, and the folder is made absolute, so the printed path says where a relative one went. README: the `.part` sentence no longer says nothing reads it. 5 new tests, all fail on `4510cf0` and pass now. 297 tests (also with `-W error::ResourceWarning`) and selftest pass on 3.14.6. `C:\data\nppes\2026-11` holds hand-placed files, so `--url --month 2026-11` would stop there by design.

**Fix round 2 (after the second qa-peer check: no blockers, two should-fix, treated as must-fix since they break the same promise).** A `source.path` with `..` or a full path made `--url` read other data and exit 0 without reading the download; a pattern like `*` also read `download.json`. Now `execute_url` runs `load.find_files` for every table after the download and stops (exit 2, no run folder) unless every match is the downloaded file. And `execute` takes `expect=(name, SHA-256)`: after load, every file in the load report must have that name and SHA-256, or the run stops with exit 2 and the load report holds the error. That narrows the gap where a file appears between the checks and load (the test fakes `find_files`); a file swapped between load's own hash and its read is still possible but needs another process writing at that moment. 3 new tests (6 cases), all fail on `8fa6f37`. 300 tests (also with `-W error::ResourceWarning`) and selftest pass on 3.14.6. A stray `t\2026-01` folder in the worktree came from my own run of the new tests on old code (empty `--data-home`); it held only made-up test files and is deleted.

**Fix round 3 (third qa-peer check: no blockers, one should-fix).** The same file named another way in `source.path` (`DATA.CSV`, `data.csv.`, `data.csv `) passed the check before the run and stopped only after load, with a confusing message. Now the check before the run also requires the exact downloaded name, so these stop before the run folder with "would read". 1 new test (3 cases), which fails on `606a95c`; 301 tests and selftest pass on 3.14.6 and 3.12.15. Member patterns still ignore case, as before. My `sed` edit had turned `run.py` from CRLF to LF; the endings are restored, so the diff against `main` is the real 85 lines.

**Evidence, one per box** (`tests/test_run_url.py`, the 021 test server on 127.0.0.1, opener with no proxy, temp folders only)
1. `test_downloads_into_the_month_folder_and_runs_all_stages`: exit 0, `data.csv` and `download.json` in `<temp>\home\t\2026-01`, five reports, 3 rows loaded.
2. `test_default_month_is_this_month_on_the_local_clock` (`run.this_month` patched to `2031-07`) and `test_this_month_is_yyyy_mm`.
3. `test_bad_arguments_stop_with_one_line`: `--month` without `--url`, `--data-home` without `--url`, `--url` with `--data-root`, months `2026-13`, `26-01`, `2026-1`, `2026-00`. Each exit 2, one line; no request, no data home, no runs folder.
4. `test_bad_config_stops_before_any_request`: broken JSON, exit 2, the server sees nothing.
5. `test_failed_download_stops_before_the_run_folder` (cut off, HTTP 500): exit 2, one line starting `error: download: `, no runs folder, no finished file. `test_part_file_is_never_read`: after a cut-off download only `data.csv.part` is in the month folder, and a `--data-root` run on it stops (no `data.csv`).
6. `test_same_command_twice_downloads_once_and_reads_the_same_file`: no GET the second time, "reused" printed, same SHA-256 in both load reports, two run folders. Also `test_changed_file_on_the_server_stops_and_keeps_the_old_one`.
7. Selftest prints `PASS download (run --url)` on 3.14.6 and 3.12.15. It serves a 3-row CSV on 127.0.0.1 with its own server and an opener with no proxy, runs `execute_url` twice, and checks exit 0, five reports, 3 rows, the saved bytes, `download.json`, the same SHA-256 in both load reports, and one GET. With `download.fetch` patched to delete the folder first (so reuse is broken), the part reports "the server saw 2 downloads, expected 1".
8. 292 tests OK at `4510cf0`, 297 after fix round 1, 300 after fix round 2 (282 before; no existing test changed). `git diff --stat main -- data_prepper/`: `cli.py`, `run.py`, `selftest.py`, and 2 lines in `download.py` (below).
9. README: a usage line, a `--url` bullet, the selftest bullet, and the Download section no longer says "not used yet".

**Fix in `download.py`, named as the chunk asks:** an `HTTPError` is also an open response; it is now closed before the stop. Under `unittest` the unclosed one printed a `ResourceWarning` on stderr, so "one line" failed. With `-W error::ResourceWarning` the download and `--url` tests pass.

**Judgment calls (change any you disagree with)**
- `--data-home` without `--url` is an error too, like `--month`, so a flag that would do nothing never passes silently.
- The download line printed before the stages: `download: <path> (<bytes> bytes, downloaded)` or `(..., already there, reused)`.

**Not checked:** a real CMS link (024, 025). Load itself still matches `*.part` if a config's `path` pattern is wide enough; `--url` never runs on a folder holding one (fix round 1), so this only matters for a hand `--data-root` run. A machine proxy setting with no bypass for 127.0.0.1 would send the real command line's requests to 127.0.0.1 through it; tests and selftest use an opener with no proxy. Load is out of scope here.

**Where to pick up:** a fresh qa-peer checks this branch, then Lauren merges. Then step 3, chunk 023.
