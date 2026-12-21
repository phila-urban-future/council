"""Tests for harvest_details.py's history-table parsing.

Run with `python3 -m unittest discover tests`. The fixture is a trimmed copy of
bill 250099's real detail page (fetched 2026-11-09), whose top row is a
committee hearing listed on the day it happened, with no "Action details" link
yet. Before the fix, every link on the page was collected with one findall and
zipped onto rows by position, so that row took the next row's link, each later
row took its neighbour's, and "2/13/2025 Introduced and Referred" got none.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import harvest_details as hd  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "legislation_detail_250099.html")
H = "https://phila.legistar.com/HistoryDetail.aspx?"

# What data/processed/actions.csv published for 250099 on 2026-11-09, fetched
# before the linkless hearing row appeared: the right link for each action.
EXPECTED = [
    ("11/9/2026", "", ""),
    ("3/11/2025", "HEARING NOTICES SENT", H + "ID=32866608&GUID=F792611E-B766-4BF8-860C-1CF62AEAD509"),
    ("3/11/2025", "HEARING HELD", H + "ID=32923024&GUID=12CECB7E-CBB5-4F21-BF13-FD31604CF950"),
    ("3/11/2025", "RECESSED", H + "ID=32923025&GUID=0F37E7BA-2596-4253-8958-7F58333785A6"),
    ("2/13/2025", "Introduced and Referred", H + "ID=32639301&GUID=7620A8C1-5A68-47AE-8343-83E03C74F6B9"),
]


def row(date, action, details_cell, tally=""):
    return (f'<tr class="rgRow"><td>{date}</td><td>0</td><td><a>CITY COUNCIL</a></td>'
            f'<td>{action}</td><td>{"Pass" if tally else "&nbsp;"}</td><td>{tally or "&nbsp;"}</td>'
            f'<td>{details_cell}</td><td><a href="MeetingDetail.aspx?ID=1&amp;GUID=M">Meeting&nbsp;details</a></td></tr>')


def link(n):
    return (f'<a id="ctl00_ContentPlaceHolder1_gridLegislation_ctl00_ctl{n:02d}_hypDetails" onclick="var obj = radopen(&#39;HistoryDetail.aspx?ID={n}&amp;GUID=G{n}&#39;, '
            f'&#39;HistoryDetail&#39;); return false;" href="#">Action&nbsp;details</a>')


NOT_AVAILABLE = '<a id="ctl00_ContentPlaceHolder1_gridLegislation_ctl00_ctl99_hypDetails" class="draftActionHyplink" style="color:Gray;">Not&nbsp;available</a>'


class RealPageFixture(unittest.TestCase):
    def setUp(self):
        with open(FIXTURE, encoding="utf-8") as fh:
            self.rec = hd.parse_detail(fh.read(), "250099", "https://example/detail")

    def test_each_row_keeps_its_own_link(self):
        got = [(h["date"], h["action"], h["history_url"]) for h in self.rec["history"]]
        self.assertEqual(got, EXPECTED)

    def test_row_without_link_is_blank_not_borrowed(self):
        self.assertEqual(self.rec["history"][0]["history_url"], "")

    def test_oldest_row_keeps_its_link(self):
        # The row the positional zip used to leave blank.
        self.assertTrue(self.rec["history"][-1]["history_url"].endswith("ID=32639301&GUID=7620A8C1-5A68-47AE-8343-83E03C74F6B9"))

    def test_other_fields_still_parse(self):
        self.assertEqual(self.rec["sponsors"], ["Councilmember Jones"])
        self.assertEqual(self.rec["n_actions"], 5)
        self.assertEqual(self.rec["history"][0]["body"], "Committee on Streets and Services")


class SyntheticRows(unittest.TestCase):
    def test_linkless_row_in_middle_does_not_move_a_roll_call(self):
        # The case that matters for votes.csv: a roll-call row BELOW a linkless
        # row must keep its own HistoryDetail link, or rollcalls.py fetches the
        # wrong action's roll call and files it under this row's date and tally.
        body = "<table>" + "".join([
            row("6/5/2025", "READ AND PASSED", link(3), tally="14:3"),
            row("5/29/2025", "", NOT_AVAILABLE),
            row("5/22/2025", "REPORTED FAVORABLY", link(1)),
        ]) + "</table>"
        hist = hd.parse_history(body)
        self.assertEqual([h["history_url"] for h in hist],
                         [H + "ID=3&GUID=G3", "", H + "ID=1&GUID=G1"])
        self.assertEqual(hist[0]["tally"], "14:3")

    def test_link_outside_a_history_row_is_ignored(self):
        # A HistoryDetail link elsewhere on the page must not be picked up.
        body = (f"<div>{link(99)}</div><table>"
                + row("6/5/2025", "READ AND PASSED", link(3), tally="17:0") + "</table>")
        self.assertEqual([h["history_url"] for h in hd.parse_history(body)],
                         [H + "ID=3&GUID=G3"])

    def test_other_history_detail_text_in_row_is_ignored(self):
        # Only the row's own _hypDetails control counts, not any HistoryDetail
        # text elsewhere in the row (here, in a draft row's video link).
        stray = '<a href="HistoryDetail.aspx?ID=7&amp;GUID=G7">x</a>'
        body = "<table>" + row("5/29/2025", "", NOT_AVAILABLE + stray) + "</table>"
        self.assertEqual(hd.parse_history(body)[0]["history_url"], "")

    def test_records_carry_parser_version(self):
        rec = hd.parse_detail("<table>" + row("6/5/2025", "X", link(3)) + "</table>", "1", "u")
        self.assertEqual(rec["parser"], hd.PARSER_VERSION)

    def test_every_row_has_history_url_key(self):
        hist = hd.parse_history("<table>" + row("5/29/2025", "", NOT_AVAILABLE) + "</table>")
        self.assertEqual(hist[0]["history_url"], "")


class Resume(unittest.TestCase):
    def test_records_from_an_older_parser_are_refetched(self):
        # A local details.jsonl written before the fix must not be skipped as
        # "already fetched", or its shifted links get republished.
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "grid"))
            grid = [{"file_number": fn, "url": f"https://x/{fn}"} for fn in ("old", "cur", "new")]
            with open(os.path.join(d, "grid", "2025.json"), "w") as fh:
                json.dump(grid, fh)
            with open(os.path.join(d, hd.OUT), "w") as fh:
                fh.write(json.dumps({"file_number": "old", "history": []}) + "\n")
                fh.write(json.dumps({"file_number": "cur", "parser": hd.PARSER_VERSION}) + "\n")
            fetched = []
            cwd = os.getcwd()
            try:
                os.chdir(d)
                with mock.patch.object(hd, "fetch_one", side_effect=lambda r: fetched.append(r["file_number"]) or None), \
                        contextlib.redirect_stdout(io.StringIO()):
                    hd.main(grid_dir="grid", workers=1)
            finally:
                os.chdir(cwd)
            self.assertEqual(sorted(fetched), ["new", "old"])


class InTempDir(unittest.TestCase):
    """A grid of five items in a temporary directory; fetch_one and the clock are faked, no network."""

    GRID = ["a", "b", "c", "d", "e"]

    def setUp(self):
        self.old = os.getcwd()
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.makedirs("grid")
        with open(os.path.join("grid", "2026.json"), "w") as fh:
            json.dump([{"file_number": fn, "url": f"https://x/{fn}"} for fn in self.GRID], fh)
        self.fetched = []
        env = mock.patch.dict(os.environ, {"HARVEST_UNTIL": ""})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def fake_fetch(self, r, **extra):
        self.fetched.append(r["file_number"])
        return {"file_number": r["file_number"], "url": r["url"], "parser": hd.PARSER_VERSION,
                "fetched": hd.now_utc(), "sponsors": ["New"], **extra}

    def run_main(self, fetch=None, refetch=None, out_of_time=None):
        patches = [mock.patch.object(hd, "fetch_one", side_effect=fetch or self.fake_fetch),
                   contextlib.redirect_stdout(io.StringIO())]
        if out_of_time is not None:
            patches.append(mock.patch.object(hd.polite, "out_of_time", side_effect=out_of_time))
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            return hd.main(grid_dir="grid", workers=1, refetch=refetch)

    def records(self):
        return hd.read_records(hd.OUT)

    def status(self):
        with open(os.path.join("harvest_status", "details.json")) as fh:
            return json.load(fh)

    def write_details(self, recs):
        with open(hd.OUT, "w") as fh:
            for r in recs:
                fh.write(json.dumps({"parser": hd.PARSER_VERSION, **r}) + "\n")


class Deadline(InTempDir):
    def test_a_passed_deadline_fetches_nothing_and_says_partial(self):
        with mock.patch.dict(os.environ, {"HARVEST_UNTIL": str(1)}):  # 1970: long past
            self.assertEqual(self.run_main(), hd.polite.PARTIAL_EXIT)
        self.assertEqual(self.fetched, [])
        st = self.status()
        self.assertEqual((st["fetched"], st["remaining"], st["remaining_priority"]), (0, 5, 5))

    def test_no_deadline_finishes_and_exits_0(self):
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(sorted(self.fetched), self.GRID)
        self.assertEqual(self.status()["remaining"], 0)

    def test_stops_mid_run_keeps_what_it_read_and_the_next_run_resumes(self):
        clock = iter([False, False] + [True] * 10)  # time runs out after two fetches
        self.assertEqual(self.run_main(out_of_time=lambda: next(clock)), hd.polite.PARTIAL_EXIT)
        self.assertEqual(self.fetched, ["a", "b"])
        self.assertEqual([r["file_number"] for r in self.records()], ["a", "b"])
        self.assertEqual(self.status()["remaining"], 3)
        # The next run (no deadline) fetches only what is left.
        self.fetched = []
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.fetched, ["c", "d", "e"])
        self.assertEqual(sorted(r["file_number"] for r in self.records()), self.GRID)


class DurableWrites(InTempDir):
    def test_each_record_is_on_disk_as_soon_as_it_is_fetched(self):
        seen_on_disk = []

        def fetch(r):
            seen_on_disk.append(len(self.records()))  # what a kill at this moment would leave
            return self.fake_fetch(r)

        self.run_main(fetch=fetch)
        self.assertEqual(seen_on_disk, [0, 1, 2, 3, 4])

    def test_a_torn_last_line_does_not_swallow_the_next_record(self):
        with open(hd.OUT, "w") as fh:
            fh.write(json.dumps({"file_number": "a", "parser": hd.PARSER_VERSION}) + "\n")
            fh.write('{"file_number": "b", "parser": 2, "spons')  # killed mid-write
        self.run_main()
        recs = self.records()
        self.assertEqual(sorted(r["file_number"] for r in recs), self.GRID)
        self.assertNotIn("a", self.fetched)
        self.assertIn("b", self.fetched)  # the torn record is not "already fetched"

    def test_a_failed_refetch_keeps_the_good_record(self):
        # build_db.py keeps the last record per item and skips an error record, so an error
        # appended after a good record would drop a bill that was there.
        self.write_details([{"file_number": fn, "sponsors": ["Old"]} for fn in self.GRID])
        plan = {"planned_at": "2999-01-01T00:00:00Z", "priority": ["c"], "rotation": []}
        with open("refetch.json", "w") as fh:
            json.dump(plan, fh)
        with mock.patch.object(hd.time, "sleep"):
            self.run_main(fetch=lambda r: self.fake_fetch(r, error=True), refetch="refetch.json")
        self.assertEqual(self.fetched, ["c", "c"])  # the pass, then the one-at-a-time retry
        self.assertEqual([r for r in self.records() if r["file_number"] == "c"],
                         [{"file_number": "c", "parser": hd.PARSER_VERSION, "sponsors": ["Old"]}])
        self.assertEqual(self.status()["errors"], 1)


class RefetchPlan(InTempDir):
    def write_plan(self, planned_at, priority, rotation):
        with open("refetch.json", "w") as fh:
            json.dump({"planned_at": planned_at, "priority": priority, "rotation": rotation}, fh)

    def test_only_planned_items_are_refetched_priority_first(self):
        self.write_details([{"file_number": fn, "fetched": "2026-12-05T03:00:00Z", "sponsors": ["Old"]}
                            for fn in self.GRID if fn != "e"])
        self.write_plan("2026-12-21T18:00:00Z", priority=["d"], rotation=["b", "zz-not-in-grid"])
        self.assertEqual(self.run_main(refetch="refetch.json"), 0)
        # The new item first, then the plan's priority, then its rotation; a and c are not due.
        self.assertEqual(self.fetched, ["e", "d", "b"])
        st = self.status()
        self.assertEqual((st["to_fetch"], st["moved"]), (3, 2))  # d and b: sponsors Old -> New

    def test_an_item_fetched_since_the_plan_is_not_fetched_again(self):
        # A second pass of the same run (or a run started again the same day) resumes.
        self.write_details([{"file_number": fn, "fetched": "2026-12-05T03:00:00Z"} for fn in self.GRID]
                           + [{"file_number": "b", "fetched": "2026-12-21T19:00:00Z"}])
        self.write_plan("2026-12-21T18:00:00Z", priority=["a", "b"], rotation=["c"])
        self.run_main(refetch="refetch.json")
        self.assertEqual(self.fetched, ["a", "c"])

    def test_deadline_counts_priority_left_apart_from_rotation(self):
        self.write_details([{"file_number": fn, "fetched": "2026-12-05T03:00:00Z"} for fn in self.GRID])
        self.write_plan("2026-12-21T18:00:00Z", priority=["a", "b"], rotation=["c", "d"])
        clock = iter([False] + [True] * 10)
        self.assertEqual(self.run_main(refetch="refetch.json", out_of_time=lambda: next(clock)),
                         hd.polite.PARTIAL_EXIT)
        st = self.status()
        self.assertEqual((st["fetched"], st["remaining"], st["remaining_priority"]), (1, 3, 1))


class FetchedStamp(unittest.TestCase):
    def test_a_fetched_record_carries_when(self):
        page = "<table>" + row("6/5/2025", "X", link(3)) + "</table>"
        fake = mock.MagicMock()
        fake.read.return_value = page.encode()
        with mock.patch.object(hd.urllib.request, "urlopen", return_value=fake), \
                mock.patch.object(hd.polite, "throttle"):
            rec = hd.fetch_one({"file_number": "1", "url": "https://x/1"})
        self.assertRegex(rec["fetched"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


if __name__ == "__main__":
    unittest.main()
