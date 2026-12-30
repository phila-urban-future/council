"""Public meetings of built environment bodies other than City Council.

    python collect/public_meetings.py            # -> data/processed/public_meetings.csv
    python collect/public_meetings.py --dry-run  # print what changed, write nothing

Council and its committees stay in agendas.py. This collects dates, times, places and agenda links only; it does
not read agenda contents. Where Civus already publishes a body's meetings we take its Atom feed rather than
collect them again.

    City Planning Commission,   the City's event calendar on each department's page; agenda links from the
    Civic Design Review,        department's public meetings page where it posts them
    Historical Commission and
    its committees, Art
    Commission
    Zoning Board of Adjustment  Civus (https://civus.org/this-week/feed.xml), about two weeks ahead

Rows accumulate. A meeting that disappears from its source before it is held is marked removed. A source that
fails or lists nothing leaves its rows as they were, and the script exits 1 after writing the others.
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "data", "processed", "public_meetings.csv")
UA = "CPUF-civic-record/1.0"
EASTERN = ZoneInfo("America/New_York")
DEPARTMENTS = "https://www.phila.gov/departments/"
PAGES = [DEPARTMENTS + d + "/" for d in (
    "philadelphia-city-planning-commission", "philadelphia-historical-commission", "philadelphia-art-commission")]
CIVUS_FEED = "https://civus.org/this-week/feed.xml"
COLS = ["meeting_id", "body", "body_slug", "meeting_date", "meeting_time", "location", "status", "note",
        "source", "source_url", "agenda_url", "first_seen_utc", "agenda_first_seen_utc"]
BODIES = {
    "planning_commission": "City Planning Commission",
    "civic_design_review": "Civic Design Review Committee",
    "zoning_board": "Zoning Board of Adjustment",
    "historical_commission": "Philadelphia Historical Commission",
    "architectural_committee": "Historical Commission Architectural Committee",
    "historic_designation_committee": "Historical Commission Committee on Historic Designation",
    "art_commission": "Philadelphia Art Commission",
    "sign_streetery_committee": "Sign and Streetery Committee",
}
# First match in an event's title wins: committees before the commission whose name they carry.
EVENT_TITLES = [
    ("Civic Design Review", "civic_design_review"), ("Planning Commission", "planning_commission"),
    ("Architectural Committee", "architectural_committee"), ("Historic Designation", "historic_designation_committee"),
    ("Historical Commission monthly", "historical_commission"), ("Art Commission", "art_commission"),
    ("Streetery", "sign_streetery_committee"),
]
MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}


def meeting(slug: str, start: dt.datetime, source: str, source_url: str, location: str = "", note: str = "") -> dict:
    start = start.astimezone(EASTERN)
    return {"meeting_id": f"{start:%Y-%m-%d}-{slug}-{start:%H%M}", "body": BODIES[slug], "body_slug": slug,
            "meeting_date": f"{start:%Y-%m-%d}", "meeting_time": start.strftime("%I:%M %p").lstrip("0"),
            "location": location, "status": "scheduled", "note": note, "source": source, "source_url": source_url,
            "agenda_url": ""}


def parse_calendar(page: str, url: str) -> list[dict]:
    """The Simple Calendar events on a phila.gov department page."""
    out = {}
    for block in re.split(r'class="reveal reveal--calendar"', page)[1:]:
        title = re.search(r'class="simcal-event-title"[^>]*>([^<]+)<', block)
        start = re.search(r'itemprop="startDate" content="([^"]+)"', block)
        if not title or not start:
            continue
        name = html.unescape(title.group(1))
        slug = next((slug for words, slug in EVENT_TITLES if words in name), None)
        if not slug:
            continue
        address = re.search(r'itemprop="address" content="([^"]+)"', block)
        address = html.unescape(address.group(1)) if address else ""
        m = meeting(slug, dt.datetime.fromisoformat(start.group(1)), "phila.gov", url,
                    address if re.search(r"\d", address) else "")
        out[m["meeting_id"]] = m
    return list(out.values())


def agenda_key(name: str) -> tuple[str, str] | None:
    """(body slug, YYYY-MM-DD or YYYY-MM) from an agenda's file name, lower case."""
    if "agenda" not in name:
        return None
    slug = next((slug for word, slug in [("cdr", "civic_design_review"), ("pcpc", "planning_commission"),
                                         ("streetery", "sign_streetery_committee"),
                                         ("art-commission", "art_commission")] if word in name), None)
    words = re.search(r"(%s)[-_](?:(\d{1,2})[-_])?(20\d\d)" % "|".join(MONTHS), name)
    digits = re.search(r"(20\d\d)\.?(\d\d)\.?(\d\d)", name)
    if not slug:
        return None
    if words:
        day = f"-{int(words.group(2)):02d}" if words.group(2) else ""
        return slug, f"{words.group(3)}-{MONTHS[words.group(1)]:02d}{day}"
    if digits:
        return slug, "-".join(digits.groups())
    return None


