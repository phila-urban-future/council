import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import public_meetings as pm  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "public_meetings")


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return fh.read()


class Parsing(unittest.TestCase):
    def test_calendar_and_agendas(self):
        meetings = pm.parse_calendar(fixture("calendar.html"))
        pm.attach_agendas(meetings, pm.parse_agendas(fixture("agendas.html")))
        by_id = {m["meeting_id"]: m for m in meetings}
        self.assertIn("2027-01-28-planning_commission-1300", by_id)
        cdr = by_id["2027-01-05-civic_design_review-1300"]
        self.assertTrue(cdr["agenda_url"].endswith("CDR-Agenda_January-2027.pdf"))
        self.assertEqual(by_id["2027-01-28-planning_commission-1300"]["agenda_url"], "")

    def test_civus_takes_zoning_board_only_in_eastern_time(self):
        meetings = pm.parse_civus(fixture("civus.xml"))
        self.assertEqual({m["body_slug"] for m in meetings}, {"zoning_board"})
        self.assertEqual(meetings[0]["meeting_time"], "9:30 AM")


class Merging(unittest.TestCase):
    NOW = "2026-12-30T12:00:00Z"

    def rows(self):
        return pm.merge([], pm.parse_calendar(fixture("calendar.html")), {"phila.gov"}, self.NOW)

    def test_first_seen_is_kept(self):
        new = pm.parse_calendar(fixture("calendar.html"))
        again = pm.merge(self.rows(), new, {"phila.gov"}, "2026-12-31T12:00:00Z")
        self.assertEqual({r["first_seen_utc"] for r in again}, {self.NOW})

    def test_dropped_meeting_is_removed_only_inside_the_listed_dates(self):
        new = [m for m in pm.parse_calendar(fixture("calendar.html")) if m["meeting_date"] != "2027-01-05"]
        status = {r["meeting_id"]: r["status"] for r in pm.merge(self.rows(), new, {"phila.gov"}, self.NOW)}
        self.assertEqual(status["2027-01-05-civic_design_review-1300"], "removed")

    def test_a_source_that_did_not_answer_changes_nothing(self):
        self.assertEqual(pm.merge(self.rows(), [], set(), self.NOW), self.rows())


if __name__ == "__main__":
    unittest.main()
