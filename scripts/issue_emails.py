#!/usr/bin/env python3
"""Write the weekly City Council email as one Buttondown draft. It never sends anything.

    python scripts/issue_emails.py --preview out/     # write it as files; needs no key
    python scripts/issue_emails.py                    # create the draft; needs BUTTONDOWN_API_KEY

There is one email. It holds a section for each issue with news, and Buttondown shows each reader only the sections for
issues they follow (their tags). It goes only to people who follow an issue with news that week. A person adds the
opening lines and any news links, reads it and sends it.

It reads the published alert feed (/alerts/events.json). Buttondown sends an email at once unless its status is
"draft", and sends to the whole list unless it has a filter. `draft_for` sets both every time, and `check_created` stops
the run if Buttondown stored anything else.

Each draft's metadata lists the events in it. An event in an email that was sent is never written up again; one in a
draft nobody sent goes into the next draft.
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
LOOKBACK = 14   # days back an event may have been first seen: two weeks, so one missed week loses nothing
HISTORY = 45    # days of earlier emails to read for events already sent
GAP = 5         # days that must pass before another draft: this is a weekly email
MAX_BILLS = 6   # per issue, before "and more"; zoning map changes don't count
UNSENT = {"draft", "deleted", "errored"}
# The newer subjects, as in CPUF_FLAGS in site/src/lib/alerts.ts (tests/test_issue_emails.py compares them).
FLAGS = {"short_term_rentals": "Short-term rentals", "data_centers": "Data centers", "ai": "Artificial intelligence", "broadband": "Broadband"}


def issues() -> dict[str, str]:
    with open(ROOT / "taxonomy" / "cpuf_issues.csv", newline="", encoding="utf-8") as fh:
        return {r["issue_id"]: r["name"] for r in csv.DictReader(fh)} | FLAGS


def tag_name(name: str) -> str:
    """The tag the issue page's form adds: issueTag in site/src/lib/issues.ts."""
    return f"Council issue: {name.replace('&', 'and')}"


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


