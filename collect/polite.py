"""One shared pace for every request this repository sends to phila.legistar.com.

Since about 2026-12-07 Legistar's firewall answers headless browsers with 403 "Access Denied",
while plain requests that carry our User-Agent still load. The harvest therefore reads only the
public pages over plain HTTP, and it reads them slowly: every fetcher calls throttle() before each
request, and the pace is shared across threads, so the number of parallel workers no longer sets
the rate. Before this, the weekly harvest fetched about 8,200 detail pages at 16 a second.

LEGISTAR_RPS sets requests per second for the whole process (default 2; 0 turns the pacing off,
for tests only).

HARVEST_UNTIL (Unix seconds) is the time by which a long fetch stage stops starting requests, so a
CI run keeps time to build, check and save what it gathered. A stage that stops there with work left
says so in harvest_status/<stage>.json and exits PARTIAL_EXIT; what it fetched is already written,
and its next run picks up the rest. Unset or 0: no deadline.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

UA = "Mozilla/5.0 (compatible; CPUF-civic-record/1.0)"
RPS = float(os.environ.get("LEGISTAR_RPS", "2"))
_LOCK = threading.Lock()
_NEXT = [0.0]
# A stage that stopped at HARVEST_UNTIL with work left exits with this (EX_TEMPFAIL): "partial, more to do".
PARTIAL_EXIT = 75
STATUS_DIR = "harvest_status"
# In every Legistar page the harvest reads, empty ones included. A block or outage page served as a normal answer lacks it.
PAGE_MARK = "ctl00_ContentPlaceHolder1_"


class NotLegistar(Exception):
    """An answer that is not a Legistar page."""


def checked(body: str, url: str) -> str:
    """The page, or NotLegistar. Without this a blocked run looks like a quiet one."""
    if PAGE_MARK not in body:
        raise NotLegistar(f"{url}: not a Legistar page; it starts {body[:80]!r}")
    return body


def too_many_failed(errors: int, to_fetch: int) -> bool:
    """A page or two often fails; more than 5, and more than 5% of a large run, means the source was not read."""
    return errors > max(5, to_fetch * 0.05)


def until() -> float:
    """HARVEST_UNTIL as Unix seconds, or 0 for no deadline. Read on each call, so tests can set it."""
    try:
        return float(os.environ.get("HARVEST_UNTIL") or 0)
    except ValueError:
        return 0.0


def out_of_time() -> bool:
    """True once HARVEST_UNTIL has passed: start no new request."""
    t = until()
    return bool(t) and time.time() >= t


def write_status(stage: str, status: dict) -> None:
    """harvest_status/<stage>.json, written whole or not at all; the workflow's summary reads it."""
    os.makedirs(STATUS_DIR, exist_ok=True)
    path = os.path.join(STATUS_DIR, f"{stage}.json")
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(status, fh, indent=1)
    os.replace(tmp, path)


def throttle() -> None:
    """Wait until this process may send its next request to Legistar."""
    if RPS <= 0:
        return
    with _LOCK:
        now = time.monotonic()
        slot = max(now, _NEXT[0])
        _NEXT[0] = slot + 1.0 / RPS
    if slot > now:
        time.sleep(slot - now)


def get(url: str, timeout: int = 60, tries: int = 3) -> bytes:
    """GET a Legistar page at the shared pace, with our User-Agent, retrying with backoff."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(tries):
        throttle()
        try:
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(5 + attempt * 10)
    raise AssertionError("unreachable")


def open_for_append(path: str):
    """A JSONL cache opened to append, after closing any line a killed run left half-written, so the
    next record starts on a line of its own instead of being glued onto the torn one (readers skip a
    line that does not parse). Write each record whole and flush it: a stop loses at most that one."""
    if os.path.exists(path) and os.path.getsize(path):
        with open(path, "rb") as fh:
            fh.seek(-1, os.SEEK_END)
            torn = fh.read(1) != b"\n"
        if torn:
            with open(path, "a") as fh:
                fh.write("\n")
    return open(path, "a")
