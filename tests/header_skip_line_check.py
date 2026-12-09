"""Look for a first record where csv line_num > 1 but no value holds a line break.

Chunk 026: load's "header": "skip" check tests only the values for a line break. This
script reads every short mix of the characters that matter, plus random longer ones,
the way load.py does (bytes, then io.TextIOWrapper with newline="", then csv.reader with
load's two quoting modes), and prints how many first records would slip past. Not part
of the test run. Run: python tests/header_skip_line_check.py (a few seconds).
"""
import csv
import io
import itertools
import random

alphabet = ['a', ',', '"', '\n', '\r', '\r\n', ' ', '\ufeff', '\u2028', '\x85']
modes = ({}, {"quoting": csv.QUOTE_NONE, "quotechar": None})  # load.py: quoting on, or "quoting": false
encodings = ("utf-8", "utf-16", "latin-1")
random.seed(1)
cases = []
for n in range(1, 6):
    cases.extend("".join(c) for c in itertools.product(alphabet, repeat=n))
cases.extend("".join(random.choice(alphabet) for _ in range(random.randint(1, 14))) for _ in range(50000))
tried = found = 0
for text in cases:
    for enc in encodings:
        try:
            data = (text + "x,y\n").encode(enc)
        except UnicodeEncodeError:
            continue
        read_as = "utf-8-sig" if enc == "utf-8" else enc  # load.py reads UTF-8 as utf-8-sig
        for kw in modes:
            tried += 1
            with io.TextIOWrapper(io.BytesIO(data), encoding=read_as, newline="") as f:
                r = csv.reader(f, delimiter=",", **kw)
                try:
                    head = next(r, None)
                except csv.Error:
                    continue
                if r.line_num > 1 and not any("\n" in v or "\r" in v for v in head or []):
                    found += 1
                    if found <= 10:
                        print(repr(text), enc, kw, head, r.line_num)
print("tried", tried, "found", found)
