"""Are there items on a Council session's page that the bill record does not have yet?

    python collect/needs_refresh.py    # prints the file numbers, one per line; nothing when up to date

The agenda watch sees a new bill within its check of the session's page, but only the daily refresh reads the
bill's own page and adds the record. The watch uses this to start that refresh the same day instead of leaving
it to the next morning.

It looks at sessions already held (or being held today), because harvest_sessions.py discover reads no later
ones, and only the last DAYS, so an item whose page never loads cannot start a refresh forever.
"""
from __future__ import annotations

import csv
import os
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

DAYS = 7
P = "data/processed"


def load(path: str) -> list[dict]:
    csv.field_size_limit(10**9)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def unrecorded(items: list[dict], recorded: set[str], today: str) -> list[str]:
    """File numbers on a recent Council session with no bill record. An amended "-A" copy counts as its original."""
    since = (date.fromisoformat(today) - timedelta(days=DAYS)).isoformat()
    return sorted({i["file_number"] for i in items
                   if i["body"] == "CITY COUNCIL" and since <= i["meeting_date"] <= today
                   and i["file_number"].split("-")[0] not in recorded})


def main() -> int:
    recorded = {r["file_number"].split("-")[0] for r in load(os.path.join(P, "legislation.csv"))}
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    for fn in unrecorded(load(os.path.join(P, "agenda_items.csv")), recorded, today):
        print(fn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
