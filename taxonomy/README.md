# Issue taxonomy for Philadelphia legislation (v1.1, areas v2)

A shared way to sort Council legislation by subject, so bills, hearings, testimony and other records can be grouped the same way. This is version 1. It is rule-based, and we will keep refining the buckets as we go.

## What is here

| File | What it is |
|---|---|
| `bill_topics.csv` | One row per bill: its subject areas and topics, how each tag was decided, and the Clerk's own category for comparison |
| `bill_acts.csv` | One row per bill: the kind of act it is (amends the Code, sells city land, urges action, and so on). This is separate from the subject |
| `shared_areas.csv` | The 13 subject areas plus "Other" (v2), with what belongs in each |
| `bill_areas.csv` | One row per bill: its single subject area and how it was decided. **Use this to sort bills by subject** |
| `build_areas.py` | Builds `bill_areas.csv` from the topics and the feed. Rerun it when `rules.py` changes, or to pick up new bills |
| `rules.py` | The tagging rules, readable and runnable |
| `cpuf_issues.csv` | The housing and transportation issues CPUF follows, with the same ids and names as on the [Pennsylvania site](https://github.com/phila-urban-future/pa-legislature/blob/main/taxonomy/issues/issues.csv) |
| `cpuf_issue_map.csv` | Which topics count toward which CPUF issue, and the kinds of act left out (routine Land Bank approvals, street namings) |
| `committees.csv` | One row per Council committee (and the Council, Mayor and Council President as bodies): a stable `committee_id`, its current name, kind, former names, and the pattern that finds it in a Legistar body name |
| `committee_names.csv` | Every body name in the published data and the committee ids it covers. A joint hearing covers two or three. Rebuilt by `python pipeline/ids.py`; CI fails on a name with no id |
| `bill_cpuf_issues.csv` | One row per bill with a CPUF issue or a newer subject (short-term rentals, data centers, AI, broadband). Built by `build_cpuf_issues.py`; the site's alert feeds read it |

`tests/test_taxonomy_areas.py` (run in CI) checks that the rules run over every bill in `data/processed/legislation.csv` without stopping, and that every row of `bill_areas.csv` names a bill in the feed and equals what the rules give that bill now. Bills the weekly harvest added after the file was built are allowed: the test prints how many and does not fail.

## How a bill gets tagged

1. **The Clerk's subject tags first.** Legistar's index terms are matched against the rules. A bill can carry several topics.
2. **Title patterns second**, only where the Clerk tagged nothing. This is weaker evidence, so at most two topics are kept, and `tag_basis` says which route was used.
3. **Resolutions that only honor or recognize someone** get a single "Ceremonial & recognition" tag.

Each topic belongs to one subject area, and `shared_area_from_topics` is the area most of a bill's topics fall in. `shared_area_from_bucket` is the same bill's area from Legistar's older 18-way `issue_bucket`, kept so the two can be compared. The older bucket is a coarse rollup that the Clerk's office does not document. We keep it for continuity. To sort bills by subject, use `area_id` in `bill_areas.csv` (and the topics for detail). `issue_bucket` stays in `legislation.csv` for continuity only and is not maintained.

## Kind of act is separate from subject

A resolution that urges or calls for action is a statement of Council's position. It still has a subject, so it gets a topic, and `bill_acts.csv` records the kind of act beside it.

## How much to trust it

We checked a sample of bills against hand labels from people who work on city policy. The sample was drawn to include hard cases, so it understates how the rules do on ordinary bills. Even so, agreement was only about half. Common disagreements were pensions (labor or budget), street plans and street vendors (streets or economic development), and property-maintenance codes (housing or licensing). v1.1 moves several of these. Treat the tags as a starting point, and tell us where they are wrong.

## Report a problem or suggest a bucket

To flag a bill in the wrong housing or transportation issue, use <https://data.cpuf.org/council/flag/>. For anything else, open an issue, or suggest a change to the rules in a pull request. A change to the rules retags many bills at once, so the most useful report names a few bills the current rules get wrong.

## License

Data is CC BY 4.0, code is Apache-2.0, as in the rest of this repository.

## Areas, v2 (2026-12-01)

v2 adds one area, **City property & contracts** (leases, purchases and routine sales of city property, and approval of contracts), for the routine city business that readers kept splitting between Housing and Taxes. If a deal exists to deliver a policy (a lot sold for affordable homes, a contract to run a shelter), the policy's area wins. Honorary namings go to Ceremonial. A tie between two areas goes to the more substantive one (Government and City property lose ties). `Business tax policy (BIRT)` is placed in Taxes, by the area definition.

The area ids did not change, so v1 labels and links stay valid.
