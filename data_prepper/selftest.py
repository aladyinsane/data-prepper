"""selftest: build small made-up datasets, run every stage, compare to known answers.

Needs no data files, so it is the check to run on the remote desktop.
Three datasets: one with rows of the wrong field count (the run stops after load,
on purpose), one for the clean stage (stops after clean, on purpose), and one for
the model stage, which runs every stage to the end. The merge stage has two more
datasets of its own; the one that passes also carries the summarize stage.
"""

import contextlib
import csv
import hashlib
import http.server
import io
import json
import sqlite3
import sys
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from . import download, run as run_mod

CLINICS = 20
VISITS = 300
BAD_VISITS = (7, 150, 299)  # 1-based line numbers: too few, too many, empty-ish


def make_dataset(folder):
    """Write dataset.json and input files under folder. Returns known answers."""
    folder = Path(folder)
    (folder / "input").mkdir(parents=True)
    config = {
        "dataset": "selftest",
        "tables": {
            "clinics": {
                # "skip": the header's names cannot match the config, so line 1 is passed over
                "source": {"path": "input/clinics.csv", "delimiter": ",", "header": "skip", "encoding": "utf-8"},
                "columns": {"clinic_id": {"type": "text"}, "county": {"type": "text"}},
                "key": ["clinic_id"],
            },
            "visits": {
                "source": {"path": "input/visits.zip", "member": "visits.csv", "delimiter": ",",
                           "header": False, "encoding": "utf-8"},
                "columns": {"visit_id": {"type": "text"}, "clinic_id": {"type": "text"},
                            "paid_amount": {"type": "number"}},
            },
        },
    }
    (folder / "dataset.json").write_text(json.dumps(config), encoding="utf-8")
    with open(folder / "input" / "clinics.csv", "w", encoding="utf-8", newline="") as f:
        f.write("Clinic ID,County (Name)\r\n")
        for i in range(1, CLINICS + 1):
            f.write(f"C{i:02d},County {i % 4}\r\n")
    lines = []
    for i in range(1, VISITS + 1):
        if i == BAD_VISITS[0]:
            lines.append(f"V{i},C01")  # too few fields
        elif i == BAD_VISITS[1]:
            lines.append(f"V{i},C02,10.5,extra")  # too many
        elif i == BAD_VISITS[2]:
            lines.append("")  # empty line
        else:
            lines.append(f' V{i},C{i % CLINICS + 1:02d},{i}.25')  # leading space must survive
    with zipfile.ZipFile(folder / "input" / "visits.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("visits.csv", "\r\n".join(lines) + "\r\n")
    return {
        "clinics": (CLINICS, CLINICS, 0),
        "visits": (VISITS, VISITS - len(BAD_VISITS), len(BAD_VISITS)),
    }


def check_load(run, code, known, folder):
    """Compare the load report and raw tables to the known answers. Returns a list of problems."""
    problems = []
    report = json.loads((run.reports_dir / "01-load.json").read_text(encoding="utf-8"))
    for name, (read, loaded, bad) in known.items():
        t = report["tables"][name]
        got = (t["rows_read"], t["rows_loaded"], t["rows_bad"])
        if got != (read, loaded, bad):
            problems.append(f"{name}: rows read/loaded/bad {got}, expected {(read, loaded, bad)}")
    zip_sha = hashlib.sha256((Path(folder) / "input" / "visits.zip").read_bytes()).hexdigest()
    if report["tables"]["visits"]["files"][0]["sha256"] != zip_sha:
        problems.append("visits: zip hash does not match")
    con = sqlite3.connect(run.db_path)
    try:
        n_raw = con.execute('select count(*) from "raw_visits"').fetchone()[0]
        n_bad = con.execute('select count(*) from "badrows_visits"').fetchone()[0]
        first = con.execute('select _row, visit_id from "raw_visits" order by _row limit 1').fetchone()
        first_clinic = con.execute('select _row, clinic_id from "raw_clinics" order by _row limit 1').fetchone()
        bad_rows = [r[0] for r in con.execute('select _row from "badrows_visits" order by _row')]
    finally:
        con.close()
    if (n_raw, n_bad) != (VISITS - len(BAD_VISITS), len(BAD_VISITS)):
        problems.append(f"visits: table counts {(n_raw, n_bad)}")
    if first != (1, " V1"):
        problems.append(f"visits: first row {first!r}, expected (1, ' V1') with the space kept")
    if first_clinic != (2, "C01"):
        problems.append(f"clinics: first row {first_clinic!r}, expected (2, 'C01') with the header skipped")
    failed = [c["name"] for c in report["checks"] if c["name"].startswith("clinics:") and c["status"] != "pass"]
    if failed:
        problems.append(f"clinics: load checks failed {failed}")
    if bad_rows != list(BAD_VISITS):
        problems.append(f"visits: bad row line numbers {bad_rows}, expected {list(BAD_VISITS)}")
    # visits has bad rows on purpose, so the run must stop with exit code 1
    if code != 1:
        problems.append(f"exit code {code}, expected 1 (visits has bad rows on purpose)")
    return problems


# The clean dataset. Line numbers: header 1, then one row per line.
CLEAN_FILE = (
    "id,day,amount,n\n"
    "A1,2023-01-05,10.5,2\n"
    " A2 ,2023-01-06, 7 ,3\n"  # spaces around values are removed
    "A3,2023-01-07,abc,1\n"  # bad number
    "A4,2023-13-01,5,1\n"  # bad date
    ",2023-01-08,5,1\n"  # missing required value
    "A6,2023-02-30,12abc,1\n"  # two problems
    "A7,,,\n"  # empty values are null, not a failure
    "A8,2023-01-09,3,1\n"
    "A8,2023-01-09,3,1\n"  # an exact copy: counted, kept
)
CLEAN_KNOWN = {"rows_in": 9, "rows_out": 5, "rows_rejected": 4, "exact_duplicate_rows": 1, "duplicate_keys": 1}


def make_clean_dataset(folder):
    folder = Path(folder)
    folder.mkdir(parents=True)
    config = {
        "dataset": "selftest_clean",
        "tables": {
            "t": {
                "source": {"path": "t.csv", "delimiter": ",", "header": True, "encoding": "utf-8"},
                "columns": {
                    "id": {"type": "text", "required": True},
                    "day": {"type": "date", "format": "%Y-%m-%d"},
                    "amount": {"type": "number"},
                    "n": {"type": "integer"},
                },
                "key": ["id"],
            }
        },
    }
    (folder / "dataset.json").write_text(json.dumps(config), encoding="utf-8")
    (folder / "t.csv").write_text(CLEAN_FILE, encoding="utf-8", newline="")


def check_clean(run, code):
    """Compare the clean report and tables to the known answers. Returns a list of problems."""
    problems = []
    report = json.loads((run.reports_dir / "02-clean.json").read_text(encoding="utf-8"))
    t = report["tables"]["t"]
    for k, want in CLEAN_KNOWN.items():
        if t[k] != want:
            problems.append(f"t: {k} is {t[k]}, expected {want}")
    if sum(t["rejected_by_reason"].values()) != 5:  # the row with two problems counts under both
        problems.append(f"t: rejected_by_reason {t['rejected_by_reason']}")
    con = sqlite3.connect(run.db_path)
    try:
        rows = con.execute('select _row, id, day, amount, n from "clean_t" order by _row').fetchall()
        reasons = [r[0] for r in con.execute('select reason from "reject_t" order by _row')]
    finally:
        con.close()
    if rows[:2] != [(2, "A1", "2023-01-05", 10.5, 2), (3, "A2", "2023-01-06", 7.0, 3)]:
        problems.append(f"t: first clean rows {rows[:2]!r}")
    if reasons != ["amount: not a number", "day: not a date (%Y-%m-%d)", "id: required value is missing",
                   "day: not a date (%Y-%m-%d); amount: not a number"]:
        problems.append(f"t: reject reasons {reasons!r}")
    # the duplicate key is an error check, so the run stops after clean with exit code 1
    if code != 1:
        problems.append(f"exit code {code}, expected 1 (a duplicate key on purpose)")
    return problems


# The model dataset: one table, three rules in order. Check 010 fails (error) on two rows;
# transform 020 would drop them but is skipped; check 030 (warn) still runs.
MODEL_FILE = "id,amount\nM1,10\nM2,-5\nM3,7\nM4,-1\nM5,3\n"
MODEL_RULES = {
    "010_not_negative.sql": "-- kind: check\n-- severity: error\nselect id, amount from m where amount < 0;\n",
    "020_drop_negative.sql": "-- kind: transform\nselect * from m where amount >= 0;\n",
    "030_big_amounts.sql": "-- kind: check\n-- severity: warn\nselect id from m where amount > 5;\n",
}
# A second dataset with the transform first, so it is applied and the check then passes.
MODEL_RULES_REORDERED = ["rules/020_drop_negative.sql", "rules/010_not_negative.sql"]


def make_model_dataset(folder, rule_files, name):
    folder = Path(folder)
    (folder / "rules").mkdir(parents=True)
    for fname, text in MODEL_RULES.items():
        (folder / "rules" / fname).write_text(text, encoding="utf-8")
    config = {
        "dataset": name,
        "tables": {
            "m": {
                "source": {"path": "m.csv", "delimiter": ",", "header": True, "encoding": "utf-8"},
                "columns": {"id": {"type": "text"}, "amount": {"type": "number"}},
                "key": ["id"],
            }
        },
        "model": {"m": rule_files},
    }
    (folder / "dataset.json").write_text(json.dumps(config), encoding="utf-8")
    (folder / "m.csv").write_text(MODEL_FILE, encoding="utf-8", newline="")


def check_model(run, code, expect_code, expect_status, expect_ids, expect_rows):
    """Compare the model report and model_ table to the known answers. Returns a list of problems."""
    problems = []
    report = json.loads((run.reports_dir / "03-model.json").read_text(encoding="utf-8"))
    got = [r["status"] for r in report["rules"]]
    if got != expect_status:
        problems.append(f"rule statuses {got}, expected {expect_status}")
    if report["tables"]["m"] != expect_rows:
        problems.append(f"table counts {report['tables']['m']}, expected {expect_rows}")
    con = sqlite3.connect(run.db_path)
    try:
        ids = [r[0] for r in con.execute('select id from "model_m" order by id')]
        n_clean = con.execute('select count(*) from "clean_m"').fetchone()[0]
    finally:
        con.close()
    if ids != expect_ids:
        problems.append(f"model_m ids {ids}, expected {expect_ids}")
    if n_clean != 5:
        problems.append(f"clean_m has {n_clean} rows, expected 5 (clean must not change)")
    if code != expect_code:
        problems.append(f"exit code {code}, expected {expect_code}")
    return problems


# The merge dataset: visits (left) joined to clinics (right). V4 has a clinic that is not
# in clinics, V5 has no clinic, and C3 is a clinic no visit uses.
MERGE_VISITS = "id,clinic,amt,cost\nV1,C1,10,10.5\nV2,C1,5,4.25\nV3,C2,7,7.5\nV4,C9,1,1.25\nV5,,3,3.5\n"
MERGE_CLINICS = "clinic,county\nC1,North\nC2,South\nC3,East\n"
MERGE_CLINICS_DUP = MERGE_CLINICS + "C1,West\n"  # C1 twice: the join must stop


def make_merge_dataset(folder, name, clinics):
    folder = Path(folder)
    folder.mkdir(parents=True)
    src = {"delimiter": ",", "header": True, "encoding": "utf-8"}
    config = {
        "dataset": name,
        "tables": {
            "visits": {"source": dict(src, path="visits.csv"),
                       "columns": {"id": {"type": "text"}, "clinic": {"type": "text"},
                                   "amt": {"type": "integer"}, "cost": {"type": "number"}}},
            "clinics": {"source": dict(src, path="clinics.csv"),
                        "columns": {"clinic": {"type": "text"}, "county": {"type": "text"}}},
        },
        "merge": [{"left": "visits", "right": "clinics", "on": ["clinic"], "expect": "many_to_one",
                   "columns": ["county"]}],
        "summarize": [{"table": "visits", "group_by": ["county"], "totals": ["amt", "cost"], "name": "amt_by_county"}],
    }
    (folder / "dataset.json").write_text(json.dumps(config), encoding="utf-8")
    (folder / "visits.csv").write_text(MERGE_VISITS, encoding="utf-8", newline="")
    (folder / "clinics.csv").write_text(clinics, encoding="utf-8", newline="")


def check_merge(run, code, expect_code):
    """Compare the merge report and merged_ table to the known answers. Returns a list of problems."""
    problems = []
    report = json.loads((run.reports_dir / "04-merge.json").read_text(encoding="utf-8"))
    e = report["joins"][0]
    con = sqlite3.connect(run.db_path)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type = 'table'")}
        rows = con.execute('select id, county from "merged_visits" order by id').fetchall() if "merged_visits" in tables else None
    finally:
        con.close()
    if expect_code == 0:
        got = (e["rows_before"], e["rows_after"], e["left_rows_matched"], e["left_rows_unmatched"],
               e["left_rows_null_key"], e["right_rows_unused"], e["match_rate"])
        if got != (5, 5, 3, 1, 1, 1, 0.6):
            problems.append(f"join counts {got}, expected (5, 5, 3, 1, 1, 1, 0.6)")
        if rows != [("V1", "North"), ("V2", "North"), ("V3", "South"), ("V4", None), ("V5", None)]:
            problems.append(f"merged_visits {rows}")
    else:
        failed = [c["name"] for c in e["checks"] if c["status"] == "fail"]
        if len(failed) != 1 or "right side is unique" not in failed[0]:
            problems.append(f"failed checks {failed}, expected the right-side uniqueness check")
        if rows is not None:
            problems.append("merged_visits was written for a join that failed")
    if expect_code != 0 and code != expect_code:  # a passing merge goes on to summarize, which owns the exit code
        problems.append(f"exit code {code}, expected {expect_code}")
    return problems


# Two more merge cases, since SQLite versions differ. A two-column key (region, clinic): clinic
# alone repeats on the right, so only the pair is unique. And a key that is integer on the left and
# text on the right: SQLite would quietly match "01" to 1, so the type check must stop the join.
KEY_VISITS = "id,region,clinic\nK1,N,1\nK2,N,2\nK3,S,1\nK4,S,9\n"
KEY_CLINICS = "region,clinic,county\nN,1,North one\nN,2,North two\nS,1,South one\nS,2,South two\n"
TYPE_CLINICS = "clinic,county\n01,North\n2,South\n"


def make_key_dataset(folder, name, clinics, clinic_types, on):
    folder = Path(folder)
    folder.mkdir(parents=True)
    src = {"delimiter": ",", "header": True, "encoding": "utf-8"}
    config = {
        "dataset": name,
        "tables": {
            "visits": {"source": dict(src, path="visits.csv"),
                       "columns": {"id": {"type": "text"}, "region": {"type": "text"}, "clinic": {"type": "integer"}}},
            "clinics": {"source": dict(src, path="clinics.csv"),
                        "columns": {c: {"type": t} for c, t in clinic_types}},
        },
        "merge": [{"left": "visits", "right": "clinics", "on": on, "expect": "many_to_one", "columns": ["county"]}],
    }
    (folder / "dataset.json").write_text(json.dumps(config), encoding="utf-8")
    (folder / "visits.csv").write_text(KEY_VISITS, encoding="utf-8", newline="")
    (folder / "clinics.csv").write_text(clinics, encoding="utf-8", newline="")


def check_key_merge(run, code):
    """The two-column key: each visit gets the county of its (region, clinic)."""
    problems = []
    e = json.loads((run.reports_dir / "04-merge.json").read_text(encoding="utf-8"))["joins"][0]
    got = (e["rows_before"], e["rows_after"], e["left_rows_matched"], e["left_rows_unmatched"],
           e["right_rows_unused"], e["match_rate"])
    if got != (4, 4, 3, 1, 1, 0.75):
        problems.append(f"two-column key: join counts {got}, expected (4, 4, 3, 1, 1, 0.75)")
    con = sqlite3.connect(run.db_path)
    try:
        written = con.execute("select count(*) from sqlite_master where name = 'merged_visits'").fetchone()[0]
        rows = con.execute('select id, county from "merged_visits" order by id').fetchall() if written else None
    finally:
        con.close()
    if rows != [("K1", "North one"), ("K2", "North two"), ("K3", "South one"), ("K4", None)]:
        problems.append(f"two-column key: merged_visits {rows}")
    if code != 0:
        problems.append(f"two-column key: exit code {code}, expected 0")
    return problems


def check_type_merge(run, code):
    """Integer on the left, text on the right: the type check fails and no merged table is written."""
    problems = []
    e = json.loads((run.reports_dir / "04-merge.json").read_text(encoding="utf-8"))["joins"][0]
    failed = [c["name"] for c in e["checks"] if c["status"] == "fail"]
    if len(failed) != 1 or "same stored type" not in failed[0]:
        problems.append(f"type mismatch: failed checks {failed}, expected the stored-type check")
    con = sqlite3.connect(run.db_path)
    try:
        written = con.execute("select count(*) from sqlite_master where name = 'merged_visits'").fetchone()[0]
    finally:
        con.close()
    if written:
        problems.append("type mismatch: merged_visits was written for a join that failed")
    if code != 1:
        problems.append(f"type mismatch: exit code {code}, expected 1")
    return problems


def check_summarize(run, code):
    """Compare the summarize report and CSV to the known answers (the county of a visit comes from the merge)."""
    problems = []
    report = json.loads((run.reports_dir / "05-summarize.json").read_text(encoding="utf-8"))
    s = report["summaries"][0]
    if (s["table_read"], s["groups"], s["checked"]) != ("merged_visits", 3, True):
        problems.append(f"summary table/groups/checked {(s['table_read'], s['groups'], s['checked'])}")
    if [c["status"] for c in s["checks"]] != ["pass", "pass", "pass"]:
        problems.append(f"summary checks {[c['status'] for c in s['checks']]}")
    if code != 0:
        problems.append(f"exit code {code}, expected 0")
    with open(run.out_dir / "amt_by_county.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    if rows != [["county", "rows", "sum_amt", "sum_cost"], ["", "2", "4", "4.75"], ["North", "2", "15", "14.75"],
                ["South", "1", "7", "7.5"]]:
        problems.append(f"amt_by_county.csv {rows}")
    amt = report["profiles"]["visits"]["columns"]["amt"]
    if amt != {"count": 5, "nulls": 0, "distinct": 5, "min": 1, "max": 10}:
        problems.append(f"profile of amt {amt}")
    grand = s["grand_totals"]
    if (grand["sum_amt"], grand["sum_cost"]) != (26, 27.0):  # the integer path and the float path
        problems.append(f"grand totals {(grand['sum_amt'], grand['sum_cost'])}, expected (26, 27.0)")
    return problems


DOWNLOAD_CSV = b"id,amount\r\n1,10\r\n2,20\r\n3,30\r\n"


class _Serve(http.server.BaseHTTPRequestHandler):
    """Serves DOWNLOAD_CSV at /files/selftest.csv on 127.0.0.1 and counts GETs."""

    def log_message(self, *args):
        pass

    def _answer(self, head):
        if self.path != "/files/selftest.csv":
            self.send_error(404)
            return
        if not head:
            self.server.gets += 1
        self.send_response(200)
        self.send_header("Content-Length", str(len(DOWNLOAD_CSV)))
        self.send_header("Last-Modified", "Thu, 01 Jan 2026 00:00:00 GMT")
        self.end_headers()
        if not head:
            self.wfile.write(DOWNLOAD_CSV)

    def do_HEAD(self):
        self._answer(True)

    def do_GET(self):
        self._answer(False)


def check_download(tmp):
    """run --url against a server on 127.0.0.1: the file lands in <home>/<dataset>/<month>/,
    every stage runs, and a second run downloads nothing and reads the same file."""
    problems = []
    folder = Path(tmp) / "selftest_download"
    folder.mkdir()
    cfg = {"dataset": "selftest_download",
           "tables": {"amounts": {"source": {"path": "selftest.csv", "delimiter": ",", "header": True, "encoding": "utf-8"},
                                  "columns": {"id": {"type": "integer"}, "amount": {"type": "integer"}}, "key": ["id"]}}}
    (folder / "dataset.json").write_text(json.dumps(cfg), encoding="utf-8")
    home = Path(tmp) / "home"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Serve)
    server.gets = 0
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/files/selftest.csv"
    opener = download.OPENER
    download.OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 127.0.0.1 never via a proxy
    try:
        shas = []
        for attempt in (1, 2):
            with contextlib.redirect_stdout(io.StringIO()):
                code, run = run_mod.execute_url(folder, url, "2026-01", home, Path(tmp) / "runs")
            if code != 0:
                problems.append(f"run {attempt}: exit code {code}, expected 0")
            reports = sorted(p.name for p in run.reports_dir.iterdir())
            if len(reports) != 5:
                problems.append(f"run {attempt}: {len(reports)} reports, expected 5")
            load = json.loads((run.reports_dir / "01-load.json").read_text(encoding="utf-8"))
            t = load["tables"]["amounts"]
            if t["rows_loaded"] != 3:
                problems.append(f"run {attempt}: rows loaded {t['rows_loaded']}, expected 3")
            shas.append(t["files"][0]["sha256"])
        month = home / "selftest_download" / "2026-01"
        saved = (month / "selftest.csv").read_bytes()
        rec = json.loads((month / "download.json").read_text(encoding="utf-8"))
        if saved != DOWNLOAD_CSV:
            problems.append("the saved file differs from the served bytes")
        want = hashlib.sha256(DOWNLOAD_CSV).hexdigest()
        if rec["sha256"] != want or rec["bytes"] != len(DOWNLOAD_CSV):
            problems.append(f"download.json has {rec['bytes']} bytes, {rec['sha256']}; expected {len(DOWNLOAD_CSV)}, {want}")
        if shas != [want, want]:
            problems.append(f"load read SHA-256 {shas}, expected {want} twice")
        if server.gets != 1:
            problems.append(f"the server saw {server.gets} downloads, expected 1 (the second run should reuse the file)")
    finally:
        download.OPENER = opener
        server.shutdown()
        server.server_close()
    return problems


