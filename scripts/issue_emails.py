#!/usr/bin/env python3
"""Write this week's email for each issue people follow, as Buttondown drafts. It never sends anything.

    python scripts/issue_emails.py --preview out/     # write the emails as files; needs no key
    python scripts/issue_emails.py                    # create the drafts; needs BUTTONDOWN_API_KEY

It reads the published alert feed (/alerts/events.json). An issue gets a draft only if something new happened on it and
its tag exists in Buttondown, which means someone has followed it. A person reads each draft and sends it.

Buttondown sends an email at once unless its status is "draft", and sends to the whole list unless it has a filter.
`draft_for` sets both every time, and `check_created` stops the run if Buttondown stored anything else.

Each draft's metadata lists the events in it, so an event is never written up twice, a second run adds nothing, and a
missed week is picked up by the next one.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://data.cpuf.org/council"
API = "https://api.buttondown.com/v1"
API_VERSION = "2026-11-10"
LOOKBACK = 14   # days back an event may have been first seen: two weeks, so one missed run loses nothing
HISTORY = 45    # days of earlier drafts to read for events already written up
MAX_BILLS = 25
# The newer subjects, as in CPUF_FLAGS in site/src/lib/alerts.ts (tests/test_issue_emails.py compares them).
FLAGS = {"short_term_rentals": "Short-term rentals", "data_centers": "Data centers", "ai": "Artificial intelligence", "broadband": "Broadband"}


def issues() -> dict[str, str]:
    with open(ROOT / "taxonomy" / "cpuf_issues.csv", newline="", encoding="utf-8") as fh:
        return {r["issue_id"]: r["name"] for r in csv.DictReader(fh)} | FLAGS


def tag_name(name: str) -> str:
    """The tag the issue page's form adds: issueTag in site/src/lib/issues.ts."""
    return f"Council issue: {name}"


def when(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def problem(feed: dict, now: datetime) -> str:
    """Why the feed shouldn't be written up, or "". A stopped feed looks the same as a quiet week."""
    if feed.get("format") != "cpuf-alerts/1" or not isinstance(feed.get("events"), list):
        return "the alert feed isn't in the format this script reads"
    if not feed.get("stale_after"):
        return "the alert feed doesn't say when the record was last checked"
    if when(feed["stale_after"]) < now:
        return f"the alert feed has been out of date since {feed['stale_after']}"
    return ""


def is_agenda(e: dict) -> bool:
    return bool(re.search(r" agenda( on |$)", e["title"]))


def fresh(events: list[dict], issue: str, now: datetime, done: set[str]) -> list[dict]:
    """New events on an issue. Agendas for days already past are left out: they are no use as notice."""
    today = now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    return [e for e in events if issue in e["topics"] and not e["baseline"] and e["seen"] and e["id"] not in done
            and when(e["seen"]) >= now - timedelta(days=LOOKBACK) and not (is_agenda(e) and e["date"] < today)]


def plain(s: str) -> str:
    """Record text made safe for Markdown and for Buttondown's {{ templates }}."""
    s = re.sub(r"\s+", " ", s).strip().replace("{", "(").replace("}", ")")
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_\[\]])", r"\\\1", s)


def short(s: str, n: int = 220) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def day(s: str) -> str:
    d = date.fromisoformat(s)
    return f"{d:%b} {d.day}"


def step(e: dict, label: str) -> str:
    """The event without the bill's name, which is already the heading: "Signed by the Mayor (Dec 14)"."""
    t = e["title"].replace(f" for {label}", "")
    t = t[len(label) + 1:] if t.startswith(label + " ") else t
    dated = re.search(r" on [A-Z][a-z]{2,8}\.? \d", t)
    return plain(t[:1].upper() + t[1:]) + ("" if dated else f" ({day(e['date'])})")


def compose(issue: str, name: str, events: list[dict]) -> tuple[str, str]:
    """The subject and Markdown body."""
    by_bill: dict[str, list[dict]] = {}
    for e in events:
        by_bill.setdefault(e["url"], []).append(e)
    groups = sorted(by_bill.values(), key=lambda g: (-max(e["weight"] for e in g), g[0]["url"]))
    up = [g for g in groups if any(is_agenda(e) for e in g)]
    rest = [g for g in groups if g not in up]
    out = [f"What's new in Philadelphia City Council on {name.lower() if name != 'Artificial intelligence' else 'artificial intelligence'}."]
    left = MAX_BILLS
    for heading, part in (("Coming up", up), ("What happened", rest)):
        if part[:left]:
            out.append(f"## {heading}")
        for g in part[:left]:
            m = re.search(r"(Bill|Resolution) [0-9A-Za-z-]+", g[0]["title"])
            label = m.group(0) if m else "Bill"
            out.append(f"**[{label}]({g[0]['url']})**: {plain(short(g[0]['summary']))}")
            out.append("\n".join(f"- {step(e, label)}" for e in sorted(g, key=lambda e: (e["date"], e["weight"]))))
        left = max(0, left - len(part))
    if len(groups) > MAX_BILLS:
        out.append(f"And {len(groups) - MAX_BILLS} more on [the issue page]({SITE}/issues/{issue}/).")
    out.append("---")
    out.append(f"You follow {plain(name)} in the [Philadelphia City Council record]({SITE}/issues/{issue}/), from the Center for "
               f"Philadelphia's Urban Future. A computer matches bills to issues. [Tell us if one is wrong]({SITE}/flag/).")
    n = len(groups)
    return f"{name}: {n} Council {'bill' if n == 1 else 'bills'} with news", "\n\n".join(out) + "\n"


