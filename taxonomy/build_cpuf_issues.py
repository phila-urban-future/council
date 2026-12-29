"""CPUF issues for Council bills: the housing and transportation issues CPUF follows on its Pennsylvania and Council
sites, so one issue can be followed in both places (and alerts can cover both).

    python taxonomy/build_cpuf_issues.py

Reads
    taxonomy/cpuf_issues.csv       the issues (same ids and names as pa-legislature's taxonomy/issues/issues.csv)
    taxonomy/cpuf_issue_map.csv    which Council topics count toward which issue, and kinds of act left out
    taxonomy/bill_topics.csv       each bill's topics
    data/processed/legislation.csv every bill; one bill_topics.csv doesn't have yet is tagged here with rules.py
Writes
    taxonomy/bill_cpuf_issues.csv  file_number, issues, flags, basis (topics | rules)

Two kinds of bill need more than their topic. A resolution calling for hearings is never one of the routine approvals the
map leaves out. A bill changing how permit parking works (who can get a permit, for how long, at what price) counts as
roads; one that only draws or moves a district does not, and nor do the other parking bills, which are mostly single curbs.

Bills that only communicate, honor someone, set procedure or appoint people get no issue. A newer subject without its
own topic (short-term rentals, data centers, artificial intelligence) is a flag read from the title.
"""
from __future__ import annotations

import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rules  # noqa: E402

LEGISLATION = os.path.join(HERE, "..", "data", "processed", "legislation.csv")
OUT = os.path.join(HERE, "bill_cpuf_issues.csv")
SKIP_KINDS = {"communication", "ceremonial", "procedural", "appointment"}
HEARINGS = re.compile(r"\bhold (?:\w+ ){0,2}hearings?\b", re.I)
PARKING_TOPIC = "Parking regulations & permit districts"
PERMIT_PARKING = re.compile(r"permit parking|resident(?:ial)? parking permit", re.I)
DISTRICT_LINES = re.compile(r"boundar|new permit parking district|establishment of district|definition of district", re.I)
PERMIT_TERMS = re.compile(r"\bfees?\b|requirements", re.I)
TITLE_FLAGS = {
    "short_term_rentals": r"short[- ]term rental",
    "data_centers": r"data cent(?:er|re)",
    "ai": r"artificial intelligence",
}


def topics_from_rules(bill: dict) -> list[str]:
    """rules.py applied to one bill, as bill_topics.csv was built: the Clerk's index terms first, title patterns
    (at most two topics) only where they match nothing. Agrees with bill_topics.csv on about 97% of bills."""
    terms = bill["index_terms"].upper()
    out: list[str] = []
    if terms:
        out = [t for _, t, ix, _ in rules.R if ix and re.search(ix, terms)]
        if out:
            return list(dict.fromkeys(out))
    out = [t for _, t, _, tx in rules.R if tx and re.search(tx, bill["title"], re.I)]
    return list(dict.fromkeys(out))[:2]


def permit_parking_rules(title: str) -> bool:
    """True when a bill changes how permit parking works, not just where a district is."""
    return bool(PERMIT_PARKING.search(title)) and (not DISTRICT_LINES.search(title) or bool(PERMIT_TERMS.search(title)))


def load_map() -> dict[str, tuple[list[str], set[str]]]:
    with open(os.path.join(HERE, "cpuf_issue_map.csv"), newline="", encoding="utf-8") as fh:
        return {r["topic"]: (r["issue"].split(";"), set(filter(None, r["skip_kinds"].split(";")))) for r in csv.DictReader(fh)}


def build(legislation: list[dict], stored: dict[str, list[str]]) -> list[dict]:
    issue_ids = [r["issue_id"] for r in csv.DictReader(open(os.path.join(HERE, "cpuf_issues.csv"), encoding="utf-8"))]
    mapping = load_map()
    rows = []
    for b in legislation:
        kind = b["work_kind"]
        if kind in SKIP_KINDS:
            continue
        fn = b["file_number"]
        topics, basis = (stored[fn], "topics") if fn in stored else (topics_from_rules(b), "rules")
        got: list[str] = []
        for t in topics:
            ids, skip = mapping.get(t, ([], set()))
            if kind not in skip or (kind == "other_resolution" and HEARINGS.search(b["title"])):
                got += ids
        if PARKING_TOPIC in topics and permit_parking_rules(b["title"]):
            got.append("roads_highways")
        issues = [i for i in issue_ids if i in got]
        flags = [i for i in got if i not in issue_ids]
        flags += [f for f, rx in TITLE_FLAGS.items() if re.search(rx, b["title"], re.I) and f not in flags]
        if issues or flags:
            rows.append({"file_number": fn, "issues": ";".join(issues), "flags": ";".join(dict.fromkeys(flags)), "basis": basis})
    return rows


def main() -> None:
    with open(LEGISLATION, newline="", encoding="utf-8") as fh:
        legislation = list(csv.DictReader(fh))
    with open(os.path.join(HERE, "bill_topics.csv"), newline="", encoding="utf-8") as fh:
        stored = {r["file_number"]: [t for t in r["topics"].split("; ") if t] for r in csv.DictReader(fh)}
    rows = build(legislation, stored)
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["file_number", "issues", "flags", "basis"], lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["file_number"]))
    print(f"{len(rows)} bills with a CPUF issue or flag; {sum(r['basis'] == 'rules' for r in rows)} tagged from rules.py")


if __name__ == "__main__":
    main()
