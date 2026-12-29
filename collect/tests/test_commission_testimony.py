"""Tests for commission_testimony.py. The sentences are from Rules Committee transcripts, with their page furniture."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import commission_testimony as T  # noqa: E402

RULES = "Committee on Rules"


def got(text, heard="2025-10-21"):
    return [(r["file_number"], r["decision"], r["commission_date"]) for r in T.read(text, heard, RULES)]


class Testimony(unittest.TestCase):
    def test_line_numbers_and_page_breaks(self):
        text = ("12\u00b7 \u00b7The Philadelphia City Planning\n\n13\u00b7 \u00b7Commission considered Bill\n\n"
                "215-504-4622\nYVer1f\n\x0c   Committee on Rules\n  38\n\n"
                " 1\u00b7 \u00b7No. 250648 at its public meeting on\n 2\u00b7 \u00b7July 17, 2025, and recommended the bill\n"
                " 3\u00b7 \u00b7for approval.\u00b7 I'll be happy to\n")
        self.assertEqual(got(text), [("250648", "approved", "2025-07-17")])

    def test_court_reporter_footer_inside_a_sentence(self):
        rows = T.read("The Planning Commission considered Bill No. 260796 at its meeting of October 15, 2026 and recommended\n"
                       "888-893-3767   Lexitas operates in all 50 states and is licensed where required.\n"
                       "   Lexitas Legal Philadelphia\n 10/27/2026\n"
                       "1  that the bill not be approved.", "2026-10-27")
        self.assertEqual([(r["decision"], r["commission_date"]) for r in rows], [("not_approved", "2026-10-15")])
        self.assertNotRegex(rows[0]["quote"], "Lexitas|888|10/27")

    def test_decisions(self):
        say = "The Planning Commission considered Bill No. 250804 at its public meeting on October 16, 2025 and {}."
        for words, decision in [
            ("recommended the bill for approval", "approved"),
            ("recommended the bill for approval with a proviso", "approved_with_conditions"),
            ("recommended that the bill be approved with amendments that were made by the Law Department", "approved_with_conditions"),
            ("recommended the bill not for approval", "not_approved"),
            ("recommended that the bill not be approved, noting concern that the change could prolong vacancy", "not_approved"),
            ("recommended that the bill be held for an additional 45 days for further review and potential amendments", "extended"),
            ("held the case in order to continue working with the Council office", "held"),
        ]:
            self.assertEqual(got(say.format(words)), [("250804", decision, "2025-10-16")], words)

    def test_extension_of_this_bill_takes_the_bill_being_testified_on(self):
        text = ("I'm here to testify on Bill No. 260238, introduced into City Council. The Philadelphia City Planning Commission, "
                "at its meeting of April 16, voted to extend its review period for this bill for an additional 45 days.")
        self.assertEqual(got(text, "2026-05-13"), [("260238", "extended", "2026-04-16")])
        self.assertEqual(got(text.split(". ", 2)[2], "2026-05-13"), [])   # no bill named: dropped

    def test_a_misread_bill_number_is_dropped(self):
        text = ("I am here to testify on Bill No. 240421. The Planning Commission considered Bill Number 240241 at its public "
                "meeting on April 18, 2024 and recommended the bill for approval.")
        self.assertEqual(got(text, "2024-06-04"), [])

    def test_an_unfilled_form_is_dropped(self):
        text = ("The Philadelphia City Planning Commission considered Bill No. 251011 at its public meeting on January 15, 2026, "
                "and recommended the Bill for approval, not for approval, or for approval with proviso.")
        self.assertEqual(got(text, "2026-02-03"), [])

    def test_will_consider_is_only_expected(self):
        text = "The Planning Commission will consider Bill No. 250207 at its public meeting on April 17th and recommend the bill for approval."
        self.assertEqual(got(text, "2025-04-14"), [("250207", "scheduled", "2025-04-17")])

    def test_a_date_that_cannot_be_right_is_dropped(self):
        text = "The Planning Commission considered Bill No. 250648 at its public meeting on December 4, 2025 and recommended the bill for approval."
        self.assertEqual(got(text), [])


if __name__ == "__main__":
    unittest.main()
