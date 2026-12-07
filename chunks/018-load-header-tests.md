# 018: Tests for the header refusal

- **Status:** In progress
- **Who:** agent
- **Goal:** pin down three cases of the 014 header refusal that work but had no test.
- **Inputs:** `data_prepper/load.py` (the `"header": "skip"` check), `tests/test_load.py`. The 014 qa-peer found all three work by probe.
- **Output:** three tests in `HeaderSkip`. No code change.
- **Done when:**
  - [x] `\r`-only line ends: a header that runs past line 1 is refused (exit 2, one line, names the file). Two texts: a quoted name with a line break, and a stray quote.
  - [x] A zip member: the refusal names `in.zip:data.csv`.
  - [x] Several files: a good first file and a bad second one give exit 2 naming the second file only.
  - [x] With the check in `load.py` turned off, all three fail; with it on, they pass. All unit tests pass.
- **Out of scope:** any change to load behaviour; the other load gaps from 006.

## Handoff

Tests only. To show they test something, the header check (`if reader.line_num > 1 or any(...)`) was replaced with `if False:` for one run: all three failed (four subtests), then the file was restored and the full suite passed.
