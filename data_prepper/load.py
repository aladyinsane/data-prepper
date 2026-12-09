"""The load stage: source files into raw_<table> in work.db, nothing changed.

Files are streamed, never read whole. Rows go in as text exactly as read.
A row with the wrong number of fields goes to badrows_<table> instead.
"""

import codecs
import contextlib
import csv
import fnmatch
import glob
import hashlib
import io
import re
import sqlite3
import zipfile
from pathlib import Path

from .config import ConfigError

BATCH = 50_000
HASH_BLOCK = 1024 * 1024
# A field longer than this means a stray quote. Stop instead of eating memory.
# Set only while a file loads, then put back, so the rest of the process keeps its own limit.
FIELD_LIMIT = 16 * 1024 * 1024


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(HASH_BLOCK):
            h.update(block)
    return h.hexdigest()


def find_files(table, data_root):
    """Source files for a table: a list of (path, member name or None)."""
    pattern = Path(table.source.path)
    # Only * is special, and only in source.path, never in the data root.
    escaped = re.sub(r'([\[?])', lambda m: '[' + m.group(1) + ']', table.source.path)
    if pattern.is_absolute():
        paths = [Path(p) for p in glob.glob(escaped)]
    else:
        paths = [Path(data_root) / p for p in glob.glob(escaped, root_dir=data_root)]
        pattern = Path(data_root) / pattern
    paths = sorted(p for p in paths if p.is_file())
    if not paths:
        raise ConfigError(f"table {table.name}: no files match {pattern}")
    found = []
    for p in paths:
        if p.suffix.lower() != ".zip":
            found.append((p, None))
            continue
        try:
            with zipfile.ZipFile(p) as z:
                names = [i.filename for i in z.infolist() if not i.is_dir()]
        except zipfile.BadZipFile:
            raise ConfigError(f"table {table.name}: {p} is not a zip file") from None
        if table.source.member:
            want = table.source.member.lower()
            hits = [n for n in names if fnmatch.fnmatchcase(n.lower(), want)]
        else:
            hits = names
        if not hits:
            raise ConfigError(f"table {table.name}: no member of {p} matches {table.source.member!r}")
        if not table.source.member and len(hits) > 1:
            raise ConfigError(f"table {table.name}: {p} has several members; set source.member")
        found.extend((p, n) for n in sorted(hits))
    return found


def _label(path, member):
    return f"{path.name}:{member}" if member else path.name


def _bad_byte(open_raw, encoding):
    """Line and byte offset in the file of the first byte that is not valid in encoding, or None.

    Reads the file again, a line at a time. Only for encodings that write a line break as the one
    byte 0x0A (UTF-8, cp1252, Latin-1 and the like); for others, such as UTF-16, returns None.
    Error path only: a line is read whole, so a big file with no LF is read into memory at once.
    """
    if codecs.lookup(encoding).name == "utf-8-sig":
        encoding = "utf-8"  # its encoder writes a BOM first, but a BOM is valid UTF-8
    if "\n,a".encode(encoding) != b"\n,a":
        return None
    decoder = codecs.getincrementaldecoder(encoding)()
    offset = 0
    line = held = 0
    with open_raw() as raw:
        for line, data in enumerate(raw, 1):
            held = len(decoder.getstate()[0])  # bytes of a character begun on an earlier line
            try:
                decoder.decode(data)
            except UnicodeDecodeError as e:
                return line, offset - held + e.start
            offset += len(data)
        held = len(decoder.getstate()[0])  # a character the file ends partway through
        try:
            decoder.decode(b"", final=True)
        except UnicodeDecodeError as e:
            return line, offset - held + e.start
    return None


@contextlib.contextmanager
def _open_member(path, member):
    """A zip member as a binary stream, closing the member and the zip after."""
    with zipfile.ZipFile(path) as z, z.open(member) as m:
        yield m


