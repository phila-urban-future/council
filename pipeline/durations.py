"""How long each bill took, step by step, and how that compares with similar bills.

    python pipeline/durations.py    # run after stages.py and meetings.py
        -> data/processed/bill_durations.csv, bill_duration_summary.csv

bill_durations.csv has one row per bill (type "Bill"; resolutions are mostly
adopted the day they are introduced). Five milestones, each with its date and
where the date came from (`*_basis`):

    introduced     action: the recorded step. filed: Legistar's file date, when
                   no introduction is recorded or another step predates it
    first_hearing  action: HEARING HELD (or on the agenda, then reported).
                   transcript: a committee transcript has a motion on the bill
                   (so a hearing continued without a motion is missed)
    reported       action: the last report before passage. transcript: a
                   carried motion to report it
    passed         action: the last passage before the Mayor acted. vote: the
                   roll call. final_action: Legistar's final-action date, used
                   only for bills that went on to the Mayor and were not
                   vetoed (theirs can be the date of the override vote)
    mayor          action: signed, returned unsigned, or vetoed

The fallbacks matter because Legistar leaves the action name off many rows
since 2019. A date is never guessed from an unnamed row.

Days between milestones are calendar days. `sessions_to_pass` counts the
Council sessions after introduction, up to and including the one that passed
it, so a summer recess does not count. When two milestones are out of order
the days between them are blank and the pair is named in `out_of_order`.

Peers are bills with the same act_type (taxonomy/bill_acts.csv) introduced in
the same Council term. `peer_median_days` is the median days_to_pass of the
OTHER passed bills in that group, blank under MIN_PEERS; `days_vs_peers` is
the difference (positive: slower).

bill_duration_summary.csv groups those rows by prime sponsor, committee, act
type and all bills, for each term and for all terms.
"""
from __future__ import annotations

import bisect
import collections
import csv
import datetime
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import events as E  # noqa: E402
import ids  # noqa: E402

PROCESSED = os.path.join(ids.HERE, "data", "processed")
OUT_BILLS = os.path.join(PROCESSED, "bill_durations.csv")
OUT_SUMMARY = os.path.join(PROCESSED, "bill_duration_summary.csv")
MIN_PEERS = 10
MIN_SESSION_BILLS = 3   # a Council date with fewer is usually a misdated action

MILESTONES = ["introduced", "first_hearing", "reported", "passed", "mayor"]
SPANS = [("days_to_hearing", "introduced", "first_hearing"),
         ("days_hearing_to_report", "first_hearing", "reported"),
         ("days_report_to_pass", "reported", "passed"),
         ("days_to_pass", "introduced", "passed"),
         ("days_with_mayor", "passed", "mayor")]
DAY_COLS = [s[0] for s in SPANS]
MAYOR = {"signed", "unsigned", "vetoed"}
WENT_TO_MAYOR = {"enacted", "vetoed", "with_mayor"}
REPORT_MOTIONS = {"favorable", "favorable_as_amended", "favorable_rule_suspension", "without_recommendation"}

BILL_COLS = (["file_number", "term", "act_type", "prime_sponsor", "committee_ids", "outcome"]
             + [c for m in MILESTONES for c in (m + "_date", m + "_basis")]
             + ["n_hearing_dates"] + DAY_COLS
             + ["sessions_to_pass", "n_peers", "peer_median_days", "days_vs_peers", "out_of_order"])
SUMMARY_COLS = (["group_type", "group_id", "term", "n_bills", "n_passed", "n_timed"]
                + ["median_" + c for c in DAY_COLS]
                + ["p25_days_to_pass", "p75_days_to_pass", "median_sessions_to_pass",
                   "n_with_peers", "median_days_vs_peers"])


def read(*parts: str) -> list[dict]:
    p = os.path.join(ids.HERE, *parts)
    if not os.path.exists(p):
        return []
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def term_of(date: str) -> str:
    y = int(date[:4]) // 4 * 4
    return f"{y}-{y + 3}"


def days(a: str, b: str) -> int:
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def num(x: float) -> str:
    return f"{x:.1f}".removesuffix(".0")


def median(xs: list) -> str:
    return num(statistics.median(xs)) if xs else ""


def milestones(filed: str, final: str, stage: str, steps: list[dict],
               votes: set[str], heard: set[str], report_motions: set[str]) -> tuple[dict, int]:
    """{milestone: (date, basis)} for one bill, and how many days it was heard on."""
    on = collections.defaultdict(set)
    for s in steps:
        if s["source"] == "action" or s["stage"] == "hearing_held":
            on[s["stage"]].add(s["date"])
    out = dict.fromkeys(MILESTONES, ("", ""))

    first = min((d for ds in on.values() for d in ds), default="")
    intro = min(on["introduced"], default="")
    if intro and (intro <= first or not filed):
        out["introduced"] = (intro, "action")
    elif filed:
        out["introduced"] = (filed, "filed")

    heard = {d for d in heard if d >= out["introduced"][0]}    # a few transcripts are misdated by a year
    mayor = max((d for s in MAYOR for d in on[s]), default="")
    if mayor:
        out["mayor"] = (mayor, "action")

    def upto(ds, end):
        return max((d for d in ds if d and (not end or d <= end)), default="")

    reached_mayor = stage in WENT_TO_MAYOR or bool(mayor)
    options = [("action", on["passed"])]
    if reached_mayor:     # a vote alone may be a failed or procedural one
        options += [("vote", votes)]
        if not on["vetoed"]:      # Legistar's final action on a vetoed bill can be the override
            options += [("final_action", {final})]
    for basis, ds in options:
        if d := upto(ds, mayor):
            out["passed"] = (d, basis)
            break
    passed = out["passed"][0]

    hearings = on["hearing_held"] | heard
    for basis, ds in (("action", on["hearing_held"]), ("transcript", heard)):
        if ds and min(ds) == min(hearings):
            out["first_hearing"] = (min(ds), basis)
            break
    for basis, ds in (("action", on["reported"]), ("transcript", report_motions)):
        if d := upto(ds, passed):
            out["reported"] = (d, basis)
            break
    return out, len(hearings)