def parse_agendas(page: str) -> dict[tuple[str, str], str]:
    out = {}
    for url in re.findall(r'href="(https://www\.phila\.gov/media/[^"]+\.pdf)"', page):
        key = agenda_key(url.rsplit("/", 1)[1].lower())
        if key:
            out.setdefault(key, url)
    return out


def parse_civus(feed: str) -> list[dict]:
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in ET.fromstring(feed).findall("a:entry", ns):
        ident = e.findtext("a:id", "", ns)
        found = re.search(r"#zba-(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)Z$", ident)
        if not found:
            continue
        start = dt.datetime.fromisoformat(found.group(1) + "+00:00")
        link = e.find("a:link", ns)
        out.append(meeting("zoning_board", start, "civus", "" if link is None else link.get("href", ""),
                           note=e.findtext("a:summary", "", ns)))
    return out


def attach_agendas(meetings: list[dict], agendas: dict) -> None:
    for m in meetings:
        day = m["meeting_date"]
        m["agenda_url"] = agendas.get((m["body_slug"], day)) or agendas.get((m["body_slug"], day[:7])) or ""


def merge(old: list[dict], new: list[dict], read: set[str], now: str) -> list[dict]:
    """old rows plus this check's meetings. `read` is the sources that answered."""
    today = dt.datetime.fromisoformat(now.replace("Z", "+00:00")).astimezone(EASTERN).date().isoformat()
    rows = {r["meeting_id"]: dict(r) for r in old}
    horizon: dict[str, str] = {}
    for m in new:
        horizon[m["body_slug"]] = max(horizon.get(m["body_slug"], ""), m["meeting_date"])
        have = rows.get(m["meeting_id"], {})
        row = {**{c: "" for c in COLS}, **m}
        row["first_seen_utc"] = have.get("first_seen_utc") or now
        row["agenda_url"] = m["agenda_url"] or have.get("agenda_url", "")
        row["agenda_first_seen_utc"] = have.get("agenda_first_seen_utc") or (now if row["agenda_url"] else "")
        rows[m["meeting_id"]] = row
    listed = {m["meeting_id"] for m in new}
    for key, r in rows.items():
        # Only within the dates the source still shows: past its horizon, absence says nothing.
        if (key not in listed and r["source"] in read and today < r["meeting_date"]
                <= horizon.get(r["body_slug"], "")):
            r["status"] = "removed"
    return sorted(rows.values(), key=lambda r: r["meeting_id"])


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 + attempt * 5)
    raise AssertionError("unreachable")


def phila_meetings(page: str) -> list[dict]:
    meetings = parse_calendar(fetch(page), page)
    attach_agendas(meetings, parse_agendas(fetch(page + "public-meetings/")))
    return meetings


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = []
    if os.path.exists(OUT):
        with open(OUT, newline="", encoding="utf-8") as fh:
            old = list(csv.DictReader(fh))
    new, read, failed = [], set(), []
    sources = [("phila.gov", page, lambda page=page: phila_meetings(page)) for page in PAGES]
    sources.append(("civus", CIVUS_FEED, lambda: parse_civus(fetch(CIVUS_FEED))))
    for source, url, get in sources:
        try:
            got = get()
            if not got:
                raise ValueError("no meetings listed")
        except Exception as e:  # one page down must not cost the others
            failed.append(f"{url}: {e}")
            continue
        new += got
        read.add(source)
    rows = merge(old, new, read, now)
    before = {r["meeting_id"]: r for r in old}
    for r in rows:
        if r != before.get(r["meeting_id"]):
            print(("new " if r["meeting_id"] not in before else "changed ") + r["meeting_id"], r["status"])
    if "--dry-run" not in sys.argv and rows:
        with open(OUT, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    for line in failed:
        print(f"::warning::public meetings, {line}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
