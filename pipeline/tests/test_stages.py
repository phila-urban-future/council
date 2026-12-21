"""Tests for ids.py (stable ids) and stages.py (where a bill is).

unittest, so `python -m unittest discover -s pipeline/tests` runs them with no install.
"""
import os
import sys
import unittest

PIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PIPELINE)
sys.path.insert(0, PIPELINE)
import events as E  # noqa: E402
import ids  # noqa: E402
import meetings as M  # noqa: E402
import stages as S  # noqa: E402

AMAP = E.load_map(os.path.join(ROOT, E.ACTION_MAP))


def act(action, date, body="CITY COUNCIL", seq=0, fn="260001", kind="Bill", url="", result=""):
    return {"file_number": fn, "action": action, "action_date": date, "body": body,
            "seq": seq, "history_url": url, "result": result, "_kind": kind}


def run(bill, rows, agenda=()):
    steps = S.order(S.heard_on_agenda(S.dedupe(S.action_steps(rows, AMAP) + S.agenda_steps(list(agenda)))))
    return S.summarize(bill, steps)


def keyed(rows, agenda=()):
    return S.with_meeting_keys(S.dedupe(S.action_steps(rows, AMAP) + S.agenda_steps(list(agenda))))


class Meetings(unittest.TestCase):
    def test_meeting_key(self):
        self.assertEqual(ids.meeting_key("2026-12-03", "CITY COUNCIL"), "2026-12-03-council")
        self.assertEqual(ids.meeting_key("2026-12-02", "Committee on Finance"), "2026-12-02-finance")
        self.assertEqual(ids.meeting_key("2001-05-10", "Joint Committees on Public Safety and Streets & Services"),
                         "2001-05-10-public_safety-and-streets")

    def test_only_steps_taken_at_a_meeting_get_a_key(self):
        steps = keyed([act("HEARING NOTICES SENT", "11/25/2026", "Committee on Finance"),
                       act("HEARING HELD", "12/02/2026", "Committee on Finance", seq=1),
                       act("Referred", "10/13/2026", "COUNCIL PRESIDENT", seq=2),
                       act("SIGNED", "12/12/2026", "MAYOR", seq=3)])
        got = {s["stage"]: s["meeting_key"] for s in steps}
        self.assertEqual(got, {"hearing_noticed": "", "hearing_held": "2026-12-02-finance",
                               "referred": "", "signed": ""})

    def test_index_joins_actions_agenda_legistar_and_transcripts(self):
        steps = keyed([act("HEARING HELD", "12/02/2026", "Committee on Finance"),
                       act("REPORTED FAVORABLY, RULE SUSPENSION REQUESTED", "12/02/2026", "Committee on Finance",
                           seq=1, fn="260001-A")],
                      [{"meeting_id": "99", "body": "Committee on Finance", "meeting_date": "2026-12-02",
                        "file_number": "260001", "section": ""}])
        legistar = [{"meeting_id": "99", "body": "Committee on Finance", "meeting_date": "2026-12-02",
                     "status": "scheduled", "meeting_time": "10:00 AM"},
                    {"meeting_id": "98", "body": "Committee on Rules", "meeting_date": "2026-12-20",
                     "status": "canceled", "meeting_time": ""}]
        hearings = [{"committee": "Committee on Finance", "hearing_date": "2026-12-02",
                     "transcript_key": "1-30", "url": "https://t/1", "n_motions": "2"}]
        rows = {r["meeting_key"]: r for r in M.build(steps, legistar, hearings)}
        fin = rows["2026-12-02-finance"]
        self.assertEqual((fin["n_bills"], fin["n_steps"], fin["n_agenda_items"]), (1, 2, 1))
        self.assertEqual((fin["legistar_meeting_ids"], fin["transcript_key"], fin["n_motions"]), ("99", "1-30", 2))
        self.assertEqual(fin["sources"], "legistar;actions;agenda;transcript")
        self.assertEqual((rows["2026-12-20-rules"]["legistar_status"], rows["2026-12-20-rules"]["n_bills"]),
                         ("canceled", 0))


