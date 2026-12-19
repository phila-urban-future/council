"""Where each bill is in Council's process, and how it got there.

    python pipeline/stages.py    # -> data/processed/bill_stages.csv, bill_stage_events.csv

Reads data/processed/{legislation,actions,agenda_items}.csv and the action map
(data/action_event_map.csv, shared with events.py). Writes:

bill_stage_events.csv, one row per step that moved a bill:
    file_number, stage, date, body, committee_ids, meeting_id, action_id,
    detail, source, meeting_key

meeting_key (ids.meeting_key) names the Council session or committee meeting
the step happened at; it is blank for steps that are not taken at a meeting
(hearing notices, withdrawals by letter, filing, the Mayor's actions, and
the Council President's referrals between sessions).

bill_stages.csv, one row per file number:
    file_number, type, status, stage, stage_date, committee_ids, reached,
    skipped, last_action_date, n_unlabeled

The stages, in the order a bill normally meets them:

    introduced              filed with the Clerk and read in at a session
    referred                sent to a committee (also re-referred, recommitted)
    hearing_noticed         notices of a hearing sent
    committee_agenda        on a committee meeting's agenda (agendas from 2026-10)
    hearing_held            heard (a recessed hearing counts; cancelled does not)
    reported                committee reported it out (favorably or not)
    first_reading           read at a session for the first time
    final_passage_calendar  on the calendar for second reading and final passage
                            (or the suspension calendar)
    council_agenda          on a Council session's printed agenda (from 2026-10)
    passed                  passed or adopted by Council
    with_mayor              passed bill waiting on the Mayor (current stage only)
    signed                  Mayor signed it
    unsigned                Mayor took no action; law without signature
    vetoed                  Mayor vetoed it (also pocket veto)
    veto_overridden         Council overrode the veto

and the endings:

    enacted / adopted       law, or a resolution adopted
    failed / withdrawn / tabled / filed / lapsed

`stage` is the latest step (by date; same-day steps in the order above, since
Legistar's own same-day order is unreliable), replaced by the ending when
Legistar's status says the bill is done. `reached` lists every stage the bill
met, in order. `skipped` lists the usual stages it went past without meeting:
for a bill introduced straight onto the final-passage calendar with the rules
suspended, that is referred, hearing_held, reported and first_reading.
Committee stages are never called skipped when the bill has committee rows
Legistar left without an action name (`n_unlabeled`: about 10,600 rows since
2019 show a date and body and nothing else).
"""
from __future__ import annotations

import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import events as E  # noqa: E402
import ids  # noqa: E402

PROCESSED = os.path.join(ids.HERE, "data", "processed")
OUT_EVENTS = os.path.join(PROCESSED, "bill_stage_events.csv")
OUT_BILLS = os.path.join(PROCESSED, "bill_stages.csv")

STAGES = ["introduced", "referred", "hearing_noticed", "committee_agenda",
          "hearing_held", "reported", "first_reading", "final_passage_calendar",
          "council_agenda", "passed", "with_mayor", "signed", "unsigned",
          "vetoed", "veto_overridden",
          "enacted", "adopted", "failed", "withdrawn", "tabled", "filed", "lapsed",
          "committee_activity", "council_activity"]
RANK = {s: i for i, s in enumerate(STAGES)}

# Stages a bill would normally meet, by type. Only these can be "skipped".
USUAL = {
    "Bill": ["introduced", "referred", "hearing_held", "reported", "first_reading",
             "final_passage_calendar", "passed"],
    # Committee is optional for a resolution (most are adopted the day they are
    # introduced), so it is never "skipped".
    "Resolution": ["introduced", "passed"],
}
COMMITTEE_STAGES = {"referred", "hearing_held", "reported"}
SKIPPABLE = COMMITTEE_STAGES | {"first_reading"}

