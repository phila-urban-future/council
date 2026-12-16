"""One shared pace for every request this repository sends to phila.legistar.com.

Since about 2026-12-07 Legistar's firewall answers headless browsers with 403 "Access Denied",
while plain requests that carry our User-Agent still load. The harvest therefore reads only the
public pages over plain HTTP, and it reads them slowly: every fetcher calls throttle() before each
request, and the pace is shared across threads, so the number of parallel workers no longer sets
the rate. Before this, the weekly harvest fetched about 8,200 detail pages at 16 a second.

LEGISTAR_RPS sets requests per second for the whole process (default 2; 0 turns the pacing off,
for tests only).
"""
from __future__ import annotations

import os
import threading
import time
import urllib.request

UA = "Mozilla/5.0 (compatible; CPUF-civic-record/1.0)"
RPS = float(os.environ.get("LEGISTAR_RPS", "2"))
_LOCK = threading.Lock()
_NEXT = [0.0]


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
