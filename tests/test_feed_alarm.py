"""scripts/feed_alarm.py: when the alarm goes off, and what happens to its issue."""
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import feed_alarm as A

NOW = datetime(2026, 12, 28, 14, tzinfo=timezone.utc)


def feed(stale="2026-12-30T17:16:54Z", **more):
    return {"generated_at": "2026-12-28T12:42:43Z", "stale_after": stale,
            "sources": {"bills": "2026-12-25T17:16:54Z", "roll_calls": None}, **more}


def kinds(f):
    return [k for k, _ in A.problems("all.json", f, NOW)]


class Problems(unittest.TestCase):
    def test_current(self):
        self.assertEqual(kinds(feed()), [])

    def test_stale(self):
        self.assertEqual(kinds(feed("2026-12-28T14:00:00Z")), ["stale"])
        text = A.problems("all.json", feed("2026-12-27T00:00:00Z"), NOW)[0][1]
        self.assertIn("bills: Dec 25, 2026, 17:16 UTC", text)
        self.assertIn("roll calls: unknown", text)

    def test_a_missing_or_broken_time_is_a_problem(self):
        for value in (None, "", "soon", 5, "2026-12-30T17:16:54"):
            self.assertEqual(kinds(feed(value)), ["unknown"], value)
        self.assertEqual(kinds({}), ["unknown"])

    def test_unreadable(self):
        self.assertEqual(kinds(None), ["unreadable"])


class Reading(unittest.TestCase):
    def test_a_blip_is_not_an_alarm(self):
        answers = [OSError("reset"), ValueError("not JSON"), feed()]

        def get(url):
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        waits = []
        self.assertEqual(A.read("u", get, waits.append), feed())
        self.assertEqual(waits, [A.WAIT, A.WAIT])

    def test_every_feed_is_read_and_a_dead_site_is_reported(self):
        urls = []

        def get(url):
            urls.append(url)
            raise OSError("down")
        found = A.check("council", NOW, get, lambda s: None)
        self.assertEqual([k for k, _ in found], ["unreadable"] * len(A.FEEDS))
        self.assertEqual(len(urls), A.TRIES * len(A.FEEDS))
        self.assertEqual(urls[0], "https://data.cpuf.org/council/alerts/events.json")


class Issue(unittest.TestCase):
    stale, dead = ("stale", "Old."), ("unreadable", "Gone.")

    def test_decide(self):
        body = A.issue_body("council", [self.stale], "")
        self.assertIsNone(A.decide([], None))
        self.assertEqual(A.decide([self.stale], None), "open")
        self.assertIsNone(A.decide([self.stale], body))
        self.assertEqual(A.decide([self.stale, self.dead], body), "comment")
        self.assertEqual(A.decide([], body), "close")


if __name__ == "__main__":
    unittest.main()