# event type (from the action map) -> stage
EVENT_STAGE = {
    "introduced": "introduced", "referred": "referred",
    "hearing_noticed": "hearing_noticed", "hearing_held": "hearing_held",
    "hearing_recessed": "hearing_held",
    "reported": "reported", "reported_unfavorably": "reported",
    "reported_without_recommendation": "reported",
    "first_reading": "first_reading", "calendared": "final_passage_calendar",
    "passed": "passed", "failed": "failed", "tabled": "tabled",
    "withdrawn": "withdrawn", "filed": "filed",
    "signed": "signed", "mayor_no_action": "unsigned", "vetoed": "vetoed",
    "veto_overridden": "veto_overridden",
}

# Legistar status -> ending (None: not done; use the latest step)
ENDING = {
    "ENACTED": "enacted", "ADOPTED": "adopted", "LAPSED": "lapsed",
    "PLACED ON FILE": "filed", "WITHDRAWN": "withdrawn",
    "WITHDRAWN WHILE IN COMMITTEE": "withdrawn", "WITHDRAWN FROM CALENDAR": "withdrawn",
    "VETOED": "vetoed", "POCKET VETOED": "vetoed", "FAILED": "failed",
    "IN MAYOR'S OFFICE": "with_mayor",
}


def read(name: str) -> list[dict]:
    p = os.path.join(PROCESSED, name)
    if not os.path.exists(p):
        return []
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def kind(bill_type: str) -> str:
    return "Bill" if bill_type == "Bill" else "Resolution" if "Resolution" in bill_type else bill_type


def committee_of(body: str) -> str:
    c = ids.committee_ids(body)
    return ";".join(i for i in c if i not in ("council", "mayor", "council_president"))


# A bill read at a session is on first reading, whatever else the action says
# ("READ AND ORDERED PLACED ON NEXT WEEK'S SECOND READING CALENDAR").
READ_RE = re.compile(r"^READ( AND ORDERED|$)")

# Legistar status of a bill still moving -> the stage it says the bill is at.
# None: in Council; take the latest Council step.
PENDING = {
    "IN COMMITTEE": "committee", "HELD IN COMMITTEE": "committee",
    "REPORTED FAVORABLY, SUSPENSION": "reported",
    "IN COUNCIL - FIRST READING": "first_reading",
    "IN COUNCIL - SECOND READING": "final_passage_calendar",
    "IN COUNCIL - FINAL PASSAGE": "final_passage_calendar",
    "IN COUNCIL - SUSPENSION CALENDAR": "final_passage_calendar",
    "IN COUNCIL": None,
}
COMMITTEE_ORDER = ["referred", "hearing_noticed", "hearing_held"]
COUNCIL_STAGES = ["introduced", "first_reading", "final_passage_calendar", "tabled"]


def action_steps(rows: list[dict], amap) -> list[dict]:
    out = []
    for r in rows:
        action = (r.get("action") or "").strip()
        date = E.iso_date(r["action_date"])
        body = r["body"]
        aid = ids.action_id(r["file_number"], date, body, action, r["seq"], r.get("history_url", ""))
        base = {"file_number": r["file_number"], "date": date, "body": body,
                "committee_ids": committee_of(body), "meeting_id": "", "action_id": aid,
                "detail": action, "source": "action"}
        if not action:
            if body == "MAYOR":
                continue
            stage = "council_activity" if body in ("CITY COUNCIL", "COUNCIL PRESIDENT") else "committee_activity"
            out.append({**base, "stage": stage})
            continue
        types, _alert, _known = E.classify(action, body, r.get("result", ""), amap)
        if r.get("_kind") == "Bill" and body == "CITY COUNCIL" and READ_RE.match(E.norm_action(action)):
            types = ["first_reading", *types]
        for t in types:
            s = EVENT_STAGE.get(t)
            if s == "passed" and body not in ("CITY COUNCIL", "COUNCIL PRESIDENT"):
                continue      # "FAVORABLY RECOMMENDED AND ADOPTED" in committee: the report is the step
            if s:
                out.append({**base, "stage": s})
    return out


