"""Command line: run and selftest.

Exit codes: 0 ok, 1 an error check failed, 2 bad config or arguments, or a file,
folder, or disk problem. A bug in the code still shows a traceback.
"""

import argparse
import sqlite3
import sys

from .config import ConfigError
from . import run as run_mod

# SQLite errors that come from the disk or the file, not from the code.
DISK_ERRORS = {sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_READONLY,
               sqlite3.SQLITE_PERM, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_CORRUPT,
               sqlite3.SQLITE_NOTADB}


def build_parser():
    p = argparse.ArgumentParser(prog="python -m data_prepper")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run a dataset through every stage")
    r.add_argument("dataset_folder", help="folder holding dataset.json")
    r.add_argument("--data-root", help="folder that relative source paths are resolved against (default: the dataset folder)")
    r.add_argument("--runs", default="runs", help="folder for run output (default: runs/ in the current folder)")
    r.add_argument("--url", help="download this public file first, then run from its folder")
    r.add_argument("--month", help="with --url: the yyyy-mm folder to download into (default: this month)")
    r.add_argument("--data-home",
                   help=f"with --url: where <dataset>/<yyyy-mm>/ folders go (default: {run_mod.DATA_HOME})")
    sub.add_parser("selftest", help="run a small made-up dataset through every stage")
    return p


def _one_line(message):
    """Print an error on one line, even if a name in it holds a line break."""
    text = str(message).replace("\r", "\\r").replace("\n", "\\n")
    print(f"error: {text}", file=sys.stderr)


def main(argv=None):
    args = build_parser().parse_args(argv)  # a bad argument exits 2 by itself
    if args.command == "selftest":
        from . import selftest

        return selftest.main()
    try:
        if args.url is None:
            for flag, value in (("--month", args.month), ("--data-home", args.data_home)):
                if value is not None:
                    raise ConfigError(f"{flag} needs --url")
            code, run = run_mod.execute(args.dataset_folder, args.data_root, args.runs)
        else:
            if args.data_root is not None:
                raise ConfigError("--url and --data-root cannot be used together: --url sets the data root")
            code, run = run_mod.execute_url(args.dataset_folder, args.url, args.month,
                                             run_mod.DATA_HOME if args.data_home is None else args.data_home,
                                             args.runs)
    except ConfigError as e:
        _one_line(e)
        return 2
    except (OSError, sqlite3.Error) as e:
        # Disk full, no permission and the like. Exit 1 is kept for a failed check.
        # Other SQLite errors (bad SQL, wrong use of the API) are bugs and keep their traceback.
        if isinstance(e, sqlite3.Error) and (getattr(e, "sqlite_errorcode", None) or 0) & 0xFF not in DISK_ERRORS:
            raise
        _one_line(f"{type(e).__name__}: {e}")
        return 2
    if run is not None:
        print(f"run folder: {run.dir}")
    return code
