"""Tests for durations.py (how long each bill took)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import durations as Q  # noqa: E402


def step(stage, date, source="action"):
    return {"stage": stage, "date": date, "source": source}


def ms(steps, filed="2024-01-25", final="", stage="enacted", votes=(), heard=(), reports=()):
    return Q.milestones(filed, final, stage, steps, set(votes), set(heard), set(reports))


class Milestones(unittest.TestCase):
    FULL = [step("introduced", "2024-01-25"), step("hearing_held", "2024-02-20"), step("reported", "2024-02-20"),
            step("passed", "2024-03-07"), step("signed", "2024-03-20")]

    def test_named_steps(self):
        m, n = ms(self.FULL, final="2024-03-08", votes=["2024-03-06"], heard=["2024-02-20"])
        self.assertEqual([m[k][0] for k in Q.MILESTONES],
                         ["2024-01-25", "2024-02-20", "2024-02-20", "2024-03-07", "2024-03-20"])
        self.assertEqual({b for _, b in m.values()}, {"action"})
        self.assertEqual(n, 1)

    def test_fallbacks_say_so(self):
        m, _ = ms([step("council_activity", "2024-01-25"), step("signed", "2024-03-20")], final="2024-03-07",
                  heard=["2024-02-20"], reports=["2024-02-20"])
        self.assertEqual(m["introduced"], ("2024-01-25", "filed"))
        self.assertEqual(m["first_hearing"], ("2024-02-20", "transcript"))
        self.assertEqual(m["reported"], ("2024-02-20", "transcript"))
        self.assertEqual(m["passed"], ("2024-03-07", "final_action"))

    def test_vetoed_bill_does_not_use_the_override_date(self):
        m, _ = ms([step("vetoed", "2023-09-14")], final="2023-09-14")
        self.assertEqual(m["passed"], ("", ""))

    def test_lapsed_bill_has_no_passage(self):
        m, _ = ms(self.FULL[:2], final="2027-12-31", stage="lapsed", votes=["2024-03-07"])
        self.assertEqual(m["passed"], ("", ""))

    def test_introduction_misdated_after_other_steps(self):
        m, _ = ms([step("introduced", "2018-12-13"), step("referred", "2000-02-03")], filed="2000-02-03")
        self.assertEqual(m["introduced"], ("2000-02-03", "filed"))

    def test_transcript_before_introduction_is_ignored(self):
        m, n = ms(self.FULL, heard=["2023-02-20"])
        self.assertEqual((m["first_hearing"][0], n), ("2024-02-20", 1))


class Durations(unittest.TestCase):
    def test_days_and_sessions(self):
        m, _ = ms(Milestones.FULL)
        d = Q.durations(m, ["2024-01-25", "2024-02-01", "2024-02-22", "2024-03-07", "2024-03-14"])
        self.assertEqual([d[c] for c in Q.DAY_COLS], [26, 0, 16, 42, 13])
        self.assertEqual(d["sessions_to_pass"], 3)

    def test_backwards_dates_are_blank_and_named(self):
        m, _ = ms([step("introduced", "2024-01-25"), step("reported", "2024-02-20"), step("hearing_held", "2024-02-21")])
        d = Q.durations(m, [])
        self.assertEqual((d["days_hearing_to_report"], d["out_of_order"]), ("", "first_hearing>reported"))

    def test_peers_leave_the_bill_itself_out(self):
        rows = [{"act_type": "fiscal", "term": "2024-2027", "days_to_pass": n} for n in [100, *range(1, 11)]]
        Q.add_peers(rows)
        self.assertEqual((rows[0]["n_peers"], rows[0]["peer_median_days"], rows[0]["days_vs_peers"]), (10, "5.5", "94.5"))
        few = rows[:5]
        Q.add_peers(few)
        self.assertEqual((few[0]["n_peers"], few[0]["days_vs_peers"]), (4, ""))


if __name__ == "__main__":
    unittest.main()
