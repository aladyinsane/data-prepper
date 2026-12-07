"""The summarize stage: write the grouped summaries a dataset asks for, and profile every column.

The dataset's "profile" sets how much: "full" (count, nulls, distinct, min, max), "basic"
(the same without distinct, the slow part on a wide table) or "off".

A table name reads merged_<table> if the merge stage made it, otherwise model_<table>.
Each summary is one CSV at out/<name>.csv, streamed from the query. A built-in summary
(group_by, totals, aggregates) gets two checks that re-add its rows and sums a second way.
A SQL summary is written as the query gives it and is marked unchecked.
"""

import csv
import math
import re
import sqlite3
import time

from .config import ConfigError
from .model import json_value

DISK_ERRORS = {sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_READONLY,
               sqlite3.SQLITE_PERM, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_CORRUPT,
               sqlite3.SQLITE_NOTADB}
FLOAT_TOLERANCE = 1e-9  # relative to the sum of absolute values; adding decimals in another order changes the last digits
SQL_FN = {"avg": "avg({c})", "min": "min({c})", "max": "max({c})", "count": "count({c})",
          "count_distinct": "count(DISTINCT {c})"}
INT64_MIN, INT64_MAX = -2 ** 63, 2 ** 63 - 1
# How SQLite reads text as a number: ASCII spaces only, then the longest numeric prefix (none: 0.0).
SPACE = "[ \t\n\v\f\r]*"
WHOLE_RE = re.compile(f"{SPACE}[+-]?[0-9]+{SPACE}")
PREFIX_RE = re.compile(f"{SPACE}([+-]?(?:[0-9]+\\.?[0-9]*|\\.[0-9]+)(?:[eE][+-]?[0-9]+)?)")


def q(name):
    return '"' + name.replace('"', '""') + '"'