def _load_one(con, table, path, member, stats):
    """Stream one file (or one zip member) into the table. Updates stats."""
    cols = table.column_names
    n = len(cols)
    label = _label(path, member)
    good_sql = f'INSERT INTO "raw_{table.name}" VALUES ({",".join("?" * (n + 2))})'
    bad_sql = f'INSERT INTO "badrows_{table.name}" VALUES (?,?,?,?)'
    delim = table.source.delimiter
    quoting = {} if table.source.quoting else {"quoting": csv.QUOTE_NONE, "quotechar": None}
    # A UTF-8 byte order mark at the start of a file is dropped, not stored in the first value.
    encoding = table.source.encoding
    is_utf8 = codecs.lookup(encoding).name in ("utf-8", "utf-8-sig")
    if is_utf8:
        encoding = "utf-8-sig"
    at = {"reader": None}  # so a parse error can say which line of this file
    last = [""]  # the last line read, so a stray quote on a last line with no line break shows

    def lines(text):
        for line in text:
            last[0] = line
            yield line

    def run(raw):
        # A UTF-8 byte order mark in a file declared as another encoding would end up in the first value.
        if not is_utf8 and raw.peek(3)[:3] == codecs.BOM_UTF8:
            raise ConfigError(
                f"table {table.name}: {label} starts with a UTF-8 byte order mark, but source.encoding is "
                f"{table.source.encoding!r}; the file is probably UTF-8"
            )
        with io.TextIOWrapper(raw, encoding=encoding, newline="") as text:
            at["reader"] = csv.reader(lines(text) if table.source.quoting else text, delimiter=delim, **quoting)
            _copy(at["reader"])

    def _copy(reader):
        prev = 0  # last line number used by the previous record
        rows = 0  # records from this file, header and blank lines at the end left out
        blank_start, blank_n = 0, 0  # a run of blank lines not yet followed by a row
        head_lines = 0  # lines the header used, left out of the line count
        if table.source.header == "skip":  # pass over line 1 without reading its names
            head = next(reader, None)
            # A header past line 1 means a quote swallowed line breaks, and the rows with them.
            # The reader can only pass a line break inside a value, so checking the values is enough.
            if any("\n" in v or "\r" in v for v in head or []):
                raise ConfigError(
                    f"table {table.name}: header of {label} runs past line 1 (an unclosed quote?); "
                    f'with "header": "skip" the header must be one line'
                )
            prev = head_lines = reader.line_num
        elif table.source.header:
            head = next(reader, None)
            prev = reader.line_num
            head_lines = 1
            if head is None:
                raise ConfigError(f"table {table.name}: {label} is empty, but the config says it starts with a header")
            if head != cols:
                raise ConfigError(
                    f"table {table.name}: header of {label} does not match the config: "
                    f"file has {head}; config has {cols}"
                )
        good, bad = [], []
        rec = None

        def add_bad(row):
            bad.append(row)
            if len(bad) >= BATCH:
                con.executemany(bad_sql, bad)
                bad.clear()

        try:
            for rec in reader:
                start = prev + 1  # a quoted field can span lines; _row is where the row starts
                prev = reader.line_num
                if not rec and n == 1:  # in a one-column table a blank line is an empty value
                    rec = [""]
                if not rec:  # a blank line: ignored at the end of the file, a bad row anywhere else
                    if not blank_n:
                        blank_start = start
                    blank_n += 1
                    continue
                for b in range(blank_start, blank_start + blank_n):
                    add_bad((label, b, 0, ""))
                rows += blank_n + 1
                stats["rows_read"] += blank_n + 1
                blank_n = 0
                if len(rec) == n:
                    good.append((start, label, *rec))
                    if len(good) >= BATCH:
                        con.executemany(good_sql, good)
                        good = []
                else:
                    add_bad((label, start, len(rec), delim.join(rec)))
        except csv.Error as e:
            # Parsing gives up where the field limit is hit, which can be far below the quote that started it.
            raise ConfigError(
                f"table {table.name}: {label}: cannot parse the record that starts on line {prev + 1} "
                f"(stopped near line {reader.line_num}): {e}"
            ) from None
        if good:
            con.executemany(good_sql, good)
        if bad:
            con.executemany(bad_sql, bad)
        con.commit()
        # Lines in the file against records read. They differ when a quote swallowed line breaks.
        lines = reader.line_num - blank_n - head_lines
        diff = abs(lines - rows)
        # A stray quote on the last line swallows only the final line break, so the counts agree.
        if not diff and rec and any(v.endswith(("\n", "\r")) for v in rec):
            diff = 1
        # With no line break at all after it, the reader cannot show the open quote. Read that line again
        # with a line break added: an open quote takes the break into the value.
        if (not diff and rec and table.source.quoting and last[0] and not last[0].endswith(("\n", "\r"))
                and any(v.endswith("\n") for v in next(csv.reader([last[0] + "\n"], delimiter=delim), []))):
            diff = 1
        stats["line_diff"] += diff

    old_limit = csv.field_size_limit(FIELD_LIMIT)
    try:
        if member:
            with zipfile.ZipFile(path) as z:
                if z.getinfo(member).flag_bits & 0x1:
                    raise ConfigError(f"table {table.name}: {label}: the zip member is encrypted")
                with z.open(member) as raw:
                    run(raw)
        else:
            with open(path, "rb") as raw:
                run(raw)
    except UnicodeDecodeError as e:
        where = _bad_byte(lambda: _open_member(path, member) if member else open(path, "rb"), table.source.encoding)
        at_text = f" on line {where[0]} (byte offset {where[1]:,} in the file)" if where else ""
        raise ConfigError(
            f"table {table.name}: {label} is not valid {table.source.encoding}{at_text}: {e.reason}; "
            "check source.encoding"
        ) from None
    except zipfile.BadZipFile as e:
        raise ConfigError(f"table {table.name}: {label}: the zip is damaged: {e}") from None
    except NotImplementedError as e:  # zipfile cannot read the member, e.g. Deflate64
        raise ConfigError(f"table {table.name}: {label}: cannot read this zip member: {e}") from None
    except csv.Error as e:  # in the header; rows are caught in _copy
        raise ConfigError(f"table {table.name}: {label}: cannot parse near line {at['reader'].line_num}: {e}") from None
    finally:
        csv.field_size_limit(old_limit)