class CommitteeIds(unittest.TestCase):
    def test_renamed_committee_keeps_its_id(self):
        self.assertEqual(ids.committee_ids("Committee on the Disabled and the Handicapped"), ["disabilities"])
        self.assertEqual(ids.committee_ids("Legislative Oversight Committee"), ["legislative_oversight"])

    def test_joint_hearing_names_each_committee(self):
        self.assertEqual(
            sorted(ids.committee_ids("Joint Committees on Public Safety and Streets & Services")),
            ["public_safety", "streets"])
        self.assertEqual(sorted(ids.committee_ids("Joint Committees on Whole and Finance")),
                         ["finance", "whole"])

    def test_child_separation_is_not_children_and_youth(self):
        self.assertEqual(ids.committee_ids("Special Committee on Child Separation In Philadelphia"),
                         ["child_separation"])

    def test_every_published_body_name_has_an_id(self):
        missing = [n for n in ids.body_names() if not ids.committee_ids(n)]
        self.assertEqual(missing, [], "add these to taxonomy/committees.csv")

    def test_committee_ids_are_unique(self):
        got = [c["committee_id"] for c in ids.committees()]
        self.assertEqual(len(got), len(set(got)))


class ActionIds(unittest.TestCase):
    def test_legistar_history_id_when_there_is_one(self):
        url = "https://phila.legistar.com/HistoryDetail.aspx?ID=38225531&GUID=4D44"
        self.assertEqual(ids.action_id("260927", "2026-12-03", "CITY COUNCIL", "X", 1, url), "h38225531")

    def test_hash_otherwise_and_it_is_repeatable(self):
        a = ids.action_id("260927", "2026-12-03", "CITY COUNCIL", "READ", 1)
        self.assertTrue(a.startswith("x"))
        self.assertEqual(a, ids.action_id("260927", "2026-12-03", "CITY COUNCIL", "READ", 1))


