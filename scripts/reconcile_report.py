#!/usr/bin/env python3
"""Put the verdicts of scripts/reconcile.py where a person will see them.

    python scripts/reconcile.py --json verdicts.json
    python scripts/reconcile_report.py verdicts.json            # print the report (CI adds it to the job summary)
    python scripts/reconcile_report.py verdicts.json --issue    # and keep one GitHub issue in step with it

While there are exceptions that are not in the baseline, one open issue labelled `reconcile` lists them. It gets
a comment only when a row appears that it has not listed, and is closed when none are left. It uses `gh`, which
reads GH_TOKEN and GH_REPO.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

LABEL = "reconcile"
TITLE = "Reconcile: exceptions not in the baseline"
SHOWN = 100
MARKER = re.compile(r"<!-- reconcile-rows: ([0-9a-f ]*) -->")


def row_id(row: dict) -> str:
    return hashlib.sha256("|".join((row["check"], row["key"], row["detail"])).encode()).hexdigest()[:8]


def new_rows(verdicts: list[dict]) -> list[dict]:
    return [r for v in verdicts for r in v["new"]]


def report(verdicts: list[dict]) -> str:
    lines = ["| Check | Checked | Exceptions | Not in baseline | Gone from baseline |", "|---|---:|---:|---:|---:|"]
    lines += [f"| {v['check']} | {v['rows']:,} | {v['exceptions']:,} | {len(v['new']):,} | {len(v['gone']):,} |"
              for v in verdicts]
    rows = new_rows(verdicts)
    if rows:
        lines += ["", "Not in the baseline:", "", "```"]
        lines += [f"{r['check']}  {r['key']}  {r['detail']}" for r in rows[:SHOWN]]
        if len(rows) > SHOWN:
            lines.append(f"... {len(rows) - SHOWN} more")
        lines.append("```")
    return "\n".join(lines) + "\n"


def issue_body(verdicts: list[dict], run_url: str) -> str:
    ids = sorted(row_id(r) for r in new_rows(verdicts))
    # GitHub caps an issue body at 65,536 characters; past 5,000 rows the ids are cut and a repeat may comment again.
    return (report(verdicts)
            + "\nRun `python scripts/reconcile.py` for the full list. Once a row is explained or fixed, fix the data, "
              "or accept it with `--update-baseline` in a pull request.\n"
            + (f"\nLast changed by {run_url}\n" if run_url else "")
            + f"\n<!-- reconcile-rows: {' '.join(ids[:5000])} -->\n")


def decide(verdicts: list[dict], old_body: str | None) -> str | None:
    """What to do with the issue: None (nothing), "open", "comment", "edit" (no notification) or "close".
    `old_body` is the open issue's body, or None when there is no open issue."""
    rows = new_rows(verdicts)
    if old_body is None:
        return "open" if rows else None
    if not rows:
        return "close"
    m = MARKER.search(old_body)
    listed = set(m[1].split()) if m else set()
    now = {row_id(r) for r in rows}
    if now - listed:
        return "comment"
    return "edit" if listed - now else None


def gh(*args: str, stdin: str | None = None) -> str:
    return subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, check=True).stdout


def sync_issue(verdicts: list[dict], run_url: str, assignee: str) -> None:
    found = json.loads(gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number,body"))
    issue = found[0] if found else None
    action = decide(verdicts, issue["body"] if issue else None)
    if action is None:
        return
    if action == "open":
        subprocess.run(["gh", "label", "create", LABEL, "--description", "Cross-check exceptions"],
                       capture_output=True)  # already there after the first time
        url = gh("issue", "create", "--title", TITLE, "--label", LABEL, "--body-file", "-",
                 stdin=issue_body(verdicts, run_url)).strip()
        # An assignee is notified. Separate, so an account that cannot be assigned does not lose the issue.
        if assignee and subprocess.run(["gh", "issue", "edit", url, "--add-assignee", assignee],
                                       capture_output=True).returncode:
            print(f"::warning::could not assign {url} to {assignee}")
        print(f"opened {url}")
        return
    number = str(issue["number"])
    if action == "close":
        gh("issue", "close", number, "--comment", f"No exceptions outside the baseline now. {run_url}".strip())
    else:
        gh("issue", "edit", number, "--body-file", "-", stdin=issue_body(verdicts, run_url))
        if action == "comment":
            gh("issue", "comment", number, "--body",
               f"New rows since this issue was last updated; {len(new_rows(verdicts))} are now outside the baseline, "
               f"listed above. {run_url}".strip())
    print(f"{action}: issue #{number}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("verdicts")
    ap.add_argument("--issue", action="store_true")
    args = ap.parse_args()
    with open(args.verdicts, encoding="utf-8") as fh:
        verdicts = json.load(fh)
    print(report(verdicts))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(report(verdicts))
    if args.issue:
        sync_issue(verdicts, os.environ.get("RUN_URL", ""), os.environ.get("ASSIGNEE", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
