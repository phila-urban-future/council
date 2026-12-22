import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import reconcile_report as R  # noqa: E402


def verdicts(*keys):
    return [{"check": "tally", "rows": 10, "exceptions": len(keys), "gone": [],
             "new": [{"check": "tally", "key": k, "detail": "no member votes"} for k in keys]}]


class Issue(unittest.TestCase):
    def test_opens_only_when_something_is_new(self):
        self.assertIsNone(R.decide(verdicts(), None))
        self.assertEqual(R.decide(verdicts("a"), None), "open")

    def test_comments_only_for_a_row_not_already_listed(self):
        body = R.issue_body(verdicts("a", "b"), "")
        self.assertIsNone(R.decide(verdicts("b", "a"), body))
        self.assertEqual(R.decide(verdicts("a"), body), "edit")
        self.assertEqual(R.decide(verdicts("a", "c"), body), "comment")

    def test_closes_when_nothing_is_new(self):
        self.assertEqual(R.decide(verdicts(), R.issue_body(verdicts("a"), "")), "close")

    def test_the_body_stays_within_githubs_limit(self):
        body = R.issue_body(verdicts(*(f"2027/hb{n}|house|2027-02-03|203-0|1" for n in range(9000))), "")
        self.assertLess(len(body), 65536)


if __name__ == "__main__":
    unittest.main()
