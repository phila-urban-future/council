"""Tests for refetch_plan.py: which detail pages the weekly run fetches again.

No network: the plan reads only the restored details.jsonl, legislation.csv and
meetings/. Run from the repository root with
`python -m unittest discover -s collect/tests`.
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import refetch_plan as R  # noqa: E402
from test_pending_refresh import write_legislation  # noqa: E402

NOW = dt.datetime(2026, 12, 21, 18, 0, tzinfo=dt.timezone.utc)
OLD = "2026-12-05T03:00:00Z"


class Plan(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.makedirs("meetings/2026")

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def details(self, recs):
        with open("details.jsonl", "w") as fh:
            for r in recs:
                fh.write(json.dumps(r) + "\n")

    def meeting(self, mid, date, file_numbers, body="Committee on Finance"):
        with open(f"meetings/2026/{mid}.toml", "w") as fh:
            fh.write(f'meeting_id = "{mid}"\nbody = "{body}"\nmeeting_date = "{date}"\n')
            for fn in file_numbers:
                fh.write(f'\n[[items]]\nfile_number = "{fn}"\nseq = 1\n')

    def plan(self, rotate=2):
        return R.plan("2026-12-05", rotate=rotate, now=NOW, details="details.jsonl",
                      legislation="legislation.csv", meetings_dir="meetings")

    def test_what_may_have_moved_comes_first_then_the_oldest(self):
        self.details([
            {"file_number": "err", "fetched": OLD},
            {"file_number": "err", "error": True, "fetched": OLD},   # last record is an error
            {"file_number": "agenda", "fetched": OLD},
            {"file_number": "live", "fetched": OLD},
            {"file_number": "changed", "fetched": OLD},
            {"file_number": "done-a"},                                # before the stamp: oldest of all
            {"file_number": "done-b", "fetched": "2026-11-01T00:00:00Z"},
            {"file_number": "done-c", "fetched": OLD},
        ])
        self.meeting("1", "2026-12-10", ["agenda"])
        self.meeting("2", "2026-11-20", ["done-c"])  # before the last scrape: not a reason
        write_legislation("legislation.csv", [
            {"file_number": "live", "outcome": "pending"},
            {"file_number": "changed", "outcome": "passed", "year": "2019", "last_changed": "2026-12-09"},
            {"file_number": "done-a", "outcome": "passed"},
            {"file_number": "done-b", "outcome": "died"},
            {"file_number": "done-c", "outcome": "passed"},
        ])
        p = self.plan()
        self.assertEqual(p["priority"], ["err", "agenda", "changed", "live"])
        self.assertEqual(p["rotation"], ["done-a", "done-b"])
        self.assertEqual(p["counts"]["not_due"], 1)
        self.assertEqual(p["planned_at"], "2026-12-21T18:00:00Z")

    def test_an_item_fetched_in_the_last_hours_is_left_out(self):
        # A run started again the same day resumes instead of fetching it twice.
        self.details([{"file_number": "live", "fetched": "2026-12-21T10:00:00Z"},
                      {"file_number": "old", "fetched": "2026-12-21T10:00:00Z"}])
        write_legislation("legislation.csv", [{"file_number": "live", "outcome": "pending"}])
        p = self.plan()
        self.assertEqual((p["priority"], p["rotation"]), ([], []))

    def test_an_agenda_item_with_no_record_is_left_to_harvest_details(self):
        # New items are fetched as new, ahead of any plan.
        self.details([])
        self.meeting("1", "2026-12-10", ["261200"])
        write_legislation("legislation.csv", [])
        self.assertEqual(self.plan()["priority"], [])

    def test_main_writes_the_plan_and_needs_the_scrape_date(self):
        self.details([{"file_number": "a"}])
        os.makedirs("data/processed")
        write_legislation("data/processed/legislation.csv", [])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.main([]), 2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(R.main(["--since-tag", "harvest-2026-12-05-1", "--rotate", "5"]), 0)
        with open(R.OUT) as fh:
            p = json.load(fh)
        self.assertEqual((p["since"], p["rotation"]), ("2026-12-05", ["a"]))


if __name__ == "__main__":
    unittest.main()