class Stages(unittest.TestCase):
    def test_full_path_to_enactment(self):
        rows = [act("Introduced and Referred", "2/13/2025"),
                act("HEARING HELD", "3/11/2025", "Committee on Streets and Services"),
                act("REPORTED FAVORABLY, RULE SUSPENSION REQUESTED", "11/9/2026", "Committee on Streets and Services"),
                act("READ AND ORDERED PLACED ON NEXT WEEK'S SECOND READING CALENDAR", "11/12/2026"),
                act("READ AND PASSED", "11/19/2026", result="Pass"),
                act("SIGNED", "12/2/2026", "MAYOR")]
        got = run({"file_number": "260001", "type": "Bill", "status": "ENACTED"}, rows)
        self.assertEqual(got["stage"], "enacted")
        self.assertEqual(got["stage_date"], "2026-12-02")
        self.assertEqual(got["reached"].split(";"),
                         ["introduced", "referred", "hearing_held", "reported", "first_reading",
                          "final_passage_calendar", "passed", "signed"])
        self.assertEqual(got["skipped"], "")
        self.assertEqual(got["committee_ids"], "streets")

    def test_rules_suspended_bill_skips_committee(self):
        rows = [act("Introduced and Ordered Placed on This Week's Final Passage Calendar - Rules Suspended", "3/5/2026"),
                act("PASSED", "3/5/2026", result="Pass")]
        got = run({"file_number": "260001", "type": "Bill", "status": "IN MAYOR'S OFFICE"}, rows)
        self.assertEqual(got["stage"], "with_mayor")
        self.assertEqual(got["skipped"], "referred;hearing_held;reported;first_reading")

    def test_unlabeled_committee_rows_are_not_skips(self):
        rows = [act("Introduced and Referred", "4/9/2026"),
                act("", "5/13/2026", "Committee on Rules"),
                act("READ AND ORDERED PLACED ON NEXT WEEK'S SECOND READING CALENDAR", "10/8/2026"),
                act("Passed on Consent", "10/15/2026", result="Pass")]
        got = run({"file_number": "260001", "type": "Bill", "status": "IN MAYOR'S OFFICE"}, rows)
        self.assertEqual(got["skipped"], "")
        self.assertEqual(got["n_unlabeled"], 1)

    def test_resolution_adopted_same_day_skips_nothing(self):
        rows = [act("Introduced, Read and Adopted", "3/5/2026", kind="Resolution")]
        got = run({"file_number": "260001", "type": "Resolution", "status": "ADOPTED"}, rows)
        self.assertEqual(got["stage"], "adopted")
        self.assertEqual(got["skipped"], "")

    def test_in_committee_status_wins_over_a_later_council_step(self):
        rows = [act("Introduced and Referred", "6/12/2025"),
                act("READ AND ORDERED PLACED ON NEXT WEEK'S SECOND READING CALENDAR", "10/23/2025"),
                act("RECOMMITTED", "11/20/2025")]
        got = run({"file_number": "260001", "type": "Bill", "status": "IN COMMITTEE"}, rows)
        self.assertEqual((got["stage"], got["stage_date"]), ("referred", "2025-11-20"))

    def test_same_day_steps_follow_the_process_not_page_order(self):
        rows = [act("READ AND ORDERED PLACED ON NEXT WEEK'S SECOND READING CALENDAR", "10/23/2025", seq=0),
                act("ORDERED PLACED ON THIS DAY`S FIRST READING CALENDAR", "10/23/2025", seq=1)]
        got = run({"file_number": "260001", "type": "Bill", "status": "IN COUNCIL - SECOND READING"}, rows)
        self.assertEqual(got["stage"], "final_passage_calendar")

    def test_upcoming_agenda_is_reported_not_the_stage(self):
        rows = [act("Introduced and Referred", "12/3/2026")]
        agenda = [{"meeting_id": "1457596", "body": "Committee on Finance", "meeting_date": "2026-12-15",
                   "section": "Items for Discussion", "file_number": "260001"}]
        got = run({"file_number": "260001", "type": "Bill", "status": "IN COMMITTEE"}, rows, agenda)
        self.assertEqual(got["stage"], "referred")
        self.assertEqual((got["on_agenda_date"], got["on_agenda_meeting_id"]), ("2026-12-15", "1457596"))
        self.assertEqual(got["committee_ids"], "finance")

    def test_stale_status_does_not_pull_a_bill_back(self):
        rows = [act("Introduced and Referred", "10/29/2026"),
                act("REPORTED FAVORABLY, RULE SUSPENSION REQUESTED", "12/2/2026", "Committee on Finance"),
                act("READ AND ORDERED PLACED ON NEXT WEEK'S SECOND READING CALENDAR", "12/3/2026")]
        agenda = [{"meeting_id": "1", "body": "Committee on Finance", "meeting_date": "2026-12-02",
                   "section": "Items for Discussion", "file_number": "260001"}]
        got = run({"file_number": "260001", "type": "Bill", "status": "REPORTED FAVORABLY, SUSPENSION"}, rows, agenda)
        self.assertEqual((got["stage"], got["stage_date"]), ("final_passage_calendar", "2026-12-03"))
        self.assertIn("hearing_held", got["reached"].split(";"))
        self.assertEqual(got["skipped"], "")

    def test_referral_implied_by_hearing_and_calendar_never_skipped(self):
        rows = [act("Introduced", "2/16/2023"),
                act("HEARING HELD", "3/20/2023", "Committee on Transportation and Public Utilities"),
                act("REPORTED FAVORABLY", "3/20/2023", "Committee on Transportation and Public Utilities"),
                act("READ", "3/23/2023"),
                act("PASSED", "3/30/2023", result="Pass"),
                act("SIGNED", "4/12/2023", "MAYOR")]
        got = run({"file_number": "260001", "type": "Bill", "status": "ENACTED"}, rows)
        self.assertEqual(got["skipped"], "")


if __name__ == "__main__":
    unittest.main()
