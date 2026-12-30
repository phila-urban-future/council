"""City Planning Commission decisions on Council bills, matched to file numbers.

    python pipeline/planning_commission.py    # -> data/processed/planning_commission.csv

The Commission reviews zoning bills and some others, and can vote to take 45 more days. Three public sources tie its
decisions to bill numbers:

  minutes     The Commission's own minutes: the meeting date, the motion, who moved it and the count. One record per
              meeting in planning_commission/ (collect/commission_minutes.py). The City posts them months late and
              some meetings are missing.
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
  basis             how the minutes record it: vote; administrative or in_accord (approved on a list, no vote shown);
                    listed_45_day (on the list for 45-day review, no vote shown). Blank when no minutes record it
  moved_by, seconded_by, tally
                    from the minutes. tally is the count they print, such as "6 yes, 2 absent"
  minutes_note      a mistake or oddity in the minutes that affects the row
  minutes_url       the City's PDF
  letter_file, letter_date, letter_date_kind, letter_note, letter_url
                    letter_date_kind is `letter` (the date on it) or `filed` (the day Council received it, when the
                    text has no date). letter_note is the City's own wording; blank means the bill was listed with
                    no note, which the City uses for approval
  testimony_key, testimony_date, testimony_quote, testimony_url
  disagreement      where the sources on this row, or on this bill at this meeting, contradict each other

Sources are joined into one row when they report the same decision and the letter came within 75 days after the
Commission met. Nothing is inferred beyond that: a bill in no source has no row.
Legistar's titles stop at 600 characters, which cuts off long letters. data/planning_commission_letters.csv has the full
text of the letters that were cut, copied from their Legistar pages; for letters since October 2026 the agenda has it.
In a cut letter with neither, the bill it breaks off at is dropped, unless its note is complete, and any bills after it
are missing.
"""
from __future__ import annotations

import csv
import datetime as dt
import glob
import os
import re
import sys
import tomllib

PROCESSED = os.path.join("data", "processed")
TESTIMONY = os.path.join("data", "planning_commission_testimony.csv")
LETTERS = os.path.join("data", "planning_commission_letters.csv")
MINUTES = "planning_commission"
OUT = os.path.join(PROCESSED, "planning_commission.csv")
FIELDS = ["file_number", "decision", "commission_date", "expected_date",
          "basis", "moved_by", "seconded_by", "tally", "minutes_note", "minutes_url",
          "letter_file", "letter_date", "letter_date_kind", "letter_note", "letter_url",
          "testimony_key", "testimony_date", "testimony_quote", "testimony_url", "disagreement"]
SINCE = 2024          # this Council term; earlier letters use other wordings and have not been checked
CUT = 550             # a letter this long with no signature was cut off by Legistar's 600-character title
JOIN_DAYS = 75        # longest a letter can follow the Commission meeting it reports
SLIP_DAYS = 7         # how far staff can misstate a meeting's date and still mean the one in the minutes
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


def letter_items(text: str, whole: bool = False) -> tuple[list[tuple[str, str, str]], list[str]]:
    """[(bill, decision, note)] for one letter's text, and the notes it could not read. `whole`: known not to be cut."""
    m = LETTER.search(text)
    if not m:
        return [], []
    body = text[m.end():]
    cut = not whole and len(text) >= CUT and not SIGNED.search(body)
    body = SIGNED.sub("", body)
    hits = list(NUMBER.finditer(body))
    items, unknown = [], []
    extending = reconsidering = False
    for i, h in enumerate(hits):
        before = body[hits[i - 1].end() if i else 0:h.start()]
        if VOTED.search(before):
            extending = bool(re.search(r"extend its review", before[VOTED.search(before).start():], re.I))
            reconsidering = bool(re.search(r"\breconsider\b", before[VOTED.search(before).start():], re.I))
        after = body[h.end():hits[i + 1].start() if i + 1 < len(hits) else len(body)]
        after = after[:VOTED.search(after).start()] if VOTED.search(after) else after
        note = re.sub(r"\bBill (?:Number|No\.?|Nos\.?)\s*$", "", re.sub(r"\s+", " ", after).strip(" \u00b7\u2022"))
        note = re.sub(r"\bBill\s*(?:N\w*\.?)?\s*$", "", note.strip()).strip(" -\u2013,.;\u00b7")
        if extending:
            items.append((h[1], "extended", "Commission voted to extend its review 45 additional days"))
            continue
        if reconsidering:
            items.append((h[1], "held", "Commission voted to reconsider this bill"))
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


