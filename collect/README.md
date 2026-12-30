# collect: from the sources to raw records

The code that fetches the Council record: `phila.legistar.com` (grid and detail pages), the City
Council's Transcript Room (committee transcripts and agendas) and the City's zoning map service. It
writes raw records (`details.jsonl`, `rollcalls.jsonl`, the grid manifest). [`pipeline/`](../pipeline)
turns those into the published data in this repository.

Please use the published data instead of collecting it yourself. Legistar's JSON API refuses
Philadelphia, so this reads the public pages, over plain HTTP, with the User-Agent
`CPUF-civic-record/1.0`. Detail, text and roll-call fetches share one pace for the whole process
(`polite.py`, 2 requests a second by default, `LEGISTAR_RPS` to change it), whatever the number of
workers, with retries and backoff.

Since about 2026-12-07 Legistar's firewall refuses headless browsers (403 "Access Denied"), so the
browser-driven search (`harvest_grid.py`) no longer runs in CI. The weekly and daily runs start from
the last weekly scrape's grid, add what each Council session introduced (`harvest_sessions.py
discover`), and take every item's status from its detail page (`harvest_sessions.py sync-status`).

The weekly run also restores the last scrape's detail records and roll calls, and fetches again only
the detail pages `refetch_plan.py` lists: items whose last fetch failed, items on any agenda since the
last scrape (`meetings/`), items the daily refresh published as changed, live items of the current
term, then the 1,500 fetched longest ago, so every page is still read again about every six weeks.
Until 2026-12-21 it fetched all ~8,200 pages each week, close to three hours at this pace.

## Partial runs

`harvest_details.py`, `rollcalls.py` and `harvest_text.py` take a deadline, `HARVEST_UNTIL` (Unix
seconds; the weekly workflow sets it from the job's start). After it they start no request, write what
is left to `harvest_status/<stage>.json` and exit 75. Each record is written as it is read
(`details.jsonl` and `rollcalls.jsonl` are appended and flushed a line at a time, and a line a killed
run left torn is closed before the next; each `data/bill_text/` file is written whole through a
temporary file), so a stop loses at most the page in flight, and the next run fetches only what is left.

The weekly workflow runs the detail stage in 40-minute passes and saves the raw scrape (`grid/`,
`details.jsonl`, `rollcalls.jsonl`) to the run's `harvest-*` release after each pass and again at the
end, whether or not the run published, so fetching is never lost. That raw scrape is always whole: an
item's newest good record wins, and a failed refetch never replaces a good record. The published CSVs
are still committed only when `verify_history.py` and the corpus floor check pass. A run that stopped
with only rotation or bill text left stays green with a warning; one that left new, live, changed or
agenda items, or roll calls, ends red after saving and publishing what passed the checks.

| Script | What it fetches |
|---|---|
| `harvest_sessions.py` | new items from Council session pages, and statuses from detail pages (replaces the search in CI) |
| `harvest_grid.py`, `legistar_search.py` | the search grid: which bills exist (Playwright; refused by Legistar since 2026-12-07) |
| `polite.py` | the shared pace and User-Agent for requests to Legistar |
| `harvest_details.py`, `harvest_text.py` | each bill's detail page and full text |
| `harvest_versions.py` | the earlier versions of amended bills, one file each in `data/bill_text_versions/` |
| `rollcalls.py` | roll-call votes |
| `agendas.py` | Council meeting agendas (the agenda watch) |
| `transcripts_enumerate.py`, `committee_votes.py` | committee transcripts and the votes parsed from them |
| `commission_testimony.py` | Planning staff's testimony on Commission decisions, from the committee transcripts |
| `commission_minutes.py` | the City Planning Commission's minutes, from PDFs downloaded by hand (needs poppler) |
| `remap_*.py` | the zoning map service: bills' pending remaps |
| `pending_refresh.py` | which bills to re-fetch between weekly runs |
| `refetch_plan.py` | which detail pages the weekly run fetches again |
| `verify.py` | checks a harvest against Legistar's own counts |

Tests: `python -m unittest discover -s collect/tests` (they import `pipeline/build_db.py`, so run them
from a full checkout). Dependencies: `pip install -r collect/requirements.txt`.
