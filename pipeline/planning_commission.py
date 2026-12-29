"""City Planning Commission decisions on Council bills, matched to file numbers.

    python pipeline/planning_commission.py    # -> data/processed/planning_commission.csv

The Commission reviews zoning bills and some others, and can vote to take 45 more days. Two public sources tie its
decisions to bill numbers:

  letters     The Mayor sends Council the Commission's recommendations. Legistar files each letter as a
              COMMUNICATION whose title is the letter's text: "Bill Number 260700 - Not for approval". A letter gives
              the decision but not the date the Commission met.
  testimony   What Planning staff said when the bill came up in committee, with the Commission's meeting date
              (collect/commission_testimony.py -> data/planning_commission_testimony.csv).

Output, one row per decision on a bill, oldest first:

  file_number       the bill, without any -A
  decision          approved, approved_with_conditions, not_approved, extended (45 more days to review),
                    held, or scheduled (staff expected the Commission to take it up; no decision found)
  commission_date   the day the Commission met. Blank when only a letter records the decision
  expected_date     the meeting staff told Council to expect, when that is all we have
  letter_file, letter_date, letter_date_kind, letter_note, letter_url
                    letter_date_kind is `letter` (the date on it) or `filed` (the day Council received it, when the
                    text has no date). letter_note is the City's own wording; blank means the bill was listed with
                    no note, which the City uses for approval
  testimony_key, testimony_date, testimony_quote, testimony_url

A letter and a statement are joined into one row when they agree and the letter came within 75 days after the
Commission met. Nothing is inferred beyond that: a bill in neither source has no row.
Legistar's titles stop at 600 characters, which cuts off long letters. The bill a cut letter breaks off at is dropped,
unless its note is complete, and any bills after it are missing. For letters since October 2026 the agenda has the
full text.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
import sys

PROCESSED = os.path.join("data", "processed")
TESTIMONY = os.path.join("data", "planning_commission_testimony.csv")
OUT = os.path.join(PROCESSED, "planning_commission.csv")
FIELDS = ["file_number", "decision", "commission_date", "expected_date",
          "letter_file", "letter_date", "letter_date_kind", "letter_note", "letter_url",
          "testimony_key", "testimony_date", "testimony_quote", "testimony_url"]
SINCE = 2024          # this Council term; earlier letters use other wordings and have not been checked
CUT = 550             # a letter this long with no signature was cut off by Legistar's 600-character title
JOIN_DAYS = 75        # longest a letter can follow the Commission meeting it reports
EXPECTED_DAYS = 21    # the same, for a meeting staff only said was coming

MONTHS = ("January February March April May June July August September October November December").split()
DATE = r"(?P<month>" + "|".join(MONTHS) + r") (?P<day>\d{1,2})(?:st|nd|rd|th)?(?:,? (?P<year>20\d\d))?"
LETTER = re.compile(r"recommendations? of the City Planning Commission", re.I)
DATED = re.compile(r"^\W*(?P<month>" + "|".join(MONTHS) + r") (?P<day>\d{1,2}), (?P<year>20\d\d)\b")
SIGNED = re.compile(r"\b(?:Respectfully|Sincerely)\b.*", re.I | re.S)
NUMBER = re.compile(r"\b(\d{6})(?:-?A+)?\b")
VOTED = re.compile(r"\b(?:While )?the Commission vote", re.I)


def decision_of_note(note: str) -> str | None:
    """The decision a letter's note states; None for wording this doesn't know."""
    t = note.lower().strip(" .-")
    if not t or t == "approval":
        return "approved"
    if re.search(r"\bnot for approval\b", t):
        return "not_approved"
    if re.search(r"\b45\b.*\bdays?\b|extend its review", t):
        return "extended"
    if re.search(r"\bwith\b.*\b(?:amendments?|provisos?|conditions?|requests?)\b", t):
        return "approved_with_conditions"
    return None


def letter_items(text: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    """[(bill, decision, note)] for one letter's text, and the notes it could not read."""
    m = LETTER.search(text)
    if not m:
        return [], []
    body = text[m.end():]
    cut = len(text) >= CUT and not SIGNED.search(body)
    body = SIGNED.sub("", body)
    hits = list(NUMBER.finditer(body))
    items, unknown = [], []
    extending = False
    for i, h in enumerate(hits):
        before = body[hits[i - 1].end() if i else 0:h.start()]
        if VOTED.search(before):
            extending = bool(re.search(r"extend its review", before[VOTED.search(before).start():], re.I))
        after = body[h.end():hits[i + 1].start() if i + 1 < len(hits) else len(body)]
        after = after[:VOTED.search(after).start()] if VOTED.search(after) else after
        note = re.sub(r"\bBill (?:Number|No\.?|Nos\.?)\s*$", "", re.sub(r"\s+", " ", after).strip(" \u00b7\u2022"))
        note = re.sub(r"\bBill\s*(?:N\w*\.?)?\s*$", "", note.strip()).strip(" -\u2013,.;\u00b7")
        if extending:
            items.append((h[1], "extended", "Commission voted to extend its review 45 additional days"))
            continue
        decision = decision_of_note(note)
        # The letter breaks off here: with no whole note, the bill's decision could be the part that is missing.
        if cut and i == len(hits) - 1 and not VOTED.search(body[h.end():]) and decision in (None, "approved") \
                and not note.lower().startswith("approval"):
            continue
        if decision is None:
            unknown.append(f"{h[1]}: {note}")
            continue
        items.append((h[1], decision, note))
    return items, unknown