GROUP = {"approved": "approved", "approved_with_conditions": "approved", "not_approved": "not_approved",
         "extended": "extended", "held": "extended"}
SAY = {"approved": "approved", "approved_with_conditions": "approved with conditions", "not_approved": "not for approval",
       "extended": "45 more days", "held": "held"}


def same(a: dict, b: dict) -> bool:
    """Do two sources report one decision? "Held the case" is how staff described a 45-day extension, and one source
    can leave out the conditions on an approval that another gives."""
    return GROUP[a["decision"]] == GROUP[b["decision"]]


def disagree(row: dict, words: str) -> None:
    row["disagreement"] = "; ".join(x for x in (row.get("disagreement"), words) if x)


def merge(row: dict, other: dict, source: str) -> None:
    """Add a second source to a row. Conditions stated by either source are kept."""
    a, b = row["decision"], other["decision"]
    if {a, b} == {"approved", "approved_with_conditions"}:
        # A letter's bare listing, or staff's short answer, just says less. A motion or a note that says "approval" differs.
        if row.get("minutes_url") and row.get("basis") == "vote" and a == "approved":
            disagree(row, f"The minutes say approved; the {source} says approved with conditions")
        elif row.get("minutes_url") and b == "approved":
            disagree(row, f"The minutes say approved with conditions; the {source} says approved")
        row["decision"] = "approved_with_conditions"
    row.update({k: v for k, v in other.items() if k not in ("file_number", "decision", "commission_date")})


def join(letters: list[dict], testimony: list[dict], minutes: list[dict] = ()) -> list[dict]:
    """One bill's rows: minutes, letters and statements, joined where they report the same decision."""
    rows = sorted((dict(m) for m in minutes), key=lambda r: r["commission_date"])
    for letter in sorted(letters, key=lambda r: (r["letter_date"], r["letter_file"])):
        filed = letter.pop("filed", letter["letter_date"])
        near = [r for r in rows if r.get("minutes_url") and same(r, letter)
                and 0 <= days(r["commission_date"], filed) <= JOIN_DAYS and days(letter["letter_date"], r["commission_date"]) <= SLIP_DAYS]
        fresh = [r for r in near if not r.get("letter_file")]
        if fresh:
            merge(fresh[-1], letter, "letter")
            if letter["letter_date"] < fresh[-1]["commission_date"]:
                disagree(fresh[-1], f"The letter is dated {letter['letter_date']}, before the vote in the minutes; Council got it {filed}")
        elif near:
            disagree(near[-1], f"Letter {letter['letter_file']} of {letter['letter_date']} lists the same decision again; "
                               "the minutes we have show no second one before it")
        else:
            rows.append(dict(letter))
    for t in sorted((t for t in testimony if t["decision"] != "scheduled"), key=lambda t: t["commission_date"]):
        said = {"decision": t["decision"], "testimony_key": t["transcript_key"],
                "testimony_date": t["hearing_date"], "testimony_quote": t["quote"], "testimony_url": t["url"]}
        # Staff repeat the sentence each time a bill comes up; the first time is enough.
        if any(r.get("commission_date") == t["commission_date"] and r.get("testimony_key") and same(r, t) for r in rows):
            continue
        met = [r for r in rows if r.get("minutes_url") and same(r, t) and not r.get("testimony_key")
               and abs(days(r["commission_date"], t["commission_date"])) <= SLIP_DAYS]
        near = [r for r in rows if not r.get("commission_date") and r.get("letter_date") and same(r, t)
                and 0 <= days(t["commission_date"], r["letter_date"]) <= JOIN_DAYS]
        if met:
            merge(met[0], said, "testimony")
            if met[0]["commission_date"] != t["commission_date"]:
                disagree(met[0], f"Staff told Council the meeting was on {t['commission_date']}; the minutes say {met[0]['commission_date']}")
        elif near:
            merge(near[0], said, "testimony")
            near[0]["commission_date"] = t["commission_date"]
        else:
            rows.append({"file_number": t["file_number"], "commission_date": t["commission_date"], **said})
    # A letter or statement left on its own beside minutes of the meeting it should be reporting contradicts them.
    for r in rows:
        if r.get("minutes_url"):
            continue
        source = "letter" if r.get("letter_file") else "testimony"
        when = r.get("commission_date") or r["letter_date"]
        met = [m for m in rows if m.get("minutes_url") and not same(m, r) and 0 <= days(m["commission_date"], when) <= EXPECTED_DAYS]
        if met:
            words = f"The minutes of {met[-1]['commission_date']} say {SAY[met[-1]['decision']]}; the {source} says {SAY[r['decision']]}"
            disagree(r, words)
            disagree(met[-1], words)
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


