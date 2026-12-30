"""scripts/issue_emails.py: one weekly draft, only for people who follow an issue with news, never a send."""
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone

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


TRANSIT, SAFETY = "Council issue: Transit", "Council issue: Street safety, walking and biking"
MAPS = "To amend the Philadelphia Zoning Maps by changing the zoning designations of certain areas"


def bill(n, **k):
    return ev(k.pop("i", n), title=f"Bill {n} signed by the Mayor", url=f"https://old.example/council/bills/{n}/", **k)


class IssueEmails(unittest.TestCase):
    def test_one_draft_for_followers_of_issues_with_news(self):
        b = Fake(("VIP", TRANSIT, SAFETY, "Council issue: Homelessness"))
        M.run(feed([bill(270001), bill(270002, topics=["street_safety"])]), NOW, "k", b)
        self.assertEqual(len(b.posts), 1)
        p = b.posts[0]
        self.assertEqual((p["status"], p["archival_mode"], p["filters"]["predicate"]), ("draft", "disabled", "or"))
        self.assertEqual([(f["field"], f["operator"], f["value"]) for f in p["filters"]["filters"]],
                         [("subscriber.tags", "contains", "tag_1"), ("subscriber.tags", "contains", "tag_2")])

    def test_each_reader_sees_only_their_issues(self):
        _, body, _ = M.compose([bill(270001), bill(270002, topics=["street_safety"]), bill(270003, topics=["transit", "street_safety"])], NOW)
        one = M.reader_view(body, {TRANSIT})
        self.assertIn("270001", one)
        self.assertIn("270003", one)
        self.assertNotIn("270002", one)
        self.assertNotIn("Street safety", one)
        # On two issues: written out for a follower of either, once for a follower of both.
        for who, times in (({SAFETY}, 1), ({TRANSIT}, 1), ({TRANSIT, SAFETY}, 1)):
            self.assertEqual(M.reader_view(body, who).count("**[Bill 270003]"), times)
        self.assertIn("is also on this issue", M.reader_view(body, {TRANSIT, SAFETY}))
        self.assertNotIn("{", M.reader_view(body, {TRANSIT, SAFETY}))

    def test_map_changes_share_a_line(self):
        evs = [bill(n, topics=["zoning_supply"], summary=MAPS) for n in (270001, 270002)] + [bill(270003, topics=["zoning_supply"])]
        _, body, _ = M.compose(evs, NOW)
        self.assertIn(f"- 2 zoning map changes became law: [270001]({M.SITE}/bills/270001/), [270002]", body)
        self.assertEqual(body.count("**[Bill"), 1)

    def test_title_without_the_legal_wrapping(self):
        self.assertEqual(M.about("Amending Section 14-530 of The Philadelphia Code, entitled “/EDO, Eighth District Overlay District” by restricting "
                                 "additional uses, all under certain terms and conditions."), "“/EDO, Eighth District Overlay District”: restricting additional uses.")
        self.assertEqual(M.about("Authorizing a lease."), "Authorizing a lease.")

    def test_once_a_week_and_never_twice(self):
        b = Fake((TRANSIT,))
        M.run(feed([bill(1)]), NOW, "k", b)
        self.assertIn("already", M.run(feed([bill(1), bill(2)]), NOW, "k", b))
        self.assertEqual(len(b.posts), 1)
        later = NOW + timedelta(days=7)
        f = feed([bill(1), bill(2)], "2027-02-01T00:00:00Z")
        b.emails[0] = {**b.emails[0], "status": "sent"}
        M.run(f, later, "k", b)
        self.assertEqual(b.posts[1]["metadata"]["cpuf_events"], ["council/2"])

    def test_unsent_draft_rolls_into_the_next(self):
        b = Fake((TRANSIT,))
        M.run(feed([bill(1)]), NOW, "k", b)
        said = M.run(feed([bill(1), bill(2)]), NOW + timedelta(days=7), "k", b)
        self.assertEqual(b.posts[1]["metadata"]["cpuf_events"], ["council/1", "council/2"])
        self.assertIn("Delete these older drafts", said)

    def test_no_follower_no_draft(self):
        b = Fake(("Council site", "Council issue: Homelessness"))
        self.assertIn("Nobody", M.run(feed([bill(1)]), NOW, "k", b))
        self.assertEqual(b.posts, [])

    def test_stops_if_not_stored_as_that_draft(self):
        none = {"filters": [], "groups": [], "predicate": "and"}
        for spoil in ({"status": "about_to_send"}, {"filters": none}, {"filters": None}):
            with self.assertRaises(SystemExit):
                M.run(feed([bill(1)]), NOW, "k", Fake((TRANSIT,), spoil))

    def test_what_counts_as_new(self):
        agenda = "Bill 270001 on the Streets and Services agenda on Jan 6, 2027"
        old = [ev(1, baseline=True), ev(2, seen="2026-12-20T00:00:00Z"), ev(4, title=agenda, date="2027-01-06")]
        self.assertEqual(M.fresh(old, NOW, set()), [])
        self.assertEqual(len(M.fresh([ev(5, title=agenda, date="2027-01-13")], NOW, set())), 1)

    def test_stale_feed(self):
        self.assertEqual(M.problem(feed([]), NOW), "")
        self.assertIn("out of date", M.problem(feed([], "2027-01-10T00:00:00Z"), NOW))
        self.assertTrue(M.problem(feed([], None), NOW))

    def test_record_text_cannot_become_template_or_markup(self):
        text = M.bill_text([bill(1, summary="Fees {{ subscriber.email }} {% x %} {# y #} <b>[a](http://b)")])
        for bad in ("{", "}", "<b>", "[a]("):
            self.assertNotIn(bad, text)

    def test_names_match_the_site(self):
        lib = os.path.join(ROOT, "site", "src", "lib")
        with open(os.path.join(lib, "alerts.ts"), encoding="utf-8") as fh:
            block = re.search(r"CPUF_FLAGS[^{]*\{(.*?)\}", fh.read(), re.S).group(1)
        self.assertEqual(dict(re.findall(r'(\w+): "([^"]+)"', block)), M.FLAGS)
        with open(os.path.join(lib, "issues.ts"), encoding="utf-8") as fh:
            self.assertIn('`Council issue: ${name.replaceAll("&", "and")}`', fh.read())
        for n in M.issues().values():
            self.assertNotRegex(M.tag_name(n), "['\"&<>]")


if __name__ == "__main__":
    unittest.main()