def report_parses(path):
    try:
        json.loads(path.read_text(encoding="utf-8"))
        return True
    except (OSError, ValueError):
        return False


def main():
    print(f"Python {sys.version.split()[0]}, SQLite {sqlite3.sqlite_version}")
    ok = True

    def report(stage, problems):
        nonlocal ok
        if problems:
            ok = False
            print(f"FAIL {stage}")
            for p in problems:
                print(f"  {p}")
        else:
            print(f"PASS {stage}")

    def run_quietly(folder, tmp):
        with contextlib.redirect_stdout(io.StringIO()):  # hide the run's own progress lines
            return run_mod.execute(folder, runs_root=Path(tmp) / "runs")

    with tempfile.TemporaryDirectory(prefix="data_prepper_selftest_") as tmp:
        folder = Path(tmp) / "selftest_dataset"
        known = make_dataset(folder)
        try:
            code, run = run_quietly(folder, tmp)
        except Exception as e:  # selftest must report, not crash
            print(f"FAIL load: run stopped: {e}")
            return 1
        print("(the made-up visits table has 3 bad rows on purpose, so the run stops with exit code 1)")
        report("load", check_load(run, code, known, folder))

        clean_folder = Path(tmp) / "selftest_clean_dataset"
        make_clean_dataset(clean_folder)
        try:
            code, run = run_quietly(clean_folder, tmp)
        except Exception as e:
            print(f"FAIL clean: run stopped: {e}")
            return 1
        print("(the made-up clean table has a duplicate key on purpose, so the run stops with exit code 1)")
        report("clean", check_clean(run, code))

        # Model, case 1: the error check fails, so the transform is skipped and the run exits 1.
        m1 = Path(tmp) / "selftest_model_fail"
        make_model_dataset(m1, [f"rules/{n}" for n in MODEL_RULES], "selftest_model_fail")
        try:
            code, run = run_quietly(m1, tmp)
        except Exception as e:
            print(f"FAIL model: run stopped: {e}")
            return 1
        print("(the first made-up model table has negative amounts on purpose, so its run stops with exit code 1)")
        problems = check_model(run, code, 1, ["fail", "skipped", "fail"], ["M1", "M2", "M3", "M4", "M5"],
                               {"rows_in": 5, "rows_out": 5})
        # Model, case 2: transform first, so the check passes and the run exits 0.
        m2 = Path(tmp) / "selftest_model_pass"
        make_model_dataset(m2, MODEL_RULES_REORDERED, "selftest_model_pass")
        try:
            code, run = run_quietly(m2, tmp)
        except Exception as e:
            print(f"FAIL model: run stopped: {e}")
            return 1
        problems += check_model(run, code, 0, ["applied", "pass"], ["M1", "M3", "M5"], {"rows_in": 5, "rows_out": 3})
        report("model", problems)

        # Merge, case 1: a clean many-to-one join. Case 2: a duplicate key on the right stops it.
        g1 = Path(tmp) / "selftest_merge_pass"
        make_merge_dataset(g1, "selftest_merge_pass", MERGE_CLINICS)
        g2 = Path(tmp) / "selftest_merge_fail"
        make_merge_dataset(g2, "selftest_merge_fail", MERGE_CLINICS_DUP)
        problems, sum_problems = [], None
        for folder_, expect in ((g1, 0), (g2, 1)):
            try:
                code, run = run_quietly(folder_, tmp)
            except Exception as e:
                # Name the part by the stage that was running: the passing dataset has a merge report
                # only when the merge finished, so an error after that came from summarize.
                # A report counts only if it parses: a half-written file means the merge report itself failed.
                after_merge = folder_ == g1 and any(
                    report_parses(p) for p in (Path(tmp) / "runs" / "selftest_merge_pass").glob("*/reports/04-merge.json"))
                print(f"FAIL {'summarize' if after_merge else 'merge'}: run stopped: {e}")
                return 1
            problems += check_merge(run, code, expect)
            if expect == 0 and not (run.reports_dir / "05-summarize.json").exists():
                problems.append(f"the run stopped before summarize, exit code {code}")
            if expect == 0 and not problems:  # the passing dataset goes on to summarize
                sum_problems = check_summarize(run, code)
        # Merge, cases 3 and 4: a two-column key, and a key whose type differs between the sides.
        g3 = Path(tmp) / "selftest_merge_two_keys"
        make_key_dataset(g3, "selftest_merge_two_keys", KEY_CLINICS,
                         [("region", "text"), ("clinic", "integer"), ("county", "text")], ["region", "clinic"])
        g4 = Path(tmp) / "selftest_merge_types"
        make_key_dataset(g4, "selftest_merge_types", TYPE_CLINICS, [("clinic", "text"), ("county", "text")], ["clinic"])
        for folder_, check_fn in ((g3, check_key_merge), (g4, check_type_merge)):
            try:
                code, run = run_quietly(folder_, tmp)
            except Exception as e:
                print(f"FAIL merge: run stopped: {e}")
                return 1
            problems += check_fn(run, code)
        print("(two made-up merge datasets stop on purpose with exit code 1: a duplicate clinic, and a key typed differently on each side)")
        report("merge", problems)
        if sum_problems is None:
            print("SKIP summarize (the merge part failed, so there is nothing to check)")
        else:
            report("summarize", sum_problems)

        try:
            report("download (run --url)", check_download(tmp))
        except Exception as e:
            print(f"FAIL download (run --url): run stopped: {e}")
            return 1
    return 0 if ok else 1
