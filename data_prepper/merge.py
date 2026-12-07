"""The merge stage: left-join model tables onto a main table, without losing or multiplying rows.

Joins run in the order listed. The first join on a left table reads model_<left> and
writes merged_<left>; later joins on the same left table read and replace merged_<left>.
The right side is always model_<right>. Every join is a left join.

The checks that guard a join are in `run_join`. If a join fails an error check, its
merged_ table is not written, later joins on the same left table are skipped, and the
report is written before run.py stops the run.
"""

import sqlite3
import time

from .config import ConfigError

SAMPLE = 20  # unmatched key values shown in the report for each join
DISK_ERRORS = {sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_READONLY,
               sqlite3.SQLITE_PERM, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_CORRUPT,
               sqlite3.SQLITE_NOTADB}


def q(name):
    return '"' + name.replace('"', '""') + '"'


def count_rows(con, table):
    return con.execute(f"SELECT count(*) FROM {q(table)}").fetchone()[0]


def table_columns(con, table):
    return {r[1].lower() for r in con.execute(f"PRAGMA table_info({q(table)})")}


def type_class(t):
    """SQLite compares integers and reals as numbers, so they count as one type here."""
    return "number" if t in ("integer", "real") else t


def key_types(con, table, column):
    """The stored types in a column, ignoring null."""
    rows = con.execute(f"SELECT DISTINCT typeof({q(column)}) FROM {q(table)} WHERE {q(column)} IS NOT NULL")
    return {type_class(r[0]) for r in rows}


def check(name, status, count=None, severity="error"):
    return {"name": name, "severity": severity, "status": status, "count": count}


def duplicate_keys(con, table, columns):
    """Number of key values on more than one row. Rows with a null in the key are left out."""
    not_null = " AND ".join(f"{q(c)} IS NOT NULL" for c in columns)
    names = ", ".join(q(c) for c in columns)
    return con.execute(f"SELECT count(*) FROM (SELECT 1 FROM {q(table)} WHERE {not_null} "
                       f"GROUP BY {names} HAVING count(*) > 1)").fetchone()[0]


