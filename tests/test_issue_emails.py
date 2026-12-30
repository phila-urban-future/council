"""scripts/issue_emails.py: only ever makes drafts for one tag, and never writes an event up twice."""
import os
import re
import sys
import unittest
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import issue_emails as M  # noqa: E402

NOW = datetime(2027, 1, 11, 18, 17, tzinfo=timezone.utc)


def ev(i, title="Bill 270001 signed by the Mayor", **k):
    return {"id": f"council/{i}", "date": "2027-01-07", "seen": "2027-01-08T10:00:00Z", "baseline": False, "kind": "signed", "title": title,
            "topics": ["transit"], "weight": 5, "summary": "Authorizing a thing.", "url": f"{M.SITE}/bills/270001/", **k}


def feed(events, stale="2027-01-15T00:00:00Z"):
    return {"format": "cpuf-alerts/1", "stale_after": stale, "events": events}


class Fake:
    """Buttondown, in memory, one result a page."""
    def __init__(self, tags=("Council issue: Transit",), spoil=None):
        self.tags = [{"id": f"tag_{i}", "name": n} for i, n in enumerate(tags)]
        self.emails, self.posts, self.spoil = [], [], spoil or {}

    def __call__(self, method, url, key, data=None):
        if method == "POST":
            self.posts.append(data)
            self.emails.append(data)
            return {**data, **self.spoil}
        rows = self.tags if "/tags?" in url else self.emails
        page = int(re.search(r"[?&]page=(\d+)", url).group(1))
        return {"results": rows[page - 1:page], "count": len(rows)}


class IssueEmails(unittest.TestCase):
    def test_draft_for_one_tag(self):
        b = Fake(("VIP", "Council issue: Transit"))
        self.assertEqual(M.run(feed([ev(1)]), NOW, "k", b), ["Transit: 1 Council bill with news"])
        p = b.posts[0]
        self.assertEqual((p["status"], p["archival_mode"]), ("draft", "disabled"))
        self.assertEqual(p["filters"]["filters"], [{"field": "subscriber.tags", "operator": "contains", "value": "tag_1"}])

    def test_second_run_adds_nothing_and_new_event_stands_alone(self):
        b = Fake()
        M.run(feed([ev(1)]), NOW, "k", b)
        M.run(feed([ev(1)]), NOW, "k", b)
        self.assertEqual(len(b.posts), 1)
        M.run(feed([ev(1), ev(2)]), NOW, "k", b)
        self.assertEqual(b.posts[1]["metadata"]["cpuf_events"], ["council/2"])

    def test_no_follower_no_draft(self):
        b = Fake(("Council site",))
        self.assertEqual(M.run(feed([ev(1)]), NOW, "k", b), [])
        self.assertEqual(b.posts, [])
        with self.assertRaises(ValueError):
            M.draft_for("transit", "Transit", [ev(1)], "")

    def test_stops_if_not_stored_as_a_draft_for_one_tag(self):
        for spoil in ({"status": "about_to_send"}, {"filters": {"filters": [], "groups": [], "predicate": "and"}}):
            with self.assertRaises(SystemExit):
                M.run(feed([ev(1)]), NOW, "k", Fake(spoil=spoil))

    def test_what_counts_as_new(self):
        agenda = "Bill 270001 on the Streets and Services agenda on Jan 6, 2027"
        old = [ev(1, baseline=True), ev(2, seen="2026-12-20T00:00:00Z"), ev(3, topics=["ai"]), ev(4, title=agenda, date="2027-01-06")]
        self.assertEqual(M.fresh(old, "transit", NOW, set()), [])
        self.assertEqual(len(M.fresh([ev(5, title=agenda, date="2027-01-13")], "transit", NOW, set())), 1)

    def test_stale_feed(self):
        self.assertEqual(M.problem(feed([]), NOW), "")
        self.assertIn("out of date", M.problem(feed([], "2027-01-10T00:00:00Z"), NOW))
        self.assertTrue(M.problem(feed([], None), NOW))

    def test_record_text_cannot_become_template_or_markup(self):
        _, body = M.compose("transit", "Transit", [ev(1, summary="Fees {{ subscriber.email }} {% x %} <b>[a](http://b)")])
        for bad in ("{{", "{%", "<b>", "[a]("):
            self.assertNotIn(bad, body)

    def test_names_match_the_site(self):
        lib = os.path.join(ROOT, "site", "src", "lib")
        with open(os.path.join(lib, "alerts.ts"), encoding="utf-8") as fh:
            block = re.search(r"CPUF_FLAGS[^{]*\{(.*?)\}", fh.read(), re.S).group(1)
        self.assertEqual(dict(re.findall(r'(\w+): "([^"]+)"', block)), M.FLAGS)
        with open(os.path.join(lib, "issues.ts"), encoding="utf-8") as fh:
            self.assertIn("`" + M.tag_name("${name}") + "`", fh.read())


if __name__ == "__main__":
    unittest.main()
