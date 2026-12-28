#!/usr/bin/env python3
"""Tell a person when a site's alert feeds stop updating.

    python scripts/feed_alarm.py pa-legislature            # say what is wrong, if anything
    python scripts/feed_alarm.py pa-legislature --issue    # and open or close a GitHub issue to match

It reads the published feeds, not the repository, so it notices whatever the cause: a source that blocks us, a job
that stopped running, a site that stopped building. The Council repository watches the Pennsylvania site and the
Pennsylvania repository watches the Council site, so that one can report the other when all its jobs have stopped.
The file is the same in both.

While something is wrong, one open issue labelled `feed-alarm` says what. It gets a comment only when a new kind of
problem appears, and is closed when the feeds are current again. It uses `gh`, which reads GH_TOKEN and GH_REPO.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

SITES = {"council": "City Council", "pa-legislature": "Pennsylvania General Assembly"}
FEEDS = ("events.json", "all.json", "votes.json")
LABEL = "feed-alarm"
TRIES, WAIT = 4, 120  # a failed read is tried again for six minutes, so a blip is not an alarm
MARKER = re.compile(r"<!-- feed-alarm: ([a-z_ ]*) -->")


def fetch(url: str) -> dict:
    """The feed at url, which must be a JSON object."""
    req = urllib.request.Request(url, headers={"User-Agent": "cpuf-feed-alarm", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as r:
        feed = json.load(r)
    if not isinstance(feed, dict):
        raise ValueError("not a feed")
    return feed


def read(url: str, get=fetch, sleep=time.sleep) -> dict | None:
    for n in range(TRIES):
        if n:
            sleep(WAIT)
        try:
            return get(url)
        except (OSError, ValueError) as e:
            print(f"{url}: {e}")
    return None


def parse(value) -> datetime | None:
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return t if t.tzinfo else None


def day(value) -> str:
    t = parse(value)
    return f"{t:%b} {t.day}, {t:%Y, %H:%M} UTC" if t else "unknown"


def problems(name: str, feed: dict | None, now: datetime) -> list[tuple[str, str]]:
    """(kind, sentence) for each thing wrong with one feed."""
    if feed is None:
        return [("unreadable", f"`{name}` could not be read.")]
    stale = parse(feed.get("stale_after"))
    if stale is None:
        return [("unknown", f"`{name}` does not say when its sources were last checked.")]
    if now < stale:
        return []
    sources = feed.get("sources") or {}
    # ISO times in one format sort as text. A source with no time comes first.
    late = "; ".join(f"{s.replace('_', ' ')}: {day(t)}" for s, t in sorted(sources.items(), key=lambda x: x[1] or ""))
    return [("stale", f"`{name}` has been out of date since {day(feed['stale_after'])}. Last successful checks: "
                      f"{late or 'unknown'}. The site was last built {day(feed.get('generated_at'))}.")]


def check(site: str, now: datetime, get=fetch, sleep=time.sleep) -> list[tuple[str, str]]:
    found = []
    for name in FEEDS:
        found += problems(name, read(f"https://data.cpuf.org/{site}/alerts/{name}", get, sleep), now)
    return found


def issue_body(site: str, found: list[tuple[str, str]], run_url: str) -> str:
    kinds = " ".join(sorted({k for k, _ in found}))
    return "\n".join([
        f"The {SITES[site]} alert feeds may have stopped updating. Until this is fixed, nobody should read them as "
        "\"nothing new\".", "",
        *[f"- {text}" for _, text in found], "",
        f"**Where to look:** the [recent runs](https://github.com/phila-urban-future/{site}/actions) of that site's "
        "collection jobs and its `site` job. A red run says what failed. No recent runs means the schedule has stopped.",
        "", "This closes by itself when the feeds are current again.",
        *(["", f"Found by {run_url}"] if run_url else []), "", f"<!-- feed-alarm: {kinds} -->", ""])


def decide(found: list[tuple[str, str]], old_body: str | None) -> str | None:
    """What to do with the issue: None (nothing), "open", "comment" or "close". `old_body` is the open issue's body,
    or None when there is no open issue."""
    if old_body is None:
        return "open" if found else None
    if not found:
        return "close"
    m = MARKER.search(old_body)
    return "comment" if {k for k, _ in found} - set(m[1].split() if m else ()) else None


def gh(*args: str, stdin: str | None = None) -> str:
    return subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, check=True).stdout


def open_issue(title: str, body: str, assignee: str) -> str:
    subprocess.run(["gh", "label", "create", LABEL, "--description", "The alert feeds stopped updating"],
                   capture_output=True)  # already there after the first time
    url = gh("issue", "create", "--title", title, "--label", LABEL, "--body-file", "-", stdin=body).strip()
    # An assignee is notified. Separate, so an account that cannot be assigned does not lose the issue.
    if assignee and subprocess.run(["gh", "issue", "edit", url, "--add-assignee", assignee],
                                   capture_output=True).returncode:
        print(f"::warning::could not assign {url} to {assignee}")
    print(f"opened {url}")
    return url


def sync_issue(site: str, found: list[tuple[str, str]], run_url: str, assignee: str) -> None:
    issues = json.loads(gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number,body"))
    issue = issues[0] if issues else None
    action = decide(found, issue["body"] if issue else None)
    if action == "open":
        open_issue(f"{SITES[site]} alert feeds have stopped updating", issue_body(site, found, run_url), assignee)
    elif action == "close":
        gh("issue", "close", str(issue["number"]), "--comment", f"The feeds are current again. {run_url}".strip())
    elif action == "comment":
        gh("issue", "edit", str(issue["number"]), "--body-file", "-", stdin=issue_body(site, found, run_url))
        gh("issue", "comment", str(issue["number"]), "--body",
           f"There is a new problem, listed above. {run_url}".strip())
    print(f"issue: {action or 'no change'}")


def test_issue(site: str, run_url: str, assignee: str) -> None:
    """Open an issue as a real alarm would, then close it, to see that the notice reaches someone."""
    url = open_issue(f"Test: {SITES[site]} feed alarm",
                     f"This is a test. Nothing is wrong.\n\nA real alarm arrives the same way. {run_url}\n", assignee)
    gh("issue", "close", url, "--comment", "Test finished.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("site", choices=sorted(SITES))
    ap.add_argument("--issue", action="store_true", help="open, update or close the GitHub issue")
    ap.add_argument("--test", action="store_true", help="only open and close a test issue")
    args = ap.parse_args()
    run_url, assignee = os.environ.get("RUN_URL", ""), os.environ.get("ASSIGNEE", "")
    if args.test:
        test_issue(args.site, run_url, assignee)
        return 0
    found = check(args.site, datetime.now(timezone.utc))
    report = "\n".join(f"- {t}" for _, t in found) or f"The {SITES[args.site]} feeds are current."
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(report + "\n")
    if args.issue:
        sync_issue(args.site, found, run_url, assignee)
    return 0


if __name__ == "__main__":
    sys.exit(main())
