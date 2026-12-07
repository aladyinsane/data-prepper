"""The download step, against a local test server on 127.0.0.1. No internet."""

import hashlib
import http.server
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from data_prepper import download
from data_prepper.config import ConfigError

DATA = b"a,b\n1,2\n" * 1000
LAST_MODIFIED = "Tue, 14 Jul 2026 13:43:29 GMT"


class Handler(http.server.BaseHTTPRequestHandler):
    """Serves the routes in server.routes. Each route is a dict:
    body, status (200), last_modified, no_length, cut (bytes to send before closing), location."""

    def log_message(self, *args):
        pass

    def _answer(self, head):
        self.server.seen.append((self.command, self.path))
        route = self.server.routes.get(self.path)
        if route is None:
            self.send_error(404)
            return
        if "location" in route:
            self.send_response(302)
            self.send_header("Location", route["location"])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        status = route.get("status", 200)
        if status != 200:
            self.send_error(status)
            return
        body = route["body"]
        self.send_response(200 if head else route.get("get_status", 200))
        if not head and "get_length" in route:  # a GET that says something else than the HEAD did
            self.send_header("Content-Length", route["get_length"])
        elif not route.get("no_length"):
            self.send_header("Content-Length", str(len(body)))
        if route.get("last_modified"):
            self.send_header("Last-Modified", route["last_modified"])
        self.end_headers()
        if head:
            return
        if "cut" in route:
            self.wfile.write(body[: route["cut"]])
            self.wfile.flush()
            self.close_connection = True
            return
        self.wfile.write(body)

    def do_HEAD(self):
        self._answer(True)

    def do_GET(self):
        self._answer(False)


