# What this data will and will not tell you

## Coverage

- **Items:** every file number Legistar lists for 2000 onward. 2019 onward is
  re-collected at least weekly. 2000–2018 was collected once and changes only if
  Legistar does.
- **Counts are checked.** Every collection run asserts the rows it collected
  against the totals the source itself reports, so a run that silently returned
  a partial result cannot look complete.
- **`year` vs. `file_year`:** `file_year` is the year in the file number
  (`25xxxx` is 2025) and only places the file in the tree. `year` is the year
  Legistar lists the item under. That is the same for 96.7% of items and
  later for items carried over and re-listed.
- **Missing titles:** about 700 items, nearly all Communications, have no
  title in Legistar.

## Sponsors

- **Order matters.** `seq = 0` is the prime sponsor, the first name on the
  detail page. The prime sponsor is the accountability signal.
- **Legistar's "Sponsored By" search filter also matches co-sponsors.** It
  returns 366 items for Gauthier in 2024, out of 1,128 that year. Don't use it
  to count a member's bills.
- **55% of substantive items have a single sponsor.** That's district
  housekeeping that councilmanic prerogative reserves to the district member.
  Any co-sponsorship measure that keeps them in the denominator makes every
  prolific district member look as though colleagues rarely sign their bills. `analysis/network.py` counts only
  items with at least two sponsors.
- **Ceremonial resolutions** (38% of the docket in recent years) are signed
  by nearly the whole body as a courtesy. Separate them with `work_kind`
  before measuring anything.
- **Council President's bills:** the co-sponsor on a President's bill is
  usually the member who moved it on the floor. `analysis/nullmodel.py`
  excludes the President's own prime-sponsored items by default for that
  reason.

## `work_kind`

What an item *does*: `code_amendment`, `zoning_map`, `fiscal`,
`land_disposition`, `contract`, `appointment`, `other_substantive`,
`other_resolution`, `advocacy`, `hearing_authorization`, `procedural`,
`ceremonial`, `communication`. It is assigned by the title rules in
`pipeline/classify.py`. Each rule is a named regex, so a disputed
classification can be traced to one line. "Substantive" in the analysis
scripts means `code_amendment`, `zoning_map`, `fiscal`, `land_disposition`,
`contract` and `other_substantive`.

## Votes

- **Almost all roll calls are full-Council.** Four in the record are a
  committee's (Finance, Rules, Committee of the Whole); `actions.csv` names the
  body for each. `roll_calls` on a bill record maps each
  `member_id` to `Ayes`, `Nays`, `Absent`, `Abstain`, `Present` or
  `Excused`. A bill can have several roll calls (amendments,
  reconsideration). Each is keyed by its Legistar `history_url`.
  `legistar_names` keeps the name Legistar printed for each member on that
  roll call, so the `member_id` assignment can be checked.
- **Nearly everything is unanimous.** About 1.4% of member votes are Nays.
  For "who votes with whom," use only *divided decisions*: full-Council roll
  calls with at least one Aye and one Nay, ceremonial items left out, with a
  package of identical roll calls on one day or one file counted once. The
  definition is in `analysis/decisions.py`, and every analysis script uses it,
  counting only Aye/Nay in the denominator.

## Committees

- **Legistar publishes almost no committee roll calls.** Committee rows in a
  bill's action history usually carry no result and no tally; the record holds
  four committee roll calls in all.
- **`committee_hearings/` comes from the stenographer's transcripts** on
  transcriptroom.org. A committee vote is almost always a *voice* vote, so a
  motion's `participants` record who **moved**, who **seconded**, who was
  **present** (from the caption or the roll), who was **absent at roll**, and
  anyone recorded **opposed** or **abstaining**. It is not a per-member
  Aye/Nay. `vote_basis` says which kind of vote it was:
  `voice_unanimous`, `voice_dissent_recorded` or, rarely, `roll_call`.
- `hearing_date` comes from the transcript's own caption where it has one
  (`date_source = caption`). The site's listing date is sometimes wrong and is
  kept as `listed_date`.
- `legistar_action_matched` on a motion lists the file numbers for which
  Legistar also shows a committee action on the hearing date. A file number in
  `file_numbers` but not here was taken up in the transcript without a
  matching Legistar entry.

