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

## Rules for readers

- Remember the `id`s already sent. Never send an event with `baseline: true`: it was in the record before tracking began.
- `seen` is when we first knew; `date` is when it happened. Legistar often posts an action days late.
- `kind: "came_up"` is a bill added to an agenda after the meeting. It is not notice of a hearing. The narrow feed still
  calls these `hearing_scheduled` or `agenda_posted`.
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
