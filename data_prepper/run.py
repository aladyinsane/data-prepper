"""The run folder, the stage report writer, and the stage loop."""

import json
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from . import clean, download, load, merge, model, summarize
from .config import ConfigError, load_config

# (report number, stage name, function). Later chunks add their stage here.
STAGES = [
    (1, "load", load.run_stage),
    (2, "clean", clean.run_stage),
    (3, "model", model.run_stage),
    (4, "merge", merge.run_stage),
    (5, "summarize", summarize.run_stage),
]


def utc_now():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class Run:
    """One run's folder: <runs>/<dataset>/<run id>/ with work.db, reports/, out/."""

    def __init__(self, dataset, runs_root):
        base = Path(runs_root) / dataset
        base.mkdir(parents=True, exist_ok=True)
        while True:
            self.started = utc_now()
            self.run_id = self.started.strftime("%Y%m%dT%H%M%SZ")
            self.dir = base / self.run_id
            try:
                self.dir.mkdir()
                break
            except FileExistsError:
                time.sleep(0.25)  # another run began in the same second
        self.dataset = dataset
        self.db_path = self.dir / "work.db"
        self.reports_dir = self.dir / "reports"
        self.out_dir = self.dir / "out"
        self.reports_dir.mkdir()
        self.out_dir.mkdir()

    def connect(self):
        """Open work.db. It can be rebuilt from the source files, so no journal and no sync."""
        con = sqlite3.connect(self.db_path)
        con.execute("PRAGMA journal_mode=OFF")
        con.execute("PRAGMA synchronous=OFF")
        return con

    def write_report(self, number, stage, started, body):
        """Write reports/<nn>-<stage>.json. Every stage uses this."""
        report = {
            "stage": stage,
            "dataset": self.dataset,
            "run_id": self.run_id,
            "started": iso(started),
            "finished": iso(utc_now()),
        }
        report.update(body)
        path = self.reports_dir / f"{number:02d}-{stage}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        return report


def failed_errors(report):
    """Failed error checks in a report: its "checks" list, and the check rules in a model report."""
    bad = [c for c in report.get("checks", []) if c["severity"] == "error" and c["status"] == "fail"]
    for r in report.get("rules", []):
        if r["kind"] == "check" and r["severity"] == "error" and r["status"] == "fail":
            bad.append({"name": f"{r['table']}: {r['file']}", "count": r["rows_failing"]})
    for j in report.get("joins", []):
        bad += [c for c in j.get("checks", []) if c["severity"] == "error" and c["status"] == "fail"]
    for sm in report.get("summaries", []):
        bad += [c for c in sm.get("checks", []) if c["severity"] == "error" and c["status"] == "fail"]
    return bad


def write_error_report(run, con, number, stage, started, e):
    """A stage stopped with exit 2 after the run folder was made: write its report with the error,
    and whatever the stage had done (e.partial), so work.db is not left without one."""
    body = dict(getattr(e, "partial", None) or {})
    body["error"] = str(e)
    try:
        con.commit()
        run.write_report(number, stage, started, body)
    except (OSError, sqlite3.Error):
        return  # the stage's own error is the one to show
    print(f"{stage}: report with the error written to {run.reports_dir / f'{number:02d}-{stage}.json'}")


MONTH_RE = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")  # used with fullmatch
DATA_HOME = "C:\\data"


def this_month():
    """The download month on the local clock, yyyy-mm."""
    return datetime.now().strftime("%Y-%m")


