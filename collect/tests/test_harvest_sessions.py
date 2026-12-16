"""Tests for harvest_sessions.py, the Stage 1 that replaced the browser-driven search.

Run with `python -m unittest discover -s collect/tests`. Fixtures are trimmed copies of real pages
fetched 2026-12-16: two item rows from the 2026-12-10 session's MeetingDetail page, and the header of
bill 260380's detail page. Nothing here touches the network: polite.get is patched.
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["LEGISTAR_RPS"] = "0"
import harvest_details as hd  # noqa: E402
import harvest_sessions as hs  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")
SESSION = open(os.path.join(FIX, "meeting_detail_1457596_rows.html"), encoding="utf-8").read()
DETAIL = open(os.path.join(FIX, "legislation_detail_260380_header.html"), encoding="utf-8").read()
# The grid row the 2026-12-05 search harvested for 260380.
GRID_260380 = {
    "file_number": "260380", "type": "Bill", "status": "ENACTED", "file_created": "4/23/2026",
    "final_action": "6/11/2026",
    "title": "Amending Section 10-710 of The Philadelphia Code, entitled “Dumping of Debris and Short "
             "Dumping,” to change the standard for determining violations, all under certain terms and conditions.",
    "url": "https://phila.legistar.com/LegislationDetail.aspx?ID=7992167&GUID=68E85753-3C7C-4FD8-81FB-2118A4F8FCDF"
           "&Options=Advanced&Search=",
    "year": "2026",
}


class SessionPage(unittest.TestCase):
    def test_items_once_each_with_their_links(self):
        items = hs.session_items(SESSION)
        self.assertEqual([fn for fn, _ in items], ["261090", "260908"])
        self.assertEqual(dict(items)["261090"],
                         "https://phila.legistar.com/LegislationDetail.aspx?ID=8351966"
                         "&GUID=7E04A4CA-A09D-435C-912A-F65F02AB538F&Options=&Search=")


class DetailHeader(unittest.TestCase):
    def test_matches_what_the_search_grid_showed(self):
        f = hd.grid_fields(DETAIL)
        for k in ("type", "status", "file_created", "title"):
            self.assertEqual(f[k], GRID_260380[k], k)
        self.assertEqual(f["file_number_shown"], "260380")

    def test_grid_row_from_a_detail_record(self):
        rec = hd.parse_detail(DETAIL, "260380", GRID_260380["url"])
        row = hs.grid_row(rec, GRID_260380["url"])
        for k in GRID_260380:
            self.assertEqual(row[k], GRID_260380[k], k)
        self.assertEqual(row["source"], "session")


class InTempDir(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.makedirs("grid")
        os.makedirs("meetings/2026")

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def write_grid(self, rows, name="2026_Bill.json"):
        json.dump(rows, open(os.path.join("grid", name), "w"))


class Discover(InTempDir):
    def test_adds_only_items_the_grid_lacks(self):
        self.write_grid([{**GRID_260380, "file_number": "260908", "file_created": "12/4/2026"}])
        open("meetings/2026/1457596.toml", "w").write(
            'meeting_id = "1457596"\nbody = "CITY COUNCIL"\nmeeting_date = "2026-12-10"\nstatus = "scheduled"\n'
            'detail_url = "https://phila.legistar.com/MeetingDetail.aspx?ID=1457596"\n')
        open("meetings/2026/1.toml", "w").write(
            'meeting_id = "1"\nbody = "Committee on Finance"\nmeeting_date = "2026-12-09"\nstatus = "scheduled"\n'
            'detail_url = "https://phila.legistar.com/MeetingDetail.aspx?ID=1"\n')
        # 261090's own page, with its number in the header.
        page_261090 = DETAIL.replace(">260380<", ">261090<")
        fetched = []

        def get(url, **kw):
            fetched.append(url)
            return (SESSION if "MeetingDetail" in url else page_261090).encode()

        with mock.patch.object(hs.polite, "get", side_effect=get), \
             mock.patch("sys.stdout", new_callable=lambda: open(os.devnull, "w")):
            self.assertEqual(hs.discover(None, "2026-12-16"), 0)
        # The committee meeting is not read, and the item already in the grid is not fetched.
        self.assertEqual(len(fetched), 2)
        rows = json.load(open(hs.OUT))
        self.assertEqual([r["file_number"] for r in rows], ["261090"])
        recs = [json.loads(line) for line in open("details.jsonl")]
        self.assertEqual([r["file_number"] for r in recs], ["261090"])
        self.assertIn("261090", hs.load_grid())

    def test_a_detail_page_for_another_item_is_not_added(self):
        self.write_grid([{**GRID_260380, "file_number": "260908", "file_created": "12/4/2026"}])
        open("meetings/2026/1457596.toml", "w").write(
            'meeting_id = "1457596"\nbody = "CITY COUNCIL"\nmeeting_date = "2026-12-10"\nstatus = "scheduled"\n'
            'detail_url = "https://phila.legistar.com/MeetingDetail.aspx?ID=1457596"\n')
        with mock.patch.object(hs.polite, "get", side_effect=lambda url, **kw: (SESSION if "Meeting" in url else DETAIL).encode()), \
             mock.patch("sys.stdout", new_callable=lambda: open(os.devnull, "w")):
            self.assertEqual(hs.discover(None, "2026-12-16"), 1)
        self.assertEqual(json.load(open(hs.OUT)), [])


class SyncStatus(InTempDir):
    def test_status_and_final_action_move_title_stays(self):
        self.write_grid([{**GRID_260380, "status": "IN MAYOR'S OFFICE", "final_action": ""}])
        rec = hd.parse_detail(DETAIL, "260380", GRID_260380["url"])
        with open("details.jsonl", "w") as fh:
            fh.write(json.dumps({"file_number": "260380", "parser": 2, "sponsors": []}) + "\n")  # older record
            fh.write(json.dumps(rec) + "\n")
        with mock.patch("sys.stdout", new_callable=lambda: open(os.devnull, "w")):
            hs.sync_status()
        row = hs.load_grid()["260380"]
        self.assertEqual((row["status"], row["final_action"]), ("ENACTED", "6/11/2026"))
        self.assertEqual(row["title"], GRID_260380["title"])

    def test_records_without_the_new_fields_change_nothing(self):
        self.write_grid([GRID_260380])
        with open("details.jsonl", "w") as fh:
            fh.write(json.dumps({"file_number": "260380", "parser": 2, "sponsors": [], "final_action": ""}) + "\n")
            fh.write(json.dumps({"file_number": "260380", "error": True}) + "\n")
        with mock.patch("sys.stdout", new_callable=lambda: open(os.devnull, "w")):
            hs.sync_status()
        self.assertEqual(json.load(open(hs.OUT)), [])

    def test_sessions_file_wins_over_the_search_grid(self):
        self.write_grid([GRID_260380], "2026_Resolution.json")
        json.dump([{**GRID_260380, "status": "ADOPTED"}], open(hs.OUT, "w"))
        self.assertEqual(hs.load_grid()["260380"]["status"], "ADOPTED")


if __name__ == "__main__":
    unittest.main()
