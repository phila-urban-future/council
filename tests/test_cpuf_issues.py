"""taxonomy/bill_cpuf_issues.csv: the CPUF issues on Council bills, which feed the alert feeds.

Checks that the map names only topics rules.py has and issues the list has, that every committed row is what the
build gives that bill now (bills the weekly harvest added since are counted, not failed), and that bills that only
communicate, honor, set procedure or appoint carry no issue.
"""
import csv
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAX = os.path.join(ROOT, "taxonomy")
sys.path.insert(0, TAX)
import build_cpuf_issues as B  # noqa: E402

for _m in ("build_cpuf_issues", "rules"):
    sys.modules.pop(_m, None)


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class CpufIssues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leg = read(os.environ.get("LEGISLATION", B.LEGISLATION))
        cls.stored = {r["file_number"]: [t for t in r["topics"].split("; ") if t] for r in read(os.path.join(TAX, "bill_topics.csv"))}
        cls.built = {r["file_number"]: r for r in B.build(cls.leg, cls.stored)}
        cls.committed = read(os.path.join(TAX, "bill_cpuf_issues.csv"))

    def test_map_names_known_topics_and_issues(self):
        topics = {t for _, t, _, _ in B.rules.R}
        issues = {r["issue_id"] for r in read(os.path.join(TAX, "cpuf_issues.csv"))} | set(B.TITLE_FLAGS) | {"broadband"}
        for r in read(os.path.join(TAX, "cpuf_issue_map.csv")):
            self.assertIn(r["topic"], topics)
            for i in r["issue"].split(";"):
                self.assertIn(i, issues)

    def test_committed_rows_match_the_build(self):
        stale = [r["file_number"] for r in self.committed
                 if r["file_number"] in self.built and r != self.built[r["file_number"]]]
        self.assertEqual(stale, [], "rerun python taxonomy/build_cpuf_issues.py")
        new = len(set(self.built) - {r["file_number"] for r in self.committed})
        print(f"\n{new} bills added since bill_cpuf_issues.csv was built (the site build tags them)")

    def test_hearing_resolutions_and_permit_parking(self):
        def issues(kind, topic, title):
            rows = B.build([{"file_number": "x", "work_kind": kind, "title": title, "index_terms": ""}], {"x": [topic]})
            return rows[0]["issues"] if rows else ""
        land, parking = "Land Bank & vacant property", B.PARKING_TOPIC
        self.assertEqual(issues("other_resolution", land, "Authorizing the Committee on Housing to hold hearings on the Philadelphia Land Bank"), "vacant_blight")
        self.assertEqual(issues("other_resolution", land, "Authorizing the Philadelphia Land Bank to dispose of 2200 N. Cleveland Street"), "")
        for title in ("Permit Parking Districts, by extending temporary parking permits and setting new permit application fees",
                      "Issuance of Resident Parking Permits", "Permit Parking Districts, by changing district boundaries and adjusting the fee"):
            self.assertEqual(issues("code_amendment", parking, title), "roads_highways", title)
        for title in ("Permit Parking Districts, by amending the boundaries of District 16", "Permit Parking Districts, by establishing new permit parking districts",
                      "Parking Regulations, by prohibiting parking on one block of Pine Street"):
            self.assertEqual(issues("code_amendment", parking, title), "", title)

    def test_only_tax_abatements_are_property_tax(self):
        def topics(title, terms=""):
            return B.topics_from_rules({"title": title, "index_terms": terms})
        tax = "Real estate tax, assessment & abatement"
        for title in ("hearings on city sponsored property tax abatements", "a ten-year abatement of real property taxes",
                      "exemptions, abatements or credits in the Keystone Opportunity Zone"):
            self.assertIn(tax, topics(title), title)
        for title in ("the regulation and abatement of encroaching trees", "asbestos cleanup and abatement practices",
                      "the Opioid Misuse and Addiction Abatement Trust", "Emergency Nuisance Abatement Program"):
            self.assertNotIn(tax, topics(title), title)
        self.assertNotIn(tax, topics("", "NUISANCE ABATEMENT"))
        self.assertIn(tax, topics("", "TAX ABATEMENT"))

    def test_transit_is_matched_as_a_whole_word(self):
        def topics(title, terms=""):
            return B.topics_from_rules({"title": title, "index_terms": terms})
        transit = "Transit & SEPTA"
        for title in ("SEPTA\u2019s budget", "Regional Rail service", "zero-fare transit passes", "new bus lanes on Market Street",
                      "the Bus Network redesign", "trolleys on Girard Avenue", "paratransit riders", "the TransitChek program",
                      "a railroad bridge", "Conrail property", "Transit-Oriented Development"):
            self.assertIn(transit, topics(title), title)
        for title in ("a just transition to clean energy", "transitional housing", "parks, trails and playgrounds",
                      "a trailblazer in radio", "parking of semitrailers", "strong guardrails", "Braille Literacy Week",
                      "could derail careers"):
            self.assertNotIn(transit, topics(title), title)
        for term in ("SEPTA", "TRANSIT STATION", "MOTOR BUS", "TRANSIT-ORIENTED DEVELOPMENT OVERLAY DISTRICT"):
            self.assertIn(transit, topics("", term), term)
        for term in ("TRANSITIONAL HOUSING", "COLUMBUS BOULEVARD"):
            self.assertNotIn(transit, topics("", term), term)
        tod = "Transit-oriented development"
        self.assertIn(tod, topics("the /TOD, Transit-Oriented Development, Overlay District"))
        self.assertNotIn(tod, topics("today's transition-oriented programs"))

    def test_stored_transit_tags(self):
        """bill_topics.csv has no build script, so a change to the transit rule has to be carried into it. Named
        bills, not every bill: the Clerk can retag a bill later, and that must not fail the weekly publish."""
        transit = "Transit & SEPTA"
        for fn in ("000036", "020178", "130608", "160100", "180772", "181020", "190728", "200108", "200425-A", "200551",
                   "210152", "210163", "220466", "240488", "261020"):
            self.assertNotIn(transit, self.stored[fn], fn)
        for fn in ("010752", "160035", "180008-A", "240549", "260519"):
            self.assertIn(transit, self.stored[fn], fn)

    def test_routine_kinds_get_no_issue(self):
        kind = {r["file_number"]: r["work_kind"] for r in self.leg}
        bad = [fn for fn in self.built if kind[fn] in B.SKIP_KINDS]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