def run_join(con, join, number, source):
    """Run one join. Returns (report entry, ok). source is the table the left side is read from."""
    t0 = time.perf_counter()
    label = f"{join.left} -> {join.right}"
    lcols, rcols = list(join.on), list(join.on.values())
    on_text = ", ".join(lcols) if lcols == rcols else ", ".join(f"{l} = {r}" for l, r in join.on.items())
    right = "model_" + join.right
    # A model rule may have dropped or added a column since the config was read.
    have = {source: table_columns(con, source), right: table_columns(con, right)}
    for table, cols in ((source, lcols), (right, rcols + list(join.columns))):
        for c in cols:
            if c.lower() not in have[table]:
                raise ConfigError(f"merge: {label}: column {c!r} is not in {table}")
    for c in join.columns:
        if c.lower() in have[source]:
            raise ConfigError(f"merge: {label}: column {c!r} already exists in {source}")

    entry = {"left": join.left, "right": join.right, "on": lcols if lcols == rcols else dict(join.on),
             "expect": join.expect, "rows_before": count_rows(con, source), "rows_after": None,
             "left_rows_matched": None, "left_rows_unmatched": None, "left_rows_null_key": None,
             "match_rate": None, "right_rows_unused": None, "unmatched_sample": [], "checks": []}
    checks = entry["checks"]
    rows_before = entry["rows_before"]

    def finish(ok):
        entry["seconds"] = round(time.perf_counter() - t0, 2)
        return entry, ok

    # Checks 1 to 3 run before the join. All three run, so the report shows every problem.
    dup = duplicate_keys(con, right, rcols)
    checks.append(check(f"{label}: right side is unique on {on_text}", "fail" if dup else "pass", dup))
    if join.expect == "one_to_one":
        dup = duplicate_keys(con, source, lcols)
        checks.append(check(f"{label}: left side is unique on {on_text}", "fail" if dup else "pass", dup))
    mismatched = []
    for lc, rc in join.on.items():
        lt, rt = key_types(con, source, lc), key_types(con, right, rc)
        if lt and rt and lt != rt:  # a side with no values cannot clash
            mismatched.append(f"{lc}: {'/'.join(sorted(lt))} vs {rc}: {'/'.join(sorted(rt))}")
    entry["type_mismatch"] = mismatched
    checks.append(check(f"{label}: join columns have the same stored type on both sides",
                        "fail" if mismatched else "pass", len(mismatched)))
    if any(c["status"] == "fail" for c in checks):
        checks.append(check(f"{label}: rows after = rows before", "skipped"))
        if join.min_match_rate is not None:
            checks.append(check(f"{label}: match rate is at least {join.min_match_rate}", "skipped"))
        return finish(False)

    idx = q(f"_merge_{number}_idx")
    con.execute(f"DROP INDEX IF EXISTS {idx}")
    con.execute(f"CREATE INDEX {idx} ON {q(right)} ({', '.join(q(c) for c in rcols)})")
    new = q("_new_merged_" + join.left)  # the underscore name cannot clash with a table
    try:
        on_sql = " AND ".join(f"r.{q(r)} = l.{q(l)}" for l, r in join.on.items())  # a null never equals anything
        null_sql = " OR ".join(f"l.{q(c)} IS NULL" for c in lcols)
        hit = f"EXISTS (SELECT 1 FROM {q(right)} r WHERE {on_sql})"
        nulls, matched = con.execute(
            f"SELECT coalesce(sum({null_sql}), 0), coalesce(sum(NOT ({null_sql}) AND {hit}), 0) "
            f"FROM {q(source)} l").fetchone()
        unmatched = rows_before - nulls - matched
        entry["left_rows_null_key"], entry["left_rows_matched"], entry["left_rows_unmatched"] = nulls, matched, unmatched
        entry["match_rate"] = matched / rows_before if rows_before else None
        if unmatched:
            names = ", ".join(q(c) for c in lcols)
            rows = con.execute(
                f"SELECT {names}, count(*) FROM {q(source)} l WHERE NOT ({null_sql}) AND NOT {hit} "
                f"GROUP BY {names} ORDER BY count(*) DESC, {names} LIMIT {SAMPLE}").fetchall()
            entry["unmatched_sample"] = [{"key": dict(zip(lcols, row[:-1])), "rows": row[-1]} for row in rows]
        # Right rows that some left row matched: the right key is among the left's keys.
        # coalesce makes a null (right) key count as unused.
        used = con.execute(
            f"SELECT count(*) FROM {q(right)} r WHERE coalesce(({', '.join('r.' + q(c) for c in rcols)}) IN "
            f"(SELECT {', '.join(q(c) for c in lcols)} FROM {q(source)}), 0)").fetchone()[0]
        entry["right_rows_unused"] = count_rows(con, right) - used

        con.execute(f"DROP TABLE IF EXISTS {new}")
        picked = "".join(f", r.{q(c)} AS {q(c)}" for c in join.columns)
        con.execute(f"CREATE TABLE {new} AS SELECT l.*{picked} FROM {q(source)} l LEFT JOIN {q(right)} r ON {on_sql}")
    except sqlite3.Error:
        con.execute(f"DROP TABLE IF EXISTS {new}")
        raise
    finally:
        con.execute(f"DROP INDEX IF EXISTS {idx}")

    after = count_rows(con, "_new_merged_" + join.left)
    entry["rows_after"] = after
    checks.append(check(f"{label}: rows after = rows before", "pass" if after == rows_before else "fail",
                        abs(after - rows_before)))
    if join.min_match_rate is not None:
        rate = entry["match_rate"]
        ok_rate = rate is None or rate >= join.min_match_rate
        checks.append(check(f"{label}: match rate is at least {join.min_match_rate}", "pass" if ok_rate else "fail",
                            unmatched + nulls))
    ok = all(c["status"] != "fail" for c in checks)
    if ok:
        con.execute(f"DROP TABLE IF EXISTS {q('merged_' + join.left)}")
        con.execute(f"ALTER TABLE {new} RENAME TO {q('merged_' + join.left)}")
    else:
        con.execute(f"DROP TABLE {new}")
    return finish(ok)


def run_stage(run, con, config, data_root):
    """Run every join in order. Returns the body of the merge report."""
    joins, blocked, written = [], set(), set()  # blocked: left tables with a failed join
    for number, join in enumerate(config.merge, start=1):
        if join.left in blocked:
            joins.append({"left": join.left, "right": join.right, "status": "skipped",
                          "reason": f"an earlier join on {join.left} failed", "checks": []})
            continue
        source = "merged_" + join.left if join.left in written else "model_" + join.left
        try:
            entry, ok = run_join(con, join, number, source)
        except sqlite3.Error as e:
            if (getattr(e, "sqlite_errorcode", None) or 0) & 0xFF in DISK_ERRORS:
                raise
            raise ConfigError(f"merge: {join.left} -> {join.right}: SQL error: {e}") from None
        entry["status"] = "ok" if ok else "failed"
        joins.append(entry)
        if ok:
            written.add(join.left)
        else:
            blocked.add(join.left)
    return {"joins": joins}