def draft_for(issue: str, name: str, events: list[dict], tag_id: str) -> dict:
    if not tag_id:
        raise ValueError("no tag: this draft would go to the whole list")
    subject, body = compose(issue, name, events)
    return {
        "subject": subject,
        "body": "<!-- buttondown-editor-mode: plaintext -->\n" + body,
        "status": "draft",
        "archival_mode": "disabled",
        "filters": {"filters": [{"field": "subscriber.tags", "operator": "contains", "value": tag_id}], "groups": [], "predicate": "and"},
        "metadata": {"cpuf_issue": issue, "cpuf_events": [e["id"] for e in events]},
    }


def check_created(sent: dict, got: dict) -> None:
    """Stop the run if Buttondown stored anything but a draft for one tag."""
    leaf = [(f.get("field"), f.get("operator")) for f in (got.get("filters") or {}).get("filters", [])]
    if got.get("status") != "draft" or leaf != [("subscriber.tags", "contains")]:
        raise SystemExit(f"STOP: Buttondown did not store \"{sent['subject']}\" as a draft for one tag. Check it in Buttondown now.")


def call(method: str, url: str, key: str, data: dict | None = None) -> dict:
    # Never retried: a repeated create could make a second draft.
    req = urllib.request.Request(url, method=method, data=json.dumps(data).encode() if data is not None else None, headers={
        "Authorization": f"Token {key}", "X-API-Version": API_VERSION, "Content-Type": "application/json", "User-Agent": "cpuf-issue-emails"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Buttondown refused {method} {urllib.parse.urlsplit(url).path}: {e.code} {e.read().decode(errors='replace')[:300]}")


def pages(path: str, key: str, call=call, **params) -> list[dict]:
    out: list[dict] = []
    for page in range(1, 101):
        got = call("GET", f"{API}/{path}?{urllib.parse.urlencode({**params, 'page': page})}", key)
        out += got["results"]
        if not got["results"] or len(out) >= got["count"]:
            return out
    raise SystemExit(f"Buttondown has more {path} than expected")


def run(feed: dict, now: datetime, key: str, call=call) -> list[str]:
    """Create the drafts and return their subjects."""
    tags = {t["name"].strip().lower(): t["id"] for t in pages("tags", key, call)}
    since = (now - timedelta(days=HISTORY)).date().isoformat()
    done: dict[str, set[str]] = {}
    for m in pages("emails", key, call, creation_date__start=since, excluded_fields="body"):
        meta = m.get("metadata") or {}
        if meta.get("cpuf_issue"):
            done.setdefault(meta["cpuf_issue"], set()).update(meta.get("cpuf_events") or [])
    made = []
    for issue, name in issues().items():
        tag_id = tags.get(tag_name(name).lower())
        events = fresh(feed["events"], issue, now, done.get(issue, set()))
        if not tag_id or not events:
            print(f"{name}: no draft ({'nothing new' if tag_id else 'nobody follows it by email yet'})")
            continue
        draft = draft_for(issue, name, events, tag_id)
        check_created(draft, call("POST", f"{API}/emails", key, draft))
        made.append(draft["subject"])
        print(f"{name}: draft created, {len(events)} events")
    return made


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--preview", metavar="DIR", help="write the emails here instead of to Buttondown")
    p.add_argument("--feed", help="read the feed from this file instead of the site")
    a = p.parse_args()
    key = os.environ.get("BUTTONDOWN_API_KEY", "")
    if not a.preview and not key:
        print("Issue emails aren't set up: BUTTONDOWN_API_KEY is not set. Nothing was done.")
        return
    if a.feed:
        feed = json.loads(Path(a.feed).read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request(f"{SITE}/alerts/events.json", headers={"User-Agent": "cpuf-issue-emails", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=60) as r:
            feed = json.load(r)
    now = datetime.now(timezone.utc)
    if why := problem(feed, now):
        sys.exit(f"No drafts written: {why}.")
    if a.preview:
        out = Path(a.preview)
        out.mkdir(parents=True, exist_ok=True)
        for issue, name in issues().items():
            if events := fresh(feed["events"], issue, now, set()):
                subject, body = compose(issue, name, events)
                (out / f"{issue}.md").write_text(f"Subject: {subject}\n\n{body}", encoding="utf-8")
                print(f"{out / issue}.md: {subject}")
        return
    made = run(feed, now, key)
    lines = [f"{len(made)} drafts are waiting in Buttondown. Nothing has been sent."] + [f"- {s}" for s in made]
    print("\n".join(lines))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
