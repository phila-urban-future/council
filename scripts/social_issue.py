"""Turn an approved "This week at City Council" issue into the picks the graphics use.

    python scripts/social_issue.py issue-body.md social/weekly/data

Reads the checklist written by `site/scripts/social-week.ts --issue` (after someone has checked items and edited
labels) and writes picks.json and labels.json into the data folder. Checked lines count, in the order they appear.
"""
import json
import re
import sys
from pathlib import Path

body = Path(sys.argv[1]).read_text(encoding="utf-8")
out = Path(sys.argv[2])
week = re.search(r"<!--\s*social-week:\s*(\d{4}-\d{2}-\d{2})\s*-->", body)
if not week:
    sys.exit("No <!-- social-week: YYYY-MM-DD --> marker in the issue body.")
week = week.group(1)

section, picks, labels, sponsors = None, {"final": [], "intro": [], "hearings": []}, {}, {}
for raw in body.splitlines():
    line = raw.strip()
    if line.startswith("###"):
        t = line.lower()
        section = "final" if "final vote" in t else "intro" if "new bills" in t else "hearings" if "hearing" in t else None
        continue
    m = re.match(r"^[-*]\s*\[[xX]\]\s*(.+)$", line)
    if not (m and section):
        continue
    text = re.sub(r"<!--.*?-->", "", m.group(1))
    text = re.sub(r"\s*_\(held over\)_", "", text).strip()
    parts = [p.strip() for p in text.split("|")]
    if section == "hearings":
        if len(parts) >= 3 and re.match(r"\d{4}-\d{2}-\d{2}$", parts[0]):
            picks["hearings"].append([parts[0], parts[1], " | ".join(parts[2:])])
        continue
    if len(parts) < 2:
        continue
    fn = parts[0]
    picks[section].append(fn)
    labels[fn] = parts[1]
    if len(parts) > 2 and parts[2]:
        sponsors[fn] = parts[2]

limits = {"final": 6, "intro": 4, "hearings": 7}
for k, n in limits.items():
    if len(picks[k]) > n:
        print(f"note: {len(picks[k])} {k} checked; using the first {n}", file=sys.stderr)
        picks[k] = picks[k][:n]
# Labels go on the graphics as written: catch drafts nobody rewrote.
bad = [f"{fn}: {l}" for fn, l in labels.items() if fn in picks["final"] + picks["intro"] and ("…" in l or "..." in l or len(l) > 48)]
bad += [f"{d} {c}: {t}" for d, c, t in picks["hearings"] if "…" in t or "..." in t or len(t) > 60]
if bad:
    sys.exit("These labels still look like drafts (cut off, or too long to fit). Rewrite them in plain words:\n- " + "\n- ".join(bad))
if not picks["final"]:
    sys.exit("Nothing is checked under 'Up for a final vote'.")
picks["sponsors"] = sponsors
out.mkdir(parents=True, exist_ok=True)
(out / "picks.json").write_text(json.dumps({week: picks}, indent=1), encoding="utf-8")
(out / "labels.json").write_text(json.dumps(labels, indent=1, ensure_ascii=False), encoding="utf-8")
print(week)
