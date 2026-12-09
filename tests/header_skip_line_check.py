"""Look for a first record where csv line_num > 1 but no value holds a line break.

Chunk 026: load's "header": "skip" check tests only the values for a line break. This
script tries every short mix of the characters that matter, plus random longer ones,
under five reader settings, and prints how many first records would slip past. Not part
of the test run. Run: python tests/header_skip_line_check.py (a few seconds).
"""
import csv
import io
import itertools
import random

alphabet = ['a', ',', '"', '\n', '\r', '\r\n', ' ', '\\']
found = 0
tried = 0
random.seed(1)
cases = []
for n in range(1, 7):
    for combo in itertools.product(alphabet, repeat=n):
        cases.append("".join(combo))
for _ in range(200000):
    cases.append("".join(random.choice(alphabet) for _ in range(random.randint(1, 14))))
for text in cases:
    for kw in ({}, {"quoting": csv.QUOTE_NONE, "quotechar": None}, {"escapechar": "\\"}, {"strict": True}, {"skipinitialspace": True}):
        tried += 1
        r = csv.reader(io.StringIO(text + "x,y\n", newline=""), **kw)
        try:
            head = next(r, None)
        except csv.Error:
            continue
        if r.line_num > 1 and not any("\n" in v or "\r" in v for v in head or []):
            found += 1
            if found <= 10:
                print(repr(text), kw, head, r.line_num)
print("tried", tried, "found", found)
