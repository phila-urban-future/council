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

| Script | What it fetches |
|---|---|
| `harvest_sessions.py` | new items from Council session pages, and statuses from detail pages (replaces the search in CI) |
| `harvest_grid.py`, `legistar_search.py` | the search grid: which bills exist (Playwright; refused by Legistar since 2026-12-07) |
| `polite.py` | the shared pace and User-Agent for requests to Legistar |
| `harvest_details.py`, `harvest_text.py` | each bill's detail page and full text |
| `rollcalls.py` | roll-call votes |
| `agendas.py` | Council meeting agendas (the agenda watch) |
| `transcripts_enumerate.py`, `committee_votes.py` | committee transcripts and the votes parsed from them |
| `remap_*.py` | the zoning map service: bills' pending remaps |
| `pending_refresh.py` | which bills to re-fetch between weekly runs |
| `verify.py` | checks a harvest against Legistar's own counts |

Tests: `python -m unittest discover -s collect/tests` (they import `pipeline/build_db.py`, so run them
from a full checkout). Dependencies: `pip install -r collect/requirements.txt`.