def execute_url(dataset_folder, url, month=None, data_home=DATA_HOME, runs_root="runs"):
    """Download url to <data home>/<dataset>/<yyyy-mm>/, then run every stage from there.

    The config is read first, so a bad config stops before any request.
    A failed download stops before the run folder is made.
    """
    config = load_config(dataset_folder)
    if month is None:
        month = this_month()
    if not MONTH_RE.fullmatch(month):
        raise ConfigError(f"--month {month!r}: expected yyyy-mm, for example 2026-11")
    if not str(data_home).strip():
        raise ConfigError("--data-home is empty")
    folder = Path(data_home).absolute() / config.dataset / month
    # The run must read only the file this link brings. Anything else already in the folder stops it.
    _only_the_download(folder, before=True)
    path, rec, downloaded = download.fetch(url, folder)
    how = "downloaded" if downloaded else "already there, reused"
    print(f"download: {path} ({rec['bytes']:,} bytes, {how})")
    _only_the_download(folder, before=False, name=path.name)
    # Every table must read the downloaded file and nothing else: a path with .. or a full path,
    # or a pattern that also matches download.json, stops here, before the run folder is made.
    target = path.resolve()
    for table in config.tables.values():
        for found, _member in load.find_files(table, folder):
            if found.resolve() != target or found.name != path.name:
                raise ConfigError(f"--url: table {table.name} would read {found}, not the downloaded {path.name}; "
                                  "its source.path must match only that file")
    return execute(dataset_folder, folder, runs_root, expect=(path.name, rec["sha256"]))


def _only_the_download(folder, before, name=None):
    """Stop if the month folder holds files a --url run did not bring.

    Before the download: download.json, the file it names, and .part files may be there
    (download.fetch decides about them). After it: only the file and download.json."""
    if not folder.is_dir():
        return
    allowed = {download.RECORD}
    if before:
        try:
            rec = json.loads((folder / download.RECORD).read_text(encoding="utf-8"))
            if isinstance(rec, dict) and isinstance(rec.get("file"), str):
                allowed.add(rec["file"])
        except (OSError, ValueError):
            pass  # no record, or one download.fetch will refuse
    else:
        allowed.add(name)
    other = sorted(p.name for p in folder.iterdir()
                   if p.name not in allowed and not (before and p.name.endswith(".part")))
    if other:
        shown = ", ".join(other[:3]) + (f" and {len(other) - 3} more" if len(other) > 3 else "")
        raise ConfigError(f"--url: {folder} holds files this link did not bring ({shown}); "
                          "the run would read them too. Use an empty month folder, or --data-root")


def _check_read_only(load_body, expect):
    """--url: stop if load read any file but the downloaded one (same name and SHA-256)."""
    name, sha = expect
    for tname, t in load_body["tables"].items():
        for f in t["files"]:
            if f["file"] != name or f["sha256"] != sha:
                e = ConfigError(f"--url: table {tname} read {f['file']} (SHA-256 {f['sha256'][:12]}...), "
                                f"not the downloaded {name} ({sha[:12]}...)")
                e.partial = load_body
                raise e


def execute(dataset_folder, data_root=None, runs_root="runs", expect=None):
    """Run every stage. Returns (exit code, Run or None). Prints one line per stage.

    expect: (file name, SHA-256) from --url. After load, every file a table read must be that file."""
    config = load_config(dataset_folder)
    data_root = Path(data_root) if data_root else Path(dataset_folder)
    if not data_root.is_dir():
        raise ConfigError(f"{data_root}: data root folder not found")
    try:
        run = Run(config.dataset, runs_root)
    except OSError as e:  # e.g. --runs is a file
        raise ConfigError(f"{runs_root}: cannot make the run folder: {e.strerror or e}") from None
    con = run.connect()
    try:
        for number, stage, fn in STAGES:
            started = utc_now()
            try:
                body = fn(run, con, config, data_root)
                if number == 1 and expect is not None:
                    _check_read_only(body, expect)
            except ConfigError as e:
                write_error_report(run, con, number, stage, started, e)
                raise
            con.commit()
            report = run.write_report(number, stage, started, body)
            bad = failed_errors(report)
            print(f"{stage}: report written to {run.reports_dir / f'{number:02d}-{stage}.json'}")
            if bad:
                for c in bad:
                    print(f"  FAILED (error): {c['name']} (count {c['count']})")
                return 1, run
    finally:
        con.close()
    return 0, run
