# Alert feeds

The site publishes what happened as data, so an alert tool can match it to what people follow. These files hold the
last 90 days and are rebuilt with the site.

| File | Covers | Format |
|---|---|---|
| `/alerts/events.json` and `/alerts/<issue>.xml` | Bills on a CPUF housing or transportation issue | `cpuf-alerts/1` |
| `/alerts/all.json` | Every bill, resolution and committee meeting | `cpuf-alerts/2` |
| `/alerts/votes.json` | How each member voted on every roll call | `cpuf-votes/1` |

The first two are separate because readers of the first expect every event to have an issue. An event in both has the same `id`.

## What a person could follow in `all.json`

| Follow | Match on | Example |
|---|---|---|
| A bill | `bill`, or `bills` on a meeting that was moved or called off | `council/260979` |
| A Councilmember | `people` (lead sponsor), `cosponsors` | `johnson_kenyatta` |
| A district | `places` (the lead sponsor's; empty for at-large members) | `phl-council-2` |
| A committee | `committees` (where it happened) | `phl-council-committee-rules` |
| Council sessions | `committees` on a meeting | `phl-council-committee-council` |
| An issue | `topics` (matched by computer, sometimes wrong) | `transit` |

Committee ids come from `taxonomy/committees.csv`.

## Is the feed current?

Each JSON feed starts with these. They tell a quiet week from a broken update.

| Field | Meaning |
|---|---|
| `last_successful_harvest_at` | Every source below was read without an error at or after this time |
| `stale_after` | Five days after that. Once it has passed, say updates may have stopped, not that nothing happened |
| `sources` | The same time for each source: `bills` (with their actions and votes) and `agendas` |
| `generated_at` | When the site was built |
| `newest` | The date of the newest activity (not on `votes.json`). It can be old during a recess |

Compare `stale_after` with the clock. If a field is `null` or missing, the last check is unknown: say so. The times
are the start of the last scheduled run that succeeded, as of the last site build, so they can run a day or so behind.
A run can succeed and still leave a few older pages for the next one.

CPUF finds out too: the Pennsylvania repository's `feed-alarm` job reads these feeds four times a day and opens an issue once
`stale_after` has passed, or if a feed can't be read (`scripts/feed_alarm.py`).

`source_url` on an event is the official record on phila.legistar.com; `url` is CPUF's page. On `votes.json` the official page
is `vote_url`.

## Rules for readers

- Remember the `id`s already sent. Never send an event with `baseline: true`: it was in the record before tracking began.
- `seen` is when we first knew; `date` is when it happened. Legistar often posts an action days late.
- `kind: "came_up"` is a bill added to an agenda after the meeting. It is not notice of a hearing. The narrow feed
  leaves these out.
- `roll_call` on an event is the `id` in `votes.json`, where `votes` lists member ids under Legistar's words: Ayes, Nays,
  Absent, Abstain and so on. Committees almost always vote by voice, so nearly all are votes at Council. Some events have
  a tally but no roll call.
- `work_kind` lets a reader leave out ceremonial items and communications.
- `meeting_off` is a meeting canceled, postponed or deleted from Legistar's calendar. `meeting_changed` is a new date,
  time or room, or a canceled meeting put back on. `summary` holds the before and after.
- `introduced` appears once per bill, from whichever source saw it first.

## Not covered

A new bill before its page exists. When the agenda watch finds a session with bills the record lacks, it starts the
refresh that adds them, which takes about 15 minutes. Legistar itself can take days to list a session's new bills.
