# Published contract: `data/processed/*.csv`

This is the versioned, generic export other projects read **in place**, from
a clone of this repository. Regenerated weekly by the harvest, through
`build_db.py`'s `export_processed()`.

**Recommended read path for a DuckDB consumer: read these files directly,
don't import them.** `read_csv_auto('data/processed/legislation.csv')` (or a
`CREATE VIEW ... AS SELECT * FROM read_csv_auto(...)`) stays exactly current
with whatever's checked out — no separate warehouse file to keep in sync, no
staleness.

**Do not port this repo's classification/harvest logic into a consumer.**
This repo stays the source of truth. A consumer needing a different shape
writes its own transform reading these CSVs; that transform lives in the
consumer's repo, not here.

Row counts below are a snapshot as of the last commit to this file; they
grow weekly. Run `wc -l data/processed/*.csv` for current counts.

**Publishing merges, it never overwrites.** A bill a run did not see keeps
its last published rows in every per-bill file below (the run logs a
warning naming them, and their `last_seen` stops advancing). The one
deliberate drop is an amended bill's retired base number (`260766` once
`260766-A` exists). Each run's raw scrape and built SQLite are also attached
to a `harvest-YYYY-MM-DD-*` GitHub release.

---

## `legislation.csv` — one row per bill, resolution, or communication

