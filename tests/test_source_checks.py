"""scripts/source_checks.py: the last good check of each source, from GitHub's run history."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import source_checks as S  # noqa: E402


class SourceChecks(unittest.TestCase):
    def test_newest_success_over_the_workflows(self):
        runs = {"a.yml": [{"run_started_at": "2026-12-24T17:22:52Z"}], "b.yml": [{"run_started_at": "2026-12-25T07:56:22Z"}]}
        self.assertEqual(S.last_check(["a.yml", "b.yml"], runs.get), "2026-12-25T07:56:22Z")

    def test_no_success_is_unknown(self):
        self.assertIsNone(S.last_check(["a.yml"], lambda w: []))

    def test_an_unreadable_history_does_not_stop_the_build(self):
        def runs(w):
            if w == "a.yml":
                raise RuntimeError("HTTP 403")
            return [{"run_started_at": "2026-12-25T07:56:22Z"}]
        self.assertIsNone(S.last_check(["a.yml"], runs))
        self.assertEqual(S.last_check(["a.yml", "b.yml"], runs), "2026-12-25T07:56:22Z")

    def test_every_workflow_exists_and_is_scheduled(self):
        for workflows in S.SOURCES.values():
            for w in workflows:
                with open(os.path.join(ROOT, ".github", "workflows", w), encoding="utf-8") as fh:
                    self.assertIn("schedule:", fh.read(), w)


if __name__ == "__main__":
    unittest.main()