- **Coming up in committee is not the same as being heard.** Many of
  Legistar's committee rows have no action name. For bills that passed, they
  usually stand for the hearing and the report. For bills still in committee,
  they usually mean the bill was listed and then held at the sponsor's request
  before anyone testified. The site counts a hearing only when Legistar says
  `HEARING HELD` or a transcript shows testimony. `data/transcript_heard.csv`
  lists the bills counted from a transcript. It was checked by hand for bills
  filed from January 2024 to December 2026; earlier terms have not been checked.

## Index terms and Code sections

- **Index terms are the Clerk's.** They are present on about 39% of items and
  applied inconsistently. Treat an absent tag as "unknown," not "no."
- **Code sections:** Legistar's own field is filled on about a third of bills.
  Rows marked `src = inferred` were read from the title text. Relying on
  Legistar's field alone missed enacted Title 14 (Zoning) bills.

## Bill text

`bill_text/` holds every bill and resolution, passed or not. For one that never
passed, the text is the last version Council had in front of it; for one still
before Council, it is refreshed each week until it passes or dies. Resolutions
are plain text. Bills use Philadelphia's drafting convention:
**`{+added+}`** is italic in the original (new language), **`[deleted]`** is
bracketed in the original (removed language), and a few bills use
strikethrough, written `[-deleted-]`. `source = certified_copy_pdf` means the
web text was missing or a different version from the certified copy, so the
certified PDF was read instead. `source = attached_pdf` is the same for an item
with no certified copy: Legistar's page held no text, or only a placeholder, so
the signed or as-filed PDF attached to it was read. `sections_amended` lists the Code headings a
bill reprints. `sections_cited` lists sections only named in prose.
`attachments` links every file Legistar attaches to the bill (the certified
copy, amended versions, exhibits, maps), and `versions` lists its Legistar
version numbers, both in Legistar's order. The text is stored exactly as
retrieved, including the original Windows line endings.

`data/bill_text_versions/` holds the earlier versions of amended bills and resolutions, one JSON file each
(`260690-A.v0.json` is the text Bill 260690-A was introduced with), in the same markup. It covers
items filed since 2024; Legistar still serves older ones. The additions marked in a version are changes to the Code, not to
the version before it. To see what an amendment did, compare two versions.

## Agendas

`meetings/` starts in October 2026, when we began checking the calendar and
agendas frequently. Each record is one Council session or committee meeting
with its agenda items in order. `agenda_first_seen_utc` is when we first saw the
agenda posted. The agenda was public no later than that time, and may have been
posted earlier, because checks are less frequent overnight and on weekends. Use
it as an upper bound when checking notice periods.
Items stay on a record even if a later version of the agenda drops them.

## Bill timing

Bill pages show how long an unfinished bill from this Council term has been in
committee, and the earliest date for its next step. The date logic is
`site/src/lib/timing.ts`, tested in `site/tests/`.

**Time in committee**

- The count starts on the date Legistar shows the bill sent to committee.
- A bill sent more than once counts from the first time it was sent after it
  last left committee. If Council sends a bill back from the floor, the count
  starts over, and the page also gives the first date: Bill 250648 was sent on
  June 12, 2025, reached the floor in October, and was sent back on November 20,
  2025. If a bill only moved between committees, the count does not start over.
- Some bills in committee have no referral date in Legistar. For those the
  page says "time since filing" and counts from the filing date. So does a bill
  with no committee on record.
- "In committee" is the same test the Stage filter uses.
- Legistar marks some committee meetings only "RECESSED," which doesn't say
  whether anyone testified. For an unfinished item with no other hearing on
  record that has not left committee, the tracker says "Meeting recessed" with
  the date, and the next step is still a committee hearing (241064, 260697,
  260970 and 261015 in December 2026). `bill_stages.csv`,
  `bill_stage_events.csv` and the hearing times still count a recessed meeting
  as `hearing_held`, in every term, and so do the trackers of items that ended.
- Meeting pages, in every term, list an item under "Meeting recessed" instead
  of "Heard" when a recess is all that meeting's record shows for it. It stays
  under "Heard" if Legistar also shows a hearing held or the item reported out
  there, or if our transcript data shows it was heard or a committee motion to
  send it out. We have not read every transcript, so some items under "Meeting
  recessed" may have had testimony.

**Earliest next step**

