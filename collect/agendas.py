"""Council and committee agendas, and a log of when things first appear.

The weekly harvest is built around legislation; it never read meetings. This
reads Legistar's calendar for this month and next, every meeting's agenda PDF
and its meeting page, and publishes:

    data/processed/meetings.csv       one row per meeting (Council sessions and committees)
    data/processed/agenda_items.csv   one row per item on a meeting's agenda
    data/watch_log.csv                append-only: when each meeting, agenda, item,
                                      minutes and new file number was first seen

It runs hourly on weekdays (.github/workflows/watch.yml), so watch_log.csv is
how we learn when Council actually posts things: Legistar's agenda PDFs are
generated on request and carry no creation date.

Plain HTTP throughout. The calendar's period dropdown is a Telerik control, but
Legistar remembers the choice in a cookie (`Setting-30-Calendar Year`), so a GET
with that cookie set returns "Next Month" without a postback.

    python agendas.py            # refresh and write
    python agendas.py --dry-run  # print what changed, write nothing
"""
from __future__ import annotations

import csv
import hashlib
import html
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import polite

BASE = "https://phila.legistar.com/"
UA = "Mozilla/5.0 (compatible; CPUF-civic-record/1.0)"
PERIODS = ("This Month", "Next Month")
EASTERN = ZoneInfo("America/New_York")
OUT_MEETINGS = "data/processed/meetings.csv"
OUT_ITEMS = "data/processed/agenda_items.csv"
OUT_LOG = "data/watch_log.csv"

MEETING_FIELDS = ["meeting_id", "body", "meeting_date", "meeting_time", "location", "status", "note",
                  "agenda_printed_on", "agenda_sha256", "has_minutes", "n_items",
                  "detail_url", "agenda_url", "first_seen_utc", "agenda_first_seen_utc",
                  "previous_date", "previous_time", "moved_utc"]
ITEM_FIELDS = ["meeting_id", "body", "meeting_date", "section", "seq", "file_number", "type",
               "sponsor", "title", "action", "result", "first_seen_utc"]
LOG_FIELDS = ["seen_utc", "event", "meeting_id", "body", "meeting_date", "file_number", "detail"]


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get(url: str, cookie: str = "") -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Cookie": cookie} if cookie else {})})
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req, timeout=60).read()
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 + attempt * 5)


def text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


# ------------------------------------------------------------------ calendar

def status_of(time_cell: str, note: str) -> str:
    """canceled, postponed (put off, no new date yet) or scheduled. A recessed hearing did meet, so it stays
    scheduled."""
    said = f"{time_cell} {note}"
    if re.search(r"cancel", said, re.I):
        return "canceled"
    return "postponed" if re.search(r"postpone", said, re.I) else "scheduled"