def fresh(events: list[dict], now: datetime, done: set[str]) -> list[dict]:
    """New events. Agendas for days already past are left out: they are no use as notice."""
    today = now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    return [e for e in events if not e["baseline"] and e["seen"] and e["id"] not in done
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


MAP = re.compile(r"(to amend|amending) the philadelphia zoning maps? by changing the zoning designations", re.I)
DONE = {"signed": "became law", "passed": "passed Council", "vetoed": "vetoed by the Mayor", "agenda_posted": "on a coming agenda",
        "hearing_scheduled": "set for a hearing", "out_of_committee": "out of committee", "introduced": "introduced"}


def label_of(e: dict) -> str:
    m = re.search(r"(Bill|Resolution) [0-9A-Za-z-]+", e["title"])
    return m.group(0) if m else "Bill"


def link(e: dict) -> str:
    """The bill's page. The feed can carry the site's older address, which redirects."""
    return f"{SITE}/bills/{e['url'].rstrip('/').rsplit('/', 1)[1]}/"


def has(name: str) -> str:
    return f"'{tag_name(name)}' in subscriber.tags"


def about(summary: str) -> str:
    """The bill's own title without the legal wrapping: which code section it amends, and "under certain terms"."""
    s = re.sub(r"\s+", " ", summary).strip()
    s = re.sub(r"[,;]? *(all )?under certain terms and conditions\.?$", ".", s, flags=re.I)
    m = re.match(r"Amending (?:Section|Chapter|Title)s? [^“”]{1,40} of The Philadelphia Code, entitled “([^”]+)”[,.]? *(?:by )?(.+)", s)
    return short(f"“{m.group(1).rstrip(' ,.')}”: {m.group(2)}" if m else s)


def bill_text(g: list[dict]) -> str:
    label = label_of(g[0])
    steps = "; ".join(step(e, label) for e in sorted(g, key=lambda e: (e["date"], e["weight"])))
    return f"**[{label}]({link(g[0])})** · {steps}\n\n{plain(about(g[0]['summary']))}"


def map_lines(maps: list[list[dict]]) -> str:
    """Zoning map changes, one line for each way they moved: "9 zoning map changes became law: 260686, …"."""
    by: dict[str, list[list[dict]]] = {}
    for g in maps:
        by.setdefault(max(g, key=lambda e: (e["weight"], e["date"]))["kind"], []).append(g)
    out = []
    for kind, words in DONE.items():
        if gs := by.get(kind):
            nums = ", ".join(f"[{label_of(g[0]).split(' ')[1]}]({link(g[0])})" for g in gs)
            out.append(f"- {len(gs)} zoning map change{'' if len(gs) == 1 else 's'} {words}: {nums}")
    return "\n".join(out)


def section(issue: str, name: str, groups: list[list[dict]], names: dict[str, str], home: dict[str, str]) -> str:
    """One issue's part of the email, shown only to its followers. A bill on two issues is written out under the first;
    a reader who follows both gets a pointer under the second."""
    groups = sorted(groups, key=lambda g: (not any(is_agenda(e) for e in g), -max(e["weight"] for e in g), g[0]["url"]))
    maps = [g for g in groups if MAP.match(g[0]["summary"])]
    bills = [g for g in groups if g not in maps]
    out = [f"## {plain(name)}"]
    for g in bills[:MAX_BILLS]:
        first = home[g[0]["url"]]
        if first == issue:
            out.append(bill_text(g))
        else:
            label = label_of(g[0])
            out += [f"{{% if {has(names[first])} %}}", f"[{label}]({link(g[0])}) is also on this issue. See {plain(names[first])}.",
                    "{% else %}", bill_text(g), "{% endif %}"]
    if len(bills) > MAX_BILLS:
        out.append(f"And {len(bills) - MAX_BILLS} more on [the issue page]({SITE}/issues/{issue}/).")
    if maps:
        out.append(map_lines(maps))
    return "\n\n".join([f"{{% if {has(name)} %}}", *out, "{% endif %}"])


# A template comment shows in the draft but never in the email, so a forgotten one does no harm.
TOP = "{# Write two or three lines here on what mattered this week. #}"
NEWS = "{# Paste this week's news links here, under a \"## In the news\" heading. #}"


def compose(events: list[dict], now: datetime) -> tuple[str, str, list[str]]:
    """The subject, the Markdown body and the issues in it."""
    names = issues()
    by: dict[str, dict[str, list[dict]]] = {i: {} for i in names}
    home: dict[str, str] = {}
    for e in events:
        for t in (i for i in names if i in e["topics"]):
            by[t].setdefault(e["url"], []).append(e)
            home.setdefault(e["url"], t)
    on = [i for i in names if by[i]]
    local = now.astimezone(ZoneInfo("America/New_York"))
    foot = (f"You follow these issues in the [Philadelphia City Council record]({SITE}/issues/), from the Center for Philadelphia's "
            f"Urban Future. A computer matches bills to issues. [Tell us if one is wrong]({SITE}/flag/).")
    body = [TOP, NEWS, *(section(i, names[i], list(by[i].values()), names, home) for i in on), "---", foot]
    return f"Your City Council update, {local:%B} {local.day}", "\n\n".join(body) + "\n", on


def draft_for(events: list[dict], now: datetime, tags: dict[str, str]) -> dict | None:
    """The draft, or None if nobody follows an issue with news. `tags` is Buttondown's tag ids by lowercase name."""
    subject, body, on = compose(events, now)
    names = issues()
    ids = [tags[t] for i in on if (t := tag_name(names[i]).lower()) in tags]
    if not ids:
        return None
    return {
        "subject": subject,
        "body": "<!-- buttondown-editor-mode: plaintext -->\n" + body,
        "status": "draft",
        "archival_mode": "disabled",
        "filters": {"filters": [{"field": "subscriber.tags", "operator": "contains", "value": i} for i in ids], "groups": [], "predicate": "or"},
        "metadata": {"cpuf_weekly": now.date().isoformat(), "cpuf_events": [e["id"] for e in events]},
    }


def check_created(sent: dict, got: dict) -> None:
    """Stop the run if Buttondown stored anything but a draft for exactly these followers."""
    leaves = lambda d: sorted((f["field"], f["operator"], f["value"]) for f in (d.get("filters") or {}).get("filters", []))  # noqa: E731
    if got.get("status") != "draft" or not leaves(got) or leaves(got) != leaves(sent):
        raise SystemExit(f"STOP: Buttondown did not store \"{sent['subject']}\" as a draft for only its followers. Check it in Buttondown now.")


def reader_view(body: str, follows: set[str]) -> str:
    """The body as Buttondown shows it to someone with these tags: our if/else/endif and comments only."""
    out, shown = [], [True]
    for part in re.split(r"(\{%.*?%\}|\{#.*?#\})", body):
        if m := re.fullmatch(r"\{% if '(.*)' in subscriber\.tags %\}", part):
            shown.append(m.group(1) in follows)
        elif part == "{% else %}":
            shown[-1] = not shown[-1]
        elif part == "{% endif %}":
            shown.pop()
        elif all(shown) and not part.startswith("{#"):
            out.append(part)
    return re.sub(r"\n{3,}", "\n\n", "".join(out)).strip() + "\n"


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


def run(feed: dict, now: datetime, key: str, call=call) -> str:
    """Create the draft if there is something to say, and return what happened."""
    since = (now - timedelta(days=HISTORY)).date().isoformat()
    past = [m for m in pages("emails", key, call, creation_date__start=since, excluded_fields="body") if (m.get("metadata") or {}).get("cpuf_weekly")]
    recent = (now - timedelta(days=GAP)).date().isoformat()
    if any(m["metadata"]["cpuf_weekly"] > recent and m.get("status") != "deleted" for m in past):
        return "This week's email was already written. Nothing was done."
    done = {i for m in past if m.get("status") not in UNSENT for i in m["metadata"].get("cpuf_events") or []}
    events = fresh(feed["events"], now, done)
    if not events:
        return "Nothing new this week. No draft was written."
    draft = draft_for(events, now, {t["name"].strip().lower(): t["id"] for t in pages("tags", key, call)})
    if not draft:
        return "Nobody follows an issue with news by email yet. No draft was written."
    check_created(draft, call("POST", f"{API}/emails", key, draft))
    old = [m["subject"] for m in past if m.get("status") == "draft"]
    return (f"\"{draft['subject']}\" is waiting in Buttondown for a person to read and send. Nothing has been sent."
            + (f" Delete these older drafts, which it replaces: {'; '.join(old)}." if old else ""))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--preview", metavar="DIR", help="write the draft, and what followers of each issue would see, here")
    p.add_argument("--feed", help="read the feed from this file instead of the site")
    p.add_argument("--as-of", metavar="YYYY-MM-DD", help="with --preview: write it as if on this day")
    a = p.parse_args()
    key = os.environ.get("BUTTONDOWN_API_KEY", "")
    if not a.preview and not key:
        print("The weekly email isn't set up: BUTTONDOWN_API_KEY is not set. Nothing was done.")
        return
    if a.feed:
        feed = json.loads(Path(a.feed).read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request(f"{SITE}/alerts/events.json", headers={"User-Agent": "cpuf-issue-emails", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=60) as r:
            feed = json.load(r)
    now = datetime.now(timezone.utc)
    if a.preview and a.as_of:
        now = when(f"{a.as_of}T18:00:00Z")
        feed["events"] = [e for e in feed["events"] if e["seen"] and when(e["seen"]) <= now]
    if why := problem(feed, now):
        sys.exit(f"No draft written: {why}.")
    if a.preview:
        out = Path(a.preview)
        out.mkdir(parents=True, exist_ok=True)
        events = fresh(feed["events"], now, set())
        if not events:
            print("Nothing new this week.")
            return
        subject, body, on = compose(events, now)
        names = issues()
        views = {"draft": body} | {i: reader_view(body, {tag_name(names[i])}) for i in on} | {"everything": reader_view(body, {tag_name(n) for n in names.values()})}
        for view, text in views.items():
            (out / f"{view}.md").write_text(f"Subject: {subject}\n\n{text}", encoding="utf-8")
        print(f"Wrote {', '.join(views)} to {out}")
        return
    said = run(feed, now, key)
    print(said)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(said + "\n")


if __name__ == "__main__":
    main()