def durations(m: dict, sessions: list[str]) -> dict:
    row, bad = {}, []
    for col, a, b in SPANS:
        x, y = m[a][0], m[b][0]
        n = days(x, y) if x and y else None
        if n is not None and n < 0:
            bad.append(f"{a}>{b}")
            n = None
        row[col] = "" if n is None else n
    row["sessions_to_pass"] = ("" if row["days_to_pass"] == "" else
                               bisect.bisect_right(sessions, m["passed"][0])
                               - bisect.bisect_right(sessions, m["introduced"][0]))
    row["out_of_order"] = ";".join(bad)
    return row


def add_peers(rows: list[dict]) -> None:
    groups = collections.defaultdict(list)
    for r in rows:
        if r["days_to_pass"] != "" and r["act_type"]:
            groups[r["act_type"], r["term"]].append(r["days_to_pass"])
    for g in groups.values():
        g.sort()
    for r in rows:
        r.update(n_peers="", peer_median_days="", days_vs_peers="")
        if r["days_to_pass"] == "" or not r["act_type"]:
            continue
        peers = list(groups[r["act_type"], r["term"]])
        del peers[bisect.bisect_left(peers, r["days_to_pass"])]    # not its own peer
        r["n_peers"] = len(peers)
        if len(peers) >= MIN_PEERS:
            mid = statistics.median(peers)
            r["peer_median_days"], r["days_vs_peers"] = num(mid), num(r["days_to_pass"] - mid)


def summarize(rows: list[dict]) -> list[dict]:
    groups = collections.defaultdict(list)
    for r in rows:
        keys = [("all", "all"), ("act_type", r["act_type"]), ("member", r["prime_sponsor"])]
        keys += [("committee", c) for c in r["committee_ids"].split(";")]
        for kind, gid in keys:
            if gid:
                groups[kind, gid, r["term"]].append(r)
                groups[kind, gid, "all"].append(r)
    out = []
    for (kind, gid, term), g in sorted(groups.items()):
        def col(c):
            return [r[c] for r in g if r[c] != ""]
        total = col("days_to_pass")
        q = statistics.quantiles(total, n=4, method="inclusive") if len(total) > 1 else None
        vs = [float(x) for x in col("days_vs_peers")]
        out.append({"group_type": kind, "group_id": gid, "term": term, "n_bills": len(g),
                    "n_passed": sum(1 for r in g if r["passed_date"]), "n_timed": len(total),
                    **{"median_" + c: median(col(c)) for c in DAY_COLS},
                    "p25_days_to_pass": num(q[0]) if q else "", "p75_days_to_pass": num(q[2]) if q else "",
                    "median_sessions_to_pass": median(col("sessions_to_pass")),
                    "n_with_peers": len(vs), "median_days_vs_peers": median(vs)})
    return out


def build() -> tuple[list[dict], list[dict]]:
    def processed(name):
        return read("data", "processed", name)
    stages = {r["file_number"]: r for r in processed("bill_stages.csv")}
    act = {r["file_number"]: r["act_type"] for r in read("taxonomy", "bill_acts.csv")}
    prime = {r["file_number"]: r["member_id"] for r in processed("sponsors.csv") if r["role"] == "prime"}
    steps, votes, heard, reports = (collections.defaultdict(t) for t in (list, set, set, set))
    for s in processed("bill_stage_events.csv"):
        steps[s["file_number"]].append(s)
    for v in processed("votes.csv"):
        votes[v["file_number"]].add(v["action_date"])
    for v in processed("committee_votes.csv"):
        heard[v["file_number"]].add(v["hearing_date"])
        if v["motion"] in REPORT_MOTIONS and v["outcome"] == "carried":
            reports[v["file_number"]].add(v["hearing_date"])
    sessions = sorted({r["date"] for r in processed("meeting_index.csv")
                       if r["kind"] == "council" and int(r["n_bills"]) >= MIN_SESSION_BILLS})
    rows = []
    for b in sorted(processed("legislation.csv"), key=lambda b: b["file_number"]):
        if b["type"] != "Bill":
            continue
        fn = b["file_number"]
        st = stages.get(fn, {})
        m, n_heard = milestones(E.iso_date(b["file_created"]), E.iso_date(b["final_action"]), st.get("stage", ""),
                                steps[fn], {E.iso_date(d) for d in votes[fn]}, heard[fn], reports[fn])
        if not m["introduced"][0]:
            continue
        row = {"file_number": fn, "term": term_of(m["introduced"][0]), "act_type": act.get(fn, ""),
               "prime_sponsor": prime.get(fn, ""), "committee_ids": st.get("committee_ids", ""),
               "outcome": st.get("stage", ""), "n_hearing_dates": n_heard}
        for k, (d, basis) in m.items():
            row[k + "_date"], row[k + "_basis"] = d, basis
        rows.append({**row, **durations(m, sessions)})
    add_peers(rows)
    return rows, summarize(rows)


def main() -> int:
    rows, summary = build()
    for path, cols, data in ((OUT_BILLS, BILL_COLS, rows), (OUT_SUMMARY, SUMMARY_COLS, summary)):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, cols, lineterminator="\n")
            w.writeheader()
            w.writerows(data)
        print(f"{path}: {len(data)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
