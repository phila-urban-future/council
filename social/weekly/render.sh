#!/bin/bash
# Render one week's "This week at City Council" carousel and wide card to PNGs.
#   social/weekly/render.sh 2026-12-07 [out-dir]
# Needs social/weekly/data/<week>.json (site/scripts/social-week.ts), data/picks.json and data/labels.json
# (scripts/social_issue.py writes both from the approved issue). Serves the repo root on a local port and
# screenshots each slide with headless Chrome ($CHROME, or the usual Mac and Linux paths).
set -euo pipefail
W=$1; HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd); OUT=${2:-$HERE/out/$W}; mkdir -p "$OUT"
CHROME=${CHROME:-$(command -v google-chrome || command -v chromium || echo "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")}
PORT=${PORT:-4391}
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$ROOT" >/dev/null 2>&1 & SRV=$!; trap 'kill $SRV' EXIT; sleep 1
# The address on the last slide: the site's host and its base path, as the site build sets it (site/astro.config.mjs).
HOST=${SITE_HOST:-data.cpuf.org}
BASE=${BASE_PATH:-$(sed -n 's/.*BASE_PATH ?? "\([^"]*\)".*/\1/p' "$ROOT"/site/astro.config.* | head -1)}
U="http://127.0.0.1:$PORT/social/weekly/index.html?w=$W&site=$HOST$BASE"
shot() { for try in 1 2 3; do "$CHROME" --headless=new --no-sandbox --hide-scrollbars --force-device-scale-factor=1 --window-size="$1" \
  --virtual-time-budget=8000 --screenshot="$2" "$3" >/dev/null 2>&1 && [ -s "$2" ] && return 0; done; echo "failed: $2" >&2; return 1; }
HAS_NEW=$(python3 -c "import json,sys; print(1 if json.load(open('$HERE/data/picks.json'))['$W']['intro'] else 0)")
n=1; for s in cover agenda final new hearings cta; do
  [ $s = new ] && [ "$HAS_NEW" = 0 ] && continue
  shot 1080,1350 "$OUT/$n-$s.png" "$U&s=$s"; n=$((n+1))
done
shot 1600,900 "$OUT/wide.png" "$U&s=wide"
ls "$OUT"
