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
        meetings = pm.parse_calendar(fixture("calendar.html"), pm.PAGES[0])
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


class OtherBodies(unittest.TestCase):
    def test_committees_are_not_read_as_the_commission(self):
        history = pm.parse_calendar(fixture("calendar_history.html"), pm.PAGES[1])
        self.assertEqual({m["body_slug"] for m in history},
                         {"historical_commission", "architectural_committee", "historic_designation_committee"})

    def test_art_commission_agenda_names(self):
        self.assertEqual(pm.agenda_key("20261209_art-commission-meeting-agenda.pdf"),
                         ("art_commission", "2026-12-09"))
        self.assertEqual(pm.agenda_key("2026.12.16_sign-streetery-committee-agenda-final.pdf"),
                         ("sign_streetery_committee", "2026-12-16"))


class Merging(unittest.TestCase):
    NOW = "2026-12-30T12:00:00Z"

    def rows(self):
        return pm.merge([], pm.parse_calendar(fixture("calendar.html"), pm.PAGES[0]), {"phila.gov"}, self.NOW)

    def test_first_seen_is_kept(self):
        new = pm.parse_calendar(fixture("calendar.html"), pm.PAGES[0])
        again = pm.merge(self.rows(), new, {"phila.gov"}, "2026-12-31T12:00:00Z")
        self.assertEqual({r["first_seen_utc"] for r in again}, {self.NOW})

    def test_dropped_meeting_is_removed_only_inside_the_listed_dates(self):
        new = [m for m in pm.parse_calendar(fixture("calendar.html"), pm.PAGES[0]) if m["meeting_date"] != "2027-01-05"]
        status = {r["meeting_id"]: r["status"] for r in pm.merge(self.rows(), new, {"phila.gov"}, self.NOW)}
        self.assertEqual(status["2027-01-05-civic_design_review-1300"], "removed")

    def test_a_source_that_did_not_answer_changes_nothing(self):
        self.assertEqual(pm.merge(self.rows(), [], set(), self.NOW), self.rows())


if __name__ == "__main__":
    unittest.main()
