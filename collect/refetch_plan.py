"""Which detail pages the weekly harvest fetches again, and in what order.

The weekly harvest used to fetch every detail page from nothing: about 8,200
pages, which at the 2 a second Legistar tolerates (polite.py) is close to three
hours. Most of them cannot have moved: an item that passed or died in an
earlier term keeps its page. And there is no list left to tell what moved:
Legistar refuses the search grid's browser since about 2026-12-07, its JSON API
refuses Philadelphia, and the grid rows are restored from the last scrape. So
the weekly run now restores the last scrape's details.jsonl and fetches again,
in this order:

  priority  every item whose last record is an error; every item on a Council
            or committee agenda (meetings/, kept by the hourly agenda watch)
            dated on or after the last scrape, since being listed, heard or
            voted on is what moves an item; every item the daily refresh
            published as changed since the last scrape; and every live item of
            the current term (pending_refresh.live_file_numbers).
  rotation  the ROTATE items fetched longest ago, so every page is still read
            again every few weeks (8,200 / 1,500 a week: about six) and a
            change no rule above foresaw is still caught.

New items (harvest_sessions.py discover) and records from an older parser are
fetched by harvest_details.py anyway, ahead of this plan. An item fetched in
the last FRESH_HOURS is left out, so a run started again the same day does not
fetch twice what the first one already read.

    python collect/refetch_plan.py --since-tag harvest-2026-12-05-47471505639 [--rotate 1500] [--out refetch.json]
    python collect/refetch_plan.py --since 2026-12-05
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import os
import sys
import tomllib

import harvest_details as HD
import pending_refresh as P

OUT = "refetch.json"
MEETINGS = "meetings"
ROTATE = 1500
FRESH_HOURS = 20


def agenda_file_numbers(since: str, meetings_dir: str = MEETINGS) -> set[str]:
    """File numbers on any agenda (Council or committee) dated on or after `since`."""
    out = set()
    for p in glob.glob(os.path.join(meetings_dir, "*", "*.toml")):
        with open(p, "rb") as fh:
            m = tomllib.load(fh)
        if m.get("meeting_date", "") >= since:
            out.update(i["file_number"] for i in m.get("items", []) if i.get("file_number"))
    return out


def plan(since: str, rotate: int = ROTATE, now: dt.datetime | None = None,
         details: str = HD.OUT, legislation: str = P.LEGISLATION, meetings_dir: str = MEETINGS) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    planned_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh = (now - dt.timedelta(hours=FRESH_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    latest = {}
    for rec in HD.read_records(details):
        latest[rec["file_number"]] = rec  # the last record wins, as in build_db.py
    errors = {fn for fn, r in latest.items() if r.get("error")}
    agenda = agenda_file_numbers(since, meetings_dir)
    live_or_changed = P.live_file_numbers(legislation, changed_since=since)

    def stale(fn: str) -> bool:
        return fn in latest and latest[fn].get("fetched", "") < fresh

    priority, seen = [], set()
    for group in (errors, agenda, live_or_changed):
        for fn in sorted(group):
            if fn not in seen and stale(fn):
                seen.add(fn)
                priority.append(fn)
    # Oldest first; a record from before the `fetched` stamp counts as oldest of all.
    rest = sorted((fn for fn in latest if fn not in seen and stale(fn)),
                  key=lambda fn: (latest[fn].get("fetched", ""), fn))
    return {
        "planned_at": planned_at,
        "since": since,
        "counts": {"records": len(latest), "errors": len(errors), "on_agendas": len(agenda),
                   "live_or_changed": len(live_or_changed), "priority": len(priority),
                   "rotation": min(rotate, len(rest)), "not_due": len(rest) - min(rotate, len(rest))},
        "priority": priority,
        "rotation": rest[:rotate],
    }


def main(argv: list[str]) -> int:
    usage = "usage: refetch_plan.py (--since-tag TAG | --since YYYY-MM-DD) [--rotate N] [--out PATH]"
    try:
        tag, since = P._option(argv, "--since-tag"), P._option(argv, "--since")
        if bool(tag) == bool(since):
            raise ValueError("give --since-tag or --since")
        if tag:
            since = P.scrape_date_from_tag(tag)
        if not P.ISO_DATE.match(since):
            raise ValueError(f"--since must be YYYY-MM-DD, got {since!r}")
        rotate = int(P._option(argv, "--rotate") or ROTATE)
        out = P._option(argv, "--out") or OUT
    except ValueError as e:
        print(f"refetch_plan.py: {e}\n{usage}", file=sys.stderr)
        return 2
    for need in (HD.OUT, P.LEGISLATION):
        if not os.path.exists(need):
            print(f"refetch_plan.py: {need} missing; restore the weekly scrape first", file=sys.stderr)
            return 1
    p = plan(since, rotate)
    tmp = out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(p, fh, indent=1)
    os.replace(tmp, out)
    c = p["counts"]
    print(f"{c['records']} detail records since the {since} scrape: refetch {c['priority']} that may have "
          f"moved ({c['errors']} errors, {c['on_agendas']} on agendas, {c['live_or_changed']} live or "
          f"changed, before overlap and fresh ones) and {c['rotation']} fetched longest ago; "
          f"{c['not_due']} not due")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
