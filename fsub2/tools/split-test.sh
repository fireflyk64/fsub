#!/usr/bin/env bash
# The split-screen page (web/split.html: two players at one keyboard) in headless Chrome:
# serves web/ with the ROM as deploy-web.sh publishes it, then runs tools/split-test.mjs.
#
# usage: tools/split-test.sh            (prints ok/FAIL lines; screenshots in $OUT)
#        QUERY='?build=gb' tools/split-test.sh     the original Game Boy's build
# needs: python3, node, playwright ($PLAYWRIGHT_DIR: a folder whose node_modules has it),
#        google-chrome ($CHROME), and build/fsub2.gb (and build/dmg/fsub2.gb) built.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
PW="${PLAYWRIGHT_DIR:-$REPO/../../dosbox3d/build-web/playwright}"
PORT="${PORT:-8010}"
OUT="${OUT:-$(mktemp -d)}"
SITE="$OUT/site"
mkdir -p "$SITE"
cp "$REPO"/web/* "$SITE"/
cp "$REPO/build/fsub2.gb" "$SITE/fsub2.gbc"
grep -v '\.' "$REPO/build/fsub2.sym" > "$SITE/fsub2.sym"   # (as deploy-web.sh publishes it)
SYM="$SITE/fsub2.sym"
if [[ -f "$REPO/build/dmg/fsub2.gb" ]]; then
  cp "$REPO/build/dmg/fsub2.gb" "$SITE/fsub2-gb.gbc"
  grep -v '\.' "$REPO/build/dmg/fsub2.sym" > "$SITE/fsub2-gb.sym"
fi
[[ "${QUERY:-}" == *build=gb* ]] && SYM="$SITE/fsub2-gb.sym"
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$SITE" >"$OUT/http.log" 2>&1 &
HTTP_PID=$!
trap 'kill $HTTP_PID 2>/dev/null || true' EXIT
for _ in $(seq 50); do curl -sf "http://127.0.0.1:$PORT/" >/dev/null && break; sleep 0.2; done
PLAYWRIGHT_DIR="$PW" SHOT_DIR="$OUT" node "$HERE/${TEST:-split-test.mjs}" "${SITE_URL:-http://localhost:$PORT/}" "$SYM"
echo "screenshots: $OUT"
