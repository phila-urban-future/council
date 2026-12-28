"""Tests for scripts/harvest_summary.py: how a weekly harvest that stopped at a deadline is reported.

Green with a warning when only background work (the rotation, bill text) is left; red when items that
may have moved, or roll calls, are left; the count of detail pages read spans every pass.
"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("hs", os.path.join(HERE, "scripts", "harvest_summary.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


class Summary(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.makedirs(S.STATUS_DIR)
        env = mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": os.path.join(self.dir.name, "summary.md")})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def status(self, stage, **kw):
        with open(os.path.join(S.STATUS_DIR, f"{stage}.json"), "w") as fh:
            json.dump({"to_fetch": 10, "fetched": 10, "remaining": 0, "remaining_priority": 0, **kw}, fh)

    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = S.main(list(argv))
        return rc, out.getvalue()

    def test_complete(self):
        for stage in ("details", "rollcalls", "text"):
            self.status(stage)
        rc, out = self.run_main()
        self.assertEqual(rc, 0)
        self.assertNotIn("::warning::", out)
        with open("summary.md") as fh:
            self.assertIn("Weekly harvest: complete", fh.read())

    def test_many_failed_pages_are_red_and_a_few_are_not(self):
        ok = {"to_fetch": 229, "errors": 2, "remaining": 0, "remaining_priority": 0}
        self.assertEqual(S.verdict({"details": ok})[0], "complete")
        self.assertEqual(S.verdict({"details": {**ok, "errors": 229}})[0], "failed")
        self.assertEqual(S.verdict({"details": ok, "rollcalls": {**ok, "to_fetch": 13, "errors": 13}})[0], "failed")

    def test_only_rotation_left_is_green_with_a_warning(self):
        self.status("details", remaining=700)
        self.status("text", remaining=30)
        rc, out = self.run_main()
        self.assertEqual(rc, 0)
        self.assertIn("::warning::", out)

    def test_items_that_may_have_moved_left_is_red(self):
        self.status("details", remaining=700, remaining_priority=12)
        rc, out = self.run_main()
        self.assertEqual(rc, 1)
        self.assertIn("::error::", out)

    def test_roll_calls_left_is_red(self):
        self.status("details")
        self.status("rollcalls", remaining=3, remaining_priority=3)
        self.assertEqual(self.run_main()[0], 1)

    def test_pages_read_are_counted_over_every_pass(self):
        with open("details.jsonl", "w") as fh:
            for fetched in ("2026-12-05T03:00:00Z", "2026-12-21T09:10:00Z", "2026-12-21T11:00:00Z"):
                fh.write(json.dumps({"file_number": fetched, "fetched": fetched}) + "\n")
            fh.write(json.dumps({"file_number": "e", "error": True, "fetched": "2026-12-21T10:00:00Z"}) + "\n")
            fh.write('{"file_number": "torn", "fet')
        rc, out = self.run_main("--since", "2026-12-21T09:00:00Z", "--line")
        self.assertEqual(rc, 0)
        self.assertIn("Detail pages read this run: 2.", out)


if __name__ == "__main__":
    unittest.main()