def minutes_rows(records: list[dict]) -> dict[str, list[dict]]:
    """bill -> its rows from the meeting records in planning_commission/."""
    out = {}
    for rec in records:
        for item in rec["items"]:
            for bill in item.get("file_numbers", []):
                out.setdefault(bill, []).append({
                    "file_number": bill, "decision": item["decision"], "commission_date": rec["meeting_date"],
                    "basis": item["basis"], "moved_by": item.get("moved_by", ""), "seconded_by": item.get("seconded_by", ""),
                    "tally": ", ".join(f"{item['tally'][k]} {k}" for k in ("yes", "no", "abstain", "recuse", "absent")
                                       if item.get("tally", {}).get(k)),
                    "minutes_note": item.get("note", ""), "minutes_url": rec["minutes_url"]})
    return out


def build(legislation: list[dict], agenda_items: list[dict], testimony: list[dict], minutes: list[dict] = (),
          letter_texts: list[dict] = ()) -> tuple[list[dict], list[str]]:
    whole = {r["file_number"]: r["text"] for r in letter_texts}
    full = {}
    for a in agenda_items:
        if len(a["title"]) > len(full.get(a["file_number"], "")):
            full[a["file_number"]] = a["title"]
    letters, unknown = {}, []
    for r in legislation:
        if r["type"] != "COMMUNICATION" or int(r["year"] or 0) < SINCE or not LETTER.search(r["title"]):
            continue
        text = whole.get(r["file_number"]) or max(r["title"], full.get(r["file_number"], ""), key=len)
        date, kind = letter_date(text, iso(r["file_created"]))
        items, bad = letter_items(text, r["file_number"] in whole)
        unknown += [f"letter {r['file_number']}, {b}" for b in bad]
        lines = {}
        for bill, decision, note in items:
            # Letter 260887 lists its extension apart from the rest; an extension outranks a bare listing.
            if bill not in lines or decision == "extended":
                lines[bill] = (decision, note)
        for bill, (decision, note) in lines.items():
            letters.setdefault(bill, []).append({
                "file_number": bill, "decision": decision, "letter_file": r["file_number"], "letter_date": date,
                "letter_date_kind": kind, "letter_note": note, "letter_url": r["url"],
                "filed": iso(r["file_created"])})
    said = {}
    for t in testimony:
        said.setdefault(t["file_number"], []).append(t)
    rows = []
    met = minutes_rows(minutes)
    for bill in sorted(set(letters) | set(said) | set(met)):
        rows += join(letters.get(bill, []), said.get(bill, []), met.get(bill, []))
    held = {rec["meeting_date"] for rec in minutes}
    for r in rows:
        when = r.get("commission_date") or r.get("expected_date")
        if when in held and not r.get("minutes_url"):
            disagree(r, f"The minutes of {when} don't list this bill")
    return rows, unknown


def read_csv(path: str) -> list[dict]:
    csv.field_size_limit(sys.maxsize)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_minutes(root: str = MINUTES) -> list[dict]:
    out = []
    for path in sorted(glob.glob(os.path.join(root, "*", "*.toml"))):
        with open(path, "rb") as f:
            out.append(tomllib.load(f))
    return out


def main() -> int:
    rows, unknown = build(read_csv(os.path.join(PROCESSED, "legislation.csv")),
                          read_csv(os.path.join(PROCESSED, "agenda_items.csv")), read_csv(TESTIMONY),
                          read_minutes(), read_csv(LETTERS))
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