def table_exists(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def table_columns(con, table):
    return [r[1] for r in con.execute(f"PRAGMA table_info({q(table)})")]


def check(name, status, count=None, severity="error"):
    return {"name": name, "severity": severity, "status": status, "count": count}


def sql_error(label, e):
    """A SQL error in a summary is a bad summary: one line, exit 2. Disk errors go up as they are."""
    if (getattr(e, "sqlite_errorcode", None) or 0) & 0xFF in DISK_ERRORS:
        return None
    return ConfigError(f"summarize: {label}: SQL error: {e}")


def profile_table(con, source, distinct=True):
    """Count, nulls, distinct, min and max of every column except _file and _row, in one pass.
    With distinct=False the distinct count is left out."""
    names = [c for c in table_columns(con, source) if c not in ("_file", "_row")]
    t0 = time.perf_counter()
    parts = ["count(*)"]
    for c in names:
        parts += [f"count({q(c)})"] + ([f"count(DISTINCT {q(c)})"] if distinct else []) + [f"min({q(c)})", f"max({q(c)})"]
    row = con.execute(f"SELECT {', '.join(parts)} FROM {q(source)}").fetchone()
    rows, columns, k = row[0], {}, 4 if distinct else 3
    for i, c in enumerate(names):
        vals = row[1 + k * i: 1 + k * (i + 1)]
        count, lo, hi = vals[0], vals[-2], vals[-1]
        columns[c] = {"count": count, "nulls": rows - count}
        if distinct:
            columns[c]["distinct"] = vals[1]
        columns[c].update({"min": json_value(lo), "max": json_value(hi)})
    return {"table_read": source, "rows": rows, "columns": columns, "seconds": round(time.perf_counter() - t0, 2)}


def add_exact(partials, x):
    """Add x to a running exact float sum (Shewchuk partials, as math.fsum does), so no list of group sums is kept."""
    i = 0
    for y in partials:
        if abs(x) < abs(y):
            x, y = y, x
        hi = x + y
        lo = y - (hi - x)
        if lo:
            partials[i] = lo
            i += 1
        x = hi
    partials[i:] = [x]


class ExactSum:
    """sum() for integer totals that do not fit int64 partway. Whole numbers add exactly in Python.

    A result outside int64 comes back as its digits in text, as SQLite cannot hold it; read_sum() turns
    that back into an int. Values are read the way sum() reads them: whole-number text adds as a whole
    number; other text, and any blob, adds its numeric prefix (0.0 if none) and makes the result a float,
    as does a float. Two differences, both only once a value is past int64 or a float is involved:
    whole-number text past int64 stays exact (sum() rounds it to a float), and floats add exactly then
    round once (sum() adds with compensation: usually the last bit can differ, and when huge values
    cancel, sum() can be further off)."""

    def __init__(self):
        self.whole, self.any, self.floats = 0, False, False
        self.partials, self.plain, self.past_range = [], 0.0, False  # exact float sum, plain float sum

    def step(self, v):
        if v is None:
            return
        self.any = True
        if isinstance(v, bytes):  # sum() reads a blob as a float, whatever it holds
            m = PREFIX_RE.match(v.decode("utf-8", "replace"))
            v = float(m.group(1)) if m else 0.0
        elif isinstance(v, str):
            m = PREFIX_RE.match(v)
            if WHOLE_RE.fullmatch(v):
                try:
                    v = int(v)
                except ValueError:  # more digits than Python will turn into an int
                    v = float(m.group(1))
            else:
                v = float(m.group(1)) if m else 0.0
        if isinstance(v, int):
            self.whole += v
            return
        self.floats = True
        self.plain += v
        if not self.past_range:
            add_exact(self.partials, v)
            self.past_range = not math.isfinite(self.partials[-1])

    def finalize(self):
        if not self.any:
            return None
        if not self.floats:
            if INT64_MIN <= self.whole <= INT64_MAX:
                return self.whole
            try:
                return str(self.whole)
            except ValueError:  # more digits than Python will write out: sum() gives inf here too
                return math.inf if self.whole > 0 else -math.inf
        try:
            hi = float(self.whole)
        except OverflowError:
            hi = math.inf if self.whole > 0 else -math.inf
        if self.past_range or not math.isfinite(hi):
            # an inf, a nan, or a sum past the float range on the way: sum() gives inf or NULL too
            return self.plain + hi
        try:
            return math.fsum(self.partials + [hi, float(self.whole - int(hi))])
        except OverflowError:
            return self.plain + hi


def read_sum(v):
    return int(v) if isinstance(v, str) else v


def is_overflow(e):
    return isinstance(e, sqlite3.OperationalError) and "integer overflow" in str(e)


def sum_sql(c, kind, exact):
    """A number total adds as floats, so whole values a model stored cannot overflow partway.
    An integer total uses sum(), and ExactSum when sum() overflowed."""
    if kind != "integer":
        return f"sum(CAST({q(c)} AS REAL))"
    return f"{'dp_exact_sum' if exact else 'sum'}({q(c)})"


def close_enough(a, b, kind, scale=None):
    """scale is the sum of the absolute values: rounding error follows it, not the net total (which can be near 0)."""
    if a is None or b is None:
        return a is None and b is None
    if kind == "integer":
        return a == b
    if scale is None:
        scale = max(abs(a), abs(b))
    return a == b or abs(a - b) <= FLOAT_TOLERANCE * scale


def run_builtin(con, entry, source, path):
    """Write one built-in summary. Returns the report entry."""
    have = {c.lower() for c in table_columns(con, source)}
    used = entry.group_by + entry.totals + [c for c, _ in entry.aggregates]
    for c in used:
        if c.lower() not in have:
            raise ConfigError(f"summarize: {entry.name}: column {c!r} is not in {source}")
    t0 = time.perf_counter()
    con.create_aggregate("dp_exact_sum", 1, ExactSum)
    try:
        written, total_rows, added = write_builtin(con, entry, source, path, exact=False)
    except sqlite3.OperationalError as e:
        if not is_overflow(e):
            raise
        written, total_rows, added = write_builtin(con, entry, source, path, exact=True)
    return check_builtin(con, entry, source, written, total_rows, added, t0)


def write_builtin(con, entry, source, path, exact):
    """Stream the summary to its CSV, adding up rows and totals on the way."""
    groups = ", ".join(q(c) for c in entry.group_by)
    select = [groups, 'count(*) AS "rows"']
    select += [sum_sql(c, entry.total_types[c], exact) + f' AS {q("sum_" + c)}' for c in entry.totals]
    select += [SQL_FN[fn].format(c=q(c)) + f" AS {q(fn + '_' + c)}" for c, fn in entry.aggregates]
    sql = f"SELECT {', '.join(select)} FROM {q(source)} GROUP BY {groups} ORDER BY {groups}"
    n_groups = len(entry.group_by)
    total_rows = 0
    added = {c: [0, False] if entry.total_types[c] == "integer" else [[], False] for c in entry.totals}
    # per total: the running sum (an int, or float partials), and whether any group had a value
    with open(path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(entry.headers)
        cur = con.execute(sql)
        try:
            written = 0
            for row in cur:
                out.writerow(row)
                written += 1
                total_rows += row[n_groups]
                for i, c in enumerate(entry.totals):
                    v = read_sum(row[n_groups + 1 + i])
                    if v is not None:
                        a = added[c]
                        a[1] = True
                        if entry.total_types[c] == "integer":
                            a[0] += v
                        else:
                            add_exact(a[0], v)
        finally:
            cur.close()  # an error must not leave the statement open, or work.db stays locked on Windows
    return written, total_rows, added


def check_builtin(con, entry, source, written, total_rows, added, t0):
    """The checks for one built-in summary. Returns the report entry."""
    # The checks add the groups up in Python and compare with a plain query over the whole table.
    n_table = con.execute(f"SELECT count(*) FROM {q(source)}").fetchone()[0]
    checks = [check(f"{entry.name}: rows add up to the row count of {source}",
                    "pass" if total_rows == n_table else "fail", abs(total_rows - n_table))]
    grand = {"rows": total_rows}
    for c in entry.totals:
        kind = entry.total_types[c]
        total, any_value = added[c]
        total = None if not any_value else (total if kind == "integer" else math.fsum(total))
        # The scale is only for number totals (integer totals are compared exactly). It is read as a float:
        # total() never raises on overflow, and abs() of the smallest 64-bit integer does, so the cast comes first.
        scale_sql = "NULL" if kind == "integer" else f"total(abs(CAST({q(c)} AS REAL)))"
        try:
            plain, scale = con.execute(f"SELECT {sum_sql(c, kind, False)}, {scale_sql} FROM {q(source)}").fetchone()
        except sqlite3.OperationalError as e:
            if not is_overflow(e):
                raise
            plain, scale = con.execute(f"SELECT {sum_sql(c, kind, True)}, {scale_sql} FROM {q(source)}").fetchone()
        plain = read_sum(plain)
        ok = close_enough(total, plain, kind, scale)
        grand["sum_" + c] = json_value(total)
        diff = None if total is None or plain is None else abs(total - plain)
        checks.append(check(f"{entry.name}: sum_{c} adds up to the sum of {c} over {source}",
                            "pass" if ok else "fail", diff if diff is not None else (0 if ok else 1)))
    return {"name": entry.name, "kind": "builtin", "file": f"out/{entry.name}.csv", "table_read": source,
            "groups": written, "grand_totals": grand, "checked": True, "checks": checks,
            "seconds": round(time.perf_counter() - t0, 2)}


def run_sql(con, entry, path):
    """Write one SQL summary, in the order the query gives. Returns the report entry."""
    t0 = time.perf_counter()
    written = 0
    cur = con.execute(entry.sql)
    try:
        with open(path, "w", encoding="utf-8", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow([d[0] for d in cur.description])
            for row in cur:
                out.writerow(row)
                written += 1
    finally:
        cur.close()
    return {"name": entry.name, "kind": "sql", "file": f"out/{entry.name}.csv", "sql": entry.sql_path,
            "table_read": None, "groups": written, "grand_totals": None, "checked": False, "checks": [],
            "seconds": round(time.perf_counter() - t0, 2)}


def run_stage(run, con, config, data_root):
    """Profile the tables summarized, write every summary. Returns the body of the summarize report."""
    source = {}
    for name in config.tables:
        source[name] = "merged_" + name if table_exists(con, "merged_" + name) else "model_" + name
        # The plain name now reads whichever table the summaries use, for SQL summaries.
        con.execute(f"DROP VIEW IF EXISTS temp.{q(name)}")
        con.execute(f"CREATE TEMP VIEW {q(name)} AS SELECT * FROM {q(source[name])}")

    profiles, summaries = {}, []
    try:
        for entry in config.summarize:
            if config.profile != "off" and entry.table is not None and entry.table not in profiles:
                profiles[entry.table] = profile_table(con, source[entry.table], config.profile == "full")
        for entry in config.summarize:
            path = run.out_dir / f"{entry.name}.csv"
            if entry.sql is not None:
                summaries.append(run_sql(con, entry, path))
            else:
                summaries.append(run_builtin(con, entry, source[entry.table], path))
    except sqlite3.Error as e:
        err = sql_error(entry.name if config.summarize else "", e)
        if err is None:
            raise
        raise err from None
    return {"profile": config.profile, "profiles": profiles, "summaries": summaries}
