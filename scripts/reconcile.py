#!/usr/bin/env python3
"""Cross-check the published record against itself. Report only: it changes nothing and fetches nothing.

    python scripts/reconcile.py                     # report, marking what is not in the baseline
    python scripts/reconcile.py --json out.json     # the same, as a verdict a script can read
    python scripts/reconcile.py --update-baseline   # accept today's exceptions as known

Two checks, both on data/processed/:

  tally      the member votes (read from each action's vote page) against the tally printed in the bill's action
             history. A row is an action with a tally and either no member votes or different Aye/Nay counts.
  sequence   file numbers in a year run from YY0001 up. A row is a number below the year's highest that the
             record does not hold. A number missing above the highest cannot be seen this way.

The baseline (scripts/reconcile_baseline.csv) lists exceptions already known. Being listed there does not mean a
row has been explained. The exit status is 0 however many exceptions there are, and 2 if a check could not run.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "processed")
BASELINE = os.path.join(ROOT, "scripts", "reconcile_baseline.csv")
COLUMNS = ["check", "key", "detail"]
TALLY = re.compile(r"^\s*(\d+)\s*:\s*(\d+)\s*$")
FILE_NUMBER = re.compile(r"^(\d{2})(\d{4})(?:-[A-Z]+)?$")


def read(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check_tally(actions: list[dict], votes: list[dict]) -> tuple[int, list[tuple[str, str]]]:
    """(actions with a tally, [(key, detail)])."""
    counted: dict[tuple, collections.Counter] = collections.defaultdict(collections.Counter)
    for v in votes:
        counted[v["file_number"], v["history_url"]][v["vote"]] += 1
    seen: set[tuple] = set()
    out = []
    for a in actions:
        m = TALLY.match(a["tally"] or "")
        key = (a["file_number"], a["action_date"], a["tally"], a["history_url"])
        if not m or key in seen:
            continue
        seen.add(key)
        have = counted.get((a["file_number"], a["history_url"]))
        if not have:
            detail = "no member votes"
        elif (have["Ayes"], have["Nays"]) != (int(m[1]), int(m[2])):
            detail = "member votes: " + ", ".join(f"{k} {n}" for k, n in sorted(have.items()))
        else:
            continue
        out.append(("|".join(key), detail))
    return len(seen), out


def check_sequence(legislation: list[dict]) -> tuple[int, list[tuple[str, str]]]:
    """(numbers held, [(missing number, detail)])."""
    years: dict[str, set[int]] = collections.defaultdict(set)
    for r in legislation:
        m = FILE_NUMBER.match(r["file_number"])
        if m:
            years[m[1]].add(int(m[2]))
    out = []
    for year, held in sorted(years.items()):
        top = max(held)
        out += [(f"{year}{n:04d}", f"not held; 20{year} runs to {year}{top:04d}")
                for n in range(1, top + 1) if n not in held]
    return sum(map(len, years.values())), out


def compare(results: dict, baseline: set[tuple]) -> list[dict]:
    """One verdict per check. `new` is not in the baseline; `gone` is in the baseline and no longer found."""
    verdicts = []
    for check, (rows, found) in results.items():
        now = {(check, k, d) for k, d in found}
        known = {b for b in baseline if b[0] == check}
        new, gone = sorted(now - known), sorted(known - now)
        verdicts.append({
            "check": check, "status": "new exceptions" if new else "no new exceptions", "rows": rows,
            "exceptions": len(now), "new": [dict(zip(COLUMNS, x)) for x in new],
            "gone": [dict(zip(COLUMNS, x)) for x in gone],
        })
    return verdicts


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--baseline", default=BASELINE)
    ap.add_argument("--json", help="also write the verdicts here")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args()

    try:
        results = {
            "tally": check_tally(read(os.path.join(args.data, "actions.csv")),
                                 read(os.path.join(args.data, "votes.csv"))),
            "sequence": check_sequence(read(os.path.join(args.data, "legislation.csv"))),
        }
    except (OSError, KeyError) as e:
        print(f"reconcile: cannot run: {e!r}", file=sys.stderr)
        return 2
    empty = [c for c, (rows, _) in results.items() if not rows]
    if empty:
        print(f"reconcile: nothing to check for {', '.join(empty)}", file=sys.stderr)
        return 2

    if args.update_baseline:
        with open(args.baseline, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(COLUMNS)
            w.writerows(sorted((c, k, d) for c, (_, found) in results.items() for k, d in found))

    baseline = ({tuple(r[c] for c in COLUMNS) for r in read(args.baseline)}
                if os.path.exists(args.baseline) else set())
    verdicts = compare(results, baseline)
    for v in verdicts:
        print(f"{v['check']}: {v['rows']:,} checked, {v['exceptions']} exceptions, "
              f"{len(v['new'])} new, {len(v['gone'])} gone")
        for label in ("new", "gone"):
            for x in v[label][:20]:
                print(f"  {label}: {x['key']}  {x['detail']}")
            if len(v[label]) > 20:
                print(f"  ... {len(v[label]) - 20} more {label}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(verdicts, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