class Download(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.routes = {}
        self.server.seen = []
        t = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        # Never go through a proxy, even if the machine has one set.
        no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        p = mock.patch.object(download, "OPENER", no_proxy)
        p.start()
        self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "nppes" / "2026-11"
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def serve(self, path, **route):
        route.setdefault("body", DATA)
        self.server.routes[path] = route
        return self.base + path

    def gets(self):
        return [p for m, p in self.server.seen if m == "GET"]

    def files(self):
        if not self.folder.exists():
            return {}
        return {p.name: p.read_bytes() for p in self.folder.iterdir()}

    def stops(self, url):
        with self.assertRaises(ConfigError) as cm:  # a ConfigError is exit 2 with one line
            download.fetch(url, self.folder)
        msg = str(cm.exception)
        self.assertIsInstance(cm.exception, download.DownloadError)
        self.assertNotIn("\n", msg)
        self.assertTrue(msg.startswith("download: "), msg)
        return msg

    # --- a good download

    def test_downloads_the_file_unchanged_with_a_record(self):
        url = self.serve("/files/data.zip", last_modified=LAST_MODIFIED)
        path, rec, downloaded = download.fetch(url, self.folder)
        self.assertTrue(downloaded)
        self.assertEqual(path, self.folder / "data.zip")
        self.assertEqual(path.read_bytes(), DATA)
        on_disk = json.loads((self.folder / "download.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk, rec)
        self.assertEqual(set(rec), {"url", "final_url", "downloaded", "file", "bytes", "sha256", "last_modified"})
        self.assertEqual(rec["url"], url)
        self.assertEqual(rec["final_url"], url)
        self.assertEqual(rec["file"], "data.zip")
        self.assertEqual(rec["last_modified"], LAST_MODIFIED)
        self.assertRegex(rec["downloaded"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(sorted(self.files()), ["data.zip", "download.json"])  # no .part left

    def test_bytes_equal_content_length_and_sha256_checked_a_second_way(self):
        url = self.serve("/data.zip")
        path, rec, _ = download.fetch(url, self.folder)
        head = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            urllib.request.Request(url, method="HEAD"))
        self.assertEqual(rec["bytes"], int(head.headers["Content-Length"]))
        self.assertEqual(rec["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertIsNone(rec["last_modified"])  # the server sent none

    def test_redirect_is_followed_and_the_final_url_recorded(self):
        final = self.serve("/real/HOSP10FY2023.ZIP")
        url = self.serve("/latest", location=final)
        path, rec, _ = download.fetch(url, self.folder)
        self.assertEqual(path.name, "HOSP10FY2023.ZIP")
        self.assertEqual((rec["url"], rec["final_url"]), (url, final))
        self.assertEqual(path.read_bytes(), DATA)

    def test_name_is_url_decoded(self):
        url = self.serve("/my%20file.csv")
        path, _, _ = download.fetch(url, self.folder)
        self.assertEqual(path.name, "my file.csv")

    # --- the same link again

    def test_same_link_again_downloads_nothing(self):
        url = self.serve("/data.zip", last_modified=LAST_MODIFIED)
        path, rec, _ = download.fetch(url, self.folder)
        before = self.files()
        mtimes = {p.name: p.stat().st_mtime_ns for p in self.folder.iterdir()}
        self.server.seen.clear()
        path2, rec2, downloaded = download.fetch(url, self.folder)
        self.assertFalse(downloaded)
        self.assertEqual((path2, rec2), (path, rec))
        self.assertEqual(self.gets(), [])
        self.assertEqual(self.files(), before)
        self.assertEqual({p.name: p.stat().st_mtime_ns for p in self.folder.iterdir()}, mtimes)

    # --- a different file under the same name

    def _changed(self, **route):
        url = self.serve("/data.zip", last_modified=LAST_MODIFIED)
        download.fetch(url, self.folder)
        before = self.files()
        self.serve("/data.zip", **route)
        self.server.seen.clear()
        msg = self.stops(url)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.gets(), [])
        return msg

    def test_new_bytes_under_the_same_name_stop(self):
        msg = self._changed(body=DATA + b"3,4\n", last_modified=LAST_MODIFIED)
        self.assertIn("has changed", msg)

    def test_new_last_modified_under_the_same_name_stops(self):
        self._changed(body=DATA, last_modified="Wed, 15 Jul 2026 13:43:29 GMT")

    def test_local_file_changed_since_its_record_stops(self):
        url = self.serve("/data.zip", last_modified=LAST_MODIFIED)
        path, _, _ = download.fetch(url, self.folder)
        path.write_bytes(DATA.replace(b"1", b"9"))  # same size, other bytes
        before = self.files()
        msg = self.stops(url)
        self.assertIn("SHA-256", msg)
        self.assertEqual(self.files(), before)

    def test_another_link_to_the_same_name_stops(self):
        url = self.serve("/a/data.zip")
        download.fetch(url, self.folder)
        before = self.files()
        self.stops(self.serve("/b/data.zip"))
        self.assertEqual(self.files(), before)

    def test_file_there_with_no_record_stops(self):
        self.folder.mkdir(parents=True)
        (self.folder / "data.zip").write_bytes(b"hand downloaded")
        msg = self.stops(self.serve("/data.zip"))
        self.assertIn("no download.json", msg)
        self.assertEqual(self.files(), {"data.zip": b"hand downloaded"})
        self.assertEqual(self.gets(), [])

    def test_record_for_another_file_stops(self):
        download.fetch(self.serve("/first.zip"), self.folder)
        before = self.files()
        self.stops(self.serve("/second.zip"))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.gets(), ["/first.zip"])

    # --- failures leave only a .part, or nothing

    def test_cut_off_download_leaves_only_a_part_file(self):
        msg = self.stops(self.serve("/data.zip", cut=1000))
        self.assertEqual(sorted(self.files()), ["data.zip.part"])
        self.assertIn("1,000", msg)  # bytes that arrived, from either the read error or the size check

    def test_leftover_part_is_replaced_by_the_next_good_download(self):
        url = self.serve("/data.zip", cut=1000)
        self.stops(url)
        self.serve("/data.zip")
        path, _, _ = download.fetch(url, self.folder)
        self.assertEqual(path.read_bytes(), DATA)
        self.assertEqual(sorted(self.files()), ["data.zip", "download.json"])

    def test_server_errors_stop_and_leave_nothing(self):
        for status in (404, 500):
            with self.subTest(status=status):
                msg = self.stops(self.serve("/data.zip", status=status))
                self.assertIn(f"HTTP {status}", msg)
                self.assertEqual(self.files(), {})

    def test_unknown_path_is_404(self):
        self.stops(self.base + "/nothing-here.zip")
        self.assertEqual(self.files(), {})

    def test_server_that_is_not_there_stops(self):
        self.server.shutdown()
        self.server.server_close()
        self.stops(self.base + "/data.zip")
        self.assertEqual(self.files(), {})

    # --- stops before any file is written

    def test_no_content_length_stops_before_writing(self):
        msg = self.stops(self.serve("/data.zip", no_length=True))
        self.assertIn("Content-Length", msg)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.gets(), [])

    def test_only_http_and_https(self):
        for url in ("file:///C:/data/x.zip", "ftp://127.0.0.1/x.zip", "C:\\data\\x.zip", "x.zip"):
            with self.subTest(url=url):
                self.stops(url)
                self.assertFalse(self.folder.exists())
        self.assertEqual(self.server.seen, [])

    def test_too_little_free_disk_stops_before_writing(self):
        url = self.serve("/data.zip")
        with mock.patch.object(download, "_free_bytes", return_value=len(DATA) - 1):
            msg = self.stops(url)
        self.assertIn("free", msg)
        self.assertEqual(self.files(), {})
        self.assertEqual(self.gets(), [])

    def test_exactly_enough_free_disk_is_enough(self):
        url = self.serve("/data.zip")
        with mock.patch.object(download, "_free_bytes", return_value=len(DATA)):
            path, _, _ = download.fetch(url, self.folder)
        self.assertEqual(path.read_bytes(), DATA)

    def test_link_with_no_file_name_stops(self):
        for path in ("/", "/files/"):
            with self.subTest(path=path):
                self.stops(self.serve(path))
                self.assertFalse(self.folder.exists())

    def test_name_that_would_leave_the_folder_or_clash_stops(self):
        for path in ("/a%2F..%2Fb.zip", "/..%5Cx.zip", "/download.json", "/x.zip.part", "/a%3Ab.zip"):
            with self.subTest(path=path):
                self.stops(self.serve(path))
                self.assertFalse(self.folder.exists())

    def test_windows_device_names_stop(self):
        for path in ("/CON", "/nul.zip", "/COM1.txt", "/lpt9", "/Aux.csv"):
            with self.subTest(path=path):
                self.stops(self.serve(path))
                self.assertFalse(self.folder.exists())

    def test_bad_content_length_on_the_get_stops_with_one_line(self):
        for value in ("²", "12x", ""):
            with self.subTest(value=value):
                self.stops(self.serve("/data.zip", get_length=value))
                self.assertFalse((self.folder / "data.zip").exists())

    def test_get_with_another_size_than_the_head_stops(self):
        msg = self.stops(self.serve("/data.zip", get_length=str(len(DATA) + 1)))
        self.assertIn("try again", msg)
        self.assertEqual(self.files(), {})

    def test_get_that_is_not_200_stops(self):
        msg = self.stops(self.serve("/data.zip", get_status=206))
        self.assertIn("206", msg)
        self.assertEqual(self.files(), {})

    def test_folder_that_is_a_file_stops(self):
        self.folder.parent.mkdir(parents=True)
        self.folder.write_bytes(b"not a folder")
        self.stops(self.serve("/data.zip"))
        self.assertEqual(self.folder.read_bytes(), b"not a folder")

    def test_record_that_cannot_be_written_leaves_no_finished_file(self):
        self.folder.mkdir(parents=True)
        (self.folder / "download.json.part").mkdir()  # cannot be opened as a file
        msg = self.stops(self.serve("/data.zip"))
        self.assertIn("cannot finish", msg)
        self.assertFalse((self.folder / "data.zip").exists())
        self.assertFalse((self.folder / "download.json").exists())

    def test_file_with_only_a_record_part_names_it(self):
        self.folder.mkdir(parents=True)
        (self.folder / "data.zip").write_bytes(DATA)
        (self.folder / "download.json.part").write_text("{}", encoding="utf-8")
        before = self.files()
        msg = self.stops(self.serve("/data.zip"))
        self.assertIn("download.json.part is there", msg)
        self.assertEqual(self.files(), before)

    def test_record_rename_failing_puts_the_file_back_to_part(self):
        url = self.serve("/data.zip")
        real = download.os.rename

        def rename(src, dst):
            if Path(dst).name == "download.json":
                raise PermissionError("made-up failure")
            return real(src, dst)

        with mock.patch.object(download.os, "rename", side_effect=rename):
            self.stops(url)
        self.assertEqual(sorted(self.files()), ["data.zip.part", "download.json.part"])
        path, _, downloaded = download.fetch(url, self.folder)  # the next run starts over and works
        self.assertTrue(downloaded)
        self.assertEqual(path.read_bytes(), DATA)

    # --- standard library only

    def test_imports_only_the_standard_library(self):
        import ast
        import sys

        tree = ast.parse(Path(download.__file__).read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names.add(node.module.split(".")[0])
        self.assertTrue(names)
        self.assertEqual(names - set(sys.stdlib_module_names), set())


if __name__ == "__main__":
    unittest.main()
