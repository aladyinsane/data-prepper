"""The download step: one public file from a link into a folder, unchanged.

The file is streamed to <name>.part, hashed as it comes, and renamed to <name>
only when every byte the server promised has arrived. download.json next to it
records the link, the final URL, the time, the bytes, the SHA-256 and the
server's Last-Modified.

A folder holds one download. If the file is already there, it is reused only
when download.json names the same link, the file still has the recorded
SHA-256, and the server still gives the recorded size and Last-Modified.
Anything else stops. Nothing is ever overwritten, renamed or deleted, except a
leftover <name>.part, which is never the finished file.

Every stop raises DownloadError: one line, exit 2 on the command line.
"""

import hashlib
import http.client
import json
import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import ConfigError

BLOCK = 1024 * 1024
TIMEOUT = 60  # seconds without data before giving up
RECORD = "download.json"
# Characters Windows does not allow in a file name.
BAD_NAME_CHARS = set('<>:"/\\|?*') | {chr(c) for c in range(32)}
# Device names Windows reserves, with or without an extension.
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"{d}{n}" for d in ("COM", "LPT") for n in "123456789¹²³"}

# The opener every request goes through. Tests swap it for one with no proxy.
OPENER = urllib.request.build_opener()


class DownloadError(ConfigError):
    """The download stopped. One line, exit 2."""


def _free_bytes(folder):
    return shutil.disk_usage(folder).free


def _sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(BLOCK):
            h.update(block)
    return h.hexdigest()


def _name_from(final_url):
    """The file name: the last part of the final URL's path."""
    name = urllib.parse.unquote(urllib.parse.urlsplit(final_url).path.rsplit("/", 1)[-1])
    if (not name or name in (".", "..") or any(c in BAD_NAME_CHARS for c in name)
            or name.endswith((".", " ")) or name.lower() in (RECORD, ) or name.lower().endswith(".part")
            or name.split(".", 1)[0].strip().upper() in RESERVED_NAMES):
        raise DownloadError(f"download: cannot take a file name from {final_url!r}")
    return name


def _content_length(headers, url):
    value = headers.get("Content-Length")
    if value is None or not re.fullmatch(r"[0-9]+", value.strip()):
        raise DownloadError(f"download: the server gave no Content-Length for {url}, so the size cannot be checked")
    return int(value)


def _head(url):
    """HEAD the link. Returns (final URL, Content-Length, Last-Modified or None)."""
    try:
        with OPENER.open(urllib.request.Request(url, method="HEAD"), timeout=TIMEOUT) as r:
            return r.url, _content_length(r.headers, url), r.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        e.close()  # the error is also an open response
        raise DownloadError(f"download: {url} answered HTTP {e.code} {e.reason}") from None
    except (OSError, http.client.HTTPException, ValueError) as e:
        raise DownloadError(f"download: cannot reach {url}: {type(e).__name__}: {e}") from None


def _read_record(folder):
    path = folder / RECORD
    try:
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise DownloadError(f"download: cannot read {path}: {e}") from None
    if not isinstance(rec, dict):
        raise DownloadError(f"download: {path} is not a download record")
    return rec


def _reuse(url, folder, name, size, last_modified, rec):
    """The file is there. Return the record if it may be reused, else stop."""
    target = folder / name
    if rec is None:
        hint = ""
        if (folder / (RECORD + ".part")).exists():
            hint = f" ({RECORD}.part is there: an earlier download was cut off while finishing; check both, then delete them by hand)"
        raise DownloadError(f"download: {target} is already there with no {RECORD}; not touching it{hint}")
    if rec.get("url") != url or rec.get("file") != name:
        raise DownloadError(f"download: {folder / RECORD} records another link or file; not touching {target}")
    if rec.get("bytes") != size or rec.get("last_modified") != last_modified:
        raise DownloadError(
            f"download: the server's {name} has changed (size {size}, Last-Modified {last_modified!r}; "
            f"recorded {rec.get('bytes')}, {rec.get('last_modified')!r}); not overwriting {target}")
    if target.stat().st_size != size or _sha256_of(target) != rec.get("sha256"):
        raise DownloadError(f"download: {target} no longer matches its SHA-256 in {RECORD}; not touching it")
    return rec


def fetch(url, folder):
    """Download url into folder, or reuse what is there.

    Returns (path, record, downloaded): downloaded is False when the file was reused.
    """
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise DownloadError(f"download: only http and https links are allowed, not {url!r}")
    folder = Path(folder)
    final_url, size, last_modified = _head(url)
    name = _name_from(final_url)
    target = folder / name
    rec = _read_record(folder) if folder.is_dir() else None

    if target.exists():
        return target, _reuse(url, folder, name, size, last_modified, rec), False
    if rec is not None:
        raise DownloadError(f"download: {folder / RECORD} records another download; one download per folder")

    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise DownloadError(f"download: cannot make the folder {folder}: {type(e).__name__}: {e}") from None
    free = _free_bytes(folder)
    if free < size:
        raise DownloadError(f"download: {name} is {size:,} bytes but {folder} has only {free:,} free")

    part = folder / (name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        with OPENER.open(url, timeout=TIMEOUT) as r:
            if r.status != 200:
                raise DownloadError(f"download: {url} answered HTTP {r.status}, not 200")
            if r.url != final_url or _content_length(r.headers, url) != size:
                raise DownloadError(f"download: {url} changed between the size check and the download; try again")
            with open(part, "wb") as f:  # replaces a leftover .part, never the finished file
                while block := r.read(BLOCK):
                    got += len(block)
                    if got > size:
                        break
                    h.update(block)
                    f.write(block)
    except urllib.error.HTTPError as e:
        e.close()  # the error is also an open response
        raise DownloadError(f"download: {url} answered HTTP {e.code} {e.reason}") from None
    except (OSError, http.client.HTTPException) as e:
        raise DownloadError(f"download: {name} stopped after {got:,} of {size:,} bytes: {type(e).__name__}: {e}") from None
    if got != size:
        raise DownloadError(f"download: {name} got {got:,} bytes but the server said {size:,}; left as {part.name}")

    rec = {
        "url": url,
        "final_url": final_url,
        "downloaded": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "file": name,
        "bytes": size,
        "sha256": h.hexdigest(),
        "last_modified": last_modified,
    }
    # The record is written first, so a failure here leaves only .part files and the next run starts over.
    tmp = folder / (RECORD + ".part")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=2)
            f.write("\n")
        if target.exists() or (folder / RECORD).exists():  # os.rename would replace them on some systems
            raise DownloadError(f"download: {target} or its {RECORD} appeared during the download; not overwriting it")
        os.rename(part, target)
        try:
            os.rename(tmp, folder / RECORD)
        except OSError:
            os.rename(target, part)  # never leave the file without its record
            raise
    except OSError as e:
        raise DownloadError(f"download: cannot finish {target}: {type(e).__name__}: {e}") from None
    return target, rec, True
