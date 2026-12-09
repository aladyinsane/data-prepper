# 027: Load gaps left from 006

- **Status:** Done (PR open)
- **Who:** agent
- **Goal:** close the six load gaps written down in the [006 Handoff](006-skeleton-and-load.md) ("Known gaps"), which Lauren said on 2026-11-20 could wait.
- **Inputs:** `data_prepper/load.py`, `tests/test_load.py`, the 006 Handoff.
- **Output:**
  1. A stray quote on the last line of a file with no final line break fails the "lines in the files = rows read" check, as a stray quote anywhere else does.
  2. A parse error names the line where the bad record starts, as well as the line where parsing gave up.
  3. A bad-encoding error gives the line and the byte offset in the file (not in a decoder block).
  4. An empty file with `"header": true` says the file is empty, not "file has None".
  5. `csv.field_size_limit` is raised only while a file loads, then set back.
  6. A file that starts with a UTF-8 byte order mark while `source.encoding` is not UTF-8 stops with exit 2 and one line.
- **Done when:**
  - [x] A test for each of the six, and each fails on `main`'s `load.py`.
  - [x] `python -m unittest discover tests` and `python -m data_prepper selftest` pass.
  - [x] HCRIS on the 025 download: the same load row counts as 025, every check passes, and load takes about as long as in 025 (36 s).
  - [x] Reading lines through the new last-line wrapper (quoting on, as for NPPES) costs little: timed against plain reading on a large made-up file.
  - [x] `python tests/large_file_check.py` passes (peak memory flat).
- **Out of scope:** any change to how good files load. Other stages.

## Handoff

All in `data_prepper/load.py`, with tests in `tests/test_load.py` (class `LoadGaps`) and two README sentences.

1. Stray quote, last line, no line break: with quoting on, lines are read through a small generator that keeps the last one. If that line has no line break, it is parsed again with one added; an open quote takes the break into the value, and the lines check then counts 1, as for a stray quote on a last line that does end in a line break. `"quoting": false` tables read the file directly, as before.
2. Parse error: the row loop sits in a `try`, so the message names the line the bad record starts on and the line where parsing stopped: `cannot parse the record that starts on line 3 (stopped near line 503)`. A parse error in the header keeps the old message.
3. Bad encoding: on the error, the file (or zip member) is read again a line at a time to find the first bad byte: `is not valid utf-8 on line 3 (byte offset 10 in the file)`. The offset counts from 0. Only for encodings that write a line break as the byte 0x0A (`utf-8-sig` is read as UTF-8 for this); for others, such as UTF-16, the message has no position. Lines are counted at LF, so a file with CR-only line breaks says line 1. This search runs only on the error path and reads a line whole, so a big file with no LF is read into memory at once.
4. Empty file with `"header": true`: `in.csv is empty, but the config says it starts with a header`, exit 2 as before. Judgment call: still exit 2, not a file with 0 rows.
5. `csv.field_size_limit` is set to 16 MB when a file starts loading and put back when it ends, error or not. Importing `load` no longer changes it.
6. UTF-8 byte order mark with another encoding: the first three bytes are peeked before reading; if they are a UTF-8 BOM, exit 2 with `starts with a UTF-8 byte order mark, but source.encoding is 'cp1252'; the file is probably UTF-8`. Judgment call: stop rather than strip it, since a UTF-8 file declared as cp1252 would also get every other non-ASCII character wrong.

**Evidence, one per box**

1. 16 new tests in `LoadGaps` (19 after the qa-peer fixes below) plus the existing parse-error test, changed for the new message. With `main`'s `load.py` put back in a scratch copy, 14 fail: every gap has at least one (1: two, 2: two, 3: four, 4: one, 5: two, 6: three subtests). The four that pass on `main` are controls (closed quotes on a last line, `"quoting": false`, cp1252 with no BOM, the limit after a failed load).
2. `python -m unittest discover tests`: 323 tests, OK (326 after the fixes). `python -m data_prepper selftest`: PASS for all six parts.
3. HCRIS, `run datasets/hcris --data-root C:\data\hcris\2026-12` (the 025 download): exit 0, run `20261209T052445Z`. Load rows read = loaded: `rpt` 6,109, `nmrc` 19,588,707, `alpha` 3,785,932, 0 bad, 9 of 9 checks pass; clean 12 of 12. Load 34 s (025: 36 s). HCRIS has `"quoting": false`, so it does not use the new line reader.
4. Timing of the line reader (quoting on, as NPPES): a 270 MB made-up quoted CSV, 3,000,001 records, read with `csv.reader` three times each way: 1.89 s direct, 1.96 s through the generator, every round. That is about 0.25 s on NPPES's 9.9 million lines, against a 300 s load. Script in the scratchpad, not committed.
5. `python tests/large_file_check.py`: PASS, 62.1 MB and 63.9 MB peak, difference 1.7 MB. Higher than 006's 53 MB, but `main` gives the same today (62.0 and 63.8 MB), so it is not from this chunk.

**qa-peer check, 2026-12-08 (fresh agent):** PASS with fixes. It re-ran boxes 1, 2, 4 and 5 (14 fail on `main`; 323 OK; the generator 0.81 s against 0.87 s on its own 2,000,001-record file; large file 62.1 and 63.7 MB) and checked box 3 on paper. Its probes found no false failure and no miss for gap 1, and correct positions for gap 3 in every case but one. Fixed: a file that ends partway through a character gave the end of the file as the offset (should fix; two tests); `utf-8-sig` gave no position (nit; a test); the zip opened by the search is now closed by a context manager (nit); the README sentence order (nit). Left as is and noted above: the search reads a line whole on the error path.
