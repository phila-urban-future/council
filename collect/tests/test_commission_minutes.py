"""Tests for commission_minutes.py. The layouts are the City's; the bills and counts are made up."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import commission_minutes as C  # noqa: E402

URL = "https://www.phila.gov/media/x/PCPC-Minutes-June-5-2025.pdf"
HEAD = "City Planning Commission\nJune 5, 2025\n"


def boxes(rows):
    """`pdftotext -bbox` output for [(x, y, word)]."""
    return "<page width='612'>\n" + "\n".join(
        f'<word xMin="{x - 2}" yMin="{y - 2}" xMax="{x + 2}" yMax="{y + 2}">{w}</word>' for x, y, w in rows)


def table(bill, marks, totals):
    """One item's text and its word boxes. marks: [(last name, column x)]."""
    text = f" ITEM: Zoning Bill #{bill}\n MOTION: Approval\n MOVED BY: Eiding\n SECONDED BY: Valle\n   VOTE\n"
    rows = [(80, 10, "ITEM:"), (300, 20, "VOTE")]
    rows += [(x, 30, w) for x, w in zip((317, 355, 398, 448, 506), ("Yes", "No", "Abstain", "Recuse", "Absent"))]
    for i, (name, x) in enumerate(marks):
        rows += [(100, 50 + 15 * i, name), (x, 50 + 15 * i, "x")]
    y = 50 + 15 * len(marks)
    return text, boxes(rows + [(270, y, "Total")] + [(x, y, str(n)) for x, n in totals])


class Tables(unittest.TestCase):
    def test_votes_by_position(self):
        text, b = table("250100", [("Eiding", 317), ("Valle", 317), ("Brown", 355), ("Lee", 506)], [(317, 2), (355, 1), (506, 1)])
        rec, warn = C.record(HEAD + text, b, URL)
        [item] = rec["items"]
        self.assertEqual((rec["meeting_date"], item["file_numbers"], item["decision"]), ("2025-06-05", ["250100"], "approved"))
        self.assertEqual(item["tally"], {"yes": 2, "no": 1, "absent": 1})
        self.assertEqual({v["name"]: v["vote"] for v in item["votes"]}["Tavare Brown"], "no")
        self.assertEqual((item["moved_by"], warn), ("Patrick Eiding", []))

    def test_a_total_that_does_not_add_up_is_kept_and_noted(self):
        text, b = table("250100", [("Eiding", 317), ("Valle", 317)], [(317, 6)])
        rec, warn = C.record(HEAD + text, b, URL)
        self.assertEqual(rec["items"][0]["tally"], {"yes": 6})
        self.assertIn("don't add up", rec["items"][0]["note"])
        self.assertEqual(len(warn), 1)


class Prose(unittest.TestCase):
    def read(self, body):
        return C.record("City Planning Commission\nJune 6, 2024\n" + body, boxes([]), URL.replace("2025", "2024"))[0]["items"]

    def test_motion_names_and_count(self):
        [i] = self.read("3. Action Item: Zoning Bill No. 240900: To amend the maps. Motion duly made by Commissioner Eding and seconded by "
                        "Commissioner Valle to accept staff recommendation request for 45-days. Chair Syrnick polled the Commission for the "
                        "vote: Commissioner Eding, and Commissioner Valle. Motion carried to accept staff recommendation request for 45-days (2-0).")
        self.assertEqual((i["file_numbers"], i["decision"], i["tally"]), (["240900"], "extended", {"yes": 2}))
        self.assertEqual((i["moved_by"], i["seconded_by"]), ("Patrick Eiding", "Ximena Valle"))

    def test_abstentions_printed_as_noes(self):
        [i] = self.read("3. Action Item: Zoning Bill No. 240900: To amend the maps. Motion duly made by Commissioner Eding and seconded by "
                        "Commissioner Valle to accept staff recommendation of not for approval. Chair Syrnick polled the Commission for the "
                        "vote: Commissioner Eding, and Commissioner Valle. Commissioner Thiel abstained from this item. Motion carried to "
                        "accept staff recommendation of not for approval (2-1).")
        self.assertEqual((i["decision"], i["tally"]), ("not_approved", {"yes": 2, "abstain": 1}))
        self.assertIn("2-1", i["note"])

    def test_a_motion_carried_by_consensus_does_not_hide_the_next(self):
        [i] = self.read("Motion duly made by Commissioner Johns and seconded by Commissioner Valle. The vote was taken by consensus. Motion "
                        "carried unanimously to approve the Meeting Minutes. 3. Action Item: Zoning Bill No. 240900: To amend the maps. Motion "
                        "duly made by Commissioner Valle and seconded by Commissioner Johns to accept staff recommendation for approval. Chair "
                        "Syrnick polled the Commission for the vote: Commissioner Johns. Motion carried to accept staff recommendation (1-0).")
        self.assertEqual((i["file_numbers"], i["moved_by"]), (["240900"], "Ximena Valle"))
        self.assertNotIn("note", i)


class Lists(unittest.TestCase):
    def test_lists_without_a_vote(self):
        rec, _ = C.record(HEAD + """ ITEMS FOR 45 DAY REVIEW
   i. Zoning Bill 250334: Amending section 14-1000.
 ITEMS IN ACCORD WITH PREVIOUS POLICY
   i. Streets Bill 250241: Amending Section 2 of an Ordinance (Bill No. 220454), approved in 2022.
 ITEMS FOR ADMINISTRATIVE APPROVAL
   i. Streets Bill 250327: Authorizing encroachments.
AGENDA
   Zoning Bill 250999: Not on a list.
""", boxes([]), URL)
        self.assertEqual([(i["file_numbers"], i["basis"], i["decision"]) for i in rec["items"]],
                         [(["250334"], "listed_45_day", "extended"), (["250241"], "in_accord", "approved"),
                          (["250327"], "administrative", "approved")])

    def test_sign_in_sheets_are_never_read(self):
        rec, _ = C.record(HEAD + "User Name (Original Name)\n ITEMS FOR ADMINISTRATIVE APPROVAL\n Streets Bill 250327: x\n", boxes([]), URL)
        self.assertEqual(rec["items"], [])


if __name__ == "__main__":
    unittest.main()
