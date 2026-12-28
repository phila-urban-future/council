"""Stage 1 without the search: new items from Council sessions, statuses from detail pages.

Since about 2026-12-07 Legistar's firewall answers headless browsers with 403 "Access Denied", so
harvest_grid.py (which drives the advanced search in Playwright) gets nothing. Plain requests with
our User-Agent still load every page. Instead of searching, this starts from the grid of the last
weekly scrape (restored from its harvest-* release) and keeps it current two ways:

  discover     Every bill, resolution and communication is introduced at a Council session, and
               the session's MeetingDetail page lists each one with its LegislationDetail link.
               For each session since a little before the newest item in the grid, read that
               page; for each file number the grid does not have, fetch its detail page, add a
               grid row built from it (grid/sessions.json) and append its detail record to
               details.jsonl, so harvest_details.py does not fetch it again.

  sync-status  After harvest_details.py: where a freshly fetched detail page shows a different
               status or final action than the grid row, write the new values over that row
               (grid/sessions.json). Titles and dates of existing rows are left as the search
               grid had them, so the published titles do not churn.

grid/sessions.json sorts after every YYYY_Type.json file, and build_db.py keeps the last row it
reads for a file number, so its rows win. It travels in the harvest-* release with the rest of
grid/. Sessions come from meetings/ (kept current by the agenda watch).

    python collect/harvest_sessions.py discover [--since YYYY-MM-DD] [--until YYYY-MM-DD]
    python collect/harvest_sessions.py sync-status
"""
from __future__ import annotations

import datetime as dt
import glob
import html
import json
import os
import re
import sys
import tomllib

import polite
import harvest_details as HD

GRID = "grid"
OUT = os.path.join(GRID, "sessions.json")
DETAILS = "details.jsonl"
MEETINGS = "meetings"
BASE = "https://phila.legistar.com/"
# Look back this far before the newest item in the grid, so a session whose items were filed a
# few days before it, or a session the agenda watch recorded late, is still read.
LOOKBACK_DAYS = 21

# A session page's grid row links its file number to the item's detail page.
ITEM_LINK_RE = re.compile(
    r'href="(LegislationDetail\.aspx\?ID=\d+&(?:amp;)?GUID=[0-9A-Fa-f-]+[^"]*)"[^>]*>\s*([^<]+?)\s*</a>')
FILE_NUMBER_RE = re.compile(r"^\d{6}(?:-[A-Z0-9]+)*$")


def mdy_to_iso(s: str) -> str:
    try:
        return dt.datetime.strptime(s.strip(), "%m/%d/%Y").date().isoformat()
    except ValueError:
        return ""


def load_grid(grid_dir: str = GRID) -> dict[str, dict]:
    """Every grid row by file number, the last file's row winning, as build_db.py reads them."""
    grid = {}
    for fn in sorted(os.listdir(grid_dir)):
        if fn.startswith("_") or not fn.endswith(".json"):
            continue
        for r in json.load(open(os.path.join(grid_dir, fn))):
            grid[r["file_number"]] = r
    return grid


def load_overrides(path: str = OUT) -> dict[str, dict]:
    if not os.path.exists(path):
        return {}
    return {r["file_number"]: r for r in json.load(open(path))}


def save_overrides(rows: dict[str, dict], path: str = OUT) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(sorted(rows.values(), key=lambda r: r["file_number"]), fh, indent=1)
    os.replace(tmp, path)


def sessions(since: str, until: str, meetings_dir: str = MEETINGS) -> list[dict]:
    """Council sessions (not committees) between the dates, oldest first, that have a detail page."""
    out = []
    for p in glob.glob(os.path.join(meetings_dir, "*", "*.toml")):
        m = tomllib.load(open(p, "rb"))
        if (m.get("body") == "CITY COUNCIL" and m.get("status") not in ("canceled", "removed") and m.get("detail_url")
                and since <= m.get("meeting_date", "") <= until):
            out.append(m)
    return sorted(out, key=lambda m: m["meeting_date"])


def session_items(body: str) -> list[tuple[str, str]]:
    """(file number, detail URL) for each item a session page lists, in page order, once each."""
    seen, out = set(), []
    for href, text in ITEM_LINK_RE.findall(body):
        fn = html.unescape(text).strip()
        if not FILE_NUMBER_RE.match(fn) or fn in seen:
            continue
        seen.add(fn)
        out.append((fn, BASE + html.unescape(href)))
    return out


def grid_row(rec: dict, url: str) -> dict:
    """A grid row, in harvest_grid.py's shape, from a detail record that has grid_fields()."""
    created = rec.get("file_created", "")
    iso = mdy_to_iso(created)
    return {
        "file_number": rec["file_number"], "type": rec.get("type", ""), "status": rec.get("status", ""),
        "file_created": created, "final_action": rec.get("final_action", ""),
        "title": rec.get("title", ""), "url": url, "year": iso[:4],
        "source": "session",
    }


