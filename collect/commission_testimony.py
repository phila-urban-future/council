"""What Planning staff told Council committees about City Planning Commission votes.

    python collect/commission_testimony.py --txt DIR     # -> data/planning_commission_testimony.csv

When a bill the Planning Commission reviews comes up in committee, Planning staff usually read a set sentence into
the record: "The Philadelphia City Planning Commission considered Bill No. 250648 at its public meeting on July 17,
2025, and recommended the bill for approval." It is the only source we hold that ties a bill to the date the
Commission met. This reads that sentence out of the committee transcripts.

DIR holds the transcripts as text, one <transcript_key>.txt each (the keys of data/processed/committee_hearings.csv).
The transcripts are not in this repository; every row links to the City's PDF.

It keeps only sentences it can read whole, and drops the rest:
  - the bill number must be in the sentence or, for "voted to extend its review period for this bill", be the bill
    the same witness had just said they were there to testify on;
  - the number must match that bill, because witnesses sometimes misread one (Bill 240421 on June 4, 2024);
  - a sentence with no decision, or more than one, is dropped (Bill 251011's written testimony still had the form's
    "for approval, not for approval, or for approval with proviso").
"The Commission will consider" the bill on a date is kept as `scheduled`: it says when staff expected the Commission
to take the bill up, not that it did.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
from planning_commission import DATE, MONTHS, TESTIMONY as OUT  # noqa: E402

HEARINGS = os.path.join("data", "processed", "committee_hearings.csv")
FIELDS = ["file_number", "decision", "commission_date", "transcript_key", "hearing_date", "committee", "quote", "url"]

BILL = r"(?:Bill )?(?:No\.? |Number )*(?P<bill>\d{6})(?:-?A+)?"
MEETING = r"(?:next )?(?:public )?meeting (?:on|of) "
CONSIDERED = re.compile(
    r"Planning Commission (?P<verb>considered|will consider) " + BILL + r",? at its " + MEETING + DATE + r"(?P<rest>[^.]*)", re.I)
EXTENDED = re.compile(
    r"Planning Commission,? at its " + MEETING + DATE + r",? (?P<rest>voted to extend its review period for this bill[^.]*)", re.I)
TESTIFY = re.compile(r"testify (?:today )?on (?:behalf of )?Bill (?:No\.? |Number )*(\d{6})", re.I)
# Page furniture the stenographers print between lines of testimony.
FURNITURE = re.compile(
    r"www\.\w+\.com|215-504-4622|Nevada Registration #\w+\.?|California Firm Registration #\d+|YVer1f|"
    r"888-893-3767|Lexitas operates in all \d+ states and is licensed where required\.?|"
    r"Lexitas Legal Philadelphia(?:\s+\d\d/\d\d/\d{4})?", re.I)


def clean(text: str, committee: str = "") -> str:
    """One line of running text: no line numbers, page numbers, headers or footers."""
    out = []
    for line in text.replace("\u00b7", " ").replace("\x0c", "\n").split("\n"):
        line = FURNITURE.sub(" ", re.sub(r"^\s*\d{1,2}(?=\s|$)", "", line)).strip()
        if not line or re.fullmatch(r"(?:Page )?\d+(?: of \d+)?|\d\d/\d\d/\d{4}", line) or line == committee:
            continue
        out.append(line)
    text = re.sub(r"\s+", " ", " ".join(out))
    # A page header can also land mid-line, with its page number.
    return re.sub(re.escape(committee) + r" \d{1,3} ", " ", text) if committee else text


def decision_of(rest: str) -> str:
    """The decision in what follows the date, or "" when there is none or more than one."""
    found = set()
    t, n = re.subn(r"\bnot (?:be )?(?:approved|for approval)", " ", rest.lower())
    if n:
        found.add("not_approved")
    if re.search(r"\b45[- ](?:additional )?days?\b|extend its review", t):
        found.add("extended")
    elif re.search(r"\bheld the (?:case|bill)", t):
        found.add("held")
    if re.search(r"\bapprov(?:al|ed|e)\b[^,;]*\bwith\b[^,;]*(?:amendment|proviso|condition)", t):
        found.add("approved_with_conditions")
    if re.search(r"\b(?:for approval|be approved|to approve)\b(?! with)", t):
        found.add("approved")
    if found == {"approved", "approved_with_conditions"} and t.count("approv") == 1:
        found = {"approved_with_conditions"}
    return found.pop() if len(found) == 1 else ""


def iso(m: re.Match, heard: str) -> str:
    """The Commission's meeting date. A date said without its year is the one nearest the hearing."""
    month, day = MONTHS.index(m["month"].capitalize()) + 1, int(m["day"])
    hearing = dt.date.fromisoformat(heard)
    try:
        if m["year"]:
            return dt.date(int(m["year"]), month, day).isoformat()
        near = [dt.date(y, month, day) for y in (hearing.year - 1, hearing.year, hearing.year + 1)]
    except ValueError:
        return ""
    return min(near, key=lambda d: abs((d - hearing).days)).isoformat()


def read(text: str, heard: str, committee: str = "") -> list[dict]:
    """Every statement in one transcript we can read whole."""
    t = clean(text, committee)
    rows, seen = [], set()
    for m in sorted([*CONSIDERED.finditer(t), *EXTENDED.finditer(t)], key=lambda m: m.start()):
        said = TESTIFY.findall(t[max(0, m.start() - 6000):m.start()])
        bill = m.groupdict().get("bill") or (said[-1] if said else "")
        if not bill or (said and said[-1] != bill):
            continue
        future = (m.groupdict().get("verb") or "").lower() == "will consider"
        decision, date = ("scheduled" if future else decision_of(m["rest"])), iso(m, heard)
        if not decision or not date:
            continue
        # A meeting that has happened can't be after the hearing, nor one still to come before it.
        if (future and date < heard) or (not future and date > heard):
            continue
        if (bill, decision, date) in seen:
            continue
        seen.add((bill, decision, date))
        rows.append({"file_number": bill, "decision": decision, "commission_date": date,
                     "quote": "The " + m[0].strip() + "."})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--txt", required=True, help="folder of transcripts as text")
    ap.add_argument("--since", default="2024-01-01")
    args = ap.parse_args()
    with open(HEARINGS, encoding="utf-8") as f:
        hearings = [h for h in csv.DictReader(f) if h["hearing_date"] >= args.since]
    # A transcript missing from the folder keeps the rows read from it before.
    before = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                before.setdefault(r["transcript_key"], []).append(r)
    out, missing = [], 0
    for h in hearings:
        try:
            with open(os.path.join(args.txt, h["transcript_key"] + ".txt"), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except FileNotFoundError:
            missing += 1
            out.extend(before.get(h["transcript_key"], []))
            continue
        for r in read(text, h["hearing_date"], h["committee"]):
            out.append({**r, "transcript_key": h["transcript_key"], "hearing_date": h["hearing_date"],
                        "committee": h["committee"], "url": h["url"]})
    out.sort(key=lambda r: (r["file_number"], r["commission_date"], r["hearing_date"], r["decision"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    bills = {r["file_number"] for r in out}
    print(f"{len(out)} statements on {len(bills)} bills from {len(hearings) - missing} transcripts; "
          f"{missing} transcripts not in the folder")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
