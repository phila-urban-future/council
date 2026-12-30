"""The City Planning Commission's own minutes, one record per meeting.

    python collect/commission_minutes.py --pdfs DIR --urls FILE --out build/planning_commission.ndjson
    npx -y gitsheets-axi@2.11.0 upsert planning_commission < build/planning_commission.ndjson

Run by hand when the City posts new minutes (it posts them months later, as PDFs with no feed). DIR holds
the PDFs, and FILE lists their addresses on phila.gov, one a line. Needs `pdftotext` (poppler).

The minutes end with sign-in sheets that carry the public's email addresses and phone numbers, and with their letters.
Neither the PDFs nor their text belongs in this repository. This keeps only what the Commission did: the bills and
other items it voted on, who moved and seconded, how each commissioner voted, and the lists it cleared without a vote.

Two layouts. Since September 2024 each item ends in ITEM / MOTION / MOVED BY / SECONDED BY and a table of votes. Before
that the minutes are prose: "Motion duly made by Commissioner A and seconded by Commissioner B ... polled the
Commission for the vote: ... Motion carried ... (8-0)".

`basis` says how firm a decision is:
  vote                   the Commission moved and voted on it
  administrative         on the list of items for administrative approval; the minutes show no vote
  in_accord              on the list of items in accord with previous policy; the minutes show no vote
  listed_45_day          on the list of items for 45-day review; the minutes show no vote

The minutes have mistakes. FIXES corrects those another source settles, and says so in the record's `note`. A table whose
marks don't add up to its printed totals keeps the marks and gets a note; nothing is adjusted to fit.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys

MONTHS = ("January February March April May June July August September October November December").split()

# Every spelling the minutes use, by last name, to one name per commissioner.
PEOPLE = {
    "Hall": "Altoro Hall", "Persico": "Emily Persico", "Beauvais": "Darwin Beauvais", "Brown": "Tavare Brown", "Browm": "Tavare Brown", "Clinton": "Brian Clinton",
    "Eiding": "Patrick Eiding", "Eding": "Patrick Eiding", "Flynn": "Kevin Flynn", "Gaston": "Cheryl Gaston",
    "Gonzalez": "Maria Gonzalez", "Gonzales": "Maria Gonzalez", "Grady": "Kathleen Grady", "Johns": "Michael Johns",
    "Lawrence": "Jessie Lawrence", "Lee": "Joyce Lee", "Mondlak": "John Mondlak", "Palmer": "Labaron Palmer",
    "Powers": "Dan Powers", "Suleta": "Sharon Suleta", "Summerville": "Dawn Summerville", "Syrnick": "Joseph Syrnick",
    "Theil": "Adam Thiel", "Thiel": "Adam Thiel", "Threatt": "Darlene Threatt", "Valle": "Ximena Valle",
    "Vallel": "Ximena Valle", "Vincent": "Stephen St. Vincent", "Willson": "Salim Wilson", "Wilson": "Salim Wilson",
    "Thomas": "Woods Thomas",
}
LAST = re.compile(r"\b(" + "|".join(sorted(PEOPLE, key=len, reverse=True)) + r")\b")
CHOICES = ["yes", "no", "abstain", "recuse", "absent"]
COLUMNS = dict(zip((317, 355, 398, 448, 506), CHOICES))     # where the City's form usually prints each column, in points
HEADS = dict(zip(("Yes", "No", "Abstain", "Recuse", "Absent"), CHOICES))

BILL = re.compile(r"\b(2[3-9]\d{4})\b")
LISTED = re.compile(r"\bBills?\b\s*(?:Nos?\.?)?\s*#?\s*(2[3-9]\d{3,4})\s*:", re.I)
LISTS = [("listed_45_day", re.compile(r"^\W*(?:items? for )?45[- ]day review\s*$", re.I)),
         ("in_accord", re.compile(r"^\W*(?:items? )?in accord with previous policy\s*$", re.I)),
         ("administrative", re.compile(r"^\W*(?:I\.\s*)?items? for administrative approval\s*$", re.I))]
LIST_ENDS = re.compile(r"^\W*(?:AGENDA|Item\s*#?\s*\d.*|(?:\d+\.\s*)?Action Items?\b.*|START TIME.*|SUMMARY)\s*$|recommendation", re.I)
SIGN_IN = re.compile(r"User Name \(Original|^\s*#?\s*Question\s+Asker Name", re.M)

# (meeting, bill or title as printed) -> what to change, and why. Only where another source settles it.
HELD = ("The motion is printed as \"Approval\", but staff had recommended 45 more days, the May 21, 2026 minutes say the bill "
        "was held for 45 days at this meeting, and the Mayor's April 17 letter lists it as extended.")
CAPITAL = "matched by title, and the Mayor's letter of the same day lists the bill."
FIXES = {
    ("2024-04-18", "240242"): {"note": "The motion was to accept staff's recommendation of not for approval; the next line of the minutes says \"approval\". "
                                       "The minutes' own summary and the Mayor's letter say not for approval."},
    ("2025-11-20", "250848"): {"note": "The December 4, 2025 minutes say Council could move this bill without waiting, because it was introduced more than "
                                       "30 days before the Commission first heard it, and that the Commission's approval was presumed."},
    ("2025-02-20", "Zoning Bill #2540041"): {"bills": ["250041"], "note": "Printed as 2540041 beside the vote; the item's heading says 250041."},
    ("2025-03-20", "250159"): {"bills": ["250149"], "note": "Printed as 250159 beside the vote; the item's heading and the Mayor's letter say 250149."},
    ("2026-06-11", "Amended Fiscal Year 27 Capital Budget"): {"bills": ["260200"], "note": "The minutes give no bill number; " + CAPITAL},
    ("2026-06-11", "Amended Fiscal Years 27-32 Capital Program"): {"bills": ["260201"], "note": "The minutes give no bill number; " + CAPITAL},
    ("2026-04-16", "260238"): {"decision": "extended", "note": HELD},
    ("2026-04-16", "260239"): {"decision": "extended", "note": HELD},
}
# A bill on a list whose number is misprinted: (meeting, as printed) -> the bill.
MISPRINTS = {("2024-05-16", "24033"): "240333"}
# Meeting date as the heading prints it -> the real one, and why.
DATES = {"2026-07-19": ("2026-07-16", "The heading says July 19, a Sunday. The sign-in sheet in the same minutes is dated July 16.")}


def words(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\ufb00", "ff").replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\ufb03", "ffi")).strip()


def person(text: str) -> str | None:
    m = LAST.search(text)
    return PEOPLE[m[1]] if m else None


def decision_of(motion: str) -> str | None:
    """The decision a motion's words state, for a motion that carried."""
    t = motion.lower()
    if re.search(r"\b45\b", t):
        return "extended"
    if re.search(r"\bnot for approval\b", t):
        return "not_approved"
    if re.search(r"approv\w*,? with\b", t):
        return "approved_with_conditions"
    if "approv" in t:
        return "approved"
    return None


