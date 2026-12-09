import hashlib
import unittest

from helpers import Case, config, src


def one_table(source, cols=("a", "b")):
    return config({"t1": {"source": source, "columns": {c: {"type": "text"} for c in cols}}})


class Load(Case):
    def test_plain_file_with_header(self):
        self.write("in.csv", "a,b\r\n1, x \r\n2,y\r\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        rep = self.report()
        t = rep["tables"]["t1"]
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (2, 2, 0))
        # exactly as read, and _row is the line number in the file (header is line 1)
        self.assertEqual(self.query('select _row, _file, a, b from raw_t1 order by _row'),
                         [(2, "in.csv", "1", " x "), (3, "in.csv", "2", "y")])
        self.assertTrue((self.latest_run() / "out").is_dir())
        self.assertEqual(rep["stage"], "load")
        self.assertEqual(rep["dataset"], "t")

    def test_sha256_and_bytes_of_the_file_on_disk(self):
        p = self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        self.run_cli()
        f = self.report()["tables"]["t1"]["files"][0]
        self.assertEqual(f["sha256"], hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(f["bytes"], p.stat().st_size)
        self.assertIsNone(f["member"])

    def test_header_false_takes_names_from_config(self):
        self.write("in.csv", "1,2\n3,4\n")
        self.write_config(one_table(src("in.csv", header=False)))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select _row, a, b from raw_t1 order by _row"), [(1, "1", "2"), (2, "3", "4")])

    def test_header_mismatch_stops_and_shows_both_lists(self):
        self.write("in.csv", "a,c\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("['a', 'c']", err)
        self.assertIn("['a', 'b']", err)

    def test_exit_2_after_the_run_folder_is_made_still_writes_a_report(self):
        # the run folder and work.db exist by now; the report says what stopped the run
        self.write("in.csv", "a,c\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("load: report with the error written to", out)
        self.assertIn("header of in.csv does not match", self.report()["error"])
        self.assertEqual(err.count("does not match"), 1)

    def test_header_order_matters(self):
        self.write("in.csv", "b,a\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        self.assertEqual(self.run_cli()[0], 2)

    def test_file_inside_a_zip(self):
        zp = self.write_zip("in.zip", {"data_2023.csv": "1,2\n3,4\n", "other.csv": "9,9\n"})
        self.write_config(one_table(src("in.zip", header=False, member="data_*.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        f = self.report()["tables"]["t1"]["files"]
        self.assertEqual(len(f), 1)
        self.assertEqual((f[0]["file"], f[0]["member"]), ("in.zip", "data_2023.csv"))
        # the hash is of the zip itself
        self.assertEqual(f[0]["sha256"], hashlib.sha256(zp.read_bytes()).hexdigest())
        self.assertEqual(self.query("select count(*) from raw_t1"), [(2,)])

    def test_zip_member_with_no_match_is_a_config_error(self):
        self.write_zip("in.zip", {"x.csv": "1,2\n"})
        self.write_config(one_table(src("in.zip", header=False, member="nope*.csv")))
        self.assertEqual(self.run_cli()[0], 2)

    def test_several_files_match_one_pattern(self):
        self.write("in/p_1.csv", "a,b\n1,1\n2,2\n")
        self.write("in/p_2.csv", "a,b\n3,3\n")
        self.write("in/other.csv", "a,b\n9,9\n")
        self.write_config(one_table(src("in/p_*.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        t = self.report()["tables"]["t1"]
        self.assertEqual([f["file"] for f in t["files"]], ["p_1.csv", "p_2.csv"])
        self.assertEqual((t["rows_read"], t["rows_loaded"]), (3, 3))
        # each file's own line numbers
        self.assertEqual(self.query("select _file, _row, a from raw_t1 order by _file, _row"),
                         [("p_1.csv", 2, "1"), ("p_1.csv", 3, "2"), ("p_2.csv", 2, "3")])

    def test_no_files_match_is_a_config_error(self):
        self.write_config(one_table(src("missing_*.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_data_root(self):
        self.write("elsewhere/in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        self.assertEqual(self.run_cli("--data-root", str(self.folder / "elsewhere"))[0], 0)

    def test_wrong_field_count_goes_to_badrows_and_exit_1(self):
        self.write("in.csv", "a,b\n1,2\n3\n4,5,6\n\n7,8\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        t = self.report()["tables"]["t1"]
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (5, 2, 3))
        self.assertEqual(self.query("select _file, _row, n_fields, row_text from badrows_t1 order by _row"),
                         [("in.csv", 3, 1, "3"), ("in.csv", 4, 3, "4,5,6"), ("in.csv", 5, 0, "")])
        failed = [c for c in self.report()["checks"] if c["status"] == "fail"]
        self.assertEqual([(c["severity"], c["count"]) for c in failed], [("error", 3)])

    def test_rows_read_equals_loaded_plus_bad(self):
        # more rows than one batch, with bad rows spread through
        from data_prepper import load

        old = load.BATCH
        load.BATCH = 10
        self.addCleanup(setattr, load, "BATCH", old)
        rows = ["a,b"] + [("x" if i % 7 == 0 else f"{i},{i}") for i in range(95)]
        self.write("in.csv", "\n".join(rows) + "\n")
        self.write_config(one_table(src("in.csv")))
        self.run_cli()
        t = self.report()["tables"]["t1"]
        self.assertEqual(t["rows_read"], 95)
        self.assertEqual(t["rows_read"], t["rows_loaded"] + t["rows_bad"])
        self.assertEqual(self.query("select count(*) from raw_t1"), [(t["rows_loaded"],)])
        self.assertEqual(self.query("select count(*) from badrows_t1"), [(t["rows_bad"],)])
        self.assertGreater(t["rows_bad"], 0)

    def test_quoted_field_spanning_lines_uses_start_line(self):
        self.write("in.csv", 'a,b\n1,"two\nlines"\n3,4\n')
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(self.query("select _row, b from raw_t1 order by _row"), [(2, "two\nlines"), (4, "4")])
        # a field that spans lines cannot be told from a stray quote, so the lines check fails
        self.assertEqual(code, 1)
        self.assertEqual(self.failed_checks(), [("t1: lines in the files = rows read", 1)])

    def failed_checks(self):
        return [(c["name"], c["count"]) for c in self.report()["checks"] if c["status"] == "fail"]

    def test_stray_quote_fails_the_lines_check(self):
        self.write("in.csv", 'a,b\n1,x\n2,"y\n3,z\n4,w\n')
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertEqual(self.report()["tables"]["t1"]["rows_read"], 2)
        self.assertEqual(self.failed_checks(), [("t1: lines in the files = rows read", 2)])

    def test_stray_quote_on_the_last_line_fails_the_lines_check(self):
        self.write("in.csv", 'a,b\n1,x\n2,"y\n')
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertEqual(self.failed_checks(), [("t1: lines in the files = rows read", 1)])

    def test_blank_line_bad_rows_are_written_in_batches(self):
        from data_prepper import load

        old = load.BATCH
        load.BATCH = 10
        self.addCleanup(setattr, load, "BATCH", old)
        self.write("in.csv", "a,b\n" + "1,2\n\n\n" * 25 + "\n\n")
        self.write_config(one_table(src("in.csv")))
        self.assertEqual(self.run_cli()[0], 1)
        t = self.report()["tables"]["t1"]
        # 24 pairs of blank lines sit between rows (bad); the four after the last row are ignored
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (73, 25, 48))
        self.assertEqual(self.query("select count(*), min(_row), max(_row) from badrows_t1"), [(48, 3, 73)])
        self.assertEqual(self.failed_checks(), [("t1: no rows with the wrong number of fields", 48)])

    def test_encoding_undefined_is_a_config_error(self):
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv", encoding="undefined")))
        self.assert_exit2_one_line("tables.t1.source.encoding")

    def test_damaged_zip_member_is_a_config_error(self):
        import zipfile

        p = self.folder / "in.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
            z.writestr("m.csv", "1,2\n3,4\n")
        b = bytearray(p.read_bytes())
        i = bytes(b).index(b"1,2")
        b[i] = ord("9")
        p.write_bytes(bytes(b))
        self.write_config(one_table(src("in.zip", header=False)))
        self.assert_exit2_one_line("the zip is damaged")

    def test_quoting_off_keeps_quotes_as_text(self):
        self.write("in.csv", 'a,b\n1,x\n2,"y\n3,z\n4,"w"\n')
        self.write_config(one_table(src("in.csv", quoting=False)))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.query("select _row, b from raw_t1 order by _row"),
                         [(2, "x"), (3, '"y'), (4, "z"), (5, '"w"')])

    def test_quoting_must_be_true_or_false(self):
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv", quoting="no")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("tables.t1.source.quoting", err)

    def test_blank_lines_at_the_end_are_ignored(self):
        self.write("in.csv", "a,b\n1,2\n3,4\n\n\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        t = self.report()["tables"]["t1"]
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (2, 2, 0))
        self.assertEqual(self.query("select count(*) from badrows_t1"), [(0,)])

    def test_data_root_with_brackets_in_its_name(self):
        self.write("data [2023]/in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli("--data-root", str(self.folder / "data [2023]"))
        self.assertEqual(code, 0, err)

    def test_brackets_in_source_path_are_not_a_pattern(self):
        self.write("in[1].csv", "a,b\n1,2\n")
        self.write("in1.csv", "a,b\n9,9\n")
        self.write_config(one_table(src("in[1].csv")))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select _file, a from raw_t1"), [("in[1].csv", "1")])

    def assert_exit2_one_line(self, expect):
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertNotIn("Traceback", err)
        self.assertIn(expect, err)

    def test_encoding_that_is_not_a_text_encoding(self):
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv", encoding="base64")))
        self.assert_exit2_one_line("tables.t1.source.encoding")

    def test_zip_that_is_not_a_zip(self):
        self.write("in.zip", "this is not a zip")
        self.write_config(one_table(src("in.zip", header=False)))
        self.assert_exit2_one_line("is not a zip file")

    def test_parse_error_names_the_line_in_its_own_file(self):
        from data_prepper import load

        old = load.FIELD_LIMIT
        load.FIELD_LIMIT = 1000
        self.addCleanup(setattr, load, "FIELD_LIMIT", old)
        self.write("p1.csv", "a,b\n" + "1,2\n" * 10)
        self.write("p2.csv", 'a,b\n1,2\n3,"' + "x" * 2000 + "\n")
        self.write_config(one_table(src("p*.csv")))
        self.assert_exit2_one_line("p2.csv: cannot parse the record that starts on line 3")

    def test_tab_delimiter_and_encoding(self):
        p = self.folder / "in.tsv"
        p.write_bytes("a\tb\nca\xe9\t2\n".encode("latin-1"))
        s = src("in.tsv", encoding="latin-1")
        s["delimiter"] = "\t"
        self.write_config(one_table(s))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select a from raw_t1"), [("ca\xe9",)])

    def test_wrong_encoding_is_a_config_error(self):
        (self.folder / "in.csv").write_bytes(b"a,b\n\xff\xfe,2\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_work_db_has_journal_and_sync_off(self):
        from data_prepper.run import Run

        run = Run("t", self.runs)
        con = run.connect()
        try:
            self.assertEqual(con.execute("PRAGMA journal_mode").fetchone()[0], "off")
            self.assertEqual(con.execute("PRAGMA synchronous").fetchone()[0], 0)
        finally:
            con.close()

    def test_two_runs_get_different_folders(self):
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        self.run_cli()
        self.run_cli()
        self.assertEqual(len(list((self.runs / "t").iterdir())), 2)


    # Third qa-peer review (2026-11-16) and Lauren's answers (2026-11-20)

    def test_rows_loaded_is_counted_from_the_table(self):
        # If the insert into raw_<table> is skipped, the report must not say the rows were loaded.
        import sqlite3

        from data_prepper.run import Run

        class SkipRawInserts:
            def __init__(self, con):
                self._con = con

            def executemany(self, sql, rows):
                if 'INTO "raw_' in sql:
                    return None
                return self._con.executemany(sql, rows)

            def __getattr__(self, name):
                return getattr(self._con, name)

        real = Run.connect
        Run.connect = lambda run: SkipRawInserts(real(run))
        self.addCleanup(setattr, Run, "connect", real)
        self.write("in.csv", "a,b\n1,2\n3,4\n")
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 1, err)
        t = self.report()["tables"]["t1"]
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (2, 0, 0))
        self.assertEqual(self.failed_checks(), [("t1: rows read = rows loaded + rows bad", 2)])

    def test_unsupported_zip_method_is_one_line_exit_2(self):
        import zipfile

        p = self.folder / "in.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
            z.writestr("m.csv", "1,2\n")
        b = bytearray(p.read_bytes())
        # mark the member as Deflate64 (method 9) in the local header and the central directory
        local = bytes(b).index(b"PK\x03\x04")
        central = bytes(b).index(b"PK\x01\x02")
        b[local + 8] = 9
        b[central + 10] = 9
        p.write_bytes(bytes(b))
        self.write_config(one_table(src("in.zip", header=False)))
        self.assert_exit2_one_line("cannot read this zip member")

    def test_encrypted_zip_member_is_one_line_exit_2(self):
        import zipfile

        p = self.folder / "in.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
            z.writestr("m.csv", "1,2\n")
        b = bytearray(p.read_bytes())
        b[bytes(b).index(b"PK\x03\x04") + 6] |= 1  # the "encrypted" flag, local header
        b[bytes(b).index(b"PK\x01\x02") + 8] |= 1  # and central directory
        p.write_bytes(bytes(b))
        self.write_config(one_table(src("in.zip", header=False)))
        self.assert_exit2_one_line("the zip member is encrypted")

    def _sqlite_error_on_insert(self, error):
        from data_prepper.run import Run

        class Fails:
            def __init__(self, con):
                self._con = con

            def executemany(self, sql, rows):
                raise error

            def __getattr__(self, name):
                return getattr(self._con, name)

        real = Run.connect
        Run.connect = lambda run: Fails(real(run))
        self.addCleanup(setattr, Run, "connect", real)
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv")))

    def test_disk_full_is_one_line_exit_2(self):
        import sqlite3

        e = sqlite3.OperationalError("database or disk is full")
        e.sqlite_errorcode = sqlite3.SQLITE_FULL
        self._sqlite_error_on_insert(e)
        self.assert_exit2_one_line("database or disk is full")

    def test_sqlite_error_from_a_bug_keeps_its_traceback(self):
        import sqlite3

        e = sqlite3.OperationalError('near "FRM": syntax error')
        e.sqlite_errorcode = sqlite3.SQLITE_ERROR
        self._sqlite_error_on_insert(e)
        with self.assertRaises(sqlite3.OperationalError):
            self.run_cli()

    def test_runs_path_that_is_a_file_is_one_line_exit_2(self):
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv")))
        self.runs.write_text("not a folder", encoding="utf-8")
        self.assert_exit2_one_line("cannot make the run folder")

    def test_too_many_columns_for_sqlite_is_one_line_exit_2(self):
        cols = [f"c{i}" for i in range(2100)]
        self.write("in.csv", ",".join("1" for _ in cols) + "\n")
        self.write_config(one_table(src("in.csv", header=False), cols=cols))
        self.assert_exit2_one_line("SQLite cannot make raw_t1 with 2100 columns")

    def test_row_numbers_across_several_files_without_header(self):
        self.write("p1.csv", "1,1\n2,2\n3,3\n")
        self.write("p2.csv", "4,4\n5,5\n")
        self.write_config(one_table(src("p*.csv", header=False)))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.query("select _file, _row, a from raw_t1 order by _file, _row"),
                         [("p1.csv", 1, "1"), ("p1.csv", 2, "2"), ("p1.csv", 3, "3"),
                          ("p2.csv", 1, "4"), ("p2.csv", 2, "5")])

    def test_utf8_byte_order_mark_is_dropped(self):
        for header in (True, False):
            with self.subTest(header=header):
                text = ("a,b\n" if header else "") + "1,2\n"
                (self.folder / "in.csv").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
                self.write_config(one_table(src("in.csv", header=header)))
                code, out, err = self.run_cli()
                self.assertEqual(code, 0, err)
                self.assertEqual(self.query("select a from raw_t1"), [("1",)])

    def test_byte_order_mark_in_a_zip_member_is_dropped(self):
        self.write_zip("in.zip", {"m.csv": "\ufeff1,2\n"})
        self.write_config(one_table(src("in.zip", header=False)))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select a from raw_t1"), [("1",)])

    def test_one_column_blank_lines_are_empty_values(self):
        # at the end and in the middle alike; two or more columns keep the old rule
        self.write("in.csv", "a\n1\n\n2\n\n")
        self.write_config(one_table(src("in.csv"), cols=("a",)))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        t = self.report()["tables"]["t1"]
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (4, 4, 0))
        self.assertEqual(self.query("select _row, a from raw_t1 order by _row"),
                         [(2, "1"), (3, ""), (4, "2"), (5, "")])

    def test_one_column_without_final_blank_line(self):
        self.write("in.csv", "1\n2\n")
        self.write_config(one_table(src("in.csv", header=False), cols=("a",)))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select _row, a from raw_t1 order by _row"), [(1, "1"), (2, "2")])


class HeaderSkip(Case):
    """header "skip": line 1 of each file is passed over without reading its names."""

    def load_checks(self):
        return {c["name"]: c["status"] for c in self.report()["checks"]}

    def assert_loaded(self, read, loaded, bad):
        t = self.report()["tables"]["t1"]
        self.assertEqual((t["rows_read"], t["rows_loaded"], t["rows_bad"]), (read, loaded, bad))
        self.assertEqual(set(self.load_checks().values()), {"pass"}, self.load_checks())

    def test_free_text_header_loads_only_data_rows(self):
        self.write("in.csv", "Provider Name (Legal),Code #\r\n1,x\r\n2,y\r\n")
        self.write_config(one_table(src("in.csv", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assert_loaded(2, 2, 0)
        self.assertEqual(self.query("select _row, a, b from raw_t1 order by _row"), [(2, "1", "x"), (3, "2", "y")])

    def test_header_with_other_field_count_is_not_a_bad_row(self):
        self.write("in.csv", "only one name\n1,2\n")
        self.write_config(one_table(src("in.csv", header="skip")))
        self.assertEqual(self.run_cli()[0], 0)
        self.assert_loaded(1, 1, 0)

    def test_header_matching_the_config_is_skipped_too(self):
        self.write("in.csv", "a,b\n1,2\n")
        self.write_config(one_table(src("in.csv", header="skip")))
        self.assertEqual(self.run_cli()[0], 0)
        self.assert_loaded(1, 1, 0)
        self.assertEqual(self.query("select _row, a from raw_t1"), [(2, "1")])

    def assert_header_refused(self, text):
        self.write("in.csv", text)
        self.write_config(one_table(src("in.csv", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("in.csv runs past line 1", err)

    def test_quoted_header_spanning_two_lines_is_refused(self):
        self.assert_header_refused('"Name\nof provider",Code\n1,2\n')

    def test_stray_quote_in_header_is_refused_not_silent(self):
        # the unclosed quote would swallow every row (found by the qa-peer check)
        for text in ('"H 1,H 2\n1,2\n3,4\n5,6\n', '"H 1,H 2\n1,2\n3,"x"\n5,6\n', '"H 1,H 2\n', '"H 1,H 2\r\n'):
            with self.subTest(text=text):
                self.assert_header_refused(text)

    def test_quoted_header_spanning_two_lines_with_cr_only_line_ends_is_refused(self):
        # old Mac line ends: a lone \r is the line break. The last text is caught only by
        # the check for a \r inside a value (found by the 018 qa-peer).
        for text in ('"Name\rof provider",Code\r1,2\r', '"H 1,H 2\r1,2\r3,4\r', '"H 1,H 2\r'):
            with self.subTest(text=text):
                self.assert_header_refused(text)

    def test_header_past_line_1_in_a_zip_member_is_refused(self):
        self.write_zip("in.zip", {"data.csv": '"Name\nof provider",Code\n1,2\n'})
        self.write_config(one_table(src("in.zip", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("in.zip:data.csv runs past line 1", err)

    def test_bad_header_in_the_second_of_several_files_is_refused(self):
        # the first file is fine; the error names the second
        self.write("p1.csv", "H 1,H 2\n1,1\n2,2\n")
        self.write("p2.csv", '"H 1,H 2\n3,3\n4,4\n')
        self.write_config(one_table(src("p*.csv", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("p2.csv runs past line 1", err)
        self.assertNotIn("p1.csv", err)

    def test_stray_quote_in_header_with_no_line_break_loads_nothing(self):
        # nothing follows the header, so no rows can be lost
        self.write("in.csv", '"H 1,H 2')
        self.write_config(one_table(src("in.csv", header="skip")))
        self.assertEqual(self.run_cli()[0], 0)
        self.assert_loaded(0, 0, 0)

    def test_several_files_each_skip_line_1(self):
        self.write("p1.csv", "H 1,H 2\n1,1\n2,2\n")
        self.write("p2.csv", "Other (header),x\n3,3\n")
        self.write_config(one_table(src("p*.csv", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assert_loaded(3, 3, 0)
        self.assertEqual(self.query("select _file, _row, a from raw_t1 order by _file, _row"),
                         [("p1.csv", 2, "1"), ("p1.csv", 3, "2"), ("p2.csv", 2, "3")])

    def test_zip_member(self):
        self.write_zip("in.zip", {"m.csv": "Col A,Col B\r\n1,2\r\n3,4\r\n"})
        self.write_config(one_table(src("in.zip", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assert_loaded(2, 2, 0)
        self.assertEqual(self.query("select _row, a from raw_t1 order by _row"), [(2, "1"), (3, "3")])

    def test_file_with_only_a_header(self):
        for text in ("Col A,Col B\n", "Col A,Col B"):
            with self.subTest(text=text):
                self.write("in.csv", text)
                self.write_config(one_table(src("in.csv", header="skip")))
                code, out, err = self.run_cli()
                self.assertEqual(code, 0, err)
                self.assert_loaded(0, 0, 0)

    def test_empty_file(self):
        self.write("in.csv", "")
        self.write_config(one_table(src("in.csv", header="skip")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assert_loaded(0, 0, 0)

    def test_bad_rows_after_the_header_keep_their_line_numbers(self):
        self.write("in.csv", "Free text\n1,2\n3\n4,5\n")
        self.write_config(one_table(src("in.csv", header="skip")))
        self.assertEqual(self.run_cli()[0], 1)
        self.assertEqual(self.query("select _row from badrows_t1"), [(3,)])


class LoadGaps(Case):
    """Chunk 027: the load gaps left from 006."""

    def assert_exit2_one_line(self, expect):
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertNotIn("Traceback", err)
        self.assertIn(expect, err)
        return err

    def failed_checks(self):
        return [(c["name"], c["count"]) for c in self.report()["checks"] if c["status"] == "fail"]

    def write_bytes(self, rel, data):
        (self.folder / rel).write_bytes(data)

    # 1. A stray quote on a last line with no line break after it.

    def test_stray_quote_on_a_last_line_with_no_line_break_fails_the_lines_check(self):
        self.write("in.csv", 'a,b\n1,x\n2,"y')
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 1, err)
        self.assertEqual(self.failed_checks(), [("t1: lines in the files = rows read", 1)])

    def test_same_in_a_zip_member_and_with_crlf_before_it(self):
        self.write_zip("in.zip", {"m.csv": 'a,b\r\n1,x\r\n2,"y'})
        self.write_config(one_table(src("in.zip")))
        self.assertEqual(self.run_cli()[0], 1)
        self.assertEqual(self.failed_checks(), [("t1: lines in the files = rows read", 1)])

    def test_last_line_with_no_line_break_and_closed_quotes_passes(self):
        for text in ('a,b\n1,x\n2,y', 'a,b\n1,x\n2,"y"', 'a,b\n1,x\n2,x"y', 'a,b\n1,x\n2,"a""b"'):
            with self.subTest(text=text):
                self.write("in.csv", text)
                self.write_config(one_table(src("in.csv")))
                code, out, err = self.run_cli()
                self.assertEqual(code, 0, err)
                self.assertEqual(self.report()["tables"]["t1"]["rows_loaded"], 2)

    def test_quoting_false_keeps_a_last_line_quote_as_text(self):
        self.write("in.csv", 'a,b\n1,x\n2,"y')
        self.write_config(one_table(src("in.csv", quoting=False)))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select b from raw_t1 order by _row"), [("x",), ('"y',)])

    # 2. A parse error names the line the bad record starts on.

    def test_parse_error_names_where_the_bad_record_starts(self):
        from data_prepper import load

        old = load.FIELD_LIMIT
        load.FIELD_LIMIT = 1000
        self.addCleanup(setattr, load, "FIELD_LIMIT", old)
        self.write("in.csv", 'a,b\n1,2\n3,"x\n' + "4,4\n" * 600)
        self.write_config(one_table(src("in.csv")))
        err = self.assert_exit2_one_line("cannot parse the record that starts on line 3 (stopped near line ")
        stopped = int(err.split("stopped near line ")[1].split(")")[0])
        self.assertGreater(stopped, 200)  # the limit is hit far below the quote

    # 3. A bad byte is placed by line and by offset in the file.

    def test_bad_encoding_gives_line_and_file_offset(self):
        self.write_bytes("in.csv", b"a,b\n1,2\n3,\xff\n")
        self.write_config(one_table(src("in.csv")))
        self.assert_exit2_one_line("in.csv is not valid utf-8 on line 3 (byte offset 10 in the file)")

    def test_bad_byte_far_into_the_file(self):
        # past the first block the text reader decodes, where the old offset was wrong
        self.write_bytes("in.csv", b"a,b\n" + b"1,2\n" * 5000 + b"3,\xe9t\xc3\n")
        self.write_config(one_table(src("in.csv")))
        self.assert_exit2_one_line("on line 5002 (byte offset 20,006 in the file)")

    def test_bad_byte_in_a_zip_member(self):
        self.write_zip("in.zip", {"m.csv": b"a,b\n1,2\n\xff,3\n"})
        self.write_config(one_table(src("in.zip")))
        self.assert_exit2_one_line("in.zip:m.csv is not valid utf-8 on line 3 (byte offset 8 in the file)")

    def test_bad_byte_after_a_good_multibyte_character_on_an_earlier_line(self):
        self.write_bytes("in.csv", "a,b\ncaf\u00e9,2\n".encode() + b"\x80,3\n")
        self.write_config(one_table(src("in.csv")))
        self.assert_exit2_one_line("on line 3 (byte offset 12 in the file)")

    def test_file_that_ends_partway_through_a_character(self):
        self.write_bytes("in.csv", b"a,b\n1,\xe2\x82")
        self.write_config(one_table(src("in.csv")))
        self.assert_exit2_one_line("on line 2 (byte offset 6 in the file)")

    def test_same_with_a_line_break_before_the_end(self):
        self.write_bytes("in.csv", b"a,b\n12345,\xf0\x9f\x98")
        self.write_config(one_table(src("in.csv")))
        self.assert_exit2_one_line("on line 2 (byte offset 10 in the file)")

    def test_utf8_sig_encoding_also_gives_the_position(self):
        self.write_bytes("in.csv", b"a,b\n1,\xff\n")
        self.write_config(one_table(src("in.csv", encoding="utf-8-sig")))
        self.assert_exit2_one_line("is not valid utf-8-sig on line 2 (byte offset 6 in the file)")

    # 4. An empty file where the config says there is a header.

    def test_empty_file_with_a_header_says_it_is_empty(self):
        self.write("in.csv", "")
        self.write_config(one_table(src("in.csv")))
        err = self.assert_exit2_one_line("in.csv is empty, but the config says it starts with a header")
        self.assertNotIn("None", err)

    # 5. The field limit is raised only while a file loads.

    def test_field_limit_is_put_back_after_loading(self):
        import csv

        before = csv.field_size_limit()
        self.addCleanup(csv.field_size_limit, before)
        csv.field_size_limit(1000)
        self.write("in.csv", "a,b\n1," + "x" * 5000 + "\n")  # longer than the process's limit
        self.write_config(one_table(src("in.csv")))
        code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.query("select length(b) from raw_t1"), [(5000,)])
        self.assertEqual(csv.field_size_limit(), 1000)

    def test_field_limit_is_put_back_after_a_failed_load(self):
        import csv

        before = csv.field_size_limit()
        self.addCleanup(csv.field_size_limit, before)
        csv.field_size_limit(1000)
        self.write_bytes("in.csv", b"a,b\n\xff,1\n")
        self.write_config(one_table(src("in.csv")))
        self.assertEqual(self.run_cli()[0], 2)
        self.assertEqual(csv.field_size_limit(), 1000)

    def test_importing_load_leaves_the_field_limit_alone(self):
        import csv
        import importlib

        from data_prepper import load

        before = csv.field_size_limit()
        self.addCleanup(csv.field_size_limit, before)
        csv.field_size_limit(1000)
        importlib.reload(load)
        self.assertEqual(csv.field_size_limit(), 1000)

    # 6. A UTF-8 byte order mark in a file declared as another encoding.

    def test_utf8_bom_with_another_encoding_is_refused(self):
        for enc in ("cp1252", "latin-1"):
            with self.subTest(enc=enc):
                self.write_bytes("in.csv", b"\xef\xbb\xbfa,b\n1,2\n")
                self.write_config(one_table(src("in.csv", encoding=enc)))
                self.assert_exit2_one_line(f"in.csv starts with a UTF-8 byte order mark, but source.encoding is '{enc}'")

    def test_utf8_bom_with_another_encoding_in_a_zip_member_and_no_header(self):
        self.write_zip("in.zip", {"m.csv": b"\xef\xbb\xbf1,2\n"})
        self.write_config(one_table(src("in.zip", header=False, encoding="cp1252")))
        self.assert_exit2_one_line("byte order mark")

    def test_cp1252_file_with_no_bom_still_loads(self):
        self.write_bytes("in.csv", b"a,b\ncaf\xe9,2\n")
        self.write_config(one_table(src("in.csv", encoding="cp1252")))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select a from raw_t1"), [("caf\u00e9",)])


class SelfTest(Case):
    def test_selftest_passes(self):
        import contextlib, io
        from data_prepper import selftest

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = selftest.main()
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("PASS load", out.getvalue())


if __name__ == "__main__":
    unittest.main()
