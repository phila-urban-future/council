"""Every Council session and committee meeting we have a record of, back to 2000.

    python pipeline/meetings.py    # -> data/processed/meeting_index.csv (run after stages.py)

Legistar's calendar (data/processed/meetings.csv) only covers meetings since
2026-10. Older meetings are known from what happened at them: bills acted on
at a session or committee meeting (bill_stage_events.csv, the rows with a
meeting_key) and committee hearing transcripts (committee_hearings.csv). This
joins the three on ids.meeting_key(): "<date>-<body>", e.g. 2026-12-02-finance.

meeting_index.csv, one row per meeting key:
    meeting_key, date, body, body_slug, committee_ids, kind (council | committee),
    legistar_meeting_ids, legistar_status, meeting_time, n_bills, n_steps,
    n_agenda_items, transcript_key, transcript_url, n_motions, sources

`body` is the Legistar body name the meeting was most often recorded under.
`n_bills` counts distinct file numbers acted on (an amended copy "-A" counts
with its original); `n_steps` counts bill_stage_events rows. `sources` lists
where the meeting is known from: legistar, actions, agenda, transcript.
A meeting known only from Legistar's calendar may not have happened yet, or
been canceled (`legistar_status`).
"""
from __future__ import annotations

import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ids  # noqa: E402

PROCESSED = os.path.join(ids.HERE, "data", "processed")
OUT = os.path.join(PROCESSED, "meeting_index.csv")
COLS = ["meeting_key", "date", "body", "body_slug", "committee_ids", "kind",
        "legistar_meeting_ids", "legistar_status", "meeting_time", "n_bills", "n_steps",
        "n_agenda_items", "transcript_key", "transcript_url", "n_motions", "sources"]
SOURCE_ORDER = ["legistar", "actions", "agenda", "transcript"]


def read(name: str) -> list[dict]:
    p = os.path.join(PROCESSED, name)
    if not os.path.exists(p):
        return []
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def base_fn(fn: str) -> str:
    return fn.split("-")[0]


def build(steps: list[dict], legistar: list[dict], hearings: list[dict]) -> list[dict]:
    m: dict[str, dict] = {}

    def get(key: str, date: str) -> dict:
        if key not in m:
            m[key] = {"meeting_key": key, "date": date, "bodies": collections.Counter(),
                      "legistar": [], "status": [], "time": "", "bills": set(), "n_steps": 0,
                      "agenda": set(), "transcripts": [], "sources": set()}
        return m[key]

    for s in steps:
        key = s.get("meeting_key")
        if not key:
            continue
        r = get(key, s["date"])
        r["bodies"][s["body"]] += 1
        if s["source"] == "agenda":
            r["agenda"].add(s["file_number"])
            r["sources"].add("agenda")
        else:
            r["bills"].add(base_fn(s["file_number"]))
            r["n_steps"] += 1
            r["sources"].add("actions")
    for g in legistar:
        r = get(ids.meeting_key(g["meeting_date"], g["body"]), g["meeting_date"])
        r["bodies"][g["body"]] += 1
        if g["meeting_id"] not in r["legistar"]:
            r["legistar"].append(g["meeting_id"])
        r["status"].append(g.get("status", ""))
        r["time"] = r["time"] or g.get("meeting_time", "")
        r["sources"].add("legistar")
    for h in hearings:
        if not h.get("hearing_date"):
            continue
        r = get(ids.meeting_key(h["hearing_date"], h["committee"]), h["hearing_date"])
        r["bodies"][h["committee"]] += 1
        r["transcripts"].append(h)
        r["sources"].add("transcript")

    out = []
    for key in sorted(m):
        r = m[key]
        body = r["bodies"].most_common(1)[0][0]
        slug = ids.body_slug(body)
        t = r["transcripts"][0] if r["transcripts"] else {}
        status = r["status"]
        out.append({
            "meeting_key": key, "date": r["date"], "body": body, "body_slug": slug,
            "committee_ids": "" if slug == "council" else ";".join(
                i for i in ids.committee_ids(body) if i not in ("council", "mayor", "council_president")),
            "kind": "council" if slug == "council" else "committee",
            "legistar_meeting_ids": ";".join(r["legistar"]),
            # A session listed twice (one canceled, one rescheduled the same day) was held.
            "legistar_status": ("scheduled" if "scheduled" in status else status[0]) if status else "",
            "meeting_time": r["time"], "n_bills": len(r["bills"]), "n_steps": r["n_steps"],
            "n_agenda_items": len(r["agenda"]),
            "transcript_key": t.get("transcript_key", ""), "transcript_url": t.get("url", ""),
            "n_motions": sum(int(x.get("n_motions") or 0) for x in r["transcripts"]) if t else "",
            "sources": ";".join(s for s in SOURCE_ORDER if s in r["sources"]),
        })
    return out


def main() -> int:
    rows = build(read("bill_stage_events.csv"), read("meetings.csv"), read("committee_hearings.csv"))
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    kinds = collections.Counter(r["kind"] for r in rows)
    print(f"{OUT}: {len(rows)} meetings ({kinds['council']} Council sessions, {kinds['committee']} committee meetings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