**Key:** `file_number` (unique, matches Legistar's own file number, e.g. `260711`)

| column | notes |
|---|---|
| `file_number` | primary key |
| `year` | 4-digit, derived from `file_number` prefix or the grid's own year field |
| `type` | `Bill` \| `Resolution` \| `Privileged Resolution` \| `COMMUNICATION` |
| `work_kind` | what the item DOES — see `classify.py`'s `RULE_GROUPS`: `zoning_map`, `code_amendment`, `fiscal`, `land_disposition`, `contract`, `ceremonial`, `hearing_authorization`, `appointment`, `procedural`, `advocacy`, `other_substantive`, `other_resolution`, `communication` |
| `issue_bucket` | what the item is ABOUT, rolled up from Legistar's Index vocabulary — see `classify.py`'s `ISSUE_RULES` |
| `issue_source` | `index` \| `title` \| `kind` \| `none` — which lever set `issue_bucket` |
| `status` | Legistar's own status string, e.g. `ENACTED`, `IN COMMITTEE` |
| `outcome` | bucketed: `passed` \| `in-or-held-committee` \| `died` \| `pending` |
| `committee` | committee of referral ("In control of") |
| `file_created`, `final_action` | dates, `MM/DD/YYYY` as Legistar renders them |
| `n_sponsors` | count |
| `prime_sponsor` | stable `member_id` (see `member` concept below — not separately exported, join `sponsors.csv` for names) |
| `index_terms` | Legistar's Clerk-applied subject tags, `` | ``-joined |
| `title`, `url` | full title text; `url` is the `LegislationDetail.aspx` link |
| `first_seen`, `last_seen` | this harvest's own tracking — see `first_seen.csv` below |
| `last_changed` | date `content_hash` (title/status/final_action/sponsors/index terms/committee) last moved; a "changed this week" filter is `last_changed == this run's date`, no diff against the prior harvest needed |

## `first_seen.csv` — change-detection ledger, one row per `legislation.csv` row

**Key:** `file_number`

| column | notes |
|---|---|
| `first_seen`, `last_seen` | dates this harvest first/most-recently saw this file_number |
| `content_hash` | hash over title/status/final_action/sponsors/index terms/committee — a content change moves `last_seen` without moving `first_seen` |
| `last_changed` | date `content_hash` last moved; stays put on a run where nothing changed, even though `last_seen` advances every run regardless |

Also embedded in `legislation.csv` (`first_seen`/`last_seen` columns); broken
out standalone here because it's the one thing a fresh checkout MUST read
back to avoid resetting every bill's history — see `build_db.py`'s
`load_seeded_first_seen()`.

## `sponsors.csv` — long format, one row per (bill, sponsor)

**Key:** `(file_number, seq)`

| column | notes |
|---|---|
| `file_number` | join to `legislation.csv` |
| `year`, `work_kind` | denormalized from `legislation.csv` for convenience |
| `member_id` | stable person ID across title changes (Legistar names by current title — "Councilmember X" vs "Council President X" for the same person) |
| `legistar_name` | the display string as Legistar rendered it at harvest time |
| `role` | `prime` (seq 0) \| `co` (seq 1+) — **the "Sponsored By" search filter on Legistar's own site matches co-sponsors too; use `role='prime'` for an accountability measure** |
| `seq` | sponsor order as Legistar lists them; 0 is prime |

## `votes.csv` — per-member full-Council roll calls

**Key:** `(file_number, history_url, member_id)` — one row per member per recorded vote.

| column | notes |
|---|---|
| `action_date`, `tally` | the floor action and its tally, e.g. `17:0` |
| `member_id`, `legistar_name` | stable person ID, and the name as Legistar rendered it |
| `vote` | `Ayes` \| `Nays` \| `Absent` \| `Abstain`, as Legistar records it |
| `history_url` | the action's `HistoryDetail.aspx` link; one bill can have several roll calls |

**Committee votes are not here because Legistar does not publish them**; only
full-Council roll calls exist. Most are unanimous: the signal is in who votes No.
Committee votes come from hearing transcripts instead; see `committee_votes.csv`.

## `committee_votes.csv` — per-member participation in committee motions

Built by `committee_votes.py` from the stenographer transcripts on
transcriptroom.org (2000 on), not from Legistar. **Committee votes are voice
votes** ("All those in favor... (Aye.)... The ayes have it"), so this records
who took part, not how each member voted. **Do not read `present` as "voted
aye".** It means the member was there for a vote nobody spoke against.

**Key:** `(transcript_key, motion_seq, file_number, member_id)`.

| column | notes |
|---|---|
| `file_number` | Legistar file, resolved to the `-A`/`-AA` version where Legistar files the amended bill under it; blank if the motion names none |
| `committee`, `hearing_date` | the transcript's committee (current Legistar body name) and the date on its page-1 caption |
| `motion_seq`, `motion` | order within the hearing; `favorable_rule_suspension` \| `favorable` \| `favorable_as_amended` \| `amend` \| `unfavorable` \| `without_recommendation` \| `hold` \| `recess` \| `other` |
| `outcome` | `carried` \| `failed` \| `unknown` (the parser found no ruling) |
| `member_id`, `role` | `mover` \| `seconder` \| `present` \| `absent_at_roll` \| `opposed` \| `abstain`; `aye`/`nay` only when `vote_basis=roll_call` |
| `vote_basis` | `voice_unanimous` \| `voice_dissent_recorded` \| `roll_call` |
| `presence_basis` | `roll` (the last attendance roll before the motion, usual from about 2020) \| `caption` (page-1 PRESENT list: who came, not who stayed) \| `none` |
| `in_legistar`, `legistar_action_matched` | the file exists in `legislation.csv`; Legistar has a committee action for it on the hearing date |
| `transcript_key`, `turn` | `{transcript_id}-{doc_type}` (Civus's `external_key`) and the speaker turn of the motion, for finding the passage |

The seconder is often recorded only as "(Duly seconded.)", so a missing
seconder means it wasn't named, not that nobody seconded. A member who answers
the roll without sitting on the committee (the Council President, ex officio)
appears as `present`; Legistar's web UI has no committee rosters to filter on.

## `committee_hearings.csv` — one row per parsed transcript

Committee, the caption date, how it was chosen (`date_source`) against Transcript
Room's listed date, file name and URL, how many motions and rolls were parsed,
and any speaker labels the parser could not resolve to a `member_id`. A hearing
with `n_motions=0` held testimony but took no vote (common: many hearings recess).

## `meetings.csv` / `agenda_items.csv` — Council and committee agendas

Built hourly on weekdays by `agendas.py` (`.github/workflows/watch.yml`) from
Legistar's calendar (this month and next), each meeting's agenda PDF and its
meeting page. Rows accumulate: a meeting stays after it leaves the calendar
window, and an item stays even if a later agenda drops it.

`meetings.csv`, one row per meeting: `meeting_id` (Legistar's), `body`,
`meeting_date`, `meeting_time`, `location`, `status` (`scheduled` \| `canceled` \|
`postponed`, with no new date yet \| `removed`, deleted by Legistar before it was held), the
`previous_date`, `previous_time` and `moved_utc` of its last move, any calendar `note`, `agenda_printed_on` (committee agendas print a date; Council
agendas don't), `has_minutes`, `n_items`, the meeting and agenda URLs, and when
we first saw the meeting and its agenda (`first_seen_utc`, `agenda_first_seen_utc`).

`agenda_items.csv`, one row per (meeting, file number): `section` is the agenda
heading the item sits under. For a Council session that's e.g. `Bills On Second
Reading And Final Passage` or `Resolutions On Final Passage`; for a committee,
`Items for Discussion`. `Introduced at session` means the item appears only on
the session's meeting page, which is where bills introduced that day show up.
`sponsor` is as printed on the agenda, `action`/`result` fill in after the
meeting.

## `data/watch_log.csv` — when things appeared

Append-only, outside `data/processed` because it's an operational log rather
than record data: `seen_utc`, `event` (`meeting_listed`, `agenda_posted`,
`agenda_changed`, `status_changed`, `meeting_moved`, `location_changed`, `item_added`, `minutes_posted`,
`new_file_number`), meeting, file number, detail. `seen_utc` is the hourly check
that first saw it, so it's accurate to within an hour. Rows from the first run
are prefixed `baseline_` and say what already existed, not when it appeared.

## `actions.csv` — every procedural step

**Key:** `(file_number, seq)`. `body` (committee or City Council), `action`,
`result` and `tally` as Legistar records them; committee rows never carry a
result or tally. `seq` is page order, which Legistar does not hold fixed for
same-day rows, and `history_url` is paired with rows by position, so it can
shift by a row when an action has no details link. Key on
`(file_number, action_date, body, action)` rather than either.

## `events.csv` — typed change events, the tracker's alert feed

**Key:** `event_id`. Built by `events.py` from `actions.csv` and
`data/watch_log.csv`, rebuilt on every publish (weekly harvest, daily pending
refresh, hourly watch). See `events.py`'s docstring for the full rules.

| column | notes |
|---|---|
| `event_id` | stable hash; an action event is keyed by (file number, type, date, body) |
| `file_number` | blank for meeting-level watch events (`meeting_scheduled`, `agenda_posted`, `agenda_changed` and the `meeting_*` changes) |
| `event_type` | from `data/action_event_map.csv` (action string → type, edited as data): `introduced`, `referred`, `hearing_noticed`, `hearing_cancelled`, `hearing_held`, `hearing_recessed`, `amended`, `reported`, `reported_unfavorably`, `reported_without_recommendation`, `report_issued`, `first_reading`, `calendared`, `removed_from_calendar`, `tabled`, `passed`, `failed`, `reconsidered`, `signed`, `vetoed`, `mayor_no_action`, `veto_overridden`, `withdrawn`, `filed`, `other`; from the watch: `introduced`, `on_agenda`, `meeting_scheduled`, `agenda_posted`, `agenda_changed`, `meeting_moved`, `meeting_relocated`, `meeting_canceled`, `meeting_postponed`, `meeting_removed`, `meeting_restored` |
| `event_date` | ISO; the action date, or the meeting date for watch events |
| `body`, `meeting_id` | committee, CITY COUNCIL or MAYOR; meeting for watch events |
| `detail`, `tally` | the action string(s) collapsed into the event, or the watch detail |
| `source` | `action` \| `watch`. `introduced` can appear from both; alert once per (file_number, `introduced`) |
| `alert` | `1` if worth alerting on; `0` for readings, rule suspensions, blank-ish steps |
| `first_seen_utc` | when this pipeline first published it; Legistar often posts an action days after its date, so alerts key on this, not `event_date` |
| `baseline` | `1` = already there when tracking began (2026-11-10 for actions, 2026-10-29 for the watch); never alert on these |

An action string the map doesn't know is published as `other` and named in a
run warning; add it to the map, then run `python events.py --retype` so the
reclassified events are not sent out as news.

## `bill_stages.csv` — where each bill is now

**Key:** `file_number`. Built by `pipeline/stages.py` from `legislation.csv`,
`actions.csv`, `agenda_items.csv` and the action map, rebuilt on every publish.
See `stages.py`'s docstring for the stages and the rules.

| column | notes |
|---|---|
| `stage` | the bill's current stage: `introduced`, `referred`, `hearing_noticed`, `hearing_held`, `reported`, `first_reading`, `final_passage_calendar`, `passed`, `with_mayor`, or an ending: `enacted`, `adopted`, `vetoed`, `failed`, `withdrawn`, `tabled`, `filed`, `lapsed` |
| `stage_date` | ISO date of the step that put it there |
| `committee_ids` | the committee(s) it was last before, `;`-separated ids from `taxonomy/committees.csv` (a joint hearing lists each) |
| `reached` | every stage it met, in date order (agenda stages included) |
| `skipped` | usual stages it went past without meeting, e.g. `referred;hearing_held;reported` for a bill introduced straight onto the final-passage calendar |
| `on_agenda_date`, `on_agenda_meeting_id` | its latest agenda appearance on or after its last action: an upcoming meeting, or one Legistar has not posted an action for yet |
| `n_unlabeled` | committee rows Legistar lists with no action name; while above 0, committee stages are not called skipped |

## `bill_stage_events.csv` — each step, with ids

**Key:** `(file_number, stage, date, body, action_id, meeting_id)`. One row per
step that moved a bill. `action_id` is `h` + Legistar's HistoryDetail ID, or
`x` + a hash where Legistar gave the row no link (`pipeline/ids.py`); a bill
and its amended copy share action ids. `meeting_id` is set for agenda rows.
`source` is `action` or `agenda`. `committee_activity` / `council_activity`
mark rows Legistar left without an action name. `meeting_key` names the session
or committee meeting the step was taken at (see `meeting_index.csv`); it is
blank for steps not taken at a meeting: hearing notices, withdrawals, filing,
the Mayor's actions, and the Council President's referrals between sessions.

## `planning_commission.csv` — City Planning Commission decisions on bills

**Key:** `(file_number, commission_date, letter_file, testimony_key, decision)`. One row per decision, oldest first for each bill,
since January 2024. Built by `pipeline/planning_commission.py`; see its docstring, and "Planning Commission" in
[`docs/DATA_NOTES.md`](../../docs/DATA_NOTES.md) for what is missing.

| column | notes |
|---|---|
| `file_number` | the bill, without any `-A` |
| `decision` | `approved`, `approved_with_conditions`, `not_approved`, `extended` (45 more days to review), `held`, or `scheduled` (staff expected the Commission to take it up; no decision found) |
| `commission_date` | the day the Commission met, from its minutes or staff's testimony; blank when only a letter records the decision |
| `expected_date` | the meeting staff said to expect; not confirmed |
| `basis` | how the minutes record it: `vote`; `administrative` or `in_accord` (approved on a list, with no vote shown); `listed_45_day` (on the list for 45-day review, with no vote shown). Blank when no minutes record it |
| `moved_by`, `seconded_by`, `tally` | from the minutes, such as `6 yes, 2 absent`. How each commissioner voted is in [`planning_commission/`](../../planning_commission) |
| `minutes_note` | a mistake or oddity in the minutes that affects the row |
| `minutes_url` | the City's PDF |
| `letter_file`, `letter_date`, `letter_date_kind`, `letter_note`, `letter_url` | the Mayor's letter: its file number, date (`letter` = the date on it, `filed` = the day Council received it), the City's wording, and link |
| `testimony_key`, `testimony_date`, `testimony_quote`, `testimony_url` | the transcript (`committee_hearings.csv`), hearing date, staff's sentence, and the City's PDF |
| `disagreement` | where the sources contradict each other |

## `meeting_index.csv` — every session and committee meeting, back to 2000

**Key:** `meeting_key`, `<date>-<body>`: `2026-12-03-council`,
`2026-12-02-finance`, `2001-05-10-public_safety-and-streets` for a joint hearing
(committee ids from `taxonomy/committees.csv`, joined by `-and-`). Legistar's
calendar (`meetings.csv`) only goes back to 2026-10, so older meetings come
from what happened at them: steps in `bill_stage_events.csv` and hearing
transcripts in `committee_hearings.csv`. Built by `pipeline/meetings.py`.

| Column | Meaning |
|---|---|
| `date`, `body`, `body_slug`, `committee_ids`, `kind` | when, the body name it was most often recorded under, and `council` or `committee` |
| `legistar_meeting_ids`, `legistar_status`, `meeting_time` | from Legistar's calendar, where listed (`;`-separated if it listed two) |
| `n_bills`, `n_steps` | file numbers acted on (an `-A` copy counts with its original) and stage steps recorded |
| `n_agenda_items` | file numbers on its printed agenda |
| `transcript_key`, `transcript_url`, `n_motions` | the committee hearing transcript and motions parsed from it |
| `sources` | where it is known from: `legistar`, `actions`, `agenda`, `transcript` |

Two meetings of one body on one day share a key. About 40 Council dates have
only one or two bills recorded; some are real (the 2020 inaugural session),
others may be actions Legistar dated off a session day.

## `bill_durations.csv` — how long each bill took

**Key:** `file_number`. One row per bill (resolutions are left out: most are
adopted the day they are introduced). Built by `pipeline/durations.py`.

| Column | Meaning |
|---|---|
| `term`, `act_type`, `prime_sponsor`, `committee_ids`, `outcome` | Council term it was introduced in; kind of bill (`taxonomy/bill_acts.csv`); first sponsor's `member_id`; its last committee(s); its stage in `bill_stages.csv` |
| `introduced_date`, `first_hearing_date`, `reported_date`, `passed_date`, `mayor_date` | the milestones. `reported` is the last report before passage, `passed` the last passage before the Mayor acted |
| `*_basis` | where each date came from: `action` (Legistar's named step), or a fallback: `filed`, `transcript`, `vote`, `final_action` |
| `n_hearing_dates` | days it was heard on |
| `days_to_hearing`, `days_hearing_to_report`, `days_report_to_pass`, `days_to_pass`, `days_with_mayor` | calendar days between milestones; `days_to_pass` is introduction to passage |
| `sessions_to_pass` | Council sessions after introduction, through the one that passed it: recesses do not count |
| `n_peers`, `peer_median_days`, `days_vs_peers` | other passed bills of the same `act_type` and term, their median `days_to_pass`, and this bill's difference (positive: slower). Blank under 10 peers |
| `out_of_order` | milestone pairs whose dates run backwards in the source; the days between them are blank |

Fallbacks are used because Legistar leaves the action name off many rows since
2019. Checked on bills that have both dates: `final_action` matches the recorded
passage on 99% and transcripts match the recorded report on 98%. A transcript
matches the recorded first hearing on 87% to 90%: it only counts when there is
a motion on the bill, so a continued hearing can look later than it was.

## `bill_duration_summary.csv` — medians by member, committee and kind of bill

**Key:** `(group_type, group_id, term)`; `term` is `all` for every term
together. `group_type` is `all`, `act_type`, `committee` or `member` (prime
sponsor). `n_bills` were introduced, `n_passed` passed, and the medians cover
bills with both dates (`n_timed` for `days_to_pass`).
`median_days_vs_peers` is the fairer comparison between members, since it sets
each bill against others of its kind and term.

Read these with care. They cover bills that passed, so a member whose hard bills
never moved can look fast: compare `n_passed` with `n_bills`. Many members have
few bills in a term. The Council President introduces many bills for the
administration. In the current term, slow bills have not finished yet. A longer
time is not a worse one: it can mean more hearings and amendments.

## `member_terms.csv` — who held which seat, when

**Key:** `(member_id, start)`. One row per term, parsed by `member_terms.py`
from `data/council_members.csv` (edit that, then rerun). `seat` is `district`
or `at-large`; `district` is `1`–`10`. `end` is blank for a sitting member and
otherwise is the successor's first day, so treat it as exclusive.
`start_precision` / `end_precision` are `day`, `month` or `year` where the
source gives less than a full date.

`history_url` is that row's own "Action details" (`HistoryDetail.aspx`) link,
blank when Legistar shows none. **Treat a blank as permanent, not as a link
still to come:** a 2026-11-09 refetch found about 10,800 linkless rows spread
across 2019-2026, nearly all with a blank `action`. A few are drafts that do
fill in later: a meeting whose minutes aren't finalized, such as a committee
hearing listed the day it happens, shows a grey "Not available" until they are.

**Fixed 2026-11-09:** before then `harvest_details.py` paired the page's
links with rows by position. On a page with a linkless row, every row below it
carried its neighbour's link and the last row lost its own (about 1,420 bills,
6,825 rows). It now reads each row's own Action-details control. A harvest
corrects the published rows. Records in a local `details.jsonl` from an older
parser are refetched rather than skipped, and `build_db.py` ignores any cached
roll call whose URL is no longer one of the bill's action links.

## `index_terms.csv` — the Clerk's subject tags, long format

**Key:** `(file_number, term)`. `bucket` is the issue bucket that term maps
to (`export/index_bucket_crosswalk.csv`). Tags cover roughly 39% of items.

## `code_sections.csv` — which Code titles/sections a bill amends

**Key:** `(file_number, section_ref)`

| column | notes |
|---|---|
| `title_num` | e.g. `14` (zoning), `4` (building), `15` (fire) |
| `section_ref` | raw text, either Legistar's own "Code sections" field or, when that's empty, an inferred `Title N (inferred from title)` placeholder |
| `src` | `legistar` (Clerk-populated "Code sections" field) \| `inferred` (matched from the bill title, lower confidence) |

**Coverage caveat:** Legistar's own field is populated on roughly a third of
bills; the rest fall back to a title-text regex. The union covers the vast
majority but 2 cases across 8 years remain unresolved either way.

## `zoning_map_amendments.csv` — the zoning-map subset of `legislation.csv`

**Key:** `file_number`

Same shape as `legislation.csv` plus `source`: `title` \| `index` \| `both`
— which lever (title regex vs. Clerk's `Zoning Maps` index tag) classified
this bill as a zoning-map amendment.

## `pending_remap.csv` / `pending_bill_status.csv` — before-state snapshots

**`pending_remap.csv` key:** `(snapshot_date, objectid)` — one row per
affected parcel per weekly snapshot, append-only (a snapshot_date is never
overwritten, only added). `geometry` is GeoJSON, EPSG:4326.

**`pending_bill_status.csv` key:** `bill_number` — one row per bill that has
EVER been pending, with `first_seen`/`last_seen`/`resolved_date` tracking
when a remapping bill's affected parcels stopped being flagged pending in
the city's zoning GIS layer (i.e., the bill passed or was withdrawn). The
`resolved_date` snapshot is the authoritative before-state for a buildability
engine — see `remap_pending.py`'s module docstring for why this window is
the only time the before-state is machine-readable at all.

---

## Joins

```sql
-- Everything about one bill
SELECT * FROM read_csv_auto('data/processed/legislation.csv') l
LEFT JOIN read_csv_auto('data/processed/sponsors.csv') s USING (file_number)
LEFT JOIN read_csv_auto('data/processed/code_sections.csv') c USING (file_number)
WHERE l.file_number = '260711';

-- Currently-pending zoning remaps with bill context
SELECT p.*, l.title, l.status
FROM read_csv_auto('data/processed/pending_bill_status.csv') p
JOIN read_csv_auto('data/processed/legislation.csv') l
  ON l.file_number = p.bill_number
WHERE p.resolved_date IS NULL;
```