def letter_date(text: str, filed: str) -> tuple[str, str]:
    m = DATED.match(text)
    if m:
        return dt.date(int(m["year"]), MONTHS.index(m["month"]) + 1, int(m["day"])).isoformat(), "letter"
    return filed, "filed"


def iso(date: str) -> str:
    """'3/5/2026' or '2026-03-05' -> '2026-03-05'."""
    if re.match(r"\d{4}-", date):
        return date[:10]
    m, d, y = date.split("/")
    return f"{y}-{int(m):02d}-{int(d):02d}"


def days(a: str, b: str) -> int:
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def same(letter: dict, said: dict) -> bool:
    """Do a letter's line and a statement report one decision?"""
    a, b = letter["decision"], said["decision"]
    # "Held the case" is how staff described a 45-day extension; an unannotated line can stand for an approval
    # whose conditions staff spelled out.
    return a == b or (a == "extended" and b == "held") or (
        a == "approved" and not letter["letter_note"] and b == "approved_with_conditions")


def join(letters: list[dict], testimony: list[dict]) -> list[dict]:
    """One bill's rows: letters and statements, joined where they report the same decision."""
    rows = sorted(letters, key=lambda r: (r["letter_date"], r["letter_file"]))
    for t in sorted((t for t in testimony if t["decision"] != "scheduled"), key=lambda t: t["commission_date"]):
        said = {"commission_date": t["commission_date"], "testimony_key": t["transcript_key"],
                "testimony_date": t["hearing_date"], "testimony_quote": t["quote"], "testimony_url": t["url"]}
        # Staff repeat the sentence each time a bill comes up; the first time is enough.
        if any(r.get("commission_date") == t["commission_date"] for r in rows):
            continue
        near = [r for r in rows if not r.get("commission_date") and r.get("letter_date") and same(r, t)
                and 0 <= days(t["commission_date"], r["letter_date"]) <= JOIN_DAYS]
        if near:
            near[0].update(said)
            if near[0]["decision"] == "approved":
                near[0]["decision"] = t["decision"]
        else:
            rows.append({"file_number": t["file_number"], "decision": t["decision"], **said})
    for t in (t for t in testimony if t["decision"] == "scheduled"):
        said = {"expected_date": t["commission_date"], "testimony_key": t["transcript_key"],
                "testimony_date": t["hearing_date"], "testimony_quote": t["quote"], "testimony_url": t["url"]}
        if any(r.get("commission_date", "") >= t["commission_date"] for r in rows):
            continue
        # A letter sent by the day of the meeting reports an earlier one. The first letter soon after it most likely
        # reports this one, but the date stays "expected": the Commission could have taken the bill up another day.
        later = [r for r in rows if r.get("letter_date", "") > t["commission_date"]]
        if later and days(t["commission_date"], later[0]["letter_date"]) <= EXPECTED_DAYS:
            if not later[0].get("commission_date"):
                later[0].update(said)
        elif not later:
            rows.append({"file_number": t["file_number"], "decision": "scheduled", **said})
    return sorted(rows, key=lambda r: r.get("commission_date") or r.get("expected_date") or r["letter_date"])


def build(legislation: list[dict], agenda_items: list[dict], testimony: list[dict]) -> tuple[list[dict], list[str]]:
    full = {}
    for a in agenda_items:
        if len(a["title"]) > len(full.get(a["file_number"], "")):
            full[a["file_number"]] = a["title"]
    letters, unknown = {}, []
    for r in legislation:
        if r["type"] != "COMMUNICATION" or int(r["year"] or 0) < SINCE or not LETTER.search(r["title"]):
            continue
        text = max(r["title"], full.get(r["file_number"], ""), key=len)
        date, kind = letter_date(text, iso(r["file_created"]))
        items, bad = letter_items(text)
        unknown += [f"letter {r['file_number']}, {b}" for b in bad]
        lines = {}
        for bill, decision, note in items:
            # Letter 260887 lists its extension apart from the rest; an extension outranks a bare listing.
            if bill not in lines or decision == "extended":
                lines[bill] = (decision, note)
        for bill, (decision, note) in lines.items():
            letters.setdefault(bill, []).append({
                "file_number": bill, "decision": decision, "letter_file": r["file_number"], "letter_date": date,
                "letter_date_kind": kind, "letter_note": note, "letter_url": r["url"]})
    said = {}
    for t in testimony:
        said.setdefault(t["file_number"], []).append(t)
    rows = []
    for bill in sorted(set(letters) | set(said)):
        rows += join(letters.get(bill, []), said.get(bill, []))
    return rows, unknown


def read_csv(path: str) -> list[dict]:
    csv.field_size_limit(sys.maxsize)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main() -> int:
    rows, unknown = build(read_csv(os.path.join(PROCESSED, "legislation.csv")),
                          read_csv(os.path.join(PROCESSED, "agenda_items.csv")), read_csv(TESTIMONY))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, restval="", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"planning_commission.csv: {len(rows)} decisions on {len({r['file_number'] for r in rows})} bills")
    for u in unknown:
        print(f"::warning::Planning Commission {u!r} has wording this doesn't know; left out")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
