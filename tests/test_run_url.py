"""run --url: download into <data home>/<dataset>/<yyyy-mm>/, then run. Local test server only."""

import http.server
import json
import threading
import urllib.request
from unittest import mock

from helpers import Case, config, src
from test_download import Handler

from data_prepper import download, run as run_mod

CSV = b"a,b\r\n1,x\r\n2,y\r\n3,z\r\n"


class RunUrl(Case):
    def setUp(self):
        super().setUp()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.routes = {"/files/data.csv": {"body": CSV, "last_modified": "Tue, 14 Jul 2026 13:43:29 GMT"}}
        self.server.seen = []
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        p = mock.patch.object(download, "OPENER", no_proxy)
        p.start()
        self.addCleanup(p.stop)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/files/data.csv"
        self.home = self.root / "home"
        self.write_config(config({"t1": {"source": src("data.csv"), "columns": {"a": {"type": "integer"}, "b": {"type": "text"}}}}))

    def url_run(self, *extra):
        return self.run_cli("--url", self.url, "--data-home", str(self.home), *extra)

    def gets(self):
        return [p for m, p in self.server.seen if m == "GET"]

    def test_downloads_into_the_month_folder_and_runs_all_stages(self):
        code, out, err = self.url_run("--month", "2026-01")
        self.assertEqual(code, 0, err)
        month = self.home / "t" / "2026-01"
        self.assertEqual((month / "data.csv").read_bytes(), CSV)
        rec = json.loads((month / "download.json").read_text(encoding="utf-8"))
        self.assertEqual((rec["url"], rec["bytes"]), (self.url, len(CSV)))
        self.assertEqual(sorted(p.name for p in (self.latest_run() / "reports").iterdir()),
                         ["01-load.json", "02-clean.json", "03-model.json", "04-merge.json", "05-summarize.json"])
        load = self.report()
        self.assertEqual(load["tables"]["t1"]["rows_loaded"], 3)
        self.assertIn("download: ", out)
        self.assertIn("downloaded", out)

    def test_default_month_is_this_month_on_the_local_clock(self):
        with mock.patch.object(run_mod, "this_month", return_value="2031-07"):
            code, _, err = self.url_run()
        self.assertEqual(code, 0, err)
        self.assertTrue((self.home / "t" / "2031-07" / "data.csv").is_file())

    def test_this_month_is_yyyy_mm(self):
        self.assertRegex(run_mod.this_month(), r"^[0-9]{4}-(0[1-9]|1[0-2])$")

    def test_bad_arguments_stop_with_one_line(self):
        cases = [
            ("--month", "2026-01"),  # --month without --url
            ("--data-home", str(self.home)),  # --data-home without --url
            ("--url", self.url, "--data-root", str(self.folder)),
            ("--url", self.url, "--month", "2026-13"),
            ("--url", self.url, "--month", "26-01"),
            ("--url", self.url, "--month", "2026-1"),
            ("--url", self.url, "--month", "2026-00"),
        ]
        for args in cases:
            with self.subTest(args=args):
                code, out, err = self.run_cli(*args)
                self.assertEqual(code, 2)
                self.assertEqual(len(err.strip().splitlines()), 1, err)
                self.assertTrue(err.startswith("error: "), err)
        self.assertEqual(self.server.seen, [])
        self.assertFalse(self.home.exists())
        self.assertFalse(self.runs.exists())

    def test_bad_config_stops_before_any_request(self):
        self.write_config('{"dataset": "t", "tables": ')
        code, _, err = self.url_run("--month", "2026-01")
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertEqual(self.server.seen, [])
        self.assertFalse(self.home.exists())

    def test_failed_download_stops_before_the_run_folder(self):
        for route in ({"body": CSV, "cut": 5}, {"body": CSV, "status": 500}):
            with self.subTest(route=route):
                self.server.routes["/files/data.csv"] = route
                code, out, err = self.url_run("--month", "2026-02")
                self.assertEqual(code, 2)
                self.assertEqual(len(err.strip().splitlines()), 1, err)
                self.assertTrue(err.startswith("error: download: "), err)
                self.assertFalse(self.runs.exists())
                month = self.home / "t" / "2026-02"
                self.assertFalse((month / "data.csv").exists())

    def test_part_file_is_never_read(self):
        # A cut-off download leaves data.csv.part; a later --data-root run on that folder finds no data.csv.
        self.server.routes["/files/data.csv"] = {"body": CSV, "cut": 10}
        self.url_run("--month", "2026-03")
        month = self.home / "t" / "2026-03"
        self.assertEqual(sorted(p.name for p in month.iterdir()), ["data.csv.part"])
        code, _, err = self.run_cli("--data-root", str(month))
        self.assertEqual(code, 2)
        self.assertIn("data.csv", err)

    def test_same_command_twice_downloads_once_and_reads_the_same_file(self):
        code, _, err = self.url_run("--month", "2026-01")
        self.assertEqual(code, 0, err)
        first = self.report()["tables"]["t1"]["files"]
        self.server.seen.clear()
        code, out, err = self.url_run("--month", "2026-01")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.gets(), [])
        self.assertIn("reused", out)
        second = self.report()["tables"]["t1"]["files"]
        self.assertEqual([f["sha256"] for f in first], [f["sha256"] for f in second])
        self.assertEqual(len(list((self.runs / "t").iterdir())), 2)

    def test_changed_file_on_the_server_stops_and_keeps_the_old_one(self):
        self.url_run("--month", "2026-01")
        month = self.home / "t" / "2026-01"
        before = {p.name: p.read_bytes() for p in month.iterdir()}
        self.server.routes["/files/data.csv"] = {"body": CSV + b"4,w\r\n", "last_modified": "Wed, 15 Jul 2026 13:43:29 GMT"}
        code, _, err = self.url_run("--month", "2026-01")
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertEqual({p.name: p.read_bytes() for p in month.iterdir()}, before)

    def test_other_file_in_the_month_folder_stops_before_any_request(self):
        self.write_config(config({"t1": {"source": src("*.csv"), "columns": {"a": {"type": "integer"}, "b": {"type": "text"}}}}))
        month = self.home / "t" / "2026-05"
        month.mkdir(parents=True)
        (month / "x.csv").write_bytes(b"a,b\r\n9,hand placed\r\n")
        code, _, err = self.url_run("--month", "2026-05")
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("x.csv", err)
        self.assertEqual(self.server.seen, [])
        self.assertEqual(sorted(p.name for p in month.iterdir()), ["x.csv"])
        self.assertFalse(self.runs.exists())

    def test_part_from_another_link_stops_after_the_download(self):
        self.write_config(config({"t1": {"source": src("*"), "columns": {"a": {"type": "integer"}, "b": {"type": "text"}}}}))
        month = self.home / "t" / "2026-06"
        month.mkdir(parents=True)
        (month / "other.csv.part").write_bytes(b"a,b\r\n9,cut")
        code, _, err = self.url_run("--month", "2026-06")
        self.assertEqual(code, 2)
        self.assertIn("other.csv.part", err)
        self.assertFalse(self.runs.exists())
        self.assertEqual((month / "other.csv.part").read_bytes(), b"a,b\r\n9,cut")

    def _table(self, path):
        return config({"t1": {"source": src(path), "columns": {"a": {"type": "integer"}, "b": {"type": "text"}}}})

    def test_path_outside_the_month_folder_stops_before_the_run(self):
        old = self.home / "t" / "2025-12"
        old.mkdir(parents=True)
        (old / "old.csv").write_bytes(b"a,b\r\n8,old\r\n")
        for path in ("../2025-12/*.csv", str(old / "old.csv"), "../2025-12/old.csv"):
            with self.subTest(path=path):
                self.write_config(self._table(path))
                code, _, err = self.url_run("--month", "2026-01")
                self.assertEqual(code, 2)
                self.assertEqual(len(err.strip().splitlines()), 1, err)
                self.assertIn("would read", err)
                self.assertFalse(self.runs.exists())

    def test_same_file_named_another_way_stops_before_the_run(self):
        for path in ("DATA.CSV", "data.csv.", "data.csv "):
            with self.subTest(path=path):
                self.write_config(self._table(path))
                code, _, err = self.url_run("--month", "2026-01")
                self.assertEqual(code, 2)
                self.assertIn("would read", err)
                self.assertFalse(self.runs.exists())

    def test_pattern_that_also_matches_download_json_stops_before_the_run(self):
        for header in (True, False):
            with self.subTest(header=header):
                self.write_config(config({"t1": {"source": src("*", header=header),
                                                 "columns": {"a": {"type": "text"}, "b": {"type": "text"}}}}))
                code, _, err = self.url_run("--month", "2026-01")
                self.assertEqual(code, 2)
                self.assertIn("download.json", err)
                self.assertFalse(self.runs.exists())

    def test_file_swapped_in_after_the_checks_stops_after_load(self):
        # A file that appears between the folder checks and load: load reads it, the SHA-256 check stops the run.
        from data_prepper import load

        real = load.find_files
        calls = []

        def find(table, root):
            calls.append(root)
            found = real(table, root)
            if len(calls) == 2:  # the load stage's own call
                other = self.root / "other.csv"
                other.write_bytes(b"a,b\r\n7,swapped\r\n")
                return [(other, None)]
            return found

        with mock.patch.object(load, "find_files", side_effect=find):
            code, _, err = self.url_run("--month", "2026-01")
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("not the downloaded data.csv", err)
        rep = self.report()
        self.assertIn("not the downloaded", rep["error"])
        self.assertEqual(sorted(p.name for p in (self.latest_run() / "reports").iterdir()), ["01-load.json"])

    def test_month_with_a_final_line_break_stops(self):
        code, _, err = self.url_run("--month", "2026-01\n")
        self.assertEqual(code, 2)
        self.assertIn("expected yyyy-mm", err)
        self.assertEqual(self.server.seen, [])

    def test_empty_data_home_stops(self):
        code, _, err = self.run_cli("--url", self.url, "--data-home", "", "--month", "2026-01")
        self.assertEqual(code, 2)
        self.assertIn("--data-home is empty", err)
        self.assertEqual(self.server.seen, [])

    def test_relative_data_home_is_shown_as_an_absolute_path(self):
        import os

        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        code, out, err = self.run_cli("--url", self.url, "--data-home", "rel", "--month", "2026-01")
        self.assertEqual(code, 0, err)
        self.assertIn(str((self.root / "rel" / "t" / "2026-01" / "data.csv").absolute()), out)

    def test_data_root_still_works_without_url(self):
        self.write("data.csv", CSV.decode())
        code, _, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.server.seen, [])
