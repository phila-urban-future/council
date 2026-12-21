"""The roll-call and bill-text stages stop at HARVEST_UNTIL, keep what they wrote, and resume.

No network: each stage's fetch is faked. Run from the repository root with
`python -m unittest discover -s collect/tests`.
"""
import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import harvest_text as ht  # noqa: E402
import polite  # noqa: E402
import rollcalls as rc  # noqa: E402


class InTempDir(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        env = mock.patch.dict(os.environ, {"HARVEST_UNTIL": ""})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def status(self, stage):
        with open(os.path.join(polite.STATUS_DIR, f"{stage}.json")) as fh:
            return json.load(fh)


class Polite(InTempDir):
    def test_no_deadline_by_default(self):
        self.assertFalse(polite.out_of_time())

    def test_a_past_deadline_is_out_of_time_a_future_one_is_not(self):
        with mock.patch.dict(os.environ, {"HARVEST_UNTIL": "1"}):
            self.assertTrue(polite.out_of_time())
        with mock.patch.dict(os.environ, {"HARVEST_UNTIL": "99999999999"}):
            self.assertFalse(polite.out_of_time())

    def test_open_for_append_closes_a_torn_line(self):
        with open("x.jsonl", "w") as fh:
            fh.write('{"a": 1}\n{"b": ')
        with polite.open_for_append("x.jsonl") as fh:
            fh.write('{"c": 3}\n')
        with open("x.jsonl") as fh:
            self.assertEqual(fh.read().splitlines(), ['{"a": 1}', '{"b": ', '{"c": 3}'])


def item(fn, *tallies):
    return {"file_number": fn, "title": "t", "prime": "p", "issue": "i", "work_kind": "w", "year": "2026",
            "history": [{"date": "1/1/2026", "tally": t, "body": "CITY COUNCIL",
                         "history_url": f"https://x/{fn}/{k}"} for k, t in enumerate(tallies)]}


class RollCalls(InTempDir):
    def setUp(self):
        super().setUp()
        with open("items.json", "w") as fh:
            json.dump([item("1", "17:0", "16:1"), item("2", "15:2")], fh)
        self.fetched = []

    def fake_fetch(self, url):
        self.fetched.append(url)
        return {"url": url, "votes": [{"member": "Councilmember A", "vote": "Yes"}], "n_votes": 1}

    def run_main(self):
        with mock.patch.object(rc, "fetch", side_effect=self.fake_fetch), \
                contextlib.redirect_stdout(io.StringIO()):
            return rc.main()

    def test_a_passed_deadline_fetches_nothing_and_says_partial(self):
        with mock.patch.dict(os.environ, {"HARVEST_UNTIL": "1"}):
            self.assertEqual(self.run_main(), polite.PARTIAL_EXIT)
        self.assertEqual(self.fetched, [])
        self.assertEqual(self.status("rollcalls")["remaining"], 3)

    def test_a_restored_cache_is_not_fetched_again_but_its_errors_are(self):
        with open(rc.OUT, "w") as fh:
            fh.write(json.dumps({"url": "https://x/1/0", "votes": []}) + "\n")
            fh.write(json.dumps({"url": "https://x/1/1", "error": True}) + "\n")
            fh.write('{"url": "https://x/2/0", "vo')  # torn by a kill
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(sorted(self.fetched), ["https://x/1/1", "https://x/2/0"])
        with open(rc.OUT) as fh:
            lines = fh.read().splitlines()
        self.assertEqual(json.loads(lines[-1])["n_votes"], 1)  # not glued onto the torn line


class BillText(InTempDir):
    def setUp(self):
        super().setUp()
        os.makedirs("data/processed")
        with open("data/processed/legislation.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, ["file_number", "type", "url", "outcome", "status"])
            w.writeheader()
            for fn in ("1", "2", "3"):
                w.writerow({"file_number": fn, "type": "Bill", "url": f"https://x/{fn}",
                            "outcome": "passed", "status": "ENACTED"})
        self.paths = mock.patch.multiple(
            ht, OUT_DIR=ht.Path("data/bill_text"), LEGISLATION=ht.Path("data/processed/legislation.csv"),
            INDEX=ht.Path("data/processed/bill_text.csv"),
            INDEX_SECTIONS=ht.Path("data/processed/bill_text_sections.csv"))
        self.paths.start()
        self.addCleanup(self.paths.stop)
        self.fetched = []

    def fake_one(self, row):
        self.fetched.append(row["file_number"])
        return {"file_number": row["file_number"], "markup": "x", "sha256": "s", "versions": [],
                "version": "", "status": "ENACTED", "attachments": [], "title": "t"}

    def run_main(self, out_of_time=None):
        with contextlib.ExitStack() as st:
            st.enter_context(mock.patch.object(ht, "harvest_one", side_effect=self.fake_one))
            st.enter_context(contextlib.redirect_stdout(io.StringIO()))
            if out_of_time:
                st.enter_context(mock.patch.object(ht.polite, "out_of_time", side_effect=out_of_time))
            return ht.main(["--workers", "1"])

    def test_stops_at_the_deadline_and_the_next_run_fetches_the_rest(self):
        clock = iter([False] + [True] * 10)
        self.assertEqual(self.run_main(out_of_time=lambda: next(clock)), polite.PARTIAL_EXIT)
        self.assertEqual(self.fetched, ["1"])
        self.assertEqual(sorted(p.name for p in ht.OUT_DIR.iterdir()), ["1.json"])
        self.assertEqual(self.status("text")["remaining"], 2)
        self.fetched = []
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.fetched, ["2", "3"])

    def test_writes_leave_no_temporary_file_and_clear_a_stale_one(self):
        ht.OUT_DIR.mkdir(parents=True)
        (ht.OUT_DIR / "9.json.tmp").write_text('{"cut off', encoding="utf-8")
        self.run_main()
        self.assertEqual(sorted(p.name for p in ht.OUT_DIR.iterdir()), ["1.json", "2.json", "3.json"])


if __name__ == "__main__":
    unittest.main()
