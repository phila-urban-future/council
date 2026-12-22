import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import reconcile  # noqa: E402


def action(fn, tally, url):
    return {"file_number": fn, "action_date": "2026-01-22", "tally": tally, "history_url": url}


def votes(fn, url, **counts):
    return [{"file_number": fn, "history_url": url, "vote": k} for k, n in counts.items() for _ in range(n)]


class Tally(unittest.TestCase):
    def test_match_mismatch_and_missing(self):
        actions = [action("260001", "16:1", "a"), action("260002", "17:0", "b"), action("260003", "17:0", "c"),
                   action("260004", "", "d")]
        cast = votes("260001", "a", Ayes=16, Nays=1) + votes("260002", "b", Ayes=16, Absent=1)
        rows, found = reconcile.check_tally(actions, cast)
        self.assertEqual(rows, 3)
        self.assertEqual([(k.split("|")[0], d) for k, d in found],
                         [("260002", "member votes: Absent 1, Ayes 16"), ("260003", "no member votes")])


class Sequence(unittest.TestCase):
    def test_gaps_start_at_one_and_amended_numbers_count(self):
        held = [{"file_number": n} for n in ("250002", "250003-A", "250005", "260001")]
        rows, found = reconcile.check_sequence(held)
        self.assertEqual(rows, 4)
        self.assertEqual([k for k, _ in found], ["250001", "250004"])


class Compare(unittest.TestCase):
    def test_new_and_gone_against_the_baseline(self):
        results = {"tally": (5, [("k1", "no member votes"), ("k2", "no member votes")])}
        baseline = {("tally", "k1", "no member votes"), ("tally", "k3", "no member votes")}
        (v,) = reconcile.compare(results, baseline)
        self.assertEqual([x["key"] for x in v["new"]], ["k2"])
        self.assertEqual([x["key"] for x in v["gone"]], ["k3"])

    def test_a_check_that_cannot_run_is_not_clean(self):
        with tempfile.TemporaryDirectory() as empty:
            p = subprocess.run([sys.executable, reconcile.__file__, "--data", empty], capture_output=True)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