def meeting_date(text: str, name: str) -> str:
    """The date in the heading. The PDFs' names are often wrong."""
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\s*,?\s*(20\d\d)?", text[:900], re.I)
    year = m[3] or re.search(r"20\d\d", name)[0]
    return dt.date(int(year), [x.lower() for x in MONTHS].index(m[1].lower()) + 1, int(m[2])).isoformat()


def tables(boxes: str) -> list[tuple[list[dict], dict, bool]]:
    """Every ITEM's votes, printed totals, and whether one name carries two marks, from `pdftotext -bbox`.

    Read by position on the page: in the plain text a page number inside a table shifts the columns after it.
    """
    page, ws = 0, []
    for line in boxes.splitlines():
        page += "<page " in line
        m = re.search(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', line)
        if m:
            ws.append(((float(m[1]) + float(m[3])) / 2, page * 2000 + (float(m[2]) + float(m[4])) / 2, html.unescape(m[5])))
    ws.sort(key=lambda w: w[1])       # some PDFs store a table column by column
    starts = [i for i, w in enumerate(ws) if w[2] == "ITEM:"]
    out = []
    for n, s in enumerate(starts):
        block = ws[s:starts[n + 1] if n + 1 < len(starts) else len(ws)]
        vote = next((i for i, w in enumerate(block) if w[2] == "VOTE"), len(block))
        # The April 2026 minutes print no total row; the table then ends where the next item starts.
        end = next((i for i, w in enumerate(block) if i > vote and w[2] in ("Total", "Item", "Action", "ADJOURNMENT")), len(block) - 1)
        total_y = block[end][1]
        cols = {w[0]: HEADS[w[2]] for w in block[vote:vote + 9] if w[2] in HEADS}
        cols = cols if len(cols) == 5 else COLUMNS
        left = min(cols) - 27
        rows = [w for w in block[vote:] if w[1] < total_y - 5]
        names = [(w[1], PEOPLE[re.sub(r"\W", "", w[2])]) for w in rows if w[0] < 230 and re.sub(r"\W", "", w[2]) in PEOPLE]
        marks = sorted((w[1], cols[min(cols, key=lambda c: abs(c - w[0]))]) for w in rows if w[2] in "xX" and w[0] > left)
        votes, twice = {}, False
        for y, how in marks:
            near = min(names, key=lambda k: abs(k[0] - y), default=None)
            if near is None or near[1] in votes:
                twice = True
            else:
                votes[near[1]] = how
        totals = {cols[min(cols, key=lambda c: abs(c - w[0]))]: int(w[2]) for w in block[vote:]
                  if block[end][2] == "Total" and abs(w[1] - total_y) < 5 and w[2].isdigit() and w[0] > left}
        out.append(([{"name": k, "vote": v} for k, v in votes.items()], totals, twice))
    return out


def from_tables(text: str, boxes: str) -> list[dict]:
    items, marked = [], tables(boxes)
    starts = [m.start() for m in re.finditer(r"^\s*ITEM:", text, re.M)]
    for i, s in enumerate(starts):
        block = text[s:starts[i + 1] if i + 1 < len(starts) else len(text)]
        m = re.match(r"\s*ITEM:(?P<item>.*?)^\s*MOTION:(?P<motion>.*?)^\s*MOVED BY:(?P<moved>.*?)^\s*SECONDED BY:(?P<second>.*?)^\s*VOTE\b",
                     block, re.S | re.M)
        if not m:
            continue
        votes, totals, twice = marked[i]
        before = text[starts[i - 1] if i else 0:s]
        rec = re.findall(r"staff\s+recommends?:?(.{0,160})", words(before), re.I)
        items.append({"title": words(m["item"]), "motion": words(re.sub(r"\d\d:\d\d:\d\d", "", m["motion"])),
                      "moved_by": person(m["moved"]), "seconded_by": person(m["second"]), "votes": votes, "totals": totals,
                      "basis": "vote", "_staff": rec[-1] if rec else "",
                      **({"note": "One commissioner is marked twice in the minutes; the first mark is kept."} if twice else {})})
    return items


def from_prose(text: str) -> list[dict]:
    items = []
    body = re.split(r"^\s*SUMMARY\s*$", text, flags=re.M)[0]
    body = words(re.sub(r"(?m)^\s*(?:PCPC Minutes.*|\d{1,2}|\d+/\d+/\d+)\s*$", "", body))
    for m in re.finditer(r"Motion duly made by (.{0,60}?) and seconded by (Commissioner (?:\w+ )?\w+)((?:(?!Motion carried).)*)"
                         r"Motion carried((?:(?!Motion duly made).)*?\((\d+)-(\d+)\)[^.]*\.?(?: Commissioner \w+ recused \w+ from this item\.)?)", body):
        inner = m[3]
        again = inner.rfind("Motion duly made by ")          # an earlier motion failed or died; the last one carried
        moved, second, note = m[1], m[2], None
        if again >= 0:
            n = re.match(r"Motion duly made by (.{0,60}?) and seconded by (Commissioner (?:\w+ )?\w+)(.*)", inner[again:])
            moved, second, inner, note = n[1], n[2], n[3], "An earlier motion on this item did not carry."
        roll = re.search(r"polled the Commission for the vote: ?(.*)", inner)
        names = roll[1] if roll else ""
        votes = []
        for sentence in re.split(r"(?<=\.) ", names):
            how = "abstain" if "abstained" in sentence else "recuse" if "recused" in sentence else "no" if "voted nay" in sentence else "yes"
            votes += [{"name": PEOPLE[x], "vote": how} for x in LAST.findall(sentence)]
        votes += [{"name": PEOPLE[x], "vote": "recuse"} for x in re.findall(r"Commissioner (\w+) recused", m[4])]
        head = body[:m.start()]
        a = [x for x in re.finditer(r"Action Items?\b", head)][-1]
        bills = BILL.findall(re.split(r"Introduced by|Presented by|Amending|To amend|Authorizing|An Ordinance", head[a.start():], maxsplit=1)[0])
        one = re.findall(r"(?:motion for Bill|for Zoning Bill No\.) (\d{6})", head[a.start():])
        words_of = re.split(r"(?:Chair\w*|Vice Chair|Acting Chair) \w+ polled", inner)[0]
        if "adjourn" in words_of:
            continue
        title = re.split(r"\(?Presented by", re.sub(r"^Action Items?:?\s*", "", head[a.start():]), maxsplit=1, flags=re.I)[0]
        items.append({"title": title[:400], "motion": words(re.sub(r"\(\d\d:\d\d:\d\d\)", "", words_of)).strip(" ."), "moved_by": person(moved),
                      "seconded_by": person(second), "votes": votes, "totals": {"yes": int(m[5]), "no": int(m[6])},
                      "basis": "vote", "bills": [one[-1]] if one else bills, "_staff": "", **({"note": note} if note else {})})
    return items


def from_lists(text: str, date: str) -> list[dict]:
    """Bills on the lists the Commission clears without a vote."""
    items, basis, seen = [], None, set()
    for line in re.split(r"^\s*SUMMARY\s*$", text, flags=re.M)[0].splitlines():
        kind = next((k for k, rx in LISTS if rx.match(line)), None)
        if kind:
            basis = kind
        elif LIST_ENDS.search(line):
            basis = None
        elif basis:
            for bill in LISTED.findall(line):
                bill = MISPRINTS.get((date, bill), bill)
                if bill not in seen:
                    seen.add(bill)
                    items.append({"bills": [bill], "basis": basis})
    return items


def record(text: str, boxes: str, url: str) -> tuple[dict, list[str]]:
    """One meeting's record, and what a person should look at."""
    cut = SIGN_IN.search(text)
    text = text[:cut.start()] if cut else text
    name = os.path.basename(url)
    date, warn = meeting_date(text, name), []
    rec = {"meeting_date": date, "minutes_url": url, "items": []}
    if date in DATES:
        rec["meeting_date"], rec["note"] = DATES[date]
        date = rec["meeting_date"]
    listed = from_lists(text, date)
    voted = from_tables(text, boxes) or from_prose(text)
    for raw in listed + voted:
        title = raw.get("title", "")
        if re.search(r"Minutes|Nominat|Meeting Dates|Revision of the Agenda", title) and not BILL.search(title):
            continue
        bills = raw.get("bills") if "bills" in raw else BILL.findall(title.split("(approved")[0])
        fix = FIXES.get((date, bills[0] if bills else words(title)), {})
        bills = fix.get("bills", bills)
        item = {"seq": len(rec["items"]) + 1, "basis": raw["basis"]}
        if bills:
            item["file_numbers"] = bills
        else:
            item["title"] = words(title)[:200]
        if raw["basis"] == "vote":
            item["decision"] = fix.get("decision") or decision_of(raw["motion"])
            item["motion"] = raw["motion"][:200]
            for k in ("moved_by", "seconded_by"):
                if raw[k]:
                    item[k] = raw[k]
            counted = collections.Counter(v["vote"] for v in raw["votes"])
            printed = {k: v for k, v in raw["totals"].items() if v}
            item["tally"] = printed or dict(counted)
            if raw["votes"]:
                item["votes"] = raw["votes"]
            notes = [raw["note"]] if raw.get("note") else []
            prose = "absent" not in printed and not any(v["vote"] == "absent" for v in raw["votes"])
            if prose and counted and (counted["yes"], counted["no"]) == (raw["totals"].get("yes", 0), raw["totals"].get("no", 0)):
                item["tally"] = dict(counted)       # the names add abstentions the printed count leaves out
            elif prose and sum(counted.values()) == sum(printed.values()) and set(printed) <= {"yes", "no"}:
                item["tally"] = dict(counted)
                notes.append(f"The minutes print the count as {printed.get('yes', 0)}-{printed.get('no', 0)} but by name the "
                             f"{printed.get('no', 0)} abstained or were recused.")
            elif printed and any(printed.get(k, 0) != counted.get(k, 0) for k in (CHOICES if len(printed) > 2 or "absent" in printed else ["yes", "no"])):
                notes.append("The votes marked by name don't add up to the totals printed in the minutes.")
                warn.append(f"{date} {bills or title[:50]}: printed {printed}, marked {dict(counted)}")
            staff = decision_of(re.split(r"COMMISSION|PUBLIC|ACTION", raw["_staff"])[0])
            if staff == "extended" and item["decision"] != "extended":
                warn.append(f"{date} {bills}: staff asked for 45 days, motion reads {raw['motion']!r}, moved as {item['decision']}")
            if item["decision"] is None:
                warn.append(f"{date} {bills or title[:50]}: no decision in {raw['motion']!r}")
        else:
            item["decision"] = "extended" if raw["basis"] == "listed_45_day" else "approved"
            notes = []
        if fix.get("note"):
            notes.append(fix["note"])
        if notes:
            item["note"] = " ".join(notes)
        rec["items"].append(item)
    return rec, warn


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pdfs", required=True)
    ap.add_argument("--urls", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = []
    for url in open(args.urls, encoding="utf-8").read().split():
        pdf = os.path.join(args.pdfs, os.path.basename(url))
        text, boxes = (subprocess.run(["pdftotext", how, pdf, "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")
                       for how in ("-layout", "-bbox"))
        rec, warn = record(text, boxes, url)
        out.append(rec)
        for w in warn:
            print(f"CHECK {w}", file=sys.stderr)
    out.sort(key=lambda r: r["meeting_date"])
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    print(f"{len(out)} meetings, {sum(len(r['items']) for r in out)} items -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
