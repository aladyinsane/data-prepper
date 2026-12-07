# 022: `run --url` and the month folder

- **Status:** Ready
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
  - [ ] A test with a local test server and a made-up dataset: `run --url ... --data-home <temp> --month 2026-01` exits 0, the file and `download.json` are in `<temp>\<dataset>\2026-01\`, and five reports are written.
  - [ ] Without `--month` the folder is the current local month (test patches the clock).
  - [ ] `--month` without `--url`, `--url` with `--data-root`, and a bad month (`2026-13`, `26-01`, `2026-1`) each exit 2 with one line.
  - [ ] A bad config with `--url` exits 2 and the test server sees no request.
  - [ ] A failed download exits 2 with one line, no run folder is made, and load never reads a `*.part` file.
  - [ ] Running the same command twice: the second run downloads nothing (no GET) and its load report has the same SHA-256 as the first.
  - [ ] Selftest covers `--url` against a local test server and prints PASS. It touches no network beyond 127.0.0.1.
  - [ ] Every existing test passes unchanged. `git diff --stat main -- data_prepper/` shows only `cli.py`, `run.py`, `selftest.py` (and nothing in `download.py` unless a fix is named in the Handoff).
  - [ ] README usage line and a short paragraph on `--url`, `--month` and `--data-home`.
- **Out of scope:** NPPES and HCRIS configs (023 to 025). Any real download.

## Handoff

(none yet)