def run_stage(run, con, config, data_root):
    """Load every table. Returns the body of the load report."""
    tables_report = {}
    checks = []
    for table in config.tables.values():
        files = find_files(table, data_root)
        cols = table.column_names
        coldefs = ", ".join(f'"{c}" TEXT' for c in cols)
        try:
            con.execute(f'CREATE TABLE "raw_{table.name}" (_row INTEGER, _file TEXT, {coldefs})')
        except sqlite3.OperationalError as e:
            if "too many columns" not in str(e):
                raise
            raise ConfigError(
                f"table {table.name}: SQLite cannot make raw_{table.name} with {len(cols)} columns: {e}"
            ) from None
        con.execute(
            f'CREATE TABLE "badrows_{table.name}" (_file TEXT, _row INTEGER, n_fields INTEGER, row_text TEXT)'
        )
        stats = {"rows_read": 0, "rows_loaded": 0, "rows_bad": 0, "line_diff": 0}
        hashes = {}  # hash each file on disk once per table, even if several members come from it
        file_entries = []
        for path, member in files:
            if path not in hashes:
                hashes[path] = (path.stat().st_size, sha256_of(path))
            size, digest = hashes[path]
            file_entries.append({"file": path.name, "member": member, "bytes": size, "sha256": digest})
            _load_one(con, table, path, member, stats)
        line_diff = stats.pop("line_diff")
        # Counted from the tables, so the next check fails if rows did not reach them.
        stats["rows_loaded"] = con.execute(f'SELECT count(*) FROM "raw_{table.name}"').fetchone()[0]
        stats["rows_bad"] = con.execute(f'SELECT count(*) FROM "badrows_{table.name}"').fetchone()[0]
        tables_report[table.name] = {"files": file_entries, **stats}
        checks.append(
            {
                "name": f"{table.name}: no rows with the wrong number of fields",
                "severity": "error",
                "status": "pass" if stats["rows_bad"] == 0 else "fail",
                "count": stats["rows_bad"],
            }
        )
        diff = stats["rows_read"] - stats["rows_loaded"] - stats["rows_bad"]
        checks.append(
            {
                "name": f"{table.name}: rows read = rows loaded + rows bad",
                "severity": "error",
                "status": "pass" if diff == 0 else "fail",
                "count": abs(diff),
            }
        )
        checks.append(
            {
                "name": f"{table.name}: lines in the files = rows read",
                "severity": "error",
                "status": "pass" if line_diff == 0 else "fail",
                "count": line_diff,
            }
        )
    return {"tables": tables_report, "checks": checks}
