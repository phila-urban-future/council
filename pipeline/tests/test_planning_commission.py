"""Tests for planning_commission.py: letters, and how they join to testimony. The sentences are from the record."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import planning_commission as P  # noqa: E402

OPEN = ("TO THE PRESIDENT AND MEMBERS OF THE COUNCIL OF THE CITY OF PHILADELPHIA: Pursuant to Sections 4-604 and 2-307 of "
        "the Home Rule Charter, I am today transmitting to the Council the recommendation of the City Planning Commission")
SIGN = " Respectfully, Cherelle L. Parker Mayor"


def read(text):
    items, unknown = P.letter_items(text)
    return {b: d for b, d, _ in items}, unknown


def letter(file_number, date, decision, note=""):
    return {"file_number": "250001", "decision": decision, "letter_file": file_number, "letter_date": date,
            "letter_date_kind": "letter", "letter_note": note, "letter_url": "u"}


def said(decision, met, heard="2025-06-01"):
    return {"file_number": "250001", "decision": decision, "commission_date": met, "transcript_key": "1-30",
            "hearing_date": heard, "quote": "q", "url": "u"}


class Letters(unittest.TestCase):
    def test_notes(self):
        got, unknown = read(OPEN + " on the following bills: Bill Number 250606 - 45 days Bill Number 250608 "
                            "Bill No. 250648 - Not for approval Bill Number 250652 - Approval with amendments" + SIGN)
        self.assertEqual(got, {"250606": "extended", "250608": "approved", "250648": "not_approved",
                               "250652": "approved_with_conditions"})
        self.assertEqual(unknown, [])

    def test_bullets(self):
        got, _ = read("Transmitting to the Council the recommendation of the City Planning Commission on the following "
                      "bills: \u00b7 240012 \u00b7 240020 - 45 Days \u00b7 240063 - 45 Days \u00b7 240064")
        self.assertEqual(got, {"240012": "approved", "240020": "extended", "240063": "extended", "240064": "approved"})

    def test_extension_list(self):
        got, _ = read(OPEN + " on the following bill: Bill Number 260242 The Commission voted to extend its review 45 "
                      "additional days on the following bills: Bill Number 260238 Bill Number 260239" + SIGN)
        self.assertEqual(got, {"260242": "approved", "260238": "extended", "260239": "extended"})

    def test_letter_with_only_extensions(self):
        got, _ = read(OPEN + ". The Commission voted to extend its review 45 additional days on the following bill: "
                      "Bill Number 260381" + SIGN)
        self.assertEqual(got, {"260381": "extended"})

    def test_extension_in_a_sentence(self):
        got, _ = read(OPEN + " on the following bills: Bill Number 260711 Bill Number 260695 While the Commission voted "
                      "to extend its review 45 additional days on Bill 260689, we recognize we are transmitting this "
                      "action letter more than 30 days past introduction." + SIGN)
        self.assertEqual(got, {"260711": "approved", "260695": "approved", "260689": "extended"})

    def test_cut_letter_drops_the_bill_it_breaks_off_at(self):
        many = " ".join(f"Bill Number 2508{i:02d}" for i in range(20))
        whole = OPEN + " on the following bills: " + many
        self.assertGreater(len(whole), P.CUT)
        self.assertNotIn("250819", read(whole)[0])       # "- Not for approval" may be what is missing
        self.assertIn("250818", read(whole)[0])
        self.assertEqual(read(whole + " - Not for approval")[0]["250819"], "not_approved")
        self.assertIn("250819", read(whole + SIGN)[0])   # signed, so not cut

    def test_a_vote_to_reconsider_is_not_an_approval(self):
        got, _ = read(OPEN + " on the following bills: Bill Number 250952 The Commission voted to reconsider the following "
                      "bill: Bill Number 250848" + SIGN)
        self.assertEqual(got, {"250952": "approved", "250848": "held"})

    def test_unknown_wording_is_reported_not_guessed(self):
        got, unknown = read(OPEN + " on the following bills: Bill Number 250606 - Tabled Bill Number 250608" + SIGN)
        self.assertEqual(got, {"250608": "approved"})
        self.assertEqual(unknown, ["250606: Tabled"])

    def test_dates(self):
        self.assertEqual(P.letter_date("October 20, 2026 TO THE PRESIDENT", "2026-10-22"), ("2026-10-20", "letter"))
        self.assertEqual(P.letter_date("Transmitting a message", "2024-04-04"), ("2024-04-04", "filed"))

    def test_other_communications_are_ignored(self):
        self.assertEqual(P.letter_items("I am hereby returning unsigned Bill Number 240058. The Philadelphia City Planning "
                                        "Commission considered Bill Number 240058")[0], [])


def met(date, decision, bill="250001", basis="vote", **more):
    return {"meeting_date": date, "minutes_url": "m",
            "items": [{"seq": 1, "basis": basis, "decision": decision, "file_numbers": [bill], **more}]}


def rows_of(*records):
    return P.minutes_rows(list(records))["250001"]


class Minutes(unittest.TestCase):
    def test_the_letter_and_testimony_join_the_minutes(self):
        m = met("2025-02-20", "approved", tally={"yes": 6, "absent": 2}, moved_by="A")
        [r] = P.join([letter("250173", "2025-02-27", "approved")], [said("approved", "2025-02-20")], rows_of(m))
        self.assertEqual((r["commission_date"], r["tally"], r["letter_file"], r["testimony_key"]),
                         ("2025-02-20", "6 yes, 2 absent", "250173", "1-30"))
        self.assertNotIn("disagreement", r)

    def test_a_letter_goes_with_the_latest_meeting_before_it(self):
        m = rows_of(met("2025-03-20", "approved"), met("2025-05-15", "approved"))
        rows = P.join([letter("250593", "2025-05-29", "approved")], [], m)
        self.assertEqual([r.get("letter_file") for r in rows], [None, "250593"])

    def test_conditions_only_one_source_gives_are_kept_and_reported(self):
        [r] = P.join([letter("250911", "2025-10-20", "approved_with_conditions", "Approval with amendments")], [],
                     rows_of(met("2025-10-16", "approved")))
        self.assertEqual(r["decision"], "approved_with_conditions")
        self.assertIn("The minutes say approved; the letter says approved with conditions", r["disagreement"])

    def test_opposite_decisions_stay_apart_and_say_so(self):
        rows = P.join([letter("250911", "2025-10-20", "not_approved")], [], rows_of(met("2025-10-16", "approved")))
        self.assertEqual(len(rows), 2)
        self.assertTrue(all("the letter says not for approval" in r["disagreement"] for r in rows))

    def test_an_extension_then_a_decision_do_not_contradict(self):
        rows = P.join([letter("250173", "2025-02-27", "extended"), letter("250290", "2025-03-27", "approved")], [],
                      rows_of(met("2025-02-20", "extended"), met("2025-03-20", "approved")))
        self.assertEqual([r["letter_file"] for r in rows], ["250173", "250290"])
        self.assertFalse(any(r.get("disagreement") for r in rows))

    def test_the_minutes_date_wins_over_staffs(self):
        [r] = P.join([], [said("held", "2025-02-21")], rows_of(met("2025-02-20", "extended")))
        self.assertEqual((r["commission_date"], r["decision"]), ("2025-02-20", "extended"))
        self.assertIn("2025-02-21", r["disagreement"])

    def test_a_meeting_whose_minutes_leave_the_bill_out(self):
        rows, _ = P.build([], [], [said("scheduled", "2025-06-05")], [met("2025-06-05", "approved", "250002")])
        [r] = [r for r in rows if r["file_number"] == "250001"]
        self.assertIn("don't list this bill", r["disagreement"])

    def test_the_full_text_replaces_a_cut_title(self):
        cut = OPEN + " on the following bills: " + " ".join(f"Bill Number 2508{i:02d}" for i in range(20))
        row = {"file_number": "250911", "type": "COMMUNICATION", "year": "2025", "title": cut, "file_created": "10/20/2025", "url": "u"}
        whole = {"file_number": "250911", "text": cut + " Bill Number 250820", "url": "u"}
        self.assertNotIn("250820", {r["file_number"] for r in P.build([row], [], [])[0]})
        self.assertIn("250820", {r["file_number"] for r in P.build([row], [], [], [], [whole])[0]})


class Join(unittest.TestCase):
    def test_testimony_gives_the_letter_its_meeting_date(self):
        [r] = P.join([letter("250173", "2025-02-27", "approved")], [said("approved", "2025-02-21")])
        self.assertEqual((r["letter_file"], r["commission_date"]), ("250173", "2025-02-21"))

    def test_staff_can_spell_out_conditions_a_bare_listing_leaves_out(self):
        [r] = P.join([letter("250173", "2025-02-27", "approved")], [said("approved_with_conditions", "2025-02-21")])
        self.assertEqual(r["decision"], "approved_with_conditions")

    def test_extension_and_later_decision_stay_apart(self):
        rows = P.join([letter("260608", "2026-06-01", "approved")], [said("extended", "2026-04-16")])
        self.assertEqual([r["decision"] for r in rows], ["extended", "approved"])
        self.assertNotIn("commission_date", rows[1])

    def test_a_letter_long_after_is_not_joined(self):
        self.assertEqual(len(P.join([letter("250798", "2025-09-23", "approved")], [said("approved", "2025-02-21")])), 2)

    def test_repeated_testimony_counts_once(self):
        self.assertEqual(len(P.join([], [said("approved", "2026-05-21", "2026-06-03"), said("approved", "2026-05-21", "2026-10-27")])), 1)

    def test_expected_meeting_goes_with_the_first_letter_after_it(self):
        rows = P.join([letter("241129", "2024-12-05", "extended", "45 days"), letter("241143", "2024-12-12", "approved")],
                      [said("scheduled", "2024-12-05")])
        self.assertNotIn("expected_date", rows[0])
        self.assertEqual(rows[1]["expected_date"], "2024-12-05")
        self.assertNotIn("commission_date", rows[1])     # expected, not confirmed

    def test_expected_meeting_with_no_decision_stands_alone(self):
        [r] = P.join([], [said("scheduled", "2025-11-20")])
        self.assertEqual(r["decision"], "scheduled")


if __name__ == "__main__":
    unittest.main()
