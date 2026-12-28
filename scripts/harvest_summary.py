"""The weekly harvest's job summary: what each fetch stage read, what it left, and whether a person should look.

    python scripts/harvest_summary.py --since 2026-12-21T09:00:00Z      # Markdown summary; exit 1 if it needs a person
    python scripts/harvest_summary.py --since 2026-12-21T09:00:00Z --line   # one line, for the release notes

Reads harvest_status/<stage>.json (collect/harvest_details.py, rollcalls.py, harvest_text.py write them), the plan
(refetch.json) and details.jsonl, where it counts the records fetched since --since (the job's start), over every
pass of the detail stage. In Actions the summary is appended to $GITHUB_STEP_SUMMARY and the verdict is printed as an
annotation.

A stage that stopped at its deadline leaves the rest for the next run, which picks it up. Left behind:
  * only rotation (pages re-read for staleness, not because anything says they moved), or bill text: a warning, and
    the run stays green;
  * new, live, changed or agenda items, or roll calls: the published data may be behind on items that moved, so the
    run ends red (exit 1) after it has saved and published what passed the checks, and the failed-run watcher
    reports it.

Pages that failed: more than polite.too_many_failed allows, and the run ends red. The daily refresh runs this with --name
before it builds, so a blocked day publishes nothing; the weekly harvest runs it last, after publishing what it read.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "collect"))
import polite  # noqa: E402

STATUS_DIR = "harvest_status"
DETAILS = "details.jsonl"
PLAN = "refetch.json"


def load(path: str) -> dict | None:
    try:
        with open(path) as fh:
            return json.load(fh)
    except (FileNotFoundError, ValueError):
        return None


def fetched_since(since: str, path: str = DETAILS) -> int:
    n = 0
    try:
        with open(path) as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not rec.get("error") and rec.get("fetched", "") >= since:
                    n += 1
    except FileNotFoundError:
        pass
    return n


def verdict(status: dict[str, dict | None]) -> tuple[str, str]:
    """('complete' | 'partial' | 'behind' | 'failed', one line)."""
    failed = {k: s for k in ("details", "rollcalls") if (s := status.get(k))
              and polite.too_many_failed(s.get("errors", 0), s.get("to_fetch", 0))}
    if failed:
        return "failed", ("could not read much of Legistar (" + ", ".join(
            f"{k}: {s['errors']} of {s['to_fetch']} pages failed" for k, s in failed.items()) + ")")
    left = {k: s.get("remaining", 0) for k, s in status.items() if s}
    behind = {k: s.get("remaining_priority", 0) for k, s in status.items() if s and s.get("remaining_priority")}
    if behind:
        return "behind", ("stopped at the deadline with items that may have moved still to fetch ("
                          + ", ".join(f"{k}: {n}" for k, n in behind.items()) + "); the next run continues")
    if any(left.values()):
        return "partial", ("stopped at the deadline with only background work left ("
                           + ", ".join(f"{k}: {n}" for k, n in left.items() if n) + "); the next run continues")
    return "complete", "every planned fetch done"


def main(argv: list[str]) -> int:
    since = argv[argv.index("--since") + 1] if "--since" in argv else ""
    name = argv[argv.index("--name") + 1] if "--name" in argv else "Weekly harvest"
    status = {k: load(os.path.join(STATUS_DIR, f"{k}.json")) for k in ("details", "rollcalls", "text")}
    kind, line = verdict(status)
    n = fetched_since(since) if since else None
    if "--line" in argv:
        print(f"Status: {kind}, {line}." + (f" Detail pages read this run: {n}." if n is not None else ""))
        return 0

    plan = load(PLAN) or {}
    out = [f"### {name}: {kind}", "", line, ""]
    if plan.get("counts"):
        c = plan["counts"]
        out += [f"Refetch plan (since the {plan.get('since')} scrape): {c['priority']} that may have moved, "
                f"{c['rotation']} oldest in rotation, {c['not_due']} not due, of {c['records']} records.", ""]
    out += ["| stage | to fetch | fetched | moved | errors | left | left that may have moved |",
            "|---|---|---|---|---|---|---|"]
    for k, s in status.items():
        if s is None:
            out.append(f"| {k} | not run | | | | | |")
            continue
        out.append(f"| {k} | {s.get('to_fetch', '')} | {s.get('fetched', '')} | {s.get('moved', '')} | "
                   f"{s.get('errors', '')} | {s.get('remaining', 0)} | {s.get('remaining_priority', 0)} |")
    if n is not None:
        out += ["", f"Detail pages read this run, over every pass: {n}."]
    text = "\n".join(out) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(text)
    if kind in ("behind", "failed"):
        print(f"::error::{name} {line}")
        return 1
    if kind == "partial":
        print(f"::warning::{name} {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