The rules are Council's for the 2024-2027 term, Resolution 240001:

| Next step | Rule | Shown as |
|---|---|---|
| Hearing | IV.2: advertised at least 5 days ahead, 15 for zoning bills; at the principal sponsor's request, approved in writing by the committee's chair and the Council President | today plus 5 or 15 days |
| Committee vote, once a bill has been heard | IV.2: advertised at least 3 days ahead (can share the hearing's notice) | today plus 3 days |
| First reading | VII.1: the Council meeting after the one the bill is reported at | next posted session after it was reported |
| Final vote | VII.1: read on two separate days; VII.4: an amended bill goes on the next meeting's calendar; IV.2: advertised at least 5 days ahead | next posted session after the last step |

- **These are not predictions or deadlines.** We don't have the dates notices
  are advertised, so the honest form is "if notice ran today." Council can
  suspend any rule by a majority of all members (XIV.1), and often does.
- The rules don't define "zoning bill." We count changes to the zoning map and
  bills that touch Title 14 of the Code (the Zoning Code).
- "Today" is Philadelphia's date on the day the page is read. The site is built
  daily, and a script on the page works the dates out again, so they don't go
  stale. With scripts off, the text names the day it was built.
- If a bill is on the agenda of a meeting still to come, its real date is shown
  instead. Canceled and postponed meetings don't count.
- Council sessions come only from Legistar's calendar. When none is posted, the
  page says so and gives no date.
- The rules don't say how much notice a continued hearing needs.
- `agenda_first_seen_utc` is not used here. It is when we saw an agenda, not
  when notice was given, so it can't show whether the rules were followed.
- Not shown: anything the Home Rule Charter sets, including how long the Mayor
  has to act.

## Planning Commission

`data/processed/planning_commission.csv` has the City Planning Commission's
decisions on Council bills since January 2024, one row per decision, including
decisions to take 45 more days. It joins three sources, and every row links to
them:

- **The Commission's minutes**, one record per meeting in
  [`planning_commission/`](../planning_commission): the date, the motion, who
  made it, the count, and how each commissioner voted.
- **The Mayor's letters.** The Mayor sends Council the Commission's
  recommendations, and Legistar files each letter as a communication. They give
  the decision, not the date the Commission met.
- **Planning staff's testimony** in Council committees, read from the
  transcripts. It gives the decision and the meeting date.

What to know before using it:

- **It is incomplete.** When this was written (December 2026) it had 324
  decisions on 298 bills: 291 are in minutes, and 305 have a meeting date. A
  bill with no row may still have been reviewed.
- **Minutes come late.** We read the 33 sets the City had posted for February
  2024 through September 2026. Later decisions rest on letters and testimony.
  New minutes are added by hand.
- **Not every decision has a recorded vote.** The minutes approve many routine
  bills from a list, and list some bills for 45-day review, without showing a
  motion or a count. `basis` says which. The Mayor's letters still call some of
  those 45-day reviews a Commission vote.
- **The minutes have mistakes.** Some counts don't match the marks beside
  commissioners' names, some bill numbers are misprinted, and one heading has
  the wrong date. We correct a number, date or decision only when another source
  settles it. `minutes_note` says what we found.
- **Sources sometimes disagree.** `disagreement` says how. When only one of them
  mentions amendments or conditions, the row says `approved_with_conditions`.
- **A bill a letter lists with no note counts as approved.** The letters mark
  only the other outcomes. The minutes cover 206 of those listings, and all 206
  were approvals, two of them with conditions.
- **Eight long letters were cut off** in Legistar's 600-character title field.
  `data/planning_commission_letters.csv` has their full text, copied from their
  Legistar pages. Since October 2026 the agendas have the full text.
- **`expected_date` is not a hearing date.** Staff sometimes testify before the
  Commission meets. It is the meeting they said to expect.
- We don't show when a 45-day extension runs out. The sources don't say which
  day it is counted from.
- The minutes' PDFs include sign-in sheets and letters with the public's contact
  details. We link to the City's copies and don't keep the PDFs or their text.

## Not included (yet)

- Subject areas are in [`taxonomy/`](../taxonomy), not in the records. They are version 1 and rule-based, and we will keep refining them.
- The collection code, and its bookkeeping: when each item was first and
  last seen, content hashes, and the calendar checks' event log.