def newest_filed(grid: dict[str, dict]) -> str:
    return max((mdy_to_iso(r.get("file_created", "")) for r in grid.values()), default="")


def discover(since: str | None, until: str | None) -> int:
    grid = load_grid()
    overrides = load_overrides()
    if since is None:
        newest = newest_filed(grid)
        if not newest:
            print("harvest_sessions.py: the grid is empty; restore the weekly scrape first", file=sys.stderr)
            return 1
        since = (dt.date.fromisoformat(newest) - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    until = until or dt.date.today().isoformat()
    todo = sessions(since, until)
    print(f"{len(grid)} items in the grid (newest filed {newest_filed(grid)}); "
          f"{len(todo)} Council session(s) from {since} to {until}", flush=True)

    listed, added, failed = 0, [], []
    with polite.open_for_append(DETAILS) as details:
        for m in todo:
            try:
                page = polite.checked(polite.get(m["detail_url"]).decode("utf-8", "ignore"), m["detail_url"])
            except Exception as e:
                print(f"  {m['meeting_date']} session {m['meeting_id']}: could not load ({e!r})", flush=True)
                failed.append(m["meeting_id"])
                continue
            items = session_items(page)
            listed += len(items)
            new = [(fn, url) for fn, url in items if fn not in grid]
            print(f"  {m['meeting_date']} session {m['meeting_id']}: {len(items)} items, {len(new)} new", flush=True)
            if not items and m.get("items"):
                # The agenda had items but the page showed none: the page changed shape, or did not load.
                print(f"  ::warning::session {m['meeting_id']} lists no items, but its agenda has "
                      f"{len(m['items'])}", flush=True)
                failed.append(m["meeting_id"])
            for fn, url in new:
                try:
                    body = polite.get(url).decode("utf-8", "ignore")
                except Exception as e:
                    print(f"    {fn}: detail page did not load ({e!r})", flush=True)
                    failed.append(fn)
                    continue
                rec = HD.parse_detail(body, fn, url)
                rec["fetched"] = HD.now_utc()
                if rec.get("file_number_shown") != fn:
                    print(f"    {fn}: detail page shows {rec.get('file_number_shown')!r}; skipped", flush=True)
                    failed.append(fn)
                    continue
                row = grid_row(rec, url)
                grid[fn] = overrides[fn] = row
                details.write(json.dumps(rec) + "\n")
                details.flush()
                added.append(fn)
                print(f"    + {fn} {row['type']}: {row['title'][:80]}", flush=True)
    save_overrides(overrides)
    print(f"{listed} items listed, {len(added)} added to the grid"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    # A session page that would not load, or a new item that could not be read, would leave a
    # hole the next run fills; it should still show red so someone looks.
    return 1 if failed else 0


def sync_status(details_path: str = DETAILS) -> int:
    grid = load_grid()
    overrides = load_overrides()
    latest = {}
    for line in open(details_path):
        try:
            d = json.loads(line)
        except Exception:
            continue
        latest[d["file_number"]] = d  # the last record wins, as in build_db.py
    changed = []
    for fn, d in latest.items():
        g = grid.get(fn)
        if g is None or d.get("error") or "status" not in d or d.get("file_number_shown") != fn:
            continue
        if not d["status"]:
            continue  # an empty label is a page that did not render, not a status
        new = {"status": d["status"], "final_action": d.get("final_action", "")}
        if all(g.get(k, "") == v for k, v in new.items()):
            continue
        row = {**g, **new}
        overrides[fn] = grid[fn] = row
        changed.append(f"{fn}: {g.get('status')} -> {new['status']}")
    save_overrides(overrides)
    print(f"{len(changed)} grid row(s) brought up to date from detail pages")
    for c in changed[:50]:
        print("  " + c)
    return 0


def _option(argv: list[str], name: str) -> str | None:
    if name not in argv:
        return None
    i = argv.index(name)
    if i + 1 >= len(argv) or not re.match(r"^\d{4}-\d{2}-\d{2}$", argv[i + 1]):
        raise SystemExit(f"{name} needs a date, YYYY-MM-DD")
    return argv[i + 1]


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("discover", "sync-status"):
        print("usage: harvest_sessions.py discover [--since YYYY-MM-DD] [--until YYYY-MM-DD] | sync-status",
              file=sys.stderr)
        return 2
    if not os.path.isdir(GRID):
        print("harvest_sessions.py: no grid/; restore the weekly scrape first", file=sys.stderr)
        return 1
    if argv[0] == "discover":
        return discover(_option(argv, "--since"), _option(argv, "--until"))
    return sync_status()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