def calendar(period: str) -> list[dict]:
    # A month with no meetings is still a calendar page; anything else stops the run.
    page = polite.checked(get(BASE + "Calendar.aspx",
                              cookie=f"Setting-30-Calendar Year={period}; Setting-30-Calendar Body=All").decode("utf-8", "ignore"),
                          "Calendar.aspx")
    out = []
    for row in re.findall(r'<tr class="rg(?:Alt)?Row".*?</tr>', page, re.S):
        cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        links = {text(t): html.unescape(h) for h, t in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', row, re.S)}
        detail = next((h for h in links.values() if h.startswith("MeetingDetail.aspx")), "")
        m = re.search(r"ID=(\d+)", detail)
        date = next((c for c in cells if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", c)), "")
        if not (m and date):
            continue
        tm = next((c for c in cells if re.fullmatch(r"\d{1,2}:\d{2} [AP]M|Canceled|Cancelled|Recessed|Postponed", c, re.I)), "")
        body = cells[0]
        # The body cell carries any notice ("This hearing has been CANCELLED.") after the name.
        note = ""
        for c in cells:
            if c != body and re.search(r"cancel|postpone|recess|PLEASE|NOTE", c, re.I) and len(c) > 15:
                note = c
        out.append({
            "meeting_id": m.group(1), "body": body,
            "meeting_date": datetime.strptime(date, "%m/%d/%Y").date().isoformat(),
            "meeting_time": tm if re.match(r"\d", tm) else "",
            "location": next((c for c in cells if "Room" in c or "City Hall" in c or "Remote" in c), ""),
            "status": status_of(tm, note),
            "note": note,
            "detail_url": BASE + detail,
            "agenda_url": BASE + links["Agenda"] if "Agenda" in links else "",
            "has_minutes": str("Minutes" in links).lower(),
        })
    return out


# ------------------------------------------------------------------ agenda PDF

FURNITURE = re.compile(r"^(City of Philadelphia\b.*|CITY COUNCIL Calendar for .*|.* Meeting Agenda .*\d{4}|"
                       r"Page \d+.*|Printed on .*|-\d+-)$")
HEADING = re.compile(r"^[A-Z][A-Z ,&/'()\-]{6,}$")


def agenda_items(pdf: bytes) -> tuple[list[dict], str]:
    """Items in agenda order with the section they sit under, and the
    "Printed on" date committee agendas carry."""
    with tempfile.NamedTemporaryFile(suffix=".pdf") as fh:
        fh.write(pdf)
        fh.flush()
        raw = subprocess.run(["pdftotext", "-layout", fh.name, "-"], capture_output=True,
                             text=True, check=True).stdout
    printed = re.search(r"Printed on (\d{1,2}/\d{1,2}/\d{4})", raw)
    items, section, cur = [], "", None
    for line in (re.sub(r"\s+", " ", l).strip() for l in raw.splitlines()):
        if not line or FURNITURE.match(line):
            continue
        m = re.match(r"^(\d{6}(?:-A+)?)\b\s*(.*)$", line)
        if m:
            cur = {"section": section, "file_number": m.group(1), "sponsor": "", "title": m.group(2)}
            items.append(cur)
            continue
        if HEADING.match(line) and not line.startswith("INTRODUCED BY"):
            section, cur = line.title(), None
            continue
        m = re.match(r"\d+ Items? for (\w+)", line)
        if m:
            section, cur = f"Items for {m.group(1)}", None
            continue
        if cur is None:
            continue
        if line.startswith("INTRODUCED BY:"):
            cur["sponsor"] = line.split(":", 1)[1].strip()
        elif line.startswith("Attachments:"):
            cur = None                       # committee agendas end an item with its attachments
        else:
            cur["title"] = (cur["title"] + " " + line).strip()
    for i, it in enumerate(items, 1):
        it["seq"] = i
        # A one-item committee agenda has no "1 Item for Discussion" heading.
        it["section"] = it["section"] or "Items for Discussion"
    return items, (datetime.strptime(printed.group(1), "%m/%d/%Y").date().isoformat() if printed else "")


def detail_items(url: str) -> dict[str, dict]:
    """The meeting page's legislation grid: type, title, and once the meeting
    has happened, the action and result."""
    page = polite.checked(get(url).decode("utf-8", "ignore"), url)
    out = {}
    for row in re.findall(r'<tr class="rg(?:Alt)?Row".*?</tr>', page, re.S):
        c = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(c) >= 9 and re.fullmatch(r"\d{6}(?:-A+)?", c[0]):
            out[c[0]] = {"type": c[4], "title": c[5], "action": c[6], "result": c[7]}
    return out


# ------------------------------------------------------------------ changes to a meeting we already had

def place(location: str) -> str:
    """The room, without the notice Legistar runs on after it ("Room 400, City Hall THIS HEARING HAS BEEN CANCELLED")."""
    return re.split(r"\s*\b(?:PLEASE|NOTE|THIS (?:HEARING|MEETING|SESSION))\b", location or "", maxsplit=1, flags=re.I)[0].strip(" .,")


def when(m: dict) -> str:
    return f"{m.get('meeting_date', '')} {m.get('meeting_time', '')}".strip()


def changes(old: dict, new: dict) -> list[tuple[str, str]]:
    """(log event, "before -> after") for what the calendar changed about a meeting."""
    out = []
    if (old.get("status") or "scheduled") != new["status"]:
        out.append(("status_changed", f"{old.get('status') or 'scheduled'} -> {new['status']}"))
    # A canceled meeting's row loses its time; that is the cancellation, not a move.
    timed = old.get("meeting_time") and new.get("meeting_time")
    if old.get("meeting_date") != new["meeting_date"] or (timed and old["meeting_time"] != new["meeting_time"]):
        out.append(("meeting_moved", f"{when(old)} -> {when(new)}"))
    a, b = place(old.get("location", "")), place(new.get("location", ""))
    if a and b and a != b:
        out.append(("location_changed", f"{a} -> {b}"))
    return out


def missing(meetings: dict[str, dict], listed: dict[str, dict], today: str) -> list[dict]:
    """Upcoming meetings we have that the calendar no longer shows."""
    return [m for mid, m in meetings.items()
            if mid not in listed and m["meeting_date"] > today and m.get("status") != "removed"]


def recheck(m: dict) -> dict:
    """What became of a meeting that left the calendar, from its own page: Legistar answers 410 for a deleted
    meeting. One moved past the calendar's two months still has a page, with the new date. Anything else (a
    calendar that did not load whole, an outage) leaves the meeting as it was."""
    try:
        page = get(m["detail_url"]).decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return {**m, "status": "removed"} if e.code == 410 else m
    except Exception:
        return m
    field = {k: text(v) for k, v in re.findall(r'id="ctl00_ContentPlaceHolder1_lbl(Date|Time)"[^>]*>([^<]*)', page)}
    try:
        date = datetime.strptime(field.get("Date", ""), "%m/%d/%Y").date().isoformat()
    except ValueError:
        return m
    tm = field.get("Time", "")
    return {**m, "meeting_date": date, "meeting_time": tm if re.match(r"\d", tm) else m.get("meeting_time", ""),
            "status": status_of(tm, "") if tm and not re.match(r"\d", tm) else m["status"]}


# ------------------------------------------------------------------ state

def load(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def base(file_number: str) -> str:
    # Legistar files a bill amended in committee as "-A"; the calendar uses either.
    return file_number.split("-")[0]


def known_files() -> set[str]:
    return {base(r["file_number"]) for r in load("data/processed/legislation.csv")}


def session_section(m: dict, f: str, d: dict, prev: dict | None, legislation: set[str]) -> str:
    """Section for an item that is on the meeting page but not the printed agenda.

    At a Council session those are bills introduced that day, but also bills
    reported out of committee and read for the first time. The clerk's action
    ("Introduced and Referred", "READ AND FILED") settles it once entered,
    hours or days later; until then a file number Legistar had never shown us
    is the introduction. Recomputed every run so the action can correct it.
    """
    if m["body"] != "CITY COUNCIL":
        return (prev or {}).get("section") or "Not on printed agenda"
    action = d.get("action", "")
    if action.lower().startswith("introduced"):
        return "Introduced at session"
    if action:
        return "Other session business"
    if (prev or {}).get("section") == "Introduced at session" or base(f) not in legislation:
        return "Introduced at session"
    return "Other session business"


def refresh(dry_run: bool) -> None:
    ts = now()
    meetings = {m["meeting_id"]: m for m in load(OUT_MEETINGS)}
    items = {(i["meeting_id"], i["file_number"]): i for i in load(OUT_ITEMS)}
    log, legislation = [], known_files()
    # A file number is new once, whether the first run (baseline_) or a later one saw it.
    # The 2026-10-29 20:05Z run re-logged the 26 baseline numbers before that
    # was the rule; dedupe() drops those rows.
    old_log = dedupe(load(OUT_LOG))
    logged_new = {r["file_number"] for r in old_log if r["event"].endswith("new_file_number")}

    # The first run sees everything at once; those rows say what existed then,
    # not when it appeared, so they're marked and timing analysis skips them.
    baseline = not os.path.exists(OUT_LOG)

    def event(kind, m, file_number="", detail=""):
        log.append({"seen_utc": ts, "event": ("baseline_" if baseline else "") + kind, "meeting_id": m["meeting_id"], "body": m["body"],
                    "meeting_date": m["meeting_date"], "file_number": file_number, "detail": detail})

    def note_changes(old, m, row):
        for kind, detail in changes(old, m):
            event(kind, m, detail=detail)
            if kind == "meeting_moved":
                row.update(previous_date=old["meeting_date"], previous_time=old.get("meeting_time", ""), moved_utc=ts)

    listed = {}
    for period in PERIODS:
        for m in calendar(period):
            listed[m["meeting_id"]] = m
        time.sleep(0.5)

    for mid, m in sorted(listed.items(), key=lambda kv: kv[1]["meeting_date"]):
        old = meetings.get(mid)
        row = {**(old or {}), **m}
        row.setdefault("first_seen_utc", ts)
        if not old:
            event("meeting_listed", m, detail=f"{m['meeting_time']} {m['location']}".strip())
        else:
            note_changes(old, m, row)
        if old and old.get("has_minutes") != "true" and m["has_minutes"] == "true":
            event("minutes_posted", m)

        agenda = []
        if m["agenda_url"]:
            pdf = get(m["agenda_url"])
            # Legistar serves a stub PDF before the clerk publishes; an agenda counts
            # once it names at least one file number.
            agenda, printed = agenda_items(pdf)
            if agenda:
                digest = hashlib.sha256(pdf).hexdigest()
                if not row.get("agenda_first_seen_utc"):
                    row["agenda_first_seen_utc"] = ts
                    event("agenda_posted", m, detail=f"{len(agenda)} items; printed {printed or '?'}")
                elif row.get("agenda_sha256") != digest:
                    event("agenda_changed", m, detail=f"{len(agenda)} items")
                row["agenda_sha256"], row["agenda_printed_on"] = digest, printed
            time.sleep(0.5)

        detail = detail_items(m["detail_url"])
        time.sleep(0.5)
        by_file = {a["file_number"]: a for a in agenda}
        for f in list(by_file) + [f for f in detail if f not in by_file]:
            a, d = by_file.get(f, {}), detail.get(f, {})
            key = (mid, f)
            prev = items.get(key)
            items[key] = {
                "meeting_id": mid, "body": m["body"], "meeting_date": m["meeting_date"],
                "section": a.get("section") or session_section(m, f, d, prev, legislation),
                "seq": a.get("seq") or (prev or {}).get("seq", ""),
                "file_number": f, "type": d.get("type", (prev or {}).get("type", "")),
                "sponsor": a.get("sponsor") or (prev or {}).get("sponsor", ""),
                # The PDF's title first: the meeting page renders some characters as "?".
                "title": a.get("title") or d.get("title", ""),
                "action": d.get("action", ""), "result": d.get("result", ""),
                "first_seen_utc": (prev or {}).get("first_seen_utc", ts),
            }
            if not prev:
                event("item_added", m, f, items[key]["section"])
            if base(f) not in legislation and f not in logged_new:
                # On the Thursday session's page, introduced bills appear here
                # before the weekly harvest has them.
                event("new_file_number", m, f, items[key]["title"][:200])
                logged_new.add(f)
        row["n_items"] = sum(1 for k in items if k[0] == mid)
        meetings[mid] = row

    for old in missing(meetings, listed, datetime.now(EASTERN).date().isoformat()):
        m = recheck(old)
        row = dict(m)
        note_changes(old, m, row)
        meetings[m["meeting_id"]] = row
        time.sleep(0.5)
    for key, item in items.items():
        # Items a later agenda dropped were not rewritten above; keep them on their meeting's date.
        if key[0] in meetings:
            item["meeting_date"] = meetings[key[0]]["meeting_date"]

    for e in log:
        print(f"{e['event']:<16} {e['meeting_date']} {e['body'][:40]:<40} {e['file_number']} {e['detail'][:60]}")
    print(f"{len(listed)} meetings listed, {len(log)} events")
    if dry_run:
        return
    write(OUT_MEETINGS, sorted(meetings.values(), key=lambda r: (r["meeting_date"], r["body"])), MEETING_FIELDS)
    write(OUT_ITEMS, sorted(items.values(), key=lambda r: (r["meeting_date"], r["body"], int(r["seq"] or 9999), r["file_number"])), ITEM_FIELDS)
    write(OUT_LOG, old_log + log, LOG_FIELDS)


def dedupe(log: list[dict]) -> list[dict]:
    """The log minus any repeat new_file_number for an already-logged file."""
    seen, out = set(), []
    for r in log:
        if r["event"].endswith("new_file_number"):
            if r["file_number"] in seen:
                continue
            seen.add(r["file_number"])
        out.append(r)
    return out


def write(path: str, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    refresh(dry_run="--dry-run" in sys.argv)
