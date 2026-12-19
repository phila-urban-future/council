"""Stable ids for the things a bill moves through.

    python pipeline/ids.py           # rebuild taxonomy/committee_names.csv
    python pipeline/ids.py --check   # fail if a body name has no committee id

| Thing        | Stable id                                                        |
|--------------|------------------------------------------------------------------|
| bill         | file_number (Legistar's own)                                     |
| member       | member_id (ours, members/*.toml)                                 |
| meeting      | meeting_key(): "<date>-<body>", e.g. 2026-12-02-finance; also    |
|              | meeting_id, Legistar's MeetingDetail ID, where known (2026-10 on) |
| action       | action_id(): "h" + Legistar's HistoryDetail ID, else "x" + hash  |
| agenda item  | (meeting_id, file_number)                                        |
| committee    | committee_id (taxonomy/committees.csv)                           |

Legistar writes one committee many ways: renamed committees ("Committee on the
Disabled and the Handicapped" is today's "People with Disabilities and Special
Needs"), and joint hearings as a single body name ("Joint Committees on Public
Safety and Streets & Services"). committee_ids() turns any body name into the
committee ids it covers, using the `match` pattern of each row of
taxonomy/committees.csv. taxonomy/committee_names.csv is that answer for every
body name in the published data, so a reader needs no regular expressions.

An action that Legistar lists twice in one bill's history (about 9,000 rows,
the same HistoryDetail ID on consecutive seqs) gets one action_id; a bill and
its amended copy ("260927" and "260927-A") share the history and so share
action ids, which is why the pair (file_number, action_id) is the key.
"""
from __future__ import annotations

import csv
import functools
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMITTEES = os.path.join(HERE, "taxonomy", "committees.csv")
NAMES = os.path.join(HERE, "taxonomy", "committee_names.csv")
PROCESSED = os.path.join(HERE, "data", "processed")

HISTORY_ID_RE = re.compile(r"HistoryDetail\.aspx\?ID=(\d+)", re.I)


def action_id(file_number: str, date: str, body: str, action: str, seq: str | int,
              history_url: str = "") -> str:
    """Legistar's HistoryDetail ID where the action has one ("h38225531").
    Otherwise a hash of what the action says; seq only breaks ties, so this
    fallback is as stable as Legistar's ordering of a bill's history."""
    m = HISTORY_ID_RE.search(history_url or "")
    if m:
        return "h" + m.group(1)
    raw = "|".join([file_number, date, body, action, str(seq)])
    return "x" + hashlib.sha1(raw.encode()).hexdigest()[:12]


@functools.cache
def committees() -> list[dict]:
    with open(COMMITTEES, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def committee_ids(body: str) -> list[str]:
    """Every committee id a Legistar body name covers, in the order the
    committees appear in taxonomy/committees.csv. [] if none match."""
    name = re.sub(r"\s+", " ", (body or "").strip().lower())
    if not name:
        return []
    ids = [c["committee_id"] for c in committees() if re.search(c["match"], name)]
    # "Committee on Intergenerational Affairs & Aging" is aging, not a joint
    # hearing with anything else; "children" must not also match a special
    # committee about child separation.
    if "child_separation" in ids:
        ids = [i for i in ids if i != "children_youth"]
    return ids


COUNCIL_BODIES = {"CITY COUNCIL", "COUNCIL PRESIDENT"}


def body_slug(body: str) -> str:
    """The body part of a meeting key: "council" for a Council session, else
    the committee ids joined with "-and-" (a joint hearing names each), else the
    body name made URL-safe."""
    if (body or "").strip().upper() in COUNCIL_BODIES:
        return "council"
    c = [i for i in committee_ids(body) if i not in ("council", "mayor", "council_president")]
    if c:
        return "-and-".join(c)
    return re.sub(r"[^a-z0-9]+", "-", (body or "").lower()).strip("-") or "unknown"


def meeting_key(date: str, body: str) -> str:
    """Stable id for a meeting: its ISO date and body ("2026-12-02-finance",
    "2026-12-04-council"). Legistar gives meeting ids only for meetings on its
    calendar since 2026-10; this key works back to 2000 from bill histories
    and hearing transcripts, and stays the same when a Legistar id is found.
    Two meetings of one body on one day share a key."""
    return f"{date}-{body_slug(body)}"


def body_names() -> set[str]:
    names = set()
    for f, col in (("actions.csv", "body"), ("meetings.csv", "body"),
                   ("agenda_items.csv", "body"), ("committee_hearings.csv", "committee")):
        p = os.path.join(PROCESSED, f)
        if os.path.exists(p):
            with open(p, newline="", encoding="utf-8") as fh:
                names |= {r[col].strip() for r in csv.DictReader(fh) if r.get(col, "").strip()}
    return names


def build() -> list[dict]:
    rows = []
    for n in sorted(body_names() | {r for r in existing_names()}):
        ids = committee_ids(n)
        rows.append({"body_name": n, "committee_ids": ";".join(ids),
                     "joint": "1" if len(ids) > 1 else "0"})
    return rows


def existing_names() -> list[str]:
    if not os.path.exists(NAMES):
        return []
    with open(NAMES, newline="", encoding="utf-8") as fh:
        return [r["body_name"] for r in csv.DictReader(fh)]


def main(argv: list[str]) -> int:
    rows = build()
    missing = [r["body_name"] for r in rows if not r["committee_ids"]]
    if "--check" in argv:
        if missing:
            print("Body names with no committee id (add a row or a match to taxonomy/committees.csv):")
            for n in missing:
                print("  ", n)
            return 1
        return 0
    with open(NAMES, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["body_name", "committee_ids", "joint"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{NAMES}: {len(rows)} names, {len(missing)} unmatched")
    for n in missing:
        print("  unmatched:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
