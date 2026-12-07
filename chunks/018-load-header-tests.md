# 018: Tests for the header refusal

- **Status:** Done (PR open, waiting on the merge)
- **Who:** agent
- **Goal:** pin down three cases of the 014 header refusal that work but had no test.
- **Inputs:** `data_prepper/load.py` (the `"header": "skip"` check), `tests/test_load.py`. The 014 qa-peer found all three work by probe.
- **Output:** three tests in `HeaderSkip`. No code change.
- **Done when:**
  - [x] `\r`-only line ends: a header that runs past line 1 is refused (exit 2, one line, names the file). Three texts: a quoted name with a line break, a stray quote with rows after it, and a stray quote with only a `\r` after it.
  - [x] A zip member: the refusal names `in.zip:data.csv`.
  - [x] Several files: a good first file and a bad second one give exit 2 naming the second file only.
  - [x] With the whole check in `load.py` turned off, all three fail; with it on, they pass. With only the `"\r" in v` part removed, the third `\r` text fails. All unit tests pass.
- **Out of scope:** any change to load behaviour; the other load gaps from 006.

## Handoff

Tests only. To show they test something, the header check (`if reader.line_num > 1 or any(...)`) was replaced with `if False:` for one run: all three failed, then the file was restored and the full suite passed.

**qa-peer.** A fresh qa-peer passed it with one should-fix: removing only one half of the check broke no test. Its search over short strings found that the `"\r" in v` half is needed for a stray quote followed by a lone `\r` (`"H 1,H 2\r`), so that text is now a subtest. It found no string where the `reader.line_num > 1` half changes the result, so that half cannot be pinned by a test; it may be redundant (a code question, one line under Ready). Its search used `,` and default quoting only.
