"""What agendas.py records when a meeting it already had is moved, called off or deleted, and when
needs_refresh.py asks for new bills. Nothing here touches the network."""
import os
import sys
import unittest
import urllib.error
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import agendas as A  # noqa: E402
import needs_refresh as N  # noqa: E402

HALL = "Room 400, City Hall"


def meeting(**kw):
    return {"meeting_id": "1", "body": "Committee on Rules", "meeting_date": "2026-12-10", "meeting_time": "10:00 AM",
            "location": HALL, "status": "scheduled", "detail_url": "https://example.test/m", **kw}


def page(date, time):
    return (f'<span id="ctl00_ContentPlaceHolder1_lblDateX" style="x">Meeting date/time:</span>'
            f'<span id="ctl00_ContentPlaceHolder1_lblDate" style="x">{date}</span>'
            f'<span id="ctl00_ContentPlaceHolder1_lblTime" style="x">{time}</span>').encode()


class Changes(unittest.TestCase):
    def test_nothing_changed(self):
        self.assertEqual(A.changes(meeting(), meeting()), [])

    def test_new_date_and_new_time_are_one_move(self):
        self.assertEqual(A.changes(meeting(), meeting(meeting_date="2026-12-11", meeting_time="1:00 PM")),
                         [("meeting_moved", "2026-12-10 10:00 AM -> 2026-12-11 1:00 PM")])

    def test_cancellation_is_not_also_a_move_or_a_new_room(self):
        # The real 2026-11-13 row: the time goes blank and the notice is run on after the room.
        off = meeting(meeting_time="", status="canceled", location=HALL + " THIS HEARING HAS BEEN CANCELLED")
        self.assertEqual(A.changes(meeting(), off), [("status_changed", "scheduled -> canceled")])

    def test_put_back_on(self):
        self.assertEqual(A.changes(meeting(status="canceled", meeting_time=""), meeting()),
                         [("status_changed", "canceled -> scheduled")])

    def test_new_room(self):
        self.assertEqual(A.changes(meeting(), meeting(location="Room 696, City Hall")),
                         [("location_changed", f"{HALL} -> Room 696, City Hall")])

    def test_a_notice_added_to_the_room_is_not_a_new_room(self):
        self.assertEqual(A.changes(meeting(), meeting(location=HALL + " PLEASE USE THE AGENDA PDF to select an item")), [])

    def test_status_words(self):
        self.assertEqual(A.status_of("Canceled", ""), "canceled")
        self.assertEqual(A.status_of("Postponed", ""), "postponed")
        self.assertEqual(A.status_of("", "This hearing has been CANCELLED."), "canceled")
        self.assertEqual(A.status_of("Recessed", ""), "scheduled")  # it met


class LeftTheCalendar(unittest.TestCase):
    def test_only_upcoming_meetings_are_missing(self):
        have = {"1": meeting(), "2": meeting(meeting_id="2", meeting_date="2026-12-01"),
                "3": meeting(meeting_id="3", status="removed"), "4": meeting(meeting_id="4")}
        self.assertEqual([m["meeting_id"] for m in A.missing(have, {"4": {}}, "2026-12-05")], ["1"])

    def test_deleted_meeting(self):
        gone = urllib.error.HTTPError("u", 410, "Gone", {}, None)
        with mock.patch.object(A, "get", side_effect=gone):
            self.assertEqual(A.recheck(meeting())["status"], "removed")

    def test_an_outage_changes_nothing(self):
        for err in (urllib.error.HTTPError("u", 503, "x", {}, None), TimeoutError()):
            with mock.patch.object(A, "get", side_effect=err):
                self.assertEqual(A.recheck(meeting()), meeting())
        with mock.patch.object(A, "get", return_value=b"<html>maintenance</html>"):
            self.assertEqual(A.recheck(meeting()), meeting())

    def test_moved_past_the_calendar_window(self):
        with mock.patch.object(A, "get", return_value=page("3/4/2027", "1:00 PM")):
            m = A.recheck(meeting())
        self.assertEqual(A.changes(meeting(), m), [("meeting_moved", "2026-12-10 10:00 AM -> 2027-03-04 1:00 PM")])


class NeedsRefresh(unittest.TestCase):
    def item(self, fn, date="2026-12-10", body="CITY COUNCIL"):
        return {"file_number": fn, "meeting_date": date, "body": body}

    def test_new_numbers_on_a_recent_session_only(self):
        items = [self.item("261103"), self.item("261104-A"), self.item("261200", date="2026-12-17"),
                 self.item("250001", date="2026-11-01"), self.item("261300", body="Committee on Rules")]
        self.assertEqual(N.unrecorded(items, {"261104"}, "2026-12-10"), ["261103"])


if __name__ == "__main__":
    unittest.main()
