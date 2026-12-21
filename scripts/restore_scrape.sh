#!/usr/bin/env bash
# Restore files from the newest harvest-* release's raw scrape into the working tree, and say which release.
#
# usage: scripts/restore_scrape.sh PATH...      e.g. grid details.jsonl rollcalls.jsonl
#
# The weekly harvest and the daily refresh both start from the last weekly scrape. Writes RESTORED_TAG to
# $GITHUB_ENV in Actions. Needs GH_TOKEN.
#
# Newest first, but not only the newest: the weekly run creates its release at its first checkpoint, so a run
# stopped while uploading can leave a release without a whole scrape, and the one before it is then the newest
# whole one. --limit 100, not 20: votes-* and committee-* releases come out most days and push harvest-* down
# the list (on 2026-12-21 the newest harvest-* release was already 9th).
set -euo pipefail
[ "$#" -gt 0 ] || { echo "usage: scripts/restore_scrape.sh PATH..." >&2; exit 2; }

dir=${RUNNER_TEMP:-/tmp}/scrape
tags=$(gh release list --limit 100 --json tagName,createdAt \
         --jq '[.[] | select(.tagName | startswith("harvest-"))] | sort_by(.createdAt) | reverse | .[].tagName')
for tag in $tags; do
  rm -rf -- "$dir" "$@"
  mkdir -p "$dir"
  if gh release download "$tag" --pattern 'raw-scrape-*.tar.gz' --dir "$dir" \
       && tar xzf "$dir"/raw-scrape-*.tar.gz "$@"; then
    echo "restored $* from $tag"
    if [ -n "${GITHUB_ENV:-}" ]; then echo "RESTORED_TAG=$tag" >> "$GITHUB_ENV"; fi
    exit 0
  fi
  echo "::warning::$tag has no whole raw scrape; trying the release before it"
done
echo "::error::no harvest-* release with a raw scrape to restore"
exit 1
