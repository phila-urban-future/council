#!/usr/bin/env bash
# Save this run's raw scrape to its harvest-* release: create the release the first time, replace the asset after.
#
# usage: scripts/archive_scrape.sh TAG "NOTES"
#
# The weekly harvest calls this between passes of the detail stage (a checkpoint) and once at the end, whether or
# not the run published. The daily refresh and the next weekly run restore the newest harvest-* release
# (scripts/restore_scrape.sh), so it must hold a whole scrape: grid/, details.jsonl and rollcalls.jsonl at least.
# It always does, partial run or not: both caches are restored whole at the start and only appended to, and an
# item's last good record wins. items.json and philacouncil.sqlite are added when the run got as far as building
# them.
#
# Uses GH_TOKEN, the job's own token (valid for the whole job), not the publish bot's one-hour App token.
set -euo pipefail
tag=${1:?tag}
notes=${2:?notes}

for need in grid details.jsonl rollcalls.jsonl; do
  if [ ! -e "$need" ]; then
    echo "archive_scrape.sh: no $need here, so no whole scrape to archive"
    exit 0
  fi
done
day=${tag#harvest-}
day=${day:0:10}
asset="${RUNNER_TEMP:-/tmp}/raw-scrape-${day}.tar.gz"
files=(grid details.jsonl rollcalls.jsonl)
for f in items.json philacouncil.sqlite; do
  if [ -e "$f" ]; then files+=("$f"); fi
done
tar czf "$asset" "${files[@]}"
ls -la "$asset"

if gh release view "$tag" >/dev/null 2>&1; then
  gh release upload "$tag" "$asset" --clobber
  gh release edit "$tag" --notes "$notes"
else
  # origin/main, not HEAD: after a failed publish HEAD can be a local commit GitHub has never seen.
  gh release create "$tag" "$asset" \
    --target "$(git rev-parse --verify -q origin/main || git rev-parse HEAD)" \
    --title "Raw Legistar scrape ${day}" \
    --notes "$notes"
fi
