"""When each source was last read without an error: build/source_checks.json, for the alert feeds.

    python scripts/source_checks.py [--out build/source_checks.json]

The collection jobs commit only when a record changes, so the records cannot tell a quiet week from a broken job.
GitHub's run history can. For each source this takes the start of the newest scheduled run on main that succeeded.
Hand-started runs are left out: they can be dry runs or cover other years.

The site build runs this. A source whose history cannot be read, or that has no such run, is null: the feeds then say
the check time is unknown, and the build goes on. Needs `gh` with a token that can read Actions.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

# Source -> the workflows that read it. Any one of them succeeding is a check.
SOURCES = {
    "bills": ["pending.yml", "harvest.yml"],
    "agendas": ["watch.yml"],
}


def successes(workflow: str) -> list[dict]:
    path = (f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/workflows/{workflow}/runs"
            "?branch=main&event=schedule&status=success&per_page=5")
    done = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or f"gh exited {done.returncode}")
    return json.loads(done.stdout)["workflow_runs"]


def last_check(workflows: list[str], runs=successes) -> str | None:
    """The newest start time over the workflows, or None. One unreadable workflow does not hide another's success."""
    times = []
    for w in workflows:
        try:
            times += [r["run_started_at"] for r in runs(w)]
        except Exception as e:  # the site must still build
            print(f"::warning::could not read the run history of {w}: {e}", file=sys.stderr)
    return max(times, default=None)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/source_checks.json")
    a = ap.parse_args(argv)
    checks = {source: last_check(w) for source, w in SOURCES.items()}
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(checks, fh, indent=1)
    print(json.dumps(checks))


if __name__ == "__main__":
    main()
