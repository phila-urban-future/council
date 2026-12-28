"""A blocked Legistar must not look like a quiet one: each stage fails or counts the page as failed.

No network: every request is answered by a block page, as an error or as a normal answer.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import agendas  # noqa: E402
import harvest_details as hd  # noqa: E402
import harvest_sessions as hs  # noqa: E402
import polite  # noqa: E402
import rollcalls as rc  # noqa: E402

BLOCK = b"<!DOCTYPE html><html><title>Access Denied</title><body>Checking your browser</body></html>"
EMPTY = b'<html><table id="ctl00_ContentPlaceHolder1_gridCalendar"></table></html>'


def denied(*a, **k):
    raise urllib.error.HTTPError("u", 403, "Access Denied", {}, None)


class Blocked(unittest.TestCase):
    def setUp(self):
        old, tmp = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, old)
        for p in (mock.patch("time.sleep"), mock.patch.object(polite, "RPS", 0), contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)

    def answers(self):
        for a in (denied, lambda *a, **k: io.BytesIO(BLOCK)):
            with mock.patch("urllib.request.urlopen", a):
                yield

    def test_bill_and_roll_call_pages_count_as_failed(self):
        for _ in self.answers():
            self.assertTrue(hd.fetch_one({"file_number": "261000", "url": "https://x/1"})["error"])
            self.assertTrue(rc.fetch("https://x/2")["error"])

    def test_the_calendar_and_a_meeting_page_stop_the_agenda_watch(self):
        for _ in self.answers():
            for read in (lambda: agendas.calendar("This Month"), lambda: agendas.detail_items("https://x/3")):
                with self.assertRaises((urllib.error.HTTPError, polite.NotLegistar)):
                    read()

    def test_an_empty_month_is_fine(self):
        with mock.patch("urllib.request.urlopen", lambda *a, **k: io.BytesIO(EMPTY)):
            self.assertEqual(agendas.calendar("This Month"), [])

    def test_a_session_page_fails_the_run(self):
        os.makedirs("grid")
        with open("grid/2026.json", "w") as fh:
            json.dump([{"file_number": "261000", "file_created": "12/10/2026"}], fh)
        meeting = {"meeting_id": "1", "meeting_date": "2026-12-10", "detail_url": "https://x/4", "items": [{}]}
        # The last is a real page that lists nothing, though the agenda had items.
        for page in (BLOCK, EMPTY):
            with mock.patch.object(hs, "sessions", lambda *a: [meeting]), mock.patch("urllib.request.urlopen", lambda *a, **k: io.BytesIO(page)):
                self.assertEqual(hs.discover(None, "2026-12-16"), 1)

    def test_how_many_failures_are_too_many(self):
        self.assertFalse(polite.too_many_failed(5, 229))
        self.assertTrue(polite.too_many_failed(12, 229))
        self.assertTrue(polite.too_many_failed(229, 229))
        self.assertFalse(polite.too_many_failed(1, 1))


if __name__ == "__main__":
    unittest.main()