def agenda_steps(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if not r.get("file_number"):
            continue
        council = r["body"] == "CITY COUNCIL"
        out.append({"file_number": r["file_number"], "date": r["meeting_date"],
                    "body": r["body"], "committee_ids": "" if council else committee_of(r["body"]),
                    "meeting_id": r["meeting_id"], "action_id": "",
                    "detail": r.get("section", ""), "source": "agenda",
                    "stage": "council_agenda" if council else "committee_agenda"})
    return out


# Steps taken at a Council session or committee meeting, which therefore name one.
MEETING_STAGES = {"introduced", "referred", "first_reading", "final_passage_calendar", "passed",
                  "failed", "tabled", "veto_overridden", "council_activity", "council_agenda",
                  "hearing_held", "reported", "committee_activity", "committee_agenda"}


def with_meeting_keys(steps: list[dict]) -> list[dict]:
    return [{**s, "meeting_key": ids.meeting_key(s["date"], s["body"])
             if s["stage"] in MEETING_STAGES and s["body"] not in ("MAYOR", "COUNCIL PRESIDENT") else ""} for s in steps]


def dedupe(steps: list[dict]) -> list[dict]:
    """One row per (file, stage, date, body, action_id): Legistar lists some
    actions twice, and a two-type action ("Introduced and Referred") is two stages."""
    seen, out = set(), []
    for s in steps:
        k = (s["file_number"], s["stage"], s["date"], s["body"], s["action_id"], s["meeting_id"])
        if k not in seen:
            seen.add(k)
            out.append(s)
    return out


def heard_on_agenda(steps: list[dict]) -> list[dict]:
    """A committee meeting with the bill on its agenda, followed by the
    committee reporting it out, is a hearing even when Legistar records no
    HEARING HELD (it often doesn't when the rules are suspended)."""
    out = list(steps)
    by_bill: dict[str, list[dict]] = {}
    for s in steps:
        by_bill.setdefault(s["file_number"], []).append(s)
    for fn, st in by_bill.items():
        reports = [s["date"] for s in st if s["stage"] == "reported"]
        held = {s["date"] for s in st if s["stage"] == "hearing_held"}
        for s in st:
            if (s["stage"] == "committee_agenda" and s["date"] not in held
                    and any(r >= s["date"] for r in reports)):
                out.append({**s, "stage": "hearing_held", "detail": "On the committee agenda; reported out"})
    return out


def order(steps: list[dict]) -> list[dict]:
    return sorted(steps, key=lambda s: (s["date"], RANK[s["stage"]]))


def summarize(bill: dict, steps: list[dict]) -> dict:
    """Current stage from Legistar actions (agenda rows are scheduling, not
    steps: they go to on_agenda), checked against Legistar's status."""
    acted = [s for s in steps if s["source"] == "action"
             and s["stage"] not in ("committee_activity", "council_activity")]
    progress = [s for s in steps if s["stage"] not in ("committee_activity", "council_activity")]
    reached = []
    for s in progress:
        if s["stage"] not in reached:
            reached.append(s["stage"])
    n_unlabeled = sum(1 for s in steps if s["stage"] == "committee_activity")

    status = (bill.get("status") or "").strip().upper()
    last = acted[-1] if acted else None
    stage, stage_date = (last["stage"], last["date"]) if last else ("", "")

    def latest(names):
        hit = [s for s in acted if s["stage"] in names]
        return hit[-1] if hit else None

    if status in ENDING and ENDING[status] != "with_mayor":
        stage = ENDING[status]
        hit = latest({stage}) or (latest({"signed", "unsigned", "veto_overridden", "passed"})
                                   if stage in ("enacted", "adopted") else None)
        stage_date = (hit or last or {"date": ""})["date"]
    elif status == "IN MAYOR'S OFFICE":
        hit = latest({"passed"})
        stage, stage_date = "with_mayor", (hit or last or {"date": ""})["date"]
    elif status in PENDING:
        want = PENDING[status]
        if want == "committee":
            ref = latest({"referred"})
            after = [s for s in acted if s["stage"] in COMMITTEE_ORDER
                     and (not ref or s["date"] >= ref["date"])]
            hit = after[-1] if after else None
            stage, stage_date = (hit["stage"], hit["date"]) if hit else ("referred", "")
        elif want:
            # Legistar's status can lag its own history ("REPORTED FAVORABLY,
            # SUSPENSION" on a bill already on the final-passage calendar): take
            # whichever is further along.
            hit = latest({want})
            stage, stage_date = want, (hit or last or {"date": ""})["date"]
            later = latest({x for x in COUNCIL_STAGES if RANK[x] > RANK[want]} - {"tabled"})
            if later:
                stage, stage_date = later["stage"], later["date"]
        else:
            hit = latest(set(COUNCIL_STAGES))
            stage, stage_date = (hit["stage"], hit["date"]) if hit else ("introduced", "")

    k = kind(bill.get("type", ""))
    usual = USUAL.get(k, [])
    furthest = max((usual.index(s) for s in reached if s in usual), default=-1)
    # Only committee and first reading can be skipped (rules suspended). A
    # referral is implied by a hearing or report; a final-passage calendar
    # that Legistar didn't record is unrecorded, not skipped.
    skipped = [s for s in usual[:furthest] if s in SKIPPABLE and s not in reached
               and not (s in COMMITTEE_STAGES and n_unlabeled)
               and not (s == "referred" and {"hearing_held", "reported"} & set(reached))]

    committee = ""
    for s in reversed(steps):
        if s["committee_ids"]:
            committee = s["committee_ids"]
            break
    if not committee and bill.get("committee"):
        committee = committee_of(bill["committee"])

    last_any = max((s["date"] for s in acted), default="")
    upcoming = [s for s in steps if s["source"] == "agenda" and s["date"] >= last_any]
    on_agenda = upcoming[-1] if upcoming else None

    return {"file_number": bill["file_number"], "type": bill.get("type", ""),
            "status": bill.get("status", ""), "stage": stage, "stage_date": stage_date,
            "committee_ids": committee, "reached": ";".join(reached),
            "skipped": ";".join(skipped),
            "on_agenda_date": on_agenda["date"] if on_agenda else "",
            "on_agenda_meeting_id": on_agenda["meeting_id"] if on_agenda else "",
            "last_action_date": last_any, "n_unlabeled": n_unlabeled}


EVENT_COLS = ["file_number", "stage", "date", "body", "committee_ids", "meeting_id",
              "action_id", "detail", "source", "meeting_key"]
BILL_COLS = ["file_number", "type", "status", "stage", "stage_date", "committee_ids",
             "reached", "skipped", "on_agenda_date", "on_agenda_meeting_id",
             "last_action_date", "n_unlabeled"]


def build() -> tuple[list[dict], list[dict]]:
    amap = E.load_map(os.path.join(ids.HERE, "data", "action_event_map.csv"))
    bills = read("legislation.csv")
    kinds = {b["file_number"]: kind(b.get("type", "")) for b in bills}
    actions = [{**a, "_kind": kinds.get(a["file_number"], "")} for a in read("actions.csv")]
    steps = with_meeting_keys(heard_on_agenda(dedupe(action_steps(actions, amap) + agenda_steps(read("agenda_items.csv")))))
    by_bill: dict[str, list[dict]] = {}
    for s in steps:
        by_bill.setdefault(s["file_number"], []).append(s)
    events, summary = [], []
    for b in sorted(bills, key=lambda b: b["file_number"]):
        st = order(by_bill.get(b["file_number"], []))
        events.extend(st)
        summary.append(summarize(b, st))
    return events, summary


def write(path: str, cols: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    events, summary = build()
    write(OUT_EVENTS, EVENT_COLS, events)
    write(OUT_BILLS, BILL_COLS, summary)
    print(f"{OUT_EVENTS}: {len(events)} steps")
    print(f"{OUT_BILLS}: {len(summary)} bills")
    return 0


if __name__ == "__main__":
    sys.exit(main())
